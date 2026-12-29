# 加载掩码、实际编码源与key修复

第三十三阶段，2026-10-23。七个冻结父状态继续560个条件步骤。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。本批使用原静态字节、固定形状的整数公式与S相对字节字典；标准DLL加载、正常完成、flat64及映像/栈分离等约束继续保留。

## 两常量选择已进入实际源消费者

上一阶段零U路径取得P=反ZF、M=P−1，留下`~M&A`和`~(M&B)`两项。新RDI读取副本后NAND还原M&B，再与~M&A相加。通知0的P=0/M=全一，选B=`0x198e7c184`；通知2/3的P=1/M=0，选A=`0x198e32d54`。后续再加DIR64 delta，经F+40传送、帧加载，真正送到0x1986184e的MOV RAX,[R8]。

新47指令固定profile推进saved8B、将指针赋给RDI，把减去DIR64 delta的规范化指针放R11作为key，以RDI−4读取原DWORD。原字段0x198dbbf3为raw-zero DIR64，anchor为0x198dbc10，尾部JMP R9在F−8留下更新后的key。新源字节、文件偏移、解码增量和后继均逐次保存，不再只靠常量形似地址推断用途。

为完成该证明，仅在三个零U父memory中各3处明确反ZF节点收窄；通知与flags定义直接证明该单bit。每处before/after均保存，所有symbol_definitions、完整flags未知位、U/V和读取前别名保持。该选择不证明游戏业务方法或metadata已经恢复。

## 非零U的WORD与右移消费者

原RVA0x18e58d23、文件偏移0x6a68123的WORD `afa2`，按低16位key解码为6；WORD值解码阶段只更新key低16并写2B，随后DWORD分发更新key低32。后继CL从保存区+8只读1B，再按SHR64的6位计数掩码右移。被提取的反ZF来自Phase28的NAND32(V−1) flags，所以对应V!=1；原ADD32 flags的0x815掩码不含bit6。V依然带有读取前S字节别名条件，没有实际值。

后继令m=P−1，形成`~m&0x198e58b18`及`m&0x198e58bfe`，step30相加。因此V!=1选择前者、V==1选择后者。step33加Δ，step35写F+56，step55复制到S−80。下一0x197eab94呈源重设候选，尚未提交该效果，也未读取选中流的第一个DWORD。

WORD6的单位为移位位数，saved变化6的单位为byte，均没有时间单位。未定义scratch结果及移位AF/OF保留各自边界，不能填成常数或解释成战斗窗口。

## R10的间接QWORD写

新NAND64规则以RSI/RBX载入的8B操作数构造掩码，精确保存OR之后的flags，并保留ECX编码流。step13得到`(Phase32 ADD64 flags &0x815) | (Phase32 NOR64 flags &~0x815)`，step15写F+160；这里两份源flags均为64位操作，不能与非零U的ADD32/NAND32混用。路径还在step37/124两次消费既有48指令R10 source reset，原DWORD分别来自RVA0x18e7f089/file0x6a8e489及RVA0x123f16b3/file0xab3。

step83的0x197c45ac先读取8B目的指针S−1488及8B值B（加载基址），再令R9增加16，用原SS前缀`3648892e`向S−1488..−1481写QWORD。引擎只接受已证明的S相对地址，精确记录被覆盖8B；没有宿主或游戏内存写入。实际值和来源见[API条目](reference/index.html#entry=loader-masks-write)。

## 保存key的固定修复分支

新reverse WORD/SHR共用34指令repair，与旧RDI源游标repair有实质区别：RDI是滚动key，R11源游标保持。新F=`align_down(saved_after−128,16)−256`；旧F−8先留key，新F−8保存key、新F−16保存SUB flags，复制旧F开始的256B到新F，最后PUSH RBX/RET把新F−8改成目标。

三个独立synthetic fixture使用F−240/−224/−208，saved80→78，新F皆−320，复制重叠176/160/144B；源22B已知、234B未知。正向复制向低地址，不覆盖尚未读取的源；未知源必须清除旧目的数据。旧F−8在复制目的范围内，因而复制前key事件不能称为最终残留。人工样例只验此分支，不混入七条自然路径的步骤或修复次数。

## 已审查的条件返回边界

通知2/3且U==0的两条路径在0x198be7f7到达固定38指令恢复尾部。MOV RSP,R8把原生栈指向S+24，随后弹出15个GPR和一份flags，恰好消费S+24..151。每个寄存器的最后写均为对应POP；未定义BSWAP BP被紧邻POP RBP完整覆盖。

RAX来自S+32的U，在当前U==0条件下为0；RCX恢复加载基址，RDX低32恢复各自通知值且高32未知，R8恢复未知lpvReserved。POPFQ的S+64来自本批step59的ADD64(S+80,0x40) flags，经step77回填，并非原入口RFLAGS。POPFQ之后没有算术flags写入；权限与保留位不能按不受限制的64位赋值解释。

16次QWORD弹出后RSP=S+152，按冻结入口关系这就是entry_RSP。RET若正常完成会消费S+152并令RSP=S+160。返回槽当前未知，原调用者地址不能虚构；没有观测实机成功返回。本项单独记为两条条件返回边界，不增加560个命名效果步骤。见[恢复矩阵与原字节](reference/index.html#entry=loader-masks-return)。

## 开发接口

| 本项目接口 | 作用 | 关键边界 |
| --- | --- | --- |
| recognize_boundary / boundary_specs | NAND64、SIB QWORD读取与SS QWORD写 | 完整活跃区、前缀、精确分发尾部 |
| recognize_word / word_specs | reverse WORD常量及CL/SHR消费者 | 2B常量、1B count、低16/32位key分别保留 |
| review_reverse_key_repair | 固定34指令修复合同 | 保存key而非源游标，copy后target残留 |
| recognize_source / source_specs | 新47指令RDI源重设 | raw-zero DIR64、倒向−4B、JMP残留key |
| refine_seed | 有证据的反ZF节点收窄 | 每处before/after，完整定义及其他未知位保留 |
| review_return | 38指令原生恢复尾部与保存值来源 | 15GPR/flags分别核验，返回地址仍未知 |
| run_stage / validate_loader_masks | 固定效果投影及独立核验 | 原DLL只读；数学环境不当作实际内存 |

原反汇编入口RVA、文件偏移、字节、研究代码、关联及未知见[开发参考](reference/index.html#entry=loader-masks-scope)。这些函数名属于本项目工具，未当成原游戏函数边界或源码名称。

## 精确终态

| case | 步骤 | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dll-0-unonzero | 56 | no_reviewed_stage_recipe | 0x197eab94 | 0x18e58bfe | 0x167011a40 | -80 / -448 |
| dll-0-uzero | 74 | no_reviewed_stage_recipe | 0x197f732b | 0x18e7c09e | 0xda71637 | -80 / -448 |
| dll-1 | 152 | no_reviewed_stage_recipe | 0x197f7647 | 0x123f174b | 0xedd0fa4e | -1616 / -2112 |
| dll-2-unonzero | 56 | no_reviewed_stage_recipe | 0x197eab94 | 0x18e58bfe | 0x167011a40 | -80 / -448 |
| dll-2-uzero | 83 | no_reviewed_stage_recipe | 0x198be7f7 | 0x18e32c39 | 0x1670e88bb | 24 / -448 |
| dll-3-unonzero | 56 | no_reviewed_stage_recipe | 0x197eab94 | 0x18e58bfe | 0x167011a40 | -80 / -448 |
| dll-3-uzero | 83 | no_reviewed_stage_recipe | 0x198be7f7 | 0x18e32c39 | 0x1670e88bb | 24 / -448 |

## 集中验收

validator SHA256 `8d31ba90288d617ce35f44a6d90d063b7f46031b2e29db59d1ec6ae12657f5fb`。6852个原指令地址包含既有重叠及下一候选，不是游戏方法数；65956个公式检查、78个拒绝样例（形状69、返回边界9）及独立字节级环境通过。自然路径与3个人工修复样例分开记账；完整计数见[validation](../../artifacts/game-research/core-loader-masks/validation.json)，页面验收见[实现记录](core-loader-masks-progress.md)。

完整映像/metadata、方法注册、出刀/闪避/振刀执行与准确判定窗口仍缺，本批没有真实游戏性能或端到端延迟证据。
