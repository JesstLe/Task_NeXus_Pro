# 混合宽度算术、flags保存和初始化数据消费者

第三十九阶段，2026-10-24。最终自然三条件提交15个普通具名步骤、0次固定源交接，共15个有序事件。首轮6步仅是开发中间结果；本报告和六条参考以最终集中验证的产物为准。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`，原目录只读，没有加载DLL、启动游戏或读取进程内存。

## 本批范围与最终状态

从第三十八阶段三个活动终态继续，完整U/V条件、V读取前字节别名、符号definitions及已知memory继承，没有新增谓词收窄或分区。原两条非零U callback、三条无raw目标原生交接和两条旧返回共7边界只核对旧证据哈希，不重新运行或增加新的原生审核。上一阶段单列的历史祖先replay不计为本批自然进展。

| 完整自然case | 普通步骤 | 固定handoff | 总events | 入口→终态mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-logic/cases/dll-0-unonzero-vne1.json) | 5 | 0 | 5 | rsi_reverse → rsi_reverse | 0x197e8af8 | 0x18e59495 | 0x198eb8684 | 56 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-logic/cases/dll-0-uzero.json) | 5 | 0 | 5 | rsi_reverse → rsi_reverse | 0x197e8af8 | 0x18e59495 | 0x198eb8684 | 56 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-logic/cases/dll-1.json) | 5 | 0 | 5 | r10_forward → r10_forward | 0x198a6116 | 0x123fcb81 | 0x162b04b68 | -1620 / -2112 |

`events`按event_index引用steps或source_handoffs，保持冻结schema2事件循环和五路有限注册，不引入任意native解释器。普通builtin source_reset仍是普通步骤，不重复计算handoff。完整事件索引和原字节效果见[logic-events](reference/index.html#entry=logic-events)。

| 本项目recipe | 自然实例 | 具名operation | operand / value字节 | 原完整handler图 |
| --- | --- | --- | --- | --- |
| logic_rsi_add64_v1 | 2 | add | 0 / 8 | [0x1987678a](../../artifacts/game-research/core-loader-logic/handlers/rsi_reverse-1987678a.json) |
| rsi_context_qword_reverse_v1 | 2 | transport | 1 / 8 | [0x197fb2f5](../../artifacts/game-research/core-loader-logic/handlers/rsi_reverse-197fb2f5.json) |
| logic_rsi_saved_write64_v1 | 2 | saved_write64 | 0 / 8 | [0x19799a7d](../../artifacts/game-research/core-loader-logic/handlers/rsi_reverse-19799a7d.json) |
| rsi_constant_qword_reverse_v1 | 2 | constant | 8 / 8 | [0x19806536](../../artifacts/game-research/core-loader-logic/handlers/rsi_reverse-19806536.json) |
| rsi_frame_qword_reverse_v1 | 2 | frame | 1 / 8 | [0x198d8736](../../artifacts/game-research/core-loader-logic/handlers/rsi_reverse-198d8736.json) |
| logic_r10_nand32_v1 | 1 | nand32 | 0 / 4 | [0x19896371](../../artifacts/game-research/core-loader-logic/handlers/r10_forward-19896371.json) |
| r10_context_qword_v1 | 2 | transport | 1 / 8 | [0x198aaace](../../artifacts/game-research/core-loader-logic/handlers/r10_forward-198aaace.json) |
| logic_r10_add32_v1 | 1 | add32 | 0 / 4 | [0x1979ab69](../../artifacts/game-research/core-loader-logic/handlers/r10_forward-1979ab69.json) |
| r10_cursor_push_v1 | 1 | cursor | 0 / 8 | [0x197df997](../../artifacts/game-research/core-loader-logic/handlers/r10_forward-197df997.json) |

这些函数与recipe名来自本项目研究工具，不作为原游戏函数名或完整源码。四个新固定形状的整图行数45+97+39+88=269，包含未启用false arm，不是方法数量。673个原指令地址则是本批全部已达/终态图的地址并集，二者口径不同。原汇编代码块保留RVA/file offset/raw bytes；项目Python源码另作project_source，原图、识别proof、纯decoder、公式、每步source_reads/value_reads/effects及后继可以互相追溯。

## RSI ADD64与后续保存区写入

0x1987678a新45条/140B固定profile从S+48读整数0x10、S+56读S+72符号保存区地址，结果S+88写S+56，ADD64 flags写S+48。MOVSX RDX,R8W、XCHG DX,DX、结果MOV及NOT DL不改flags；PUSHFQ先保存ADD64结果，TEST/CWD及其后scratch在保存之后。CWD只写DX，最终MOV EDX完全覆盖RDX后才进入已核对的DWORD解码链。

PUSH R8/栈低DWORD XOR/POP R8维持key高32位：中间SAR R8B/ROL R8D只改scratch寄存器，不改变已经压入栈的旧key。只有核对原XOR/BSWAP/INC/ROR3/ADD0x16dd51ef/ROR2字节链完全一致才复用旧纯decoder。

## RSI保存区QWORD写入

0x19799a7d固定39条/125B，先从旧saved读8B目的指针与saved+8读8B值，再将saved推进16B，最后写完整QWORD。原`48 89 4c 25 00`的REX.W=1、REX.X=0、SIB index=4/base=5、disp8=0，表示RBP+0，RIZ不是一个未知运行时寄存器。只有目的地址严格证明为saved_stack_base加偏移才提交，外部/未知目的不尝试写入。

BSR EBX,R13D可能在R13D为零时产生未定义目的，但下一条MOV EBX,[RSI]立即零扩展并全覆盖RBX，紧接XOR改写flags，没有保存值/地址/key/target消费者读取BSR结果。本形状没有额外PUSHFQ/POPFQ数据快照。独立纯decoder按XOR/NOT/NEG/BSWAP/DEC/NOT/ROR1核对；terminal PUSH R11/RET在F−8保留的是目标地址。完整原图、逐实例源/目的值及后继见[保存区与事件参考](reference/index.html#entry=logic-events)。

两条自然RSI路径均把原RBX快照`rbx@0x197c54a1`写到S+88，覆盖那里的原PUSHFQ快照，然后分别继续压入QWORD字面量0x18f6de625和原DIR64加载delta。完整条件仍分别保存；未知RBX没有被替换为一个实机值。

## R10 ADD32消费者

0x1979ab69原图88行/321B、taken54行/204B，两个DWORD输入经ADD EAX,ECX，saved减4后将4B sum写new+8、独立8B flags写new。EAX的零扩展不是8B内存写入；完整false arm保持禁用。

BSWAP CX发生在右DWORD已经被ADD消费之后，不改flags也不影响EAX结果；PUSHFQ先保存ADD32 flags，后BSR RCX,R15及CH/RCX scratch都不能改该快照。最终MOV ECX,[R10]全覆盖RCX，再按XOR/DEC/XOR0x1bdb5f16/ROL3/NOT的独立纯decoder分发。实际两操作数、32位sum与CF/PF/AF/ZF/SF/OF来源、目的覆盖和当前JA几何见[ADD参考](reference/index.html#entry=logic-add)，不套用64位算术或猜测未定义scratch。

自然attach路径在此计算0xf08fc72f+0，仍得0xf08fc72f，4B写S−1612、flags8B写S−1620；随后flags运往F+64，再由已审cursor-push将S−1612地址压入保存区。后续还未取得完整的映像地址消费者，不能据此把该数值命名为.vmp0读取结果。

## R10 NAND32、部分寄存器与原始解码链

0x19896371原图97行/342B、taken路径63行/225B分别核对完整raw/location/signature/边。两次4B输入都是0x0f7038d0，NOT32(left)、NOT32(right)、OR32得0xf08fc72f；保存游标−1620→−1624，flags8B写new，结果4B写new+8，几何差168、JA taken。false arm虽存在原图中，其修复保持禁用。

结果在BSWAP R8W之前已写出。BSWAP16未定义目的不参与计算，并且不改flags；PUSHFQ保存OR32 flags，后RCR/INC不能改变该已保存字。最终MOV R8D完整覆盖scratch后，分发decoder依次执行XOR/NEG/DEC/NEG/NOT，每步mod2^32，其等价式为`~((word ^ key_low32)+1) mod2^32`。原DWORDRVA0x123fcb6b/file0xbf6b、字节bef2489d解出83805，后继0x198aaace、key0x162b70d42。完整证据见[logic-nand](reference/index.html#entry=logic-nand)。

## 原始flags、混合宽度与数据流边界

32位与64位的SF/CF/OF和覆盖范围分别核对，AF等未定义位保持未知，其余系统flags也不补零。BSWAP16目的或其他死scratch不选择任意代表值；证明的是具名写入/flags/分发不依赖其值。Capstone的隐式寄存器与eflags元数据不能独立代替架构语义；原checkpoints、live guards、retained_flags_spans及register_effect_adjustments完整放入[logic-flags](reference/index.html#entry=logic-flags)。

保存区写入只在地址严格证明为S相对且所需字节可得时提交。4B结果和8B flags不能扩大成16B或给未知邻字节补零。候选false修复、新外部地址或缺字节读取失败时停止；未提交候选不是最终memory。三条件即使部分数字state相同，也保留U/V条件、mode、完整memory、definitions和历史来源。

0x0f7038d0按RVA映射落入.vmp0虚拟区，但该节raw_size为0；一个像地址的DWORD目前仍需后续真实load-base相加与间接消费者证据，不能仅凭映射命名为某个初始化字段或宣称取得映像内容。

## 开发接口、验证与复现

| 本项目接口 | 合同 | 边界 |
| --- | --- | --- |
| recognize_rsi_add / rsi_add_specs | RSI ADD64完整45条profile | 原decoder同链才复用add_dispatch |
| recognize_nand32 / nand_specs / nand32_dispatch | R10 NAND32，4B结果与8B flags | 整图与taken分别核对，false修复不启用 |
| recognize_store / store_specs / store_dispatch | RSI严格S相对QWORD写 | 先读指针和值再推进saved16，未知目的停止 |
| recognize_add32 / add32_specs / add32_dispatch | R10 ADD32及独立flags | 32位加法，原88行图仅选54行taken |
| recognize_following / recipe_specs | 新旧固定profile聚合 | 唯一精确匹配才接纳，旧规则保持冻结 |
| validate_loader_logic | 独立原字节/公式/事件与字节状态审核 | 数学环境与实机数据分开，最终哈希闭包必需 |

本批不重复上一阶段祖先重投影或原生尾部样例。独立验证原位字节、完整父证据、实际新形状、数学公式、宽度/flags、事件衔接、条件/别名保留和所有输出哈希闭包。数学环境不是实际游戏U/V取值，也不是U/V空间穷举；synthetic或损坏fixture与自然事件分别统计。各组顶层负例：`{"shape_negative_fixtures": 12, "schema_negative_fixtures": 4, "output_oracle_negative_fixtures": 9}`，结构化audit及其子组完整保留在validation和flags参考中。

48个自然数学环境尝试接受47个、因已知读前字节别名不相容拒绝1个，核验235个数学有序事件；49014项decoder公式边界检查独立计数。12项shape是真实recognizer拒绝，4项schema由独立schema检查拒绝，9项损坏输出仅由oracle拒绝，不能合并称为producer拒绝。三个人工stop控制另外执行，不计自然步骤：NAND32与ADD32均将new saved放到F+320，保持F的16字节对齐，JA相等false且未审修复停止；保存区写入删除目的指针字节后停止。三者均0事件，state/mode/memory/definitions与精确fixture初始值保持一致，没有将候选修复写入终态。

完整人工控制文件：

- [synthetic-logic_r10_nand32_v1-equal.json](../../artifacts/game-research/core-loader-logic-stop-fixtures/cases/synthetic-logic_r10_nand32_v1-equal.json)
- [synthetic-logic_r10_add32_v1-equal.json](../../artifacts/game-research/core-loader-logic-stop-fixtures/cases/synthetic-logic_r10_add32_v1-equal.json)
- [synthetic-saved-write-no-pointer.json](../../artifacts/game-research/core-loader-logic-stop-fixtures/cases/synthetic-saved-write-no-pointer.json)

最终validator SHA256 `e441d5324bad5518b05eebb90af2a2d5eda53c827f8bea66a0de79981dae446e`，validation SHA256 `12b84a1ca700b23f40235e5904368b89624a5a2d7f28424573b4f3f9e9b9d4fc`，输出闭包39份。

```json
{
  "passed": true,
  "validator_sha256": "e441d5324bad5518b05eebb90af2a2d5eda53c827f8bea66a0de79981dae446e",
  "schema": 2,
  "natural_ordinary_steps": 15,
  "natural_handoffs": 0,
  "natural_ordered_events": 15,
  "distinct_native_addresses": 673,
  "relative_edges": 84,
  "live_register_spans": 93,
  "retained_flags_spans": 8,
  "metadata_adjustments": 2,
  "base_sample_attempts": 48,
  "accepted_mathematical_samples": 47,
  "add64_flags_checks": 31,
  "shadow_value_reads": 282,
  "shadow_store_checks": 533,
  "all_unwritten_byte_complement_checks": 235,
  "ordinary_sample_step_checks": 235,
  "ordered_event_sample_checks": 235,
  "proved_saved_QWORD_write_checks": 31,
  "geometry_JA_checks": 110,
  "alias_incompatible_samples_rejected": 1,
  "nand32_flags_checks": 16,
  "DWORD_result_QWORD_flags_and_neighbors_checks": 32,
  "add32_flags_checks": 16,
  "cursor_address_push_checks": 16,
  "formula_boundary_cases": 49014,
  "limits": "Three unchanged natural conditional continuations; seven older boundaries hash-carried only. No replay, native execution, live values, gameplay window or performance claim."
}
```

新项目源文件：

- [loader_logic_add32_model.py](../../tools/game-research/loader_logic_add32_model.py)
- [loader_logic_model.py](../../tools/game-research/loader_logic_model.py)
- [loader_logic_nand_model.py](../../tools/game-research/loader_logic_nand_model.py)
- [loader_logic_probe.py](../../tools/game-research/loader_logic_probe.py)
- [loader_logic_rsi_model.py](../../tools/game-research/loader_logic_rsi_model.py)
- [loader_logic_store_model.py](../../tools/game-research/loader_logic_store_model.py)

集中复现为`loader_logic_probe.py`→`validate_loader_logic.py`→`build_loader_logic_reference.py --validator-sha256 <明确冻结SHA> --validation-sha256 <明确冻结SHA>`。builder只读取已通过且完整闭包匹配的产物，不执行验证器或原生代码。[最终summary](../../artifacts/game-research/core-loader-logic/summary.json)、[validation](../../artifacts/game-research/core-loader-logic/validation.json)、[完整父域/边界](../../artifacts/game-research/core-loader-logic/partition.json)及六条参考保留完整链接；页面验收由单独实现记录记录，本文不把生成文件当作界面验收。

## 后继与实际游戏目标

当前最终未提交候选的完整原图、精确拒绝原因与三条件状态见[logic-next](reference/index.html#entry=logic-next)。本批仍研究标准DLL加载/x64 ABI条件下的初始化与通知链，尚未关联到出刀、闪避、振刀的执行函数。原.text/.vmp0等无raw内容、完整映像与metadata、方法注册、准确有效/取消/无敌窗口都未恢复；没有服务器源码、实际游戏FPS或触发延迟收益证据。
