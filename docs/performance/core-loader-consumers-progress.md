# 第三十一阶段实现记录

2026-10-23。上一轮第三十阶段完成100个条件后继和201条参考库验收，属于实际进展。本阶段沿其七个冻结终态继续，原游戏目录只读，旧证据与皮肤线程均不修改。

- R10间接DWORD读取0x197aee35、reverse NOR64 0x1979f6c2、RDI DWORD传送0x198c561d已分别审查。R10新44条、另两图107条原指令独立对原DLL字节一致；NOP式scratch不得破坏活跃指针、值、key、target和已保存flags。
- 独立地址来源检查确认S+88：Phase30 step10读取S−1520，step11常量0x648，step12相加得到S+88；step14/49/58/79逐次搬到当前S−1616。Phase27 step2只将S+88..91写零，此后未覆盖；S+92..95仍是旧PUSHFQ高32位，不能称整个QWORD为零。新读取4B零，下一目标0x19801e93，source0x12b6952e/key0xed5d1755/saved S−1612/F−2112。
- 在同一模块补齐NOR64的JMP/PUSH-RET尾部及R10 DWORD传送后，最终探针提交85个后继（attach7、非零U各7、零U各19），36个原图；没有新增外部读取变量。三类新终态分别为R10 NOR64候选0x1984f460、reverse NAND64候选0x1984fcc5、RDI WORD候选0x198d2be1，均自然停止而非步数预算耗尽。
- R10先把读到的4B零写F+48，再把独立解出的4B常量零写F+52；逐写保留邻接字节。RDI先把通知X写F+40的4B槽，step4又以8B flags覆盖，不能误写成永久通知字段。
- 两路NOR都得到旧ADD32 flags &0x815；零U路径两次NAND得到Phase30 NOR32 flags &~0x815，step16以无共同置位的两项ADD等价OR合并，step18写F+88。组合值与过程中各次新保存flags区分，未证明后继POPFQ或玩法意义。
- 新独立validator集中运行通过：2119原指令、234边、305活跃区间、20 flags、1360数学步骤、1504值读、3056存储及496 JA；6234 decoder边界通过。read_origin_audit保存跨阶段来源，flags_mask_audit保存96掩码/48互补合成/48传送检查。另16次确认read32对原指针的部分覆盖；两次4B零写合成8B零的时序独立核验。
- 独立复核发现旧通用review_layout会接受人为置于块内部的额外直接JMP；当前真实图由candidate_graph在跳转处分块，因此未影响85步结果，但拒绝接口存在缺口。仅在本阶段recognize_following入口增加内部J/loop/return拒绝，旧模块保持冻结。修复后重新probe仍85步/36图；新增16个合法字节控制流负例命中该守卫，原37个语义负例仍检查各自guard，共53个拒绝样例通过。最终validator SHA256 `e079731b333b56a9cd7579ac22ca43df5215884742cd3e4ab598ce722852c6ec`。
- 新模块采用loader_consumers命名。仅已审查的固定数据效果可推进；严格保留加载条件、U/V读前别名、32位/64位flags和逐字节覆盖。
- 独立只读复核另核对7个新增原图的356条指令记录、Capstone解码及块内地址连续性，修复后未发现当前85步的未解决正确性问题。7个状态的约束、初始内存和旧定义逐项继承，3条非零U的V读前字典完整保留；JMP的key残留与PUSH/RET的目标VA残留分别核对。
- [技术报告](core-loader-consumers.md)和5条API参考已生成，当前42份数据、206条、0断链。[最终页面验收9/9](../../artifacts/reference-verification/2026-10-23T08-26-51-187Z/report.json)通过；3个新条目的1440/390px共6张截图已逐张查看，无页面横向溢出或控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T08-26-51-187Z/loader-consumers-views.json)。早于修复的08:23批次仅保留历史。
- 855源指纹（445原始、410派生）重新核对一致；402完整解码bundle/6164块不变，另142个头/目录定位独立记账。软件ZIP SHA256仍为`99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451`。
- Phase31模型/引擎/探针/validator及core-loader-consumers产物冻结。下一：R10 0x1984f460，source0x12b6954f、key0xed5fddc4、saved S−1632/F−2112；reverse 0x1984fcc5，source0x18e58d4d、key0x198f15a73、saved S+56/F−448；RDI 0x198d2be1，source0x18e7c2ab、key0x198f07eb8、saved S+80/F−448。三种下一效果未提交；完整映像/metadata、方法注册、玩法执行及准确窗口仍缺，真实游戏继续暂缓。
