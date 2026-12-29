# 永劫无间性能工程

## 目标与验收

目标是提高永劫无间实际渲染吞吐、改善尾部帧时间与输入响应。项目设置的数量、优化按钮返回成功、显示的插帧 FPS 都不是验收标准。以同一场景交替重复 A/B，保留原始 PresentMon CSV、游戏配置摘要、机器及会话信息。没有实际采样时明确写未验证；软件帧时间不能代替鼠标到屏幕的硬件端到端延迟。

验收指标：平均 FPS（1000 / 平均帧间隔）、p50/p95/p99 帧时间、1% low 的明确定义、33.3/50ms 慢帧比例、采样时间与有效帧数。仅当 CSV 明确报告 Application 帧类型时标为应用帧口径；默认 application 采集没有帧类型字段，明确未核验。至少三组同场景重复才讨论稳定收益；出现明显尾部退化时不能只用平均 FPS 宣布胜出。联网游戏的服务器判定和链路延迟独立于本机帧率。

4.2.0 提供 GUI 与独立 CLI，使用固定 PresentMon 2.6.0。入口：[CLI 操作](cli.md)、[验证记录](validation.md)、[便携发布](release.md)、[研究参考手册](reference/index.html)。参考手册按条目记录字段、函数线索、原始证据和未确认关系；静态资源或反汇编发现不等于动态验收。

## 2026-10-23 现场

- CPU：AMD Ryzen 7 7800X3D，8 核 16 线程；GPU：NVIDIA GeForce RTX 3080。
- OS：Windows 11，build 26200；物理内存约 32GB，初次检查可用内存约 654MB，存在严重资源竞争。未终止用户进程。
- 游戏：`D:\Games\yjwj\Naraka\program\NarakaBladepoint.exe`，Unity 2019.4 系列已编译客户端。目录不是游戏源码。
- 配置：1920×1080、renderScale=1、帧率不限、VSync 关闭、Reflex=1、motion blur/ray tracing 关闭；文件中 enableDlssG=true，但该标记不代表 RTX 3080 实际支持或正在执行 DLSS Frame Generation。
- boot.config 的 customized-thread-max=8；不把“8 改 4”当作已证明的优化。
- 游戏未运行，尚无本机真实游戏帧时间或输入延迟基线。

## 决策

1. 保留 React/Tauri/Rust。瓶颈是缺少实测闭环、状态真伪与错误算法，不是 UI 框架。
2. 永劫工作台成为默认入口。旧系统级一键优化退出主流程；不自动修改 BCD、内核安全缓解、网络协议栈、驱动或固件。
3. 调度候选从原始状态、AboveNormal 优先级、每物理核一个线程的 CPU Sets 试验开始。后两者只是待测假设，不作为全硬件默认推荐。
4. 不注入游戏、不替换 DLL、不读写游戏进程内存、不绕过反作弊、不自动操作战斗输入。使用外部 ETW 采样及受支持 Windows API。
5. 会话控制持有原值快照，校验 PID 与创建时间，停止/退出/崩溃恢复有记录；旧规则与专用会话不能同时执行。
6. 游戏配置先预览差异，校验原文件 hash，写入前备份；游戏运行中拒绝写入，恢复时保护后续人工修改。
7. 低延迟候选保留分辨率与 Reflex 原值，关闭帧生成/垂直同步/动态模糊；竞技候选仅使用当前文件中已有的字段。候选实际生效与收益仍需游戏验证，未知字段不猜测、不删除。

## 模块进度

| 模块 | 实现记录 | 状态 |
| --- | --- | --- |
| 产品与边界 | 本文 | 已记录现场与设计原则 |
| 可逆会话 / 文件事务 | runtime.md | 已实现，非游戏集中验证 |
| 采集与分析 | measurement.md / capture-diagnosis.md | 2.6.0 应用模式真实非游戏采集与取消通过，完整显示跟踪仍有缺口 |
| 调度正确性 | scheduler.md | 已实现，底层进程控制往返通过 |
| 永劫工作台 | frontend.md | React + mockIPC 14/14，原生桌面受工具权限限制 |
| 独立 CLI | cli.md / cli-acceptance.md | 12/12 真实进程批次通过，采集独立验收通过 |
| 离线核验 | game-research.md | 结论及未知已记录，并反映到候选配置 |
| 研究参考手册 | [reference/index.html](reference/index.html) | 持续记录调用链线索、资源字段与证据等级；尚未恢复完整战斗判定链 |
| 功能与实机验证 | validation.md | 非游戏结果已记录，真实游戏验收暂缓 |

## 原理来源

- [Microsoft CPU Sets](https://learn.microsoft.com/en-us/windows/win32/procthread/cpu-sets)：CPU Sets 是软分配，硬亲和性优先，线程显式设置可能覆盖进程默认。
- [Microsoft Scheduling Priorities](https://learn.microsoft.com/en-us/windows/win32/procthread/scheduling-priorities)：高优先级并不创造 CPU 算力，Realtime 会影响系统输入和磁盘线程。
- [PresentMon 2.6.0 Console](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/README-ConsoleApplication.md)：ETW 帧数据、采样参数和指标定义；实际使用固定版本，保留版本和原始证据。
- [NVIDIA latency guide](https://www.nvidia.com/en-in/geforce/guides/system-latency-optimization-guide/)：渲染排队、GPU 饱和、Reflex 与全链路延迟的区别。

旧 docs/implementation_plan.md、issues_todo.md 为历史材料，不能直接当作当前实现或验收结果。
