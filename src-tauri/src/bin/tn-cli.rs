//! 独立控制台入口。所有业务调用与 Tauri IPC 共用库，stdout 为最终 JSON，stderr 为进度。
use serde_json::{json, Value};
use std::{
    collections::BTreeMap,
    fs,
    io::Write,
    sync::atomic::{AtomicBool, Ordering},
    time::{Duration, Instant},
};
use task_nexus_lib::{
    benchmark as b, control_lock::ControllerLock, game_profile as g, performance as p,
};
use windows::Win32::{
    Foundation::{CloseHandle, BOOL, FILETIME},
    System::{
        Console::{SetConsoleCtrlHandler, CTRL_BREAK_EVENT, CTRL_C_EVENT},
        Threading::{
            GetExitCodeProcess, GetProcessTimes, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION,
        },
    },
};

static INTERRUPTED: AtomicBool = AtomicBool::new(false);
unsafe extern "system" fn interrupt(kind: u32) -> BOOL {
    if kind == CTRL_C_EVENT || kind == CTRL_BREAK_EVENT {
        INTERRUPTED.store(true, Ordering::SeqCst);
        BOOL(1)
    } else {
        BOOL(0)
    }
}
const HELP: &str = r#"Task Nexus CLI
所有业务结果输出 JSON；进度输出 stderr。GUI 与 CLI 控制器不能同时占用同一数据目录。

tn-cli status
tn-cli profile preview --path <QualitySettingsData.txt> --preset latency|competitive [--fps-cap 180]
tn-cli profile apply --path <file> --preset <preset> --expected-hash <preview原hash> [--fps-cap 180]
tn-cli profile backups
tn-cli profile restore --id <backup_id>
tn-cli session run --pid <pid> --preset baseline|priority_above_normal|physical_cores --seconds <1..3600>
tn-cli session recover
tn-cli capture run --pid <pid> --preset <session preset> --seconds <30..180> --warmup <0..30> --label <label> --scenario <scene> [--collection-mode full|application] [--tool-path <exe>] [--config-path <file>] [--evidence-path <file>]
tn-cli capture status
tn-cli capture cancel --id <run_id>
tn-cli benchmark import --path <csv> --label <label> --scenario <scene>
tn-cli benchmark list
tn-cli benchmark compare --baseline <id1,id2,id3> --candidate <id1,id2,id3>

run 命令在本进程内维持会话，结束/取消后恢复。Ctrl+C 请求取消并恢复；强制终止后用 session recover。
退出码：0 成功，1 业务/恢复失败，2 参数错误，130 已取消且恢复成功。
capture status 是带时间戳的 CLI 运行快照；不读取 GUI 内存状态。
"#;

struct Args {
    command: String,
    options: BTreeMap<String, String>,
}
impl Args {
    fn parse(raw: Vec<String>) -> Result<Self, String> {
        let count = if raw.first().map(String::as_str) == Some("status") {
            1
        } else {
            2
        };
        if raw.len() < count {
            return Err("命令不完整；使用 --help".into());
        }
        let command = raw[..count].join(" ");
        let allowed: &[&str] = match command.as_str() {
            "status" | "profile backups" | "session recover" | "capture status"
            | "benchmark list" => &[],
            "profile preview" => &["path", "preset", "fps-cap"],
            "profile apply" => &["path", "preset", "fps-cap", "expected-hash"],
            "profile restore" | "capture cancel" => &["id"],
            "session run" => &["pid", "preset", "seconds"],
            "capture run" => &[
                "pid",
                "preset",
                "seconds",
                "warmup",
                "label",
                "scenario",
                "collection-mode",
                "tool-path",
                "config-path",
                "evidence-path",
            ],
            "benchmark import" => &["path", "label", "scenario"],
            "benchmark compare" => &["baseline", "candidate"],
            _ => return Err(format!("未知命令 {command}；使用 --help")),
        };
        let mut options = BTreeMap::new();
        let rest = &raw[count..];
        if rest.len() % 2 != 0 {
            return Err("每个选项必须提供一个值".into());
        }
        for pair in rest.chunks_exact(2) {
            let key = pair[0].strip_prefix("--").ok_or("选项必须以 -- 开头")?;
            if !allowed.contains(&key) {
                return Err(format!("不支持选项 --{key}"));
            }
            if options.insert(key.into(), pair[1].clone()).is_some() {
                return Err(format!("重复选项 --{key}"));
            }
        }
        Ok(Self { command, options })
    }
    fn required(&self, key: &str) -> Result<String, String> {
        self.options
            .get(key)
            .filter(|v| !v.trim().is_empty())
            .cloned()
            .ok_or_else(|| format!("缺少 --{key}"))
    }
    fn number(&self, key: &str, fallback: Option<u32>, min: u32, max: u32) -> Result<u32, String> {
        let value = match self.options.get(key) {
            Some(v) => v
                .parse::<u32>()
                .map_err(|_| format!("--{key} 必须是整数"))?,
            None => fallback.ok_or_else(|| format!("缺少 --{key}"))?,
        };
        if !(min..=max).contains(&value) {
            return Err(format!("--{key} 必须为 {min}..{max}"));
        }
        Ok(value)
    }
    fn profile(&self) -> Result<g::ProfileRequest, String> {
        Ok(g::ProfileRequest {
            path: self.required("path")?,
            preset: self.required("preset")?,
            fps_cap: if self.options.contains_key("fps-cap") {
                Some(self.number("fps-cap", None, 30, 1000)?)
            } else {
                None
            },
            expected_hash: if self.command == "profile apply" {
                Some(self.required("expected-hash")?)
            } else {
                None
            },
        })
    }
    fn validate(&self) -> Result<(), String> {
        let required: &[&str] = match self.command.as_str() {
            "profile preview" => &["path", "preset"],
            "profile apply" => &["path", "preset", "expected-hash"],
            "profile restore" | "capture cancel" => &["id"],
            "session run" => &["pid", "preset", "seconds"],
            "capture run" => &["pid", "preset", "label", "scenario"],
            "benchmark import" => &["path", "label", "scenario"],
            "benchmark compare" => &["baseline", "candidate"],
            _ => &[],
        };
        for key in required {
            self.required(key)?;
        }
        if self.command == "profile preview" || self.command == "profile apply" {
            let request = self.profile()?;
            if !["latency", "competitive"].contains(&request.preset.as_str()) {
                return Err("未知配置方案".into());
            }
        }
        if self.command == "session run" || self.command == "capture run" {
            self.number("pid", None, 1, u32::MAX)?;
            if !["baseline", "priority_above_normal", "physical_cores"]
                .contains(&self.required("preset")?.as_str())
            {
                return Err("未知会话方案".into());
            }
            if self.command == "session run" {
                self.number("seconds", None, 1, 3600)?;
            } else {
                self.number("seconds", Some(60), 30, 180)?;
                self.number("warmup", Some(10), 0, 30)?;
                if let Some(mode) = self.options.get("collection-mode") {
                    if !["full", "application"].contains(&mode.as_str()) {
                        return Err("--collection-mode 只支持 full 或 application".into());
                    }
                }
            }
        }
        for (key, max) in [("label", 80), ("scenario", 300)] {
            if let Some(v) = self.options.get(key) {
                if v.trim().is_empty() || v.chars().count() > max || v.chars().any(char::is_control)
                {
                    return Err(format!("--{key} 为空、过长或包含控制字符"));
                }
            }
        }
        Ok(())
    }
}

fn value<T: serde::Serialize>(result: Result<T, String>) -> Result<Value, String> {
    serde_json::to_value(result?).map_err(|e| e.to_string())
}
fn emit_stderr(value: &Value) {
    let _ = writeln!(std::io::stderr(), "{value}");
}
fn process_ticks(pid: u32) -> Result<u64, String> {
    unsafe {
        let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
            .map_err(|e| e.to_string())?;
        let (mut c, mut e, mut k, mut u) = (
            FILETIME::default(),
            FILETIME::default(),
            FILETIME::default(),
            FILETIME::default(),
        );
        let result = GetProcessTimes(h, &mut c, &mut e, &mut k, &mut u);
        let mut exit_code = 0;
        let alive = GetExitCodeProcess(h, &mut exit_code);
        let _ = CloseHandle(h);
        result.map_err(|e| e.to_string())?;
        alive.map_err(|e| e.to_string())?;
        if exit_code != 259 {
            return Err("控制器进程已经退出".into());
        }
        Ok(((c.dwHighDateTime as u64) << 32) | c.dwLowDateTime as u64)
    }
}
fn control_path() -> Result<std::path::PathBuf, String> {
    Ok(p::data_dir()?.join("cli-control.json"))
}
fn read_control() -> Result<Value, String> {
    serde_json::from_slice(
        &fs::read(control_path()?).map_err(|e| format!("没有可读取的 CLI 运行快照: {e}"))?,
    )
    .map_err(|e| e.to_string())
}
fn cancel_path(id: &str) -> Result<std::path::PathBuf, String> {
    if id.is_empty() || id.len() > 80 || !id.bytes().all(|b| b.is_ascii_digit() || b == b'-') {
        return Err("无效运行编号".into());
    }
    Ok(p::data_dir()?.join(format!("cli-cancel-{id}")))
}
fn owner_alive(v: &Value) -> bool {
    let Some(pid) = v["owner_pid"].as_u64().and_then(|n| u32::try_from(n).ok()) else {
        return false;
    };
    process_ticks(pid).ok() == v["owner_created_ticks"].as_u64()
        && v["owner_created_ticks"].is_u64()
}
fn control_status() -> Result<Value, String> {
    let mut v = read_control()?;
    v["owner_alive"] = json!(owner_alive(&v));
    v["snapshot_only"] = json!(true);
    Ok(v)
}
fn cancel(id: String) -> Result<Value, String> {
    let v = read_control()?;
    if v["run_id"] != id || v["state"] != "running" || !owner_alive(&v) {
        return Err("该 CLI 运行已结束或编号不匹配；未发送取消".into());
    }
    p::atomic_write(&cancel_path(&id)?, b"cancel")?;
    Ok(json!({"run_id":id,"cancel_requested":true,"restoration_pending":true}))
}
fn write_control(v: &mut Value) -> Result<(), String> {
    v["updated_at"] = json!(chrono::Utc::now().to_rfc3339());
    p::atomic_write(
        &control_path()?,
        &serde_json::to_vec_pretty(v).map_err(|e| e.to_string())?,
    )
}

async fn scoped_run(args: &Args) -> Result<Value, String> {
    // 所有参数先解析，再开始实际会话。
    let pid = args.number("pid", None, 1, u32::MAX)?;
    let preset = args.required("preset")?;
    let seconds = if args.command == "capture run" {
        args.number("seconds", Some(60), 30, 180)?
    } else {
        args.number("seconds", None, 1, 3600)?
    };
    let request = if args.command == "capture run" {
        Some(b::CaptureRequest {
            pid,
            duration_seconds: seconds,
            warmup_seconds: args.number("warmup", Some(10), 0, 30)?,
            label: args.required("label")?,
            scenario: args.required("scenario")?,
            tool_path: args.options.get("tool-path").cloned(),
            game_config_path: args.options.get("config-path").cloned(),
            scenario_evidence_path: args.options.get("evidence-path").cloned(),
            collection_mode: Some(
                args.options
                    .get("collection-mode")
                    .cloned()
                    .unwrap_or_else(|| "application".into()),
            ),
        })
    } else {
        None
    };
    let id = p::new_id();
    let cancel_file = cancel_path(&id)?;
    unsafe { SetConsoleCtrlHandler(Some(interrupt), true) }.map_err(|e| e.to_string())?;
    let mut control = json!({"run_id":id,"owner_pid":std::process::id(),"owner_created_ticks":process_ticks(std::process::id())?,"command":args.command,"state":"running","started_at":chrono::Utc::now().to_rfc3339()});
    write_control(&mut control)?;
    emit_stderr(&control);
    let mut owns_session = false;
    let result: Result<Value, String> = async {
        let session = p::tn_start_session(p::SessionRequest { pid, preset }).await?;
        owns_session = true;
        control["session"] = json!(session);
        write_control(&mut control)?;
        let start = Instant::now();
        let mut cancelled = false;
        if let Some(request) = request {
            b::tn_start_capture(request).await?;
            let mut prior = String::new();
            loop {
                if (INTERRUPTED.load(Ordering::SeqCst) || cancel_file.exists()) && !cancelled && b::is_capture_active() {
                    b::tn_cancel_capture()?; cancelled = true;
                }
                let status = b::tn_capture_status();
                control["capture"] = json!(status);
                // 快照写入失败也不能让后台线程失去监督；持续等待并在最终结果中报告。
                if let Err(e) = write_control(&mut control) { control["snapshot_error"] = json!(e); }
                if prior != status.state { emit_stderr(&json!({"run_id":id,"capture":status})); prior = status.state.clone(); }
                if !b::is_capture_active() {
                    if status.state == "failed" { return Err(status.error.unwrap_or_else(|| "采集失败".into())); }
                    return Ok(json!({"run_id":id,"cancelled":status.state == "cancelled","capture":status}));
                }
                tokio::time::sleep(Duration::from_millis(250)).await;
            }
        }
        while start.elapsed().as_secs() < seconds as u64 {
            if INTERRUPTED.load(Ordering::SeqCst) || cancel_file.exists() { cancelled = true; break; }
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
        Ok(json!({"run_id":id,"cancelled":cancelled,"session":session}))
    }.await;
    // 即使启动采集失败也执行恢复。持续等待采集停止后才释放控制器锁。
    if b::is_capture_active() {
        let _ = b::tn_cancel_capture();
        while b::is_capture_active() {
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
    }
    let restore = if owns_session {
        p::tn_stop_session().await
    } else {
        Ok(p::session_status())
    };
    control["state"] = json!("finished");
    control["result"] = match &result {
        Ok(v) => v.clone(),
        Err(e) => json!({"error":e}),
    };
    control["restoration"] = match &restore {
        Ok(v) => json!(v),
        Err(e) => json!({"error":e}),
    };
    let snapshot = write_control(&mut control);
    let _ = fs::remove_file(&cancel_file);
    unsafe {
        let _ = SetConsoleCtrlHandler(Some(interrupt), false);
    }
    let restored = restore.map_err(|e| {
        format!(
            "恢复失败，已保留会话记录，请执行 session recover: {e}；原操作: {}",
            result.as_ref().err().map(String::as_str).unwrap_or("完成")
        )
    })?;
    let mut output = result?;
    output["restored"] = json!(restored.state == "idle");
    if let Err(e) = snapshot {
        output["snapshot_error"] = json!(e);
    }
    if let Some(id) = output["capture"]["benchmark_id"].as_str() {
        let records = b::tn_list_benchmarks().await?;
        output["benchmark"] = json!(records.into_iter().find(|r| r.id == id));
    }
    Ok(output)
}

async fn run(args: Args) -> Result<Value, String> {
    // 仅这两项跨进程读快照/递交取消，不直接修改业务状态。
    if args.command == "capture status" {
        return control_status();
    }
    if args.command == "capture cancel" {
        return cancel(args.required("id")?);
    }
    let _controller = ControllerLock::acquire()?;
    match args.command.as_str() {
        "status" => value(p::tn_get_status().await),
        "profile preview" => value(g::tn_preview_game_profile(args.profile()?)),
        "profile apply" => value(g::tn_apply_game_profile(args.profile()?)),
        "profile backups" => value(g::tn_list_game_backups()),
        "profile restore" => value(g::tn_restore_game_profile(args.required("id")?)),
        "session recover" => value(p::tn_stop_session().await),
        "session run" | "capture run" => scoped_run(&args).await,
        "benchmark list" => value(b::tn_list_benchmarks().await),
        "benchmark import" => value(
            b::tn_import_capture(
                args.required("path")?,
                args.required("label")?,
                args.required("scenario")?,
            )
            .await,
        ),
        "benchmark compare" => value(
            b::tn_compare_benchmarks(
                args.required("baseline")?
                    .split(',')
                    .map(str::to_owned)
                    .collect(),
                args.required("candidate")?
                    .split(',')
                    .map(str::to_owned)
                    .collect(),
            )
            .await,
        ),
        _ => Err("不支持此命令".into()),
    }
}
fn main() {
    let raw: Vec<String> = std::env::args().skip(1).collect();
    if raw.is_empty() || raw == ["--help"] || raw == ["help"] {
        print!("{HELP}");
        return;
    }
    if raw == ["--version"] {
        println!("{}", env!("CARGO_PKG_VERSION"));
        return;
    }
    if raw == ["--build-info"] {
        println!(
            "{}",
            json!({"version":env!("CARGO_PKG_VERSION"),"debug":cfg!(debug_assertions),"data_override_supported":cfg!(debug_assertions)})
        );
        return;
    }
    let args = match Args::parse(raw) {
        Ok(v) => v,
        Err(e) => {
            println!("{}", json!({"ok":false,"error":e}));
            std::process::exit(2);
        }
    };
    if let Err(e) = args.validate() {
        println!("{}", json!({"ok":false,"error":e}));
        std::process::exit(2);
    }
    let rt = tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
        .expect("runtime");
    let (output, code) = match rt.block_on(run(args)) {
        Ok(v) => {
            let code = if v["cancelled"] == true { 130 } else { 0 };
            (json!({"ok":true,"data":v}), code)
        }
        Err(e) => (json!({"ok":false,"error":e}), 1),
    };
    let _ = writeln!(
        std::io::stdout(),
        "{}",
        serde_json::to_string_pretty(&output).unwrap()
    );
    std::process::exit(code);
}
