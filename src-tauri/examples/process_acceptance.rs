//! 只对本例程创建的子进程验证 Windows 控制与恢复，不接触用户应用或游戏。
use serde_json::json;
use std::os::windows::process::CommandExt;
use std::{fs, process::Command, time::Duration};
use task_nexus_lib::{
    cpu_sets,
    governor::{priority_value, ProcessControl},
    performance,
};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    if std::env::args().any(|arg| arg == "--worker") {
        std::thread::sleep(Duration::from_secs(120));
        return Ok(());
    }
    let child = Command::new(std::env::current_exe()?)
        .arg("--worker")
        .creation_flags(0x08000000)
        .spawn()?;
    let mut child = scopeguard::guard(child, |mut child| {
        let _ = child.kill();
        let _ = child.wait();
    });
    let control = ProcessControl::open(child.id())?;
    let original = control.read()?;
    control.set_priority_raw(priority_value("AboveNormal")?)?;
    assert_eq!(control.read()?.priority, priority_value("AboveNormal")?);
    control.set_priority_raw(original.priority)?;
    let single_core = original.affinity & original.affinity.wrapping_neg();
    control.set_hard_affinity(single_core)?;
    assert_eq!(control.read()?.affinity, single_core);
    control.set_hard_affinity(original.affinity)?;
    let logical_core = single_core.trailing_zeros();
    cpu_sets::set_process_cpu_sets(child.id(), vec![logical_core])?;
    assert_eq!(
        cpu_sets::get_process_cpu_sets(child.id())?,
        vec![logical_core]
    );
    control.set_cpu_sets(&original.cpu_sets)?;
    let cpu_limit = match control.set_cpu_limit(Some(50)) {
        Ok(()) => {
            assert_eq!(control.read_cpu_limit()?, Some(50));
            control.set_cpu_limit(original.cpu_limit)?;
            assert_eq!(control.read_cpu_limit()?, original.cpu_limit);
            "passed".to_string()
        }
        Err(e) => format!("not_verified: {e}"),
    };
    let restored = control.read()?;
    assert_eq!(restored.priority, original.priority);
    assert_eq!(restored.affinity, original.affinity);
    assert_eq!(restored.cpu_sets, original.cpu_sets);
    child.kill()?;
    child.wait()?;
    assert!(!control.is_alive()?);
    assert!(control
        .set_priority_raw(priority_value("AboveNormal")?)
        .is_err());
    let directory = std::env::current_dir()?
        .join("..")
        .join("artifacts")
        .join("acceptance");
    fs::create_dir_all(&directory)?;
    let path = directory.join(format!("process-{}.json", performance::new_id()));
    let report = json!({"status":"passed", "scope":"owned_fixture_process_only", "priority_roundtrip":"passed", "affinity_roundtrip":"passed", "cpu_sets_roundtrip":"passed", "cpu_limit_roundtrip":cpu_limit,"exited_process_rejected":"passed", "game_acceptance":"not_run"});
    fs::write(&path, serde_json::to_vec_pretty(&report)?)?;
    println!("{}\n{}", report, path.display());
    Ok(())
}
