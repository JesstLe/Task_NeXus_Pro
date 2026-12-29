//! 线程管理模块 - 线程级亲和性绑定
//!
//! 提供显式线程 ID 的 CPU 核心绑定。CPU 时间只反映负载，不能识别游戏帧线程。
//! 不从负载排行推断线程角色。

use crate::{AppError, AppResult};
use once_cell::sync::Lazy;
use parking_lot::RwLock;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[cfg(windows)]
use windows::Win32::{
    Foundation::CloseHandle,
    System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, Thread32First, Thread32Next, TH32CS_SNAPTHREAD, THREADENTRY32,
    },
    System::Threading::{
        GetThreadTimes, OpenThread, SetThreadAffinityMask, THREAD_QUERY_INFORMATION,
        THREAD_SET_INFORMATION,
    },
};

/// 线程信息
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ThreadInfo {
    /// 线程 ID
    pub tid: u32,
    /// 所属进程 ID
    pub pid: u32,
    /// CPU 时间 (纳秒)
    pub cpu_time_ns: u64,
    /// CPU 使用率 (0-100)
    pub cpu_usage: f32,
    /// 是否是本次采样中 CPU 最忙的线程，不代表主线程或渲染线程
    pub is_heaviest: bool,
}

/// 上次采样的线程 CPU 时间缓存
static THREAD_CPU_CACHE: Lazy<RwLock<HashMap<(u32, u64), (u64, std::time::Instant)>>> =
    Lazy::new(|| RwLock::new(HashMap::new()));

/// 获取进程的所有线程及其 CPU 使用率
#[cfg(windows)]
pub fn get_process_threads(pid: u32) -> AppResult<Vec<ThreadInfo>> {
    use std::mem::size_of;

    let mut threads = Vec::new();

    unsafe {
        // 创建线程快照
        let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
            .map_err(|e| AppError::SystemError(format!("创建线程快照失败: {}", e)))?;

        let mut entry = THREADENTRY32 {
            dwSize: size_of::<THREADENTRY32>() as u32,
            ..Default::default()
        };

        // 遍历所有线程
        if Thread32First(snapshot, &mut entry).is_ok() {
            loop {
                // 只处理目标进程的线程
                if entry.th32OwnerProcessID == pid {
                    let tid = entry.th32ThreadID;

                    // 获取线程 CPU 时间
                    if let Ok((created_at, cpu_time)) = get_thread_cpu_time(tid) {
                        let cpu_usage = calculate_thread_cpu_usage((tid, created_at), cpu_time);

                        threads.push(ThreadInfo {
                            tid,
                            pid,
                            cpu_time_ns: cpu_time,
                            cpu_usage,
                            is_heaviest: false,
                        });
                    }
                }

                entry.dwSize = size_of::<THREADENTRY32>() as u32;
                if Thread32Next(snapshot, &mut entry).is_err() {
                    break;
                }
            }
        }

        let _ = CloseHandle(snapshot);
    }

    // 标记最重线程
    if let Some(max_idx) = threads
        .iter()
        .enumerate()
        .max_by(|(_, a), (_, b)| {
            a.cpu_usage
                .partial_cmp(&b.cpu_usage)
                .unwrap_or(std::cmp::Ordering::Equal)
        })
        .map(|(i, _)| i)
    {
        if threads[max_idx].cpu_usage > 0.1 {
            threads[max_idx].is_heaviest = true;
        }
    }

    // 按 CPU 使用率降序排序
    threads.sort_by(|a, b| {
        b.cpu_usage
            .partial_cmp(&a.cpu_usage)
            .unwrap_or(std::cmp::Ordering::Equal)
    });

    Ok(threads)
}

/// 获取线程的 CPU 时间 (100ns 单位)
#[cfg(windows)]
fn get_thread_cpu_time(tid: u32) -> AppResult<(u64, u64)> {
    use windows::Win32::Foundation::FILETIME;

    unsafe {
        let handle = OpenThread(THREAD_QUERY_INFORMATION, false, tid)
            .map_err(|e| AppError::SystemError(format!("打开线程失败: {}", e)))?;

        let mut creation = FILETIME::default();
        let mut exit = FILETIME::default();
        let mut kernel = FILETIME::default();
        let mut user = FILETIME::default();

        let result = GetThreadTimes(handle, &mut creation, &mut exit, &mut kernel, &mut user);
        let _ = CloseHandle(handle);

        if result.is_err() {
            return Err(AppError::SystemError("获取线程时间失败".into()));
        }

        // 合并 kernel + user 时间
        let kernel_time = ((kernel.dwHighDateTime as u64) << 32) | (kernel.dwLowDateTime as u64);
        let user_time = ((user.dwHighDateTime as u64) << 32) | (user.dwLowDateTime as u64);

        // 转换为纳秒 (FILETIME 是 100ns 单位)
        let created_at = ((creation.dwHighDateTime as u64) << 32) | creation.dwLowDateTime as u64;
        Ok((created_at, (kernel_time + user_time) * 100))
    }
}

/// 计算线程 CPU 使用率 (基于上次采样)
fn calculate_thread_cpu_usage(identity: (u32, u64), current_time: u64) -> f32 {
    let now = std::time::Instant::now();
    let mut cache = THREAD_CPU_CACHE.write();

    cache.retain(|_, (_, seen)| now.duration_since(*seen).as_secs() < 60);
    if let Some((last_time, last_instant)) = cache.get(&identity) {
        let elapsed_ns = now.duration_since(*last_instant).as_nanos() as u64;
        if elapsed_ns > 0 {
            let cpu_time_diff = current_time.saturating_sub(*last_time);
            // CPU 使用率 = (CPU 时间差 / 实际时间差) * 100
            let usage = (cpu_time_diff as f64 / elapsed_ns as f64) * 100.0;
            cache.insert(identity, (current_time, now));
            return usage.min(100.0) as f32;
        }
    }

    // 首次采样，记录但返回 0
    cache.insert(identity, (current_time, now));
    0.0
}

/// 设置线程亲和性
#[cfg(windows)]
pub fn set_thread_affinity(tid: u32, core_mask: u64) -> AppResult<()> {
    if core_mask == 0 {
        return Err(AppError::SystemError("无效的核心掩码".into()));
    }
    unsafe {
        let handle = OpenThread(
            THREAD_QUERY_INFORMATION | THREAD_SET_INFORMATION,
            false,
            tid,
        )
        .map_err(|e| AppError::SystemError(format!("打开线程失败: {}", e)))?;

        let result = SetThreadAffinityMask(handle, core_mask as usize);
        let _ = CloseHandle(handle);

        if result == 0 {
            return Err(AppError::SystemError("设置线程亲和性失败".into()));
        }

        Ok(())
    }
}

/// CPU 时间采样不能确定线程在游戏中的真实职责。
#[cfg(windows)]
pub async fn smart_bind_thread(_pid: u32, _target_core: u32) -> AppResult<u32> {
    Err(AppError::SystemError(
        "无法凭 CPU 采样确认主线程；请明确选择线程 ID，未执行绑定".into(),
    ))
}
#[cfg(not(windows))]
pub fn get_process_threads(_pid: u32) -> AppResult<Vec<ThreadInfo>> {
    Err(AppError::SystemError("仅支持 Windows".into()))
}

#[cfg(not(windows))]
pub fn set_thread_affinity(_tid: u32, _core_mask: u64) -> AppResult<()> {
    Err(AppError::SystemError("仅支持 Windows".into()))
}

#[cfg(not(windows))]
pub async fn smart_bind_thread(_pid: u32, _target_core: u32) -> AppResult<u32> {
    Err(AppError::SystemError("仅支持 Windows".into()))
}
