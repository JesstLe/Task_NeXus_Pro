use crate::ProcessInfo;
// use once_cell::sync::Lazy;
// use parking_lot::RwLock;
// use std::collections::HashMap;
use std::collections::{HashMap, HashSet};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};
use std::time::Duration;
use tauri::{AppHandle, Emitter};

static AUTO_ENFORCE_ENABLED: AtomicBool = AtomicBool::new(false);

pub fn get_auto_enforce_enabled() -> bool {
    AUTO_ENFORCE_ENABLED.load(Ordering::SeqCst)
}

pub fn set_auto_enforce_enabled(enabled: bool) {
    let allowed = enabled && !crate::performance::is_session_active();
    AUTO_ENFORCE_ENABLED.store(allowed, Ordering::SeqCst);
    if enabled && !allowed {
        tracing::warn!("专用性能会话正在运行，未启用旧自动调度");
    }
}

/// 专用性能会话必须等待本接口恢复成功后才能接管。
pub async fn pause_auto_enforcement_and_restore() -> Result<bool, String> {
    let previous = AUTO_ENFORCE_ENABLED.swap(false, Ordering::SeqCst);
    crate::watchdog::restore_automatic_changes().await?;
    Ok(previous)
}

fn emit_scheduler_status(
    app_handle: &AppHandle,
    result: Result<(), String>,
    last_error: &mut Option<String>,
) {
    let error = result.err();
    if error != *last_error {
        if let Some(error) = &error {
            tracing::warn!("自动调度或恢复未全部完成: {}", error);
        }
        let _ = app_handle.emit(
            "auto-enforcement-status",
            serde_json::json!({
                "enabled": get_auto_enforce_enabled(),
                "ok": error.is_none(),
                "error": error,
            }),
        );
        *last_error = error;
    }
}

#[cfg(windows)]
use windows::Win32::Foundation::*;
#[cfg(windows)]
use windows::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, Thread32First, Thread32Next, TH32CS_SNAPTHREAD, THREADENTRY32,
};
#[cfg(windows)]
// use windows::Win32::System::ProcessStatus::*;
#[cfg(windows)]
use windows::Win32::System::Threading::*; // For GetProcessMemoryInfo if needed, or stick to sysinfo for basic mem

// Shared state for CPU usage calculation
// static LAST_CPU_TIMES: Lazy<RwLock<HashMap<u32, u64>>> = Lazy::new(|| RwLock::new(HashMap::new()));

pub struct ProcessMonitor {
    running: Arc<AtomicBool>,
}

impl ProcessMonitor {
    pub fn new() -> Self {
        Self {
            running: Arc::new(AtomicBool::new(false)),
        }
    }

    pub fn start(&self, app_handle: AppHandle) {
        if self.running.load(Ordering::SeqCst) {
            return;
        }
        self.running.store(true, Ordering::SeqCst);
        let running = self.running.clone();

        std::thread::spawn(move || {
            let mut sys = sysinfo::System::new();

            // OPTIMIZATION: Cache users list (Refresh every 60s)
            let mut users = sysinfo::Users::new_with_refreshed_list();

            // OPTIMIZATION: Cache process details (Refresh every 3s)
            let mut process_details_cache: HashMap<u32, (String, String, u32)> = HashMap::new();
            let mut process_start_cache: HashMap<u32, u64> = HashMap::new();
            let mut last_scheduler_error: Option<String> = None;
            let mut suspended = false;

            let mut iteration_count: u64 = 0;

            while running.load(Ordering::SeqCst) {
                // 专用会话与采集期间不扫描全部进程或推送常规监控事件。
                // 停用后的恢复失败仍保留并重试，空恢复集合不会枚举进程。
                if crate::performance::is_session_active() || crate::benchmark::is_capture_active()
                {
                    if !get_auto_enforce_enabled() {
                        let result = tauri::async_runtime::block_on(
                            crate::watchdog::restore_automatic_changes(),
                        );
                        emit_scheduler_status(&app_handle, result, &mut last_scheduler_error);
                    }
                    suspended = true;
                    std::thread::sleep(Duration::from_secs(1));
                    continue;
                }
                if suspended {
                    // 重新建立采样基线，不把暂停时段的 CPU 累计量当成当前负载。
                    sys = sysinfo::System::new();
                    process_details_cache.clear();
                    process_start_cache.clear();
                    suspended = false;
                }
                let start_time = std::time::Instant::now();
                iteration_count = iteration_count.wrapping_add(1);

                // 1. Refresh Users (Low frequency)
                if iteration_count % 60 == 0 {
                    users = sysinfo::Users::new_with_refreshed_list();
                }

                // 2. Refresh Processes (CPU/Mem always refresh)
                sys.refresh_processes(sysinfo::ProcessesToUpdate::All);

                // OPTIMIZATION Phase 2: Consolidated Hardware Monitoring
                // Refresh Global CPU & Memory here to avoid a second thread
                sys.refresh_cpu_all();
                sys.refresh_memory();

                // 2.1 Emit Global CPU Loads
                let cpu_loads: Vec<f32> = sys.cpus().iter().map(|c| c.cpu_usage()).collect();
                let _ = app_handle.emit("cpu-load-update", &cpu_loads);

                // 2.2 Emit Global Memory Load
                let total_mem = sys.total_memory();
                let used_mem = total_mem.saturating_sub(sys.available_memory());
                let mem_percent = if total_mem > 0 {
                    (used_mem as f64 / total_mem as f64 * 100.0) as f32
                } else {
                    0.0
                };
                let _ = app_handle.emit("memory-load-update", mem_percent);

                let mut processes = Vec::new();
                let core_count = sys.cpus().len() as f32;

                // Determine if we should refresh heavy WinAPI details this tick
                // Throttle: Refresh every 3rd tick (approx 3s if loop is 1s, wait, loop is 1s sleep)
                // If tick is 1s, then iteration % 3 == 0 means every 3 seconds.
                let should_refresh_details = iteration_count % 3 == 0;

                // 每批最多扫描一次全系统线程，然后按 PID 常数时间查表。
                let needs_details = should_refresh_details
                    || sys.processes().iter().any(|(pid, process)| {
                        process_start_cache.get(&pid.as_u32()) != Some(&process.start_time())
                            || !process_details_cache.contains_key(&pid.as_u32())
                    });
                let thread_counts = if needs_details {
                    match count_process_threads() {
                        Ok(counts) => Some(counts),
                        Err(error) => {
                            tracing::warn!("本轮线程数刷新失败，保留已有计数: {}", error);
                            None
                        }
                    }
                } else {
                    None
                };

                for (pid, process) in sys.processes() {
                    let pid_u32 = pid.as_u32();

                    // Basic Info from sysinfo (Fast)
                    let name = process.name().to_string_lossy().to_string();
                    let memory_usage = process.memory();
                    let mut cpu_usage = process.cpu_usage();
                    if core_count > 0.0 {
                        cpu_usage /= core_count;
                    }
                    let path = process
                        .exe()
                        .map(|p| p.to_string_lossy().to_string())
                        .unwrap_or_default();
                    let user = match process.user_id() {
                        Some(uid) => users
                            .get_user_by_id(uid)
                            .map(|u| u.name().to_string())
                            .unwrap_or_else(|| "Unknown".to_string()),
                        None => "System".to_string(),
                    };

                    // Optimised WinAPI Calls
                    let start_changed =
                        process_start_cache.get(&pid_u32) != Some(&process.start_time());
                    let thread_count = thread_counts
                        .as_ref()
                        .map(|counts| counts.get(&pid_u32).copied().unwrap_or(0))
                        .unwrap_or_else(|| {
                            if start_changed {
                                0
                            } else {
                                process_details_cache.get(&pid_u32).map_or(0, |d| d.2)
                            }
                        });
                    let details = if should_refresh_details || start_changed {
                        let d = get_process_details_win(pid_u32, thread_count);
                        process_details_cache.insert(pid_u32, d.clone());
                        process_start_cache.insert(pid_u32, process.start_time());
                        d
                    } else {
                        // Use cache or fallback if new process
                        if let Some(cached) = process_details_cache.get(&pid_u32) {
                            cached.clone()
                        } else {
                            // New process appearing in-between throttles? Fetch it once.
                            let d = get_process_details_win(pid_u32, thread_count);
                            process_details_cache.insert(pid_u32, d.clone());
                            d
                        }
                    };

                    let (priority, affinity, _thread_count_win) = details;

                    // Get parent PID for tree view
                    let parent_pid = process.parent().map(|p| p.as_u32());

                    processes.push(ProcessInfo {
                        pid: pid_u32,
                        parent_pid,
                        name,
                        cpu_usage,
                        memory_usage,
                        priority,
                        cpu_affinity: affinity,
                        thread_count: _thread_count_win,
                        user,
                        path,
                    });
                }

                // Cleanup cache for dead processes (Optional: do it every 60s to save cycles)
                if iteration_count % 60 == 0 {
                    let current_pids: HashSet<u32> = processes.iter().map(|p| p.pid).collect();
                    process_details_cache.retain(|&k, _| current_pids.contains(&k));
                    process_start_cache.retain(|&k, _| current_pids.contains(&k));
                }

                // Sorting (optional here, but backend sorting saves frontend work?
                processes.sort_by(|a, b| {
                    b.cpu_usage
                        .partial_cmp(&a.cpu_usage)
                        .unwrap_or(std::cmp::Ordering::Equal)
                });

                let scheduler_result = tauri::async_runtime::block_on(async {
                    if get_auto_enforce_enabled() {
                        crate::watchdog::run_automatic_tick(&processes).await
                    } else {
                        crate::watchdog::restore_automatic_changes().await
                    }
                });
                emit_scheduler_status(&app_handle, scheduler_result, &mut last_scheduler_error);

                // Emit event
                if let Err(e) = app_handle.emit("process-update", &processes) {
                    eprintln!("Failed to emit process-update: {}", e);
                }

                // Sleep remainder of 1s
                let elapsed = start_time.elapsed();
                if elapsed < Duration::from_secs(1) {
                    std::thread::sleep(Duration::from_secs(1) - elapsed);
                }
            }
            if let Err(error) =
                tauri::async_runtime::block_on(crate::watchdog::restore_automatic_changes())
            {
                tracing::error!("监控停止时恢复失败: {}", error);
                let _ = app_handle.emit(
                    "auto-enforcement-status",
                    serde_json::json!({ "enabled": false, "ok": false, "error": error }),
                );
            }
        });
    }

    pub fn stop(&self) {
        self.running.store(false, Ordering::SeqCst);
    }
}

#[cfg(windows)]
fn count_process_threads() -> Result<HashMap<u32, u32>, String> {
    unsafe {
        let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
            .map_err(|e| format!("建立线程快照失败: {}", e))?;
        let _guard = scopeguard::guard(snapshot, |handle| {
            let _ = CloseHandle(handle);
        });
        let mut entry = THREADENTRY32 {
            dwSize: std::mem::size_of::<THREADENTRY32>() as u32,
            ..Default::default()
        };
        let mut counts = HashMap::new();
        if let Err(error) = Thread32First(snapshot, &mut entry) {
            return if GetLastError() == ERROR_NO_MORE_FILES {
                Ok(counts)
            } else {
                Err(format!("读取线程快照失败: {}", error))
            };
        }
        loop {
            *counts.entry(entry.th32OwnerProcessID).or_insert(0u32) += 1;
            entry.dwSize = std::mem::size_of::<THREADENTRY32>() as u32;
            if let Err(error) = Thread32Next(snapshot, &mut entry) {
                return if GetLastError() == ERROR_NO_MORE_FILES {
                    Ok(counts)
                } else {
                    Err(format!("线程快照枚举未完成: {}", error))
                };
            }
        }
    }
}

#[cfg(not(windows))]
fn count_process_threads() -> Result<HashMap<u32, u32>, String> {
    Ok(HashMap::new())
}

#[cfg(windows)]
fn get_process_details_win(pid: u32, thread_count: u32) -> (String, String, u32) {
    fn format_affinity_mask(process_mask: usize, system_mask: usize) -> String {
        if process_mask == system_mask {
            return "All".to_string();
        }

        let mut ranges = Vec::new();
        let mut start: Option<usize> = None;

        for i in 0..64 {
            let set = (process_mask >> i) & 1 == 1;
            match (set, start) {
                (true, None) => start = Some(i),
                (false, Some(s)) => {
                    if s == i - 1 {
                        ranges.push(format!("{}", s));
                    } else {
                        ranges.push(format!("{}-{}", s, i - 1));
                    }
                    start = None;
                }
                _ => {}
            }
        }

        if let Some(s) = start {
            if s == 63 {
                ranges.push(format!("{}", s));
            } else {
                ranges.push(format!("{}-{}", s, 63));
            }
        }

        if ranges.is_empty() {
            format!("{:#x}", process_mask)
        } else {
            ranges.join(",")
        }
    }

    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, false, pid);

        if let Ok(handle) = handle {
            // Priority
            let priority_class = GetPriorityClass(handle);
            let priority = match priority_class {
                _ if priority_class == IDLE_PRIORITY_CLASS.0 => "Idle",
                _ if priority_class == BELOW_NORMAL_PRIORITY_CLASS.0 => "BelowNormal",
                _ if priority_class == NORMAL_PRIORITY_CLASS.0 => "Normal",
                _ if priority_class == ABOVE_NORMAL_PRIORITY_CLASS.0 => "AboveNormal",
                _ if priority_class == HIGH_PRIORITY_CLASS.0 => "High",
                _ if priority_class == REALTIME_PRIORITY_CLASS.0 => "RealTime",
                _ => "Unavailable",
            }
            .to_string();

            let mut process_mask: usize = 0;
            let mut system_mask: usize = 0;
            let affinity = match GetProcessAffinityMask(handle, &mut process_mask, &mut system_mask)
            {
                Ok(()) if process_mask != 0 && system_mask != 0 => {
                    format_affinity_mask(process_mask, system_mask)
                }
                _ => "Unavailable".to_string(),
            };
            let _ = CloseHandle(handle);
            return (priority, affinity, thread_count);
        }

        (
            "Unavailable".to_string(),
            "Unavailable".to_string(),
            thread_count,
        )
    }
}

#[cfg(not(windows))]
fn get_process_details_win(_pid: u32, thread_count: u32) -> (String, String, u32) {
    (
        "Unavailable".to_string(),
        "Unavailable".to_string(),
        thread_count,
    )
}
