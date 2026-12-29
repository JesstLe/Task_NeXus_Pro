# 条件源分叉、重定位抵消与R10布局

第二十五阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`；游戏目录只读，无DLL加载、游戏运行或进程内存采样。继承Phase24冻结证据，不能把以下工具函数名当作恢复出的游戏C#方法。

## 已完成范围

保留48情况：B=X!=1的B=0类16种S mod16各一源；B=1类每对齐保留U==0/U!=0两源。48次源切换后，新R10正向布局各20步，原正向两路各44步，共1728后继条件步骤（若含切换为1776实例）。两个切换profile共98原指令，连同后继和下一候选共2464不同原指令地址，有旧重叠，不能当作新增2464个函数。

本阶段没有新外部读取。U沿原单次快照保留，原X与U没有被认定相同。真实游戏/输入延迟/帧数提升验收仍暂缓，软件ZIP保持原快照。完整Reader/方法注册、玩法函数/准确窗口和服务器实现仍未恢复。

## 可复用开发API

| 项目函数 | 参数 / 返回 | 责任与限制 |
| --- | --- | --- |
| recognize_switch(graph) | 原候选图 → profile或拒绝 | 46/52条完整byte/文本/RVA签名；原相对边及终态单独核对 |
| switch_dispatch(recipe, preferred, word) | recipe、首选VA64、原DWORD32 → normalized key64、offset/sign32、后继RVA/key64 | 两个固定整数公式；不是任意原生代码执行器 |
| refine_term(t, predicate, bit) | 已证1位extract、bit0/1 → 新term | 仅替换完全相同的P表达式，保留U、flags整字及其它位 |
| refine_memory(memory, predicate, bit) | 单一S字节字典 → 收窄副本 | 不改变cell范围，不覆盖原快照；保存条件与来源 |
| prepare_cases(prior, raw, pe, out) | 冻结32父状态与原文件 → 48唯一seed | 验raw-zero DIR64、读三个原编码源、保存残留/新契约 |
| recognize_r10_context(graph) | 原图 → transport proof | R10源/R9保存/R11 key/RDI目标，JMP或PUSH/RET各自审查 |
| r10_dispatch(key, operand8, word32, targetRVA) | → frame byte槽、key、offset、后继 | byte链选择qword帧槽；key先改低8位再改低32位 |
| recognize_r10_constant / r10_constant_dispatch | 原图或key64/operand64/word32/targetRVA → proof或value/key/后继 | 原NOT/NEG/INC/NOT/NEG等价x+3 mod2^64；JA条件逐case验证 |
| fork_recipe_engine.run_stage(...) | 已审查seed及具名固定规则 → steps/final_memory/frontier | 从Phase24引擎副本扩展case输入、分支ID和R10模式；旧helper不改 |

完整实现及原汇编在[离线API参考](reference/index.html#entry=forks-scope)，源码：[source_fork_model.py](../../tools/game-research/source_fork_model.py)、[source_fork_probe.py](../../tools/game-research/source_fork_probe.py)、[fork_recipe_engine.py](../../tools/game-research/fork_recipe_engine.py)。

## DIR64与三源的可复核结论

RVA0x198af591和0x19871722原始8字节都是零，手工PE目录检查均为DIR64类型10。按[Microsoft PE规范](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#base-relocation-types)，加载时字段加装载差值delta。因此原代码从加载指针preferred+delta减去该字段，得到preferred作为key；真实DWORD读取仍位于加载地址，没有把零字段或无raw区当作游戏数据。

| 条件 | 源首选VA / normalized key | 原DWORD字节序列（LE） | 分发后继RVA | 新rolling key |
| --- | --- | --- | --- | --- |
| B=0 | 0x192b752d6 | 1ca53e11 | 0x19882613 | 0x16d4a62a5 |
| U!=0 | 0x198e61794 | d05cd397 | 0x197a81ac | 0x167157df9 |
| U==0 | 0x198e6187a | f4b8d417 | 0x197fd717 | 0x1671ea7a2 |

三源RVA分别0x12b752d6、0x18e61794、0x18e6187a，都属于.vmp1原始文件范围；读取4B后新源游标加4，保存游标加8。B=0源切换为R10源/R9保存/R11 key/RDI目标；B=1维持R8源/R11保存/RDI key/RBP目标但重设源与key。F不变，各case原几何保留。

46指令签名：`199d9391295934162ad0b341eee25d1ad861c3e27bf5032af8b83d7464bb27dc`；52指令签名：`a39918f1179328f288099cd4e45c960294a06194b54b74336aaca9a421aa2fb5`。相似旧后半段不替代新前缀验证。

## 分叉只收窄一位

父阶段已证P=extract(flags_after_second_NOR,6,1)=uint64(U==0)。当前对B=1的每个父case建立P=0和P=1两种条件，只替换term里精确的P节点并做既有64位表达式化简。每个正向case仅3个cell表达式变化；U的opaque符号、flags整字以及其它位仍保留原定义，不填入某个假定U值。

独立验证使用符合条件的数学环境：U==0路取0是该条件的必然值；U!=0路覆盖1/2/全1/高位及其它非零样例。它们不是进程采样。512次收窄前后字节等价与585088次初态影子字节检查通过，10个fixture核对其它位/U/完整flags不被替换及非法bit拒绝。

## 新R10数据链和原栈残留

19次qword传送把[R9]复制到byte解码出的[RSP+slot]并R9+=8。源R10前进1+4B；slot来自operand XOR key_low8，经DEC/ROR1/INC/NOT；先XOR R11B更新低8位，再按原DWORD变换更新key低32位。live guard保留真实部分寄存器写入，未把scratch的CDQE/LAHF误算为活跃值变换；scratch LAHF仍要求支持64位LAHF且正常完成。

一个qword常量入口将x=operand XOR key依次NOT、NEG、INC、NOT、NEG，结果x+3 mod2^64；R9-=8后存8B。原JA基于R9与F+320，16几何均证明为true，false帧修复仍未投影。

JMP RDI尾部保留F−8更新key；PUSH RDI/RET会用加载后分发目标覆盖该槽。所有步骤在同一S相对字节字典保存覆盖前值与残留，不能把一次pop视为擦除该物理字节。

## 下一形状

R10当前停RVA0x19835c6f、源0x12b75345，出现新byte选择/frame压栈。U!=0当前停0x197dd002，保存顶为0x198e58e5e+delta；U==0停0x1988e09b，保存顶为0x198e7c4de+delta，均再次变更布局。三个新形状保留原图和拒绝原因，没有假定新前缀/契约已通过审查。全部case自然到达边界，未耗256步预算。

| case | 后继步骤 | 下一RVA | 下一源RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- | --- |
| b0-a00 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2112 |
| b1-a00-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -448 |
| b1-a00-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -448 |
| b0-a01 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2145 |
| b1-a01-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -465 |
| b1-a01-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -465 |
| b0-a02 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2146 |
| b1-a02-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -466 |
| b1-a02-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -466 |
| b0-a03 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2147 |
| b1-a03-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -467 |
| b1-a03-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -467 |
| b0-a04 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2148 |
| b1-a04-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -468 |
| b1-a04-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -468 |
| b0-a05 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2149 |
| b1-a05-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -469 |
| b1-a05-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -469 |
| b0-a06 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2150 |
| b1-a06-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -470 |
| b1-a06-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -470 |
| b0-a07 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2151 |
| b1-a07-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -471 |
| b1-a07-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -471 |
| b0-a08 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2120 |
| b1-a08-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -456 |
| b1-a08-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -456 |
| b0-a09 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2153 |
| b1-a09-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -473 |
| b1-a09-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -473 |
| b0-a10 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2154 |
| b1-a10-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -474 |
| b1-a10-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -474 |
| b0-a11 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2155 |
| b1-a11-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -475 |
| b1-a11-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -475 |
| b0-a12 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2156 |
| b1-a12-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -476 |
| b1-a12-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -476 |
| b0-a13 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2157 |
| b1-a13-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -477 |
| b1-a13-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -477 |
| b0-a14 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2158 |
| b1-a14-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -478 |
| b1-a14-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -478 |
| b0-a15 | 20 | 0x19835c6f | 0x12b75345 | -1616 | -2159 |
| b1-a15-uz0 | 44 | 0x197dd002 | 0x18e6187a | -80 | -479 |
| b1-a15-uz1 | 44 | 0x1988e09b | 0x18e61960 | -80 | -479 |

## 集中核验与复现

2464原指令地址、270相对边、353活跃区间、16段flags和2处既定sign-extension元数据修正通过。48×16数学环境检查768源切换契约、512收窄等价、27648后继步骤、27392值读、55808字节影子存储、11520 JA；7920公式边界（包含全部byte操作数）及29个拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/source_fork_probe.py
python -X utf8 tools/game-research/validate_source_forks.py
python -X utf8 tools/game-research/build_source_fork_reference.py
```

默认每case256步，允许1..2048。全部case路径/哈希在[summary](../../artifacts/game-research/core-source-forks/summary.json)，原位/公式/条件/输出哈希在[validation](../../artifacts/game-research/core-source-forks/validation.json)。这些是固定静态条件投影，以flat64、正常完成、原字节不变、无异步改写/地址回绕、映像与栈域分开为条件；没有执行任意原生指令、获取完整虚拟机/游戏源码或证明玩法时间窗口。
