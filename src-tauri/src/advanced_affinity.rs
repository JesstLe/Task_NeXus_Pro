use tauri::command;

/// 为兼容旧命令保留入口。旧算法依据 300ms 负载猜测主线程、渲染线程，
/// 并在确认绑定结果前返回成功；现在明确拒绝这种不可验证的操作。
#[command]
pub async fn apply_cascading_affinity(_pid: u32, _priority_cores: Vec<u32>) -> Result<(), String> {
    Err("级联绑定尚无可验证的线程身份；请使用显式进程或线程亲和性，未执行修改".into())
}
