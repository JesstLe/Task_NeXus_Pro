//! 非游戏验收：真实硬件只读 + 游戏配置副本事务。绝不写安装目录。
use serde_json::json;
use std::fs;
use task_nexus_lib::{game_profile, performance};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let out = std::env::current_dir()?
        .join("..")
        .join("artifacts")
        .join("acceptance")
        .join(performance::new_id());
    fs::create_dir_all(&out)?;
    std::env::set_var("TN_PERFORMANCE_DATA_DIR", &out);
    let rt = tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()?;
    let status = rt.block_on(performance::tn_get_status())?;
    let install = status
        .game_install
        .as_ref()
        .ok_or("未找到已安装的永劫无间")?;
    let original = fs::read(&install.quality_path)?;
    let original_hash = game_profile::sha256(&original);
    let copy = out.join("QualitySettingsData.txt");
    fs::write(&copy, &original)?;
    let request = game_profile::ProfileRequest {
        path: copy.to_string_lossy().into(),
        preset: "latency".into(),
        fps_cap: Some(180),
        expected_hash: None,
    };
    let preview = game_profile::tn_preview_game_profile(request.clone())?;
    assert!(!preview.changes.is_empty());
    assert_eq!(game_profile::sha256(&fs::read(&copy)?), original_hash);
    let mut stale = request.clone();
    stale.expected_hash = Some("stale".into());
    assert!(game_profile::tn_apply_game_profile(stale).is_err());
    assert_eq!(game_profile::sha256(&fs::read(&copy)?), original_hash);
    let mut apply = request;
    apply.expected_hash = Some(preview.original_hash);
    let receipt = game_profile::tn_apply_game_profile(apply)?;
    assert_eq!(
        game_profile::sha256(&fs::read(&copy)?),
        receipt.applied_hash
    );
    let applied = fs::read(&copy)?;
    let mut external = applied.clone();
    external.extend_from_slice(b"\n ");
    fs::write(&copy, &external)?;
    assert!(game_profile::tn_restore_game_profile(receipt.backup_id.clone()).is_err());
    assert_eq!(fs::read(&copy)?, external);
    fs::write(&copy, &applied)?;
    let restored = game_profile::tn_restore_game_profile(receipt.backup_id)?;
    assert!(restored.restored);
    assert_eq!(fs::read(&copy)?, original);
    assert_eq!(
        game_profile::sha256(&fs::read(&install.quality_path)?),
        original_hash
    );
    let rejected = rt.block_on(performance::tn_start_session(performance::SessionRequest {
        pid: std::process::id(),
        preset: "priority_above_normal".into(),
    }));
    assert!(rejected.is_err());
    assert_eq!(performance::session_status().state, "idle");
    let result = json!({"status":"passed", "scope":"non_game_only", "hardware":status,
        "checks":["hardware_read", "game_file_copy_preview", "stale_hash_rejected", "copy_apply_verified", "external_edit_preserved", "byte_exact_restore", "installed_game_unchanged", "non_game_pid_rejected"],
        "original_game_sha256":original_hash,"game_benchmark":"not_run", "artifact_dir":out});
    fs::write(out.join("result.json"), serde_json::to_vec_pretty(&result)?)?;
    println!("{}", serde_json::to_string_pretty(&result)?);
    Ok(())
}
