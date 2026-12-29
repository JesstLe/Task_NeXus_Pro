# Task Nexus CLI

## 目的与范围

4.2.0 提供独立控制台程序 `tn-cli.exe`。与 GUI 共用 Rust 会话、文件事务及采集分析模块；不启动 WebView。stdout 为最终 JSON，stderr 为运行编号及阶段进度。无需桌面工具访问权限。

GUI 与 CLI 通过同一数据目录内的 Windows 文件共享锁互斥。退出 GUI（含托盘）后使用 CLI；不能同时写配置或控制会话。4.1.0 及更早程序没有此锁，使用新版 CLI 前须退出旧版。锁由内核随进程退出释放；不删除锁文件，不以 PID 文件判断占用。

## 使用

在便携包目录打开 PowerShell：

```powershell
.\tn-cli.exe --help
.\tn-cli.exe status
.\tn-cli.exe profile preview --path "D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data\QualitySettingsData.txt" --preset latency --fps-cap 180
.\tn-cli.exe profile apply --path "完整配置路径" --preset latency --fps-cap 180 --expected-hash "预览返回的 original_hash"
.\tn-cli.exe profile backups
.\tn-cli.exe profile restore --id "backup_id"
```

配置修改和恢复均要求游戏关闭；预览不会修改文件。修改前保留原字节备份，hash 冲突拒绝覆盖。`--fps-cap` 缺省表示不限帧，与 GUI 相同。

```powershell
.\tn-cli.exe session run --pid 1234 --preset priority_above_normal --seconds 60
.\tn-cli.exe capture run --pid 1234 --preset baseline --seconds 60 --warmup 10 --label baseline-1 --scenario training-route-1
.\tn-cli.exe capture run --pid 1234 --preset baseline --seconds 60 --warmup 10 --collection-mode application --label baseline-1 --scenario training-route-1
.\tn-cli.exe capture status
.\tn-cli.exe capture cancel --id "stderr 或 capture status 返回的 run_id"
.\tn-cli.exe session recover
```

`run` 在同一控制器内维持会话，定时结束/失败/取消后恢复原设置并读回。`Ctrl+C` 请求取消并等待恢复；也可在另一个终端 `capture cancel`（同样适用于限时会话）。取消响应仅表示请求已写入，最终运行结果的 `restored` 才表示恢复完成。强制终止进程、关闭控制台或断电无法保证即时恢复，重启后使用 `session recover`；冲突保留原恢复记录。不会因为一次新的 `run` 被拒绝而恢复前一次残留会话。

`capture status` 返回带更新时间的 CLI 快照和进程存活验证，不代表 GUI 内存状态。`status` 调用真实状态查询；另一个控制器占用时明确拒绝。可选 `--tool-path` 指定官方固定 hash 的 PresentMon；默认从便携包的 `tools/presentmon/PresentMon.exe` 查找。

4.2.0 CLI 默认显式选择 `application`，使用 `--no_track_display --no_track_gpu`，绕开本机未完成的显示事件关联，只测应用 Present/CPU 间隔。该模式没有显示和 GPU 证据，也不能区分未标识插帧，不表示鼠标到屏幕延迟。需要完整跟踪时明确指定 `--collection-mode full`；软件不会在失败后暗中换模式。原始参数、模式及证据缺失保存在记录内，跨模式不可当作同条件比较。固定工具为官方 2.6.0，避免已确认的 2.3.1 应用模式重复输出问题。

```powershell
.\tn-cli.exe benchmark import --path "C:\captures\run.csv" --label imported-1 --scenario training-route-1
.\tn-cli.exe benchmark list
.\tn-cli.exe benchmark compare --baseline "id1,id2,id3" --candidate "id4,id5,id6"
```

导入 CSV 缺少采集时上下文，不授予严格可比资格。即使 CSV 有有效统计，也不自动宣称配置更快。

## 诊断与验收

- 返回码：0 成功；1 业务/恢复失败；2 命令参数错误；130 已取消且恢复成功。
- ETW 访问拒绝会输出明确原因。需要当前账户/启动环境具备 ETW 权限；CLI 不自动更改账户权限或系统安全设置。
- `--build-info` 不创建数据目录，返回版本、`debug` 和 `data_override_supported`。只有 debug 构建接受 `TN_PERFORMANCE_DATA_DIR`，用于隔离验收。正式版始终使用 `%LOCALAPPDATA%\Task Nexus\performance`。
- 实现文件：`src-tauri/src/bin/tn-cli.rs`、`control_lock.rs`；GUI `.setup` 在初始化与恢复前取得相同锁。
- 集中验收结果见 `cli-acceptance.md`，采集根因与证据见 `capture-diagnosis.md`；此文档不把接口实现当作验收通过。
