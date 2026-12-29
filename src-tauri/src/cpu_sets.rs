use std::collections::HashMap;
use tauri::command;
use windows::Win32::Foundation::*;
use windows::Win32::System::SystemInformation::*;
use windows::Win32::System::Threading::*;

/// 旧界面没有处理器组 ID，必须拒绝有歧义的跨组映射。
pub(crate) fn logical_to_cpu_set_ids(core_ids: &[u32]) -> Result<Vec<u32>, String> {
    if core_ids.is_empty() {
        return Ok(Vec::new());
    }
    let mapping = get_cpu_set_mapping()?;
    let mut ids = core_ids
        .iter()
        .map(|id| {
            mapping
                .get(id)
                .copied()
                .ok_or_else(|| format!("核心 {} 没有有效的 CPU Set ID", id))
        })
        .collect::<Result<Vec<_>, _>>()?;
    ids.sort_unstable();
    ids.dedup();
    Ok(ids)
}

fn get_cpu_set_mapping() -> Result<HashMap<u32, u32>, String> {
    unsafe {
        if GetActiveProcessorGroupCount() != 1 {
            return Err("当前 CPU Sets 接口仅支持单处理器组，未执行修改".into());
        }
        let mut size = 0;
        let first = GetSystemCpuSetInformation(None, 0, &mut size, None, 0);
        let error = GetLastError();
        if !first.as_bool() && error != ERROR_INSUFFICIENT_BUFFER {
            return Err(format!("读取 CPU Sets 大小失败: {:?}", error));
        }
        if size == 0 {
            return Err("系统未返回 CPU Sets".into());
        }
        let mut buffer = vec![0u64; (size as usize + 7) / 8];
        let ptr = buffer.as_mut_ptr() as *mut SYSTEM_CPU_SET_INFORMATION;
        if !GetSystemCpuSetInformation(Some(ptr), size, &mut size, None, 0).as_bool() {
            return Err(format!(
                "读取 CPU Sets 失败: {}",
                windows::core::Error::from_win32()
            ));
        }
        let mut mapping = HashMap::new();
        let mut offset = 0;
        while offset + 8 <= size as usize {
            let record = (buffer.as_ptr() as *const u8).add(offset);
            let record_size = std::ptr::read_unaligned(record as *const u32) as usize;
            if record_size < std::mem::size_of::<SYSTEM_CPU_SET_INFORMATION>()
                || offset + record_size > size as usize
            {
                return Err("CPU Sets 记录长度无效".into());
            }
            let info = std::ptr::read_unaligned(record as *const SYSTEM_CPU_SET_INFORMATION);
            if info.Type == CpuSetInformation {
                let cpu = info.Anonymous.CpuSet;
                if cpu.Group != 0 {
                    return Err("CPU Sets 包含未支持的处理器组".into());
                }
                mapping.insert(cpu.LogicalProcessorIndex as u32, cpu.Id);
            }
            offset += record_size;
        }
        Ok(mapping)
    }
}

/// 空列表是有效状态，不能将 API 错误伪装成空列表。
pub(crate) fn get_raw_cpu_sets(handle: HANDLE) -> Result<Vec<u32>, String> {
    unsafe {
        let mut count = 0;
        let first = GetProcessDefaultCpuSets(handle, None, &mut count);
        let error = GetLastError();
        if !first.as_bool() && error != ERROR_INSUFFICIENT_BUFFER {
            return Err(format!("读取进程 CPU Sets 失败: {:?}", error));
        }
        if count == 0 {
            return Ok(Vec::new());
        }
        for _ in 0..3 {
            let mut ids = vec![0; count as usize];
            if GetProcessDefaultCpuSets(handle, Some(&mut ids), &mut count).as_bool() {
                ids.truncate(count as usize);
                ids.sort_unstable();
                ids.dedup();
                return Ok(ids);
            }
            let error = GetLastError();
            if error != ERROR_INSUFFICIENT_BUFFER {
                return Err(format!("读取进程 CPU Sets 失败: {:?}", error));
            }
        }
        Err("进程 CPU Sets 持续变化，无法获得稳定快照".into())
    }
}

pub(crate) fn set_raw_cpu_sets(handle: HANDLE, ids: &[u32]) -> Result<(), String> {
    unsafe {
        let values = if ids.is_empty() { None } else { Some(ids) };
        if !SetProcessDefaultCpuSets(handle, values).as_bool() {
            return Err(format!(
                "设置 CPU Sets 失败: {}",
                windows::core::Error::from_win32()
            ));
        }
    }
    let mut expected = ids.to_vec();
    expected.sort_unstable();
    expected.dedup();
    if get_raw_cpu_sets(handle)? != expected {
        return Err("CPU Sets 写入后读回不一致".into());
    }
    Ok(())
}

#[command]
pub fn set_process_cpu_sets(pid: u32, core_ids: Vec<u32>) -> Result<(), String> {
    let ids = logical_to_cpu_set_ids(&core_ids)?;
    unsafe {
        let handle = OpenProcess(
            PROCESS_SET_LIMITED_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION,
            false,
            pid,
        )
        .map_err(|e| format!("无法打开进程 {}: {}", pid, e))?;
        let result = set_raw_cpu_sets(handle, &ids);
        let _ = CloseHandle(handle);
        result
    }
}

#[command]
pub fn get_process_cpu_sets(pid: u32) -> Result<Vec<u32>, String> {
    let mapping = get_cpu_set_mapping()?;
    let reverse: HashMap<u32, u32> = mapping.into_iter().map(|(index, id)| (id, index)).collect();
    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
            .map_err(|e| format!("无法打开进程 {}: {}", pid, e))?;
        let result = get_raw_cpu_sets(handle);
        let _ = CloseHandle(handle);
        result?
            .iter()
            .map(|id| {
                reverse
                    .get(id)
                    .copied()
                    .ok_or_else(|| format!("无法映射 CPU Set {}", id))
            })
            .collect()
    }
}
