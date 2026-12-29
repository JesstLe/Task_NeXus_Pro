//! 永劫无间可逆试验会话。所有候选均等待实测，不把 API 成功当作性能收益。
use once_cell::sync::Lazy;
use parking_lot::Mutex;
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
    fs,
    io::Write,
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};
use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, System, UpdateKind};
use windows::core::{PCWSTR, PWSTR};
use windows::Win32::{
    Foundation::{CloseHandle, FILETIME, HANDLE},
    Storage::FileSystem::{MoveFileExW, MOVEFILE_REPLACE_EXISTING, MOVEFILE_WRITE_THROUGH},
    System::{SystemInformation::*, Threading::*},
};

static OPERATIONS: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
/// 会话变更与采集准入共用同一把锁，避免先检查状态、随后并发写入的时间窗口。
pub(crate) async fn lock_operations() -> tokio::sync::MutexGuard<'static, ()> {
    OPERATIONS.lock().await
}
static STARTING: AtomicBool = AtomicBool::new(false);
static JOURNAL: Lazy<Mutex<Result<Option<Journal>, String>>> =
    Lazy::new(|| Mutex::new(read_journal()));
static LAST_ERRORS: Lazy<Mutex<Vec<String>>> = Lazy::new(|| Mutex::new(Vec::new()));

#[derive(Clone, Serialize, Deserialize, Debug)]
pub struct GameInstall {
    pub root: String,
    pub exe: String,
    pub quality_path: String,
    pub boot_path: String,
}
#[derive(Clone, Serialize, Deserialize, Debug)]
pub struct GameProcess {
    pub pid: u32,
    pub name: String,
    pub path: String,
    pub started_at: u64,
}
#[derive(Clone, Serialize, Deserialize, Debug)]
pub struct SessionStatus {
    pub state: String,
    pub id: Option<String>,
    pub pid: Option<u32>,
    pub preset: Option<String>,
    pub started_at: Option<u64>,
    pub changes: Vec<String>,
    pub errors: Vec<String>,
}
#[derive(Serialize)]
pub struct TnStatus {
    pub cpu_model: String,
    pub gpu_name: String,
    pub logical_cores: usize,
    pub physical_cores: usize,
    pub memory_total_mb: u64,
    pub memory_available_mb: u64,
    pub game_install: Option<GameInstall>,
    pub games: Vec<GameProcess>,
    pub session: SessionStatus,
    pub warnings: Vec<String>,
}
#[derive(Deserialize)]
pub struct SessionRequest {
    pub pid: u32,
    pub preset: String,
}
#[derive(Clone, Serialize, Deserialize, Debug)]
struct Snapshot {
    created_ticks: u64,
    priority: u32,
    cpu_sets: Vec<u32>,
}
#[derive(Clone, Serialize, Deserialize, Debug)]
struct Journal {
    id: String,
    pid: u32,
    path: String,
    preset: String,
    started_at: u64,
    original: Snapshot,
    applied_priority: Option<u32>,
    applied_cpu_sets: Option<Vec<u32>>,
    previous_auto: bool,
    changes: Vec<String>,
    state: String,
}

pub fn now_seconds() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
pub fn new_id() -> String {
    format!(
        "{}-{}",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos()
    )
}
pub fn data_dir() -> Result<PathBuf, String> {
    // 仅调试构建允许将验收写入隔离目录，正式版使用固定用户数据目录。
    if cfg!(debug_assertions) {
        if let Some(dir) = std::env::var_os("TN_PERFORMANCE_DATA_DIR") {
            let p = PathBuf::from(dir);
            if !p.is_absolute() {
                return Err("隔离数据目录必须是绝对路径".into());
            }
            fs::create_dir_all(&p).map_err(|e| e.to_string())?;
            return Ok(p);
        }
    }
    let p = dirs::data_local_dir()
        .ok_or("找不到本地应用数据目录")?
        .join("Task Nexus")
        .join("performance");
    fs::create_dir_all(&p).map_err(|e| e.to_string())?;
    Ok(p)
}
/// 同卷临时文件 + 原子替换，避免留下半份日志或游戏配置。
pub fn atomic_write(path: &Path, data: &[u8]) -> Result<(), String> {
    let parent = path.parent().ok_or("文件缺少父目录")?;
    let temp = parent.join(format!(".tn-{}.tmp", new_id()));
    let result = (|| {
        let mut f = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&temp)
            .map_err(|e| e.to_string())?;
        f.write_all(data)
            .and_then(|_| f.sync_all())
            .map_err(|e| e.to_string())?;
        drop(f);
        use std::os::windows::ffi::OsStrExt;
        let from: Vec<u16> = temp.as_os_str().encode_wide().chain(Some(0)).collect();
        let to: Vec<u16> = path.as_os_str().encode_wide().chain(Some(0)).collect();
        unsafe {
            MoveFileExW(
                PCWSTR(from.as_ptr()),
                PCWSTR(to.as_ptr()),
                MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH,
            )
        }
        .map_err(|e| e.to_string())
    })();
    if result.is_err() {
        let _ = fs::remove_file(&temp);
    }
    result
}
fn journal_path() -> Result<PathBuf, String> {
    Ok(data_dir()?.join("active-session.json"))
}
fn read_journal() -> Result<Option<Journal>, String> {
    let p = journal_path()?;
    if !p.exists() {
        return Ok(None);
    }
    let bytes = fs::read(p).map_err(|e| e.to_string())?;
    let mut j: Journal = serde_json::from_slice(&bytes)
        .map_err(|e| format!("会话恢复记录损坏，已阻止新会话: {e}"))?;
    j.state = "recovery_required".into();
    Ok(Some(j))
}
fn persist(j: &Journal) -> Result<(), String> {
    atomic_write(
        &journal_path()?,
        &serde_json::to_vec_pretty(j).map_err(|e| e.to_string())?,
    )?;
    *JOURNAL.lock() = Ok(Some(j.clone()));
    Ok(())
}
pub fn is_session_active() -> bool {
    STARTING.load(Ordering::SeqCst)
        || match &*JOURNAL.lock() {
            Ok(None) => false,
            _ => true,
        }
}
pub fn session_status() -> SessionStatus {
    let mut out = SessionStatus {
        state: "idle".into(),
        id: None,
        pid: None,
        preset: None,
        started_at: None,
        changes: vec![],
        errors: LAST_ERRORS.lock().clone(),
    };
    match &*JOURNAL.lock() {
        Ok(Some(j)) => {
            out.state = j.state.clone();
            out.id = Some(j.id.clone());
            out.pid = Some(j.pid);
            out.preset = Some(j.preset.clone());
            out.started_at = Some(j.started_at);
            out.changes = j.changes.clone();
        }
        Err(e) => {
            out.state = "restore_failed".into();
            out.errors.push(e.clone());
        }
        _ => {}
    }
    out
}
pub fn is_game_name(name: &str) -> bool {
    matches!(
        name.to_ascii_lowercase().as_str(),
        "narakabladepoint.exe" | "naraka.exe"
    )
}
pub fn running_games() -> Vec<GameProcess> {
    let mut sys = System::new();
    sys.refresh_processes_specifics(
        ProcessesToUpdate::All,
        ProcessRefreshKind::new().with_exe(UpdateKind::OnlyIfNotSet),
    );
    sys.processes()
        .values()
        .filter(|p| is_game_name(&p.name().to_string_lossy()))
        .map(|p| GameProcess {
            pid: p.pid().as_u32(),
            name: p.name().to_string_lossy().into_owned(),
            path: p
                .exe()
                .map(|p| p.to_string_lossy().into_owned())
                .unwrap_or_default(),
            started_at: p.start_time(),
        })
        .collect()
}
fn install_from_exe(exe: &Path) -> Option<GameInstall> {
    let parent = exe.parent()?;
    let data = parent.join("NarakaBladepoint_Data");
    if !exe.is_file() || !data.join("QualitySettingsData.txt").is_file() {
        return None;
    }
    Some(GameInstall {
        root: parent.to_string_lossy().into(),
        exe: exe.to_string_lossy().into(),
        quality_path: data
            .join("QualitySettingsData.txt")
            .to_string_lossy()
            .into(),
        boot_path: data.join("boot.config").to_string_lossy().into(),
    })
}
pub fn find_install(games: &[GameProcess]) -> Option<GameInstall> {
    for g in games {
        if let Some(v) = install_from_exe(Path::new(&g.path)) {
            return Some(v);
        }
    }
    for p in [
        r"D:\Games\yjwj\Naraka\program\NarakaBladepoint.exe",
        r"D:\Games\Naraka\program\NarakaBladepoint.exe",
    ] {
        if let Some(v) = install_from_exe(Path::new(p)) {
            return Some(v);
        }
    }
    None
}
#[tauri::command]
pub async fn tn_get_status() -> Result<TnStatus, String> {
    let info = crate::hardware::get_cpu_info()
        .await
        .map_err(|e| e.to_string())?;
    let gpu = crate::hardware::detect_gpu()
        .await
        .map(|g| g.name)
        .unwrap_or_else(|_| "未记录".into());
    let mut sys = System::new();
    sys.refresh_memory();
    let games = running_games();
    let session = session_status();
    let mut warnings = vec![];
    let available = sys.available_memory() / 1024 / 1024;
    if available < 4096 {
        warnings.push(format!(
            "可用内存仅 {available} MB；当前后台负载可能影响游戏与对比结果"
        ));
    }
    if session.state == "recovery_required" || session.state == "restore_failed" {
        warnings.push("存在未完成的会话恢复，请先停止并恢复".into());
    }
    let logical = info.get("cores").and_then(|v| v.as_u64()).unwrap_or(0) as usize;
    Ok(TnStatus {
        cpu_model: info
            .get("model")
            .and_then(|v| v.as_str())
            .unwrap_or("未记录")
            .into(),
        gpu_name: gpu,
        logical_cores: logical,
        physical_cores: info
            .get("physical_cores")
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as usize,
        memory_total_mb: sys.total_memory() / 1024 / 1024,
        memory_available_mb: available,
        game_install: find_install(&games),
        games,
        session,
        warnings,
    })
}

struct ProcessHandle(HANDLE);
impl Drop for ProcessHandle {
    fn drop(&mut self) {
        unsafe {
            let _ = CloseHandle(self.0);
        }
    }
}
fn open(pid: u32, write: bool) -> Result<ProcessHandle, String> {
    let rights = PROCESS_QUERY_INFORMATION
        | if write {
            PROCESS_SET_INFORMATION
        } else {
            PROCESS_ACCESS_RIGHTS(0)
        };
    unsafe { OpenProcess(rights, false, pid) }
        .map(ProcessHandle)
        .map_err(|e| format!("无法访问游戏进程 {pid}: {e}"))
}
fn created(handle: HANDLE) -> Result<u64, String> {
    let (mut c, mut e, mut k, mut u) = (
        FILETIME::default(),
        FILETIME::default(),
        FILETIME::default(),
        FILETIME::default(),
    );
    unsafe { GetProcessTimes(handle, &mut c, &mut e, &mut k, &mut u) }
        .map_err(|e| e.to_string())?;
    Ok(((c.dwHighDateTime as u64) << 32) | c.dwLowDateTime as u64)
}
fn verify_game_handle(handle: HANDLE, game: &GameProcess) -> Result<(), String> {
    let mut buffer = vec![0u16; 32768];
    let mut length = buffer.len() as u32;
    unsafe {
        QueryFullProcessImageNameW(
            handle,
            PROCESS_NAME_WIN32,
            PWSTR(buffer.as_mut_ptr()),
            &mut length,
        )
    }
    .map_err(|e| e.to_string())?;
    let actual_path = String::from_utf16_lossy(&buffer[..length as usize]);
    let started_at = created(handle)?.saturating_sub(116444736000000000) / 10_000_000;
    if !actual_path.eq_ignore_ascii_case(&game.path) || started_at != game.started_at {
        return Err("游戏进程身份已变化，未应用候选，请刷新后重试".into());
    }
    Ok(())
}
fn raw_sets(h: HANDLE) -> Result<Vec<u32>, String> {
    let mut n = 0;
    let first = unsafe { GetProcessDefaultCpuSets(h, None, &mut n) };
    if n == 0 {
        return if first.as_bool() {
            Ok(vec![])
        } else {
            Err(windows::core::Error::from_win32().to_string())
        };
    }
    let mut values = vec![0; n as usize];
    unsafe { GetProcessDefaultCpuSets(h, Some(&mut values), &mut n) }
        .ok()
        .map_err(|e| e.to_string())?;
    values.truncate(n as usize);
    values.sort_unstable();
    Ok(values)
}
fn snapshot(h: HANDLE) -> Result<Snapshot, String> {
    let priority = unsafe { GetPriorityClass(h) };
    if priority == 0 {
        return Err(windows::core::Error::from_win32().to_string());
    }
    Ok(Snapshot {
        created_ticks: created(h)?,
        priority,
        cpu_sets: raw_sets(h)?,
    })
}
fn physical_sets(h: HANDLE) -> Result<Vec<u32>, String> {
    if unsafe { GetActiveProcessorGroupCount() } != 1 {
        return Err("当前候选仅支持单处理器组，保留系统调度".into());
    }
    let (mut process_mask, mut system_mask) = (0usize, 0usize);
    unsafe { GetProcessAffinityMask(h, &mut process_mask, &mut system_mask) }
        .map_err(|e| e.to_string())?;
    if process_mask != system_mask {
        return Err("游戏已有硬亲和性限制；请先恢复原设置，再比较 CPU Sets 候选".into());
    }
    let topo = crate::hardware_topology::get_cpu_topology().map_err(|e| e.to_string())?;
    let mut per_core = BTreeMap::new();
    for c in &topo {
        per_core
            .entry(c.physical_id)
            .and_modify(|v: &mut usize| *v = (*v).min(c.id))
            .or_insert(c.id);
    }
    if per_core.is_empty() || per_core.len() == topo.len() {
        return Err("未检测到可验证的 SMT 核心关系，无需此候选".into());
    }
    let mut len = 0;
    unsafe {
        let _ = GetSystemCpuSetInformation(None, 0, &mut len, h, 0);
    }
    if len == 0 {
        return Err("无法读取 CPU Sets".into());
    }
    let mut buf = vec![0u8; len as usize];
    unsafe { GetSystemCpuSetInformation(Some(buf.as_mut_ptr().cast()), len, &mut len, h, 0) }
        .ok()
        .map_err(|e| e.to_string())?;
    let mut out = vec![];
    let mut offset = 0usize;
    while offset + std::mem::size_of::<SYSTEM_CPU_SET_INFORMATION>() <= len as usize {
        let item = unsafe {
            std::ptr::read_unaligned(
                buf.as_ptr()
                    .add(offset)
                    .cast::<SYSTEM_CPU_SET_INFORMATION>(),
            )
        };
        if item.Size == 0 || offset + item.Size as usize > len as usize {
            return Err("CPU Sets 返回无效长度".into());
        }
        if item.Type == CpuSetInformation {
            let c = unsafe { item.Anonymous.CpuSet };
            if c.Group == 0
                && per_core
                    .values()
                    .any(|id| *id == c.LogicalProcessorIndex as usize)
            {
                out.push(c.Id);
            }
        }
        offset += item.Size as usize;
    }
    if out.len() != per_core.len() {
        return Err("CPU Sets 与硬件拓扑不完整匹配，未应用候选".into());
    }
    out.sort_unstable();
    Ok(out)
}

#[tauri::command]
pub async fn tn_start_session(request: SessionRequest) -> Result<SessionStatus, String> {
    let _op = OPERATIONS.lock().await;
    if crate::benchmark::is_capture_active() {
        return Err("采集期间请保持会话不变，先取消或等待采集完成".into());
    }
    if !matches!(
        request.preset.as_str(),
        "baseline" | "priority_above_normal" | "physical_cores"
    ) {
        return Err("未知试验方案".into());
    }
    if is_session_active() {
        return Err("请先停止并恢复当前会话".into());
    }
    let game = running_games()
        .into_iter()
        .find(|g| g.pid == request.pid)
        .ok_or("目标不是正在运行的永劫无间")?;
    if install_from_exe(Path::new(&game.path)).is_none() {
        return Err("无法验证永劫无间程序路径及数据目录".into());
    }
    STARTING.store(true, Ordering::SeqCst);
    let _starting = scopeguard::guard((), |_| STARTING.store(false, Ordering::SeqCst));
    let previous_auto = crate::monitor::pause_auto_enforcement_and_restore().await?;
    let result: Result<(), String> = (|| {
        let h = open(game.pid, request.preset != "baseline")?;
        verify_game_handle(h.0, &game)?;
        let original = snapshot(h.0)?;
        let desired_sets = if request.preset == "physical_cores" {
            Some(physical_sets(h.0)?)
        } else {
            None
        };
        let mut j = Journal {
            id: new_id(),
            pid: game.pid,
            path: game.path,
            preset: request.preset.clone(),
            started_at: now_seconds(),
            original,
            applied_priority: None,
            applied_cpu_sets: None,
            previous_auto,
            changes: vec![],
            state: "active".into(),
        };
        if request.preset == "priority_above_normal"
            && j.original.priority != ABOVE_NORMAL_PRIORITY_CLASS.0
        {
            j.applied_priority = Some(ABOVE_NORMAL_PRIORITY_CLASS.0);
            j.changes
                .push("游戏优先级 → AboveNormal（待测候选）".into());
        }
        if let Some(sets) = desired_sets {
            if sets != j.original.cpu_sets {
                j.applied_cpu_sets = Some(sets);
                j.changes
                    .push("游戏 CPU Sets → 每物理核一个逻辑线程（待测候选）".into());
            }
        }
        // 在首个系统写入之前保存恢复信息，即使中途退出仍可恢复。
        persist(&j)?;
        if let Some(p) = j.applied_priority {
            unsafe { SetPriorityClass(h.0, PROCESS_CREATION_FLAGS(p)) }
                .map_err(|e| e.to_string())?;
            if unsafe { GetPriorityClass(h.0) } != p {
                return Err("优先级读回不一致".into());
            }
        }
        if let Some(ref sets) = j.applied_cpu_sets {
            unsafe { SetProcessDefaultCpuSets(h.0, Some(sets)) }
                .ok()
                .map_err(|e| e.to_string())?;
            if raw_sets(h.0)? != *sets {
                return Err("CPU Sets 读回不一致".into());
            }
        }
        Ok(())
    })();
    if let Err(e) = result {
        let recovery = restore_sync();
        *LAST_ERRORS.lock() = vec![format!("应用失败: {e}")];
        if let Err(r) = recovery {
            LAST_ERRORS.lock().push(format!("恢复失败: {r}"));
        }
        return Err(LAST_ERRORS.lock().join("；"));
    }
    LAST_ERRORS.lock().clear();
    Ok(session_status())
}

/// 恢复只触及本会话实际改过且仍保持候选值的字段；外部修改视为冲突。
fn restore_sync() -> Result<(), String> {
    let pending = JOURNAL.lock().clone()?;
    let Some(mut j) = pending else {
        return Ok(());
    };
    let result: Result<(), String> = (|| {
        // 直接查询原 PID，枚举失败或拒绝访问不等于已退出。
        let write = j.applied_priority.is_some() || j.applied_cpu_sets.is_some();
        let rights = PROCESS_QUERY_INFORMATION
            | if write {
                PROCESS_SET_INFORMATION
            } else {
                PROCESS_ACCESS_RIGHTS(0)
            };
        let h = match unsafe { OpenProcess(rights, false, j.pid) } {
            Ok(handle) => ProcessHandle(handle),
            Err(error) if error.code() == windows::core::HRESULT::from_win32(87) => return Ok(()),
            Err(error) => return Err(format!("无法核验待恢复进程: {error}")),
        };
        if created(h.0)? != j.original.created_ticks {
            return Ok(());
        }
        let mut exit_code = 0;
        unsafe { GetExitCodeProcess(h.0, &mut exit_code) }.map_err(|e| e.to_string())?;
        if exit_code != 259 {
            return Ok(());
        }
        if let Some(applied) = j.applied_priority {
            let current = unsafe { GetPriorityClass(h.0) };
            if current != applied && current != j.original.priority {
                return Err("优先级已被其他程序修改，保留恢复记录，未覆盖新设置".into());
            }
            if current != j.original.priority {
                unsafe { SetPriorityClass(h.0, PROCESS_CREATION_FLAGS(j.original.priority)) }
                    .map_err(|e| e.to_string())?;
            }
            if unsafe { GetPriorityClass(h.0) } != j.original.priority {
                return Err("恢复优先级后读回不一致".into());
            }
            j.applied_priority = None;
            persist(&j)?;
        }
        if let Some(ref applied) = j.applied_cpu_sets {
            let current = raw_sets(h.0)?;
            if current != *applied && current != j.original.cpu_sets {
                return Err("CPU Sets 已被其他程序修改，保留恢复记录，未覆盖新设置".into());
            }
            if current != j.original.cpu_sets {
                unsafe { SetProcessDefaultCpuSets(h.0, Some(&j.original.cpu_sets)) }
                    .ok()
                    .map_err(|e| e.to_string())?;
            }
            if raw_sets(h.0)? != j.original.cpu_sets {
                return Err("恢复 CPU Sets 后读回不一致".into());
            }
            j.applied_cpu_sets = None;
            persist(&j)?;
        }
        Ok(())
    })();
    if let Err(e) = result {
        j.state = "restore_failed".into();
        persist(&j)?;
        *LAST_ERRORS.lock() = vec![e.clone()];
        return Err(e);
    }
    let archived = data_dir()?.join(format!("session-{}.json", j.id));
    j.state = "restored".into();
    atomic_write(
        &archived,
        &serde_json::to_vec_pretty(&j).map_err(|e| e.to_string())?,
    )?;
    fs::remove_file(journal_path()?).map_err(|e| e.to_string())?;
    *JOURNAL.lock() = Ok(None);
    LAST_ERRORS.lock().clear();
    // 自动规则的运行权交还用户，避免恢复后立即被旧规则重新改动。
    Ok(())
}
#[tauri::command]
pub async fn tn_stop_session() -> Result<SessionStatus, String> {
    let _op = OPERATIONS.lock().await;
    if crate::benchmark::is_capture_active() {
        return Err("采集期间请保持会话不变，先取消或等待采集完成".into());
    }
    restore_sync()?;
    Ok(session_status())
}
pub fn recover_on_startup() {
    if let Err(e) = restore_sync() {
        tracing::error!("永劫会话恢复失败: {e}");
    }
}
pub fn restore_on_exit() -> Result<(), String> {
    let _op = OPERATIONS
        .try_lock()
        .map_err(|_| "会话操作尚未完成，请稍后退出")?;
    restore_sync()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn atomic_replace_preserves_complete_bytes() {
        let dir = std::env::temp_dir().join(format!("tn-atomic-{}", new_id()));
        fs::create_dir_all(&dir).unwrap();
        let p = dir.join("state.json");
        atomic_write(&p, b"old").unwrap();
        atomic_write(&p, b"new complete bytes").unwrap();
        assert_eq!(fs::read(&p).unwrap(), b"new complete bytes");
        fs::remove_dir_all(&dir).unwrap();
    }
    #[test]
    fn game_identity_is_exact() {
        assert!(is_game_name("NarakaBladepoint.exe"));
        assert!(!is_game_name("NarakaBladepoint.exe.fake"));
        assert!(!is_game_name("LauncherGame.exe"));
    }
}
