# 原生交接边界、通知掩码消费与RSI续流

第三十六阶段，2026-10-24。五条活动续流共268个具名效果步骤：V!=1通知0为45、通知2/3各54，通知0/U==0的新RSI布局25，attach90。另1次RSI固定源前缀、3条新40指令原生交接边界、2条旧返回分别记账。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`；原目录只读，标准DLL加载、x64 ABI、flat64、正常完成及映像/栈分离等条件继续保留。

## V==1已到固定原生恢复尾，目标体仍缺

通知0/2/3的U!=0且V==1三个父状态分别审查同一40指令/101B固定尾部。0x197c679a的MOV RSP,R9从S−64开始读取，随后15个GPR和一份flags恰好消费S−64..63；各家族恢复后的最后写均为对应POP。RET@0x197a174d消费S+64，若正常完成则RSP=S+72。

该槽由父具名步骤索引46的preferred VA常量0x18096a854、47的DIR64 delta与48的ADD64构成，索引49..65没有覆盖S+64..71的写或copy。因此目标是加载基址B+RVA0x96a854。原PE的.text为virtual-only/raw_size0，目标原文件指令未取得；这只是精确条件交接边界，不能当作目标体恢复或实机RET成功。

下表为通知0的完整恢复顺序；通知2/3的各自矩阵及值表达式均保存在独立边界产物中，RDX低32保留各自通知，没有复制case0的值替代另外两条。

| 目的家族 | S相对源槽，byte | 原POP RVA | 保存值来源标签，非实测值 |
| --- | --- | --- | --- |
| r10 | -64 | 0x197c67a6 | snapshot(r10@0x197c54c3) |
| rsi | -56 | 0x197c67a8 | snapshot(rsi@0x197c5499) |
| rbx | -48 | 0x197c67ae | snapshot(rbx@0x197c54a1) |
| rflags | -40 | 0x197c67b4 | add64_result(phase32_dll-0-unonzero_step6) |
| rdi | -32 | 0x197c67bf | snapshot(rdi@0x197c549e) |
| r14 | -24 | 0x197c67c0 | snapshot(r14@0x197c54ab) |
| r12 | -16 | 0x197c67cc | snapshot(r12@0x197c54b6) |
| r15 | -8 | 0x197c67d0 | snapshot(r15@0x197c54d0) |
| r13 | 0 | 0x197c67d7 | snapshot(r13@0x197c54a2) |
| rdx | 8 | 0x197c67dc | snapshot(rdx@0x197c549a) |
| rcx | 16 | 0x197c67dd | snapshot(rcx@0x197c54aa) |
| r11 | 24 | 0x197c67e5 | snapshot(r11@0x197c54c1) |
| r9 | 32 | 0x19865c3a | snapshot(r9@0x197c5494) |
| r8 | 40 | 0x19865c3c | snapshot(r8@0x197c54b8) |
| rbp | 48 | 0x19865c42 | saved_stack_base+0x70 |
| rax | 56 | 0x19865c43 | nor64_result(phase23_b1_a0_step8) |

RAX取回U!=0快照但没有具体值；U64非零不能推出低32位DLL BOOL一定为TRUE。RCX取回加载基址，R8为未知lpvReserved，RBP为S+112地址而非已证明原入口RBP。entry_RSP仍是S+152，因此本尾部不是返回原caller的证明。

POPFQ来自S−40保存的两份旧32位flags合成：ADD32快照掩码0x815提供CF/PF/AF/OF，NAND32快照提供其余选择位，包括ZF/SF。完整未知位保留，它不是原入口RFLAGS；POPFQ之后无算术flags写，但权限/保留位、IF/IOPL/RF/VM不能等同于无条件完整64位赋值。完整原图、目标构造及后续无覆盖审计见[原生边界参考](reference/index.html#entry=exit-native)。

## V!=1逐通知收窄后，真正消费B/A/A编码源

父步骤索引87分别得到NOR32(~reason,~reason)=reason：通知0结果0/ZF1，通知2结果2/ZF0，通知3结果3/ZF0。本批对每case仅替换该完整反ZF表达式的5个节点，涉及S−448、S−408、S−80三个8B单元；完整flags、U/V定义、原V!=1条件与V读取前字节别名保持，没有新增V分区。

因此通知0选择B=0x198e7c184，通知2/3选择A=0x198e32d54。每条首个具名source_reset重新证明raw-zero DIR64及保存指针，从指针−4读取原DWORD；当前内存变化只发生在符号S字节字典中。

| 通知low32 | preferred源指针 | 原DWORD RVA / file offset | 原字节 | 下一RVA |
| --- | --- | --- | --- | --- |
| 0 | 0x198e7c184 | 0x18e7c180 / 0x6a8b580 | e024340d | 0x1982d31d |
| 2 | 0x198e32d54 | 0x18e32d50 / 0x6a42150 | 30c89a31 | 0x19830013 |
| 3 | 0x198e32d54 | 0x18e32d50 / 0x6a42150 | 30c89a31 | 0x19830013 |

45/54/54个后继步骤分开保留原通知与保存值，不能因为通知2/3选源相同就合并语义。完整before/after与源消费者见[逐通知参考](reference/index.html#entry=exit-refine)。

## RSI倒读布局只启用实际四类效果

原0x19868617的42条/152B固定profile从R9保存区消费指针0x198e5955f+Δ，推进saved8B；输出RSI倒向编码源、RDI保存游标、R8滚动key、R11目标。DIR64字段RVA0x19831cfc/file0x74410fc，anchor0x19831d10。原DWORD位于RVA0x18e5955b/file0x6a6895b，字节50c8747c，解码delta−223771到0x197fb2f5/key0x1671900ba。JMP R11在F−8留下key，F不变。

后续25步为21次上下文QWORD搬运、常量1次、帧读取2次、ADD64 1次。transport/frame各先读1B偏移再倒向读4B分发；常量读8B再读4B，低8/低32和完整64位key更新分别保持。常量/帧的自然几何仅提交JA taken，false-arm修复禁用。

帧形状的BSR R8W,R8W位于PUSH/POP R8间，saved key只由DWORD栈XOR更新；ADD形状的BSR DX,BP目的由MOVSXD完整覆盖，其flags先被ADD64重写再保存。两种条件未定义scratch均不求具体值。原图、25步完整效果、纯整数decoder与本项目接口见[RSI参考](reference/index.html#entry=exit-rsi)。

## attach：SP输入的BSF与新NAND64

原0x1982294f的53条/158B固定NAND64 profile复用已审decoder，但PUSH R11后出现BSF R11W,SP@0x19846fbd；POP R11@0x19846fcc完整覆盖scratch。中间DWORD[RSP]的XOR只更新保存key的低32位，未以scratch目的替代它。

当前S mod16=0、F=S−2112，BSF时RSP=F−8，因此SP mod16=8，条件下可排除SP==0。`source_stack_fact`只给模事实，不取得实际栈地址或具体BSF结果；规则仍保守记录SP==0时目的未定义的边界，不为所有SP作非零假设。

attach继续90步，期间还消费已有source reset，并精确保持DWORD传送/读取及QWORD间接写入的各自宽度。原位合同与全部90步骤索引见[BSF参考](reference/index.html#entry=exit-bsf)。

## 精确终态与下一研究路径

五条均在无已审具名规则处停止，未提前提交下一候选。saved/F相对S的单位为byte，RVA不是时间或游戏帧。

| 完整case | 步骤 | mode | 下一RVA | 源RVA | key | saved / F，byte |
| --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-exit/cases/dll-0-unonzero-vne1.json) | 45 | rdi_reverse | 0x197f732b | 0x18e7c09e | 0xda71637 | -80 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-exit/cases/dll-0-uzero.json) | 25 | rsi_reverse | 0x19853328 | 0x18e594d8 | 0xe87fd0f5 | 64 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-exit/cases/dll-1.json) | 90 | r10_forward | 0x198aec5e | 0x123fcb61 | 0x19d4b229c | -1612 / -2112 |
| [dll-2-unonzero-vne1](../../artifacts/game-research/core-loader-exit/cases/dll-2-unonzero-vne1.json) | 54 | rdi_reverse | 0x198be7f7 | 0x18e32c39 | 0x1670e88bb | 24 / -448 |
| [dll-3-unonzero-vne1](../../artifacts/game-research/core-loader-exit/cases/dll-3-unonzero-vne1.json) | 54 | rdi_reverse | 0x198be7f7 | 0x18e32c39 | 0x1670e88bb | 24 / -448 |

- 通知0/V!=1重遇0x197f732b的既有38条源prefix，当前U/V条件不同；重复入口不是相同状态或循环，下一模块可按新父证据复用。
- RSI的0x19853328是新cursor-push候选；当前saved64→56应保存S+64地址，候选JA为56>−128，但本轮没有提交它或false-arm repair。
- attach的0x198aec5e是新DWORD帧push候选；4B写不能套8B规则，邻接字节、1B偏移及4B分发需要单独审查。
- 通知2/3且V!=1到0x198be7f7旧38条尾部候选，但U!=0，旧审查只覆盖U==0。当前RAX应保留U，flags来自本批索引30 ADD64及48回填，RET槽S+152仍未知；本批未提前审查这组新条件，不能声称TRUE返回。

三条新V==1原生边界与两条旧返回均不放进268步骤。目标体缺raw、完整映像/metadata、方法注册和玩法消费者仍是后续缺口，详见[停止边界](reference/index.html#entry=exit-next)。

## 开发接口与集中验收

| 本项目接口 | 用途 | 边界 |
| --- | --- | --- |
| review_return(graph,case) | 固定40条恢复矩阵、flags来源和构造RET目标 | 各case独立；不执行目标、不冒充原caller返回 |
| refine_seed(seed,parent) | 逐通知替换NOR32反ZF的5节点/3单元 | 原定义/完整flags/V别名不改，不新增fork |
| recognize_switch / switch_dispatch | 固定42条RSI交接和纯整数源decoder | whole DLL、原位/边、DIR64及指针证明分别核验 |
| recognize_rsi / rsi_specs | 四种实际RSI具名效果 | 显式寄存器合同、位宽、flags活跃区及尾形状 |
| source_stack_fact | SP模16及非零条件事实 | 不读取栈，不给scratch结果补值 |
| recognize_bitlogic / bitlogic_specs | 固定SP/BSF NAND64新形 | 与旧guard分开，原位数据/flags死值边界单列 |
| validate_loader_exit | 原字节、独立公式、影子字节和原生边界验收 | 数学样例非实机值，父哈希闭包必须一致 |

函数/recipe名属于本项目研究工具，未作为原游戏函数名或完整业务源码。复现顺序为`loader_exit_probe.py`、`validate_loader_exit.py`、`build_loader_exit_reference.py`，随后由主线程重建离线页面并做交互验收。

validator SHA256 `0812c79067b19735fa76a42c6bed9d8414ce23362f893d2a4c95e9107914ecd1`。128个基环境尝试中，活动路径接受77、新原生边界接受36，共113；已知别名冲突拒绝15。这些是反例核验样例，不是U/V穷举；本批V读前已知字节数只出现0或4，1..3未在当前基环境出现，原约束仍继承。

4135个影子步骤检查、576个原生弹出值检查、114912个公式检查通过。拒绝样例分为形状34、原生边界16，合计50，两类分别记账。38个repair profile只作固定字节审查，本批没有提交自然false-arm修复。完整计数及哈希闭包见[validation](../../artifacts/game-research/core-loader-exit/validation.json)。

5522个原地址包含既有重叠、固定前缀、尾部及下一候选，不是恢复的方法数。页面验收记录在[实现记录](core-loader-exit-progress.md)。没有执行游戏/DLL、获取实机U/V或验证FPS/输入延迟收益。
