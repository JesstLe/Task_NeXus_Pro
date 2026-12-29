# PresentMon 无 CSV 调查

更新：2026-10-23。范围是自有非游戏渲染进程；未启动真实游戏、未修改真实游戏、驱动、服务或系统安全设置。

**已修复两项独立阻断：UTF-16LE 帮助被吞空的产品解码缺陷已由真实 CLI 重新通过准入；PresentMon 2.3.1 在关闭显示跟踪的 v2 路径重复输出，已定位官方源码原因，并用 2.6.0 在持续 S_OK 的 D3D11 进程上验证不再重复。产品固定升级 2.6.0，UI/CLI 默认显式选择应用采集。仍未解决：2.6.0 完整显示跟踪在持续 S_OK 场景仍退出 0 且无 CSV；其底层显示事件关联原因未确定，升级不等于完整显示测量已成功。**

## 当前已证实的事实

旧 `RenderFixture.cs` 是 WPF 动画，没有记录真实 adapter、swapchain 或 Present 返回值。既有日志只有 `Started recording / Stopped recording` 且无 CSV，因此不能用那次运行认定图形渲染有效，也不能据此认定 PresentMon 成功。

本轮新增 `tools/render-fixture/D3D11Fixture.cpp`，由现有 MSVC 14.44 / Windows SDK 22621 编译。直接创建硬件 D3D11 device、640×360 flip-discard swapchain，再循环清屏和 Present；没有软件渲染回退。分别测试窗口隐藏和由程序自身显式显示，均隐藏启动工具及控制台。

| 证据目录（均在 `artifacts/acceptance/`） | 执行情况 | 结果 |
| --- | --- | --- |
| `d3d11-hidden-full-20261022-192613-382` | 默认受限执行上下文，2.3.1，隐藏窗口 | RTX 3080、D3D11 feature level 11.0、SessionId 1、WinSta0/Default；前 16 秒 1041 次 Present 均 S_OK。PresentMon stderr 明确 `failed to start trace session: access denied`，无 CSV。 |
| `d3d11-visible-full-20261022-192630-722` | 默认受限执行上下文，2.3.1，显式显示自有窗口 | 窗口可见且未最小化，前 16 秒 1042 次 Present 均 S_OK，设备错误为 0。PresentMon 同样因 ETW access denied 失败。 |
| `d3d11-visible-full-20261022-192719-698` | 获准的沙箱外执行，2.3.1，同一完整采集参数 | PID 16216，RTX 3080，SessionId 1，PresentMon 退出码 0；生成 70744 字节、486 行 CSV。24.024 秒内 1003 次 Present 全为 DXGI_STATUS_OCCLUDED，全部 CSV DisplayedTime=NA，484 行 Other、2 行 Composed: Flip。 |
| `d3d11-visible-full-20261022-193015-102` | 主任务正常执行上下文，2.3.1，完整跟踪 | PID 27732，RTX 3080，SessionId 1，1742 次 Present 全 S_OK、窗口可见、无设备错误；PresentMon 退出 0 但无 CSV，脚本正确报告 no_csv。与受限上下文的 access denied 是不同失败路径。 |
| `d3d11-visible-full-20261022-193116-815` | 主任务正常执行上下文，2.6.0，完整跟踪 | PID 22696，退出 0，598 行 CSV 全为 DisplayedTime=NA、PresentMode=Other。renderer 全程 1082 次调用含 23 次 S_OK、1059 次 OCCLUDED；不能把这次 CSV 成功归因为新版修好了实际显示。 |
| `d3d11-visible-minimal-20261022-193424-928` | 主任务正常执行上下文，2.3.1，关闭 GPU/display，窗口可见 | PID 26444，退出 0，490 行 CSV；renderer 886 次调用全为 OCCLUDED。CSV 不含 DisplayedTime/FrameType/GPU 字段，这是该跟踪模式主动不记录，不是“显示时间全 NA”。 |
| `d3d11-hidden-minimal-20261022-193546-855` | 主任务正常执行上下文，2.3.1，关闭 GPU/display，窗口隐藏 | PID 9768，退出 0，493 行 CSV；renderer 890 次调用全为 OCCLUDED，此轮不证明 S_OK 场景可用。 |
| `cli-capture-20261022-194237-129` | BOM 修复后的真实 CLI，2.3.1 application/v2 | 自有 renderer PID 21916，2151 次 Present 全 S_OK；生成 3879 行 CSV，但仅 1940 个不同 CPUStartQPCTime，1939 组重复时间戳及 1939 个小于 1 ms 的重复计算值。解析器未挑选较大值，因有效间隔合计不足而如实失败。 |
| `d3d11-visible-minimal-20261022-194447-434` | 主任务正常执行上下文，2.6.0 application/v2 | PID 40916，1736 次 Present 全 S_OK、0 遮挡；15 秒采集生成 964 行，CPUStartQPCTime 无重复，帧时间约 15 ms。证明新版修复应用模式的重复输出。 |
| `d3d11-visible-minimal-20261022-194514-715` | 主任务正常执行上下文，2.3.1 application/v1 | PID 5352，1736 次 Present 全 S_OK、0 遮挡；15 秒采集生成 962 行，msBetweenPresents 正常。独立支持问题位于旧 v2 输出路径；产品选择新版 v2，未改用 v1。 |
| `d3d11-visible-full-20261022-194609-534` | 主任务正常执行上下文，2.6.0 full/v2 | PID 17072，1747 次 Present 全 S_OK、窗口可见、0 遮挡及设备错误；PresentMon 退出 0 仍无 CSV。完整显示跟踪问题继续存在。 |

前两轮的初版脚本在采集器立即失败后只等待 renderer 15 秒，提前以 harness timeout 收尾，所以仅保留约 16 秒 JSONL；该等待期限现已修正，不能把提前结束误归因为 D3D11 卡死。它们的 ETW access denied 是原始工具 stderr 的直接证据。

第三轮原始 CSV SHA256：`D086C67C6CEBA690162F5B248EDA1CE92403E0C11CA73F9ADF04C4946913424A`。该轮证明 2.3.1 的按 PID ETW → CSV 链路在此系统可以工作，排除了“这个版本在此系统完全不能输出”的泛化结论。但遮挡 Present 不是显示成功，CSV 全部未显示，不能证明真实可见帧、游戏收益或输入延迟。

后三轮 CSV 指纹分别为：2.6.0 full `82B5DFA79169E344CE78BF6EF8A1A5FDC6C8A78E14998B11CEA68A1C5FD22876`；2.3.1 visible/minimal `07E11087ADBA270D689AC85F7C90DD489D5CC4C5F6B6BA14BF3081B73C6256BC`；2.3.1 hidden/minimal `7E0AB54378EECD3F0C61ADE4B52109F1B71DB1B2E9C2685CE15A0994540AFDA5`。

持续 S_OK 对照的 CSV 指纹：2.6.0 application/v2 `DA03CCC9485D2D55E5288AA3A1A5F425A51E40B30E19D8BFCB6A47287E08E275`；2.3.1 application/v1 `9C5A63EE60E5846E1BD4792EB9EB49D5B1E6C726234A36BEDDFD16CF413A48A8`。renderer 运行时长包含采集前后缓冲，累计 Present 次数不能直接与 15 秒采集行数比较。

`TokenElevation=1` 不能单独证明当前执行令牌具备启动 ETW 所需的全部权限；本轮 renderer 的 elevation 字段均为 1，而受限上下文里的 PresentMon 仍明确报告权限不足。不同执行上下文必须保留区别，不能把这种权限问题和旧 WPF 的空采集直接合并成同一个根因。

## 复现工具与约束

真实 CLI 准入另定位到独立解码缺陷：`cli-capture-20261022-193958-438/data/benchmarks/20261022T193959567778400-33872-0/presentmon-help.stderr.txt` 为 10190 字节，开头 `FF FE 50 00 72 00 65 00`，即 UTF-16LE BOM + PresentMon 帮助；stdout 仅两字节 BOM。旧 `read_to_string(...).unwrap_or_default()` 将两份日志都吞为空，导致错误报告“帮助未确认版本”。新增 BOM 感知读取后，`cli-capture-20261022-194237-129` 已通过版本/选项准入并生成 CSV；帮助和采集 stderr 同时修复，原始文件未被转码或覆盖。其后 CSV 分析失败是下述旧 v2 双输出，不是解码修复无效。

- `Build-D3D11Fixture.ps1` 只使用已安装的 MSVC/Windows SDK，输出 EXE 与 OBJ 至本地 artifact 目录。
- `Run-D3D11Capture.ps1` 记录工具路径、版本/hash、实际参数、两进程 PID/SessionId、renderer 日志和 CSV 行数/hash。无 CSV、零行或非零退出码均真实失败，错误报告保留。
- 脚本 `full` 与产品完整模式使用相同参数组合：`--process_id`、独立 `--session_name`、`--delay 2`、`--timed`、`--terminate_after_timed`、`--terminate_on_proc_exit`、`--no_console_stats`、`--v2_metrics`、`--track_frame_type`、`--qpc_time_ms`、`--no_track_input`。
- 脚本 `minimal` 对应产品显式 `application`：关闭 GPU/display tracking 并移除 frame-type 跟踪。新版 UI/CLI 默认显式传 application，不是 full 失败后自动降级。
- 诊断脚本保留两种官方 hash 供复现旧问题；产品采集只接受固定 2.6.0，SHA256 为 `b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af`。
- 只终止自己生成的唯一 ETW session。无服务安装、无驱动更新、无安全组或权限设置更改，也不自动触发 UAC。

## 官方语义和待验证内容

[Microsoft Present 文档](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgiswapchain-present) 区分 S_OK、设备错误和 DXGI_STATUS_OCCLUDED。因此 fixture 分开计数，遮挡结果不计为成功显示。

[PresentMon 2.6.0 Console README](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/README-ConsoleApplication.md) 说明 PID 过滤、独立 session、CSV 参数和显示字段；帧类型跟踪依赖应用/驱动 instrumentation，不能凭列名推断真实游戏的帧生成状态。

[官方 2.6.0 release notes](https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.0) 提到 newer OS DDI flip events、per-flip timestamps 和 NVIDIA custom flip manifest。实际升级依据是 application/v2 重复输出已修正的源码与运行证据；不能仅根据这些 release notes 宣称本机完整显示采集已修复。

## 官方源码所示的输出条件

[2.3.1 Consumer 的 Present 完成处理](https://github.com/GameTechDev/PresentMon/blob/v2.3.1/PresentData/PresentMonTraceConsumer.cpp#L2334) 对 OCCLUDED 直接标记丢弃并完成；S_OK 在开启 display tracking 时继续等待 DXGK/Win32K 事件，关闭 display tracking 则直接完成。[输出线程](https://github.com/GameTechDev/PresentMon/blob/v2.3.1/PresentMon/OutputThread.cpp#L737) 跳过 lost/failed present。[CSV 写入](https://github.com/GameTechDev/PresentMon/blob/v2.3.1/PresentMon/CsvOutput.cpp#L579) 直到首个可输出帧才创建文件，创建失败也返回而不输出行。持续 S_OK 的 application 成功与 full 无 CSV 对照进一步缩小到完整跟踪路径；尚无原始 ETL/provider 关联证据，不能断言具体丢失事件、驱动或 OS 就是根因。

## 旧 v2 重复输出的已确认机制

2.3.1 no_track_display 把 S_OK Present 标记为 Presented，但不填充 Displayed 列表。[ReportMetrics](https://github.com/GameTechDev/PresentMon/blob/v2.3.1/PresentMon/OutputThread.cpp#L551) 只看 Presented 就先调用 Helper，再将同一 Present 放入等待队列；下一帧又调用它。空 Displayed 仍进入 Helper 的 do/while，输出并更新上一帧状态。第二次计算已将 CPUStart 移到自身 Present 结束，CPUBusy 夹为零，只留下 CPUWait；下一真实帧再次使用相同 CPUStart。因此原件出现约 15 ms、0.05 ms 与重复时间戳交替。它是输出层重复处理，不是已证明的 ETW 事件双完成。

[2.3.1 ReportMetrics1](https://github.com/GameTechDev/PresentMon/blob/v2.3.1/PresentMon/OutputThread.cpp#L256) 每个 Present 只输出一次相邻 PresentStart 差值，解释了 v1 对照正常。[2.6.0 UnifiedSwapChain](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/IntelPresentMon/CommonUtilities/mc/UnifiedSwapChain.cpp#L69) 只有 Presented 且显示列表非空才进入等待队列；[MetricsCalculator](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/IntelPresentMon/CommonUtilities/mc/MetricsCalculator.cpp#L90) 对未记录显示的 Present 返回一个结果并更新状态。持续 S_OK 的 964 行、零重复对照与该修复一致。

保留旧失败 CSV 及失败记录，不按重复时间戳挑大值，不插值或补造间隔，也不放宽样本门槛。产品固定 2.6.0/v2；历史旧工具结果不与新版结果自动混为同口径。

产品分析已增加 `display_evidence`，全 NA 只报告显示证据缺失，保留原有帧时间统计。采集诊断区分权限失败、其他非零退出、零退出无文件和空文件；详细接口见 measurement。32 项 Rust 单测已分批通过，最终采集相关 15 项再次通过。

## 产品 CLI 最终采集验收

`tools/render-fixture/Run-CliCapture.ps1` 使用隔离 debug 数据目录，真实启动 `tn-cli.exe` 与本项目 D3D11 fixture，按产品会话、版本准入、ETW、CSV 分析、记录落盘、会话恢复路径完成验收。证据：`artifacts/acceptance/cli-capture-20261022-194930-995/report.json`。

- 固定官方 2.6.0，模式 application，预热 2 秒、采集 30 秒。
- 1,944 个有效帧间隔，0 个无效帧；实际跨度 29.9948202 秒，间隔合计 30.00984 秒，通过原有 90% 时间门槛。
- 原始 CSV SHA256：`b088816459245be78d9b4d0d3acaf63681daba1b9b7ec042ad625e9ca904a42c`。
- renderer 最后日志记录 2,151 次 Present 全部 S_OK、0 遮挡、0 失败；累计时长包含采集前后，不能直接当作 CSV 应有帧数。
- 独立预热取消用例返回 cancelled、CLI 退出 130，优先级候选会话自动恢复；成功采集也自动恢复。两轮均保留原始文件与恢复记录。
- 该样本的显示证据是 unavailable；没有测显示 FPS、GPU 用时或输入到屏幕延迟。

持续 S_OK 的完整显示跟踪仍未解决；应用模式成功不证明真实游戏收益。本轮没有将 fixture 命名符合产品准入条件解释成真实永劫运行。
