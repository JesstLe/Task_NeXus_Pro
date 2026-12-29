use crate::{config, governor, ProcessInfo};
use once_cell::sync::Lazy;
use std::collections::{HashMap, HashSet};
use tokio::sync::Mutex;

#[derive(Debug, Clone)]
struct OwnedChange<T> {
    original: T,
    last: T,
    pending: Option<T>,
}

/// 仅恢复本调度器写入的值。第三方修改产生恢复冲突，
/// 不能把冲突当作覆盖其他操作的授权。
fn reconcile<T: Clone + PartialEq>(
    owned: &mut Option<OwnedChange<T>>,
    current: T,
    desired: Option<T>,
    mut write: impl FnMut(&T) -> Result<(), String>,
) -> Result<(), String> {
    if let Some(target) = desired {
        if current == target {
            return Ok(());
        }
        let change = owned.get_or_insert_with(|| OwnedChange {
            original: current.clone(),
            last: current.clone(),
            pending: None,
        });
        if change.pending.as_ref() == Some(&current) {
            change.last = current;
        }
        change.pending = Some(target.clone());
        write(&target)?;
        change.last = target;
        change.pending = None;
    } else if let Some(change) = owned {
        if current == change.original {
            *owned = None;
        } else if current == change.last || change.pending.as_ref() == Some(&current) {
            write(&change.original)?;
            *owned = None;
        } else {
            return Err("当前值已被其他操作修改；保留恢复记录，未覆盖外部修改".into());
        }
    }
    Ok(())
}

#[derive(Default)]
struct DesiredState {
    priority: Option<u32>,
    affinity: Option<u64>,
    cpu_sets: Option<Vec<u32>>,
    cpu_limit: Option<Option<u32>>,
}

struct TrackedProcess {
    process: governor::ProcessControl,
    priority: Option<OwnedChange<u32>>,
    affinity: Option<OwnedChange<u64>>,
    cpu_sets: Option<OwnedChange<Vec<u32>>>,
    cpu_limit: Option<OwnedChange<Option<u32>>>,
}

impl TrackedProcess {
    fn new(process: governor::ProcessControl) -> Self {
        Self {
            process,
            priority: None,
            affinity: None,
            cpu_sets: None,
            cpu_limit: None,
        }
    }

    fn has_changes(&self) -> bool {
        self.priority.is_some()
            || self.affinity.is_some()
            || self.cpu_sets.is_some()
            || self.cpu_limit.is_some()
    }

    fn reconcile(&mut self, desired: DesiredState) -> Result<(), String> {
        let state = self.process.read()?;
        let mut errors = Vec::new();
        let process = &self.process;
        // 切换到软亲和性前，先恢复本调度器此前修改的硬亲和性。
        for result in [
            reconcile(&mut self.affinity, state.affinity, desired.affinity, |v| {
                process.set_hard_affinity(*v)
            }),
            reconcile(&mut self.cpu_sets, state.cpu_sets, desired.cpu_sets, |v| {
                process.set_cpu_sets(v)
            }),
            reconcile(&mut self.priority, state.priority, desired.priority, |v| {
                process.set_priority_raw(*v)
            }),
            reconcile(
                &mut self.cpu_limit,
                state.cpu_limit,
                desired.cpu_limit,
                |v| process.set_cpu_limit(*v),
            ),
        ] {
            if let Err(error) = result {
                errors.push(error);
            }
        }
        if errors.is_empty() {
            Ok(())
        } else {
            Err(errors.join("; "))
        }
    }

    fn restore_after_exit(&mut self) -> Result<(), String> {
        let current = self.process.read_cpu_limit()?;
        reconcile(&mut self.cpu_limit, current, None, |value| {
            self.process.restore_exited_cpu_limit(*value)
        })
    }
}

static TRACKED: Lazy<Mutex<HashMap<u32, TrackedProcess>>> =
    Lazy::new(|| Mutex::new(HashMap::new()));

/// 输入的进程 CPU 数值已经是占整机总 CPU 的百分比。
fn system_load(processes: &[ProcessInfo]) -> f32 {
    processes
        .iter()
        .map(|p| p.cpu_usage)
        .filter(|v| v.is_finite() && *v >= 0.0)
        .sum::<f32>()
        .clamp(0.0, 100.0)
}

fn matches_game(name: &str, games: &[String]) -> bool {
    games
        .iter()
        .any(|game| name.eq_ignore_ascii_case(game.trim()))
}

fn parse_mask(value: &str) -> Result<u64, String> {
    let value = value.trim();
    let value = value
        .strip_prefix("0x")
        .or_else(|| value.strip_prefix("0X"))
        .unwrap_or(value);
    let mask = u64::from_str_radix(value, 16).map_err(|_| "无效的十六进制核心掩码".to_string())?;
    if mask == 0 {
        Err("核心掩码不能为空".into())
    } else {
        Ok(mask)
    }
}

fn profile_target(profile: &crate::ProcessProfile) -> Result<DesiredState, String> {
    let mask = parse_mask(&profile.affinity)?;
    let priority = governor::priority_value(&profile.priority)?;
    if profile
        .cpu_limit_percent
        .is_some_and(|p| !(1..=100).contains(&p))
    {
        return Err("CPU 上限必须为 1-100".into());
    }
    let mut desired = DesiredState {
        priority: Some(priority),
        cpu_limit: Some(profile.cpu_limit_percent),
        ..Default::default()
    };
    if profile.mode == "soft" {
        let cores = (0..64)
            .filter(|i| mask & (1u64 << i) != 0)
            .collect::<Vec<_>>();
        desired.cpu_sets = Some(crate::cpu_sets::logical_to_cpu_set_ids(&cores)?);
    } else {
        // 持久策略使用明确配置的进程掩码，不采样猜测线程身份。
        desired.affinity = Some(mask);
    }
    Ok(desired)
}

/// 串行策略执行：独立配置优先，默认规则其次，符合条件时执行 ProBalance。
/// 根据内核实时数值决定写入，不使用 UI 显示字符串或上次应用缓存。
pub async fn run_automatic_tick(processes: &[ProcessInfo]) -> Result<(), String> {
    let cfg = config::get_config().await.map_err(|e| e.to_string())?;
    let profiles = config::get_profiles().await.map_err(|e| e.to_string())?;
    let mut tracked = TRACKED.lock().await;
    // 获取串行锁后再次检查开关，避免与暂停恢复接口竞争。
    if !crate::monitor::get_auto_enforce_enabled() {
        return Ok(());
    }
    let mut errors = Vec::new();
    let current_pids: HashSet<_> = processes.iter().map(|p| p.pid).collect();
    let any_game = processes
        .iter()
        .any(|p| matches_game(&p.name, &cfg.game_list));
    let restrain = cfg.pro_balance.enabled
        && any_game
        && system_load(processes) > cfg.pro_balance.cpu_threshold;
    let foreground = governor::get_foreground_window_pid();
    let auto_masks = if cfg.default_rules.enabled {
        get_default_masks()
    } else {
        (0, 0)
    };
    let mut targets = HashSet::new();

    for p in processes {
        if !crate::monitor::get_auto_enforce_enabled() {
            break;
        }
        // 不自动修改自身、核心系统或桌面外壳进程。
        if p.pid == std::process::id()
            || p.pid <= 4
            || ["system", "explorer.exe", "task-nexus.exe"]
                .iter()
                .any(|n| p.name.eq_ignore_ascii_case(n))
        {
            continue;
        }
        let profile = profiles
            .iter()
            .find(|pr| pr.enabled && pr.name.eq_ignore_ascii_case(&p.name));
        let is_game = matches_game(&p.name, &cfg.game_list);
        let target = if let Some(profile) = profile {
            profile_target(profile)
        } else {
            let mut target = DesiredState::default();
            if cfg.default_rules.enabled {
                let rules = &cfg.default_rules;
                let mask = if is_game {
                    &rules.game_mask
                } else {
                    &rules.system_mask
                };
                let mask = match mask {
                    Some(value) => parse_mask(value),
                    None => Ok(if is_game { auto_masks.0 } else { auto_masks.1 }),
                };
                match mask {
                    Ok(mask) if mask != 0 => target.affinity = Some(mask),
                    _ => {
                        errors.push(format!("PID {}: 默认核心掩码无效", p.pid));
                        continue;
                    }
                }
                if !rules.affinity_only {
                    match governor::priority_value(if is_game {
                        &rules.game_priority
                    } else {
                        &rules.system_priority
                    }) {
                        Ok(priority) => target.priority = Some(priority),
                        Err(error) => {
                            errors.push(format!("PID {}: {}", p.pid, error));
                            continue;
                        }
                    }
                }
            }
            let excluded = cfg
                .pro_balance
                .excluded_processes
                .iter()
                .any(|n| p.name.eq_ignore_ascii_case(n));
            if restrain
                && !is_game
                && !excluded
                && foreground != Some(p.pid)
                && p.cpu_usage >= 1.0
                && ["Normal", "AboveNormal", "High", "BelowNormal"].contains(&p.priority.as_str())
            {
                target.priority = Some(governor::priority_value(
                    &cfg.pro_balance.restrain_priority,
                )?);
            }
            Ok(target)
        };
        let desired = match target {
            Ok(value) => value,
            Err(error) => {
                errors.push(format!("PID {}: {}", p.pid, error));
                continue;
            }
        };
        if desired.priority.is_none()
            && desired.affinity.is_none()
            && desired.cpu_sets.is_none()
            && desired.cpu_limit.is_none()
        {
            continue;
        }
        // 即使 PID 被重用，旧句柄仍对应原先退出的进程对象。
        if let Some(entry) = tracked.get(&p.pid) {
            match entry.process.is_alive() {
                Ok(false) => {
                    let result = tracked.get_mut(&p.pid).unwrap().restore_after_exit();
                    if let Err(error) = result {
                        errors.push(format!("PID {} 退出后 CPU 上限恢复失败: {}", p.pid, error));
                        continue;
                    }
                    tracked.remove(&p.pid);
                }
                Ok(true) => {}
                Err(error) => {
                    errors.push(format!("PID {}: {}", p.pid, error));
                    continue;
                }
            }
        }
        if !tracked.contains_key(&p.pid) {
            match governor::ProcessControl::open(p.pid) {
                Ok(process) => {
                    tracked.insert(p.pid, TrackedProcess::new(process));
                }
                Err(error) => {
                    errors.push(format!("PID {}: {}", p.pid, error));
                    continue;
                }
            }
        }
        targets.insert(p.pid);
        if let Some(entry) = tracked.get_mut(&p.pid) {
            if let Err(error) = entry.reconcile(desired) {
                errors.push(format!("PID {}: {}", p.pid, error));
            }
        }
    }
    // 配置删除、禁用、游戏退出或负载回落时恢复原值。
    let restore_pids: Vec<_> = tracked
        .keys()
        .filter(|pid| !targets.contains(pid) || !current_pids.contains(pid))
        .copied()
        .collect();
    for pid in restore_pids {
        restore_entry(&mut tracked, pid, &mut errors);
    }
    tracked.retain(|_, entry| entry.has_changes());
    if errors.is_empty() {
        Ok(())
    } else {
        Err(errors.join("; "))
    }
}

fn restore_entry(tracked: &mut HashMap<u32, TrackedProcess>, pid: u32, errors: &mut Vec<String>) {
    if let Some(entry) = tracked.get_mut(&pid) {
        match entry.process.is_alive() {
            Ok(false) => {
                if let Err(error) = entry.restore_after_exit() {
                    errors.push(format!("PID {} 退出后 CPU 上限恢复失败: {}", pid, error));
                } else {
                    tracked.remove(&pid);
                }
            }
            Ok(true) => {
                if let Err(error) = entry.reconcile(DesiredState::default()) {
                    errors.push(format!("PID {} 恢复失败: {}", pid, error));
                }
            }
            Err(error) => errors.push(format!("PID {}: {}", pid, error)),
        }
    }
}

/// 等待在途自动写入结束后恢复；失败的记录仍保留，供后续重试。
pub async fn restore_automatic_changes() -> Result<(), String> {
    let mut tracked = TRACKED.lock().await;
    let pids: Vec<_> = tracked.keys().copied().collect();
    let mut errors = Vec::new();
    for pid in pids {
        restore_entry(&mut tracked, pid, &mut errors);
    }
    tracked.retain(|_, entry| entry.has_changes());
    if errors.is_empty() {
        Ok(())
    } else {
        Err(errors.join("; "))
    }
}
/// 获取默认的核心分配掩码 (基于硬件拓扑)
pub fn get_default_masks() -> (u64, u64) {
    use crate::hardware_topology::{get_cpu_topology, CoreType};

    match get_cpu_topology() {
        Ok(topology) => {
            let has_e_cores = topology.iter().any(|c| c.core_type == CoreType::Efficiency);
            let has_vcache = topology.iter().any(|c| c.core_type == CoreType::VCache);

            let mut game_mask = 0u64;
            let mut system_mask = 0u64;
            let mut all_mask = 0u64;
            let mut has_high_core = false;

            for c in &topology {
                if c.id < 64 {
                    all_mask |= 1u64 << c.id;
                } else {
                    has_high_core = true;
                }
            }

            if has_e_cores {
                // Intel 混合架构: 游戏 -> P核, 系统 -> E核
                for c in &topology {
                    if c.id >= 64 {
                        has_high_core = true;
                        continue;
                    }
                    let bit = 1u64 << c.id;
                    if c.core_type == CoreType::Performance {
                        game_mask |= bit;
                    } else if c.core_type == CoreType::Efficiency {
                        system_mask |= bit;
                    }
                }
            } else if has_vcache {
                // AMD V-Cache 架构: 游戏 -> V-Cache 核心, 系统 -> 其他核心
                for c in &topology {
                    if c.id >= 64 {
                        has_high_core = true;
                        continue;
                    }
                    let bit = 1u64 << c.id;
                    if c.core_type == CoreType::VCache {
                        game_mask |= bit;
                    } else {
                        system_mask |= bit;
                    }
                }
            } else {
                let mut group_map: std::collections::HashMap<u32, Vec<usize>> =
                    std::collections::HashMap::new();

                for c in &topology {
                    if c.id >= 64 {
                        has_high_core = true;
                        continue;
                    }
                    group_map.entry(c.group_id).or_default().push(c.id);
                }

                if group_map.len() > 1 {
                    let mut groups: Vec<(u32, Vec<usize>)> = group_map.into_iter().collect();
                    groups.sort_by_key(|(_, cores)| usize::MAX - cores.len());

                    if let Some((_, game_cores)) = groups.first() {
                        for &core_id in game_cores {
                            game_mask |= 1u64 << core_id;
                        }
                    }

                    for (_, cores) in groups.into_iter().skip(1) {
                        for core_id in cores {
                            system_mask |= 1u64 << core_id;
                        }
                    }
                } else {
                    game_mask = all_mask;
                    system_mask = all_mask;
                }
            }

            // 安全兜底
            if all_mask == 0 {
                all_mask = u64::MAX;
            }
            if game_mask == 0 {
                game_mask = all_mask;
            }
            if system_mask == 0 {
                system_mask = game_mask;
            }

            if has_high_core {
                tracing::warn!(
                    "Detected logical core id >= 64. Affinity masks are limited to 64 cores."
                );
            }

            (game_mask, system_mask)
        }
        Err(e) => {
            tracing::error!("Failed to get topology for default masks: {}", e);
            (u64::MAX, u64::MAX)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unchanged_settings_are_not_claimed_for_restore() {
        let mut owned = None;
        reconcile(&mut owned, 7, Some(7), |_| panic!("unexpected write")).unwrap();
        assert!(owned.is_none());
    }

    #[test]
    fn drift_is_corrected_and_original_survives_policy_changes() {
        let mut owned = None;
        reconcile(&mut owned, 255, Some(15), |_| Ok(())).unwrap();
        let mut writes = Vec::new();
        reconcile(&mut owned, 255, Some(15), |v| {
            writes.push(*v);
            Ok(())
        })
        .unwrap();
        reconcile(&mut owned, 15, Some(3), |_| Ok(())).unwrap();
        reconcile(&mut owned, 3, None, |v| {
            writes.push(*v);
            Ok(())
        })
        .unwrap();
        assert_eq!(writes, vec![15, 255]);
        assert!(owned.is_none());
    }

    #[test]
    fn external_changes_block_restore_without_overwriting_them() {
        let mut owned = None;
        reconcile(&mut owned, 10, Some(20), |_| Ok(())).unwrap();
        assert!(reconcile(&mut owned, 30, None, |_| panic!(
            "must preserve external change"
        ))
        .is_err());
        assert!(owned.is_some());
    }

    #[test]
    fn partial_write_failure_retains_snapshot_and_can_restore() {
        let mut owned = None;
        assert!(reconcile(&mut owned, 10, Some(20), |_| Err("readback failed".into())).is_err());
        let mut restored = None;
        reconcile(&mut owned, 20, None, |v| {
            restored = Some(*v);
            Ok(())
        })
        .unwrap();
        assert_eq!(restored, Some(10));
        assert!(owned.is_none());
    }

    #[test]
    fn failed_restore_can_be_retried_without_losing_original() {
        let mut owned = None;
        reconcile(&mut owned, 10, Some(20), |_| Ok(())).unwrap();
        assert!(reconcile(&mut owned, 20, None, |_| Err("denied".into())).is_err());
        reconcile(&mut owned, 20, None, |v| {
            assert_eq!(*v, 10);
            Ok(())
        })
        .unwrap();
        assert!(owned.is_none());
    }

    #[test]
    fn pending_write_then_policy_change_keeps_previous_actual_value_owned() {
        let mut owned = None;
        assert!(reconcile(&mut owned, 10, Some(20), |_| Err("unknown readback".into())).is_err());
        assert!(reconcile(&mut owned, 20, Some(30), |_| Err("write denied".into())).is_err());
        reconcile(&mut owned, 20, None, |v| {
            assert_eq!(*v, 10);
            Ok(())
        })
        .unwrap();
    }

    #[test]
    fn cpu_limits_restore_the_previous_limit_instead_of_always_clearing() {
        let mut owned = None;
        reconcile(&mut owned, Some(80), Some(Some(30)), |_| Ok(())).unwrap();
        reconcile(&mut owned, Some(30), None, |v| {
            assert_eq!(*v, Some(80));
            Ok(())
        })
        .unwrap();
    }

    #[test]
    fn cpu_total_is_already_normalized_and_filters_non_finite_values() {
        let process = |cpu_usage| ProcessInfo {
            pid: 123,
            parent_pid: None,
            name: "example.exe".into(),
            cpu_usage,
            memory_usage: 0,
            priority: "Normal".into(),
            cpu_affinity: "0-3".into(),
            thread_count: 0,
            user: String::new(),
            path: String::new(),
        };
        assert_eq!(
            system_load(&[process(35.0), process(25.0), process(f32::NAN)]),
            60.0
        );
        assert_eq!(system_load(&[process(80.0), process(80.0)]), 100.0);
    }

    #[test]
    fn mask_parser_never_accepts_ui_core_ranges_or_an_empty_mask() {
        assert_eq!(parse_mask("0xFF").unwrap(), 255);
        assert_eq!(parse_mask("0Xf").unwrap(), 15);
        assert!(parse_mask("0-3,5").is_err());
        assert!(parse_mask("All").is_err());
        assert!(parse_mask("0").is_err());
    }

    #[test]
    fn game_detection_does_not_match_arbitrary_substrings() {
        let games = vec!["NarakaBladepoint.exe".into()];
        assert!(matches_game("narakabladepoint.EXE", &games));
        assert!(!matches_game("not-NarakaBladepoint.exe", &games));
    }
}
