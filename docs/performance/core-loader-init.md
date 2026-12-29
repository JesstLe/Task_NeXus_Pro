# 初始化地址表达式、保存区DWORD读取与字面量来源审计

第四十阶段，2026-10-24。最终三个活动条件提交35普通具名步骤、0次固定源交接，共35有序事件，没有新的外部读取。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`；原目录只读，没有DLL/游戏/服务端执行或进程内存访问。

## 自然范围与最终终态

三个父域继续保留完整U/V条件、读取前字节别名、memory及symbol definitions，没有新refinement或分区。7个旧callback/native/return边界只沿用已验证文件与哈希，不新增原生尾部审核。历史来源审计、人工控制和自然事件分别记账。

| 完整自然case | 普通步骤 | 固定handoff | 总events | 入口→终态mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-init/cases/dll-0-unonzero-vne1.json) | 8 | 0 | 8 | rsi_reverse → rsi_reverse | 0x19875f3b | 0x18e59468 | 0x178b220b | 48 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-init/cases/dll-0-uzero.json) | 8 | 0 | 8 | rsi_reverse → rsi_reverse | 0x19875f3b | 0x18e59468 | 0x178b220b | 48 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-init/cases/dll-1.json) | 19 | 0 | 19 | r10_forward → r10_forward | 0x197f31f3 | 0x123fcbea | 0x162bb54d7 | -1632 / -2112 |

四个新原位形状整图共248条记录，selected共175条；整图包含未启用的false arm，不是方法数量。1553个原地址是本批所有已达/终态图的并集，口径另列。以下接口和recipe都是本项目命名，不冒充游戏函数名；原汇编保留RVA、file offset和bytes，项目Python源码另列。

| 新recipe | 整图记录 | selected记录 | value字节 | saved变化字节 |
| --- | --- | --- | --- | --- |
| init_rsi_add64_v1 | 42 | 42 | 8 | 0 |
| init_r10_saved_read32_v1 | 40 | 40 | 4 | 4 |
| init_rsi_saved_cursor_push_v1 | 78 | 39 | 8 | -8 |
| init_r10_nand32_v1 | 88 | 54 | 4 | -4 |

## 原DWORD来源独立审计仅截至Phase39

新增纯只读`audit_origin(raw, pe)`核对Phase36–39四份固定validation/validator指纹与全部相关输出/helper/dependency，独立旧validator数学公式核对原流解码，不调用producer decoder验证自己。[完整origin-audit.json](../../artifacts/game-research/core-loader-init/origin-audit.json)保留11条来源/直接消费者、891条原位指令记录、19个原流读取记录及完整证据文件闭包；这些历史记录不计本批自然步骤或新地址。

0x0f7038d0首次在Phase36 step84由原RVA0x123fcb3e/file0xbf3e的`ec92d511`以DWORD解码产生，4B写S−1612，同时低32位XOR更新滚动key；它并非从.vmp0读取的内容。step85把4B值存F+0，step87另写DWORD0到F+4，后续两次frame-DWORD复制供NAND32和ADD32。到Phase39，NAND32(v,v)得到0xf08fc72f，再ADD32加0，最后把保存区地址S−1612压栈，仍没有v+B或以v访问映像的证据。完整旧链和原始handler见[init-origin](reference/index.html#entry=init-origin)。

origin审计中的“截至Phase39未与B相加”不扩大为所有后续模块的全局结论；本阶段新数据效果单独核验，见后两节。将v仅按RVA映射落在无raw的.vmp0，仍不能证明实际映像访问。

## RSI ADD64证明了加载后地址表达式，随后只S内运输

新0x197e8af8完整42条/142B按实际操作数Δ与QWORD字面0x18f6de625相加，结果可严格改写为`B+0x0f6de625`，其中`B=0x180000000+DIR64_load_delta`。这与R10的0x0f7038d0是不同数值和不同来源。地址表达式在标准加载、正常完成、flat64/不回绕等既有条件下成立，不是取得了实机B数值。

两RSI路径均把结果存S+64、flags存S+56，然后step2将8B地址表达式运输到F+192=S−256；没有将它提交为间接映像读写。原ADD→结果MOV→PUSHFQ之间无flags破坏。后MOVSX RDX,SP没有采集宿主SP；16位SHLD编码0x34的masked count20大于16，未定义目的只属于死scratch，最终MOV EDX完全覆盖，再进入已审原DWORD decoder。key高32位在PUSH/低DWORD XOR/POP中保持。完整原图、guards和数据项见[init-rsi](reference/index.html#entry=init-rsi)与[init-pointer](reference/index.html#entry=init-pointer)。

新0x1983c55c cursor整图78条、taken39条，把旧S+64地址写S+56，saved64→56，JA几何差184B。它取的是游标地址，不是S+64中的值。false arm的39条没有启用或提交修复；保存后的R8 scratch和SP/旋转/BTS不改变栈上key，POP完整恢复。

## R10 SS DWORD读取与NAND32恢复原字面量

新0x198a6116固定40条/133B先从S−1620取完整8B指针S−1612，再以原`36 8b 29`即SS:[RCX]只读4B 0xf08fc72f。saved推进4到S−1616，仅写4B；旧指针低4字节与目的高邻居保持各自真实范围，不能将EBP零扩展误写为8B。RCX的XADD/ADC/SAL都发生在唯一间接读取之后，结果和flags没有新的内存/控制消费者，最终MOV ECX全覆盖后才解码。未知指针或缺失4B源字节必须停止。

新0x1986d61f NAND32原图88条、taken54条，两个输入0xf08fc72f经NOT/OR恢复0x0f7038d0。saved−1616→−1620，8B flags写new、4B结果写new+8=S−1612，JA差172B；本次SF=0，与前阶段0xf08fc72f的SF=1不同。CF/OF=0、ZF=0、PF=0、AF未定义，完整系统flags仍未知。原MOVZX等不破坏OR flags直至PUSHFQ；之后的scratch和key暂存按完整guard单独核对，false arm未启用。

随后自然step3把恢复出的DWORD写回F+0，step5把DWORD0写F+4，仍是S内保存。之后路径运输旧ADD32 flags、执行NAND64/NOR64与0xfffffffffffff7ea掩码，最后经S−1624指针取8B逻辑结果；它消费的是flags表达式，并非把恢复出的DWORD加B或读取.vmp0。全部19步、两种宽度、原位proof与精确后继见[init-read32](reference/index.html#entry=init-read32)。

## 人工控制与自然数学环境分别验收

自然48个数学环境尝试接受47、因读前已知字节别名不相容拒绝1，共552个数学事件；82089项decoder公式检查另列。这不是实际U/V取值或其空间穷举。12个shape负例是真实recognizer拒绝，4个schema负例由独立schema检查拒绝，9个损坏输出只由oracle拒绝，不混称producer拒绝。

三read控制包括一个人工单事件成功，以及缺指针、缺源字节两次0事件失败。两geometry控制分别令新RSI cursor和R10 NAND32的new saved恰等于F+320，F保持16字节对齐，JA false、未审修复停止且0提交。五个控制并非全都失败，也不计自然35步；四次失败的state/mode/memory/definitions完全保留。成功样例另以16个数学环境检查1步与完整状态，不加入自然552数学事件。

完整人工case（summary与原handler链接亦在六条sources中）：

- [synthetic-read32-one-event.json](../../artifacts/game-research/core-loader-init-read-fixtures/cases/synthetic-read32-one-event.json)
- [synthetic-read32-missing-pointer.json](../../artifacts/game-research/core-loader-init-read-fixtures/cases/synthetic-read32-missing-pointer.json)
- [synthetic-read32-missing-value.json](../../artifacts/game-research/core-loader-init-read-fixtures/cases/synthetic-read32-missing-value.json)
- [synthetic-init_rsi_saved_cursor_push_v1-equal.json](../../artifacts/game-research/core-loader-init-geometry-fixtures/cases/synthetic-init_rsi_saved_cursor_push_v1-equal.json)
- [synthetic-init_r10_nand32_v1-equal.json](../../artifacts/game-research/core-loader-init-geometry-fixtures/cases/synthetic-init_r10_nand32_v1-equal.json)

## 开发接口和复现

| 本项目接口 | 作用 | 边界 |
| --- | --- | --- |
| recognize_rsi_add / rsi_add_specs | 新42条RSI ADD64 | 完整profile/原flags区间，SP/超宽SHLD死值不求值 |
| recognize_read / read_specs / read_dispatch | 新40条SS保存区DWORD读取 | 完整8B S指针与全部4B源字节必需 |
| recognize_rsi_cursor / cursor_specs | 新78条图的39条taken路径 | 只压旧游标地址，false修复禁用 |
| recognize_nand32 / nand_specs | 新88条图的54条taken路径 | 4B结果与8B flags分开，真实JA才提交 |
| audit_origin(raw, pe) | 固定Phase36–39来源链审核 | 历史11记录、原流/数学/字节/哈希分开，非新自然执行 |
| validate_loader_init | 自然事件、公式、闭包及独立controls | 来源JSON、synthetic和自然分账 |

新项目源码：

- [loader_init_cursor_model.py](../../tools/game-research/loader_init_cursor_model.py)
- [loader_init_model.py](../../tools/game-research/loader_init_model.py)
- [loader_init_nand_model.py](../../tools/game-research/loader_init_nand_model.py)
- [loader_init_origin_audit.py](../../tools/game-research/loader_init_origin_audit.py)
- [loader_init_probe.py](../../tools/game-research/loader_init_probe.py)
- [loader_init_read_model.py](../../tools/game-research/loader_init_read_model.py)
- [loader_init_rsi_model.py](../../tools/game-research/loader_init_rsi_model.py)

最终validator SHA256 `6a7c03e72ef49f0b5dc4747739d9a007f04f9ad007ad3dae4cf89c1c58b6af31`，validation SHA256 `6d4a8c2aaf9f984ccc0c4257531a7e34728ebe8ad9070227543a23d47aa059c5`；444份输出纳入闭包。完整标量如下，结构化audit见[validation](../../artifacts/game-research/core-loader-init/validation.json)：

```json
{
  "passed": true,
  "validator_sha256": "6a7c03e72ef49f0b5dc4747739d9a007f04f9ad007ad3dae4cf89c1c58b6af31",
  "schema": 2,
  "natural_ordinary_steps": 35,
  "natural_handoffs": 0,
  "natural_ordered_events": 35,
  "distinct_native_addresses": 1553,
  "relative_edges": 198,
  "live_register_spans": 250,
  "retained_flags_spans": 17,
  "metadata_adjustments": 4,
  "base_sample_attempts": 48,
  "accepted_mathematical_samples": 47,
  "add64_flags_checks": 31,
  "shadow_value_reads": 553,
  "shadow_store_checks": 1199,
  "all_unwritten_byte_complement_checks": 552,
  "ordinary_sample_step_checks": 552,
  "ordered_event_sample_checks": 552,
  "geometry_JA_checks": 252,
  "cursor_address_push_checks": 47,
  "alias_incompatible_samples_rejected": 1,
  "proved_S_relative_4B_read_checks": 16,
  "nand32_flags_checks": 16,
  "DWORD_result_QWORD_flags_and_neighbors_checks": 16,
  "nand64_flags_checks": 32,
  "nor64_flags_checks": 16,
  "proved_S_relative_8B_read_checks": 16,
  "formula_boundary_cases": 82089,
  "limits": "Three unchanged natural conditions and seven hash-carried boundaries. Historical origin proof, synthetic controls and natural data effects are separate; no native execution or recovered combat/timing claim."
}
```

复现顺序为`loader_init_probe.py`→`validate_loader_init.py`→`build_loader_init_reference.py --validator-sha256 <明确冻结SHA> --validation-sha256 <明确冻结SHA>`。builder只读取既有passed证据，原始汇编、完整proof、项目源码与相关case均可追溯；生成报告不等于页面交互验收。

## 后继与剩余目标

两RSI自然终态停0x19875f3b，R10停0x197f31f3；完整状态/条件/拒绝原因与未提交原图见[init-next](reference/index.html#entry=init-next)。即使两RSI数值state相同，完整U条件、memory和definitions继续分别保存。本批仍属于DLL初始化与通知链，完整映像/metadata、方法注册、出刀/闪避/振刀执行函数、准确窗口及实机FPS/触发速度收益尚未恢复或验证。
