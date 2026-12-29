# 非零U callback边界、RSI游标与DWORD帧续流

第三十七阶段，2026-10-24。三条活动状态共66个具名步骤：通知0/V!=1的R10倒读63步、RSI2步、attach1步。另两条新的非零U callback边界、三条旧原生映像交接、两条旧返回与1次复用38指令源前缀分别记账。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`，原游戏目录只读。

## 非零U条件下重新审查38指令callback尾

通知2/3且U!=0、V!=1的两条父状态到达0x198be7f7。旧模块只接受U==0，因此本批在新helper中分别审查这两组条件，未放宽旧guard。固定38条尾部MOV RSP,R8令原生栈指向S+24，15个GPR与一份flags消费S+24..151；RET@0x1980622b消费S+152=entry_RSP，正常完成条件下post-RSP=S+160。返回槽内容仍未知。

下表为通知2的完整恢复顺序；通知3使用自己的memory/通知及flags定义单独核验，不能从另一case复制值。

| 目的家族 | S相对源槽，byte | 原POP RVA | 保存值来源标签，非实测值 |
| --- | --- | --- | --- |
| rcx | 24 | 0x198be803 | snapshot(rcx@0x197c54aa) |
| rax | 32 | 0x198be80c | nor64_result(phase23_b1_a0_step8) |
| r13 | 40 | 0x198be80f | snapshot(r13@0x197c54a2) |
| rsi | 48 | 0x198be81a | snapshot(rsi@0x197c5499) |
| r15 | 56 | 0x198be81b | snapshot(r15@0x197c54d0) |
| rflags | 64 | 0x198be829 | pushfq_after_add64(phase36_dll-2-unonzero-vne1_step30) |
| rdi | 72 | 0x198be832 | snapshot(rdi@0x197c549e) |
| r10 | 80 | 0x198be836 | snapshot(r10@0x197c54c3) |
| rbx | 88 | 0x198be838 | snapshot(rbx@0x197c54a1) |
| r11 | 96 | 0x198be839 | snapshot(r11@0x197c54c1) |
| r14 | 104 | 0x198be83f | snapshot(r14@0x197c54ab) |
| r12 | 112 | 0x198be841 | snapshot(r12@0x197c54b6) |
| r9 | 120 | 0x198be844 | snapshot(r9@0x197c5494) |
| rdx | 128 | 0x198be846 | snapshot(rdx@0x197c549a) |
| r8 | 136 | 0x198be84e | snapshot(r8@0x197c54b8) |
| rbp | 144 | 0x198be856 | snapshot(rbp@0x197c54ba) |

RAX来自原U快照，条件为U64!=0，实际值未取得；这不等于EAX!=0，也不代表DLL BOOL为TRUE。独立数学环境中有4个U64非零但低32位为零的反例，它们不是取得的游戏数值。POPFQ来源为父阶段索引30的ADD64(S+80,0x40) flags，经索引48回填到保存槽；它不是原入口完整RFLAGS。各家族最后写、算术flags与权限/保留位限制分开处理，BSWAP BP的未定义scratch由POP RBP完整覆盖。原图、完整矩阵、flags定义与RET槽见[callback参考](reference/index.html#entry=callbacks-return)。

这两条是新的条件静态边界审查，不增加具名步数；没有观测实际返回，也没有取得原caller具体地址。它们与此前三条目标明确为B+RVA0x96a854但目标无原文件字节的原生交接不同，所有边界继续分别保存。

## 同一源前缀在不同完整状态下复用

通知0/V!=1重遇原0x197f732b的38条RDI→R10倒读前缀。本批按当前S−80值0x19545c606+Δ及raw-zero DIR64字段RVA0x197c5582重新核对，从RVA0x1545c602/file0x306ba02读原DWORD93a4b346，解到0x1988dfcf/key0x195494c38；saved推进8B，JMP RSI在F−8留下key。

输出合同仍为R10倒向编码源、R9保存游标、RDI key、RSI目标。旧profile和纯公式原样复用，但当前U!=0/V!=1条件、原flags、外部读取定义和读前别名全部保留。相同RVA及编码流不是完整状态等同或循环证明。完整当前父证据与后继见[源前缀参考](reference/index.html#entry=callbacks-source)。

## RSI游标push与BSF隔离

新0x19853328规则先复制旧RDI，再令RDI减8并写入旧保存游标地址；当前saved64→56写S+64地址，没有解引用该地址内容。原DWORD位于RVA0x18e594d4/file0x6a688d4，字节b769b0d7，解码delta186823到0x19880cef/key0xe87d0932。随后只提交一个已有RSI常量效果，本批RSI共2步。

BSF R8W,R11W@0x198c4eaa发生在PUSH/POP R8之间，保存key的DWORD栈XOR已在BSF之前完成；POP全覆盖scratch。其目的在R11W==0时未定义，本项目不求具体值，也不假设该源总非零。ADD目标及后续CMP重新建立各自flags；几何JA只提交已证明taken路径，false-arm修复继续禁用。原72行候选与所选路径分别保留，见[RSI参考](reference/index.html#entry=callbacks-rsi)。

新的RSI游标push在16个活动数学样例中按cursor通用效果核验；validation中`new_classic_cursor_push_checks=15`指本批复用的旧R10倒读游标，不能当成新的RSI样例数。

## DWORD帧push保留4B边界

attach新0x198aec5e规则先解1B帧偏移，从F+offset只取4B值，再令保存游标减4并写4B。当前saved−1612→−1616，JA比较差为176B；新4B效果不能套用旧QWORD帧push，也不允许把相邻字节补零。编码流正向推进1B偏移及4B分发，key的低8/低32更新与高位保持分别核验。

目的区new−4..−1及new+4..+7的非重叠邻接由完整shadow equality保持，高邻居另有自然16次和人工true16次显式核对。源只明确F..F+7前后保持；F−4..−1与原生F−8残留写重叠，会合法改变，不能泛称源的所有邻居都保持。

原候选图含未选false arm，其copy不计为本次提交效果。attach本批共1步；精确首步源/目的、被覆盖值、邻接字节及后继见[DWORD参考](reference/index.html#entry=callbacks-dword)。

新增`loader_callbacks_engine.py`保持旧引擎冻结，将frame预判的saved推进与实际`value_bytes`一致。F=S−2112时frame limit为S−1792：人工saved−1786只减4得到−1790，差2，JA taken；若错减8就会误选false。另一个人工saved−1788减4恰好相等，ZF1、JA false；因本模块未审该修复路径，0个效果提交并保留原state，停止为`stage_frame_repair_not_reviewed`。未提交candidate中的新F−2176没有应用；实际F仍−2112，memory保持原样。

这两个人工样例分别提交1步和0步，只验证几何边界，不能并入自然66步或游戏执行次数。完整样例和未提交candidate见[人工几何记录](../../artifacts/game-research/core-loader-callbacks-fixtures/summary.json)。

## 完整继承与精确终态

本批没有新V分区或predicate收窄。三个活动状态的condition、已有symbol definitions及V读取前已知字节约束原样继承；两条新callback审查也保持各自原条件。五个父活动状态没有丢失，三条旧原生交接和两条旧返回以原文件/哈希沿用。

| 完整case | 步骤 | mode | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-callbacks/cases/dll-0-unonzero-vne1.json) | 63 | r10_reverse | no_reviewed_stage_recipe | 0x19868617 | 0x1545c4b6 | 0x1607efcf3 | -88 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-callbacks/cases/dll-0-uzero.json) | 2 | rsi_reverse | no_reviewed_stage_recipe | 0x198569b3 | 0x18e594c8 | 0x178055fe | 48 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-callbacks/cases/dll-1.json) | 1 | r10_forward | no_reviewed_stage_recipe | 0x198b9ba6 | 0x123fcb66 | 0x19d4b8dd4 | -1616 / -2112 |

下一候选原图与拒绝原因均保存在[终态参考](reference/index.html#entry=callbacks-next)；未把候选效果或未知目标提前视为已恢复代码。原地址、byte偏移、具名步数均不是时间窗口或游戏帧数。

- 通知0/V!=1停0x19868617，原图为此前42条RSI源交接；本批只到该候选，尚未按当前U/V及保存值重新提交前缀。
- RSI停0x198569b3，出现新的39条ADD64候选。它与原规则要求的scratch/checkpoint不同；没有因算术外形相似就提交flags或后继效果。
- attach停0x198b9ba6，原102行图包含DWORD帧读取及保存：MOV EAX,[RSP+R8]、SUB R9,4、MOV DWORD[R9],EAX。新整图不满足本批固定profile，未提前扩推或执行false-arm copy。

## 开发接口与验收

| 本项目接口 | 作用 | 边界 |
| --- | --- | --- |
| review_return(graph,case) | 通知2/3、U!=0的新上下文恢复矩阵及flags/RET槽审查 | 原U==0 helper冻结；U64/EAX/BOOL分别保留 |
| recognize_rsi_cursor / cursor_specs | RSI保存旧游标地址、倒向4B分发及JA合同 | 没有游标内容读取；BSF死值和false-arm边界明确 |
| recognize_dword_frame / dword_specs | 1B偏移、4B帧读取/保存与独立decoder | 原99行图中65行taken路径，不扩大写宽或清相邻字节 |
| prepare_cases / run_stage | 5父状态→3活动+2callback，旧5边界另列 | 不新增V分区或refinement，不执行原生代码 |
| validate_loader_callbacks | 原字节/整数公式/字节别名与新callback独立核验 | 数学环境不是取得实机U/V，完整哈希闭包必需 |

这些函数和recipe名称属于本项目研究工具，不是原游戏函数名或完整源码。复现顺序为`loader_callbacks_probe.py`、`validate_loader_callbacks.py`、`build_loader_callbacks_reference.py`；之后由主线程重建并验收离线页面。

最终validator SHA256 `9665c6072f9e9f24303cf9657709e078e1050d850286d4c7b8389cf2430c8dcb`。本批80个基环境尝试接受77（活动47、callback30），拒绝3个已知别名冲突样例；它们不是U/V穷举。人工几何32个数学样例另计：16个true各提交1步，16个false各提交0步，不混入自然66步或上述基环境。

993个影子步骤、480个callback弹出值及49266个公式检查通过；4处CQO/CDQ等隐式定义修正单列。各组拒绝样例计数为`{"synthetic_negative_fixtures": 21, "callback_negative_fixtures": 16}`，总计37。完整混合宽度/邻接字节、数学接受/拒绝、原生矩阵及哈希闭包见[validation](../../artifacts/game-research/core-loader-callbacks/validation.json)，页面验收见[实现记录](core-loader-callbacks-progress.md)。

完整映像/metadata、方法注册、玩法执行函数及攻击/闪避/振刀准确判定窗口仍缺；没有执行游戏/DLL、取得服务端代码或验证实机性能/输入延迟收益。
