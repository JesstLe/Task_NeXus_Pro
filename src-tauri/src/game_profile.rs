//! 游戏文件事务：差异预览、写前备份、并发校验和可恢复回滚。
use crate::performance::{atomic_write, data_dir, new_id, now_seconds, running_games};
use once_cell::sync::Lazy;
use parking_lot::Mutex;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs,
    path::{Path, PathBuf},
};

static FILE_OPERATIONS: Lazy<Mutex<()>> = Lazy::new(|| Mutex::new(()));
#[derive(Clone, Serialize, Deserialize, Debug)]
pub struct Change {
    pub field: String,
    pub before: Value,
    pub after: Value,
}
#[derive(Clone, Deserialize)]
pub struct ProfileRequest {
    pub path: String,
    pub preset: String,
    pub fps_cap: Option<u32>,
    pub expected_hash: Option<String>,
}
#[derive(Serialize)]
pub struct GameProfilePreview {
    pub path: String,
    pub preset: String,
    pub original_hash: String,
    pub changes: Vec<Change>,
    pub warnings: Vec<String>,
}
#[derive(Clone, Serialize, Deserialize, Debug)]
pub struct GameProfileReceipt {
    pub backup_id: String,
    pub path: String,
    pub changes: Vec<Change>,
    pub applied_hash: String,
    pub restored: bool,
    pub created_at: u64,
    pub original_hash: String,
    pub state: String,
}
pub fn sha256(bytes: &[u8]) -> String {
    hex::encode(Sha256::digest(bytes))
}
fn backup_dir() -> Result<PathBuf, String> {
    let p = data_dir()?.join("game-backups");
    fs::create_dir_all(&p).map_err(|e| e.to_string())?;
    Ok(p)
}
fn validate_path(path: &str) -> Result<PathBuf, String> {
    let p = fs::canonicalize(path).map_err(|e| format!("游戏配置路径不可用: {e}"))?;
    if p.file_name().and_then(|s| s.to_str()) != Some("QualitySettingsData.txt") {
        return Err("请选择 QualitySettingsData.txt".into());
    }
    if fs::metadata(&p).map_err(|e| e.to_string())?.len() > 2 * 1024 * 1024 {
        return Err("配置文件超过合理大小".into());
    }
    Ok(p)
}
fn read_json(bytes: &[u8]) -> Result<Value, String> {
    let text = std::str::from_utf8(bytes)
        .map_err(|_| "游戏配置不是 UTF-8")?
        .trim_start_matches('\u{feff}');
    let value: Value =
        serde_json::from_str(text).map_err(|e| format!("游戏配置 JSON 无效: {e}"))?;
    if !value
        .get("l22SystemQualitySetting")
        .is_some_and(Value::is_object)
        || !value
            .get("l22GraphicQualityLevel")
            .is_some_and(Value::is_object)
    {
        return Err("不是受支持的永劫画质配置".into());
    }
    Ok(value)
}
fn change(
    data: &mut Value,
    pointer: &str,
    after: Value,
    changes: &mut Vec<Change>,
) -> Result<(), String> {
    let value = data
        .pointer_mut(pointer)
        .ok_or_else(|| format!("当前版本缺少字段 {pointer}，未猜测或添加"))?;
    if value.is_boolean() != after.is_boolean() || value.is_number() != after.is_number() {
        return Err(format!("字段类型变化: {pointer}"));
    }
    if *value != after {
        changes.push(Change {
            field: pointer.into(),
            before: value.clone(),
            after: after.clone(),
        });
        *value = after;
    }
    Ok(())
}
fn plan(
    bytes: &[u8],
    preset: &str,
    fps_cap: Option<u32>,
) -> Result<(Vec<u8>, Vec<Change>, Vec<String>), String> {
    if !matches!(preset, "latency" | "competitive") {
        return Err("未知画质候选".into());
    }
    if let Some(cap) = fps_cap {
        if !(30..=1000).contains(&cap) {
            return Err("帧率上限范围为 30–1000；留空表示不限".into());
        }
    }
    let mut data = read_json(bytes)?;
    let mut changes = vec![];
    let system = "/l22SystemQualitySetting/";
    // 仅提出可预览的配置候选；Reflex 的游戏层映射未经确认，保留原值。
    for (key, value) in [
        ("vSyncCount", json!(0)),
        ("motionBlurEnabled", json!(false)),
        ("enableDlssG", json!(false)),
        ("raytracingEnabled", json!(false)),
        (
            "frameRateLimit",
            json!(fps_cap.map(|v| v as i64).unwrap_or(-1)),
        ),
    ] {
        change(&mut data, &format!("{system}{key}"), value, &mut changes)?;
    }
    for key in [
        "enbaleFSR3FrameInterpolation",
        "enableFSR3FrameInterpolation",
        "enableFsr3FrameInterpolation",
    ] {
        let p = format!("{system}{key}");
        if data.pointer(&p).is_some() {
            change(&mut data, &p, json!(false), &mut changes)?;
        }
    }
    if data.pointer("/l22SystemQualitySetting/xefgMode").is_some() {
        change(
            &mut data,
            "/l22SystemQualitySetting/xefgMode",
            json!(0),
            &mut changes,
        )?;
    }
    if preset == "competitive" {
        // 只降低已存在的耗时特效，保留分辨率、缩放、纹理和抗锯齿，避免将画面退化当作算法收益。
        for key in [
            "m_visualEffectsQualityLevel",
            "m_shadowQualityLevel",
            "m_LightingQualityLevel",
            "m_volumetricLightLevel",
            "m_cloudQualityLevel",
            "m_aoLevel",
            "m_SSRLevel",
        ] {
            let p = format!("/l22GraphicQualityLevel/{key}");
            if data.pointer(&p).is_some() {
                change(&mut data, &p, json!(0), &mut changes)?;
            }
        }
        // 自定义预设值由旧版已实现的画质编辑器定义；保留原 preset，防止枚举版本不一致。
    }
    let warnings = vec![
        "保留 Reflex 原值；游戏配置与 SDK 的枚举映射尚未独立证实".into(),
        "未修改分辨率、渲染比例、启动线程数或游戏二进制".into(),
    ];
    let mut output = serde_json::to_vec(&data).map_err(|e| e.to_string())?;
    if bytes.starts_with(&[0xEF, 0xBB, 0xBF]) {
        let mut with_bom = vec![0xEF, 0xBB, 0xBF];
        with_bom.append(&mut output);
        output = with_bom;
    }
    Ok((output, changes, warnings))
}
#[tauri::command]
pub fn tn_preview_game_profile(request: ProfileRequest) -> Result<GameProfilePreview, String> {
    let path = validate_path(&request.path)?;
    let bytes = fs::read(&path).map_err(|e| e.to_string())?;
    let (_, changes, warnings) = plan(&bytes, &request.preset, request.fps_cap)?;
    Ok(GameProfilePreview {
        path: path.to_string_lossy().into(),
        preset: request.preset,
        original_hash: sha256(&bytes),
        changes,
        warnings,
    })
}
fn write_receipt(receipt: &GameProfileReceipt) -> Result<(), String> {
    atomic_write(
        &backup_dir()?.join(format!("{}.json", receipt.backup_id)),
        &serde_json::to_vec_pretty(receipt).map_err(|e| e.to_string())?,
    )
}
fn require_game_closed() -> Result<(), String> {
    if !running_games().is_empty() {
        return Err("请先退出永劫无间，防止覆盖游戏正在保存的配置".into());
    }
    Ok(())
}
#[tauri::command]
pub fn tn_apply_game_profile(request: ProfileRequest) -> Result<GameProfileReceipt, String> {
    let _lock = FILE_OPERATIONS.lock();
    require_game_closed()?;
    let path = validate_path(&request.path)?;
    let original = fs::read(&path).map_err(|e| e.to_string())?;
    let original_hash = sha256(&original);
    if request.expected_hash.as_deref() != Some(original_hash.as_str()) {
        return Err("文件已变化或尚未预览，请重新预览后再应用".into());
    }
    let (output, changes, _) = plan(&original, &request.preset, request.fps_cap)?;
    if changes.is_empty() {
        return Err("当前文件已经符合该候选，无需写入".into());
    }
    let mut receipt = GameProfileReceipt {
        backup_id: new_id(),
        path: path.to_string_lossy().into(),
        changes,
        applied_hash: sha256(&output),
        restored: false,
        created_at: now_seconds(),
        original_hash,
        state: "prepared".into(),
    };
    // 日志和字节备份先落盘；崩溃后依然可以判断替换是否发生。
    atomic_write(
        &backup_dir()?.join(format!("{}.original", receipt.backup_id)),
        &original,
    )?;
    write_receipt(&receipt)?;
    require_game_closed()?;
    if sha256(&fs::read(&path).map_err(|e| e.to_string())?) != receipt.original_hash {
        return Err("写入前文件再次变化，已保留备份，未覆盖".into());
    }
    atomic_write(&path, &output)?;
    if sha256(&fs::read(&path).map_err(|e| e.to_string())?) != receipt.applied_hash {
        return Err("写入后校验失败，备份已保留".into());
    }
    receipt.state = "applied".into();
    write_receipt(&receipt)?;
    Ok(receipt)
}
fn receipt_for(id: &str) -> Result<GameProfileReceipt, String> {
    if id.is_empty() || !id.bytes().all(|b| b.is_ascii_digit() || b == b'-') {
        return Err("无效备份编号".into());
    }
    serde_json::from_slice(
        &fs::read(backup_dir()?.join(format!("{id}.json"))).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())
}
#[tauri::command]
pub fn tn_restore_game_profile(backup_id: String) -> Result<GameProfileReceipt, String> {
    let _lock = FILE_OPERATIONS.lock();
    require_game_closed()?;
    let mut receipt = receipt_for(&backup_id)?;
    let path = validate_path(&receipt.path)?;
    let original =
        fs::read(backup_dir()?.join(format!("{backup_id}.original"))).map_err(|e| e.to_string())?;
    if sha256(&original) != receipt.original_hash {
        return Err("备份内容校验失败，拒绝恢复".into());
    }
    let current_hash = sha256(&fs::read(&path).map_err(|e| e.to_string())?);
    if current_hash != receipt.applied_hash && current_hash != receipt.original_hash {
        return Err("游戏配置存在后续修改；未覆盖。请保留现文件，再手动处理备份".into());
    }
    if current_hash != receipt.original_hash {
        require_game_closed()?;
        if sha256(&fs::read(&path).map_err(|e| e.to_string())?) != current_hash {
            return Err("恢复前文件再次变化，未覆盖".into());
        }
        atomic_write(&path, &original)?;
    }
    if sha256(&fs::read(&path).map_err(|e| e.to_string())?) != receipt.original_hash {
        return Err("恢复后校验失败".into());
    }
    receipt.restored = true;
    receipt.state = "restored".into();
    write_receipt(&receipt)?;
    Ok(receipt)
}
#[tauri::command]
pub fn tn_list_game_backups() -> Result<Vec<GameProfileReceipt>, String> {
    let mut receipts = vec![];
    for entry in fs::read_dir(backup_dir()?).map_err(|e| e.to_string())? {
        let p = entry.map_err(|e| e.to_string())?.path();
        if p.extension().and_then(|e| e.to_str()) == Some("json") {
            let r: GameProfileReceipt =
                serde_json::from_slice(&fs::read(&p).map_err(|e| e.to_string())?)
                    .map_err(|e| format!("备份记录损坏 {}: {e}", p.display()))?;
            receipts.push(r);
        }
    }
    receipts.sort_by(|a, b| b.created_at.cmp(&a.created_at));
    Ok(receipts)
}

/// 兼容旧画质编辑命令：同样提供原件备份并禁止游戏运行中直写。
pub fn guarded_legacy_write(path: &Path, bytes: &[u8]) -> Result<(), String> {
    let _lock = FILE_OPERATIONS.lock();
    require_game_closed()?;
    let file_name = path
        .file_name()
        .and_then(|p| p.to_str())
        .ok_or("无效文件名")?;
    if !matches!(file_name, "boot.config" | "QualitySettingsData.txt") {
        return Err("不支持的游戏配置文件".into());
    }
    let original = fs::read(path).map_err(|e| e.to_string())?;
    let id = new_id();
    let legacy_dir = backup_dir()?.join("legacy");
    fs::create_dir_all(&legacy_dir).map_err(|e| e.to_string())?;
    let backup = legacy_dir.join(format!("legacy-{id}-{file_name}"));
    atomic_write(&backup, &original)?;
    atomic_write(&backup.with_extension("metadata.json"), &serde_json::to_vec_pretty(&json!({"path":path,"original_hash":sha256(&original),"applied_hash":sha256(bytes),"backup":backup})).map_err(|e| e.to_string())?)?;
    require_game_closed()?;
    if fs::read(path).map_err(|e| e.to_string())? != original {
        return Err("游戏文件已变化，未覆盖".into());
    }
    atomic_write(path, bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn source() -> Vec<u8> {
        serde_json::to_vec(&json!({"custom_unknown":{"keep":7}, "preset":3,"l22GraphicQualityLevel":{"m_shadowQualityLevel":2,"m_textureQualityLevel":2},"l22SystemQualitySetting":{"reflexMode":1,"vSyncCount":1,"motionBlurEnabled":true,"enableDlssG":true,"raytracingEnabled":true,"frameRateLimit":120,"enbaleFSR3FrameInterpolation":true,"xefgMode":2,"resolutionWidth":1920,"resolutionHeight":1080,"renderScale":1.0}})).unwrap()
    }
    #[test]
    fn plan_preserves_unknown_and_resolution_disables_generated_frames() {
        let (bytes, changes, _) = plan(&source(), "competitive", Some(180)).unwrap();
        let v: Value = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(v["custom_unknown"]["keep"], 7);
        assert_eq!(v["l22SystemQualitySetting"]["resolutionWidth"], 1920);
        assert_eq!(v["l22SystemQualitySetting"]["reflexMode"], 1);
        assert_eq!(
            v["l22SystemQualitySetting"]["enbaleFSR3FrameInterpolation"],
            false
        );
        assert_eq!(v["l22SystemQualitySetting"]["enableDlssG"], false);
        assert_eq!(v["l22SystemQualitySetting"]["frameRateLimit"], 180);
        assert_eq!(v["l22GraphicQualityLevel"]["m_textureQualityLevel"], 2);
        assert!(changes.len() > 5);
    }
    #[test]
    fn reject_unknown_schema_and_invalid_cap() {
        assert!(plan(b"{}", "latency", None).is_err());
        assert!(plan(&source(), "latency", Some(0)).is_err());
        assert!(plan(&source(), "magical", None).is_err());
    }
    #[test]
    fn preserve_bom_and_idempotent_patch() {
        let mut src = vec![0xEF, 0xBB, 0xBF];
        src.extend(source());
        let (first, _, _) = plan(&src, "latency", None).unwrap();
        assert!(first.starts_with(&[0xEF, 0xBB, 0xBF]));
        let (_, changes, _) = plan(&first, "latency", None).unwrap();
        assert!(changes.is_empty());
    }
}
