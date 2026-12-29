# PresentMon

开发机测量工具固定为官方 PresentMon 2.6.0 Console x64，2026-10-23 核验。旧 2.3.1 在关闭显示跟踪的 v2 路径存在重复输出，已用自有 D3D11 进程实测新版不再出现该问题；完整显示跟踪仍有独立限制，见 `docs/performance/capture-diagnosis.md`。

- 来源：https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.0
- 文件：https://github.com/GameTechDev/PresentMon/releases/download/v2.6.0/PresentMon-2.6.0-x64.exe
- SHA256：`b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af`
- 本地名称：`PresentMon.exe`（二进制不提交 Git）
- 已检查 `--help` 支持 `--v2_metrics`、`--track_frame_type`、`--delay`、`--timed`、独立 `--session_name` 和 `--no_track_display --no_track_gpu --no_track_input`；每次产品采集仍检查 hash、版本和必要选项。
- 只使用 Console ETW 功能；不安装服务，不启用覆盖层或实验注入功能。

便携发布时将本目录（含官方许可）放到 exe 旁的 `tools/presentmon`，或者在采集界面选择本机官方工具路径。下载文件的 hash 记录用于重现，不能代替平台签名验证。

应用采集模式显式关闭显示、GPU 和输入跟踪，产出 Present/CPU 帧间隔；不提供显示 FPS、GPU 耗时、帧生成分类或输入到光子延迟。完整模式保留独立选择，不自动切换。
