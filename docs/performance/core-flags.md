# 状态位来源与帧边界

2026-10-23，第十九阶段。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。安装目录只读；未加载、执行或仿真游戏DLL，未访问宿主栈。项目函数名、数学伪代码与原反汇编分别标注。

## 实际范围

从上一阶段RVA0x198dba7c继续69步，50个不同handler根、12类实际规则，84次符号写入：83次8B、1次2B。2594个不同原指令地址包含旧地址重叠与未选候选，不直接累加为恢复函数数。默认最多256步（允许1..2048），在对齐条件不再全成立处主动停止，未耗尽预算。

新增5种形状：NAND64/flags、含死LAHF的间接qword读取、WORD常量、非零SHR64/flags、含失效BSWAP CX的NOR64。原完整代码、各读/写、key和后继见[离线参考](reference/index.html#entry=flags-scope)与[69步记录](../../artifacts/game-research/core-flags/steps.json)。

## 可证明的值，不猜玩法语义

X保留为原RVA0x197c549a的RDX push快照低32位。重新回放上一阶段真实字节区间，step19两输入均X，NAND得到~X；step21加明确常量1得到-X；step25两输入均-X，NAND得到X-1，全部modulo2^32。本阶段用两种flags掩码合并，再隔离bit6、取反并右移6；最终等价于NOT ZF，即X!=1，值域0/1。

`0xfffffffffffff7ea`是0x815的64位反掩码，`0xffffffffffffffbf`是bit6反掩码。证明保持其余flags任意，包括未定义AF，不把完整flags置常数。当前仅恢复计算值，没有确认其实际分支消费者；不能命名为Windows加载原因、出刀、闪避或振刀判断。

完整三步输入/结果/flags和bit来源在[predicate-boundary.json](../../artifacts/game-research/core-flags/predicate-boundary.json)。纯数学核验遍历两flags低7位的16384组合，另1024组任意完整flags；X包含0/1/2、正负边界及随机低32值，结果均与等价式相同。这些fixture不是游戏运行记录。

## WORD、部分覆盖及移位

原WORD公式解出6并按2B写入S+78；SHR读取其低字节，以count&63=6右移。2B覆盖保留两侧旧字节；读宽1..8B并截掉读取范围以外的高位。集中核验发现合成宽源写入窄cell时，旧精确匹配读取会携带源高位，已在本阶段WordTraceMemory.get明确截断；冻结的旧阶段工具未改，实际WORD6值不受影响。

非零SHR会重定相关算术状态位；多位移位AF/OF保持未定义，完整RFLAGS仍未知。有效计数0（包括原字节64/128/192）不适用此规则，明确拒绝。原常量6是此处位提取计数，不是6帧、6毫秒或玩法时窗。

## LAHF与BSWAP的局部失效证明

原字节保留3处LAHF与1处BSWAP CX。LAHF的AH结果可被死RAX算术读取，但全部模型数据、地址、key等输出有活跃守卫，完整EAX读取前覆盖；SHR分支另要求已知非零计数。BSWAP CX的16位结果未定义，按Intel不改flags；不将CX赋具体值，只证明其在完整ECX覆盖前不影响受模型保护的输出。旧通用规则的拒绝策略不变。

指令依据：[Intel SDM2A 253666-082US](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf)，BSWAP PDF第239页、LAHF第691页。LAHF在64位的CPUID能力要求仍是正常完成前提，没有实测CPU/游戏路径。

## 栈边界的两条路径

已提交trace停在RVA0x1984a1cc前，保存游标S-56。另行核验的frame push把游标移到S-64，其他后继数据相同。沿此前F=S-384-(S mod16)，与F+320比较的差恰好为0..15：

| S mod16 | JA | F后置条件 | 行为 |
| --- | --- | --- | --- |
| 0 | 不跳，ZF=1/CF=0 | newF=S-448=oldF-64 | RCX256，CLD，前向复制oldF[0,256)到newF[0,256) |
| 1..15 | 跳，ZF=0/CF=0 | F不变 | 直接push RSI / RET分发 |

原34条搬移/分发指令已逐字节核对。RDI key、RSI target通过平衡push/pop保存，R9/R10不变；RSP结束于newF。CLD后的前向移动在dest=source-64时不会提前覆盖未读源，独立逐字节oracle也覆盖未知空洞：复制未知源会清除目的区旧知识，不补零，物理旧尾部单独保留。[Intel CLD规范](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf)及[64位string/REP计数7.3.9.4](https://cdrdv2-public.intel.com/843820/325462-sdm-vol-1-2abcd-3abcd-4-1.pdf)约束方向与默认RCX计数；不构成代码实际执行证据。

`copied_positive_frame`只投影非负scratch范围，newF-8/key、-16/target、-24/PUSHFQ等瞬时槽和未知周围内存未加入，不是完整原生可恢复状态。POPFQ的完整特权/控制位不建模。没有默认某个ABI余数，也没有把条件push加入已验证69步计数。

## 集中核验

原位检查2594不同指令、407相对边记录（含另存下一条件根）、462活跃写入范围、37段flags和4处省略原指令。32组逐字节shadow检查2688次真实trace符号写入及完整终态；279独立公式、8220代数/谓词、17408任意flags掩码、73728部分读取、48稀疏重叠复制及16对齐情况通过。33个拒绝fixture包括额外指针/内存/栈写、flags改写、预算截断、有效零移位与未审查存储宽度。核验输出SHA在[validation.json](../../artifacts/game-research/core-flags/validation.json)。

```powershell
python -X utf8 tools/game-research/flag_flow_probe.py
python -X utf8 tools/game-research/flag_boundary_audit.py
python -X utf8 tools/game-research/validate_flag_flow.py
python -X utf8 tools/game-research/build_flag_flow_reference.py
```

## 逐步索引

| step | 项目规则 | 原handler RVA | 保存游标偏移byte | 下一RVA |
| --- | --- | --- | --- | --- |
| 0 | stack_nand64_flags_v1 | 0x198dba7c | 64 → 64 | 0x1988dfcf |
| 1 | context_qword_transport_v1 | 0x1988dfcf | 64 → 72 | 0x1984048d |
| 2 | constant_qword_push_v1 | 0x1984048d | 72 → 64 | 0x1980ef6d |
| 3 | stack_nor64_flags_v1 | 0x1980ef6d | 64 → 64 | 0x19848c65 |
| 4 | context_qword_transport_v1 | 0x19848c65 | 64 → 72 | 0x198afbfd |
| 5 | frame_qword_push_v1 | 0x198afbfd | 72 → 64 | 0x198523b7 |
| 6 | constant_qword_push_v1 | 0x198523b7 | 64 → 56 | 0x1989cc35 |
| 7 | stack_nand64_flags_v1 | 0x1989cc35 | 56 → 56 | 0x197ac057 |
| 8 | context_qword_transport_v1 | 0x197ac057 | 56 → 64 | 0x1979c4d7 |
| 9 | saved_cursor_push_v1 | 0x1979c4d7 | 64 → 56 | 0x198a9c79 |
| 10 | stack_indirect_qword_load_lahf_v1 | 0x198a9c79 | 56 → 56 | 0x1984cf1c |
| 11 | stack_nand64_flags_v1 | 0x1984cf1c | 56 → 56 | 0x198c9588 |
| 12 | context_qword_transport_v1 | 0x198c9588 | 56 → 64 | 0x197a3dc9 |
| 13 | stack_add64_flags_v1 | 0x197a3dc9 | 64 → 64 | 0x1988b4bd |
| 14 | context_qword_transport_v1 | 0x1988b4bd | 64 → 72 | 0x198ab71e |
| 15 | context_qword_transport_v1 | 0x198ab71e | 72 → 80 | 0x198db01d |
| 16 | constant_word_push_v1 | 0x198db01d | 80 → 78 | 0x1984a1cc |
| 17 | frame_qword_push_v1 | 0x1984a1cc | 78 → 70 | 0x19851827 |
| 18 | constant_qword_push_v1 | 0x19851827 | 70 → 62 | 0x19819230 |
| 19 | stack_nor64_flags_v1 | 0x19819230 | 62 → 62 | 0x197ce3af |
| 20 | context_qword_transport_v1 | 0x197ce3af | 62 → 70 | 0x197f8888 |
| 21 | stack_shr64_flags_v1 | 0x197f8888 | 70 → 64 | 0x1987a66f |
| 22 | context_qword_transport_v1 | 0x1987a66f | 64 → 72 | 0x1988ecca |
| 23 | constant_qword_push_v1 | 0x1988ecca | 72 → 64 | 0x1988dc57 |
| 24 | stack_add64_flags_v1 | 0x1988dc57 | 64 → 64 | 0x198bd501 |
| 25 | context_qword_transport_v1 | 0x198bd501 | 64 → 72 | 0x197fd0a2 |
| 26 | context_qword_transport_v1 | 0x197fd0a2 | 72 → 80 | 0x1987b2a0 |
| 27 | constant_qword_push_v1 | 0x1987b2a0 | 80 → 72 | 0x19880446 |
| 28 | frame_qword_push_v1 | 0x19880446 | 72 → 64 | 0x197cd53d |
| 29 | frame_qword_push_v1 | 0x197cd53d | 64 → 56 | 0x198c7558 |
| 30 | stack_nor64_flags_v1 | 0x198c7558 | 56 → 56 | 0x1984d83a |
| 31 | context_qword_transport_v1 | 0x1984d83a | 56 → 64 | 0x1981b441 |
| 32 | stack_nand64_flags_v1 | 0x1981b441 | 64 → 64 | 0x1988dfcf |
| 33 | context_qword_transport_v1 | 0x1988dfcf | 64 → 72 | 0x1986082d |
| 34 | saved_cursor_push_v1 | 0x1986082d | 72 → 64 | 0x1986a5b0 |
| 35 | stack_indirect_qword_load_v1 | 0x1986a5b0 | 64 → 64 | 0x19836b99 |
| 36 | stack_nor64_dead_bswap16_v1 | 0x19836b99 | 64 → 64 | 0x19848c65 |
| 37 | context_qword_transport_v1 | 0x19848c65 | 64 → 72 | 0x197a9cb0 |
| 38 | constant_qword_push_v1 | 0x197a9cb0 | 72 → 64 | 0x198875ba |
| 39 | frame_qword_push_v1 | 0x198875ba | 64 → 56 | 0x197bc7b1 |
| 40 | stack_nand64_flags_v1 | 0x197bc7b1 | 56 → 56 | 0x197ac057 |
| 41 | context_qword_transport_v1 | 0x197ac057 | 56 → 64 | 0x198d1ed6 |
| 42 | saved_cursor_push_v1 | 0x198d1ed6 | 64 → 56 | 0x1987366f |
| 43 | stack_indirect_qword_load_lahf_v1 | 0x1987366f | 56 → 56 | 0x198ac3ff |
| 44 | stack_nand64_flags_v1 | 0x198ac3ff | 56 → 56 | 0x198c9588 |
| 45 | context_qword_transport_v1 | 0x198c9588 | 56 → 64 | 0x1986f973 |
| 46 | stack_add64_flags_v1 | 0x1986f973 | 64 → 64 | 0x1988b4bd |
| 47 | context_qword_transport_v1 | 0x1988b4bd | 64 → 72 | 0x197b6b66 |
| 48 | frame_qword_push_v1 | 0x197b6b66 | 72 → 64 | 0x198478bd |
| 49 | stack_add64_flags_v1 | 0x198478bd | 64 → 64 | 0x198ab71e |
| 50 | context_qword_transport_v1 | 0x198ab71e | 64 → 72 | 0x197ce3af |
| 51 | context_qword_transport_v1 | 0x197ce3af | 72 → 80 | 0x197a2616 |
| 52 | frame_qword_push_v1 | 0x197a2616 | 80 → 72 | 0x19870469 |
| 53 | frame_qword_push_v1 | 0x19870469 | 72 → 64 | 0x198861ba |
| 54 | frame_qword_push_v1 | 0x198861ba | 64 → 56 | 0x197e23b4 |
| 55 | frame_qword_push_v1 | 0x197e23b4 | 56 → 48 | 0x1986b130 |
| 56 | frame_qword_push_v1 | 0x1986b130 | 48 → 40 | 0x198afbfd |
| 57 | frame_qword_push_v1 | 0x198afbfd | 40 → 32 | 0x1984a1cc |
| 58 | frame_qword_push_v1 | 0x1984a1cc | 32 → 24 | 0x19880446 |
| 59 | frame_qword_push_v1 | 0x19880446 | 24 → 16 | 0x197cd53d |
| 60 | frame_qword_push_v1 | 0x197cd53d | 16 → 8 | 0x198875ba |
| 61 | frame_qword_push_v1 | 0x198875ba | 8 → 0 | 0x197b6b66 |
| 62 | frame_qword_push_v1 | 0x197b6b66 | 0 → -8 | 0x197a2616 |
| 63 | frame_qword_push_v1 | 0x197a2616 | -8 → -16 | 0x19870469 |
| 64 | frame_qword_push_v1 | 0x19870469 | -16 → -24 | 0x198861ba |
| 65 | frame_qword_push_v1 | 0x198861ba | -24 → -32 | 0x197e23b4 |
| 66 | frame_qword_push_v1 | 0x197e23b4 | -32 → -40 | 0x1986b130 |
| 67 | frame_qword_push_v1 | 0x1986b130 | -40 → -48 | 0x198afbfd |
| 68 | frame_qword_push_v1 | 0x198afbfd | -48 → -56 | 0x1984a1cc |

## 下一明确路径与未完成项

条件前缀后继是RVA0x19880446，源0x1545157e，整数key0xfffffffe955c77aa，保存游标-64。[下一原位有界图](../../artifacts/game-research/core-flags/conditional-next-handler.json)已存。需明确区分搬移后F=S-448与直接路径F=S-384-a（a=1..15），更新下一规则的帧几何契约后继续，不能沿用旧unchanged-frame的JA证明。

完整引导、虚拟节、metadata Reader、方法注册、输入及出刀/闪避/振刀消费者、碰撞有效窗口和网络/服务器确认仍未恢复。本轮没有新游戏资源包解码、实机运行或性能收益证据。全链路目标继续；TN4.2便携包保持原交付快照。
