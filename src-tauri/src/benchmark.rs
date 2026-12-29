//! 可审计的 PresentMon 测量。只读取游戏/系统状态，不注入进程、不修改游戏或调度设置。
//! CSV 是原始证据；标签不代表优化生效，帧时间也不代表输入到光子的延迟。

use chrono::Utc;
use once_cell::sync::Lazy;
use parking_lot::Mutex;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::{Duration, Instant};

const MIN_FRAMES: usize = 120;
const MIN_OBSERVED_SECONDS: f64 = 10.0;
const MAX_CSV_BYTES: u64 = 256 * 1024 * 1024;
const MAX_ROWS: usize = 2_000_000;
const ANALYSIS_VERSION: u32 = 2;
// 2026-10-23 核验的官方 v2.6.0 x64 Console，修复旧版无显示跟踪时的 v2 重复输出。
// 先核对字节，再运行帮助/采集；完整显示事件关联仍须由实际 CSV 证明。
const PRESENTMON_SHA256: &str = "b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af";
static NEXT_ID: AtomicU64 = AtomicU64::new(0);
static CANCEL_REQUESTED: AtomicBool = AtomicBool::new(false);
const CANCELLED: &str = "采集已取消；原始文件保留，不生成成功指标";
const APPLICATION_COLLECTION_WARNING: &str = "本次显式选择 application 采样，已关闭 GPU、显示和帧类型跟踪；仅分析观测到的应用 Present/CPU 间隔，无法区分帧生成，不提供 GPU 用时、显示帧率或端到端输入延迟。";
static CAPTURE: Lazy<Mutex<CaptureStatus>> = Lazy::new(|| Mutex::new(CaptureStatus::default()));

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CaptureRequest {
    pub pid: u32,
    pub duration_seconds: u32,
    pub warmup_seconds: u32,
    pub label: String,
    pub scenario: String,
    #[serde(default)]
    pub collection_mode: Option<String>,
    #[serde(default)]
    pub tool_path: Option<String>,
    #[serde(default)]
    pub game_config_path: Option<String>,
    #[serde(default)]
    pub scenario_evidence_path: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CaptureStatus {
    pub state: String,
    pub capture_id: Option<String>,
    pub started_at: Option<String>,
    pub elapsed_seconds: u32,
    pub remaining_seconds: u32,
    pub benchmark_id: Option<String>,
    pub error: Option<String>,
}

impl Default for CaptureStatus {
    fn default() -> Self {
        Self {
            state: "idle".into(),
            capture_id: None,
            started_at: None,
            elapsed_seconds: 0,
            remaining_seconds: 0,
            benchmark_id: None,
            error: None,
        }
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ProcessSettings {
    pub priority_class: Option<u32>,
    pub affinity_mask: Option<String>,
    pub default_cpu_set_ids: Option<Vec<u32>>,
    pub errors: Vec<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct CaptureContext {
    pub pid: Option<u32>,
    pub process_path: Option<String>,
    pub process_start_time: Option<u64>,
    pub game_exe_sha256: Option<String>,
    pub cpu_name: Option<String>,
    pub logical_cpus: Option<usize>,
    pub total_memory_bytes: Option<u64>,
    pub available_memory_bytes: Option<u64>,
    pub available_memory_bytes_end: Option<u64>,
    pub gpu_adapters: Vec<String>,
    pub gpu_driver_versions: Vec<String>,
    pub os_version: Option<String>,
    pub hardware_fingerprint: Option<String>,
    pub quality_config_path: Option<String>,
    pub quality_config_sha256: Option<String>,
    pub resolution: Option<[u64; 2]>,
    pub graphics_settings: serde_json::Value,
    pub scenario_evidence_sha256: Option<String>,
    pub scenario_verified: bool,
    pub session_snapshot: serde_json::Value,
    pub session_snapshot_end: serde_json::Value,
    pub process_settings: ProcessSettings,
    pub process_settings_end: ProcessSettings,
    pub stable_at_capture_boundaries: bool,
    pub tool_path: Option<String>,
    pub tool_sha256: Option<String>,
    pub tool_version: Option<String>,
    pub session_name: Option<String>,
    pub command_args: Vec<String>,
    pub collection_mode: Option<String>,
    pub duration_seconds: Option<u32>,
    pub warmup_seconds: Option<u32>,
    pub warnings: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameStats {
    pub mean_frame_time_ms: f64,
    pub p50_ms: f64,
    pub p95_ms: f64,
    pub p99_ms: f64,
    pub average_fps: f64,
    pub one_percent_low_fps: f64,
    pub stutter_over_33_3_percent: f64,
    pub stutter_over_50_percent: f64,
}

/// 仅描述主链有效应用帧的 CSV 显示证据，不把 Present/CPU 间隔视为显示或输入延迟。
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct DisplayEvidence {
    pub source: String,
    pub status: String,
    pub displayed_valid_frames: Option<usize>,
    pub not_displayed_valid_frames: Option<usize>,
    pub unresolved_valid_frames: Option<usize>,
    pub all_displayed_time_na: Option<bool>,
}

impl Default for DisplayEvidence {
    fn default() -> Self {
        Self {
            source: "unavailable".into(),
            status: "unavailable".into(),
            displayed_valid_frames: None,
            not_displayed_valid_frames: None,
            unresolved_valid_frames: None,
            all_displayed_time_na: None,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CaptureAnalysis {
    pub analysis_version: u32,
    pub schema: String,
    pub metric_column: String,
    pub metric_definition: String,
    pub application: String,
    pub pid: u32,
    pub swap_chain: String,
    pub total_rows: usize,
    pub selected_rows: usize,
    pub valid_frames: usize,
    pub invalid_frames: usize,
    pub dropped_frames: usize,
    pub generated_frames: usize,
    pub unknown_frame_type_frames: usize,
    pub other_swap_chain_rows: usize,
    pub observed_seconds: Option<f64>,
    pub frame_type_coverage: String,
    #[serde(default)]
    pub display_evidence: DisplayEvidence,
    pub stats: FrameStats,
    pub warnings: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BenchmarkRecord {
    pub id: String,
    pub created_at: String,
    pub label: String,
    pub scenario: String,
    pub source: String,
    pub status: String,
    pub error: Option<String>,
    pub raw_csv_path: String,
    pub metadata_path: String,
    pub csv_sha256: Option<String>,
    pub context: CaptureContext,
    pub analysis: Option<CaptureAnalysis>,
    pub warnings: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PairComparison {
    pub baseline_id: String,
    pub candidate_id: String,
    pub average_fps_change_percent: f64,
    pub p99_change_percent: f64,
    pub one_percent_low_change_percent: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComparisonSummary {
    pub average_fps_change_percent: f64,
    pub p99_change_percent: f64,
    pub one_percent_low_change_percent: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComparisonReport {
    pub strictly_comparable: bool,
    pub matched_recorded_context: bool,
    pub pair_count: usize,
    pub minimum_pairs: usize,
    pub conclusion_allowed: bool,
    pub conclusion: String,
    pub reasons: Vec<String>,
    pub pairs: Vec<PairComparison>,
    pub summary: Option<ComparisonSummary>,
}

fn active(state: &str) -> bool {
    matches!(
        state,
        "preparing" | "warming_up" | "capturing" | "analyzing" | "cancelling"
    )
}

pub fn is_capture_active() -> bool {
    active(&CAPTURE.lock().state)
}

fn check_cancelled() -> Result<(), String> {
    if CANCEL_REQUESTED.load(Ordering::SeqCst) {
        Err(CANCELLED.into())
    } else {
        Ok(())
    }
}

fn validate_text(value: &str, field: &str, max: usize) -> Result<(), String> {
    if value.trim().is_empty() || value.chars().count() > max || value.chars().any(char::is_control)
    {
        return Err(format!("{field}必须为 1–{max} 个不含控制符的字符"));
    }
    Ok(())
}

fn validate_request(request: &CaptureRequest) -> Result<(), String> {
    if request.pid == 0 {
        return Err("请选择正在运行的永劫无间进程".into());
    }
    if !(30..=180).contains(&request.duration_seconds) {
        return Err("采集时长必须为 30–180 秒".into());
    }
    if request.warmup_seconds > 30 {
        return Err("预热时长必须为 0–30 秒".into());
    }
    if !matches!(collection_mode(request), "full" | "application") {
        return Err("采集模式必须为 full 或 application；未指定时使用 full".into());
    }
    validate_text(&request.label, "标签", 80)?;
    validate_text(&request.scenario, "场景", 300)
}

fn collection_mode(request: &CaptureRequest) -> &str {
    request.collection_mode.as_deref().unwrap_or("full")
}

fn record_collection_mode(context: &mut CaptureContext, request: &CaptureRequest) {
    let mode = collection_mode(request);
    context.collection_mode = Some(mode.into());
    if mode == "application" {
        context.warnings.push(APPLICATION_COLLECTION_WARNING.into());
    }
}

fn new_id() -> String {
    format!(
        "{}-{}-{}",
        Utc::now().format("%Y%m%dT%H%M%S%f"),
        std::process::id(),
        NEXT_ID.fetch_add(1, Ordering::Relaxed)
    )
}

fn storage_root() -> Result<PathBuf, String> {
    let root = crate::performance::data_dir()?.join("benchmarks");
    fs::create_dir_all(&root).map_err(|e| format!("无法建立测量目录: {e}"))?;
    Ok(root)
}

fn create_record(
    id: &str,
    label: &str,
    scenario: &str,
    source: &str,
) -> Result<BenchmarkRecord, String> {
    let dir = storage_root()?.join(id);
    fs::create_dir(&dir).map_err(|e| format!("无法建立本次测量目录: {e}"))?;
    Ok(BenchmarkRecord {
        id: id.into(),
        created_at: Utc::now().to_rfc3339(),
        label: label.into(),
        scenario: scenario.into(),
        source: source.into(),
        status: "failed".into(),
        error: Some("记录尚未完成；可能在采集期间退出了程序".into()),
        raw_csv_path: dir.join("raw.csv").to_string_lossy().into_owned(),
        metadata_path: dir.join("record.json").to_string_lossy().into_owned(),
        csv_sha256: None,
        context: CaptureContext::default(),
        analysis: None,
        warnings: vec![],
    })
}

fn save_record(record: &BenchmarkRecord) -> Result<(), String> {
    let path = Path::new(&record.metadata_path);
    let bytes = serde_json::to_vec_pretty(record).map_err(|e| e.to_string())?;
    crate::performance::atomic_write(path, &bytes)
}

fn sha256_file(path: &Path) -> Result<String, String> {
    let mut file = File::open(path).map_err(|e| format!("读取 {} 失败: {e}", path.display()))?;
    let mut hash = Sha256::new();
    let mut buffer = [0u8; 64 * 1024];
    loop {
        let count = file.read(&mut buffer).map_err(|e| e.to_string())?;
        if count == 0 {
            break;
        }
        hash.update(&buffer[..count]);
    }
    Ok(hex::encode(hash.finalize()))
}

fn json_hash(value: &impl Serialize) -> Result<String, String> {
    Ok(hex::encode(Sha256::digest(
        serde_json::to_vec(value).map_err(|e| e.to_string())?,
    )))
}

#[tauri::command]
pub fn tn_capture_status() -> CaptureStatus {
    CAPTURE.lock().clone()
}

#[tauri::command]
pub fn tn_cancel_capture() -> Result<CaptureStatus, String> {
    let mut status = CAPTURE.lock();
    if !active(&status.state) {
        return Err("没有正在运行的采集".into());
    }
    CANCEL_REQUESTED.store(true, Ordering::SeqCst);
    status.state = "cancelling".into();
    Ok(status.clone())
}

#[tauri::command]
pub async fn tn_start_capture(request: CaptureRequest) -> Result<CaptureStatus, String> {
    validate_request(&request)?;
    // 先等待正在执行的会话开始/恢复操作结束，再原子占用采集状态。
    // 此锁只持有至工作线程启动；占位之后会话操作会看到 active 并拒绝变更。
    let _operation = crate::performance::lock_operations().await;
    let session = crate::performance::session_status();
    if session.state != "active" || session.pid != Some(request.pid) {
        return Err("请先为所选游戏进程开始试验会话，再进行采集".into());
    }
    let id = new_id();
    let initial = CaptureStatus {
        state: "preparing".into(),
        capture_id: Some(id.clone()),
        started_at: Some(Utc::now().to_rfc3339()),
        elapsed_seconds: 0,
        remaining_seconds: request.duration_seconds + request.warmup_seconds,
        benchmark_id: None,
        error: None,
    };
    {
        let mut status = CAPTURE.lock();
        if active(&status.state) {
            return Err("已有采集正在运行，请等待其结束".into());
        }
        CANCEL_REQUESTED.store(false, Ordering::SeqCst);
        *status = initial.clone();
    }
    let spawn_result = std::thread::Builder::new()
        .name(format!("tn-capture-{id}"))
        .spawn(move || {
            let result = capture_worker(&id, &request);
            let mut status = CAPTURE.lock();
            status.remaining_seconds = 0;
            match result {
                Ok(record) => {
                    status.state = "completed".into();
                    status.benchmark_id = Some(record.id);
                    status.error = None;
                }
                Err(error) => {
                    status.state = if error == CANCELLED {
                        "cancelled"
                    } else {
                        "failed"
                    }
                    .into();
                    status.benchmark_id = Some(id);
                    status.error = Some(error);
                }
            }
        });
    if let Err(error) = spawn_result {
        let mut status = CAPTURE.lock();
        status.state = "failed".into();
        status.error = Some(format!("无法启动采集工作线程: {error}"));
        return Err(status.error.clone().unwrap_or_default());
    }
    Ok(initial)
}

#[tauri::command]
pub async fn tn_import_capture(
    path: String,
    label: String,
    scenario: String,
) -> Result<BenchmarkRecord, String> {
    validate_text(&label, "标签", 80)?;
    validate_text(&scenario, "场景", 300)?;
    tauri::async_runtime::spawn_blocking(move || {
        let source = fs::canonicalize(&path).map_err(|e| format!("无法读取 CSV: {e}"))?;
        validate_csv_file(&source)?;
        let mut record = create_record(&new_id(), &label, &scenario, "import")?;
        record
            .context
            .warnings
            .push("导入 CSV 没有采集时的机器、游戏版本、分辨率或场景核验，不能严格比较".into());
        fs::copy(&source, &record.raw_csv_path).map_err(|e| format!("无法保留原始 CSV: {e}"))?;
        record.csv_sha256 = Some(sha256_file(Path::new(&record.raw_csv_path))?);
        let result = analyze_csv(Path::new(&record.raw_csv_path), None);
        match result {
            Ok(analysis) => {
                record.analysis = Some(analysis);
                record.status = "completed".into();
                record.error = None;
            }
            Err(error) => {
                record.error = Some(error.clone());
                save_record(&record)?;
                return Err(format!("{error}（原始证据已保存，记录 {}）", record.id));
            }
        }
        save_record(&record)?;
        Ok(record)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn tn_list_benchmarks() -> Result<Vec<BenchmarkRecord>, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let root = storage_root()?;
        let mut records = vec![];
        for entry in fs::read_dir(root).map_err(|e| e.to_string())? {
            let entry = entry.map_err(|e| e.to_string())?;
            if !entry.file_type().map_err(|e| e.to_string())?.is_dir() {
                continue;
            }
            let path = entry.path().join("record.json");
            if !path.exists() {
                continue;
            }
            let bytes = fs::read(&path).map_err(|e| e.to_string())?;
            let record: BenchmarkRecord = serde_json::from_slice(&bytes)
                .map_err(|e| format!("记录 {} 损坏: {e}", path.display()))?;
            records.push(record);
        }
        records.sort_by(|a, b| b.created_at.cmp(&a.created_at));
        Ok(records)
    })
    .await
    .map_err(|e| e.to_string())?
}

fn capture_worker(id: &str, request: &CaptureRequest) -> Result<BenchmarkRecord, String> {
    let mut record = create_record(id, &request.label, &request.scenario, "presentmon_capture")?;
    // 工具缺失等准备失败也保留用户明确选择的模式。
    record_collection_mode(&mut record.context, request);
    save_record(&record)?;
    let result = perform_capture(request, &mut record);
    if Path::new(&record.raw_csv_path).is_file() {
        match sha256_file(Path::new(&record.raw_csv_path)) {
            Ok(hash) => record.csv_sha256 = Some(hash),
            Err(error) => record.warnings.push(error),
        }
    }
    match &result {
        Ok(()) => {
            record.status = "completed".into();
            record.error = None;
        }
        Err(error) => {
            record.status = if error == CANCELLED {
                "cancelled"
            } else {
                "failed"
            }
            .into();
            record.error = Some(error.clone());
        }
    }
    save_record(&record)?;
    result?;
    Ok(record)
}

fn presentmon_path(request: &CaptureRequest) -> Result<PathBuf, String> {
    let mut paths = vec![];
    if let Some(path) = request.tool_path.as_ref().filter(|p| !p.trim().is_empty()) {
        paths.push(PathBuf::from(path));
    } else {
        if let Ok(exe) = std::env::current_exe() {
            if let Some(parent) = exe.parent() {
                paths.push(parent.join("tools/presentmon/PresentMon.exe"));
            }
        }
        if let Ok(cwd) = std::env::current_dir() {
            paths.push(cwd.join("tools/presentmon/PresentMon.exe"));
        }
        // 开发构建的工作区位置，发行版优先使用应用 EXE 旁路径。
        if let Some(root) = Path::new(env!("CARGO_MANIFEST_DIR")).parent() {
            paths.push(root.join("tools/presentmon/PresentMon.exe"));
        }
    }
    for path in paths {
        if !path.is_file() {
            continue;
        }
        let name = path
            .file_name()
            .and_then(|v| v.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        if !name.starts_with("presentmon") || !name.ends_with(".exe") {
            return Err("请选择官方 PresentMon 控制台 EXE".into());
        }
        return fs::canonicalize(path).map_err(|e| e.to_string());
    }
    Err("未找到 PresentMon。请放置官方 2.6.0 控制台工具到 tools/presentmon/PresentMon.exe，或手动选择工具；也可导入现有 CSV".into())
}

fn hidden_command(path: impl AsRef<std::ffi::OsStr>) -> Command {
    let mut command = Command::new(path);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    command
}

// 官方 Console 直接重定向到文件时使用带 BOM 的 UTF-16；不能按 UTF-8 读取后吞掉错误。
fn decode_presentmon_output(bytes: &[u8]) -> String {
    let endian = if bytes.starts_with(&[0xff, 0xfe]) {
        Some(true)
    } else if bytes.starts_with(&[0xfe, 0xff]) {
        Some(false)
    } else {
        None
    };
    if let Some(little_endian) = endian {
        let units: Vec<u16> = bytes[2..]
            .chunks(2)
            .map(|pair| {
                if pair.len() != 2 {
                    return 0xfffd;
                }
                if little_endian {
                    u16::from_le_bytes([pair[0], pair[1]])
                } else {
                    u16::from_be_bytes([pair[0], pair[1]])
                }
            })
            .collect();
        return String::from_utf16_lossy(&units);
    }
    crate::decode_output(bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(bytes))
}

/// 读取工具日志并保留可用诊断文本；原始文件不转码、不覆盖，I/O 失败明确返回。
pub fn read_presentmon_output(path: &Path) -> Result<String, String> {
    fs::read(path)
        .map(|bytes| decode_presentmon_output(&bytes))
        .map_err(|error| format!("读取 PresentMon 日志 {} 失败: {error}", path.display()))
}

fn verify_presentmon(tool: &Path, dir: &Path) -> Result<String, String> {
    if sha256_file(tool)? != PRESENTMON_SHA256 {
        return Err("PresentMon 文件指纹与固定的官方 2.6.0 x64 Console 不符，未执行该文件".into());
    }
    let out_path = dir.join("presentmon-help.stdout.txt");
    let err_path = dir.join("presentmon-help.stderr.txt");
    let mut child = hidden_command(tool)
        .arg("--help")
        .stdout(Stdio::from(
            File::create(&out_path).map_err(|e| e.to_string())?,
        ))
        .stderr(Stdio::from(
            File::create(&err_path).map_err(|e| e.to_string())?,
        ))
        .spawn()
        .map_err(|e| format!("PresentMon 无法启动: {e}"))?;
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) => {}
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(error.to_string());
            }
        }
        if start.elapsed() > Duration::from_secs(5) {
            let _ = child.kill();
            let _ = child.wait();
            return Err("PresentMon --help 超时，未开始采集".into());
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    let text = format!(
        "{}\n{}",
        read_presentmon_output(&out_path)?,
        read_presentmon_output(&err_path)?
    );
    let version = text
        .lines()
        .find(|line| line.contains("PresentMon") && line.contains("2.6.0"))
        .ok_or("需要官方 PresentMon 2.6.0 控制台工具；帮助输出未确认版本")?;
    for required in [
        "--v2_metrics",
        "--track_frame_type",
        "--session_name",
        "--terminate_after_timed",
        "--no_track_display",
        "--no_track_gpu",
        "--no_track_input",
    ] {
        if !text.contains(required) {
            return Err(format!("PresentMon 不支持必要选项 {required}，未开始采集"));
        }
    }
    Ok(version.trim().to_string())
}

fn capture_args(request: &CaptureRequest, csv: &str, session: &str) -> Vec<String> {
    let mut args = vec![
        "--process_id".into(),
        request.pid.to_string(),
        "--output_file".into(),
        csv.into(),
        "--session_name".into(),
        session.into(),
        "--delay".into(),
        request.warmup_seconds.to_string(),
        "--timed".into(),
        request.duration_seconds.to_string(),
        "--terminate_after_timed".into(),
        "--terminate_on_proc_exit".into(),
        "--no_console_stats".into(),
        "--v2_metrics".into(),
        "--qpc_time_ms".into(),
        "--no_track_input".into(),
    ];
    if collection_mode(request) == "application" {
        // 官方要求 no_track_display 同时关闭 GPU/input；input 在两种模式中均已关闭。
        args.extend(["--no_track_display".into(), "--no_track_gpu".into()]);
    } else {
        args.push("--track_frame_type".into());
    }
    args
}

fn stop_args(owned_session: &str) -> Vec<String> {
    vec![
        "--terminate_existing_session".into(),
        "--session_name".into(),
        owned_session.into(),
    ]
}

/// 可供 CLI 复用的采集结果诊断。成功退出不代表已收到目标帧，CSV 是否可分析仍由解析器核验。
pub fn diagnose_capture_output(
    exit_code: Option<i32>,
    stderr: &str,
    csv_path: &Path,
) -> Result<(), String> {
    let excerpt: String = stderr.chars().take(1200).collect();
    let lower = stderr.to_ascii_lowercase();
    let denied = [
        "access denied",
        "access is denied",
        "permission denied",
        "拒绝访问",
        "访问被拒绝",
    ]
    .iter()
    .any(|text| lower.contains(text));
    let trace_failure = lower.contains("failed to start trace session");
    if denied && trace_failure {
        return Err(format!("PresentMon 无法启动 ETW 会话：当前执行上下文访问被拒绝。请在有 ETW 采集权限的正常应用运行上下文重试；仅显示管理员身份不保证受限令牌具备该权限。未修改权限或安全设置。工具退出码 {exit_code:?}；原始错误：{excerpt}"));
    }
    if exit_code != Some(0) {
        let reason = if denied {
            "访问被拒绝（具体操作见原始错误）"
        } else {
            "采集器执行失败"
        };
        return Err(format!(
            "PresentMon {reason}，退出码 {exit_code:?}：{excerpt}"
        ));
    }
    let metadata = match fs::metadata(csv_path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
            return Err("PresentMon 已正常退出，但未生成 CSV：未取得可输出的目标 Present 记录。可能是目标没有产生帧、显示完成事件未能关联，或工具未能创建输出文件；不等于目标一定没有渲染。请核对 PID、采集日志与输出目录，并用独立诊断区分显示跟踪路径；不会自动更换统计口径。".into());
        }
        Err(error) => return Err(format!("无法检查 PresentMon CSV 输出：{error}")),
    };
    if !metadata.is_file() || metadata.len() == 0 {
        return Err("PresentMon 已正常退出，但 CSV 输出为空或不是文件，尚无目标帧证据".into());
    }
    Ok(())
}

/// 只接收当前 worker 生成并启动的 session 名；UI 无法传入要结束的 session。
#[cfg(windows)]
fn stop_owned_capture(
    tool: &Path,
    session: &str,
    dir: &Path,
    child: &mut std::process::Child,
) -> Result<(), String> {
    let stop_result = (|| {
        let mut stopper = hidden_command(tool)
            .args(stop_args(session))
            .stdout(Stdio::from(
                File::create(dir.join("presentmon-stop.stdout.txt")).map_err(|e| e.to_string())?,
            ))
            .stderr(Stdio::from(
                File::create(dir.join("presentmon-stop.stderr.txt")).map_err(|e| e.to_string())?,
            ))
            .spawn()
            .map_err(|e| format!("无法请求结束本次 ETW session: {e}"))?;
        let deadline = Instant::now();
        loop {
            match stopper.try_wait() {
                Ok(Some(status)) if status.success() => break Ok(()),
                Ok(Some(status)) => break Err(format!("本次 ETW session 停止命令失败: {status}")),
                Err(error) => {
                    let _ = stopper.kill();
                    let _ = stopper.wait();
                    break Err(error.to_string());
                }
                Ok(None) => {}
            }
            if deadline.elapsed() > Duration::from_secs(5) {
                let _ = stopper.kill();
                let _ = stopper.wait();
                break Err("本次 ETW session 停止命令超时".into());
            }
            std::thread::sleep(Duration::from_millis(100));
        }
    })();
    let deadline = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => return stop_result,
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(error.to_string());
            }
            Ok(None) => {}
        }
        if deadline.elapsed() > Duration::from_secs(5) {
            let _ = child.kill();
            let _ = child.wait();
            return Err(
                "本次采集器未在停止 session 后退出，已结束自身子进程；session 清理状态未核验"
                    .into(),
            );
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

#[cfg(windows)]
fn perform_capture(request: &CaptureRequest, record: &mut BenchmarkRecord) -> Result<(), String> {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Threading::{
        GetExitCodeProcess, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION,
    };
    check_cancelled()?;
    identify_game(request.pid)?;
    // 保持实际进程对象的只读句柄，避免在准备/采集窗口中 PID 被其他新进程复用。
    let handle = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, request.pid) }
        .map_err(|e| format!("无法保持游戏进程身份: {e}"))?;
    let game_handle = scopeguard::guard(handle, |h| {
        let _ = unsafe { CloseHandle(h) };
    });
    let tool = presentmon_path(request)?;
    let dir = Path::new(&record.metadata_path)
        .parent()
        .ok_or("测量目录无效")?
        .to_path_buf();
    let version = verify_presentmon(&tool, &dir)?;
    check_cancelled()?;
    record.context = collect_context(request)?;
    record.context.tool_path = Some(tool.to_string_lossy().into_owned());
    record.context.tool_sha256 = Some(sha256_file(&tool)?);
    record.context.tool_version = Some(version);
    let session = format!("TaskNexus-{}", record.id);
    record.context.session_name = Some(session.clone());
    let args = capture_args(request, &record.raw_csv_path, &session);
    record.context.command_args = args.clone();
    save_record(record)?;
    check_cancelled()?;
    let mut exit_code = 0u32;
    unsafe { GetExitCodeProcess(*game_handle, &mut exit_code) }.map_err(|e| e.to_string())?;
    if exit_code != 259 {
        return Err("游戏在采集准备阶段已经退出".into());
    }

    let stderr_path = dir.join("presentmon.stderr.txt");
    let mut child = hidden_command(&tool)
        .args(&args)
        .stdout(Stdio::from(
            File::create(dir.join("presentmon.stdout.txt")).map_err(|e| e.to_string())?,
        ))
        .stderr(Stdio::from(
            File::create(&stderr_path).map_err(|e| e.to_string())?,
        ))
        .spawn()
        .map_err(|e| format!("启动 PresentMon 失败: {e}"))?;
    let start = Instant::now();
    let total = request.warmup_seconds + request.duration_seconds;
    let exit_status = loop {
        if CANCEL_REQUESTED.load(Ordering::SeqCst) {
            if let Err(error) = stop_owned_capture(&tool, &session, &dir, &mut child) {
                record.warnings.push(error);
            }
            return Err(CANCELLED.into());
        }
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) => {}
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("读取 PresentMon 状态失败: {error}"));
            }
        }
        let elapsed = start.elapsed().as_secs() as u32;
        {
            let mut status = CAPTURE.lock();
            status.state = if elapsed < request.warmup_seconds {
                "warming_up"
            } else {
                "capturing"
            }
            .into();
            status.elapsed_seconds = elapsed;
            status.remaining_seconds = total.saturating_sub(elapsed);
        }
        if elapsed > total + 30 {
            if let Err(error) = stop_owned_capture(&tool, &session, &dir, &mut child) {
                record.warnings.push(error);
            }
            return Err("PresentMon 超时，未生成有效测量；请检查原始日志".into());
        }
        std::thread::sleep(Duration::from_millis(250));
    };
    check_cancelled()?;
    let stderr = read_presentmon_output(&stderr_path)?;
    diagnose_capture_output(exit_status.code(), &stderr, Path::new(&record.raw_csv_path))?;
    if start.elapsed().as_secs_f64() + 2.0 < total as f64 {
        return Err("采集提前结束，未覆盖请求时长；游戏可能已退出".into());
    }
    CAPTURE.lock().state = "analyzing".into();
    unsafe { GetExitCodeProcess(*game_handle, &mut exit_code) }.map_err(|e| e.to_string())?;
    if exit_code != 259 {
        return Err("游戏已退出，未把采集结果记为完整运行".into());
    }
    verify_capture_end(request, &mut record.context)?;
    let analysis = analyze_csv(Path::new(&record.raw_csv_path), Some(request.pid))?;
    check_cancelled()?;
    let sampled_seconds = analysis.stats.mean_frame_time_ms * analysis.valid_frames as f64 / 1000.0;
    if analysis
        .observed_seconds
        .unwrap_or(0.0)
        .min(sampled_seconds)
        < request.duration_seconds as f64 * 0.9
    {
        return Err("主交换链的实际样本时长不足请求时长的 90%，请在稳定游戏场景重测".into());
    }
    record.analysis = Some(analysis);
    Ok(())
}

#[cfg(not(windows))]
fn perform_capture(_request: &CaptureRequest, _record: &mut BenchmarkRecord) -> Result<(), String> {
    Err("实时 PresentMon 采集仅支持 Windows；仍可导入 CSV".into())
}

fn naraka_name(name: &str) -> bool {
    let base = name.rsplit(['/', '\\']).next().unwrap_or(name);
    matches!(
        base.to_ascii_lowercase().as_str(),
        "narakabladepoint.exe" | "naraka.exe"
    )
}

#[cfg(windows)]
fn identify_game(pid: u32) -> Result<(PathBuf, u64), String> {
    let mut system = sysinfo::System::new();
    system.refresh_processes(sysinfo::ProcessesToUpdate::Some(&[sysinfo::Pid::from_u32(
        pid,
    )]));
    let process = system
        .process(sysinfo::Pid::from_u32(pid))
        .ok_or("所选游戏进程不存在或已经退出")?;
    if !naraka_name(&process.name().to_string_lossy()) {
        return Err("只允许采集 NarakaBladepoint.exe / Naraka.exe".into());
    }
    let path = fs::canonicalize(process.exe().ok_or("无法读取游戏进程实际 EXE 路径")?)
        .map_err(|e| e.to_string())?;
    if !path.is_file() || !naraka_name(&path.to_string_lossy()) {
        return Err("游戏进程路径与进程名称不匹配".into());
    }
    let stem = path
        .file_stem()
        .and_then(|v| v.to_str())
        .ok_or("游戏 EXE 文件名无效")?;
    let data = path
        .parent()
        .ok_or("游戏目录无效")?
        .join(format!("{stem}_Data"));
    if !data.is_dir() {
        return Err("所选 EXE 旁缺少对应的 Naraka 游戏数据目录，无法确认游戏安装路径".into());
    }
    Ok((path, process.start_time()))
}

#[cfg(windows)]
fn read_process_settings(pid: u32) -> ProcessSettings {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Threading::*;
    let mut result = ProcessSettings::default();
    unsafe {
        let handle = match OpenProcess(
            PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION,
            false,
            pid,
        ) {
            Ok(handle) => handle,
            Err(error) => {
                result.errors.push(format!("进程设置不可读取: {error}"));
                return result;
            }
        };
        let priority = GetPriorityClass(handle);
        if priority != 0 {
            result.priority_class = Some(priority);
        } else {
            result.errors.push("无法读取进程优先级".into());
        }
        let mut process_mask = 0usize;
        let mut system_mask = 0usize;
        if GetProcessAffinityMask(handle, &mut process_mask, &mut system_mask).is_ok() {
            result.affinity_mask = Some(format!("0x{process_mask:X}"));
        } else {
            result.errors.push("无法读取进程亲和性".into());
        }
        let mut required = 0u32;
        let first = GetProcessDefaultCpuSets(handle, None, &mut required);
        if required == 0 && first.as_bool() {
            result.default_cpu_set_ids = Some(vec![]);
        } else if required > 0 && required <= 65536 {
            let mut sets = vec![0u32; required as usize];
            if GetProcessDefaultCpuSets(handle, Some(&mut sets), &mut required).as_bool() {
                sets.truncate(required as usize);
                sets.sort_unstable();
                result.default_cpu_set_ids = Some(sets);
            } else {
                result.errors.push("无法读取进程 CPU Sets".into());
            }
        } else {
            result.errors.push("无法读取进程 CPU Sets".into());
        }
        let _ = CloseHandle(handle);
    }
    result
}

#[cfg(windows)]
fn gpu_adapters() -> Vec<String> {
    use winreg::{
        enums::{HKEY_LOCAL_MACHINE, KEY_READ},
        RegKey,
    };
    let mut result = vec![];
    if let Ok(root) = RegKey::predef(HKEY_LOCAL_MACHINE)
        .open_subkey_with_flags(r"SYSTEM\CurrentControlSet\Control\Video", KEY_READ)
    {
        for id in root.enum_keys().flatten() {
            if let Ok(key) = root.open_subkey_with_flags(format!(r"{id}\0000"), KEY_READ) {
                if let Ok(description) = key.get_value::<String, _>("DriverDesc") {
                    let version = key
                        .get_value::<String, _>("DriverVersion")
                        .unwrap_or_else(|_| "未记录驱动版本".into());
                    result.push(format!("{description} / {version}"));
                }
            }
        }
    }
    result.sort();
    result.dedup();
    result
}

fn quality_context(path: &Path) -> Result<(String, [u64; 2], serde_json::Value), String> {
    if path
        .file_name()
        .and_then(|v| v.to_str())
        .map(|s| s.eq_ignore_ascii_case("QualitySettingsData.txt"))
        != Some(true)
    {
        return Err("画质证据必须为 QualitySettingsData.txt".into());
    }
    let bytes = fs::read(path).map_err(|e| format!("无法读取画质文件: {e}"))?;
    if bytes.len() > 1024 * 1024 {
        return Err("画质文件过大，未作为上下文使用".into());
    }
    let text = std::str::from_utf8(&bytes)
        .map_err(|e| e.to_string())?
        .trim_start_matches('\u{feff}');
    let json: serde_json::Value =
        serde_json::from_str(text).map_err(|e| format!("画质文件解析失败: {e}"))?;
    let settings = json
        .get("l22SystemQualitySetting")
        .filter(|v| v.is_object())
        .ok_or("画质文件缺少系统设置结构")?;
    if !json
        .get("l22GraphicQualityLevel")
        .map(|v| v.is_object())
        .unwrap_or(false)
    {
        return Err("画质文件缺少画质等级结构".into());
    }
    let width = settings
        .get("resolutionWidth")
        .and_then(|v| v.as_u64())
        .filter(|v| *v > 0)
        .ok_or("画质文件未记录有效宽度")?;
    let height = settings
        .get("resolutionHeight")
        .and_then(|v| v.as_u64())
        .filter(|v| *v > 0)
        .ok_or("画质文件未记录有效高度")?;
    Ok((hex::encode(Sha256::digest(&bytes)), [width, height], json))
}

#[cfg(windows)]
fn collect_context(request: &CaptureRequest) -> Result<CaptureContext, String> {
    let (exe, start) = identify_game(request.pid)?;
    let mut system = sysinfo::System::new();
    system.refresh_cpu_all();
    system.refresh_memory();
    let cpu_name = system.cpus().first().map(|cpu| cpu.brand().to_string());
    let gpus = gpu_adapters();
    let gpu_driver_versions: Vec<String> = gpus
        .iter()
        .filter_map(|value| {
            value
                .split_once(" / ")
                .map(|(_, version)| version.to_string())
        })
        .collect();
    let drivers_known = !gpu_driver_versions.is_empty()
        && gpu_driver_versions
            .iter()
            .all(|v| !v.trim().is_empty() && !v.contains("未记录"));
    let os = sysinfo::System::long_os_version();
    let mut context = CaptureContext {
        pid: Some(request.pid),
        process_path: Some(exe.to_string_lossy().into_owned()),
        process_start_time: Some(start),
        game_exe_sha256: Some(sha256_file(&exe)?),
        cpu_name: cpu_name.clone(),
        logical_cpus: Some(system.cpus().len()),
        total_memory_bytes: Some(system.total_memory()),
        available_memory_bytes: Some(system.available_memory()),
        gpu_adapters: gpus.clone(),
        gpu_driver_versions,
        os_version: os.clone(),
        process_settings: read_process_settings(request.pid),
        session_snapshot: serde_json::to_value(crate::performance::session_status())
            .map_err(|e| e.to_string())?,
        duration_seconds: Some(request.duration_seconds),
        warmup_seconds: Some(request.warmup_seconds),
        ..Default::default()
    };
    record_collection_mode(&mut context, request);
    if cpu_name.is_some()
        && !gpus.is_empty()
        && drivers_known
        && system.total_memory() > 0
        && os.is_some()
    {
        context.hardware_fingerprint = Some(json_hash(&(
            cpu_name,
            system.cpus().len(),
            system.total_memory(),
            gpus,
            os,
        ))?);
    } else {
        context
            .warnings
            .push("硬件或驱动信息不完整，无法核验同机比较".into());
    }
    let stem = exe
        .file_stem()
        .and_then(|v| v.to_str())
        .ok_or("游戏文件名无效")?;
    let automatic = exe
        .parent()
        .ok_or("游戏目录无效")?
        .join(format!("{stem}_Data"))
        .join("QualitySettingsData.txt");
    let quality_path = request
        .game_config_path
        .as_ref()
        .filter(|p| !p.trim().is_empty())
        .map(PathBuf::from)
        .unwrap_or(automatic);
    match quality_context(&quality_path) {
        Ok((hash, resolution, settings)) => {
            context.quality_config_path = Some(
                fs::canonicalize(&quality_path)
                    .map_err(|e| e.to_string())?
                    .to_string_lossy()
                    .into_owned(),
            );
            context.quality_config_sha256 = Some(hash);
            context.resolution = Some(resolution);
            context.graphics_settings = settings;
        }
        Err(error) => context.warnings.push(error),
    }
    if let Some(path) = request
        .scenario_evidence_path
        .as_ref()
        .filter(|p| !p.trim().is_empty())
    {
        match sha256_file(Path::new(path)) {
            Ok(hash) => context.scenario_evidence_sha256 = Some(hash),
            Err(error) => context.warnings.push(error),
        }
    }
    context.warnings.push("场景文字和附加文件仅作记录；ETW 无法证明实际执行同一场景，配置文件也不证明游戏已加载该设置".into());
    context.warnings.push(
        "FrameType 依赖游戏/驱动提供标记；没有标记的插帧不能推断为关闭。本模块不测量输入到光子延迟"
            .into(),
    );
    Ok(context)
}

#[cfg(windows)]
fn verify_capture_end(
    request: &CaptureRequest,
    context: &mut CaptureContext,
) -> Result<(), String> {
    let mut system = sysinfo::System::new();
    system.refresh_memory();
    context.available_memory_bytes_end = Some(system.available_memory());
    let (exe, start) = identify_game(request.pid)?;
    if context.process_start_time != Some(start)
        || context.process_path.as_deref() != Some(exe.to_string_lossy().as_ref())
    {
        return Err("游戏进程身份在采集期间改变，拒绝将数据记为同一次运行".into());
    }
    context.session_snapshot_end =
        serde_json::to_value(crate::performance::session_status()).map_err(|e| e.to_string())?;
    context.process_settings_end = read_process_settings(request.pid);
    let quality_stable = context
        .quality_config_path
        .as_ref()
        .and_then(|path| sha256_file(Path::new(path)).ok())
        == context.quality_config_sha256;
    let executable_stable = Some(sha256_file(&exe)?) == context.game_exe_sha256;
    context.stable_at_capture_boundaries = quality_stable
        && executable_stable
        && context.session_snapshot == context.session_snapshot_end
        && serde_json::to_value(&context.process_settings).ok()
            == serde_json::to_value(&context.process_settings_end).ok();
    if !context.stable_at_capture_boundaries {
        context
            .warnings
            .push("采集前后配置、会话或进程设置变化，不能作为稳定条件的对照样本".into());
    }
    if !context.process_settings.errors.is_empty()
        || !context.process_settings_end.errors.is_empty()
    {
        context.stable_at_capture_boundaries = false;
        context
            .warnings
            .push("部分实际进程设置未能读取，不将标签当作设置已生效证据".into());
    }
    Ok(())
}

fn validate_csv_file(path: &Path) -> Result<(), String> {
    let meta = fs::metadata(path).map_err(|e| format!("CSV 不存在或不可读: {e}"))?;
    if !meta.is_file() || meta.len() == 0 || meta.len() > MAX_CSV_BYTES {
        return Err("CSV 必须为 1 字节至 256 MiB 的普通文件".into());
    }
    Ok(())
}

#[derive(Default)]
struct FrameGroup {
    values: Vec<f64>,
    total: usize,
    invalid: usize,
    dropped: usize,
    generated: usize,
    unknown: usize,
    first_time: Option<f64>,
    last_time: Option<f64>,
    nonmonotonic: bool,
    display_timed: usize,
    display_na: usize,
    display_zero: usize,
}

fn header_index(headers: &[String], name: &str) -> Option<usize> {
    headers.iter().position(|h| h.eq_ignore_ascii_case(name))
}
fn finite_positive(value: &str) -> Option<f64> {
    value
        .trim()
        .parse::<f64>()
        .ok()
        .filter(|v| v.is_finite() && *v > 0.0)
}
fn parse_time(value: &str, scale: f64) -> Option<f64> {
    value
        .trim()
        .parse::<f64>()
        .ok()
        .filter(|v| v.is_finite() && *v >= 0.0)
        .map(|v| v * scale)
}

pub fn analyze_csv(path: &Path, expected_pid: Option<u32>) -> Result<CaptureAnalysis, String> {
    validate_csv_file(path)?;
    let file = File::open(path).map_err(|e| e.to_string())?;
    analyze_reader(file, expected_pid)
}

fn analyze_reader(reader: impl Read, expected_pid: Option<u32>) -> Result<CaptureAnalysis, String> {
    let mut csv = csv::ReaderBuilder::new()
        .trim(csv::Trim::All)
        .flexible(false)
        .from_reader(reader);
    let headers: Vec<String> = csv
        .headers()
        .map_err(|e| format!("CSV 表头无效: {e}"))?
        .iter()
        .map(|h| h.trim_start_matches('\u{feff}').trim().to_string())
        .collect();
    let mut distinct = BTreeSet::new();
    if headers
        .iter()
        .any(|h| !distinct.insert(h.to_ascii_lowercase()))
    {
        return Err("CSV 存在重复表头，无法确定字段语义".into());
    }
    let required = |name: &str| {
        header_index(&headers, name).ok_or_else(|| format!("不支持的 CSV schema：缺少 {name}"))
    };
    let application = required("Application")?;
    let pid_col = required("ProcessID")?;
    let swap = required("SwapChainAddress")?;
    let metric = [
        "CPUFrameTime",
        "FrameTime",
        "MsBetweenAppStart",
        "msBetweenPresents",
    ]
    .iter()
    .find_map(|name| header_index(&headers, name).map(|i| (i, *name)))
    .ok_or(
        "不支持的 CSV schema：需要 FrameTime、CPUFrameTime、MsBetweenAppStart 或 msBetweenPresents",
    )?;
    let is_present = metric.1.eq_ignore_ascii_case("msBetweenPresents");
    let schema = if is_present {
        "present_interval"
    } else {
        "cpu_frame_interval"
    };
    let (time_col, scale) = if is_present {
        [("TimeInSeconds", 1.0), ("TimeInMs", 0.001)]
            .into_iter()
            .find_map(|(name, scale)| header_index(&headers, name).map(|i| (i, scale)))
    } else {
        [
            ("CPUStartQPCTime", 0.001),
            ("CPUStartQPCTimeInMs", 0.001),
            ("CPUStartTimeInMs", 0.001),
            ("CPUStartTimeInSeconds", 1.0),
            ("CPUStartTime", 0.001),
        ]
        .into_iter()
        .find_map(|(name, scale)| header_index(&headers, name).map(|i| (i, scale)))
    }
    .ok_or("CSV 缺少可核验单位的时间列；原始 QPC 计数和日期时间格式暂不支持")?;
    let frame_type = header_index(&headers, "FrameType");
    let dropped_col = header_index(&headers, "Dropped");
    let displayed_col = header_index(&headers, "DisplayedTime");
    let mut groups: BTreeMap<(String, u32, String), FrameGroup> = BTreeMap::new();
    let mut total_rows = 0usize;
    for row in csv.records() {
        let row = row.map_err(|e| format!("CSV 行结构或编码无效: {e}"))?;
        total_rows += 1;
        if total_rows > MAX_ROWS {
            return Err("CSV 超过 200 万行，请缩短采集范围".into());
        }
        let name = row.get(application).unwrap_or("");
        if !naraka_name(name) {
            continue;
        }
        let pid = match row.get(pid_col).and_then(|v| v.parse::<u32>().ok()) {
            Some(pid) if pid > 0 => pid,
            _ => return Err("Naraka 行的 ProcessID 无效".into()),
        };
        if expected_pid.is_some() && expected_pid != Some(pid) {
            continue;
        }
        let chain = row.get(swap).unwrap_or("").trim();
        if chain.is_empty() {
            return Err("Naraka 行的 SwapChainAddress 缺失".into());
        }
        let key = (name.to_ascii_lowercase(), pid, chain.to_ascii_lowercase());
        if groups.len() >= 64 && !groups.contains_key(&key) {
            return Err("CSV 包含超过 64 条 Naraka 交换链/进程，请先限定采集目标".into());
        }
        let group = groups.entry(key).or_default();
        group.total += 1;
        let dropped = if let Some(index) = dropped_col {
            match row.get(index).unwrap_or("").to_ascii_lowercase().as_str() {
                "1" | "true" => true,
                "0" | "false" => false,
                _ => {
                    group.invalid += 1;
                    continue;
                }
            }
        } else if let Some(index) = displayed_col {
            let text = row.get(index).unwrap_or("").to_ascii_lowercase();
            if matches!(text.as_str(), "na" | "n/a" | "") {
                true
            } else {
                match text.parse::<f64>() {
                    Ok(value) if value.is_finite() && value >= 0.0 => value == 0.0,
                    _ => {
                        group.invalid += 1;
                        continue;
                    }
                }
            }
        } else {
            false
        };
        if dropped {
            group.dropped += 1;
        }
        if let Some(index) = frame_type {
            let kind = row.get(index).unwrap_or("").to_ascii_lowercase();
            if kind != "application" {
                if matches!(
                    kind.as_str(),
                    "intel xess-fg"
                        | "amd afmf"
                        | "nvidia dlss-fg"
                        | "nvidia dlssg"
                        | "generated"
                        | "repeated"
                ) {
                    group.generated += 1;
                } else {
                    group.unknown += 1;
                }
                continue;
            }
        } else {
            group.unknown += 1;
        }
        let value = row.get(metric.0).and_then(finite_positive);
        let time = row.get(time_col).and_then(|v| parse_time(v, scale));
        let (value, time) = match (value, time) {
            (Some(value), Some(time)) => (value, time),
            _ => {
                group.invalid += 1;
                continue;
            }
        };
        if group
            .last_time
            .map(|previous| time <= previous)
            .unwrap_or(false)
        {
            group.nonmonotonic = true;
            group.invalid += 1;
            continue;
        }
        group.first_time.get_or_insert(time);
        group.last_time = Some(time);
        // 显示证据只统计最后进入帧间隔指标的应用样本，不能用生成帧的显示时间替代。
        if let Some(index) = displayed_col {
            let text = row.get(index).unwrap_or("").to_ascii_lowercase();
            if finite_positive(&text).is_some() {
                group.display_timed += 1;
            } else if matches!(text.as_str(), "na" | "n/a" | "") {
                group.display_na += 1;
            } else if text.parse::<f64>().ok() == Some(0.0) {
                group.display_zero += 1;
            }
        }
        // 丢弃帧仍消耗应用处理时间，保留在应用帧间隔统计中，并独立报告 dropped 数量。
        group.values.push(value);
    }
    let selected_key = groups
        .iter()
        .max_by(|a, b| {
            a.1.values
                .len()
                .cmp(&b.1.values.len())
                .then_with(|| b.0.cmp(a.0))
        })
        .map(|(key, _)| key.clone())
        .ok_or(if total_rows == 0 {
            "CSV 只有表头、没有数据行，未取得目标 Present 记录"
        } else {
            "CSV 有数据行，但没有目标永劫无间 PID 的帧；请核对进程过滤与原始 Application/ProcessID"
        })?;
    let all_target_rows: usize = groups.values().map(|g| g.total).sum();
    let mut selected = groups.remove(&selected_key).ok_or("主交换链不存在")?;
    let observed = match (selected.first_time, selected.last_time) {
        (Some(first), Some(last)) => last - first,
        _ => 0.0,
    };
    let sampled_seconds = selected.values.iter().sum::<f64>() / 1000.0;
    if selected.values.len() < MIN_FRAMES
        || observed < MIN_OBSERVED_SECONDS
        || sampled_seconds < MIN_OBSERVED_SECONDS
    {
        return Err(format!("有效样本不足：主交换链 {} 帧 / 跨度 {:.2} 秒 / 有效间隔合计 {:.2} 秒，至少需要 {MIN_FRAMES} 帧且 {MIN_OBSERVED_SECONDS:.0} 秒", selected.values.len(), observed, sampled_seconds));
    }
    let mut warnings = vec![];
    let display_evidence = if displayed_col.is_some() {
        let unresolved = selected.values.len()
            - selected.display_timed
            - selected.display_na
            - selected.display_zero;
        let all_na = selected.display_na == selected.values.len();
        if all_na {
            warnings.push("主链有效应用帧的 DisplayedTime 全为 NA：CSV 未提供任何已显示时间证据。可能涉及遮挡或显示事件关联缺失，不能仅据此确定原因；保留 Present/CPU 帧间隔统计，但不能称为有效显示帧率或端到端输入延迟。".into());
        } else if selected.display_timed == 0 {
            warnings.push(
                "主链没有正的 DisplayedTime；未核验任何有效显示时间，仅保留应用帧间隔统计。".into(),
            );
        }
        if unresolved > 0 {
            warnings.push(format!(
                "{unresolved} 个有效应用样本的显示时间无法解释；Dropped 字段不能替代显示时间证据"
            ));
        }
        DisplayEvidence {
            source: "DisplayedTime".into(),
            status: if unresolved > 0 {
                "incomplete"
            } else if selected.display_timed > 0 {
                "reported_display_timing"
            } else {
                "no_displayed_frames"
            }
            .into(),
            displayed_valid_frames: Some(selected.display_timed),
            not_displayed_valid_frames: Some(selected.display_na + selected.display_zero),
            unresolved_valid_frames: Some(unresolved),
            all_displayed_time_na: Some(all_na),
        }
    } else if dropped_col.is_some() {
        warnings.push(
            "CSV 仅有 Dropped 标记，没有 DisplayedTime；丢弃状态不能提供实际显示时长或端到端延迟"
                .into(),
        );
        DisplayEvidence {
            source: "Dropped".into(),
            status: "legacy_drop_flags_only".into(),
            ..Default::default()
        }
    } else {
        DisplayEvidence::default()
    };
    if selected.nonmonotonic {
        warnings.push("部分时间戳重复或逆序，已计入无效帧；不能据此作严格对照".into());
    }
    if frame_type.is_none() {
        warnings.push("CSV 没有 FrameType，无法区分应用渲染与帧生成；以下为已观测 Present/CPU 间隔，不是显示 FPS".into());
    } else {
        warnings
            .push("仅根据 CSV 中已报告的 FrameType 排除生成帧；未报告的驱动插帧仍无法识别".into());
    }
    if dropped_col.is_none() && displayed_col.is_none() {
        warnings.push(
            "CSV 未包含丢弃/显示状态，dropped_frames=0 表示未记录，不能理解为没有丢帧".into(),
        );
    }
    if selected.unknown > 0 && frame_type.is_some() {
        warnings.push("未知 FrameType 行已排除，不猜测其是否为应用帧".into());
    }
    if groups
        .values()
        .any(|g| g.values.len() as f64 > selected.values.len() as f64 * 0.25)
    {
        warnings.push("存在其他活跃交换链/进程，已按最多有效应用帧选取主链；场景可能切换".into());
    }
    if selected.invalid > 0 {
        warnings.push(format!(
            "{} 行的帧时间或时间戳无效，未填零或插值",
            selected.invalid
        ));
    }
    let stats = calculate_stats(&mut selected.values)?;
    Ok(CaptureAnalysis {
        analysis_version: ANALYSIS_VERSION,
        schema: schema.into(),
        metric_column: headers[metric.0].clone(),
        metric_definition: if is_present {
            "相邻 Present 调用间隔（ms）；包含未显示的应用帧，不等于输入延迟或显示帧率"
        } else {
            "CPU 开始相邻应用帧的间隔（ms）；包含未显示帧，排除已标记生成帧，不等于显示 FPS 或输入延迟"
        }
        .into(),
        application: selected_key.0,
        pid: selected_key.1,
        swap_chain: selected_key.2,
        total_rows,
        selected_rows: selected.total,
        valid_frames: selected.values.len(),
        invalid_frames: selected.invalid,
        dropped_frames: selected.dropped,
        generated_frames: selected.generated,
        unknown_frame_type_frames: selected.unknown,
        other_swap_chain_rows: all_target_rows - selected.total,
        observed_seconds: Some(observed),
        frame_type_coverage: if frame_type.is_some() && selected.unknown == 0 {
            "reported_application"
        } else if frame_type.is_some() {
            "unknown"
        } else {
            "unavailable"
        }
        .into(),
        display_evidence,
        stats,
        warnings,
    })
}

fn calculate_stats(values: &mut [f64]) -> Result<FrameStats, String> {
    if values.is_empty() || values.iter().any(|v| !v.is_finite() || *v <= 0.0) {
        return Err("帧统计需要有限正数样本".into());
    }
    values.sort_by(|a, b| a.total_cmp(b));
    let count = values.len() as f64;
    let mean = values.iter().sum::<f64>() / count;
    if !mean.is_finite() || mean <= 0.0 {
        return Err("帧时间总和无效".into());
    }
    let percentile = |p: f64| {
        values[((count * p).ceil() as usize)
            .saturating_sub(1)
            .min(values.len() - 1)]
    };
    let slow_count = (count * 0.01).ceil() as usize;
    let slow_mean = values[values.len() - slow_count..].iter().sum::<f64>() / slow_count as f64;
    let stats = FrameStats {
        mean_frame_time_ms: mean,
        p50_ms: percentile(0.50),
        p95_ms: percentile(0.95),
        p99_ms: percentile(0.99),
        average_fps: 1000.0 / mean,
        one_percent_low_fps: 1000.0 / slow_mean,
        stutter_over_33_3_percent: values.iter().filter(|v| **v > 33.3).count() as f64 / count
            * 100.0,
        stutter_over_50_percent: values.iter().filter(|v| **v > 50.0).count() as f64 / count
            * 100.0,
    };
    if [
        stats.average_fps,
        stats.one_percent_low_fps,
        stats.mean_frame_time_ms,
    ]
    .iter()
    .any(|v| !v.is_finite() || *v <= 0.0)
    {
        return Err("统计超出有效数值范围，拒绝输出无穷或零帧率".into());
    }
    Ok(stats)
}

fn load_verified_record(id: &str) -> Result<BenchmarkRecord, String> {
    if id.is_empty()
        || id.len() > 120
        || !id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    {
        return Err("测量记录 ID 无效".into());
    }
    let directory = storage_root()?.join(id);
    let bytes =
        fs::read(directory.join("record.json")).map_err(|e| format!("无法读取测量 {id}: {e}"))?;
    let mut record: BenchmarkRecord = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
    if record.id != id || record.status != "completed" {
        return Err(format!("测量 {id} 未完成或身份不符"));
    }
    // 只读取应用自己的证据目录，不信任被改写 metadata 中的路径。
    let raw = directory.join("raw.csv");
    let hash = sha256_file(&raw)?;
    if record.csv_sha256.as_deref() != Some(hash.as_str()) {
        return Err(format!("测量 {id} 的原始 CSV 已变化，拒绝使用旧统计"));
    }
    let expected_pid = if record.source == "presentmon_capture" {
        record.context.pid
    } else {
        None
    };
    record.analysis = Some(analyze_csv(&raw, expected_pid)?);
    Ok(record)
}

#[tauri::command]
pub async fn tn_compare_benchmarks(
    baseline_ids: Vec<String>,
    candidate_ids: Vec<String>,
) -> Result<ComparisonReport, String> {
    if baseline_ids.is_empty()
        || baseline_ids.len() != candidate_ids.len()
        || baseline_ids.len() > 30
    {
        return Err("请按顺序提供相同数量的基线和候选记录（1–30 对）".into());
    }
    let mut seen = BTreeSet::new();
    if baseline_ids
        .iter()
        .chain(candidate_ids.iter())
        .any(|id| !seen.insert(id.clone()))
    {
        return Err("每条记录只能使用一次，基线与候选不能重复".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let baselines = baseline_ids
            .iter()
            .map(|id| load_verified_record(id))
            .collect::<Result<Vec<_>, _>>()?;
        let candidates = candidate_ids
            .iter()
            .map(|id| load_verified_record(id))
            .collect::<Result<Vec<_>, _>>()?;
        compare_records(&baselines, &candidates)
    })
    .await
    .map_err(|e| e.to_string())?
}

fn compare_records(
    baselines: &[BenchmarkRecord],
    candidates: &[BenchmarkRecord],
) -> Result<ComparisonReport, String> {
    if baselines.is_empty() || baselines.len() != candidates.len() {
        return Err("配对数量不一致".into());
    }
    let mut hashes = BTreeSet::new();
    for record in baselines.iter().chain(candidates.iter()) {
        let hash = record.csv_sha256.as_ref().ok_or("记录缺少原始 CSV 指纹")?;
        if !hashes.insert(hash) {
            return Err("重复 CSV 不能算作独立复测，请使用独立采集结果".into());
        }
    }
    let mut reasons = BTreeSet::new();
    let mut matched = true;
    let mut pairs = vec![];
    for (baseline, candidate) in baselines.iter().zip(candidates) {
        let (a, b) = (
            baseline.analysis.as_ref().ok_or("基线记录没有有效统计")?,
            candidate.analysis.as_ref().ok_or("候选记录没有有效统计")?,
        );
        let (ca, cb) = (&baseline.context, &candidate.context);
        let checks = [
            (
                baseline.source == "presentmon_capture" && candidate.source == "presentmon_capture",
                "包含导入 CSV，原始采集环境未核验",
            ),
            (
                baseline.scenario.trim() == candidate.scenario.trim(),
                "配对场景标签不同",
            ),
            (
                ca.hardware_fingerprint.is_some()
                    && ca.hardware_fingerprint == cb.hardware_fingerprint,
                "硬件、驱动或系统版本不一致/未记录",
            ),
            (
                ca.game_exe_sha256.is_some() && ca.game_exe_sha256 == cb.game_exe_sha256,
                "游戏 EXE 版本不一致/未记录",
            ),
            (
                ca.resolution.is_some() && ca.resolution == cb.resolution,
                "分辨率不一致/未记录",
            ),
            (
                ca.quality_config_sha256.is_some()
                    && ca.quality_config_sha256 == cb.quality_config_sha256,
                "画质配置变化或未记录；若画质是试验变量，差异不能归因于进程调度",
            ),
            (
                ca.tool_sha256.is_some() && ca.tool_sha256 == cb.tool_sha256,
                "采集工具版本不一致/未记录",
            ),
            (
                ca.collection_mode.is_some() && ca.collection_mode == cb.collection_mode,
                "采集模式不同或未记录；full 与 application 的跟踪范围不能静默混用",
            ),
            (
                ca.stable_at_capture_boundaries && cb.stable_at_capture_boundaries,
                "采集边界的进程设置/会话/配置不稳定或未核验",
            ),
            (
                a.schema == b.schema && a.metric_column.eq_ignore_ascii_case(&b.metric_column),
                "帧时间 schema/统计口径不同",
            ),
            (
                a.frame_type_coverage == "reported_application"
                    && b.frame_type_coverage == "reported_application"
                    && a.unknown_frame_type_frames == 0
                    && b.unknown_frame_type_frames == 0,
                "应用帧与帧生成分类不完整",
            ),
            (
                a.invalid_frames == 0 && b.invalid_frames == 0,
                "存在无效帧/时间戳，严格比较条件不足",
            ),
            (
                (a.observed_seconds.unwrap_or(0.0) - b.observed_seconds.unwrap_or(0.0)).abs()
                    <= a.observed_seconds.unwrap_or(0.0) * 0.1,
                "配对有效采集时长差异超过 10%",
            ),
        ];
        for (ok, reason) in checks {
            if !ok {
                matched = false;
                reasons.insert(reason.to_string());
            }
        }
        pairs.push(PairComparison {
            baseline_id: baseline.id.clone(),
            candidate_id: candidate.id.clone(),
            average_fps_change_percent: percentage_change(
                a.stats.average_fps,
                b.stats.average_fps,
            )?,
            p99_change_percent: percentage_change(a.stats.p99_ms, b.stats.p99_ms)?,
            one_percent_low_change_percent: percentage_change(
                a.stats.one_percent_low_fps,
                b.stats.one_percent_low_fps,
            )?,
        });
    }
    let summary = Some(ComparisonSummary {
        average_fps_change_percent: pairs
            .iter()
            .map(|p| p.average_fps_change_percent)
            .sum::<f64>()
            / pairs.len() as f64,
        p99_change_percent: pairs.iter().map(|p| p.p99_change_percent).sum::<f64>()
            / pairs.len() as f64,
        one_percent_low_change_percent: pairs
            .iter()
            .map(|p| p.one_percent_low_change_percent)
            .sum::<f64>()
            / pairs.len() as f64,
    });
    if pairs.len() < 3 {
        reasons.insert("至少需要 3 对独立复测才能讨论稳定趋势".into());
    }
    reasons.insert(
        "场景实际执行、实时画质/插帧生效和后台负载未由 ETW 验证；文字标签不是优化生效证据".into(),
    );
    let conclusion = if pairs.len() < 3 {
        "样本不足；仅展示本次配对差异，不给出提升结论"
    } else if !matched {
        "已有重复测量，但记录条件不完全可比；不能归因于优化"
    } else {
        "记录条件一致，可查看重复测量差异；真实场景仍未严格核验，不能自动宣布优化提升"
    };
    Ok(ComparisonReport {
        strictly_comparable: false,
        matched_recorded_context: matched,
        pair_count: pairs.len(),
        minimum_pairs: 3,
        conclusion_allowed: false,
        conclusion: conclusion.into(),
        reasons: reasons.into_iter().collect(),
        pairs,
        summary,
    })
}

fn percentage_change(baseline: f64, candidate: f64) -> Result<f64, String> {
    let change = (candidate - baseline) / baseline * 100.0;
    if !baseline.is_finite() || baseline <= 0.0 || !candidate.is_finite() || !change.is_finite() {
        return Err("对比数值超出有效范围".into());
    }
    Ok(change)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn csv_v1(count: usize, frame_ms: f64) -> String {
        let mut text =
            "Application,ProcessID,SwapChainAddress,Dropped,TimeInSeconds,msBetweenPresents\n"
                .to_string();
        for i in 0..count {
            text.push_str(&format!(
                "NarakaBladepoint.exe,123,0x1,{}, {},{}\n",
                if i == 5 { 1 } else { 0 },
                i as f64 * frame_ms / 1000.0,
                frame_ms
            ));
        }
        text
    }

    fn record(id: &str, csv: &str) -> BenchmarkRecord {
        BenchmarkRecord {
            id: id.into(),
            created_at: "2026-10-23T00:00:00Z".into(),
            label: id.into(),
            scenario: "同一路线".into(),
            source: "import".into(),
            status: "completed".into(),
            error: None,
            raw_csv_path: String::new(),
            metadata_path: String::new(),
            csv_sha256: Some(id.into()),
            context: CaptureContext::default(),
            analysis: Some(analyze_reader(csv.as_bytes(), None).unwrap()),
            warnings: vec![],
        }
    }

    #[test]
    fn legacy_keeps_dropped_work_and_uses_mean_not_mean_of_fps() {
        let csv = csv_v1(1200, 20.0);
        let result = analyze_reader(csv.as_bytes(), None).unwrap();
        assert_eq!(result.valid_frames, 1200);
        assert_eq!(result.dropped_frames, 1);
        assert_eq!(result.stats.average_fps, 50.0);
        assert_eq!(result.frame_type_coverage, "unavailable");
        let mut times = vec![10.0; 99];
        times.push(100.0);
        let stats = calculate_stats(&mut times).unwrap();
        assert!((stats.average_fps - 1000.0 / 10.9).abs() < 1e-9);
        assert_eq!(stats.one_percent_low_fps, 10.0);
        assert_eq!(stats.p99_ms, 10.0);
        assert_eq!(stats.stutter_over_50_percent, 1.0);
    }

    #[test]
    fn v2_separates_generated_frames_and_selects_main_swap_chain() {
        let mut csv = "\u{feff}Application,ProcessID,SwapChainAddress,FrameType,CPUStartQPCTime,FrameTime,DisplayedTime\r\n".to_string();
        for i in 0..1000 {
            csv.push_str(&format!(
                "NarakaBladepoint.exe,123,0x1,Application,{},16.0,{}\r\n",
                1_000_000.0 + i as f64 * 16.0,
                if i == 5 { "NA" } else { "16.0" }
            ));
            csv.push_str(&format!(
                "NarakaBladepoint.exe,123,0x1,Intel XeSS-FG,{},8.0,8.0\r\n",
                1_000_008.0 + i as f64 * 16.0
            ));
            if i < 10 {
                csv.push_str(&format!(
                    "NarakaBladepoint.exe,123,0x2,Application,{},3.0,3.0\r\n",
                    i * 3
                ));
            }
        }
        let result = analyze_reader(csv.as_bytes(), Some(123)).unwrap();
        assert_eq!(result.swap_chain, "0x1");
        assert_eq!(result.valid_frames, 1000);
        assert_eq!(result.generated_frames, 1000);
        assert_eq!(result.other_swap_chain_rows, 10);
        assert_eq!(result.dropped_frames, 1);
        assert_eq!(result.stats.average_fps, 62.5);
        assert_eq!(result.display_evidence.displayed_valid_frames, Some(999));
        assert_eq!(result.display_evidence.not_displayed_valid_frames, Some(1));
        assert_eq!(result.display_evidence.status, "reported_display_timing");
        assert!((result.observed_seconds.unwrap() - 15.984).abs() < 1e-8);
    }

    #[test]
    fn rejects_unknown_schema_short_samples_and_wrong_pid() {
        assert!(analyze_reader("Application,FPS\nNaraka.exe,200\n".as_bytes(), None).is_err());
        assert!(analyze_reader(csv_v1(10, 16.0).as_bytes(), None).is_err());
        assert!(analyze_reader(csv_v1(1200, 16.0).as_bytes(), Some(999)).is_err());
        // 帧数虽然足够，真实跨度不足 10 秒仍必须失败。
        assert!(analyze_reader(csv_v1(200, 10.0).as_bytes(), None).is_err());
        // 人为拉开时间戳不能把 2 秒有效间隔冒充 20 秒样本。
        let sparse = csv_v1(200, 10.0)
            .lines()
            .enumerate()
            .map(|(i, line)| {
                if i == 0 {
                    return line.to_string();
                }
                let mut fields: Vec<String> = line.split(',').map(str::to_string).collect();
                fields[4] = ((i - 1) as f64 * 0.1).to_string();
                fields.join(",")
            })
            .collect::<Vec<_>>()
            .join("\n");
        assert!(analyze_reader(sparse.as_bytes(), None).is_err());
        assert!(analyze_reader(
            "Application,ProcessID,SwapChainAddress,CPUFrameTime\n".as_bytes(),
            None
        )
        .is_err());
    }

    #[test]
    fn invalid_values_are_counted_without_replacing_stutters() {
        let mut csv = csv_v1(1200, 20.0);
        csv.push_str("NarakaBladepoint.exe,123,0x1,0,24.0,NaN\n");
        csv.push_str("NarakaBladepoint.exe,123,0x1,0,24.02,-1\n");
        csv.push_str("NarakaBladepoint.exe,123,0x1,0,25.02,1000\n");
        let result = analyze_reader(csv.as_bytes(), None).unwrap();
        assert_eq!(result.invalid_frames, 2);
        assert_eq!(result.valid_frames, 1201);
        assert!(result.stats.one_percent_low_fps < 11.0);
    }

    #[test]
    fn cpu_frame_time_alias_keeps_millisecond_units_and_rejects_unknown_types() {
        let mut csv = "Application,ProcessID,SwapChainAddress,FrameType,CPUStartTime,CPUFrameTime,DisplayedTime\n".to_string();
        for i in 0..800 {
            csv.push_str(&format!("Naraka.exe,42,0x1,Application,{},25,25\n", i * 25));
        }
        csv.push_str("Naraka.exe,42,0x1,Unknown,20001,1,1\n");
        csv.push_str("Naraka.exe,42,0x1,Application,20002,25,bad\n");
        let result = analyze_reader(csv.as_bytes(), Some(42)).unwrap();
        assert_eq!(result.metric_column, "CPUFrameTime");
        assert_eq!(result.unknown_frame_type_frames, 1);
        assert_eq!(result.invalid_frames, 1);
        assert_eq!(result.stats.average_fps, 40.0);
        assert!((result.observed_seconds.unwrap() - 19.975).abs() < 1e-8);
    }

    #[test]
    fn repeated_or_reversed_timestamps_are_invalid_not_added_to_throughput() {
        let mut csv = csv_v1(1200, 20.0);
        csv.push_str("NarakaBladepoint.exe,123,0x1,0,23.98,1\n");
        csv.push_str("NarakaBladepoint.exe,123,0x1,0,1.0,1\n");
        let result = analyze_reader(csv.as_bytes(), None).unwrap();
        assert_eq!(result.invalid_frames, 2);
        assert_eq!(result.valid_frames, 1200);
        assert_eq!(result.stats.average_fps, 50.0);
    }

    #[test]
    fn repeated_csv_cannot_be_three_independent_trials() {
        let a = record("a", &csv_v1(1200, 20.0));
        let mut b = record("b", &csv_v1(1200, 10.0));
        b.csv_sha256 = a.csv_sha256.clone();
        assert!(compare_records(&[a], &[b])
            .unwrap_err()
            .contains("重复 CSV"));
    }

    #[test]
    fn labels_and_three_imports_do_not_prove_optimization() {
        let baseline: Vec<_> = (0..3)
            .map(|i| record(&format!("a{i}"), &csv_v1(1200, 20.0)))
            .collect();
        let candidate: Vec<_> = (0..3)
            .map(|i| record(&format!("b{i}"), &csv_v1(2400, 10.0)))
            .collect();
        let result = compare_records(&baseline, &candidate).unwrap();
        assert_eq!(result.pair_count, 3);
        assert!(!result.strictly_comparable);
        assert!(!result.conclusion_allowed);
        assert_eq!(result.summary.unwrap().average_fps_change_percent, 100.0);
        assert!(result.reasons.iter().any(|r| r.contains("导入 CSV")));
    }

    #[test]
    fn fewer_than_three_pairs_never_allows_conclusion() {
        let a = record("a", &csv_v1(1200, 20.0));
        let b = record("b", &csv_v1(2400, 10.0));
        let result = compare_records(&[a], &[b]).unwrap();
        assert!(!result.conclusion_allowed);
        assert!(result.conclusion.contains("样本不足"));
    }

    #[test]
    fn capture_args_are_pid_scoped_and_never_stop_existing_sessions() {
        let request = CaptureRequest {
            pid: 123,
            duration_seconds: 60,
            warmup_seconds: 10,
            label: "基线".into(),
            scenario: "训练场".into(),
            collection_mode: None,
            tool_path: None,
            game_config_path: None,
            scenario_evidence_path: None,
        };
        validate_request(&request).unwrap();
        let args = capture_args(&request, "C:\\sample path\\raw.csv", "TaskNexus-test");
        assert!(args.contains(&"--v2_metrics".to_string()));
        assert!(args.contains(&"--process_id".to_string()));
        assert!(!args
            .iter()
            .any(|s| s.contains("existing_session") || s == "--process_name"));
        let stop = stop_args("TaskNexus-owned-unique");
        assert_eq!(
            stop,
            vec![
                "--terminate_existing_session",
                "--session_name",
                "TaskNexus-owned-unique"
            ]
        );
        assert!(active("cancelling"));
        assert!(!active("cancelled"));
        let mut invalid = request;
        invalid.duration_seconds = 2;
        assert!(validate_request(&invalid).is_err());
    }

    #[test]
    fn collection_mode_is_explicit_and_old_requests_stay_full() {
        let request: CaptureRequest = serde_json::from_value(serde_json::json!({
            "pid":123, "duration_seconds":60, "warmup_seconds":10,
            "label":"基线", "scenario":"训练场"
        }))
        .unwrap();
        assert_eq!(request.collection_mode, None);
        assert_eq!(collection_mode(&request), "full");
        let full = capture_args(&request, "raw.csv", "TaskNexus-test");
        assert!(full.iter().any(|arg| arg == "--track_frame_type"));
        assert!(!full
            .iter()
            .any(|arg| arg == "--no_track_display" || arg == "--no_track_gpu"));
        let mut explicit_full = request.clone();
        explicit_full.collection_mode = Some("full".into());
        assert_eq!(
            full,
            capture_args(&explicit_full, "raw.csv", "TaskNexus-test")
        );

        let mut application = request.clone();
        application.collection_mode = Some("application".into());
        validate_request(&application).unwrap();
        let args = capture_args(&application, "raw.csv", "TaskNexus-test");
        for option in ["--no_track_display", "--no_track_gpu", "--no_track_input"] {
            assert!(args.iter().any(|arg| arg == option));
        }
        assert!(!args.iter().any(|arg| arg == "--track_frame_type"));
        let mut context = CaptureContext::default();
        record_collection_mode(&mut context, &application);
        assert_eq!(context.collection_mode.as_deref(), Some("application"));
        assert!(context
            .warnings
            .iter()
            .any(|value| value.contains("无法区分帧生成")));
        for invalid in ["", "auto", "Full", "unknown"] {
            application.collection_mode = Some(invalid.into());
            assert!(validate_request(&application).is_err());
        }
    }

    #[test]
    fn all_na_display_time_keeps_application_metrics_without_display_claim() {
        let mut csv = "Application,ProcessID,SwapChainAddress,FrameType,CPUStartQPCTime,FrameTime,DisplayedTime\n".to_string();
        for i in 0..800 {
            csv.push_str(&format!("Naraka.exe,42,0x1,Application,{},20,NA\n", i * 20));
            // 已显示生成帧不能为应用样本补造已显示证据。
            csv.push_str(&format!(
                "Naraka.exe,42,0x1,Generated,{},10,10\n",
                i * 20 + 10
            ));
        }
        let analysis = analyze_reader(csv.as_bytes(), Some(42)).unwrap();
        assert_eq!(analysis.stats.average_fps, 50.0);
        assert_eq!(analysis.valid_frames, 800);
        assert_eq!(analysis.display_evidence.displayed_valid_frames, Some(0));
        assert_eq!(
            analysis.display_evidence.not_displayed_valid_frames,
            Some(800)
        );
        assert_eq!(analysis.display_evidence.all_displayed_time_na, Some(true));
        assert_eq!(analysis.display_evidence.status, "no_displayed_frames");
        assert!(analysis
            .warnings
            .iter()
            .any(|warning| warning.contains("全为 NA")));
        // 历史记录缺少新字段仍可读取，且默认是未知，而不是零显示/已显示。
        let mut old = serde_json::to_value(&analysis).unwrap();
        old.as_object_mut().unwrap().remove("display_evidence");
        let loaded: CaptureAnalysis = serde_json::from_value(old).unwrap();
        assert_eq!(loaded.display_evidence.status, "unavailable");
        assert_eq!(loaded.display_evidence.displayed_valid_frames, None);
    }

    #[test]
    fn absent_display_column_is_unavailable_not_all_na() {
        let legacy = analyze_reader(csv_v1(1200, 20.0).as_bytes(), None).unwrap();
        assert_eq!(legacy.display_evidence.source, "Dropped");
        assert_eq!(legacy.display_evidence.status, "legacy_drop_flags_only");
        assert_eq!(legacy.display_evidence.all_displayed_time_na, None);
        let mut csv = "Application,ProcessID,SwapChainAddress,CPUStartTime,FrameTime\n".to_string();
        for i in 0..800 {
            csv.push_str(&format!("Naraka.exe,42,0x1,{},20\n", i * 20));
        }
        let analysis = analyze_reader(csv.as_bytes(), Some(42)).unwrap();
        assert_eq!(analysis.display_evidence.status, "unavailable");
        assert_eq!(analysis.display_evidence.displayed_valid_frames, None);
        assert_eq!(analysis.stats.average_fps, 50.0);
    }

    #[test]
    fn capture_diagnosis_distinguishes_permission_no_output_and_execution_failure() {
        let path = std::env::temp_dir().join(format!("tn-diagnosis-{}.csv", new_id()));
        let cleanup = scopeguard::guard(path, |path| {
            let _ = fs::remove_file(path);
        });
        let denied = diagnose_capture_output(
            Some(5),
            "error: failed to start trace session: access denied.",
            &cleanup,
        )
        .unwrap_err();
        assert!(denied.contains("无法启动 ETW"));
        let generic = diagnose_capture_output(Some(2), "unknown argument", &cleanup).unwrap_err();
        assert!(generic.contains("采集器执行失败"));
        assert!(!generic.contains("未生成 CSV"));
        let no_output = diagnose_capture_output(Some(0), "", &cleanup).unwrap_err();
        assert!(no_output.contains("未生成 CSV"));
        assert!(no_output.contains("不等于目标一定没有渲染"));
        fs::write(&*cleanup, b"").unwrap();
        assert!(diagnose_capture_output(Some(0), "", &cleanup)
            .unwrap_err()
            .contains("为空"));
        fs::write(&*cleanup, csv_v1(1200, 20.0)).unwrap();
        // 仅警告管理员权限、但成功产生输出时，不擅自归为权限失败。
        assert!(diagnose_capture_output(
            Some(0),
            "warning: requires elevated privilege to query processes",
            &cleanup
        )
        .is_ok());
        assert!(diagnose_capture_output(None, "", &cleanup).is_err());
    }

    #[test]
    fn presentmon_redirected_utf16_help_and_errors_keep_version_flags_and_diagnostics() {
        let message = "PresentMon 2.3.1\r\n--no_track_display --no_track_gpu\r\nerror: failed to start trace session: access denied. 拒绝访问";
        for little in [true, false] {
            let mut bytes = if little {
                vec![0xff, 0xfe]
            } else {
                vec![0xfe, 0xff]
            };
            for unit in message.encode_utf16() {
                bytes.extend(if little {
                    unit.to_le_bytes()
                } else {
                    unit.to_be_bytes()
                });
            }
            assert!(std::str::from_utf8(&bytes).is_err());
            let decoded = decode_presentmon_output(&bytes);
            assert_eq!(decoded, message);
            assert!(decoded.contains("PresentMon 2.3.1"));
            assert!(decoded.contains("--no_track_display"));
            assert!(
                diagnose_capture_output(Some(5), &decoded, Path::new("unused.csv"))
                    .unwrap_err()
                    .contains("无法启动 ETW")
            );
        }
        assert_eq!(decode_presentmon_output(&[0xff, 0xfe]), "");
        assert_eq!(decode_presentmon_output(&[0xff, 0xfe, 0x50]), "\u{fffd}");
        assert_eq!(
            decode_presentmon_output(b"\xef\xbb\xbfPresentMon 2.3.1"),
            "PresentMon 2.3.1"
        );
        assert!(
            decode_presentmon_output(b"PresentMon 2.3.1 \xff --v2_metrics")
                .contains("--v2_metrics")
        );
    }
}
