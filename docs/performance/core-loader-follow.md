# 条件加载后继、DWORD传送与通知值

第三十阶段，2026-10-23。只读原GameAssembly.dll，SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。沿Phase29七个准备状态实际提交100个后继条件实例：process attach一条85步，其他三种通知的U!=0各3步、U==0各2步。标准加载/正常完成假设、未知RDX高位、入口lpvReserved与U/V别名全部保留；没有执行DLL或读取宿主/游戏进程内存。

## 已取得的值流

非零U路径将V−1的低32位写入F+0，实际4B读取/4B存储/保存游标+4；随后复制的是较早ADD32(~V,1)的flags。零U路径的NOR32恢复通知值X；通知0时ZF=1，通知2/3时ZF=0，另将flags运输到F+128。进程加载通知路径经历一次新的已知source reset，在新编码源上继续到未审查的间接DWORD读取。

这些是加载条件下的精确数据/状态位连接，尚未取得对应玩法函数或判定窗口。2442个原指令地址包含先前重叠和下一候选，并非新增函数数量；三个新终态原图都与原文件核字节，未提交后继效应。

## 非零U：V−1的4B保存与ADD flags复制

原0x198c39b3使用 `MOV EBP,DWORD PTR[R8]`；`R8+=4`，后经byte decoder将这次槽偏移解为0，写 `DWORD PTR[RSP+R10]`。本路径F=−448，故目的S−448..−445，原上方4字节不因该DWORD写被清零。值源是上一阶段的 `(V−1) mod2^32`，仍受U+0x118读取前S字节约束。

后两步从F+176（S−272）读同一旧ADD32 flags，分别压入S+72/S+64。它的ZF等价V==0；它与之后NAND32保存的ZF等价V==1不是同一个flags快照。下一RVA0x1979f6c2将读取这两份qword作新逻辑，尚待审查。

byte槽数学式为 `slot=((0x11−(operand xor low8(key))) mod256) xor0x30`；只更新key低8位。DWORD变换再与更新key低32位异或，NOT、INC、ROR1、NEG、SUB0x1561602d、BSWAP，更新key低32位而保留高位；原始负向编码游标共退5B。完整原bytes、地址与分发函数见[API](reference/index.html#entry=loader-follow-dword)。

## 零U：原通知值与NOR32

0x198952bf路径读两个DWORD，两者均来自~X32。NOT两输入再AND，得到 `NOR32(~X,~X)=X`。结果4B写S+76；8B flags写S+68，SF取bit31、CF/OF=0，AF未定义，完整系统/控制位保持未知。

在本阶段附加条件下X只取0/2/3，所以保存ZF分别1/0/0，SF都0。下一qword运输将这次flags写F+128（S−320）；尚未找到消费它的控制分支。未把通知值当成攻击、振刀或动作状态。

## 进程加载通知：85步与新源

新游标push先保存S−1600地址，R9减8；随后已有frame/transport/constant/ADD规则继续。step54再次到48原指令reset，顶层pointer为 `0x192b69484+DIR64_load_delta`。字段0x198af591原8B为0，重定位表type10；装载delta在key归一化中抵消。

新原DWORD从RVA0x12b69484读取，得到下一0x197bbef6、key0x16d465dd2、source0x12b69488，保存游标S−1760，F仍S−2112。此后19次qword运输带着原快照、S地址、混合flags及未知入口lpvReserved继续；未误写成19个完整未变的入口寄存器。后续常量0、ImageBase0x180000000与delta参与ADD，全部操作数定义保留。

该85步链停在0x197aee35的新间接DWORD读候选。当前保存游标S−1616；是否以及如何读取保存区/头字段，需要下一模块按实际地址来源验证，不能只凭MOV名称断言已读到metadata或PE头。

## 开发API与实现

所有下列函数为本项目研究工具，并非恢复的游戏源码。完整原汇编、项目实现、关联和源指纹均收入[离线开发参考](reference/index.html#entry=loader-follow-scope)。

| 项目函数 | 输入/返回 | 守卫/效果 |
| --- | --- | --- |
| recognize_r10_cursor | 原图→proof/拒绝 | RDX捕获游标到8B store、R9/R10/key/target活跃区间、CMP→JA；复用同一36指令false profile |
| recognize_reverse_transport32 | 原图→proof/拒绝 | DWORD读写和R8+4，byte/word两段decoder，高32位key保留 |
| recognize_rdi_nor32 | 原图→proof/拒绝 | NOT/NOT/AND32、4B结果/8B flags、PUSHFQ状态位时刻与JA |
| r10_cursor_dispatch / reverse_transport32_dispatch / rdi_nor32_dispatch | key、原operand/word、target → 后继/key/槽 | 逐宽度整数公式，不执行原生指令 |
| nor32_value | 两个符号DWORD,label → result/flags | bitvector NOR32，结果/flags定义位宽32；不填未知RFLAGS |
| run_stage | 七个冻结准备状态→步骤/终态 | 新engine只按明确named effects改S相对字典；source-reset需原位DIR64与新源DWORD可读 |
| prepare_cases | Phase29 summary→7 seeds | 已有bindings、U/V及读前stack snapshot完整继承，无新predicate猜测 |

模型[loader_follow_model.py](../../tools/game-research/loader_follow_model.py)、引擎[loader_follow_engine.py](../../tools/game-research/loader_follow_engine.py)、探针[loader_follow_probe.py](../../tools/game-research/loader_follow_probe.py)、独立核验[validate_loader_follow.py](../../tools/game-research/validate_loader_follow.py)。旧模型/引擎/产物冻结；新helper清单也包含所有继承的Phase28规则，防止只锁定当前小模块而漏掉旧decoder变动。

## 精确终态

| case | 提交步骤 | 下一RVA | 编码源RVA | 整数key | saved / F相对S，B |
| --- | --- | --- | --- | --- | --- |
| dll-0-unonzero | 3 | 0x1979f6c2 | 0x18e58d7c | 0x198fbc7de | 64 / -448 |
| dll-0-uzero | 2 | 0x198c561d | 0x18e7c311 | 0x198e9f560 | 76 / -448 |
| dll-1 | 85 | 0x197aee35 | 0x12b6952a | 0xed58270b | -1616 / -2112 |
| dll-2-unonzero | 3 | 0x1979f6c2 | 0x18e58d7c | 0x198fbc7de | 64 / -448 |
| dll-2-uzero | 2 | 0x198c561d | 0x18e7c311 | 0x198e9f560 | 76 / -448 |
| dll-3-unonzero | 3 | 0x1979f6c2 | 0x18e58d7c | 0x198fbc7de | 64 / -448 |
| dll-3-uzero | 2 | 0x198c561d | 0x18e7c311 | 0x198e9f560 | 76 / -448 |

均因未审查新形状自然停止，未触及每case256步预算。下一三个方向是R10间接DWORD读取、reverse NOR64、RDI DWORD运输；不能将下一候选的反汇编列表算作已提交投影。

## 集中核验与复现

2442不同原指令、308相对边、356活跃区间、26 flags区间、18既有修复profile实例、48源重设原指令通过。七状态各16数学环境：71680初态字节、1600步骤、1616值读、3312 store、800 JA，48 V−1/DWORD、48通知NOR32和16源重设检查通过；既有V别名读取33次无命中、15次4B命中，未新增读取变量。3132公式边界及19个拒绝fixture通过，覆盖错误宽度/步进、关键寄存器破坏、flags破坏、额外存储/栈效应及reset原字节/边界变动。当前7条续流没有false修复/复制实例；原profile的读取核验与实际投影明确分开。

```powershell
python -X utf8 tools/game-research/loader_follow_probe.py
python -X utf8 tools/game-research/validate_loader_follow.py
python -X utf8 tools/game-research/build_loader_follow_reference.py
```

没有新的游戏方法体、完整映像还原、metadata解码、Reader/注册函数、精确战斗窗口或实机性能收益。继续从实际新终态追踪；真实游戏验证暂缓，软件ZIP及旧显式bundle解码范围不变，链剑独立线程未触碰。
