# 非游戏会话事务验收

更新：2026-10-23。例程：`src-tauri/examples/session_acceptance.rs`。

## 范围和运行方法

该例程将自己的可执行文件复制到本轮新建的 `artifacts/acceptance/session-<id>/fixture/Naraka.exe`，写入最小 `NarakaBladepoint_Data/QualitySettingsData.txt`，创建自己的等待进程。名称用于走与游戏相同的后端准入路径；该文件不是永劫无间，不运行游戏逻辑，不代表游戏兼容性或性能收益。

从 `src-tauri` 执行：

```powershell
cargo run --example session_acceptance
```

只允许调试构建。例程在任何库状态初始化之前拒绝 release，避免正式版忽略 `TN_PERFORMANCE_DATA_DIR` 后落到正常 AppData。日志目录必须是本仓库 `artifacts/acceptance` 内带专用标记的本轮目录，设置环境变量后再确认 `performance::data_dir()` 的真实返回值。不会读取或修改真实游戏安装目录，也不操作其他游戏 PID。

每次运行保留 `report.json`、原始/应用/恢复设置、活动日志和恢复归档；跨进程验证另保留 owner/recovery 子进程报告与 stdout/stderr。所有断言失败均返回非零退出码并保留已完成步骤，不把未知或失败标成通过。

## 已实现的验收路径

1. 通过真实 `tn_start_session` / `tn_stop_session` 依次运行 `baseline`、`priority_above_normal`、`physical_cores`。从 Windows 独立读回优先级、硬亲和性和原始 CPU Set IDs，检查原值已记入恢复日志，再验证停止后完整恢复与日志归档。CPU Sets 候选另校验每个物理核恰好一个逻辑线程。
2. 活动 AboveNormal 会话期间，仅对自有 fixture 模拟外部写入 BelowNormal。停止必须失败、保持外部值并留下 `restore_failed` 日志；把自有 fixture 调回该会话候选值后重试，必须恢复最初的 Normal 和 CPU Sets。
3. 在活动会话期间让自有 fixture 退出。停止必须核验进程已结束，归档恢复日志并删除 `active-session.json`，不向其他进程写入。
4. 新建 fixture，由独立 owner 子进程创建 AboveNormal 会话后故意退出且不停止。另一新进程读取磁盘日志，必须先报告 `recovery_required`，再调用 `recover_on_startup` 恢复原值并清理活动日志。主进程再次读回 Windows 设置，避免只验证子进程自报结果。

等待 fixture 由父进程持有的标准输入管道控制退出，额外设三分钟寿命上限；异常路径只终止本例程创建的子进程。跨进程 owner/recovery 各有 30 秒期限。专用验收目录和证据不会自动删除。

## 实现边界与验证状态

本例程补充会话事务验证，区别于 `process_acceptance.rs` 的底层 Windows API 往返验证。初始 fixture 值设为 Normal、空 CPU Sets，使 AboveNormal 候选确实产生实际变更；该初始化只针对自有子进程。CPU Sets 验收要求当前硬件存在 SMT、单处理器组、没有继承的硬亲和性限制；不满足会明确失败，不冒充通过。

owner 案例模拟的是“日志落盘且设置已应用，拥有者未调用清理便退出”，不模拟断电、文件系统损坏、拒绝访问或写入中途崩溃。没有覆盖真实游戏启动、反作弊、渲染、输入延迟或收益结论。

已由主任务集中执行 `cargo run --example session_acceptance -j 1`，退出码 0，全部路径通过。证据为 `artifacts/acceptance/session-36712-1792696399150569000/report.json`。7800X3D 的 CPU Sets 候选实际选中逻辑核 0/2/4/6/8/10/12/14，停止后恢复原始空集合；独立 owner 退出后保留的 AboveNormal 也由新进程恢复为原始 Normal。该结果仅证明自有 fixture 上的事务行为，不是游戏性能验收。
