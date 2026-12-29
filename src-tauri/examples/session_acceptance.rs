//! 非游戏事务验收：只控制本例程复制并创建的 Naraka.exe 等待进程。
//! 必须使用调试构建；所有日志均隔离到仓库 artifacts/acceptance。
use serde_json::{json, Value};
use std::{
    collections::BTreeSet,
    fs,
    io::{Read, Write},
    os::windows::process::CommandExt,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
    time::{Duration, Instant},
};
use task_nexus_lib::{
    cpu_sets,
    governor::{ProcessControl, ProcessControlState},
    hardware_topology,
    performance::{self, SessionRequest},
};
use windows::Win32::System::Threading::{
    ABOVE_NORMAL_PRIORITY_CLASS, BELOW_NORMAL_PRIORITY_CLASS, NORMAL_PRIORITY_CLASS,
};

type CheckResult<T> = Result<T, String>;
const CREATE_NO_WINDOW: u32 = 0x08000000;

fn require(condition: bool, message: &str) -> CheckResult<()> {
    if condition {
        Ok(())
    } else {
        Err(message.to_string())
    }
}

fn snapshot(state: &ProcessControlState) -> Value {
    json!({
        "priority": state.priority, "affinity": state.affinity,
        "system_affinity": state.system_affinity, "cpu_sets": state.cpu_sets,
        "cpu_limit": state.cpu_limit,
    })
}

fn same_settings(actual: &ProcessControlState, expected: &ProcessControlState) -> CheckResult<()> {
    require(
        snapshot(actual) == snapshot(expected),
        &format!(
            "读回未恢复原设置，actual={} expected={}",
            snapshot(actual),
            snapshot(expected)
        ),
    )
}

fn write_json(path: &Path, value: &Value) -> CheckResult<()> {
    fs::write(
        path,
        serde_json::to_vec_pretty(value).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())
}

fn read_json(path: &Path) -> CheckResult<Value> {
    serde_json::from_slice(&fs::read(path).map_err(|e| e.to_string())?).map_err(|e| e.to_string())
}

fn artifact_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .unwrap()
        .join("artifacts")
        .join("acceptance")
}

// 先验证专用标记及仓库内路径，再设置环境变量；不能回退到正常 AppData。
fn configure_isolation(run: &Path, data_name: &str) -> CheckResult<PathBuf> {
    require(
        cfg!(debug_assertions),
        "本验收禁止 release 构建，避免环境变量被忽略",
    )?;
    require(run.is_absolute(), "验收目录必须是绝对路径")?;
    let run = run.canonicalize().map_err(|e| e.to_string())?;
    let base = artifact_root().canonicalize().map_err(|e| e.to_string())?;
    require(
        run.starts_with(&base) && run != base,
        "验收目录不在仓库 artifacts/acceptance 内",
    )?;
    require(
        read_json(&run.join("fixture-only.json"))?["scope"] == "owned_fixture_not_game",
        "缺少专用非游戏验收目录标记",
    )?;
    require(
        matches!(data_name, "transaction-data" | "persistent-data"),
        "非法日志子目录",
    )?;
    let data = run.join(data_name);
    fs::create_dir_all(&data).map_err(|e| e.to_string())?;
    let data = data.canonicalize().map_err(|e| e.to_string())?;
    require(data.starts_with(&run), "日志目录解析后越过验收目录")?;
    std::env::set_var("TN_PERFORMANCE_DATA_DIR", &data);
    require(performance::data_dir()? == data, "隔离目录未生效")?;
    Ok(data)
}

fn runtime() -> CheckResult<tokio::runtime::Runtime> {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .map_err(|e| e.to_string())
}

// 等待进程没有渲染或游戏逻辑。父进程关闭管道即退出，并设三分钟上限。
fn fixture_worker() {
    let stop = Arc::new(AtomicBool::new(false));
    let signal = stop.clone();
    std::thread::spawn(move || {
        let mut byte = [0u8];
        let _ = std::io::stdin().read(&mut byte);
        signal.store(true, Ordering::SeqCst);
    });
    let deadline = Instant::now() + Duration::from_secs(180);
    while !stop.load(Ordering::SeqCst) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(50));
    }
}

struct Fixture {
    child: Child,
    control: ProcessControl,
}

impl Fixture {
    fn spawn(run: &Path) -> CheckResult<Self> {
        let path = run.join("fixture").join("Naraka.exe");
        let mut child = Command::new(&path)
            .arg("--fixture-worker")
            .stdin(Stdio::piped())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW)
            .spawn()
            .map_err(|e| e.to_string())?;
        let control = match ProcessControl::open(child.id()) {
            Ok(control) => control,
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(error);
            }
        };
        let fixture = Self { child, control };
        verify_fixture(&fixture.control, run)?;
        // 只为自有 fixture 建立可预测的初始值，正常 AppData 和真实游戏均不涉及。
        fixture.control.set_priority_raw(NORMAL_PRIORITY_CLASS.0)?;
        fixture.control.set_cpu_sets(&[])?;
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            if performance::running_games()
                .iter()
                .any(|p| p.pid == fixture.pid())
            {
                return Ok(fixture);
            }
            require(Instant::now() < deadline, "后端未枚举到自有 fixture")?;
            std::thread::sleep(Duration::from_millis(50));
        }
    }

    fn pid(&self) -> u32 {
        self.child.id()
    }

    fn finish(&mut self) -> CheckResult<()> {
        if let Some(mut input) = self.child.stdin.take() {
            let _ = input.write_all(b"stop\n");
        }
        let deadline = Instant::now() + Duration::from_secs(5);
        while self.child.try_wait().map_err(|e| e.to_string())?.is_none() {
            require(Instant::now() < deadline, "自有 fixture 未在退出期限内结束")?;
            std::thread::sleep(Duration::from_millis(20));
        }
        require(!self.control.is_alive()?, "Windows 仍报告 fixture 存活")
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        // 只清理本对象持有的自有子进程；失败证据目录始终保留。
        if matches!(self.child.try_wait(), Ok(None)) {
            let _ = self.child.kill();
            let _ = self.child.wait();
        }
    }
}

fn verify_fixture(control: &ProcessControl, run: &Path) -> CheckResult<()> {
    let expected = run
        .join("fixture")
        .join("Naraka.exe")
        .canonicalize()
        .map_err(|e| e.to_string())?;
    let actual = PathBuf::from(control.executable_path()?)
        .canonicalize()
        .map_err(|e| e.to_string())?;
    require(
        actual == expected,
        "目标不是本次验收目录中的 fixture，拒绝操作",
    )
}

fn assert_archived(data: &Path, session_id: &str) -> CheckResult<Value> {
    require(
        !data.join("active-session.json").exists(),
        "活动恢复日志未清理",
    )?;
    let archived = read_json(&data.join(format!("session-{session_id}.json")))?;
    require(archived["state"] == "restored", "归档日志未标记 restored")?;
    Ok(archived)
}

fn report(run: &Path, cases: &[Value], status: &str, error: Option<&str>) -> CheckResult<()> {
    write_json(
        &run.join("report.json"),
        &json!({
            "status": status, "scope": "owned_fixture_not_game", "game_acceptance": "not_run",
            "performance_benefit": "not_measured", "debug_build_required": true,
            "run_directory": run, "cases": cases, "error": error,
        }),
    )
}

fn record(run: &Path, cases: &mut Vec<Value>, value: Value) -> CheckResult<()> {
    cases.push(value);
    report(run, cases, "in_progress", None)
}

fn start(
    rt: &tokio::runtime::Runtime,
    pid: u32,
    preset: &str,
) -> CheckResult<performance::SessionStatus> {
    let status = rt.block_on(performance::tn_start_session(SessionRequest {
        pid,
        preset: preset.into(),
    }))?;
    require(
        status.state == "active" && status.pid == Some(pid),
        "会话没有进入目标 PID 的 active 状态",
    )?;
    require(status.id.is_some(), "活动会话缺少 ID")?;
    Ok(status)
}

fn stop(rt: &tokio::runtime::Runtime) -> CheckResult<()> {
    let status = rt.block_on(performance::tn_stop_session())?;
    require(
        status.state == "idle" && status.id.is_none(),
        "停止后会话未恢复 idle",
    )
}

// 使用公开的逻辑 CPU Sets 读回，验证实际选择覆盖每个物理核且没有同核重复。
fn verify_physical_selection(pid: u32, state: &ProcessControlState) -> CheckResult<Value> {
    let topology = hardware_topology::get_cpu_topology()?;
    let physical: BTreeSet<_> = topology.iter().map(|c| c.physical_id).collect();
    let logical = cpu_sets::get_process_cpu_sets(pid)?;
    require(
        !logical.is_empty() && physical.len() < topology.len(),
        "未实际施加 SMT 物理核候选",
    )?;
    let selected: CheckResult<Vec<_>> = logical
        .iter()
        .map(|id| {
            topology
                .iter()
                .find(|c| c.id == *id as usize)
                .map(|c| c.physical_id)
                .ok_or_else(|| format!("CPU Sets 读回包含未知逻辑核心 {id}"))
        })
        .collect();
    let selected = selected?;
    let unique: BTreeSet<_> = selected.iter().copied().collect();
    require(
        unique == physical
            && selected.len() == unique.len()
            && state.cpu_sets.len() == physical.len(),
        "实际 CPU Sets 未做到每物理核一个逻辑线程",
    )?;
    Ok(json!({"logical_ids": logical, "physical_ids": unique, "topology": topology}))
}

fn run_checks(run: &Path, data: &Path, cases: &mut Vec<Value>) -> CheckResult<()> {
    let rt = runtime()?;
    require(
        performance::session_status().state == "idle",
        "全新隔离目录会话不是 idle",
    )?;
    let mut fixture = Fixture::spawn(run)?;
    let original = fixture.control.read()?;
    record(
        run,
        cases,
        json!({"name":"fixture_identity", "status":"passed", "pid":fixture.pid(),
        "path":fixture.control.executable_path()?, "created_ticks":fixture.control.identity.created_at,
        "original":snapshot(&original)}),
    )?;

    for preset in ["baseline", "priority_above_normal", "physical_cores"] {
        let session = start(&rt, fixture.pid(), preset)?;
        let journal = read_json(&data.join("active-session.json"))?;
        let applied = fixture.control.read()?;
        require(
            journal["pid"].as_u64() == Some(fixture.pid() as u64) && journal["state"] == "active",
            "活动日志没有保存目标 fixture",
        )?;
        require(
            journal["original"]["priority"].as_u64() == Some(original.priority as u64)
                && journal["original"]["cpu_sets"] == json!(original.cpu_sets),
            "日志未保存真实原设置",
        )?;
        let detail = match preset {
            "baseline" => {
                same_settings(&applied, &original)?;
                json!({"writes":"none"})
            }
            "priority_above_normal" => {
                require(
                    applied.priority == ABOVE_NORMAL_PRIORITY_CLASS.0,
                    "会话没有实际设为 AboveNormal",
                )?;
                require(
                    applied.cpu_sets == original.cpu_sets && applied.affinity == original.affinity,
                    "优先级候选意外更改了 CPU Sets 或亲和性",
                )?;
                json!({"expected_priority":ABOVE_NORMAL_PRIORITY_CLASS.0})
            }
            _ => {
                require(
                    applied.priority == original.priority && applied.affinity == original.affinity,
                    "CPU Sets 候选意外更改了优先级或硬亲和性",
                )?;
                verify_physical_selection(fixture.pid(), &applied)?
            }
        };
        stop(&rt)?;
        let restored = fixture.control.read()?;
        same_settings(&restored, &original)?;
        let archived = assert_archived(data, session.id.as_deref().unwrap())?;
        record(
            run,
            cases,
            json!({"name":format!("{preset}_transaction"),"status":"passed",
            "session":session,"original":snapshot(&original),"applied":snapshot(&applied),
            "restored":snapshot(&restored),"detail":detail,"archived":archived}),
        )?;
    }

    let session = start(&rt, fixture.pid(), "priority_above_normal")?;
    // 模拟另一个操作写入自有 fixture；恢复必须保留它，而不是强行覆盖。
    fixture
        .control
        .set_priority_raw(BELOW_NORMAL_PRIORITY_CLASS.0)?;
    let conflict_error = rt
        .block_on(performance::tn_stop_session())
        .err()
        .ok_or("外部优先级变化后停止竟然成功，冲突保护未生效")?;
    let failed = performance::session_status();
    let conflict = fixture.control.read()?;
    require(
        failed.state == "restore_failed" && !failed.errors.is_empty(),
        "冲突未报告 restore_failed",
    )?;
    require(
        conflict.priority == BELOW_NORMAL_PRIORITY_CLASS.0,
        "恢复覆盖了外部优先级",
    )?;
    let retained = read_json(&data.join("active-session.json"))?;
    require(
        retained["state"] == "restore_failed",
        "冲突后未保留可重试日志",
    )?;
    fixture
        .control
        .set_priority_raw(ABOVE_NORMAL_PRIORITY_CLASS.0)?;
    stop(&rt)?;
    let restored = fixture.control.read()?;
    same_settings(&restored, &original)?;
    assert_archived(data, session.id.as_deref().unwrap())?;
    record(
        run,
        cases,
        json!({"name":"external_priority_conflict_and_retry","status":"passed",
        "session":session,"error":conflict_error,"conflict_status":failed,"retained_journal":retained,
        "external_value_preserved":snapshot(&conflict),"restored":snapshot(&restored)}),
    )?;

    let session = start(&rt, fixture.pid(), "priority_above_normal")?;
    fixture.finish()?;
    stop(&rt)?;
    let archived = assert_archived(data, session.id.as_deref().unwrap())?;
    record(
        run,
        cases,
        json!({"name":"exited_fixture_cleans_journal","status":"passed",
        "session":session,"process_alive":fixture.control.is_alive()?,"archived":archived}),
    )?;

    // owner 正常退出但故意不调用停止；新进程从磁盘初始化 JOURNAL 后执行启动恢复。
    let mut persistent_fixture = Fixture::spawn(run)?;
    let persistent_original = persistent_fixture.control.read()?;
    let owner = run_helper(run, persistent_fixture.pid(), "--owner-session")?;
    let owner_applied = persistent_fixture.control.read()?;
    require(
        owner_applied.priority == ABOVE_NORMAL_PRIORITY_CLASS.0,
        "owner 退出后候选值没有留在 fixture",
    )?;
    require(
        run.join("persistent-data")
            .join("active-session.json")
            .is_file(),
        "owner 未留下持久恢复日志",
    )?;
    let recovered = run_helper(run, persistent_fixture.pid(), "--recover-session")?;
    let persistent_restored = persistent_fixture.control.read()?;
    same_settings(&persistent_restored, &persistent_original)?;
    require(
        owner["process_id"] != recovered["process_id"],
        "owner 和恢复必须是不同进程",
    )?;
    require(
        !run.join("persistent-data")
            .join("active-session.json")
            .exists(),
        "新进程恢复后活动日志仍存在",
    )?;
    record(
        run,
        cases,
        json!({"name":"fresh_process_startup_recovery","status":"passed",
        "owner":owner,"recovery":recovered,"original":snapshot(&persistent_original),
        "applied_after_owner_exit":snapshot(&owner_applied),"restored":snapshot(&persistent_restored)}),
    )?;
    persistent_fixture.finish()?;
    Ok(())
}

fn helper(run: &Path, pid: u32, mode: &str) -> CheckResult<Value> {
    let data = configure_isolation(run, "persistent-data")?;
    let control = ProcessControl::open(pid)?;
    verify_fixture(&control, run)?;
    let rt = runtime()?;
    if mode == "--owner-session" {
        require(
            performance::session_status().state == "idle",
            "owner 数据目录并非全新",
        )?;
        let before = control.read()?;
        let session = start(&rt, pid, "priority_above_normal")?;
        let applied = control.read()?;
        require(
            applied.priority == ABOVE_NORMAL_PRIORITY_CLASS.0,
            "owner 未实际施加候选",
        )?;
        Ok(
            json!({"status":"passed", "process_id":std::process::id(),"session":session,
            "original":snapshot(&before),"applied":snapshot(&applied),"stop_intentionally_omitted":true}),
        )
    } else {
        let journal = read_json(&data.join("active-session.json"))?;
        require(
            journal["pid"].as_u64() == Some(pid as u64),
            "待恢复日志不是本次 fixture",
        )?;
        let pending = performance::session_status();
        require(
            pending.state == "recovery_required",
            "新进程未从持久日志进入 recovery_required",
        )?;
        performance::recover_on_startup();
        let status = performance::session_status();
        require(
            status.state == "idle",
            &format!("启动恢复未完成: {:?}", status.errors),
        )?;
        let restored = control.read()?;
        require(
            journal["original"]["priority"].as_u64() == Some(restored.priority as u64)
                && journal["original"]["cpu_sets"] == json!(restored.cpu_sets),
            "启动恢复没有恢复日志原值",
        )?;
        let archived = assert_archived(&data, journal["id"].as_str().ok_or("恢复日志缺 ID")?)?;
        Ok(
            json!({"status":"passed", "process_id":std::process::id(),"initial_status":pending,
            "final_status":status,"restored":snapshot(&restored),"archived":archived}),
        )
    }
}

fn run_helper(run: &Path, pid: u32, mode: &str) -> CheckResult<Value> {
    let name = mode.trim_start_matches('-');
    let stdout =
        fs::File::create(run.join(format!("{name}.stdout.log"))).map_err(|e| e.to_string())?;
    let stderr =
        fs::File::create(run.join(format!("{name}.stderr.log"))).map_err(|e| e.to_string())?;
    let child = Command::new(std::env::current_exe().map_err(|e| e.to_string())?)
        .arg(mode)
        .arg(run)
        .arg(pid.to_string())
        .stdin(Stdio::null())
        .stdout(Stdio::from(stdout))
        .stderr(Stdio::from(stderr))
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .map_err(|e| e.to_string())?;
    let mut child = scopeguard::guard(child, |mut child| {
        if matches!(child.try_wait(), Ok(None)) {
            let _ = child.kill();
            let _ = child.wait();
        }
    });
    let deadline = Instant::now() + Duration::from_secs(30);
    let status = loop {
        if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
            break status;
        }
        require(Instant::now() < deadline, "独立会话子进程执行超时")?;
        std::thread::sleep(Duration::from_millis(20));
    };
    let result = read_json(&run.join(format!("{name}.json")))?;
    require(
        status.success() && result["status"] == "passed",
        &format!("{name} 失败: {result}"),
    )?;
    Ok(result)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    // 必须在任何库状态或目录初始化之前拒绝 release，不能写入真实 AppData。
    require(
        cfg!(debug_assertions),
        "仅允许 cargo run --example session_acceptance（不带 --release）",
    )?;
    let args: Vec<_> = std::env::args_os().collect();
    let mode = args
        .get(1)
        .map(|v| v.to_string_lossy().into_owned())
        .unwrap_or_default();
    if mode == "--fixture-worker" {
        fixture_worker();
        return Ok(());
    }
    if matches!(mode.as_str(), "--owner-session" | "--recover-session") {
        let run = PathBuf::from(args.get(2).ok_or("缺少验收目录")?);
        let pid = args
            .get(3)
            .ok_or("缺少自有 PID")?
            .to_string_lossy()
            .parse::<u32>()?;
        // 在验证目录之前不能写错误报告到调用方提供的任意位置。
        configure_isolation(&run, "persistent-data")?;
        let result = helper(&run, pid, &mode);
        let output = match &result {
            Ok(value) => value.clone(),
            Err(error) => json!({"status":"failed","error":error,"process_id":std::process::id()}),
        };
        write_json(
            &run.join(format!("{}.json", mode.trim_start_matches('-'))),
            &output,
        )?;
        result?;
        return Ok(());
    }
    require(mode.is_empty(), "未知例程参数")?;
    let run = artifact_root().join(format!("session-{}", performance::new_id()));
    fs::create_dir_all(run.join("fixture").join("NarakaBladepoint_Data"))?;
    let run = run.canonicalize()?;
    write_json(
        &run.join("fixture-only.json"),
        &json!({
            "scope":"owned_fixture_not_game","description":"本目录 Naraka.exe 是验收程序副本，不是游戏",
        }),
    )?;
    fs::copy(
        std::env::current_exe()?,
        run.join("fixture").join("Naraka.exe"),
    )?;
    fs::write(
        run.join("fixture")
            .join("NarakaBladepoint_Data")
            .join("QualitySettingsData.txt"),
        "{\"fixture_only\":true,\"width\":1280,\"height\":720}\n",
    )?;
    let data = configure_isolation(&run, "transaction-data")?;
    let mut cases = Vec::new();
    report(&run, &cases, "in_progress", None)?;
    let result = run_checks(&run, &data, &mut cases);
    // run_checks 返回时自有 fixture 已退出；清理残留事务，不隐藏原始验收失败。
    if let Err(error) = &result {
        let cleanup = performance::restore_on_exit();
        cases.push(json!({"name":"failure_cleanup", "result":cleanup}));
        report(&run, &cases, "failed", Some(error))?;
    } else {
        report(&run, &cases, "passed", None)?;
    }
    println!(
        "非游戏 fixture 会话验收：{}\n证据：{}",
        if result.is_ok() { "passed" } else { "failed" },
        run.join("report.json").display()
    );
    result?;
    Ok(())
}
