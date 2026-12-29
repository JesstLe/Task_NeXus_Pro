# 旧调度引擎正确性修复

更新：2026-10-23。范围：monitor、watchdog、governor、CPU Sets、旧线程自动绑定入口。未修改系统设置、未启动游戏或进行真实优化验收。

## 设计依据

- [Microsoft GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)：创建时间使用 FILETIME，自动调度以 PID + 创建时间区分进程实例，并持有原进程句柄，恢复不重新定位同 PID 的新进程。
- [Microsoft SetProcessAffinityMask](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setprocessaffinitymask)：硬掩码必须是实际系统掩码的非空子集；旧接口无法表示多处理器组，本次明确拒绝多组写入。
- [Microsoft CPU Sets](https://learn.microsoft.com/en-us/windows/win32/procthread/cpu-sets)：CPU Sets 为软约束；硬亲和性优先；进程默认 Sets 不覆盖显式线程 Sets。不能把成功写入默认值解释成所有线程都被迁移。
- [Microsoft GetProcessDefaultCpuSets](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessdefaultcpusets) / [SetProcessDefaultCpuSets](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessdefaultcpusets)：空列表是有效原始状态；错误不能伪装成空列表；恢复使用原始 Set IDs，清空传 NULL。
- [Microsoft Job CPU rate control](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_cpu_rate_control_information)：hard cap 是 Job 的 CPU 时间上限，达到后线程暂停到下一调度周期，不构成帧率优化保证；Job 也可能包含后代进程。
- [Microsoft CreateToolhelp32Snapshot](https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot)：`TH32CS_SNAPTHREAD` 包含全系统线程，PID 参数对此标志无效；按 `th32OwnerProcessID` 分组即可一次统计所有进程。[Thread32Next](https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-thread32next) 的 `ERROR_NO_MORE_FILES` 代表枚举结束，其他错误不作为完整快照。

## 已实现

1. 一个串行自动调度 tick 计算目标：独立进程配置优先于默认规则，ProBalance 不覆盖独立配置。游戏名统一精确且不区分大小写匹配，取消任意子串猜测。
2. 使用监控器已归一化的进程 CPU 总和判断负载，取消第二次除逻辑核数。
3. 自动规则读取真实优先级、硬掩码、原始 CPU Set IDs、应用拥有的 Job 上限；完全不解析 UI 的 `0-3,5` 显示字符串，不用上次应用缓存代替当前状态。
4. 只为实际尝试修改的字段保存原值；每次成功写入后读回。失败保留原值与尝试值，不报告假成功。策略删除、停用、负载回落、游戏退出时按字段恢复。
5. 恢复仅覆盖仍等于本调度器写入值的字段。外部操作改过的字段返回冲突并保留记录。失败可重试；不会统一恢复为 Normal/全部核心。
6. `monitor::pause_auto_enforcement_and_restore().await -> Result<bool, String>`：停用开关、等待串行调度退出、恢复，返回原开关；专用会话必须成功等待后才接管。`watchdog::restore_automatic_changes()` 可显式重试。恢复失败不得开启新会话。
7. monitor 停用后每轮重试恢复；正常 monitor 停止时也尝试恢复。`auto-enforcement-status` 事件携带 `{enabled, ok, error}`。专用性能会话活动时旧 `set_auto_enforce_enabled(true)` 保持 false。
8. CPU Sets 全部索引必须映射成功，不再静默丢弃部分索引；多处理器组明确拒绝；API失败不冒充空集。
9. Job 以进程实例标识而非裸 PID 保存；应用不修改未知第三方 Job。清除上限后复用原应用 Job，避免不断加入嵌套 Job。原进程退出时仍可通过已持有的 Job 句柄恢复其上限，避免遗留给后代进程。
10. 禁用旧 smart_bind_thread / cascading 的隐式线程识别：CPU 最忙不等于主线程或渲染线程；返回明确错误且不执行修改。显式 TID 亲和性保留，线程负载缓存包含线程创建时间。
11. static/d2/d3 的进程模式保留；static 的明确单核选择是进程设置。其他模式带隐式 primary_core 请求在任何写入前拒绝。d2 拓扑失败不再按偶数核心猜测 SMT。
12. 自动调度不再触发不可回滚的工作集/Standby 清理。手动清理函数仍保留；历史 smart_trim 自动选项当前不会执行，不能宣称停用后可恢复缓存/内存驻留状态。
13. 手动“应用已保存配置”与自动策略使用相同的模式语义：`soft` 把掩码中的逻辑核心映射为进程默认 CPU Sets，其他模式直接应用保存的硬掩码；不解析 UI 范围串、不重新推导主线程。优先级、掩码与 CPU 上限预验证；同一进程句柄核验实际路径/名称并完成写入、读回。未全部完成时逐 PID 返回错误及可能部分修改，不用 Normal/全核猜测回滚；未指定 CPU 上限时只清除本应用拥有的上限。
14. 线程计数每个需要详情刷新的批次最多创建一次全系统线程快照，构建 `PID -> count` 后查表。由每进程一次扫描的 `O(P × T)` 改为 `O(P + T)`；P 为进程数、T 为全系统线程数。详情缓存仍约每 3 秒刷新，新进程触发一次批次快照。快照失败记录警告并保留旧计数，新进程无已知值时仍使用现有数值接口的 0。缓存清理由向量逐项查找改为 HashSet。
15. 专用性能会话或采集活动期间，monitor 每秒检查状态，不进行全量进程、CPU/内存刷新与常规 UI 推送；自动调度关闭后的恢复记录仍重试并发送变化的错误状态。会话结束重建 CPU 采样基线和详情缓存，避免把暂停时段平均负载当成当前值。已经开始的一轮扫描可能完成后才进入暂停；此变更不宣称消除测量的全部工具开销。

## 已知边界与未完成

- 这是进程调度状态恢复，不是系统快照。无法撤销已完成的 CPU 工作、进程创建、工作集回收、帧时间或缓存变化。
- Windows 不支持将运行进程从 Job 中直接移出。可以恢复原 CPU 上限，但已关联的无上限 Job 可能仍在；不是完全恢复原 Job 拓扑。外部 Job、继承策略与反作弊保护进程未做运行验证。
- 进程与线程手工修改命令由 main 调用；root 需要移除 main 中旧智能绑定吞错和“所有线程设全核即恢复”的错误语义。显式 TID 操作仍需要调用方保证目标选择符合用户意图。
- 未实现磁盘持久化崩溃恢复；强制终止应用、机器断电不保证自动恢复。退出路径需由 root 在退出前 await 恢复接口；仅设置 monitor 停止标志不能保证进程退出前线程完成。
- 硬件分组推断仍是旧实现，本次没有重写拓扑。64 核、多 Processor Group、设备热插拔不宣称支持。
- UI 需要接收恢复错误；仅日志不构成用户可见验收。`set_auto_enforce_enabled` 为兼容旧调用仍为无返回值，main 命令应在专用会话期间显式报错。

## 验证记录

- 已新增纯逻辑单元测试：原值保存、无变化不认领、外部漂移纠偏、策略切换、第三方恢复冲突、部分写入失败、恢复重试、原 CPU 上限恢复、CPU 口径、掩码格式、精确游戏匹配。
- 测试不调用修改 Windows 状态的 API；本分工不运行全包测试，交由 root 集中运行编译与模块测试。
- 待集中验证：Windows API 绑定编译、上述纯逻辑测试；真实 Win32 成功/权限拒绝/进程退出/PID 重用/专用会话交接未运行。
- 2026-10-23 后续静态复核：完成保存配置模式路径与监控扫描复杂度修复；运行 governor/monitor 的 rustfmt，统一交由 root 最终构建，无额外小批测试。没有运行游戏或得到 FPS / 帧时间改善结果。
