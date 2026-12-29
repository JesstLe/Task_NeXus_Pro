# 加载状态位、WORD移位数与保存区读取

第三十二阶段，2026-10-23。沿上一阶段七个冻结终态推进119个条件步骤：attach 11步、非零U各9步、零U各27步。原文件SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。使用原文件静态字节、审查过的固定整数公式和保存区字节字典；这些是有明确加载条件的静态投影，不是实际游戏执行记录。

## 已恢复的数据关系

进程加载路径先把两份运行基址B取NOR得到~B，再与零相加。原0x198a083d以SS前缀QWORD指令，经S−1624保存的S−1616指针复制~B；下一NOR恢复B，step8写F+80。`B=0x180000000+DIR64_load_delta`，delta仍未知。ADD的新flags与后继NOR的flags保存在不同位置。step10压入0x815，下一操作尚未投影。

原NOR图包含16位BSWAP BP，SS读取图包含BSWAP DX：其目的值未定义，均保留原字节，不填任意值。前者紧邻MOVSXD RBP,EBX完整覆盖，后者在读取值已写出后被MOV EDX,[R10]完整覆盖；活跃值不依赖这些未定义结果。

非零U路径用NAND、SS读取副本与NOR取得`NAND32(V−1) flags & ~0x815`。step6将它与上一阶段的`ADD32(~V,1) flags & 0x815`相加；掩码互补，结果等价OR。step8写F+184（S−264）。组合中的CF/PF/AF/OF来自旧ADD，ZF/SF来自V−1的32位NAND结果；它们与本批64位逻辑运算新产生的flags不可混用。尚未证明POPFQ或玩法消费者。

## 6的单位、WORD写入与实际消费者

零U路径root0x198d2be1从RVA0x18e7c2a9读取原WORD `418c`，以原key低16位解码为6；更新key低16位并仅写S+78..79。独立简式为`ROR16(operand XOR low16(key) XOR 0x7122,1)+0x3e19`，按16位截断。接下来的DWORD分发另更新key低32位；两种宽度不能合并。

step1载入上一阶段写F+88的合成flags，step2常量为64位~0x40，step3 NOR得到`~flags &0x40`。原0x1979be9a的CL仅从S+78读取1B，SHR64有效计数为`6&63`，saved从S+70减6B到S+64，结果写S+72..79、flags写S+64..71。AF及多位移位的OF保留未定义。

该结果P等价反ZF，ZF来自Phase30的NOR32通知值X。因此在当前标准DLL通知和U==0条件下：通知0的P=0，通知2/3的P=1。常量6是位数，saved变化6是字节数，没有时间单位。

step8计算64位M=P−1，step10写F+0，覆盖前一步临时保存的ADD flags。M在通知0为全一、通知2/3为全零。后继step20得到`~M & 0x198e32d54`，step24得到`~(M & 0x198e7c184)`。这是两个选择片段，当前链尚未完成组合、源流重设或对选中地址的读取，因此两整数仍按解码字面量记录，不提前称为已采用的新源。本段12个JA均判断保存区与frame的几何边界，在三个通知case中皆为true；未发现消费P的原生条件跳转。通知2与3只是在这条bit数据通路中结果相同，不能据此合并整个状态。

## 开发接口与原代码

| 本项目接口 | 作用 | 关键约束 |
| --- | --- | --- |
| recognize_bitlogic / bitlogic_specs | 新R10 NOR64、reverse NAND64形状与解码 | 值与flags活跃区、精确分发尾部 |
| recognize_access / access_specs | 两种带SS前缀的QWORD间接读取 | 只允许已建模S地址及完整8B，未知则停止 |
| rdi_word_dispatch / recognize_word_boundary | WORD常量与SHR消费者 | 2B写、1B count、低16/32位key分别保留 |
| recognize_following / recipe_specs | 新旧固定形状聚合 | 块内J/loop/return全局拒绝，不能被新规则绕过 |
| loader_bits_probe / validate_loader_bits | 继承七状态并集中核验 | 父输入、依赖、原图和输出指纹闭合 |

原反汇编入口RVA、文件偏移、原字节、完整反汇编、研究工具源码及关联见[API参考](reference/index.html#entry=loader-bits-scope)。上述工具函数是本项目研究接口，未冒充游戏源码函数名。父引擎和之前证据不改写。

## 冻结终态

所有case停止原因均为`no_reviewed_stage_recipe`。

| case | 步骤 | 下一RVA | 源RVA | key | saved / F相对S，字节 |
| --- | --- | --- | --- | --- | --- |
| dll-0-unonzero | 9 | 0x197edae2 | 0x18e58d25 | 0x1670145ca | 80 / -448 |
| dll-0-uzero | 27 | 0x197d5eb8 | 0x18e7c211 | 0x198f4ba75 | 56 / -448 |
| dll-1 | 11 | 0x19850c93 | 0x12b69588 | 0xed525280 | -1624 / -2112 |
| dll-2-unonzero | 9 | 0x197edae2 | 0x18e58d25 | 0x1670145ca | 80 / -448 |
| dll-2-uzero | 27 | 0x197d5eb8 | 0x18e7c211 | 0x198f4ba75 | 56 / -448 |
| dll-3-unonzero | 9 | 0x197edae2 | 0x18e58d25 | 0x1670145ca | 80 / -448 |
| dll-3-uzero | 27 | 0x197d5eb8 | 0x18e7c211 | 0x198f4ba75 | 56 / -448 |

下一attach为RSI/RBX新NAND候选，reverse为SI/DI低16位key的WORD常量候选，RDI为带SIB无索引编码的QWORD读取候选。最后一图采用PUSH R9/RET，而旧读取识别只支持JMP R9，差异必须明确审查。原图已保存，尚不算效果恢复；下一阶段需分别核对值活跃区、精确宽度、分发和地址编码。

## 集中验证

独立验证通过，validator SHA256 `371656b9019b21fbb46b69e679f1d1b5e06cc3c6ff6babdd6d7c4c06400dde37`。共2674个原指令地址（包含既有重叠及下一候选），65956个公式检查，65个拒绝样例；WORD输入覆盖全部65536值。原字节与PE位置、寄存器活跃区、独立整数公式、逐字节读写和消费者来源分别核验。完整计数见[validation.json](../../artifacts/game-research/core-loader-bits/validation.json)，页面验收与实现记录见[进度](core-loader-bits-progress.md)。数学样例不代表实机取样。

完整加载/映像和metadata还原、方法注册、攻击/闪避/振刀执行及准确窗口仍未恢复；本批没有新外部读取值或游戏性能收益证明。
