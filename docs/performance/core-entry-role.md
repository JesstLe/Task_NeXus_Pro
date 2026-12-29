# DLL入口身份与七个条件加载上下文

第二十九阶段，2026-10-23。原文件 `GameAssembly.dll` SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`，安装目录只读。本批新增 **7 个准备状态、0 步后继投影**；原 48 条通用状态与其证据冻结保留。

## 结论与研究方向

当前这条原生链起于 AMD64 DLL 的 PE 入口。标准 Windows 加载与 x64 ABI 条件成立时，之前称为 X 的 RDX 低 32 位是 DLL 通知原因；`X==1` 对应进程加载通知，其他三种通知对应 `X!=1`。这给出了明确的加载上下文，**没有把入口变成已恢复的出刀、闪避或振刀函数**。

这是原位事实加官方契约所得的条件推导。未运行游戏、加载 DLL 或观察实际启动器；手工映射、自定义调用与异步修改不在该条件模型内。不能据此对所有调用强行设参或删除旧通用证据。

## 原位与调用契约

原 COFF machine=0x8664，Characteristics=0x2022，包含 DLL 标志；ImageBase=0x180000000，入口 RVA=0x12409e61。[PE 格式](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)定义这些头字段。原入口只有 push 立即种子和 call 0x197c5493；参数保存前没有写 RCX/RDX/R8。

[DLL 入口契约](https://learn.microsoft.com/en-us/windows/win32/dlls/dllmain)使用 HINSTANCE、DWORD 原因、LPVOID 保留参数；[x64 调用约定](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170)将前三整数/指针参数放 RCX/RDX/R8，较窄整数右对齐。因此得到：

| 原保存点 RVA | 条件含义 | 保留限制 |
| --- | --- | --- |
| 0x197c549a / push rdx | X=fdwReason，低32位 | 高32位仍未知，不把整个RDX设成0/1/2/3 |
| 0x197c54aa / push rcx | 模块实际加载基址 | 以首选ImageBase+DIR64 delta表达，非观测实机地址 |
| 0x197c54b8 / push r8 | 入口lpvReserved | 新opaque entry_lpvReserved，不强制NULL，不猜业务对象 |

通知值为0=PROCESS_DETACH、1=PROCESS_ATTACH、2=THREAD_ATTACH、3=THREAD_DETACH。实际原入口符号名仍未知，未命名为 DllMain 或 CRT 启动函数。

## S坐标与对齐

到 `MOV R9,RSP` 为止，入口 push 与 call 各压8B，callee 17次 push 共136B；无分支、额外call/pop或其他RSP写。故 `S=entry_RSP−152`。标准x64调用入口RSP余数为8时，`S mod16=(8−152) mod16=0`。原17个push与每槽坐标完整保存在 [entry-prefix.json](../../artifacts/game-research/core-entry-role/entry-prefix.json)。

S+40/S+64/S+104分别是R8/RCX/RDX原快照，S+136是内层CALL返回，S+144是入口种子，S+152是调用者返回。所有坐标单位为字节，不是帧或判定时间。旧16余数仍是更广数学条件，不能将它们全部称为标准加载的实际路径。

## 导出与TLS复读

主DLL原导出目录503槽、503名称表项，其中一个EAT目标为0；其名称原字节长3100且非ASCII，仅保存原位长度与SHA，不当可调用函数。其余 **502非零导出目标全部在无raw方法体的虚拟节**，独立读取原EAT、名称表和ordinal核对。此前1777条是六份核心PE合计：502+636+636+1+1+1，不能当作主文件数量。

当前具名表实际存在 `il2cpp_init`、`il2cpp_thread_attach`、`il2cpp_thread_detach`，但这些目标没有磁盘原位指令。某些常见API名称未出现，不能推成其功能不存在。TLS目录 RVA=0x18e83430 可读，AddressOfCallbacks原值0；只代表文件表状态，不证明运行时没有新回调。完整记录见 [exports-tls.json](../../artifacts/game-research/core-entry-role/exports-tls.json)。

## 七个准备状态与开发API

每个状态使用Phase28的S余数0父状态，只替换已证条件绑定；RDX高位、其他快照、U/V及flags仍按原定义保留。尤其对 conditional_dword_read 的 known_stack_before_read 也递归细化，避免只改当前memory而丢失读取时刻的别名一致性。

| context | 通知 | 冻结父case | U条件 | 尚未继续的RVA |
| --- | --- | --- | --- | --- |
| dll-0-unonzero | DLL_PROCESS_DETACH | b1-a00-uz0 | U!=0 | 0x198c39b3 |
| dll-0-uzero | DLL_PROCESS_DETACH | b1-a00-uz1 | U==0 | 0x198952bf |
| dll-1 | DLL_PROCESS_ATTACH | b0-a00 | 不适用 | 0x19871923 |
| dll-2-unonzero | DLL_THREAD_ATTACH | b1-a00-uz0 | U!=0 | 0x198c39b3 |
| dll-2-uzero | DLL_THREAD_ATTACH | b1-a00-uz1 | U==0 | 0x198952bf |
| dll-3-unonzero | DLL_THREAD_DETACH | b1-a00-uz0 | U!=0 | 0x198c39b3 |
| dll-3-uzero | DLL_THREAD_DETACH | b1-a00-uz1 | U==0 | 0x198952bf |

| 本项目函数 | 输入/返回 | 作用 |
| --- | --- | --- |
| bindings | reason → 3项bitvector绑定 | 仅接受整型0..3，不接收bool/字符串/越界；DWORD高位未知 |
| refine_term | expression,reason → expression | 替换opaque叶，不凭样例猜新flags或新值 |
| refine_tree | tree,reason → deep copy | 处理显式term与隐式符号值，覆盖读前栈快照 |
| prepare_context | parent,reason,父路径/指纹 → context | 要求B与reason一致、S余数0；标记continuation_projected=false |
| entry_role_probe.main | 原DLL、冻结父文件 → 原位审计/7状态 | 只读提取、全输出与依赖指纹，不执行原生指令 |
| validate_entry_role.main | 审计/原文件 → validation | 独立PE字段、原字节、保存区间、导出/TLS和数学等价 |

以上名字属于研究工具，非原游戏函数。完整代码与原汇编在[离线API](reference/index.html#entry=entry-role-scope)；原工具代码为[模型](../../tools/game-research/entry_role_model.py)、[探针](../../tools/game-research/entry_role_probe.py)、[核验器](../../tools/game-research/validate_entry_role.py)。

## 集中核验与复现

61条原指令、35次保存前活跃检查、17原push与152字节关系、503槽/502目标/1零槽、原TLS头通过。7×16数学环境中71680字节、1808定义值、8128嵌套表达式等价通过；V别名在两模型共96次读取检查中66次无已知栈字节、30次四字节命中。8拒绝fixture通过。这是条件模型核验，不是实际DLL加载或新后继投影。

```powershell
python -X utf8 tools/game-research/entry_role_probe.py
python -X utf8 tools/game-research/validate_entry_role.py
python -X utf8 tools/game-research/build_entry_role_reference.py
```

## 后续路径与仍未完成

优先沿已明确的加载上下文查映像/metadata还原及Reader、方法注册，再连接现有输入、动画、碰撞与状态数据的真实消费者。R10游标压栈、reverse DWORD传送、RDI NOR32三个后继仍是已存的下一入口；本批没有继续解释它们。

用户提供的 [REA](https://github.com/morluto/rea)已按固定提交/组件做交叉检查，详见[REA实测](rea-assessment.md)：发布包命令缺失、源码解析组件控制样本通过、两份游戏metadata均拒绝；Ghidra尚未配置或导入。工具有助于组织证据，不能替代缺失的raw方法体和受保护metadata恢复。

没有新增玩法函数、精确判定窗口、服务端源码、性能收益或真实游戏验收。402显式容器/6164块与另142个metadata-only目录的旧范围不增加；软件ZIP不改，链剑素材独立线程未触碰。
