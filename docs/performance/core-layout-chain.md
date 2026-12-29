# 倒向布局链、DWORD压栈与R10帧修复

第二十六阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。Phase25冻结输出/工具逐哈希核对；游戏安装目录只读，没有加载DLL、执行游戏或读取进程内存。

## 实际成果与证据范围

48种原条件完整保留：B0的R10正向源各6步；B1/U!=0的R11倒源各29步；B1/U==0的RDI倒源各73步，共1728后继条件实例，另有32次布局切换。两个新切换共97原指令；3255个不同原指令地址包括旧重叠和下一候选，不能当作3255个恢复函数。

另外16个合成修复case只测一条原false profile，与48种条件续流完全分开。没有新增外部读取，U仍保留原条件和来源。完整Reader/方法注册、玩法执行函数、准确振刀/闪避窗口和服务器实现仍缺；真实游戏继续暂缓，TN4.2软件ZIP未覆盖。

## API与关联代码

下列函数名均为本项目命名，不属于恢复的游戏C#方法。原汇编、RVA、file offset、原bytes及关联在[离线API参考](reference/index.html#entry=layout-chain-scope)。实现：[layout_chain_model.py](../../tools/game-research/layout_chain_model.py)、[layout_chain_engine.py](../../tools/game-research/layout_chain_engine.py)、[layout_chain_probe.py](../../tools/game-research/layout_chain_probe.py)。

| 项目函数 / recipe | 参数与返回 | 具体责任 |
| --- | --- | --- |
| recognize_switch(graph) | 原图 → 49/48指令profile或拒绝 | 完整新前缀/后半段byte签名、直接边和末端，不因旧后半段相同就接受 |
| switch_dispatch(recipe, preferred64, word32) | → normalized key、offset/sign32、后继RVA/key64 | 分别复用已验收的reverse/terminal公式；新source bias单独核对 |
| recognize_r10_frame / r10_frame_dispatch | 原图或key64/byte/word32/targetRVA → proof或槽/key/后继 | byte选择frame槽、保存游标−8；NOT/ROL/NOT/ROR尾部等式独立验证 |
| recognize_r10_add / r10_add_dispatch | 原图或key64/word32/targetRVA → proof或key/后继 | 两qword ADD与PUSHFQ时刻；DWORD链等价(word XOR key_low32)+0x16766951 |
| recognize_reverse_dword / reverse_dword_dispatch | 原图或key64/operand32/word32/targetRVA → value_u32、中间key、后继 | 两次原PUSH/XOR DWORD/POP，保存游标−4、写4B，上32位key保持 |
| recognize_rdi_decoder / rdi_decoder_dispatch | 原图或key64/word32/targetRVA → key/后继 | 固定anchor0x198dbc10；无保存区数据效应，保存游标不变 |
| review_r10_repair(graph, selected) | JA false候选 → 36原指令profile或拒绝 | 保存分发目标RDI；key暂存、SUB flags、copy和新帧RET分别记录 |
| parent_definitions(parent) | 父case → 符号定义 | 新保留父ADD的两个operand term和位宽，原完整flags不被补齐 |
| prepare_repair_fixtures(...) | → 16 synthetic_only case | 人造F/字节覆盖未被当前条件续流访问的修复边界，不合并研究结果 |

## 两条倒向源的真实入口

U!=0原入口0x197dd002共49条指令，签名`8b532a4c26905cfc1fcc236d36ff243f2953c0683ec96ca91451de25061d1d20`。从保存区读首选VA0x198e58e5e+delta，交换源/保存角色，DIR64字段0x197d6024抵消delta；DWORD读RVA0x18e58e5a，解码后继0x198a62be/key0x198e88cd5。新布局R11倒源/R8保存/RDI key/RBX分发。

U==0原入口0x1988e09b共48条指令，签名`45d4e919132427da7a5082b7c8682d40793a5aac710d95001176434cfe87015c`。读首选VA0x198e7c4de+delta，DIR64字段0x198dbbf3抵消delta；DWORD读RVA0x18e7c4da，解码后继0x198603f0/key0x1671f833e。新布局RDI倒源/R8保存/R11 key/R9分发。

两条源先减4再读DWORD，当前源游标留在该读取RVA；保存游标均加8，F保留各自父几何。与上一阶段正向源先读再加4不同。原raw零字段只表示装载前零，不能把delta或未知虚拟区内容置零。

## DWORD、key和固定锚点

U!=0路step24原DWORD字面量解码为1：R11连续两次减4，R8减4后存DWORD；第一次key更新处理常量，第二次处理后继偏移，两次仅XOR低32位，保留key高32位。所有字节同处S相对字典，4B写入保留未覆盖字节，不能沿用8B常量压栈。

U==0路step38重新进入RVA0x198dbc10。原LEA R9,[RIP−7]明确将分发锚点设为该RVA，随后只读一个倒向DWORD、更新key/目标和F−8暂存；R8保存游标保持，无额外qword数据传送。项目recipe为rdi_anchor_decoder_v1，不是恢复的业务函数签名。

## R10 ADD的flags与36指令修复

新R10 frame byte槽链为XOR low8→NEG→SUB0x3f→ROR1→XOR0x4c→DEC；qword从F+slot复制到保存区，游标减8。分发DWORD尾部NOT/ROL1/NOT/ROR1可消去为恒等组合，但原字节和独立等式都保留。

原R10 ADD在RVA0x197f1506相加后，先将结果写[R9+8]、PUSHFQ，再CLC、POP [R9]。因此保存值是PUSHFQ时刻的ADD flags；CLC不改变已经压入内存的qword。新addition_flags定义保留两个实际operand term和bits=64，未指定完整系统/控制位。1024次ADD定义交叉检查通过。

36指令false修复签名`39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234`，原SUB在RVA0x198c344d，newF=align_down(saved−128,16)−256。原PUSH保存的是RDI分发目标，R10编码源保持；CLD/REP MOVSB向低地址复制256B，恢复flags/目标后在新F执行PUSH RDI/RET。

记录顺序为：旧F−8保存更新key；新F−8保存目标、新F−16保存SUB flags；复制256B并清除目的区对应的未知字节；最后新F−8留下RET分发目标。复制可能覆盖旧key槽，因此不能简单把RET目标记在旧F−8。

这48种条件续流里所有提交JA均true，**没有触发原false修复**。另16个人造F/字节字典用例各执行一个具名规则：8种下移96B、8种下移80B；256次数学字节复制和256次post-copy RET残留检查通过。这些幅度和字节不是读取或发现的游戏实际状态，见[单独fixture目录](../../artifacts/game-research/core-layout-chain-fixtures/summary.json)。

## 下一形状与精确状态

三条下一原形状分别是R10/RDI的另一DWORD常量解码和reverse的DWORD间接读取。当前不把相似宽度当作相同decoder，不猜间接地址或未取得的值。

| case | 当前布局 | 已提交步数 | 下一RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- | --- |
| b0-a00 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2112 |
| b1-a00-uz0 | reverse | 29 | 0x198b49c0 | 68 | -448 |
| b1-a00-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -448 |
| b0-a01 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2145 |
| b1-a01-uz0 | reverse | 29 | 0x198b49c0 | 68 | -465 |
| b1-a01-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -465 |
| b0-a02 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2146 |
| b1-a02-uz0 | reverse | 29 | 0x198b49c0 | 68 | -466 |
| b1-a02-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -466 |
| b0-a03 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2147 |
| b1-a03-uz0 | reverse | 29 | 0x198b49c0 | 68 | -467 |
| b1-a03-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -467 |
| b0-a04 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2148 |
| b1-a04-uz0 | reverse | 29 | 0x198b49c0 | 68 | -468 |
| b1-a04-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -468 |
| b0-a05 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2149 |
| b1-a05-uz0 | reverse | 29 | 0x198b49c0 | 68 | -469 |
| b1-a05-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -469 |
| b0-a06 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2150 |
| b1-a06-uz0 | reverse | 29 | 0x198b49c0 | 68 | -470 |
| b1-a06-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -470 |
| b0-a07 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2151 |
| b1-a07-uz0 | reverse | 29 | 0x198b49c0 | 68 | -471 |
| b1-a07-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -471 |
| b0-a08 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2120 |
| b1-a08-uz0 | reverse | 29 | 0x198b49c0 | 68 | -456 |
| b1-a08-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -456 |
| b0-a09 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2153 |
| b1-a09-uz0 | reverse | 29 | 0x198b49c0 | 68 | -473 |
| b1-a09-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -473 |
| b0-a10 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2154 |
| b1-a10-uz0 | reverse | 29 | 0x198b49c0 | 68 | -474 |
| b1-a10-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -474 |
| b0-a11 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2155 |
| b1-a11-uz0 | reverse | 29 | 0x198b49c0 | 68 | -475 |
| b1-a11-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -475 |
| b0-a12 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2156 |
| b1-a12-uz0 | reverse | 29 | 0x198b49c0 | 68 | -476 |
| b1-a12-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -476 |
| b0-a13 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2157 |
| b1-a13-uz0 | reverse | 29 | 0x198b49c0 | 68 | -477 |
| b1-a13-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -477 |
| b0-a14 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2158 |
| b1-a14-uz0 | reverse | 29 | 0x198b49c0 | 68 | -478 |
| b1-a14-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -478 |
| b0-a15 | r10_forward | 6 | 0x198c1eb1 | -1608 | -2159 |
| b1-a15-uz0 | reverse | 29 | 0x198b49c0 | 68 | -479 |
| b1-a15-uz1 | rdi_reverse | 73 | 0x1988b768 | 80 | -479 |

## 集中核验与复现

3255原指令地址、397相对边、483活跃区间、26段flags、23处既定sign-extension元数据修正及3个36指令profile实例通过。48×16数学环境检查27648后继步骤、512切换、256 DWORD/锚点、1024 ADD定义；连同合成用例共595328初态字节、27136值读、57088存储、8704 JA。另256合成步骤/复制/RET检查、7950公式边界（含全部byte操作数）及60拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/layout_chain_probe.py
python -X utf8 tools/game-research/validate_layout_chain.py
python -X utf8 tools/game-research/build_layout_chain_reference.py
```

主续流每case默认256步，允许1..2048；全部自然停止于新形状而非耗预算。合成fixture刻意单步，输出与主续流分开。[summary](../../artifacts/game-research/core-layout-chain/summary.json)列全部case；[validation](../../artifacts/game-research/core-layout-chain/validation.json)列工具/输出SHA。以正常完成、flat64无回绕、无异步改写、原字节不变、映像/栈域分开为条件；不提供任意原生仿真、完整游戏源码或实际战斗窗口结论。
