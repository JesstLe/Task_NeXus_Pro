# 动作整数在 wire 归档中的交叉定位

更新：2026-10-23。本阶段定位固定 ID/整数的字节与字段路径；**没有恢复运行时消费者或执行调用关系**。

## 目标值的来源

从既有 `xls-format/selected-records.json` 的7行出发，重新核对 decoded `BattleAction.ddbl` 的文件指纹、行字节、行 hash、ID、UTF-16标签及标签后4字节。5个去重的后续 u32 均存在于 `BattleAction_ActionLogic` 的 ID 集合，业务列含义未恢复。

| 行 ID | 行内中文标签 | 标签后 u32 | 原始 LE 字节 | decoded 文件中的值偏移（十进制） |
| --- | --- | --- | --- | --- |
| 3601464 | 闪避消耗精力 | 3631024 | `b0 67 37 00` | 135019 |
| 3601719 | 振刀斩杀动作打击 | 3631057 | `d1 67 37 00` | 144339 |
| 3602451 | 通用地面振刀红光显示 | 3631144 | `28 68 37 00` | 185636 |
| 3603790 | 检查“打闪避层不打无敌层”能否命中 | 3631368 | `08 69 37 00` | 260506 |
| 3603800 | 检查【默认打击层】是否能够命中（即检查对方闪避、无敌层能否躲掉） | 3631368 | `08 69 37 00` | 261168 |
| 3605426 | 李寻欢奥义特殊闪避开启化解判定 | 3631512 | `98 69 37 00` | 366717 |
| 3605427 | 李寻欢奥义特殊闪避关闭化解判定 | 3631512 | `98 69 37 00` | 366785 |

以上7个行ID和5个后续值共12个查询数。标签是静态配置文本，不能作为行为已经执行的证据。

## 扫描与结果

仅检查已有11份 `combat/*_archive.bytes` 与5份 `network/*.bytes`，合计 42,463,250 字节。payload hash 与固定提取manifest逐一核对。已保存 0 个匹配解释、0 个文件/目标值/偏移组合；不同解释可能覆盖同一字节。

| 归档 | 字节数 | 匹配解释数 | 文件内目标值/偏移组合 | 在方法限制内完成 |
| --- | --- | --- | --- | --- |
| all_flat_playable_animators_archive | 3466931 | 0 | 0 | True |
| anim_state_set_archive | 8103962 | 0 | 0 | True |
| animation_info_archive | 10270566 | 0 | 0 | True |
| animator_transition_archive | 576178 | 0 | 0 | True |
| animator_transition_ex_archive | 3130455 | 0 | 0 | True |
| character_stereo_dodge_config_archive | 492 | 0 | 0 | True |
| charge_action_trans_param_archive | 38586 | 0 | 0 | True |
| combo_graph_archive | 3539585 | 0 | 0 | True |
| global_battle_action_event_archive | 385101 | 0 | 0 | True |
| hero_skill_state_set_config_archive | 44543 | 0 | 0 | True |
| state_set_effect_archive | 3168 | 0 | 0 | True |
| dynamic_server_hit_config_archive | 19491 | 0 | 0 | True |
| follow_hit_config_archive | 135754 | 0 | 0 | True |
| hit_condition_visual_config_archive | 14741 | 0 | 0 | True |
| hit_group_data_archive | 7842641 | 0 | 0 | True |
| hit_runtime_collider_param_archive | 4891056 | 0 | 0 | True |

按模式计数：`{}`。每个值在每个文件的阴性结果、完整命中、父级和顶层摘要见 `artifacts/game-research/action-links/summary.json`；各归档另有独立 JSON，避免以文档摘录冒充全部结果。

独立 canonical unsigned varint / LE32 / LE64 字节模式诊断累计 0 次出现；这项诊断与严格wire结果分开保存。**本批零命中，未产生真实字段路径、顶层命中记录或父级命中摘要**，没有以合成样本补充游戏结果。

## 边界和地址约定

- 复用固定SHA的 `schema_probe.py::wire_fields`，每个根载荷及候选子消息必须严格消费全部字节。只有通过的 length-delimited 子块继续递归；失败原因和数量保留。
- `wire0_unsigned_varint` 只比较未做 ZigZag/符号转换的原始非负整数；wire1/5 仅比较 LE 位模式，不假定 fixed/sfixed/float/double 类型。
- 每个 length-delimited 块另行尝试完整 packed varint，以及长度/对齐满足4或8字节的 packed定宽位模式。它们明确标为候选，不替代message/bytes/string schema；同一位置可能有多种解释。
- `fN[k]` 表示父消息中字段号N的第k次出现（k从0起），字段路径同时保留 wire。`tag_offset` / `value_offset` 为归档载荷内字节偏移；`payload_cab_offset` 为提取前 CAB 的不同地址域。两者都不是RVA。
- 保存顶层字段的零起始 ordinal、字段tag/value位置和候选记录前20字段；直接父级同样最多摘录20字段并注明总字段数。任何“字段1数字”都不自动命名为记录主键。
- 最大嵌套深度12、每文件最多2,000,000个成功wire节点/8,000,000字段、每容器最多2,000,000个packed元素、每文件最多保留50,000命中。实际限额标记为 `[]`。阴性结果只在这些方法和固定输入内成立。
- 不扫描未导出的资源、受保护代码或反作弊模块；不执行DLL、不启动游戏，不从同值推出碰撞层枚举、技能调用、判定时窗或服务器职责。

## 复现与验证

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/action_reference_probe.py
```

脚本固定输入manifest、DDBL和解析器SHA；指纹变化立即报错。单批运行包括嵌套偏移/路径、截断拒绝、packed单列、阴性样本的合成检查。这些检查只验证定位器，不是游戏证据。脚本只改本模块 artifacts、本文和 `reference/entries-action-links.json`，不重新构建portal。

## 后续研究

1. 本批零命中后，优先取得同版本schema/Reader/GenBinding字段定义或真实消费者，确认这些归档是否存储所选ID，以及是否采用其他编码、索引、重映射或未检查的数据源；目前未证明其中任何一种解释。
2. 只有出现明确的类型、字段或资源引用线索后再检查其他归档，不扩大到无目标新包。若后续出现packed候选，先确认容器声明类型。
3. 消费者代码出现之前，数字相等一律保留候选等级；当前无命中不能证明动作未被引用，也不能从标签推导执行行为。
