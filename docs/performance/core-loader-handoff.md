# 固定布局交接、死值边界与保存游标续流

第三十五阶段，2026-10-24。八个冻结活动状态继续726个具名效果步骤，另列六次固定源前缀和两条沿用返回。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。原游戏目录只读；没有加载DLL、原生指令执行、任意内存读写或真实游戏性能采集。

## 结果与条件覆盖

三个V==1状态各66步、三个V!=1状态各164步，通知0且U==0继续31步、attach继续5步。原V==1/V!=1分区、U条件、完整symbol_definitions和读取前字节别名继承；本批new_predicate_replacements全部为0。八父状态与两条原返回完整保留。六次源交接前缀、726具名效果和两条旧返回分别记账，未增加外部读取或自然frame修复。

标准DLL加载、x64 ABI、flat64/不回绕、映像与保存区分离、正常完成等条件继续保留。数学环境只是对这些条件下公式和字节效果的核验，不是从实机取得U/V。每case原字节、完整状态/效果/定义及关联见[开发参考](reference/index.html#entry=handoff-scope)。

## 两个实际源交接

V==1的0x1979a9f8由48条固定profile把R11倒读源布局切为R10正读/R9保存/R11 key/RDI目标。先取保存指针、推进saved8B，再由该指针读取DWORD，R10继续加4；PUSH RDI/RET在F−8留下目标。V!=1的0x1989245f是47条固定原profile，转为RDI倒读/R8保存/R11 key/R9目标，从指针减4读取DWORD，JMP R9在F−8留下更新后的key。

两原DIR64字段分别为0x198af591/file0x74be991与0x198dbbf3/file0x74eaff3，原8B全零且重定位type10。saved均S−80→S−72，F仍S−448。key规范化减去delta，后继DWORD只异或key低32位，高32保留。两个旧纯decoder分别限定复用，但新prefix/位置/边与完整profile单独校验，不能跨mode猜寄存器含义。

| 原V条件 | preferred保存指针，未加Δ | 原DWORD RVA / file offset | 原字节 | 下一RVA | 新key |
| --- | --- | --- | --- | --- | --- |
| V==1 | 0x198e7df26 | 0x18e7df26 / 0x6a8d326 | ec0bbe33 | 0x1984a416 | 0x1671e7150 |
| V!=1 | 0x198e7c4de | 0x18e7c4da / 0x6a8b8da | ba1b9677 | 0x198603f0 | 0x1671f833e |

三种DLL通知分别保留各自case。重遇相同RVA不证明原生状态相同或存在循环；源选择也不证明恢复了metadata或玩法方法。完整六次前缀和66/164步代表路径索引见[源交接条目](reference/index.html#entry=handoff-source)。

## BSWAP/XADD的精确死值边界

旧规则只接受BSWAP DX后立即完整覆盖的形状。本批新0x19821a82有39条/126B，先由`SS:[R8]`读取8B，再向原保存槽写8B，之后依次为：

| RVA | file offset | 原字节 | 指令 | 作用边界 |
| --- | --- | --- | --- | --- |
| 0x197a9888 | 0x73b8c88 | 498911 | MOV [R9],RDX | 原QWORD已写入，发生在未知scratch之前 |
| 0x197a988b | 0x73b8c8b | 660fca | BSWAP DX | 16位结果未定义；不赋具体值 |
| 0x197a988e | 0x73b8c8e | 0fc0d6 | XADD DH,DL | 只在RDX字节内交换/相加，写算术flags，无内存/控制sink |
| 0x197a9891 | 0x73b8c91 | 418b12 | MOV EDX,[R10] | 从编码DWORD完整定义RDX，32位写零扩展高32 |
| 0x197a9894 | 0x73b8c94 | 4981c204000000 | ADD R10,4 | 在任何flags读取之前改写六个算术位 |
| 0x197a98a0 | 0x73b8ca0 | 4133d3 | XOR EDX,R11D | decoder再定义独立flags，不依赖XADD值 |

Capstone5.0.7的BSWAP DX `regs_access`为空；XADD DH,DL也不在`regs_access`列RFLAGS，但其`eflags=0x3f`明确记录CF/PF/AF/ZF/SF/OF修改。因此新规则用固定字节和显式死值区间审查，未修改冻结family-write工具，也没有把不完整metadata当作无副作用。XADD至MOV EDX之间无存储或控制传递；MOV EDX和ADD R10只读取R10，不读旧RDX或flags。

新规则完整限定39条原指令、126B、原位文本/原字节/位置三重hash、3个block和2条direct edge，不泛化到任意未知scratch。原指针必须已证明是S相对地址并且8B已表示，否则停止；saved不变，source推进4B，PUSH/RET使F−8最终为目标指针。

attach首步保存的指针为S−1608，取到Phase34 step106 NAND64结果，覆盖S−1616的原指针；原DWORD RVA0x18e7c703/file0x6a8bb03字节c0becf8c解出718167，下一0x198d0fd9/key0x1781298c。另三个V==1 case在step40也消费同一固定shape，读取S+176中保留的entry_lpvReserved条件值。四实例的值源不同，均保留完整来源，没有变成一次实际游戏内存读取。见[死值条目](reference/index.html#entry=handoff-dead)。

## cursor-push写地址而非内容

通知0且U==0在0x1979c4d7先`MOV R11,R9`，再将R9从S+64减到S+56，并把旧游标地址S+64写入8B槽S+56；没有读取S+64中的值。原DWORD在RVA0x1545c54c/file0x306b94c，280dc65e解出706446，下一0x19848c65/key0x1607839cb。

该步几何比较为`56−(−448+320)=184>0`，JA taken，F不变。随后6次上下文搬运、24次帧值push，合计31步。旧adapter保留legacy_proof与寄存器合同，仅额外启用cursor-push；false-arm frame repair仍禁用。完整图中出现256B复制分支不代表当前case进入过它，本批没有自然frame修复。见[游标条目](reference/index.html#entry=handoff-classic)。

## 精确终态与下一模块入口

| case完整产物 | 步骤 | mode | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-veq1](../../artifacts/game-research/core-loader-handoff/cases/dll-0-unonzero-veq1.json) | 66 | r10_forward | no_reviewed_stage_recipe | 0x197c679a | 0x18e7e095 | 0x17f75284a | -64 / -448 |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-handoff/cases/dll-0-unonzero-vne1.json) | 164 | rdi_reverse | reset_source_pointer_not_proved | 0x1986184e | 0x18e7c184 | 0x1670d4229 | -80 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-handoff/cases/dll-0-uzero.json) | 31 | r10_reverse | no_reviewed_stage_recipe | 0x19868617 | 0x1545c4b6 | 0x1607efcf3 | -88 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-handoff/cases/dll-1.json) | 5 | r10_forward | no_reviewed_stage_recipe | 0x1982294f | 0x18e7c721 | 0xffffffffe87ccf7e | -1624 / -2112 |
| [dll-2-unonzero-veq1](../../artifacts/game-research/core-loader-handoff/cases/dll-2-unonzero-veq1.json) | 66 | r10_forward | no_reviewed_stage_recipe | 0x197c679a | 0x18e7e095 | 0x17f75284a | -64 / -448 |
| [dll-2-unonzero-vne1](../../artifacts/game-research/core-loader-handoff/cases/dll-2-unonzero-vne1.json) | 164 | rdi_reverse | reset_source_pointer_not_proved | 0x1986184e | 0x18e7c184 | 0x1670d4229 | -80 / -448 |
| [dll-3-unonzero-veq1](../../artifacts/game-research/core-loader-handoff/cases/dll-3-unonzero-veq1.json) | 66 | r10_forward | no_reviewed_stage_recipe | 0x197c679a | 0x18e7e095 | 0x17f75284a | -64 / -448 |
| [dll-3-unonzero-vne1](../../artifacts/game-research/core-loader-handoff/cases/dll-3-unonzero-vne1.json) | 164 | rdi_reverse | reset_source_pointer_not_proved | 0x1986184e | 0x18e7c184 | 0x1670d4229 | -80 / -448 |

三个V==1路径的0x197c679a是新40指令恢复尾部候选。原图先令RSP=R9=S−64，候选含16次QWORD POP/POPFQ，因而RET槽位于S+64；该保存槽由本批step48写为0x18096a854+Δ，即B+RVA0x96a854。候选RET正常完成后RSP会到S+72，原entry_RSP是S+152，不能称为返回原caller。**保存值已知，完整tail尚未提交**；不能把它称为已成功返回或已确认目标游戏函数。只读映射指出RVA0x96a854位于无原文件字节的虚拟.text范围，目标指令还需映像恢复。S−40的候选POPFQ来源是既有ADD32/NAND32 flags掩码组合，并非原入口完整RFLAGS。两个沿用旧返回的S+152槽仍未知，不能把新旧尾部混同。

三个V!=1路径停在已识别的0x1986184e source-reset，原因是当前pointer term仍含完整flags的不透明符号，未证明单一preferred指针。逐路检查已提交step87：通知0的两个DWORD输入均ffffffff，NOR32结果0/ZF1，反ZF0选择B=0x198e7c184；通知2的输入均fffffffd，结果2/ZF0；通知3输入均fffffffc，结果3/ZF0，后二者反ZF1选择A=0x198e32d54。三路无需新增fork，但只能各自收窄那个精确bit，不能由通知0泛化其余路。本批没有进行该收窄、没有提交reset，也没有读取其第一个源DWORD；完整flags、AF未知和原V别名条件均保留。

通知0的新0x19868617为42条/152B的source/layout切换候选，原图呈RSI倒向源/RDI保存/R8 key/R11目标，与现有mode不同；指针198e5955f+Δ对应候选读取RVA0x18e5955b/file0x6a6895b。attach的0x1982294f为53条/158B的NAND64及新位扫描scratch形状，原BSF R11W,SP字节66440fbcdc位于PUSH/POP R11之间；旧规则只审核另一精确BSF形状，不能直接套用。二者需要新的精确合同，当前没有提交。全部原图、保存槽与来源、拒绝原因见[下一边界条目](reference/index.html#entry=handoff-next)。

## 开发接口与复现

| 本项目接口 | 作用 | 限制 |
| --- | --- | --- |
| recognize_switch / switch_dispatch | 两完整profile，preferred指针和DWORD到下一布局/目标/key | 原DLL版本、raw-zero DIR64和保存指针由调用方另证 |
| recognize_access / access_specs | 固定SS QWORD读取及死BSWAP/XADD区间 | 不计算未知值；严格S相对8B读取，saved不动 |
| recognize_cursor / cursor_specs | R10倒读cursor-push的旧decoder/合同适配 | 写旧游标地址，false-arm repair未启用 |
| prepare_cases / run_stage | 八冻结父状态及六次前缀，继续具名效果 | 无新predicate收窄；mode切换只在准备前缀进行 |
| validate_loader_handoff | 原位字节、独立公式、继承条件和影子字节核验 | 数学环境非实机；未提交下一候选或RET尾部 |

这些函数名和recipe名属于本项目研究工具，不是恢复出的原游戏函数名。按顺序运行`loader_handoff_probe.py`、`validate_loader_handoff.py`、`build_loader_handoff_reference.py`；文档生成要求validator通过、源/helper与全部输出hash闭包一致，再检查每个code block不超过200000字符。旧模块和原游戏文件不改。

## 集中验收与剩余目标

validator SHA256 `c59d69ee69956ae30ed9ea5392536f7ea666f1d66663429acb7c730ff0018ba3`。6755个原指令地址含既有重叠、固定前缀和下一候选，不是已恢复游戏方法数；115416个公式检查、36个拒绝样例通过。完整环境接受/拒绝、死值、游标、源交接、停止边界与哈希见[validation](../../artifacts/game-research/core-loader-handoff/validation.json)。页面验收由主线程写入[实现记录](core-loader-handoff-progress.md)。

完整映像/metadata、方法注册、攻击/闪避/振刀执行和准确判定窗口仍未恢复。本批没有新的真实游戏帧数、触发速度、端到端输入延迟或服务端实现证据，原目标继续保持。
