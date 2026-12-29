//! Governor Engine - 进程管理核心
//!
//! Windows 进程控制。自动调度持有原进程句柄并校验创建时间。

use crate::{AppError, AppResult, PriorityLevel, ProcessInfo};
use once_cell::sync::Lazy;
use parking_lot::RwLock;
use std::collections::HashMap;

#[cfg(windows)]
use windows::Win32::System::JobObjects::*;
#[cfg(windows)]
use windows::{Win32::Foundation::*, Win32::System::ProcessStatus::*, Win32::System::Threading::*};

/// 上一次的 CPU 时间记录 (用于计算 CPU 增量)
static LAST_CPU_TIMES: Lazy<RwLock<HashMap<u32, (u64, u64)>>> =
    Lazy::new(|| RwLock::new(HashMap::new()));

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct ProcessIdentity {
    pub pid: u32,
    pub created_at: u64,
}

#[cfg(windows)]
struct OwnedJob(isize);

#[cfg(windows)]
impl Drop for OwnedJob {
    fn drop(&mut self) {
        unsafe {
            let _ = CloseHandle(HANDLE(self.0 as *mut core::ffi::c_void));
        }
    }
}

#[cfg(windows)]
static CPU_LIMIT_JOBS: Lazy<RwLock<HashMap<ProcessIdentity, OwnedJob>>> =
    Lazy::new(|| RwLock::new(HashMap::new()));

#[derive(Debug, Clone)]
pub struct ProcessControlState {
    pub priority: u32,
    pub affinity: u64,
    pub system_affinity: u64,
    pub cpu_sets: Vec<u32>,
    /// 仅记录 Task NeXus 自己拥有的 Job 上限，绝不修改其他 Job。
    pub cpu_limit: Option<u32>,
}

/// 自动调度期间持有同一个内核进程对象的句柄。
/// 以整数保存句柄所有权，便于转移且不向调用方暴露原始 HANDLE。
#[cfg(windows)]
pub struct ProcessControl {
    handle: isize,
    pub identity: ProcessIdentity,
}

#[cfg(windows)]
impl Drop for ProcessControl {
    fn drop(&mut self) {
        unsafe {
            let _ = CloseHandle(self.handle());
        }
    }
}

#[cfg(windows)]
fn creation_time(handle: HANDLE) -> Result<u64, String> {
    let mut creation = FILETIME::default();
    let mut exit = FILETIME::default();
    let mut kernel = FILETIME::default();
    let mut user = FILETIME::default();
    unsafe { GetProcessTimes(handle, &mut creation, &mut exit, &mut kernel, &mut user) }
        .map_err(|e| format!("读取进程创建时间失败: {}", e))?;
    Ok(((creation.dwHighDateTime as u64) << 32) | creation.dwLowDateTime as u64)
}

#[cfg(windows)]
pub fn process_creation_time(pid: u32) -> Result<u64, String> {
    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
            .map_err(|e| format!("读取进程身份失败: {}", e))?;
        let result = creation_time(handle);
        let _ = CloseHandle(handle);
        result
    }
}

#[cfg(windows)]
impl ProcessControl {
    pub fn open(pid: u32) -> Result<Self, String> {
        unsafe {
            let handle = OpenProcess(
                PROCESS_QUERY_INFORMATION
                    | PROCESS_SET_INFORMATION
                    | PROCESS_SET_LIMITED_INFORMATION
                    | PROCESS_SYNCHRONIZE,
                false,
                pid,
            )
            .map_err(|e| format!("无法打开进程 {}: {}", pid, e))?;
            match creation_time(handle) {
                Ok(created_at) => Ok(Self {
                    handle: handle.0 as isize,
                    identity: ProcessIdentity { pid, created_at },
                }),
                Err(error) => {
                    let _ = CloseHandle(handle);
                    Err(error)
                }
            }
        }
    }

    fn handle(&self) -> HANDLE {
        HANDLE(self.handle as *mut core::ffi::c_void)
    }

    pub fn is_alive(&self) -> Result<bool, String> {
        unsafe {
            match WaitForSingleObject(self.handle(), 0) {
                WAIT_OBJECT_0 => Ok(false),
                WAIT_TIMEOUT => Ok(true),
                _ => Err(format!(
                    "读取进程存活状态失败: {}",
                    windows::core::Error::from_win32()
                )),
            }
        }
    }

    fn validate(&self) -> Result<(), String> {
        if !self.is_alive()? || creation_time(self.handle())? != self.identity.created_at {
            return Err("原进程已结束或创建时间不一致，未修改其他进程".into());
        }
        Ok(())
    }

    pub fn read(&self) -> Result<ProcessControlState, String> {
        self.validate()?;
        unsafe {
            let priority = GetPriorityClass(self.handle());
            if priority == 0 {
                return Err(format!(
                    "读取优先级失败: {}",
                    windows::core::Error::from_win32()
                ));
            }
            let mut affinity = 0;
            let mut system_affinity = 0;
            GetProcessAffinityMask(self.handle(), &mut affinity, &mut system_affinity)
                .map_err(|e| format!("读取硬亲和性失败: {}", e))?;
            Ok(ProcessControlState {
                priority,
                affinity: affinity as u64,
                system_affinity: system_affinity as u64,
                cpu_sets: crate::cpu_sets::get_raw_cpu_sets(self.handle())?,
                cpu_limit: read_owned_cpu_limit(self.identity)?,
            })
        }
    }

    pub fn set_priority_raw(&self, priority: u32) -> Result<(), String> {
        self.validate()?;
        unsafe {
            SetPriorityClass(self.handle(), PROCESS_CREATION_FLAGS(priority))
                .map_err(|e| format!("设置优先级失败: {}", e))?;
            if GetPriorityClass(self.handle()) != priority {
                return Err("优先级读回不一致".into());
            }
        }
        Ok(())
    }

    pub fn set_hard_affinity(&self, mask: u64) -> Result<(), String> {
        self.validate()?;
        unsafe {
            if GetActiveProcessorGroupCount() != 1 {
                return Err("旧硬亲和性接口不支持多处理器组，未修改".into());
            }
            let mut current = 0;
            let mut system = 0;
            GetProcessAffinityMask(self.handle(), &mut current, &mut system)
                .map_err(|e| e.to_string())?;
            if mask == 0 || mask & !(system as u64) != 0 {
                return Err("核心掩码为空或包含不存在的核心".into());
            }
            SetProcessAffinityMask(self.handle(), mask as usize)
                .map_err(|e| format!("设置硬亲和性失败: {}", e))?;
            GetProcessAffinityMask(self.handle(), &mut current, &mut system)
                .map_err(|e| e.to_string())?;
            if current as u64 != mask {
                return Err("硬亲和性读回不一致".into());
            }
        }
        Ok(())
    }

    pub fn set_cpu_sets(&self, ids: &[u32]) -> Result<(), String> {
        self.validate()?;
        crate::cpu_sets::set_raw_cpu_sets(self.handle(), ids)
    }

    /// 手动应用保存的软亲和性时，仍使用同一个进程句柄。
    pub fn set_logical_cpu_sets(&self, core_ids: &[u32]) -> Result<(), String> {
        let ids = crate::cpu_sets::logical_to_cpu_set_ids(core_ids)?;
        self.set_cpu_sets(&ids)
    }

    /// 从已持有的进程对象读取路径，避免枚举后 PID 重用导致误改其他程序。
    pub fn executable_path(&self) -> Result<String, String> {
        self.validate()?;
        let mut buffer = vec![0u16; 32768];
        let mut length = buffer.len() as u32;
        unsafe {
            QueryFullProcessImageNameW(
                self.handle(),
                PROCESS_NAME_WIN32,
                windows::core::PWSTR(buffer.as_mut_ptr()),
                &mut length,
            )
        }
        .map_err(|e| format!("读取进程路径失败: {}", e))?;
        Ok(String::from_utf16_lossy(&buffer[..length as usize]))
    }

    pub fn set_cpu_limit(&self, percent: Option<u32>) -> Result<(), String> {
        self.validate()?;
        update_owned_cpu_limit(self.identity, percent)
    }

    pub fn read_cpu_limit(&self) -> Result<Option<u32>, String> {
        read_owned_cpu_limit(self.identity)
    }

    /// Job 可能因子进程而存续；原进程结束后仍通过已拥有的句柄
    /// 恢复其 CPU 上限，避免限制残留在子进程上。
    pub fn restore_exited_cpu_limit(&self, percent: Option<u32>) -> Result<(), String> {
        let mut jobs = CPU_LIMIT_JOBS.write();
        if let Some(job) = jobs.get(&self.identity) {
            write_job_limit(HANDLE(job.0 as *mut core::ffi::c_void), percent)?;
            if percent.is_none() {
                jobs.remove(&self.identity);
            }
        }
        Ok(())
    }
}

#[cfg(windows)]
pub fn priority_value(name: &str) -> Result<u32, String> {
    let value = match PriorityLevel::from_str(name) {
        Some(PriorityLevel::Idle) => IDLE_PRIORITY_CLASS,
        Some(PriorityLevel::BelowNormal) => BELOW_NORMAL_PRIORITY_CLASS,
        Some(PriorityLevel::Normal) => NORMAL_PRIORITY_CLASS,
        Some(PriorityLevel::AboveNormal) => ABOVE_NORMAL_PRIORITY_CLASS,
        Some(PriorityLevel::High) => HIGH_PRIORITY_CLASS,
        Some(PriorityLevel::RealTime) => REALTIME_PRIORITY_CLASS,
        None => return Err(format!("未知优先级: {}", name)),
    };
    Ok(value.0)
}

#[cfg(windows)]
fn read_owned_cpu_limit(identity: ProcessIdentity) -> Result<Option<u32>, String> {
    let jobs = CPU_LIMIT_JOBS.read();
    match jobs.get(&identity) {
        None => Ok(None),
        Some(job) => read_job_limit(HANDLE(job.0 as *mut core::ffi::c_void)),
    }
}

#[cfg(windows)]
fn read_job_limit(job: HANDLE) -> Result<Option<u32>, String> {
    let mut info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION::default();
    unsafe {
        QueryInformationJobObject(
            job,
            JobObjectCpuRateControlInformation,
            &mut info as *mut _ as *mut core::ffi::c_void,
            std::mem::size_of_val(&info) as u32,
            None,
        )
    }
    .map_err(|e| format!("读取 CPU 上限失败: {}", e))?;
    if info.ControlFlags.0 == 0 {
        return Ok(None);
    }
    if info.ControlFlags
        != (JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP)
    {
        return Err("应用 Job 的 CPU 控制策略已被其他操作修改".into());
    }
    Ok(Some(unsafe { info.Anonymous.CpuRate } / 100))
}

#[cfg(windows)]
fn write_job_limit(job: HANDLE, percent: Option<u32>) -> Result<(), String> {
    let mut info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION::default();
    if let Some(value) = percent {
        info.ControlFlags =
            JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP;
        info.Anonymous.CpuRate = value * 100;
    }
    unsafe {
        SetInformationJobObject(
            job,
            JobObjectCpuRateControlInformation,
            &info as *const _ as *const core::ffi::c_void,
            std::mem::size_of_val(&info) as u32,
        )
    }
    .map_err(|e| format!("写入 CPU 上限失败: {}", e))?;
    if read_job_limit(job)? != percent {
        return Err("CPU 上限读回不一致".into());
    }
    Ok(())
}

#[cfg(windows)]
fn update_owned_cpu_limit(identity: ProcessIdentity, percent: Option<u32>) -> Result<(), String> {
    if percent.is_some_and(|p| !(1..=100).contains(&p)) {
        return Err("CPU 上限必须为 1-100".into());
    }
    unsafe {
        let process = OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA | PROCESS_TERMINATE,
            false,
            identity.pid,
        )
        .map_err(|e| format!("打开 CPU 上限目标失败: {}", e))?;
        let _process_guard = scopeguard::guard(process, |h| {
            let _ = CloseHandle(h);
        });
        if creation_time(process)? != identity.created_at {
            return Err("CPU 上限目标的 PID 已被重用".into());
        }
        let mut jobs = CPU_LIMIT_JOBS.write();
        if !jobs.contains_key(&identity) {
            if percent.is_none() {
                return Ok(());
            }
            // 不在继承限制未知的第三方 Job 上继续叠加配额。
            let mut in_job = BOOL::default();
            IsProcessInJob(process, HANDLE::default(), &mut in_job).map_err(|e| e.to_string())?;
            if in_job.as_bool() {
                return Err("目标已属于其他 Job，未添加 CPU 上限".into());
            }
            let job = CreateJobObjectW(None, None).map_err(|e| e.to_string())?;
            let owned = OwnedJob(job.0 as isize);
            AssignProcessToJobObject(job, process)
                .map_err(|e| format!("分配 CPU 上限 Job 失败: {}", e))?;
            jobs.insert(identity, owned);
        }
        let job = HANDLE(jobs[&identity].0 as *mut core::ffi::c_void);
        write_job_limit(job, percent)?;
        // Windows 不能将运行中的进程从 Job 分离，保留已经清空上限的自有 Job。
        // 后续复用它，避免每次策略变化都再加入嵌套 Job。
        Ok(())
    }
}

/// 启用进程的调试权限 (SeDebugPrivilege)
/// 这允许管理员账户下的进程访问任何其他进程的句柄
#[cfg(windows)]
pub fn enable_debug_privilege() -> AppResult<()> {
    use windows::Win32::Security::*;
    use windows::Win32::System::Threading::*;

    unsafe {
        let mut token_handle = HANDLE::default();
        if OpenProcessToken(
            GetCurrentProcess(),
            TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
            &mut token_handle,
        )
        .is_err()
        {
            return Err(AppError::SystemError("OpenProcessToken failed".to_string()));
        }

        let mut luid = LUID::default();
        let privilege_name = windows::core::w!("SeDebugPrivilege");
        if LookupPrivilegeValueW(None, privilege_name, &mut luid).is_err() {
            let _ = CloseHandle(token_handle);
            return Err(AppError::SystemError(
                "LookupPrivilegeValue failed".to_string(),
            ));
        }

        let mut tp = TOKEN_PRIVILEGES {
            PrivilegeCount: 1,
            Privileges: [LUID_AND_ATTRIBUTES {
                Luid: luid,
                Attributes: SE_PRIVILEGE_ENABLED,
            }],
        };

        if AdjustTokenPrivileges(token_handle, false, Some(&mut tp), 0, None, None).is_err() {
            let _ = CloseHandle(token_handle);
            return Err(AppError::SystemError(
                "AdjustTokenPrivileges failed".to_string(),
            ));
        }

        let _ = CloseHandle(token_handle);
        tracing::info!("Successfully enabled SeDebugPrivilege");
        Ok(())
    }
}

#[cfg(not(windows))]
pub fn enable_debug_privilege() -> AppResult<()> {
    Ok(())
}

// ============================================================================
// 进程快照
// ============================================================================

/// 获取所有进程快照
///
/// 使用 sysinfo crate 获取进程列表，避免直接调用复杂的 NtQuerySystemInformation
/// 这是一个权衡：sysinfo 内部也使用高效的系统调用，但 API 更安全
#[cfg(windows)]
pub async fn get_process_snapshot() -> AppResult<Vec<ProcessInfo>> {
    use sysinfo::{ProcessesToUpdate, System, Users};

    tokio::task::spawn_blocking(|| {
        let mut sys = System::new();
        let users = Users::new_with_refreshed_list(); // Load users
        sys.refresh_processes(ProcessesToUpdate::All);

        let mut processes = Vec::new();
        let mut new_cpu_times = HashMap::new();

        for (pid, process) in sys.processes() {
            let pid_u32 = pid.as_u32();
            let name = process.name().to_string_lossy().to_string();

            // CPU & Memory
            let cpu_usage = process.cpu_usage();
            let memory = process.memory();

            // Priority & Affinity (WinAPI)
            let (priority, affinity_mask) =
                get_process_details(pid_u32).unwrap_or(("Normal".to_string(), 0));
            // Convert affinity mask to string
            let cpu_affinity = if affinity_mask == 0 {
                "All".to_string()
            } else {
                format!("{:#x}", affinity_mask)
            };

            // User Name
            let user = match process.user_id() {
                Some(uid) => users
                    .get_user_by_id(uid)
                    .map(|u| u.name().to_string())
                    .unwrap_or_else(|| "Unknown".to_string()),
                None => "System".to_string(),
            };

            // Path
            let path = process
                .exe()
                .map(|p| p.to_string_lossy().to_string())
                .unwrap_or_default();

            // Thread Count (Placeholder as sysinfo/WinAPI simple call missing in this legacy func)
            let thread_count = 0;

            // Record CPU time for incremental calc (legacy)
            new_cpu_times.insert(pid_u32, (process.run_time(), 0));

            // Parent PID for tree view
            let parent_pid = process.parent().map(|p| p.as_u32());

            processes.push(ProcessInfo {
                pid: pid_u32,
                parent_pid,
                name,
                cpu_usage,
                memory_usage: memory, // map memory -> memory_usage
                priority,
                cpu_affinity, // map affinity -> cpu_affinity
                thread_count,
                user,
                path,
            });
        }

        *LAST_CPU_TIMES.write() = new_cpu_times;

        // Sort by CPU desc
        processes.sort_by(|a, b| {
            b.cpu_usage
                .partial_cmp(&a.cpu_usage)
                .unwrap_or(std::cmp::Ordering::Equal)
        });

        Ok(processes)
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}

#[cfg(not(windows))]
pub async fn get_process_snapshot() -> AppResult<Vec<ProcessInfo>> {
    Ok(vec![])
}

/// 获取进程详细信息 (优先级和亲和性)
#[cfg(windows)]
fn get_process_details(pid: u32) -> Option<(String, u64)> {
    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, false, pid).ok()?;

        // 获取优先级
        let priority_class = GetPriorityClass(handle);
        let priority = if priority_class == IDLE_PRIORITY_CLASS.0 {
            "Idle"
        } else if priority_class == BELOW_NORMAL_PRIORITY_CLASS.0 {
            "BelowNormal"
        } else if priority_class == NORMAL_PRIORITY_CLASS.0 {
            "Normal"
        } else if priority_class == ABOVE_NORMAL_PRIORITY_CLASS.0 {
            "AboveNormal"
        } else if priority_class == HIGH_PRIORITY_CLASS.0 {
            "High"
        } else if priority_class == REALTIME_PRIORITY_CLASS.0 {
            "RealTime"
        } else {
            "Normal"
        };

        // 获取亲和性
        let mut process_mask: usize = 0;
        let mut system_mask: usize = 0;
        let _ = GetProcessAffinityMask(handle, &mut process_mask, &mut system_mask);

        let _ = CloseHandle(handle);

        Some((priority.to_string(), process_mask as u64))
    }
}

// ============================================================================
// 进程控制
// ============================================================================

/// 设置进程优先级
#[cfg(windows)]
pub async fn set_priority(pid: u32, level: PriorityLevel) -> AppResult<()> {
    tokio::task::spawn_blocking(move || unsafe {
        let handle = OpenProcess(PROCESS_SET_INFORMATION, false, pid)
            .map_err(|_| AppError::ProcessNotFound(pid))?;
        let _handle_guard = scopeguard::guard(handle, |h| {
            let _ = CloseHandle(h);
        });

        let priority_class = match level {
            PriorityLevel::Idle => IDLE_PRIORITY_CLASS,
            PriorityLevel::BelowNormal => BELOW_NORMAL_PRIORITY_CLASS,
            PriorityLevel::Normal => NORMAL_PRIORITY_CLASS,
            PriorityLevel::AboveNormal => ABOVE_NORMAL_PRIORITY_CLASS,
            PriorityLevel::High => HIGH_PRIORITY_CLASS,
            PriorityLevel::RealTime => REALTIME_PRIORITY_CLASS,
        };

        SetPriorityClass(handle, priority_class)
            .map_err(|e| AppError::SystemError(format!("SetPriorityClass failed: {}", e)))?;

        Ok(())
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}

#[cfg(windows)]
pub async fn set_cpu_rate_limit(pid: u32, percent: u32) -> AppResult<()> {
    tokio::task::spawn_blocking(move || {
        let identity = ProcessIdentity {
            pid,
            created_at: process_creation_time(pid).map_err(AppError::SystemError)?,
        };
        update_owned_cpu_limit(identity, Some(percent)).map_err(AppError::SystemError)
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}

#[cfg(windows)]
pub async fn clear_cpu_rate_limit(pid: u32) -> AppResult<()> {
    tokio::task::spawn_blocking(move || {
        let identity = ProcessIdentity {
            pid,
            created_at: process_creation_time(pid).map_err(AppError::SystemError)?,
        };
        update_owned_cpu_limit(identity, None).map_err(AppError::SystemError)
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}
#[cfg(not(windows))]
pub async fn set_priority(_pid: u32, _level: PriorityLevel) -> AppResult<()> {
    Err(AppError::SystemError("仅支持 Mindows".to_string()))
}

/// 结束进程
#[cfg(windows)]
pub async fn kill_process(pid: u32) -> AppResult<()> {
    tokio::task::spawn_blocking(move || unsafe {
        let handle = OpenProcess(PROCESS_TERMINATE, false, pid)
            .map_err(|_| AppError::ProcessNotFound(pid))?;

        if TerminateProcess(handle, 1).is_err() {
            let _ = CloseHandle(handle);
            return Err(AppError::SystemError("TerminateProcess failed".to_string()));
        }

        let _ = CloseHandle(handle);
        tracing::info!("Terminated PID {}", pid);
        Ok(())
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}

#[cfg(not(windows))]
pub async fn kill_process(_pid: u32) -> AppResult<()> {
    Err(AppError::SystemError("仅支持 Windows".to_string()))
}

/// 仅设置进程亲和性；CPU 活跃度不能确定游戏主线程身份。
#[cfg(windows)]
pub async fn set_affinity(
    pid: u32,
    mask: u64,
    mode: &str,
    primary_core: Option<u32>,
) -> AppResult<()> {
    let mode = mode.to_string();
    tokio::task::spawn_blocking(move || {
        if !["dynamic", "static", "d2", "d3"].contains(&mode.as_str()) {
            return Err(AppError::SystemError(format!("未知亲和性模式: {}", mode)));
        }
        if mask == 0 {
            return Err(AppError::SystemError("核心掩码不能为空".into()));
        }
        if let Some(core) = primary_core {
            if core >= 64 || mask & (1u64 << core) == 0 {
                return Err(AppError::SystemError("指定核心不在进程掩码内".into()));
            }
            if mode != "static" {
                return Err(AppError::SystemError(
                    "不能凭 CPU 负载推断主线程；请使用显式线程 ID".into(),
                ));
            }
        }
        let process = ProcessControl::open(pid).map_err(AppError::SystemError)?;
        let original = process.read().map_err(AppError::SystemError)?;
        let mut final_mask = mask;
        match mode.as_str() {
            "static" => final_mask = 1u64 << primary_core.unwrap_or(mask.trailing_zeros()),
            "d2" if mask.count_ones() > 4 => {
                let topology =
                    crate::hardware_topology::get_cpu_topology().map_err(AppError::SystemError)?;
                let mut physical = HashMap::<usize, usize>::new();
                let mut seen = 0u64;
                for core in topology {
                    if core.id < 64 && mask & (1u64 << core.id) != 0 {
                        seen |= 1u64 << core.id;
                        physical
                            .entry(core.physical_id)
                            .and_modify(|id| *id = (*id).min(core.id))
                            .or_insert(core.id);
                    }
                }
                if seen != mask {
                    return Err(AppError::SystemError(
                        "拓扑未覆盖全部所选核心，未执行 SMT 过滤".into(),
                    ));
                }
                final_mask = physical.values().fold(0, |acc, core| acc | (1u64 << core));
            }
            "d3" if mask & 1 != 0 && mask & !1 != 0 => final_mask = mask & !1,
            _ => {}
        }
        process
            .set_hard_affinity(final_mask)
            .map_err(AppError::SystemError)?;
        if mode != "dynamic" {
            if let Err(error) = process.set_priority_raw(HIGH_PRIORITY_CLASS.0) {
                let rollback = process.set_hard_affinity(original.affinity);
                return Err(AppError::SystemError(format!(
                    "{}; 亲和性恢复结果: {:?}",
                    error, rollback
                )));
            }
        }
        Ok(())
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}
#[cfg(not(windows))]
pub async fn set_affinity(
    _pid: u32,
    _mask: u64,
    _mode: &str,
    _primary_core: Option<u32>,
) -> AppResult<()> {
    Err(AppError::SystemError("仅支持 Windows".to_string()))
}

/// 计算亲和性掩码
pub fn calculate_affinity_mask(cores: &[u32]) -> u64 {
    let mut mask = 0u64;
    for &core in cores {
        if core < 64 {
            mask |= 1u64 << core;
        }
    }
    mask
}

// ============================================================================
// 内存管理
// ============================================================================

/// 清理单个进程的工作集内存
#[cfg(windows)]
pub async fn trim_memory(pid: u32) -> AppResult<u64> {
    tokio::task::spawn_blocking(move || {
        unsafe {
            let handle = OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, false, pid)
                .map_err(|_| AppError::ProcessNotFound(pid))?;

            // 获取清理前的工作集大小
            let mut mem_counters: PROCESS_MEMORY_COUNTERS = std::mem::zeroed();
            mem_counters.cb = std::mem::size_of::<PROCESS_MEMORY_COUNTERS>() as u32;

            let before = if GetProcessMemoryInfo(handle, &mut mem_counters, mem_counters.cb).is_ok()
            {
                mem_counters.WorkingSetSize
            } else {
                0
            };

            // 清空工作集
            if EmptyWorkingSet(handle).is_err() {
                let _ = CloseHandle(handle);
                return Err(AppError::SystemError("EmptyWorkingSet failed".to_string()));
            }

            // 获取清理后的工作集大小
            let after = if GetProcessMemoryInfo(handle, &mut mem_counters, mem_counters.cb).is_ok()
            {
                mem_counters.WorkingSetSize
            } else {
                0
            };

            let _ = CloseHandle(handle);

            let freed = if before > after { before - after } else { 0 };
            tracing::info!("Trimmed {} bytes from PID {}", freed, pid);

            Ok(freed as u64)
        }
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}

#[cfg(not(windows))]
pub async fn trim_memory(_pid: u32) -> AppResult<u64> {
    Err(AppError::SystemError("仅支持 Windows".to_string()))
}

/// 清理系统内存 (所有后台进程)
#[cfg(windows)]
pub async fn clear_system_memory() -> AppResult<serde_json::Value> {
    use sysinfo::{ProcessesToUpdate, System};

    tokio::task::spawn_blocking(|| {
        let sys_mem_before = sysinfo::System::new_all();
        let available_before = sys_mem_before.available_memory();

        let mut sys = System::new();
        sys.refresh_processes(ProcessesToUpdate::All);

        let mut trimmed_count = 0u32;
        let mut _total_freed = 0u64;

        // 获取前台窗口进程 (避免清理)
        let foreground_pid = get_foreground_window_pid().unwrap_or(0);
        let current_pid = std::process::id();

        for (pid, process) in sys.processes() {
            let pid_u32 = pid.as_u32();

            // 跳过前台进程和自身
            if pid_u32 == foreground_pid || pid_u32 == current_pid {
                continue;
            }

            // 只清理内存 > 50MB 的进程 (与 JS 版本一致)
            if process.memory() < 50 * 1024 * 1024 {
                continue;
            }

            if let Ok(freed) = trim_memory_sync(pid_u32) {
                trimmed_count += 1;
                _total_freed += freed;
            }
        }

        let sys_mem_after = sysinfo::System::new_all();
        let available_after = sys_mem_after.available_memory();
        let freed_mb = if available_after > available_before {
            (available_after - available_before) / 1024 / 1024
        } else {
            0
        };

        tracing::info!(
            "Cleared memory: {} processes trimmed, ~{}MB freed",
            trimmed_count,
            freed_mb
        );

        // 如果可用内存仍然较低或者用户设置了 Standby 清理，则尝试清理备用列表
        // 注意：这需要更高权限，通常需要 SeProfileSingleProcessPrivilege
        let _ = purge_standby_list();

        Ok(serde_json::json!({
            "success": true,
            "freedMB": freed_mb,
            "processesTrimed": trimmed_count,
            "message": if freed_mb > 0 {
                format!("已释放 {} MB 内存 (含备用列表流量化)", freed_mb)
            } else {
                "内存已优化".to_string()
            }
        }))
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}

/// 清理系统备用列表 (Standby List)
#[cfg(windows)]
fn purge_standby_list() -> Result<(), String> {
    use windows::Win32::System::Memory::*;

    // 手动定义 NT 常量和函数，因为 windows-rs 可能未完全暴露 WDK/Internal API
    const SYSTEM_MEMORY_LIST_INFORMATION: i32 = 80;
    const MEMORY_PURGE_STANDBY_LIST: u32 = 4;

    #[link(name = "ntdll")]
    extern "system" {
        fn NtSetSystemInformation(
            system_information_class: i32,
            system_information: *const std::ffi::c_void,
            system_information_length: u32,
        ) -> i32;
    }

    unsafe {
        // 1. 尝试通过 SetSystemFileCacheSize 清理系统文件缓存和所有进程的工作集
        let _ = SetSystemFileCacheSize(usize::MAX, usize::MAX, 0);

        // 2. 调用 NtSetSystemInformation 清理 Standby List
        let command: u32 = MEMORY_PURGE_STANDBY_LIST;
        let status = NtSetSystemInformation(
            SYSTEM_MEMORY_LIST_INFORMATION,
            &command as *const _ as *const std::ffi::c_void,
            std::mem::size_of::<u32>() as u32,
        );

        if status != 0 {
            return Err(format!(
                "NtSetSystemInformation failed with status: 0x{:X}",
                status
            ));
        }

        Ok(())
    }
}

#[cfg(not(windows))]
pub async fn clear_system_memory() -> AppResult<serde_json::Value> {
    Ok(serde_json::json!({
        "success": false,
        "freedMB": 0,
        "message": "仅支持 Windows"
    }))
}

/// 同步版本的内存清理 (内部使用)
/// 返回 Ok(1) 表示成功清理一个进程，Err 表示失败
#[cfg(windows)]
fn trim_memory_sync(pid: u32) -> Result<u64, ()> {
    unsafe {
        // 需要 PROCESS_SET_QUOTA 权限来调用 EmptyWorkingSet
        let handle = OpenProcess(PROCESS_SET_QUOTA, false, pid).ok().ok_or(())?;
        let result = EmptyWorkingSet(handle);
        let _ = CloseHandle(handle);

        // 返回 1 表示成功执行了一次清理
        if result.is_ok() {
            Ok(1)
        } else {
            Err(())
        }
    }
}

/// 获取前台窗口的进程 ID
#[cfg(windows)]
pub fn get_foreground_window_pid() -> Option<u32> {
    use windows::Win32::UI::WindowsAndMessaging::*;

    unsafe {
        let hwnd = GetForegroundWindow();
        if hwnd.0.is_null() {
            return None;
        }

        let mut pid: u32 = 0;
        GetWindowThreadProcessId(hwnd, Some(&mut pid));
        if pid > 0 {
            Some(pid)
        } else {
            None
        }
    }
}

/// 设置进程亲和性 (Hex Mask String)
#[cfg(windows)]
pub async fn set_process_affinity(pid: u32, affinity_mask: String) -> AppResult<()> {
    tokio::task::spawn_blocking(move || {
        let text = affinity_mask.trim();
        let text = text
            .strip_prefix("0x")
            .or_else(|| text.strip_prefix("0X"))
            .unwrap_or(text);
        let mask = u64::from_str_radix(text, 16)
            .map_err(|e| AppError::SystemError(format!("无效的掩码: {}", e)))?;
        ProcessControl::open(pid)
            .map_err(AppError::SystemError)?
            .set_hard_affinity(mask)
            .map_err(AppError::SystemError)
    })
    .await
    .map_err(|e| AppError::SystemError(e.to_string()))?
}
