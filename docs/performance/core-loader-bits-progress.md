# 第三十二阶段实现记录

2026-10-23。上一轮Phase31提交85个后继、修复块内额外跳转识别边界并完成206条参考库验收，属于实际进展。本阶段沿七个冻结终态推进，原游戏目录只读，旧证据与皮肤线程不改。

- 正在独立审查R10 NOR64 0x1984f460、reverse NAND64 0x1984fcc5、RDI WORD常量0x198d2be1。新模块loader_bits/loader_bitlogic/loader_word分别保持职责；复用冻结Phase31引擎与准备函数。
- 新聚合入口把Phase31的块内J/loop/return拒绝作为全局前置检查，不能只拒绝旧规则分支而让新规则接受同一坏图。
- 父状态输入已核对：attach的S−1632/S−1624均为ImageBase+DIR64 delta；reverse的S+56为~0x815，S+64为Phase28 NAND32(V−1)保存flags，不能混成旧ADD32(~V,1) flags。RDI下一WORD尚未在消费者出现前命名为计数或时间值。
- 首次探针暂提交29步（attach5、非零U各3、零U各5），尚未发布。WORD原18e7c2a9的418c解出6，随后原图0x1979be9a把保存区+8低byte送CL再SHR64；这是移位数，不是时间。另两路停在带SS前缀的QWORD间接读；继续同模块补齐这些实际消费者后统一验收。
- R10 NOR原图含16位BSWAP BP的未定义目的值；保留原字节和该结果未知，由下一条MOVSXD RBP,EBX完整覆盖。没有为该scratch值填0或把结果未定义当成flags未知；flags保留依据沿用冻结的原指令审查。
- 接入六种新固定形状后，最终探针为119步（attach11、非零U各9、零U各27）、50个到达根、0个新增外部读取；原先29步仅为中间探针。复用冻结Phase31引擎，没有追加任意原生指令解释器。
- attach证明B→~B→B并写F+80，SS读取严格来自S−1616。非零U证明旧ADD32/NAND32 flags互补合成并写F+184，SS读取严格来自S+64。两路父定义完整保留，未实际读取U/V或把复合word装回CPU flags。
- 零U的WORD6→低byte计数→反ZF→M=P−1，step10把M写F+0并覆盖上一flags。step20为~M&0x198e32d54，step24为~(M&0x198e7c184)，仍是选择片段，未完成最终合并/源切换。本段12个JA均为保存区几何边界；P未驱动原生条件跳转。
- 两名独立代理只读复核当前语义和三个终态；attach候选实际为NAND64（不是NOR），reverse为WORD，RDI为SIB无索引8B读且PUSH R9/RET尾部。下一候选的只读公式不计作已提交步骤。
- 首次集中核验已通过；只读复核又发现按recipe取首个代表图，恰好漏掉NOR图的未定义BSWAP scratch两项负例。仅修正新validator的代表选择，并补SS图同类负例；模型和probe不改。最终计数和页面验收待最后一批冻结，08-48-55中间页面批次不作为最终验收。
- 最终独立核验通过：2674原指令地址、306边、429活跃区、29flags区间、15份修复profile审查，65956公式检查（含全65536 WORD输入）、1904数学步骤、2128读、4336存储、672 JA、112保存区8B读取；当前续流0次false复制。65拒绝样例=52普通形状/守卫+13内部控制转移，含4个确实执行且命中预期shape_reason的scratch负例。
- validator SHA `371656b9019b21fbb46b69e679f1d1b5e06cc3c6ff6babdd6d7c4c06400dde37`；validation SHA `ea9c62ea0836f1be9a44ac818ce3799df19b97bacde32f5f568887dd1bf7b9ba`。新模型/探针/validator及core-loader-bits证据冻结，下一模块不得改旧依赖。
- 新报告/API生成器与总证据汇总已接入：43份211条、0关联断链，[最终页面9/9](../../artifacts/reference-verification/2026-10-23T08-51-40-258Z/report.json)，基址/flags/WORD三个条目的1440/390px共6张截图已逐张查看，无横向溢出或控件重叠。此前08-48-55和08-50-20批次是中间验收；最终文案把“补码”纠正为“按位取反值”，将“原函数入口”明确为“原反汇编入口RVA”。
- 855项源指纹一致（445原始+410派生）；402完整bundle/6164块，另142头/目录定位不并入完整解码计数。TN4.2 ZIP当前复核SHA `99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451`，软件和游戏未运行。
- 下一候选：attach NAND64 RVA0x19850c93/source0x12b69588/key0xed525280/saved−1624/F−2112；reverse WORD RVA0x197edae2/source0x18e58d25/key0x1670145ca/saved80/F−448；RDI saved read/PUSH-RET RVA0x197d5eb8/source0x18e7c211/key0x198f4ba75/saved56/F−448。后继尚未提交；完整映像/metadata、玩法执行与准确窗口继续研究。
