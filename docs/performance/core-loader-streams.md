# 有序有限源交接与两个实际指令变体

第三十八阶段，2026-10-24。三自然状态提交34个普通具名步骤、1次固定源交接，共35个有序事件。历史已验证祖先另作93普通步骤+2次源交接=95事件的重投影，不计为自然新增。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`，目录只读，标准加载、正常完成、flat64/不回绕及映像/栈分离等条件继续保留。

## schema2使布局切换进入同一有序链

`events`按`event_index`引用`steps[index]`或`source_handoffs[index]`，是顺序的权威来源；不能只读普通steps而漏掉换流。`initial.mode`/`initial_mode`是入口布局，`case.mode`与`frontier.mode`是终态布局，普通记录和源记录均带输入/输出mode。总事件上限同时限制两类事件；`--max-events`是主参数，`--max-steps`保留为同一上限的别名。

| 完整自然case | 普通步骤 | 固定handoff | 总events | 入口→终态mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-streams/cases/dll-0-unonzero-vne1.json) | 30 | 1 | 31 | r10_reverse → rsi_reverse | 0x1987678a | 0x18e594b3 | 0xe87d27b1 | 48 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-streams/cases/dll-0-uzero.json) | 3 | 0 | 3 | rsi_reverse → rsi_reverse | 0x1987678a | 0x18e594b3 | 0xe87d27b1 | 48 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-streams/cases/dll-1.json) | 1 | 0 | 1 | r10_forward → r10_forward | 0x19896371 | 0x123fcb6b | 0x162b64a1f | -1620 / -2112 |

自然通知0/U!=0/V!=1路径先完成R10倒读→RSI倒读的1次源事件，再执行30普通步，因此共31事件；另两条分别3和1事件。普通builtin `source_reset`若出现，仍作为一个named_effect留在steps内，不因名称含source就再计handoff。

历史重投影从冻结第三十六阶段祖先开始，event0为RDI倒读→R10倒读，夹63普通步后event64为R10倒读→RSI倒读，再30普通步，共95事件。它使用已有祖先原state/memory/definitions与原哈希，不是人工几何，也不是新的自然95步或实际原生执行。完整自然与replay顺序见[事件参考](reference/index.html#entry=stream-events)。

## 只有五路固定源profile

注册表按精确的(input mode,原root RVA)查找旧helper，保持其recipe、完整proof、原指令/位置摘要、guards及scratch边界。没有从寄存器名字推断通用重命名，也没有任意原生指令解释器。

| input mode | 原root RVA | output mode | 原冻结recipe |
| --- | --- | --- | --- |
| reverse | 0x197eab94 | reverse | resume_reverse_source_v1 |
| rdi_reverse | 0x197f732b | r10_reverse | resume_rdi_to_r10_reverse_v1 |
| reverse | 0x1979a9f8 | r10_forward | handoff_reverse_to_r10_forward_v1 |
| reverse | 0x1989245f | rdi_reverse | handoff_reverse_to_rdi_reverse_v1 |
| r10_reverse | 0x19868617 | rsi_reverse | exit_r10_reverse_to_rsi_reverse_v1 |

源事件必须先证明保存QWORD是preferred pointer+DIR64 delta，核对原完整DLL/helper指纹、raw-zero type10字段、file-backed原DWORD及输出合同；全部通过后才提交内存效果、saved/key/source、mode和event。失败保留原state/memory/mode且不提交事件。注册了5路不代表本批自然达到5路：自然只消费RSI前缀1次，祖先重投影只消费2次。

重复入口不直接当成循环；新引擎使用mode、完整state、稀疏memory和definitions的指纹区分状态。完整五路及失败边界见[注册表参考](reference/index.html#entry=stream-registry)。

## 新39条RSI ADD64变体

0x198569b3整段39条/122B原位profile没有旧BSR DX,BP，独立审查MOVSX RDX,CX scratch，没有放宽旧识别器。代表U==0自然实例从S+48取整数8、S+56取S+64地址，ADD64结果S+72写S+56，flags写S+48，saved不变。MOVSX与结果MOV不改flags，故PUSHFQ保存的仍是ADD64；之后OR/ADC scratch位于保存之后，并由MOV EDX完整覆盖。

原DWORDRVA0x18e594c4/file0x6a688c4的b775bb39解出22101，下一0x1985c008/key0x178003ab。只有核对XOR/BSWAP/INC/ROR3/ADD0x16dd51ef/ROR2链及low-DWORD key更新与旧版相同后，才复用旧纯decoder。原图、完整数值/flags来源及项目代码见[RSI参考](reference/index.html#entry=stream-rsi)。

## 新102行DWORD帧变体

0x198b9ba6整图102行/362B，taken路径68行/245B，剩34行false arm未启用。新整图和selected原位profile分别核对，旧65行taken规则保持冻结；编码链相同后才复用纯decoder。

本次从RVA0x123fcb66/file0xbf66读1B69，再从0x123fcb67/file0xbf67读DWORD5a707f74；偏移解为0，代表4B值0x0f7038d0从F+0读出并仅写saved−1620..−1617。保存游标−1616→−1620，几何比较差172B，JA taken；4B宽度与前阶段新引擎一致。源F..F+7和目的非重叠邻接按各自范围核验，不泛称与nativeF−8残留重叠的所有源下邻都不变。

原DWORD分发解出−145461，下一0x19896371/key0x162b64a1f。完整效果与原位规则见[DWORD参考](reference/index.html#entry=stream-dword)。

## 原七边界保留及下一缺口

两条非零U callback、三条目标精确但.text无raw的原生交接、两条旧U==0返回全部以原文件和指纹沿用，本批没有新的原生尾部投影或目标取得。自然三条的U/V条件、flags定义及读前字节别名保留，没有新分区或refinement。

两条通知0自然路径在RSI0x1987678a拥有相同source/key/saved/F数值，但U==0和U!=0/V!=1条件继续分别保存；不能只因数字state一致就合并完整memory、definitions或来源。attach停0x19896371，下一候选没有提交。完整原图及精确终态见[后继参考](reference/index.html#entry=stream-next)。

- RSI下一45条ADD64候选从S+48的0x10与S+56的S+72地址组合，候选结果S+88；它包含MOVSX RDX,R8W、NOT DL和PUSHFQ后CWD等不同scratch，当前固定profile不适用。NOT不改flags、CWD只写RDX仍需新形状完整审查，候选效果未提交。
- attach下一97条NAND32候选有两个DWORD输入0x0f7038d0，候选32位结果0xf08fc72f；保存游标候选−1620→−1624，8B flags与4B结果应分别保存，候选JA差168。BSWAP R8W位于结果写入后、PUSHFQ前而不改flags，后续scratch和MOV R8D完整覆盖边界需要单独核对，不能套用NAND64或提前执行false arm。

## 开发接口与验收

| 本项目接口 | 用途 | 边界 |
| --- | --- | --- |
| recognize_switch / switch_specs | 五个固定(input mode,RVA)路由 | 旧proof原样保留，普通source_reset不重复计数 |
| project_source_handoff | 先验证并准备一个源事件 | 成功才提交，失败保持所有旧状态 |
| run_stage | schema2有序事件、总上限及完整状态指纹 | steps不单独表示换流顺序 |
| recognize_rsi_add / rsi_add_specs | 新39条ADD64精确变体 | ADD flags与MOVSX scratch分开，旧BSR规则不改 |
| recognize_dword_frame / dword_specs | 新102行DWORD帧变体 | 只启68行taken，4B源/保存，false修复不启用 |
| prepare_replay | 已验证祖先双handoff重投影 | 自然进展及重投影分别计数 |
| validate_loader_stream | 原字节/独立公式/事件状态/模式及失败原子性 | 数学环境非实机U/V，父哈希闭包必需 |

这些函数与recipe名属于本项目研究工具，不作为原游戏函数名或完整源码。复现顺序为`loader_stream_probe.py`、`validate_loader_stream.py`、`build_loader_stream_reference.py`；验收自然和replay分别计数并保留所有未知。

最终validator SHA256 `0b952da64a032497c4332b9853e849a34ab0e47701927e218b82a5061a62b2a7`。自然48个数学环境尝试接受47、拒绝1，核验529个事件；祖先重投影16个尝试接受15、拒绝1，核验1425个事件。二者分别统计，不是U/V穷举或游戏取值分布。

81900个独立公式检查通过。顶层schema负例6与shape负例10分列；注册表另有5个人工pure prepare正例、121项组件真实拒绝（95prepare+25registry+1dispatcher），以及30项仅独立oracle拒绝的损坏输出，后者不算producer拒绝。原输入state/proof/memory的300项不变性检查与max1事件的成功/失败两个integration控制另列，bounds0/2049被拒绝，均不增加自然或replay事件数。

自然1256个原地址与natural/replay并集2809个原地址分开；控制helper所核对217条原指令记录也不并入自然地址或方法数。完整原位/数学/注册表/事件上限/失败0提交及116个输出哈希闭包见[validation](../../artifacts/game-research/core-loader-streams/validation.json)，页面验收见[实现记录](core-loader-streams-progress.md)。完整映像/metadata、方法注册、玩法执行函数和准确窗口仍未恢复；没有游戏/DLL运行、服务端代码或实机性能/延迟收益证据。
