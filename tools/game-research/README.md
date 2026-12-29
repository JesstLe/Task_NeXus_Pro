# 永劫无间离线研究工具

入口文档：`docs/performance/reference/index.html`；阶段目标：`docs/performance/research-goal.md`。输入为用户指定的本机安装文件，所有派生输出写入工作区，不执行游戏 DLL 或改写安装目录。

## 脚本与产物

当前第三十九阶段与输入消费线索合并验收：51份256条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-24T08-26-40-745Z/report.json)通过，五条1440/390px共10张截图已逐张查看。新增`loader_logic_*`、`validate_loader_logic.py`和`build_loader_logic_reference.py`，四固定原形接出15自然事件、235数学事件及49014公式；见[实现记录](../../docs/performance/core-loader-logic-progress.md)。

新增`input_consumer_leads_probe.py`、`input_consumer_native_probe.py`和`build_input_consumer_reference.py`，三配置PPtr/脚本/精确资源键与event28→Action→ID-only Logic链独立复读；57checks、888既有输入及5项原生输入指纹闭包通过。三PE六键双编码36组合为0命中，未启动xref。源指纹855项重核一致，402完整bundle/6164块与软件ZIP保持原快照；研究脚本、冻结报告及未恢复项见[输入消费调查](../../docs/performance/input-consumer-leads.md)。这些结果不是游戏执行、完整方法映射或准确窗口证明。

第三十八阶段新增`loader_stream_model.py`、`loader_stream_switch_model.py`、`loader_stream_rsi_model.py`、`loader_stream_dword_model.py`、`loader_stream_engine.py`、`loader_stream_probe.py`、`loader_stream_control_audit.py`、`validate_loader_stream.py`及`build_loader_stream_reference.py`。schema2以events连接普通steps与source_handoffs，五个原位固定profile内联换流，不扩为通用CPU解释器。自然34普通+1换流=35事件；验证祖先重投影93+2=95单列。见[报告](../../docs/performance/core-loader-streams.md)。

```powershell
python -X utf8 tools/game-research/loader_stream_probe.py
python -X utf8 tools/game-research/validate_loader_stream.py
python -X utf8 tools/game-research/build_loader_stream_reference.py
```

natural48基环境接受47/拒绝1、529数学事件；replay16接受15/拒绝1、1425数学事件，81900公式通过。6schema及10shape负例；五路人工prepare正控、121组件真实拒绝、30独立oracle输出损坏拒绝、300输入不变检查分账。实际max-events1与missingpointer0commit、0/2049非法上限均验；七旧边界按hash沿用。validator SHA `0b952da64a032497c4332b9853e849a34ab0e47701927e218b82a5061a62b2a7`。

第三十八阶段交付时49份247条、0断链，[最终页面9/9](../../artifacts/reference-verification/2026-10-24T07-47-34-991Z/report.json)通过，四条1440/390px共8张截图已逐张查看。855源指纹、402完整bundle/6164块及软件包保持快照，142头/目录另计。Phase38模型/registry/engine/probe/control audit/validator及自然/replay/bound产物冻结；[实现记录](../../docs/performance/core-loader-streams-progress.md)与[下一入口](../../docs/performance/core-loader-logic-progress.md)。后两个原位模型仅静态准备，不混为本批已提交效果；完整映像/metadata及玩法窗口继续缺失。

第三十七阶段新增`loader_callbacks_model.py`、`loader_callbacks_rsi_model.py`、`loader_callbacks_dword_model.py`、`loader_callbacks_return_model.py`、`loader_callbacks_engine.py`、`loader_callbacks_probe.py`、`validate_loader_callbacks.py`及`build_loader_callbacks_reference.py`。三状态66自然步骤（63/2/1）、两新非零U callback审计、1复用前缀及5旧边界分别计账。另两个人工几何fixture单列，见[报告](../../docs/performance/core-loader-callbacks.md)。

```powershell
python -X utf8 tools/game-research/loader_callbacks_probe.py
python -X utf8 tools/game-research/validate_loader_callbacks.py
python -X utf8 tools/game-research/build_loader_callbacks_reference.py
```

新engine将frame几何按实际4B预留，临界人工样例差2真/差0假分别验证1步/0步，不应用未审修复。80自然基环境接受77（活动47+callback30）、别名冲突拒绝3；人工32样例另计，993影子步骤、480POP值、49266公式及37拒绝样例（21形状+16callback）通过。validator SHA `9665c6072f9e9f24303cf9657709e078e1050d850286d4c7b8389cf2430c8dcb`。

第三十七阶段交付时48份241条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-24T07-04-40-076Z/report.json)通过，四条1440/390px共8张截图已逐张查看。855源指纹、402完整bundle/6164块及软件包保持快照，142头/目录另计。Phase37新模型/引擎/探针/validator及主/人工产物冻结；[实现记录](../../docs/performance/core-loader-callbacks-progress.md)和[后继研究](../../docs/performance/core-loader-streams-progress.md)。原caller RET地址、BOOL低32、完整映像/metadata与玩法窗口仍缺。

第三十六阶段新增`loader_exit_model.py`、`loader_exit_switch_model.py`、`loader_exit_rsi_model.py`、`loader_exit_bitlogic_model.py`、`loader_exit_refinement.py`、`loader_exit_return_model.py`、`loader_exit_engine.py`、`loader_exit_probe.py`、`validate_loader_exit.py`及`build_loader_exit_reference.py`。五续流268具名步骤，另1次RSI源前缀、3条40指令原生交接与2条旧返回分别记账，见[报告](../../docs/performance/core-loader-exit.md)。

```powershell
python -X utf8 tools/game-research/loader_exit_probe.py
python -X utf8 tools/game-research/validate_loader_exit.py
python -X utf8 tools/game-research/build_loader_exit_reference.py
```

逐通知只收窄NOR32反ZF的5节点/3单元，实际消费B/A/A。新RSI倒源/RDI保存/R8key/R11目标及4类效果、新SP/BSF NAND合同均原位核验。113数学环境接受（活动77+原生36）、15别名冲突拒绝；4135影子步骤、576POP值、114912公式及50拒绝样例（形状34+原生16）通过。validator SHA `0812c79067b19735fa76a42c6bed9d8414ce23362f893d2a4c95e9107914ecd1`。

第三十六阶段交付时47份235条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-24T06-45-58-703Z/report.json)通过，四条1440/390px共8张截图已逐张查看。855源指纹、402完整bundle/6164块及软件包不变，142头/目录另计。Phase36新模型/引擎/探针/validator与core-loader-exit证据冻结。新原生目标B+RVA0x96a854已证明且完整尾部已审，但目标无raw，不等于目标体/玩法代码恢复；[实现记录](../../docs/performance/core-loader-exit-progress.md)和[后继研究](../../docs/performance/core-loader-callbacks-progress.md)。

第三十五阶段新增`loader_handoff_model.py`、`loader_handoff_switch_model.py`、`loader_handoff_access_model.py`、`loader_handoff_classic_model.py`、`loader_handoff_probe.py`、`validate_loader_handoff.py`及`build_loader_handoff_reference.py`。复用冻结Phase34引擎，8活动状态726具名步骤（R10正66×3、RDI倒164×3、经典倒31、attach5），另6固定源前缀及2沿用返回单列。见[报告](../../docs/performance/core-loader-handoff.md)。

```powershell
python -X utf8 tools/game-research/loader_handoff_probe.py
python -X utf8 tools/game-research/validate_loader_handoff.py
python -X utf8 tools/game-research/build_loader_handoff_reference.py
```

无新predicate收窄，原V分区/flags/定义/读前别名完整继承。新SS读取仅接受39指令原位BSWAP/XADD死值区间，cursor仅存旧游标地址。113数学样例接受/15别名冲突拒绝、10332影子步骤、115416公式及36拒绝样例通过；自然JA均taken，无新增false修复。validator SHA `c59d69ee69956ae30ed9ea5392536f7ea666f1d66663429acb7c730ff0018ba3`。

第三十五阶段交付时46份229条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-24T06-27-37-136Z/report.json)通过，四条1440/390px共8张截图已逐张查看。855源指纹、402完整bundle/6164块及软件包不变，142头/目录另计。Phase35新模型/探针/validator与core-loader-handoff证据冻结。该批新恢复尾仍为候选、未提交完整tail；见[阶段记录](../../docs/performance/core-loader-handoff-progress.md)与[后继研究](../../docs/performance/core-loader-exit-progress.md)。

第三十四阶段新增`loader_resume_model.py`、`loader_resume_read_model.py`、`loader_resume_classic_model.py`、`loader_resume_switch_model.py`、`loader_resume_refinement.py`、`loader_resume_engine.py`、`loader_resume_probe.py`、`validate_loader_resume.py`及`build_loader_resume_reference.py`。八活动状态405具名步骤（reverse44×6、通知0倒读32、attach109），7次固定源前缀及2条沿用返回单列；见[报告](../../docs/performance/core-loader-resume.md)。

```powershell
python -X utf8 tools/game-research/loader_resume_probe.py
python -X utf8 tools/game-research/validate_loader_resume.py
python -X utf8 tools/game-research/build_loader_resume_reference.py
```

V==1/V!=1只替换精确反ZF节点，完整定义/flags/读前别名保留。128数学环境接受113、拒绝15个已知别名冲突；5350原指令地址、5820影子步骤、114786公式及38拒绝样例通过。本批样本非穷举，仅出现0/4已知别名字节，自然JA均taken，没有新增false修复。validator SHA `55fb7e14dedf9b487dec84748d59d0a57c2ce44d3d64974d3cfd0261d94d6f03`。

第三十四阶段交付时45份224条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-24T06-16-25-470Z/report.json)通过，四条1440/390px共8张截图已逐张查看。855源指纹重核一致，402完整bundle/6164块及软件包保持快照，142份头/目录另计。Phase34模型/引擎/探针/validator及core-loader-resume证据冻结；见[实现记录](../../docs/performance/core-loader-resume-progress.md)和[后继工作](../../docs/performance/core-loader-handoff-progress.md)。完整玩法代码与准确窗口仍缺。

第三十三阶段新增`loader_masks_model.py`、`loader_mask_boundary_model.py`、`loader_mask_word_model.py`、`loader_masks_refinement.py`、`loader_masks_source_model.py`、`loader_masks_return_model.py`、`loader_masks_engine.py`、`loader_masks_probe.py`、`validate_loader_masks.py`及`build_loader_masks_reference.py`。从七个冻结终态推进560自然步（attach152、reverse56×3、RDI74+83×2），另3个人工key-repair单步和2个38指令return边界单独记账。见[报告](../../docs/performance/core-loader-masks.md)。

```powershell
python -X utf8 tools/game-research/loader_masks_probe.py
python -X utf8 tools/game-research/validate_loader_masks.py
python -X utf8 tools/game-research/build_loader_masks_reference.py
```

仅对3个RDI状态各3处明确反ZF节点收窄，原完整flags/定义/U/V别名保留。通知掩码实际选择原DWORD源；reverse取得V!=1并完成数据层选择；R10精确QWORD写只落S相对地址。key-repair复制前后槽用途及未知源擦除另测，返回尾部只证明槽位置与恢复值，调用者地址未知。6852原指令地址、8960自然步骤核验、65956公式及78拒绝样例（69形状+9返回）通过。validator SHA `8d31ba90288d617ce35f44a6d90d063b7f46031b2e29db59d1ec6ae12657f5fb`。

第三十三阶段交付时44份218条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-23T09-26-05-879Z/report.json)，四条1440/390px共8张截图已逐张查看。855源指纹、402完整bundle/6164块及软件ZIP不变；142份头/目录另计。Phase33模型/引擎/探针/validator及core-loader-masks、fixtures产物冻结；详见[实现记录](../../docs/performance/core-loader-masks-progress.md)。玩法方法和准确窗口仍缺。

第三十二阶段新增`loader_bits_model.py`、`loader_bitlogic_model.py`、`loader_bits_access_model.py`、`loader_word_model.py`、`loader_bits_probe.py`、`validate_loader_bits.py`及`build_loader_bits_reference.py`。复用冻结Phase31引擎，从七个终态继续119步：attach11、非零U各9、零U各27。六种新形状覆盖NOR/NAND、SS QWORD读取、WORD常量和BYTE计数SHR；严格保留低16/32位key、2B/8B写入及1B计数，见[报告](../../docs/performance/core-loader-bits.md)。

```powershell
python -X utf8 tools/game-research/loader_bits_probe.py
python -X utf8 tools/game-research/validate_loader_bits.py
python -X utf8 tools/game-research/build_loader_bits_reference.py
```

基址B→~B→B写F+80；非零U的ADD32/NAND32 flags互补合成写F+184；零U的反ZF转为全位掩码并形成两个常量选择片段，尚未合并/切换新源。2674原指令地址、1904数学步骤、65956公式检查及65拒绝样例通过。四项未定义scratch负例确认实际执行，validator SHA `371656b9019b21fbb46b69e679f1d1b5e06cc3c6ff6babdd6d7c4c06400dde37`。

第三十二阶段交付时43份211条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-23T08-51-40-258Z/report.json)，3条1440/390px共6张截图已逐张查看。855源指纹、402完整解码bundle/6164块及软件ZIP不变；142份头/目录定位另计。Phase32模型/探针/validator及core-loader-bits产物冻结，后续新模块继续；终态见[实现记录](../../docs/performance/core-loader-bits-progress.md)。游戏玩法及准确窗口仍缺。

第三十一阶段新增`loader_consumers_model.py`、`loader_boundary_model.py`、`loader_consumers_engine.py`、`loader_consumers_probe.py`、`validate_loader_consumers.py`和`build_loader_consumers_reference.py`。从Phase30七个冻结终态推进85步（attach7、非零U各7、零U各19）；新增R10 saved DWORD read/transport、reverse NOR64双尾、RDI DWORD transport/NOR64 push-ret，沿用旧命名效果但保留完整依赖指纹。见[报告](../../docs/performance/core-loader-consumers.md)。

```powershell
python -X utf8 tools/game-research/loader_consumers_probe.py
python -X utf8 tools/game-research/validate_loader_consumers.py
python -X utf8 tools/game-research/build_loader_consumers_reference.py
```

S+88低DWORD零有旧写入与无覆盖证明；两个4B传送分别保留邻接字节。零U路径组合`(旧ADD32 flags &0x815) | (NOR32 flags &~0x815)`并写F+88，未证明POPFQ或玩法用途。独立复核发现旧review_layout会接受块内额外immediate JMP，已在本阶段统一入口拒绝J/loop/return；不改冻结旧文件。2119原指令、1360数学步骤、6234公式边界及53拒绝样例通过，validator SHA `e079731b333b56a9cd7579ac22ca43df5215884742cd3e4ab598ce722852c6ec`。

第三十一阶段交付时42份206条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-23T08-26-51-187Z/report.json)，3条1440/390px共6张截图已逐张查看。855源指纹、402完整解码bundle/6164块和软件ZIP不变；142份头/目录定位另计。Phase31模型/引擎/探针/validator与core-loader-consumers产物冻结；新终态和下一路径详见[实现记录](../../docs/performance/core-loader-consumers-progress.md)，完整玩法和准确窗口仍缺。

第三十阶段新增`loader_follow_model.py`、`loader_follow_engine.py`、`loader_follow_probe.py`、`validate_loader_follow.py`、`build_loader_follow_reference.py`。冻结Phase28/29后，从7个标准加载条件状态推进100步：process attach 85步，其他三通知在U!=0下各3步、U==0下各2步。新增R10游标压栈、reverse DWORD传送、RDI NOR32及既有48指令source-reset逐次核验；保留4B读写宽度、U/V读前字节别名、32位flags定义与加载假设。见[报告](../../docs/performance/core-loader-follow.md)。

```powershell
python -X utf8 tools/game-research/loader_follow_probe.py
python -X utf8 tools/game-research/validate_loader_follow.py
python -X utf8 tools/game-research/build_loader_follow_reference.py
```

每case默认256步，在三种新候选形状处自然停止。2442原指令、308边、356活跃范围、26 flags、1600条件步骤、3312存储、3132公式边界和19拒绝fixture通过；另有227条原指令独立只读复核。当前续流没有false复制实例、没有新增外部读取变量；不能将这些条件投影称为真实加载或玩法执行。

第三十阶段交付时41份201条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-23T06-51-41-028Z/report.json)，三个新条目的1440/390px共6张截图已逐张查看。855源指纹、402完整解码bundle/6164块及软件ZIP不变，另142份头/目录定位单独记账。Phase30模型/引擎/探针/validator及core-loader-follow产物冻结，状态见[实现记录](../../docs/performance/core-loader-follow-progress.md)。完整玩法与精确窗口仍缺。

第二十九阶段新增`entry_role_model.py`、`entry_role_probe.py`、`validate_entry_role.py`、`build_entry_role_reference.py`，先查入口身份与调用上下文，不提交新handler。61条原指令、17 push与S=entry_RSP−152核验；标准Windows DLL加载/x64 ABI条件下X=fdwReason、RCX=加载基址、R8=未知lpvReserved、S mod16=0。原48通用状态冻结，7个附加条件状态只准备、0步后继。112环境中71680字节/1808定义/8128表达式等价通过，读前S别名保留；主DLL导出503槽/502非零/1零槽及原TLS复读，1777是六PE合计。见[报告](../../docs/performance/core-entry-role.md)。

```powershell
python -X utf8 tools/game-research/entry_role_probe.py
python -X utf8 tools/game-research/validate_entry_role.py
python -X utf8 tools/game-research/build_entry_role_reference.py
```

此模型增加明确加载假设，不证明实际启动器采用标准调用、不把RDX高位置0、不取得U/V、不恢复玩法方法。后继须选择这7项或明确回到旧广义条件，不把全部16对齐称实际加载路径。

第二十九阶段交付时40份196条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-23T06-33-56-523Z/report.json)，参数/S对齐/7状态三条的1440/390px截图已人工查看。855源指纹重核一致，402显式bundle及软件ZIP不变。Phase29模型/探针/validator与core-entry-role产物冻结，后续使用新模块，保持父证据可复核；完整玩法与精确窗口仍缺。

第二十八阶段新增`add32_model.py`、`add32_engine.py`、`add32_probe.py`、`validate_add32.py`、`build_add32_reference.py`。Phase27冻结不改；48条件共544后继实例（R10各24/非零reverse各6/零RDI各4），另16源重设。新ADD32保留result/operand/bits=32定义；非零路~V+1→−V→NAND32得到V−1，保存ZF等价V==1，未证明下一高层分支/玩法消费者。

```powershell
python -X utf8 tools/game-research/add32_probe.py
python -X utf8 tools/game-research/validate_add32.py
python -X utf8 tools/game-research/build_add32_reference.py
```

每case默认256步、允许1..2048，在新游标/DWORD运输/NOR32处自然停止。1521原指令、8704步骤、18432存储、256继承别名/V等值状态、32/16结构证明、85新公式边界、9算术边界和51拒绝fixture通过，见[报告](../../docs/performance/core-add32.md)。后续须保留conditional_dword_read及logical_flags32/addition_flags32，不能把位宽和读取前字节约束丢掉。

第二十八阶段交付时39份191条、0断链，[该批页面9/9](../../artifacts/reference-verification/2026-10-23T06-05-48-696Z/report.json)，3条1440/390px截图已查看。855源指纹重核一致，402显式bundle与软件ZIP不变。Phase28模型/引擎/探针/validator及core-add32产物冻结；完整Reader/方法注册/玩法窗口仍缺，真实游戏暂缓。

第二十七阶段新增`dword_read_model.py`、`dword_read_engine.py`、`dword_read_probe.py`、`validate_dword_read.py`、`build_dword_read_reference.py`。Phase26冻结不改；48条件共624实例，R10各24步/非零reverse各5步/零RDI各10步。新DWORD常量/严格S读写/32位NAND分别审查；任意地址读U+0x118引入V32，读取前S字典对已知别名字节施加约束，不宣称获取真实值或读成功。

```powershell
python -X utf8 tools/game-research/dword_read_probe.py
python -X utf8 tools/game-research/validate_dword_read.py
python -X utf8 tools/game-research/build_dword_read_reference.py
```

每case默认256步、允许1..2048，在新源切换/ADD32候选处自然停止。1894原指令、9984步骤、20736存储、256 V/消费者、512 NAND/ZF、0..4别名字节、480公式边界和64拒绝fixture通过，见[报告](../../docs/performance/core-dword-read.md)。后续须保留`conditional_dword_read`的读取前字典和`logical_flags32`位宽，不能用旧只处理64位flags的环境覆盖它们；新源条件ID也必须继续保留。

当前38份186条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T05-52-00-960Z/report.json)，3条1440/390px截图已查看。855源指纹重核一致，402显式bundle与软件ZIP不变。Phase27模型/引擎/探针/validator及core-dword-read产物冻结；完整Reader/方法注册/玩法窗口仍缺，真实游戏暂缓。

第二十六阶段新增`layout_chain_model.py`、`layout_chain_engine.py`、`layout_chain_probe.py`、`validate_layout_chain.py`、`build_layout_chain_reference.py`。Phase25冻结不改；48条件完整续流，32新切换，R10各6步/reverse非零各29步/RDI零各73步，共1728后继实例。4B常量和key低32位、无数据固定锚点decoder、R10 frame/ADD与ADD定义分别审查。

```powershell
python -X utf8 tools/game-research/layout_chain_probe.py
python -X utf8 tools/game-research/validate_layout_chain.py
python -X utf8 tools/game-research/build_layout_chain_reference.py
```

主续流每case256步、允许1..2048，在新形状处停止，未耗预算。R10 false36指令在当前48条件未触发，另16个人造F/字节字典case刻意单步，与主结果分开；保存目标RDI、256B复制、新F RET逐阶段记录。3255原指令、27648条件步骤、256合成复制/RET、7950公式边界和60拒绝fixture通过，详见[报告](../../docs/performance/core-layout-chain.md)。

当前37份180条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T05-29-21-689Z/report.json)，3条1440/390px截图已查看。855源指纹重核一致，402显式bundle与软件ZIP不变。Phase26模型/引擎/探针/validator及core-layout-chain、core-layout-chain-fixtures产物冻结；完整Reader/方法注册/玩法窗口仍缺，真实游戏暂缓。

第二十五阶段新增`source_fork_model.py`、`source_fork_probe.py`、`fork_recipe_engine.py`、`validate_source_forks.py`和`build_source_fork_reference.py`。冻结Phase24不改；16种B0加32种B1/U条件共48case。两个源切换完整46/52指令profile、DIR64抵消、3个原DWORD及新R10契约单独审查；只收窄P=uint64(U==0)节点，U和完整flags保留。新R10各20步/正向各44步，共1728后继实例。

```powershell
python -X utf8 tools/game-research/source_fork_probe.py
python -X utf8 tools/game-research/validate_source_forks.py
python -X utf8 tools/game-research/build_source_fork_reference.py
```

每case默认256步、允许1..2048，实际在新frame/两路新切换处自然停止。2464原指令、768切换、512收窄等价、585088初态字节、27648后继步骤、55808存储、7920公式边界、10精确收窄与29拒绝fixture通过，详见[报告](../../docs/performance/core-source-forks.md)。

当前36份174条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T05-10-44-649Z/report.json)；源切换/谓词/R10规则1440/390px截图已查看。855源指纹重核一致，402显式bundle及TN4.2 ZIP不变。Phase25模型/引擎/探针/validator与core-source-forks输出冻结；未恢复完整Reader/方法注册或玩法窗口，真实游戏暂缓。

第二十四阶段新增`mixed_width_model.py`、`named_recipe_engine.py`、`mixed_width_probe.py`、`validate_mixed_width.py`和`build_mixed_reference.py`。沿冻结Phase23继续32情况，RDI各91步/正向各59步；原WORD=6、低16位key、byte count、6B保存区调整、RDI 29指令false帧修复均按字节审查。U仍未知，已证P=uint64(U==0)通过mask选择两个源。

```powershell
python -X utf8 tools/game-research/mixed_width_probe.py
python -X utf8 tools/game-research/validate_mixed_width.py
python -X utf8 tools/game-research/build_mixed_reference.py
```

每case默认256步、允许1..2048，自然停于新源/寄存器切换边界，未耗预算。5175原指令、38400步骤、84480存储、768复制、97036公式边界（含65536 WORD输入）、74拒绝fixture及32终态结构等式通过；不代表游戏实测值或玩法时间窗口。详见[本阶段报告](../../docs/performance/core-mixed.md)。

当前35份169条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T04-55-23-786Z/report.json)，3个新条目的1440/390px截图已查看。855源指纹重核一致、402显式bundle和TN4.2 ZIP不变。Phase24 model/engine/probe/validator及core-mixed输出冻结，后续新模块继续；不能修改被哈希依赖的旧helper或重生成旧快照。

2026-10-23新增REA交叉检查：`rea_metadata_probe.mjs`直接调用固定上游提交的标准metadata组件，`rea-source-lock.json`冻结逐文件blob/SHA，`build_rea_reference.py`生成报告、3条API参考和5项Ghidra code种子。隔离npm6.7.0的CLI实际缺少IL2CPP命令，因此源码组件和发布包分别记录。5个标准版本正例及5个错误输入通过；两份游戏metadata均unrecognized-magic，前后SHA一致，游戏解码数仍0。Ghidra尚未配置/未执行导入，不增加玩法方法或窗口数。详见[REA接入报告](../../docs/performance/rea-assessment.md)。

```powershell
node tools/game-research/rea_metadata_probe.mjs
python -X utf8 tools/game-research/build_rea_reference.py
```

源文件缺失可加`--fetch-sources`下载固定提交文件，必须通过锁定SHA。上游代码和MIT许可只保存在ignored artifacts中；`external_source`在离线页面明确标为上游工具代码。REA接入时的layout_transport草稿已由后续第二十二阶段独立核验取代，详见[新布局续流报告](../../docs/performance/core-layouts.md)。

第二十二阶段新增`layout_transport_model.py`、`layout_transport_probe.py`、`layout_terminal_model.py`、`validate_layout_transports.py`和`build_layout_reference.py`。保留32条件，倒向各63步/正向各28步；末端47原指令切换至RDI源/R11 key/R8保存/R9分发，下一0x197b9389。正向原MOV需要的RVA0xf7038d0属于无raw的.vmp0，读取前停止，未猜为零。

```powershell
python -X utf8 tools/game-research/layout_transport_probe.py
python -X utf8 tools/game-research/validate_layout_transports.py
python -X utf8 tools/game-research/build_layout_reference.py
```

默认每case128步（允许1..1024），因实际角色/源值边界停止，未耗预算。2692原指令含下一候选、351边、427活跃区间、23flags、9处sign-extension元数据调整、23296步骤、23040读取、47872存储、8960 JA、256布局、31050公式边界和49拒绝fixture通过；整数/字节字典不是原生指令仿真，完整引导/Reader/玩法方法及窗口仍缺。

本阶段5条参考加入后33份159条、0断链、离线交互9/9通过，新布局/虚拟读取1440/390px截图已查看。855既有源指纹、402显式bundle解码计数和TN4.2软件ZIP不变；本模块工具和输出冻结，后续另建模块继续。

第二十三阶段新增`conditional_follow_model.py`、`conditional_follow_probe.py`、`validate_conditional_follow.py`和`build_follow_reference.py`。全部32情况保留，RDI布局各97步/正向各11步；未知.vmp0值仅用单次变量U表示正常完成时的结果，没有采集。实际NOR与S相对读取的数据链为U→~U→U，两次ZF条件不同，完整flags仍未知。

```powershell
python -X utf8 tools/game-research/conditional_follow_probe.py
python -X utf8 tools/game-research/validate_conditional_follow.py
python -X utf8 tools/game-research/build_follow_reference.py
```

默认每case128步，允许1..1024；实际停于下一新形状，非预算耗尽。3630原指令、523边、598活跃区间、48flags、27648步骤、25344读取、58624存储、10752 JA、256未知快照/符号关系/地址、15660新公式边界、40拒绝fixture及3快照隔离检查通过。详见[条件续流报告](../../docs/performance/core-follow.md)。U与旧X来源分开，合成值不是游戏实测数据，真实游戏仍暂缓。

5条参考加入后34份164条、0断链、离线交互9/9通过，未知快照/NOR消费者1440/390px截图已查看。855源指纹、402显式解码和TN4.2软件ZIP不变；本模块工具及产物冻结，后续新模块继续。

| 脚本 | 输入与作用 | 主要输出 |
| --- | --- | --- |
| `probe.py` | 指定安装目录；15 个定向配置、PE、metadata、Reflex 指令 | `artifacts/game-research/probe.json` |
| `action_probe.py` | 普通目录元数据和14文件内容；指定 AppRes 包记录与逐块 LZ4 校验 | `artifacts/game-research/combat/` |
| `structured_probe.py` | 五个普通根级 Unity 文件，或显式派生 CAB；保留完整/部分/失败状态 | `artifacts/game-research/combat-structured/` |
| `network_probe.py` | 已解 e50 包内5个命中/碰撞 TextAsset；保存 wire 编号，未知语义不命名 | `artifacts/game-research/network/` 与命中资源参考条目 |
| `danlu_probe.py` | 固定指纹的普通 Danlu 插件短函数静态反汇编，并与3份XLS载荷比对格式；不执行 DLL | `artifacts/game-research/combat/danlu-static.json` |
| `xls_probe.py` | 恢复3份目标的周期掩码、DDBL目录与行语法；冻结规则后校验2份同包对照 | `artifacts/game-research/xls-format/`、XLS参考条目与研究记录 |
| `native_input_probe.py` | 22个固定指纹的输入相关目标；保护模块仅PE表面，普通SDL模块做有界指令追踪 | `artifacts/game-research/native-input/`、原生输入参考条目 |
| `schema_probe.py` | 128份载荷、已有类型树及资源索引中寻找可核验字段定义；wire可解析不等于schema | `artifacts/game-research/schema/`、字段定义调查条目 |
| `audio_probe.py` / `build_audio_reference.py` | 4个完整声音配置、状态编号等值关系及普通AkSoundEngine局部函数 | `artifacts/game-research/audio/`、声音反馈参考条目 |
| `action_reference_probe.py` | 用已恢复动作行ID定向检查11个动作和5个命中归档；记录字段路径与歧义 | `artifacts/game-research/action-links/`、动作归档关联条目 |
| `battle_catalog_probe.py` | 同一CAB目录中点名10份表，扩展32位/64位/UTF16键并严格消费索引与行边界 | `artifacts/game-research/battle-catalog/`，新增137,005行容器索引 |
| `analyze_battle_catalog.py` | 117,665行生成表语法、动画ID连接、攻击命中名与碰撞名称连接；保留失败候选 | 同目录的analysis与全量正负连接记录 |
| `validate_battle_catalog.py` / `build_catalog_reference.py` | 集中边界/旧样本兼容/3真实clip对象字节核验；随后发布静态研究文档 | `validation.json`、battle-catalog.md与6条参考记录 |
| `collider_prefab_probe.py` | AppRes精确FX预制体路径、9个有界包、8,260个PlayerColliderCell与本地PPtr对象图 | `artifacts/game-research/collider-prefabs/` |
| `compare_collider_archive.py` / `collider_schema_probe.py` | 25,180个几何字段比较、局部变换推断、6份真实内嵌schema及381个次级路径候选 | 对应关系、反例、类型树和未解析范围 |
| `projectile_prefab_probe.py` / `analyze_projectile_evidence.py` | 381个显式投射物包、816个碰撞引用及全部4186个脚本对象；固定8641条归档对象集合闭合 | 新增schema、完整命名实例、Sweep引用、HitGroup/BlockParry定位范围 |
| `validate_projectile_evidence.py` / `build_projectile_reference.py` | 按模块集中核验源hash、类型树、独立几何对象和消费者定位后发布 | 5条开发参考与projectile-prefabs.md；不冒充运行时窗口 |
| `managed_reference_probe.py` | 补齐3个原先读取不足的v1托管引用对象，56条注册记录/58处引用 | 实际ShockEffectConfig/HitExtraVisualConfig/ChainAimConfig字段、schema与原字节 |
| `effect_key_probe.py` / `effect_archive_probe.py` | 2份明确DDBL容器、2378条效果归档、5条红光动作候选关联 | 20个实际键到路径；正负结果和未知字段保持分离 |
| `validate_managed_references.py` / `build_managed_reference.py` | 真实注册表原字节重建、独立Shock前缀、16项边界案例后发布 | managed-references.md与6条开发参考；没有恢复判定方法 |
| `parry_effect_probe.py` / `typetree_v1.py` | 7个效果键定位4包/5预制体，按真实ref_types补齐v1空注册表和子树 | 51个GameObject、131组件及9份schema；依赖库未改写 |
| `analyze_parry_effects.py` / `validate_parry_effects.py` / `build_parry_effect_reference.py` | 分开播放器/粒子/片段配置，实际架刀/拼刀备注；模块集中核验后发布 | parry-effects.md与5条参考；16端点/8绑定上下文，不推定判定窗口 |
| `global_event_probe.py` | 2041个全局事件、6120处扩展wire整数到3474个Action行；附按ID/原备注只读查询CLI | 全量events/edges/referenced-actions/role-corroboration及未知类型映射 |
| `validate_global_events.py` / `build_global_event_reference.py` | 原CAB切片、6120整数、3474行头/标签、6边界与3 CLI案例集中核验后发布 | global-events.md和5条开发参考；作者do:备注不当作已恢复if/then代码 |
| `state_set_probe.py` / `state_set_model.py` | 3份明确载荷的状态/动画、2327集合固定点和15词保存位图；按hash只读查询 | 683610条集合关系全量重建、20007行位图和输入配置连接 |
| `validate_state_sets.py` / `build_state_set_reference.py` | 57774状态、300105位图词、2个原输入对象、合成运算歧义与CLI核验后发布 | state-sets.md及5条参考；离线等价模型不是原生方法恢复 |
| `validate_collider_evidence.py` / `build_collider_reference.py` | 集中指纹/schema重现/几何对象独立核验，发布5条参考记录 | `validation.json`、collider-prefabs.md |
| `cab_directory_probe.py` | 为3个明确CAB目标扫描有界头/目录；142个元数据读取后停止，不解payload | `artifacts/game-research/cab-directories/`，不计为142份完整指纹 |
| `collider_animation_probe.py` / `animation_codec.py` | 660个实际SimpleAnimation对象、120个clip及streamed/dense/constant曲线；PPtr跨CAB完整闭合 | `artifacts/game-research/collider-animation/` |
| `validate_collider_animation.py` / `build_animation_reference.py` | 156项数据/边界/头部兼容核验；发布实际轨道和激活证据缺口 | `validation.json`、collider-animation.md、5条参考记录 |
| `build_chain_reference.py` | 已保存结构化证据 | 网络类型定位与研究路线 JSON |
| `finalize_evidence.py` | 本次源文件指纹清单、块审计和结构化清单 | 源文件复核报告与实际扫描范围条目 |
| `build_reference.mjs` | `reference/entries-*.json` | 无外部依赖的离线 HTML |
| `verify_reference.mjs` | 已生成 HTML | 独立 headless Edge 交互与截图报告 |

`python/` 是本地忽略的分析依赖目录，包括 UnityPy 1.25.2、lz4 4.4.5、pefile 2024.8.26 与 Capstone distribution 5.0.9。精确运行时和绑定差异见反汇编报告。原始载荷、完整转储与本地依赖不会进入便携软件包，参考库内有必要的证据摘录。

## 分阶段复现

以下 `python` 指可用 Python 3.12 环境。本机执行器是 `C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`。脚本会从相邻 `python/` 导入解析依赖。

```powershell
python tools/game-research/probe.py "D:\Games\yjwj\Naraka\program"
python tools/game-research/action_probe.py "D:\Games\yjwj\Naraka\program"
# 先看明确目标包的目录和解压总量
python tools/game-research/action_probe.py "D:\Games\yjwj\Naraka\program" --index-only --bundle e/5/e50ef81ba77ae51a --max-bundle-mib 256 --directory-only
# 确认本地资源后逐块导出，去掉 --directory-only
python tools/game-research/action_probe.py "D:\Games\yjwj\Naraka\program" --index-only --bundle e/5/e50ef81ba77ae51a --max-bundle-mib 256
python tools/game-research/structured_probe.py
# 对已解 CAB 补充结构解析；--extend 保留根级报告
python tools/game-research/structured_probe.py --extend --input "artifacts/game-research/combat/a89c86ec6df2a5d1/CAB-51bb9f485c2ef7121c1548b6fc4e670b"
python tools/game-research/network_probe.py
# 后续恢复模块复用已经提取的文件；不必每次重新解压
python -X utf8 tools/game-research/xls_probe.py --include-holdouts
python -X utf8 tools/game-research/native_input_probe.py "D:\Games\yjwj\Naraka\program" --write-docs
python -X utf8 tools/game-research/schema_probe.py
python -X utf8 tools/game-research/audio_probe.py
python -X utf8 tools/game-research/build_audio_reference.py
python -X utf8 tools/game-research/action_reference_probe.py
python -X utf8 tools/game-research/battle_catalog_probe.py --directory-only
python -X utf8 tools/game-research/battle_catalog_probe.py
python -X utf8 tools/game-research/analyze_battle_catalog.py
python -X utf8 tools/game-research/validate_battle_catalog.py
python -X utf8 tools/game-research/build_catalog_reference.py
python -X utf8 tools/game-research/collider_prefab_probe.py --decode --analyze
python -X utf8 tools/game-research/compare_collider_archive.py
python -X utf8 tools/game-research/collider_schema_probe.py
python -X utf8 tools/game-research/validate_collider_evidence.py
python -X utf8 tools/game-research/build_collider_reference.py
python tools/game-research/build_chain_reference.py
python tools/game-research/finalize_evidence.py
node tools/game-research/build_reference.mjs
node tools/game-research/verify_reference.mjs
```

结构解析示例要求相应包已经解出；不要对尚不存在的 CAB 调用。其他包路径、方法和依赖见动作研究报告与各条目的复现说明。按需跑相关阶段，不需要每次改文档都重新解包全部目标。

## 证据使用规则

- 目录枚举不等于内容解析；对象表和 MonoScript 类型名不等于方法体；wire 结构匹配不等于 schema 恢复。
- AppRes data 偏移、派生 CAB 偏移、PE 文件偏移和 RVA 属于不同地址域，不能互相代用。
- 缺失类型树、字节消费不足、未知固定宽度字段或未找到消费者时，原样保留未知，不补造单位、函数签名或判定窗口。
- 无 schema 的 varint 保留原始编码；符号性、ZigZag、枚举和业务含义需另证。
- DDBL解码后的行字段别名是研究工具命名；完整字节消费与ID关联不能替代业务schema或游戏Reader。
- 32位槽保持原始bit模式；像浮点数的值不自动解释成时间。音频接口里的整数ID也不等于玩法判定窗口。
- 文档 UI 的独立浏览器验收不连接 TaskNexus 原生窗口，也不是游戏实机验收。

4.2.0便携包保留首版31条研究文档。当前工作区参考库为后续增量，未覆盖已交付ZIP；软件构建与研究文档的验证记录分别保留。

第六阶段补齐381个显式投射物包后，当前参考库为16份数据74条，离线交互9/9通过。固定碰撞归档8641个名字与两批实际Cell集合严格相等；25996个碰撞引用、4186个新增包内MonoBehaviour及消费者定位的限制见`docs/performance/projectile-prefabs.md`。全局843个已记录源文件/派生节点hash复核一致，不将文件数当作函数恢复数。

第七阶段补齐早期3个v1托管引用读取不足对象后，最新参考库为17份数据80条，离线交互9/9通过。56条注册记录/58处引用、2378条效果归档及5个振刀红光动作的静态数据关联见`docs/performance/managed-references.md`。未新增源包解码；旧失败快照与新恢复证据分开保存，执行方法和准确窗口仍缺失。

第八阶段新增5个真实效果预制体后，最新参考库为18份数据85条，离线交互9/9通过。4个源包、131组件、9份schema、16个clip端点/8个绑定上下文以及原始“架刀/拼刀”备注的范围见`docs/performance/parry-effects.md`；全局855个已记录hash一致。播放器/粒子/片段时间配置不当作准确振刀窗口，4.2.0软件ZIP保持交付快照。

第九阶段全局事件关联加入后，最新参考库为19份数据90条，离线交互9/9通过。2041条事件的6120个明确扩展字段连接3474个Action ID，备注角色、反例、裸记录和查询CLI详见`docs/performance/global-events.md`。作者do:备注不当作已恢复条件执行代码；旧12目标阴性结果、核心窗口及原生消费者缺口保持原范围。

第十阶段加入离线状态集合模型后，最新参考库为20份数据95条，离线交互9/9通过。2327集合/683610成员关系与300105保存位图词全量相等，输入guard连接44个状态；算法、运算顺序歧义、非索引项unknown、CLI及状态/动画引用见`docs/performance/state-sets.md`。原生消费者、真实判定时点和游戏运行证据仍未取得，源指纹和已交付ZIP保持原范围。


第十一阶段复用4份载荷，新增`transition_probe.py`、`validate_transitions.py`和`build_transition_reference.py`。115458转换记录的匿名字段/端点、1164数值蓄力记录、78次状态名CRC、3个原生配置和282个姿态动画引用见`docs/performance/state-transitions.md`。Tag域映射支持修正旧short_hash别名解释；原位和集合结果未改，不将配置时长当作判定窗口。

```powershell
python -X utf8 tools/game-research/transition_probe.py
python -X utf8 tools/game-research/validate_transitions.py
python -X utf8 tools/game-research/build_state_set_reference.py
python -X utf8 tools/game-research/build_transition_reference.py
python -X utf8 tools/game-research/transition_probe.py --state-hash 770101480 --limit 2
```

先完成模块内容，再集中验证、生成参考库及执行离线交互验收；不需重新解包已固定payload。查询只针对静态快照，不操作游戏。

第十一阶段最终为21份数据101条、0断链、离线交互9/9通过；855项源指纹一致。新模块原字节核验和页面验收分开记录，软件ZIP不变。后续可全量核对animation_info根f2的37518条具名记录，继续缩小状态/标签及消费者的定位。


第十二阶段新增`animation_names_probe.py`、`validate_animation_names.py`和`build_animation_name_reference.py`。全量139175归档根记录连接9536状态名、893标签名；27371零字段ID与flat引用集合严格相等，74286非零ID与生成表匹配集合严格相等。37518条标签并集全吻合，5806条反例排除按下标配对，细节和未命名项见`docs/performance/animation-names.md`。

```powershell
python -X utf8 tools/game-research/animation_names_probe.py
python -X utf8 tools/game-research/validate_animation_names.py
python -X utf8 tools/game-research/build_animation_name_reference.py
python -X utf8 tools/game-research/animation_names_probe.py --state-hash 770101480 --limit 2
python -X utf8 tools/game-research/animation_names_probe.py --tag-hash 878108615 --limit 2
python -X utf8 tools/game-research/animation_names_probe.py --text parry --limit 2
```

查询是静态名字索引，不是游戏API。两组ID、变体选择、字段单位及真实窗口仍需原生消费者；本阶段不新增全盘解包或覆盖软件ZIP。

第十二阶段最终为22份数据106条、0断链、离线交互9/9通过；源指纹仍855项。原位/集合验证与界面验收分开记账，完整记录见目标进度、模块报告及reference/README.md。


第十三阶段新增`hash_seed_models.py`、`id_hash_probe.py`、`hash_reference.rs`、`validate_id_hash.py`和`build_id_hash_reference.py`。154个明确固定参数候选与16个共享seed假设不成立；这是有限候选排除，没有恢复实际ID函数。逆推与独立Rust/xxHash正向实现核对1284877次真实ID、485项边界，范围见`docs/performance/id-hash.md`。

```powershell
python -X utf8 tools/game-research/id_hash_probe.py
python -X utf8 tools/game-research/validate_id_hash.py
python -X utf8 tools/game-research/build_id_hash_reference.py
```

验证需要现有Rust编译器；局部研究依赖固定为xxhash3.6.0、cityhash0.4.10、mmh3 5.2.0，安装报告/wheel hash在ignored id-hash目录。工具公式和核验器均非游戏代码；XXH64逆推只接受编码后<32字节，不把长输入未实现分支写成阴性。没有新增游戏解包或覆盖已交付ZIP。

第十三阶段最终23份数据109条、0断链、离线交互9/9通过；855项源指纹一致。真实ID算法没有恢复，停止盲扩候选；后续已定位StateSetSound/Effect/Visual和MotionWarping真实配置，初读与未完成项记录在research-goal.md。


第十四阶段新增`typetree_trace.py`、`state_feedback_probe.py`、`validate_state_feedback.py`及`build_state_feedback_reference.py`。4个真实配置12337字段原位、两个输入缓存状态到8状态声音集合、32效果引用和178×6运动校正矩阵见`docs/performance/state-feedback.md`。两个Visual集合未匹配、15个效果setId=0保持未知；运动时间字段不当作战斗窗口。

```powershell
python -X utf8 tools/game-research/state_feedback_probe.py
python -X utf8 tools/game-research/validate_state_feedback.py
python -X utf8 tools/game-research/build_state_feedback_reference.py
python -X utf8 tools/game-research/state_feedback_probe.py --clip-name male_unarmed_ceiling_dodge_front_01 --body-size 90001
```

追踪器仅处理本模块4个普通内嵌结构，不宣称支持全部Unity类型或v1托管引用。原对象只读；CLI仅查保存快照，回归按整个模块集中执行。

第十四阶段最终24份数据114条、0断链、离线交互9/9通过；855项源指纹一致。下一步回到保护核心入口/两份元数据的有界静态复审，具体已存路径/hash/头事实已写入research-goal.md，仍不执行DLL或启动游戏。


第十五阶段新增`pe_byte_map.py`、`core_static_probe.py`、`entry_dispatch_model.py`、`entry_dispatch_probe.py`、`validate_core_static.py`和`build_core_static_reference.py`。6核心PE的1777导出目标均无原位字节，9个入口/可读回调根取得有界图；主入口两处间接地址和scratch槽0x40取得版本固定代数投影。原指令与项目公式分开标注，见`docs/performance/core-static.md`。

```powershell
python -X utf8 tools/game-research/core_static_probe.py
python -X utf8 tools/game-research/entry_dispatch_probe.py
python -X utf8 tools/game-research/validate_core_static.py
python -X utf8 tools/game-research/build_core_static_reference.py
```

未执行、加载或仿真游戏DLL。默认每文件128块/4096指令、每块1024字节/256指令，未知寄存器跳转和call返回续点明确留空；没有把直接图预算未耗尽写成完整代码恢复。两元数据36个初始头假设只排除具体范围，不猜密码。下一明确状态在dispatch-reconstruction.json；原玩法Reader、完整VM和准确窗口仍缺。

第十五阶段最终25份数据119条、0断链、离线交互9/9通过；855项源指纹一致。下一明确状态为主GameAssembly RVA0x1988dfcf，当前编码源指针、整数rolling key、保存栈偏移和scratch0x40写入全部保存在dispatch-reconstruction.json；后续仍按已知数据流取证，不补造原方法或窗口。


第十六阶段新增`context_transport_model.py`、`context_transport_probe.py`、`validate_core_context.py`和`build_core_context_reference.py`。从已知第二目标继续18次传送，连同前次共19个8字节源/帧槽：17项callee保存、entry call返回地址与种子均定位。规则审查单链、24或25个关键指令、9段活跃写入、5处显式内存和两种普通栈分发形式；不解释任意游戏/VM指令。

```powershell
python -X utf8 tools/game-research/context_transport_probe.py
python -X utf8 tools/game-research/validate_core_context.py
python -X utf8 tools/game-research/build_core_context_reference.py
```

默认最多64次、允许1..512次，源只读，遇未知停止。675个不同原指令地址、42相对边、108活跃写入、19源/槽、6400宽度案例和15拒绝fixture通过；原字节与project_source分开。下一RVA0x19849521包含条件边/搬移候选，未建模；尚无完整VM、Reader或玩法方法。见`docs/performance/core-context.md`。最终26份123条、0断链、离线交互9/9，855项源指纹一致；软件ZIP不变。


第十七阶段新增`stack_value_model.py`、`stack_value_probe.py`、`validate_stack_values.py`和`build_stack_value_reference.py`。在固定原字节上新增5类受守卫规则、复用原传送，共59步/69次符号写入，28次JA在全部16对齐余量证明；3个间接目的地保持S+offset来源。没有宿主栈读写、原生执行/仿真或完整VM解释。

```powershell
python -X utf8 tools/game-research/stack_value_probe.py
python -X utf8 tools/game-research/validate_stack_values.py
python -X utf8 tools/game-research/build_stack_value_reference.py
```

默认最多128步（允许1..1024），遇未知停止；source/工具/依赖与全部输出均保留SHA。2748原指令地址、467边、477活跃写入、38flags范围、1344地址样例、9504公式案例和29拒绝fixture集中通过。初始/最终状态、全部原字节/写入与下一RVA0x198a24f1分开保存。规则名均为项目命名，未知快照不补常数，SS仅按普通64位平坦模型。见`docs/performance/core-stack.md`。最终27份128条、0断链、离线交互9/9，855源指纹一致；软件ZIP不变。


第十八阶段新增`stack_logic_model.py`、`trace_memory.py`、`stack_logic_probe.py`、`validate_stack_logic.py`和`build_stack_logic_reference.py`。新增8类明确规则，当前13类共30步，36次混合4/8B符号写入；64位恒等式将S+144变为S+80并重设r9。NOR64/NAND32及flags位宽分开，未知RDX片段不设常数。

```powershell
python -X utf8 tools/game-research/stack_logic_probe.py
python -X utf8 tools/game-research/validate_stack_logic.py
python -X utf8 tools/game-research/build_stack_logic_reference.py
```

默认256步（允许1..2048），在新规则处停止。字节区间支持部分保留、跨段组合、缺口拒绝和深拷贝恢复；所有内存操作仅修改项目字典，没有宿主栈/原生执行或仿真。1504原指令、240边、276活跃区间、20flags范围、32组逐字节shadow/1152写入、6675公式、3072代数、5184部分读取及54拒绝fixture通过。见`docs/performance/core-logic.md`。下一RVA0x198dba7c的新64位逻辑仍待审查。最终28份134条、0断链、离线交互9/9，855源指纹一致，软件ZIP不变。


第十九阶段新增`flag_flow_model.py`、`word_trace_memory.py`、`flag_flow_probe.py`、`flag_boundary_audit.py`、`validate_flag_flow.py`和`build_flag_flow_reference.py`。从上一不可变终态继续69步/84写入；新增5种审查形状，X!=1值来源及16对齐/条件256B复制见`docs/performance/core-flags.md`。原LAHF/BSWAP字节保留，未定义结果保持未知；项目API不冒充原玩法方法。

```powershell
python -X utf8 tools/game-research/flag_flow_probe.py
python -X utf8 tools/game-research/flag_boundary_audit.py
python -X utf8 tools/game-research/validate_flag_flow.py
python -X utf8 tools/game-research/build_flag_flow_reference.py
```

默认256步（允许1..2048）；遇全余数条件不再成立停止。边界前缀与下一状态单独记录，不并入69步trace；下一模块需显式F/S余数和搬移契约。窄cell读取明确按宽度截断，2/4/8B存储只修改Python字典，无宿主栈/原生执行或仿真。集中核验2594原指令、407边、462活跃范围、37flags、32组2688写入、279公式、8220代数/谓词、17408掩码、73728部分读、48稀疏重叠复制、16对齐和33拒绝fixture通过。最终29份141条、0断链、离线交互9/9，855源指纹一致；软件ZIP不变。


第二十阶段新增`geometry_memory.py`、`geometry_probe.py`、`source_switch_model.py`、`validate_geometry.py`和`build_geometry_reference.py`。全部16对齐情况各继续3步，共48个条件实例，保留一次64/80B搬移及统一S相对内存；原source switch把X!=1掩码所选编码流实际读入R10/RDI，取得两个后继。32个条件状态与各自内存保存在case.frontier.alternatives。

```powershell
python -X utf8 tools/game-research/geometry_probe.py
python -X utf8 tools/game-research/validate_geometry.py
python -X utf8 tools/game-research/build_geometry_reference.py
```

每case默认128步、允许1..512；遇需要保留的Boolean源切换结束已提交三步，条件后继另存，并非预算耗尽。全部原位图342地址、50边、57活跃范围、3flags，16×16数学环境的2560store/256copy/768条件/2560指针-delta及96稀疏fixture、10拒绝fixture通过。偏移byte，完整flags与非建模状态仍未知，无DLL执行/仿真或宿主内存访问。见`docs/performance/core-geometry.md`；最终30份146条、0断链、离线交互9/9，855源指纹一致、软件ZIP不变。


第二十一阶段新增`branch_constraints.py`、`branch_stream_probe.py`、`layout_switch_model.py`、`validate_branch_streams.py`和`build_branch_reference.py`。32条件各44步，共1408条件实例；未知flags只约束已知CF/OF和条件ZF，不将全word置0/64。两条新布局分别R11倒读/R8保存/RBX分发，以及R8正读/R11保存/RBP分发，下一原图已保存。

```powershell
python -X utf8 tools/game-research/branch_stream_probe.py
python -X utf8 tools/game-research/validate_branch_streams.py
python -X utf8 tools/game-research/build_branch_reference.py
```

每case默认128步、允许1..1024；实际在寄存器契约变化处停止，非预算耗尽。103条布局原指令采用全序列byte/文本签名，独立公式与DIR64字段另验，不是通用指令仿真器。1646地址、238边、245活跃范围、15flags、37248初态cell、22528步骤/读取、45568store、512新布局、2048位收窄、50公式边界与16拒绝fixture通过。最终31份151条、0断链、离线交互9/9，855源指纹一致，软件ZIP不变。见`docs/performance/core-branches.md`，继续32份post_memory/next_contract时保留源方向、保存/分发寄存器与原S/F几何。
