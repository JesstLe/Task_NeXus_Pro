# 动作、动画与碰撞表的扩展恢复

2026-10-23。沿已解出的同一个XLS CAB定向扩展；原安装目录只读，没有运行游戏或DLL。

后续进展：碰撞预制体的真实类型树和8,260条配置的几何字段对应已取得，见[碰撞字段恢复](collider-prefabs.md)。本文保留生成表与归档名称连接阶段，后文的几何缺口按该阶段理解。

## 范围与结果

读取500项容器目录的路径/对象元数据后，明确选择下列10份TextAsset。它们的原对象合计19,612,124字节，实际载荷合计19,611,852字节。没有批量解码其余490份。本次137,005行全部通过容器校验；加上此前五表，累计164,053行容器校验，其中新增117,665行完整行语法。

| 表 | 载荷字节 | 行数 |
| --- | ---: | ---: |
| AutoAnimationClip | 5,756,030 | 74,752 |
| AutoAnimatorStates | 5,409,398 | 23,092 |
| AutoAnimTrackAnalysis | 6,454,215 | 19,821 |
| BattleConfig | 1,007,419 | 4,157 |
| BattlefieldAction | 3,117 | 13 |
| BattleScriptConfig | 23,200 | 77 |
| EventConditionConfig | 159,952 | 7,991 |
| PassiveSkillConfig | 187,268 | 3,658 |
| SkillConfig | 108,521 | 585 |
| WeaponConfig | 502,732 | 2,859 |

来源CAB：`artifacts\game-research\combat\fab72152d7112058\CAB-1bb1a21f2a4fdd434d44819c092abedd`，SHA256 `90b644e9296010f71dbd17534bbd05ec6e776a5e97dd74701a30cbc48824d9f6`。周期掩码沿用此前冻结的575字节常量，未用新表重新拟合。每个源对象offset、载荷offset、原始/解后hash在`summary.json`；行偏移属于解码后DDBL，wire偏移属于各自归档载荷，均不是PE RVA。

## 新的键格式

AutoAnimationClip索引项是8字节bit键+4字节行长度；AutoAnimatorStates、AutoAnimTrackAnalysis以及BattleScriptConfig的BasicConfig使用长度前缀UTF-16键。此前`row_count*8`规则只适用32位键样本。初次四份解析失败已定位为键格式扩展，未改变既有五表解析器。

新解析器对32位、64位和UTF-16三种候选分别检查：索引区完整消费、键唯一、行长度求和精确到下表/EOF、每行开头重复原始键字节。只接受唯一候选。零offset目录保持无载荷状态；空表不虚构可推知键类型。

## 完整行语法

以下都是研究工具别名，原始字段名和消费者未恢复。32位槽保持原bit模式；浮点显示不自动带时间单位。

```text
text = u32 utf16_units + utf16le[utf16_units]
S = u8 nullable_flag; flag=1时为u32 count + text[count]，flag=0无载荷
AnimClipInfo = word64 key + word32[9] + byte + word32[5]  # 全部65字节
MaxStateMachineConf = text key + S + text + word16
AttackAnimInfo = text key + word32[9] + word32 + S
ConditionAttackAnimInfo = text key + text + text + word32[9] + word32 + S
AttackFxInfo = text key + text
```

| 子表 | 全部行 | 完整消费 |
| --- | ---: | ---: |
| AutoAnimationClip_AnimClipInfo | 74,752 | 74,752 |
| AutoAnimatorStates_MaxStateMachineConf | 23,092 | 23,092 |
| AutoAnimTrackAnalysis_AttackAnimInfo | 15,182 | 15,182 |
| AutoAnimTrackAnalysis_AttackFxInfo | 3,970 | 3,970 |
| AutoAnimTrackAnalysis_ConditionAttackAnimInfo | 669 | 669 |

AutoAnimatorStates尾部最初试作两个可空标记，在1,046行失败；核实23,092行尾部均为固定2字节后，以不赋枚举含义的16位bit槽完整读取。该失败假设已否定。

## 动画编号和真实片段

74,752条AnimClipInfo键有74,286条与`animation_info_archive`外层字段1记录内层字段1整数精确吻合；101,657条这类归档记录均有字段2的真实动画名。466条生成表键未匹配，保留在`animation-id-joins.json`。这些键与原先三个Unity pathID都不相等，不把两者混用。

三份独立AnimationClip重新严格解析后，生成行word0与`m_MuscleClip.m_StopTime`的float32字节完全相同：female_saber_attack_heavy_02_recover为1.0000002384；male_ka_parry_02为1.5000001192；male_bow_dodge_back_double_soul_01为1.0。只证明这三个样本的对应，不能将片段终点当作攻击/闪避/振刀有效期。

另外38,697条已连接记录的生成word0与归档字段3位模式不同，不能略去这项差异或未经证据归因为量化/倍率/覆盖。完整正负结果与位置均保存。

## 攻击名称到命中/碰撞记录

AttackAnimInfo及ConditionAttackAnimInfo的文本向量共出现9,131次命中名，9,130次精确出现在`hit_group_data_archive`的字段2。唯一未匹配项是`male_mortar_attack_01_soul_01`引用`hit_male_mortar_attack_01_soul_01_straight_1`。

命中归档的字段1/2/3各9,272项：字段2名称的UTF8 CRC32与同ordinal字段1低32位全部吻合。保留ordinal、原始varint和字段3位置，未宣称恢复该读取器或通用hash算法。

3,970条AttackFxInfo字符串通过有界`ast.literal_eval`作数据解析，2,805行是单字典，1,165行是逗号分隔字典tuple，共6,566项，真实键为`hitId/high/low/far`。未用eval执行内容。hitId直接与命中名均不匹配；明确去掉前缀`fxattack/`后，6,566项全部与碰撞归档字段2精确匹配。

碰撞归档8,641条记录中，字段2名称CRC32与字段3低32位全部吻合，字段4命中名也全部出现在命中归档。其字段1各碰撞子消息的偏移、长度、hash已保存，形状与数值单位仍未知。high/low/far保留原字符串，不擅自解释成米、秒或判定范围。

本模块由此建立数据关联路径：生成攻击名 → 文本命中名 → 命中归档；生成特效hitId → 明确前缀变换 → 碰撞归档字段2 → 字段4命中名。运行时加载、条件选择、碰撞检测算法及网络确认仍缺消费者方法体。

## 反例、阴性结果与验证

集中30项通过：10份新表基线、5份旧表的逐行边界/hash兼容检查、三种键族的9个容器损坏反例、3种生成行的6个截断/尾随反例。另有3份真实AnimationClip对象的严格类型树与word0字节核验。报告为`validation.json`。

AutoAnimatorStates全部23,092个key与23,092个text0的UTF8 CRC32候选，都没有命中状态归档字段1低32位；不将这条阴性结果泛化为状态归档无关或服务端专用。BattleScriptConfig的BasicConfig可见回流剧本次数等玩法键，未取得可执行脚本源码。

## 复现与产物

```powershell
python -X utf8 tools/game-research/battle_catalog_probe.py --directory-only
python -X utf8 tools/game-research/battle_catalog_probe.py
python -X utf8 tools/game-research/analyze_battle_catalog.py
python -X utf8 tools/game-research/validate_battle_catalog.py
python -X utf8 tools/game-research/build_catalog_reference.py
```

使用本地Python3.12.14、UnityPy1.25.2及标准库。`raw/decoded/indices`、完整行索引、动画ID正负连接、攻击命中名连接、特效碰撞名连接、CRC候选失败和验证全部位于ignored `artifacts/game-research/battle-catalog/`。脚本固定CAB、旧解析器和575字节常量的指纹，输入变化即报错。

开发参考入口：[离线参考库](reference/index.html#entry=catalog-scope)。下一步沿真实hitId查AppRes资源路径、对应碰撞/特效对象和同版本Reader字段定义。核心动作执行函数、条件分支、精确判定窗口与服务器职责继续保留缺口。
