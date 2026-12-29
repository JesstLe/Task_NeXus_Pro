# 独立 CLI 非游戏验收

更新：2026-10-23。脚本：`scripts/verify-cli.ps1`。本轮已完成真实 debug CLI 验收：12 项通过，0 项硬件跳过。结论限于自有 D3D11 fixture、配置复制品与明确标记的合成 CSV；本批次未启动真实游戏或执行 ETW 采集。

## 范围与隔离

- 使用真实 `tn-cli.exe` 子进程，验证 stdout JSON、退出码、跨进程文件锁、取消、持久恢复和文件事务；不通过直接调用 Rust 函数替代 CLI。
- 首先调用无业务副作用的 `--build-info`，要求 `debug=true`、`data_override_supported=true`。release 构建会在业务调用前被拒绝。随后确认控制器锁在本次隔离目录中生成。
- `TN_PERFORMANCE_DATA_DIR` 仅通过 `ProcessStartInfo.Environment` 传给 CLI 子进程，不修改调用者 shell 的环境。每次输出目录必须是仓库 `artifacts/acceptance` 下的新子目录；已有目录拒绝复用，所有证据保留。
- 真实 `QualitySettingsData.txt` 只读复制到验收目录，记录前后 SHA-256；所有 apply/restore 都对复制品执行。
- 把本项目构建的 `D3D11Fixture.exe` 复制为独立的 `Naraka.exe`，在专属 fixture 目录启动，命令行明确 `hidden`，最长运行 120 秒。它有 D3D11 呈现逻辑，没有游戏逻辑。通过真实路径、EXE hash、持有的进程句柄与创建时间约束目标；启动前若发现其他 Naraka/NarakaBladepoint 进程则拒绝运行。
- 脚本用只读 Win32 API 从 fixture 原始句柄核验优先级、硬掩码和原始 CPU Set IDs；不以 CLI 返回 `restored=true` 单独认定恢复成功。
- 不删除目录，不按名称结束进程。finally 只取消或终止自身持有的 CLI／fixture 子进程，必要时对本次隔离日志执行 recover。

## 用法

复现时先完成编译并确认路径，然后使用 PowerShell 7：

```powershell
pwsh -NoProfile -File scripts/verify-cli.ps1 `
  -CliPath E:\Documents\WorkSpace\TN\src-tauri\target\debug\tn-cli.exe `
  -FixturePath E:\Documents\WorkSpace\TN\artifacts\acceptance\d3d11-fixture-bin\D3D11Fixture.exe
```

路径以实际构建产物为准；可通过 `-QualitySource` 提供配置源副本，通过 `-OutputDirectory` 指定新的仓库内验收目录。脚本不构建 CLI／fixture，不自动请求提权，不启动真实游戏。

## 检查项

| 模块 | 预期与实际证据 |
| --- | --- |
| 参数与隔离 | build-info 校验；status 读真实硬件；缺参、PID 0、未知 preset、采集超限、未知选项均退出 2，且未生成运行快照 |
| 配置事务 | preview 不改文件；错误 expected hash 拒绝；apply 读回 hash；backups 包含备份；人为改动副本后 restore 冲突且保留新内容；恢复正确候选字节后逐字节还原原件 |
| 三种会话 | priority、physical、baseline 各定时运行；运行中读取真实设置；结束后比对原优先级／硬掩码／raw CPU Set IDs，并核对 restored 归档与活动日志清理 |
| 不支持硬件 | 没有 SMT、多处理器组或拓扑无法匹配时，physical 候选可明确记录 `skipped_unsupported_hardware`，不能标成生效通过 |
| 并发与取消 | run 持锁期间第二控制器 status 拒绝；capture status 可跨进程读取；错误取消 ID 不改变候选；正确取消后 run 退出 130 且内核状态恢复 |
| 崩溃与恢复 | 仅终止自有 CLI，保留父进程持有的原进程句柄；status 不应把死控制器报为存活；死控制器取消拒绝；新 run 被旧 journal 拒绝且不得擅自恢复它；显式 recover 恢复 fixture 并归档 |
| 合成 CSV | 生成 3 对、6 份不同 hash 的合成 CSV；import/list/compare 真实 CLI 路径；标签明确 SYNTHETIC；重复 ID 拒绝；比较必须不允许性能提升结论，且列出导入环境未核验 |

合成 CSV 的数值用于检查统计和比较接口，不是游戏测量。脚本报告固定记录 `game_acceptance=not_run`、`performance_benefit=not_measured`、`etw_capture=not_run_separate_acceptance`。真实 PresentMon `full`／`application` 模式采集由主任务单独验收，不与合成 CSV 证据混合。

## 输出与失败处理

每次运行输出 `report.json`、fixture 身份／原值、渲染器 JSONL、独立 CLI 调用参数、stdout JSON、stderr 进度以及隔离业务目录。只有断言通过后才追加 passed 条目；发生错误保留已经完成的结果与失败信息。硬件跳过单独标识，不能冒充完整验收。

本轮只读审查曾发现并交由主任务修复：新 run 启动失败后误清理旧 journal、CLI 与采集后端参数范围不一致、参数错误退出码不一致、只核对创建时间却不核对控制器存活。上述路径均已纳入本脚本，并在本轮真实 CLI 执行中通过对应断言。

## 已执行结果

主任务于北京时间 2026-10-23 03:41:13–03:41:26 集中执行，脚本报告为 `passed`，12 项均通过，未发生硬件跳过，`error=null`、`cleanup=[]`。本报告随后只读复核了 JSON、35 份命令退出码记录、5 份会话归档及配置原件／恢复副本 SHA-256，未重复运行测试。

证据目录：[`artifacts/acceptance/cli-20261022-194113-90da87de6abd40389cf77d4fdb26c29e`](../../artifacts/acceptance/cli-20261022-194113-90da87de6abd40389cf77d4fdb26c29e/)。总报告：[report.json](../../artifacts/acceptance/cli-20261022-194113-90da87de6abd40389cf77d4fdb26c29e/report.json)。目录被 Git 忽略，保留于本地；时间戳按 UTC 命名。

| 本轮证据 | 实际结果 |
| --- | --- |
| 构建与隔离 | `version=4.2.0`、`debug=true`、`data_override_supported=true`；控制器锁落在本次 `isolated-data` |
| 参数预检 | 5 个错误输入均退出 2，未创建会话运行快照 |
| 配置事务 | 预览只读、错误 hash 拒绝、apply 与备份清单一致；恢复冲突不覆盖外部改动；副本最终逐字节恢复原件 |
| 目标身份 | PID `29436`，原始创建时间 FILETIME `134371716755296914`；EXE 路径位于本次 `fixture` 目录，hash 与项目 D3D11 fixture 相同；设备创建返回 `0x00000000` |
| `priority_above_normal` | 内核读取优先级由正常 `32 / 0x20` 变为 `32768 / 0x8000`；定时结束后恢复 `32 / 0x20` |
| `physical_cores` | 活动期间默认 CPU Set IDs 为 `[256,258,260,262,264,266,268,270]`；结束后恢复原始空数组 `[]`，无硬件跳过 |
| `baseline` | 运行期间与结束后均保持原始优先级、默认 CPU Set IDs；三种 preset 的硬亲和性均保持 `65535 / 0xFFFF` |
| 并发与取消 | 第二控制器因锁占用退出 1；错误取消 ID 退出 1 且候选继续生效；正确取消后 run 退出 130，优先级恢复正常，CPU Sets／硬掩码与原值一致 |
| 崩溃与恢复 | 终止自有 CLI 后，保留原进程句柄仍正确识别 `owner_alive=false`；新 run 被遗留 journal 拒绝，journal hash 不变且没有擅自恢复；显式 recover 成功恢复原始内核状态 |
| 恢复持久记录 | 5 份会话归档均为 `state=restored`；复核时不存在 `active-session.json` |
| 合成导入与比较 | 6 份不同合成 CSV 正确导入并列出；3 对比较返回 `strictly_comparable=false`、`conclusion_allowed=false`，明确原始采集环境未核验；重复 ID 拒绝 |
| 安装目录原件 | 运行前、运行结束及文档复核时 hash 一致；已恢复副本也具有相同 hash |

本轮固定证据指纹如下。CLI 指纹对应此次被验收的构建，后续重编译产生的新二进制不能沿用该指纹。

| 文件 | SHA-256 |
| --- | --- |
| 验收 CLI | `4613760a70cb7dfd543ed180defe2ddb32c8b99cb4a913153ce2d595e99f7f2c` |
| D3D11 fixture | `5955eea58161738127467024bdac484c3f4c3e966b5bd09dfffbac69e171680f` |
| 原始及恢复后 QualitySettingsData.txt | `e7587f97945b41cb9a9f3236190eb89dafcfb615bbee747fea4a6cbd484f5650` |

### 验收边界

本批次验证了 CLI 业务路径及自有进程的真实恢复，没有验证游戏帧率或优化收益。合成 CSV 的 20 ms／10 ms 帧时间仅用于检查解析、统计及结论门槛，不构成实测性能数据。报告保留 `game_acceptance=not_run`、`performance_benefit=not_measured`、`etw_capture=not_run_separate_acceptance`。

独立真实采集发现的 PresentMon 帮助文本 UTF-16LE BOM 解码问题属于另一个采集批次；修复及采集结果由主任务单独记录，不追记为本轮已覆盖，也不影响这里已经完成的非采集断言。
