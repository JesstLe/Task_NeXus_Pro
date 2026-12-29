# 可审计性能测量

更新：2026-10-23。实现文件：`src-tauri/src/benchmark.rs`。

## 目标与范围

测量实际永劫无间进程的帧时间，保存原始证据，再比较重复 A/B 样本。只读游戏、硬件和进程状态；不注入 DLL，不开启覆盖层，不修改游戏文件、调度或全局系统设置。`label` 是用户标签；“候选”“优化后”等文字不证明某项优化已经生效。

帧时间不能换算为输入到光子的端到端延迟。本模块不提供这种延迟指标，采集还显式关闭 input tracking。应用渲染吞吐、生成帧和显示帧率分别处理。

## 官方依据及固定工具

固定使用官方 PresentMon 2.6.0 x64 Console，显式指定 `--v2_metrics`，避免默认 schema 漂移。已核对 [2.6.0 Console README](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/README-ConsoleApplication.md) 与实际 CSV；该模式输出 `FrameTime`，代表 CPU 帧间隔。解析器兼容明确名为 `CPUFrameTime` 的输入，保留原列名，比较时不混用口径。升级依据是旧 2.3.1 的 application/v2 重复输出已由官方源码和真实 D3D11 对照确认，新版修正此路径，详见 `capture-diagnosis.md`；升级不代表完整显示关联问题已解决。

工具优先从应用 EXE 旁 `tools/presentmon/PresentMon.exe` 查找，再查工作目录和开发仓库目录；可以指定 `tool_path`。所有路径都先核对固定 SHA256，再运行帮助检查必要选项：

`b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af`

来源和本地帮助验证记录见 `tools/presentmon/README.md`。该指纹固定本轮取得的官方二进制，不等于代码签名验证。发布时要携带工具及官方许可；缺失、版本不符或启动失败均真实报错，CSV 导入仍可用。

`full` 模式的实际采集参数（后端未传模式时保留旧请求的 full 行为）：

```text
--process_id <已核验PID>
--output_file <本次目录/raw.csv>
--session_name TaskNexus-<唯一记录ID>
--delay <0..30秒>
--timed <30..180秒>
--terminate_after_timed
--terminate_on_proc_exit
--no_console_stats
--v2_metrics
--track_frame_type
--qpc_time_ms
--no_track_input
```

可显式选择 `collection_mode="application"`：保留 PID、定时和 v2 指标参数，移除 `--track_frame_type`，新增 `--no_track_display --no_track_gpu`；`--no_track_input` 保持关闭。[2.6.0 官方 README](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/README-ConsoleApplication.md#command-line-options) 与帮助已确认：此路径不继续追踪到显示，不追踪 GPU 工作耗时；关闭显示跟踪时须同时关闭 GPU/input 跟踪。

该模式只观测应用 Present/CPU 间隔，不提供显示时间、GPU 用时或帧生成分类证据，不能声称显示 FPS、端到端延迟或“已排除全部插帧”。新版 UI/CLI 默认显式传 `application`，完整模式保留为高级选择；失败后不静默切换，后端旧请求未传模式仍使用 `full`。两种模式均固定 2.6.0。当前机器的 D3D11 S_OK 对照已证明 application 输出正常，而 2.6.0 full 仍退出 0 且无 CSV；具体显示事件关联失败原因尚未确认。

只根据后端读取到的真实进程名与 EXE 路径接受 `NarakaBladepoint.exe` 或 `Naraka.exe`；对应 `*_Data` 目录必须存在。采集期间持有只读进程句柄，结束时再次核验进程身份。此检查确认运行对象和安装目录，不宣称完成发行商数字签名鉴定。独立 ETW session 名称不来自 UI。开始采集不停止现有 session；用户取消或采集超时时，仅使用 `--terminate_existing_session --session_name <本 worker 生成的唯一名称>` 请求结束本次 session，不使用默认名称，也不结束其他采集。

## 命令与数据

命令注册由 `main.rs` 集成，模块导出由 `lib.rs` 集成；本模块不自动启动采集。

| 命令 | 参数 | 返回 |
| --- | --- | --- |
| `tn_start_capture` | `request: {pid,duration_seconds,warmup_seconds,label,scenario,collection_mode?,tool_path?,game_config_path?,scenario_evidence_path?}` | `CaptureStatus`，准备完成后后台采集 |
| `tn_capture_status` | 无 | 当前状态、经过/剩余秒数、记录 ID、真实错误 |
| `tn_cancel_capture` | 无 | 请求取消本次采集，返回 `cancelling`；结束后为 `cancelled` |
| `tn_import_capture` | `path,label,scenario` | 保留原件并分析后的 `BenchmarkRecord` |
| `tn_list_benchmarks` | 无 | 成功和失败的持久化记录 |
| `tn_compare_benchmarks` | `baselineIds,candidateIds` | 按数组顺序配对的差异与可比性报告 |

Rust/返回 JSON 字段为 snake_case；Tauri 顶层多词命令参数遵循 camelCase。采集中状态为 `preparing / warming_up / capturing / analyzing / cancelling`，最终为 `completed / failed / cancelled`。重复采集被拒绝。前端在采集中避免改变试验会话或画质；退出保护可使用 `is_capture_active()`。取消不生成成功指标，原始文件和取消状态仍保存。

CLI 可复用 `pub fn diagnose_capture_output(exit_code: Option<i32>, stderr: &str, csv_path: &Path) -> Result<(), String>`，实时采集也调用该函数。它区分 ETW 启动 access denied、其他非零退出、零退出但无 CSV、空文件；没有 CSV 不等于游戏一定未渲染，也可能是显示事件未关联或工具创建文件失败。只有表头/错误 PID 由后续 CSV 分析分别报告。不会因失败自动提权或更换跟踪口径。

工具日志使用 `pub fn read_presentmon_output(path: &Path) -> Result<String, String>`：先识别 UTF-16LE/BE BOM，再处理 UTF-8 BOM 或已有 UTF-8/GBK 回退。实测官方 2.3.1 直接重定向 help 到文件输出 UTF-16LE（`FF FE`）；仅用 `read_to_string` 会把完整帮助误判为不可读。帮助 stdout/stderr 与采集 stderr 均共用此读取，原始字节文件保持不变，I/O 错误不吞为空字符串。

采集准入与试验会话开始/停止共用 `performance::OPERATIONS`：先等正在执行的会话变更完整结束，在同一锁内确认会话为 `active` 且 PID 与采集目标相同，再占用 active 采集状态；否则明确要求先开始目标游戏会话。由此确保旧自动调度已通过会话接管流程暂停、恢复完成。此后会话变更会被后端拒绝。该互斥不依赖 UI 禁用按钮，也不只依赖采集结束后的快照发现污染。CSV 导入不要求活动会话。

存储目录为 `%LOCALAPPDATA%/Task Nexus/performance/benchmarks/<id>/`。每次保留 `raw.csv`、`record.json`、工具帮助输出、采集 stdout/stderr。元数据采用现有 `performance::atomic_write` 原子替换；采集失败或进程中断也保留记录，绝不补造指标。

元数据记录 CSV 和工具 SHA256、工具版本、实际命令、`collection_mode`、PID/EXE 路径/启动时间/EXE SHA256、CPU、逻辑核心数、总内存、采集前后可用内存、GPU 与驱动版本、OS、画质文件路径/散列/分辨率/内容、会话实际快照、进程优先级/亲和性/CPU Sets 的起止读回。application 的限制写入 context.warnings，准备失败也保留已选择的模式；旧记录和导入缺少模式时保持 null，不猜测。GPU 驱动无法读取时明确未记录，不创建完整硬件指纹。画质配置默认从实际 EXE 旁 `*_Data/QualitySettingsData.txt` 读取。

附加场景证据只保存散列；它无法证明游戏实际执行了该场景。磁盘配置也无法证明游戏本轮已加载配置，起止读回无法排除两端之间的临时变化，因此这些限制始终写入报告。

## CSV 分析定义

- 识别 `Application / ProcessID / SwapChainAddress`；只分析 Naraka 进程。实时采集还限定所选 PID。按最多有效应用帧选择主交换链，存在其他活跃链时标注歧义。
- `msBetweenPresents` 表示相邻 Present 调用间隔；`FrameTime / CPUFrameTime / MsBetweenAppStart` 表示 CPU 应用帧间隔。保留 schema 和原列名，比较时检查口径相同。
- `TimeInSeconds` 以秒解释；`CPUStartQPCTime / CPUStartTime / CPUStartTimeInMs / TimeInMs` 按毫秒转换；明确带 `InSeconds` 的 CPU 列按秒。裸 QPC 和日期时间格式不猜测频率，直接拒绝。
- 有 `FrameType` 时只对 `Application` 统计；已知生成/重复帧计入 `generated_frames`，未知类型单列并排除。coverage 为 `reported_application` 表示按 CSV 报告的 Application 统计口径，不证明未标记插帧不存在；有未知类型时为 `unknown`，没有该列时为 `unavailable`。缺少该列时只能分析观测到的 Present/CPU 间隔，不能断言无帧生成。官方标记本身依赖应用/驱动支持，不能保证捕获所有插帧。
- `Dropped` 或 `DisplayedTime=NA` 单独计为未显示帧；其有效应用帧时间仍计入吞吐统计，因为它们同样消耗了应用处理时间。删除这类帧会美化吞吐。未提供显示状态时明确“未记录”，不是零丢帧。
- 分析版本 2 新增兼容旧记录的 `display_evidence`。只对主链最终有效应用样本记录正的 DisplayedTime、NA/零值与无法解释的数量；全部 NA 保留帧统计，但明确没有已显示时间证据，不把生成帧的显示时间借给应用样本。缺列是 `unavailable`，仅旧 Dropped 标记是 `legacy_drop_flags_only`，不能冒充显示时长；旧 JSON 缺字段默认未知。正值状态 `reported_display_timing` 也仅是 CSV 报告证据，不是端到端延迟证明。
- 零、负数、NaN、无穷、缺失帧时间、无效显示状态和重复/逆序时间戳不填零、不插值，计为无效。实际长帧不按“异常值”删除。
- 平均 FPS = `1000 / mean(frame_time_ms)`，不是逐帧 FPS 的算术平均，也不是显示器真实显示 FPS。
- p50/p95/p99 使用 nearest-rank：排序后第 `ceil(N × p)` 个样本。
- 1% low = `1000 / 最慢 ceil(N × 1%) 个帧时间的均值`，不等同 `1000/p99`。
- 卡顿占比是有效样本中严格大于 33.3 ms、严格大于 50 ms 的帧数百分比。

至少 120 个有效应用/Present 间隔，且主链时间跨度和有效帧间隔合计均达到 10 秒才生成结果；人为拉开时间戳不能把 2 秒的有效样本冒充 20 秒。实时采集还要求这两个时长都覆盖请求时长的 90%，并且工具没有提前退出。CSV 最大 256 MiB、200 万行、64 个目标进程/交换链组合；未知 schema、损坏行、缺少时间单位、样本不足均失败。

## A/B 比较约束

每条记录只使用一次，基线/候选数量相同，按显式选择顺序配对。比较重新核对原始 CSV SHA256 并重新分析；复制同一 CSV 不算独立复测。配对检查场景标签、硬件与驱动、系统版本、游戏 EXE、分辨率、画质配置、工具、采集模式、采集边界稳定性、帧类型/无效样本、时长和统计口径；full/application 模式不同或未记录会明确指出。导入文件没有当时环境，始终不能严格可比。

差异为每对 `(candidate − baseline) / baseline × 100%`，summary 是各对差异的等权平均。FPS/1% low 越高越好，p99 越低越好。画质有意改变可以是试验变量，配置散列变化仍会被指出，因为收益不能只归因于进程调度。少于 3 对只展示差异，明确样本不足。即使达到 3 对并且记录条件匹配，现有 ETW 路径仍不能核验实际场景和游戏加载状态，所以 `strictly_comparable=false`、`conclusion_allowed=false`，不自动宣称优化提升或建立因果关系。

## 实现与验证状态

已实现 CSV 分析、单次真实定时采集、历史记录、原件校验、配对对比和配置/会话证据采集。纯单测覆盖旧 schema、v2/CPUFrameTime、BOM、生成帧/未知类型、主链选择、丢弃和无效行、时间戳、平均 FPS/1% low/分位数、重复样本、至少 3 对条件、PID 与命令作用域。由主代理集中运行 `cargo test --lib benchmark::tests`，避免开发过程中频繁测试。

本次实现阶段未启动游戏、未运行真实游戏采集、未修改任何真实系统/游戏设置。真实游戏收益与端到端输入延迟都尚未验证。受控非游戏 ETW smoke 即使通过，也只能证明采集链路，不能代替永劫无间实际验收。

已知限制：定向停止 session 的命令限时 5 秒，再最多等待自身采集子进程 5 秒；仍未退出则只结束自身子进程，并把 session 清理未核验写入记录。采集器超过定时窗口加 30 秒也走同一有限清理路径。不会为清理而停止不属于本次采集的会话。记录是本机证据文件及完整性散列，不是不可伪造的远程证明。
