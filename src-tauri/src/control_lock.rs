//! GUI 与 CLI 共用内核文件占用；进程退出自动释放，不以 PID 文件判断锁是否有效。
use std::{
    fs::{File, OpenOptions},
    os::windows::fs::OpenOptionsExt,
};

pub struct ControllerLock {
    _file: File,
}
impl ControllerLock {
    pub fn acquire() -> Result<Self, String> {
        let path = crate::performance::data_dir()?.join("controller.lock");
        let file = OpenOptions::new().read(true).write(true).create(true)
            .share_mode(0).open(path)
            .map_err(|e| if e.raw_os_error() == Some(32) {
                "另一 Task Nexus 界面或 CLI 正在使用此数据目录；请先退出该控制器。采集取消请用 capture cancel --id <运行编号>".to_string()
            } else { format!("无法占用控制器锁: {e}") })?;
        Ok(Self { _file: file })
    }
}
