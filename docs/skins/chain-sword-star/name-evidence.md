# 名称、ID 与占坑配置证据

更新：2026-10-23。范围按用户最新澄清：未上架链剑神品，以及蓝梦、拳刃的新谪星线索。沿用原目录名，不再把链剑目标称为谪星。

## 已确认的链剑映射

**本地配置中存在链剑神品 ID `2312127`，显示名仍为 `【占坑】`；同 ID 的替换表明确绑定 `wp_presentation_chainsword_bingjiancut`。** 这不是仅凭 `bingjian` 或 `ss` 字样选出的候选。正式上线名称、投放时间没有记录。

| 证据 | 目标 ID 2312127 | 已上线对照 ID 2312113 |
| --- | --- | --- |
| `WeaponSkin_WeaponSkin` 行起点 | `0x113e96`，644 字节 | `0x110a40`，1584 字节 |
| 行首 ID 后的名称 | `【占坑】` | `断昼吟` |
| 名称后的 u32 品质值 | `5`，位置 `0x113ea6` | `5`，位置 `0x110a4e` |
| `WeaponSkin_WeaponBattleSkin` 行起点 | `0x39e54`，160 字节 | `0x39446`，192 字节 |
| 战斗皮肤行末 u32 武器类型 | `128`，位置 `0x39ef0` | `128`，位置 `0x39502` |
| 主表展示对象 | `wp_presentation_chainsword_blianjian`，仍为占坑值 | `wp_presentation_chainsword_zhulong` |
| `WeaponSkin_WeaponSkinReplace` | 行起点 `0x133ec9`，89 字节；同 ID → `wp_presentation_chainsword_bingjiancut`，字符串长度前缀 `0x133ecd` | 没有该 ID 的替换行 |

品质参照来自 `ItemQualityResource_QualityRef` 的 ID `5`：行起点 `0x602`，名称为“神品”，并带 `bg_npcshop_quality_red`、`bg_item_red`。类型参照来自 `WeaponItem_WeaponItemType` 的 ID `128`：行起点 `0x16d02`，两项名称均为“链剑”，图标为 `icon_killtype_chainsword`。上述位置均为**解码后的 TextAsset payload 内偏移**。

品质位置对全部 1434 个 `WeaponSkin_WeaponSkin` 行进行了集中检查：29 行值 1、261 行值 2、304 行值 3、595 行值 4、52 行值 5、193 行值 0；0 保留为未解释的默认/占坑值，不强行对应品质。全部 1434 个战斗皮肤行的末尾类型值均为 0 或现有 `WeaponItemType` 键。品质和类型的语义由跨表值与名称交叉支持；尚未恢复生成器的字段声明，不能声称恢复了原始代码字段名。

`2312113` 的同一主表行含“断昼吟”、`zhulong` 图标、链剑字样及“开启侠风宝囊解锁”。[官方 2025-11-06 更新公告](https://www.yjwujian.cn/news/update/20251029/33456_1267734.html)也将断昼吟列为链剑神品，作为已上线对照。未用官方是否公告来排除预埋新皮肤。

## 新谪星调查的实际边界

本样本 `RareSkin_RareSkin` 全部 **33 条**记录（ID `1000`–`1032`）的行 ID、长度和表尾均已验证。其前 12 字节可观察为三个 u32：本行 ID、类别值 7/20、外观 ID；外观 ID 可分别与 `FashionConfig_FashionBody` / `WeaponSkin_WeaponSkin` 的键匹配。

- 33 条中没有蓝梦 `34027xx` 或拳刃 `23130xx` 的外观 ID。
- ID `1032` 指向 `3401652`，其名称为殷紫萍的“谪星·夜影浮香”；不是蓝梦。
- 这只说明当前这一份 XLS 配置尚无目标映射，**不能排除资源先行预埋、后续热更新配置或另一资源版本**。

蓝梦有以下明确的占坑配置，不能任意择一称为谪星：

| 外观 ID | 配置名/品质 | 数值引用链 | 已绑定模型 |
| --- | --- | --- | --- |
| `3402733` | `【占坑】` / 4（极品） | FashionBody `0xc517f` → ActorTemp `1210915`（`0x2b62b`）→ ActorVisualPart `11700`（`0x67d25`） | `ch_f_lanmeng/ch_f_lanmeng_lv_s15_billboard` |
| `3402734` | `【占坑】` / 5（神品） | FashionBody `0xc5333` → ActorTemp `1210971`（`0x2c417`）→ ActorVisualPart `11725`（`0x6932b`） | 仍是 `ch_f_lanmeng/ch_f_lanmeng_lv_b0` |
| `3402735` | `【占坑】` / 4（极品） | FashionBody `0xc54e7` → ActorTemp `1213018`（`0x2dc6f`）→ ActorVisualPart `11764`（`0x6b3e3`） | 仍是 `ch_f_lanmeng/ch_f_lanmeng_lv_b0` |

作为检查参照，“画中仙” ID `3402712` 的相同位置正确连到 ActorTemp `1210631` → ActorVisualPart `11510` → `ch_f_lanmeng_lv_ss0` / `_ss0_ui`。蓝梦名称后的品质为 u16；ActorTemp 引用在名称结束后 +16。ActorTemp 的四元素 part 列表是有明确长度前缀的数值数组，报告保留全部 part ID 与原行，而非只保留目标 body。

拳刃主表有 ID `2313000`–`2313031`：神品记录是 `2313012`“麒麟魄”→`punch_qilin` 与 `2313020`“叩心”→`punch_zhenmo`；后续 `2313030`、`2313031` 均为 `【占坑】`、品质 4、展示对象仍为 `wp_presentation_punch_zhongjia`。目前没有足够配置证据把新谪星落实到其中某个 ID。

资源索引独立命中了 `ch_ornament_lanmeng_s_zhexingweiba.shadergraph`；`new-stars` 模块另行检查实际 Shader 对象。这条独立对象证据可作为新谪星预埋线索，但本轮配置尚未给出可验证的外观 ID / 正式名称 / 新模型引用链。名称调查对蓝梦、拳刃的结论都是**身份未确认**，不是不存在，也不能据此判定上架状态。该资源的导出与后续依赖研究由 `new-stars` 模块继续记录。

另外定向导出了 `proto_game_config_archive/game_rare_skin_config.bytes`。它在已解包 `878e0777f8c80044` 的 CAB 中，pathID 为 `-5372205680827155685`，对象偏移 `0x46858`、payload 偏移 `0x46878`，载荷 3893 字节，SHA256 为 `0aef95253f1748ad4c5eacbe8b8ba98ba584ee6215baf5c3af1f5723361bc3fb`。38 个顶层 wire 记录完整消费，嵌套结构保留字段号，提取到 28 个通用 UI 文本字段（改名、星格、仓库和收藏值说明）；没有目标名称、资源族字符串或已检查范围内的外观 ID varint。该文件没有被当作皮肤清单，也没有把未知 wire 字段臆定为业务字段。

## 解码与集中验证

复用已解压 CAB，未读取或执行任何游戏 DLL。标准 Unity TextAsset 头、名称、长度与尾部填充先验证，再导出选中的 13 个 payload。

观察到 XLS payload 采用重复 XOR 掩码：`UTF8表名 + 固定575字节ASCII十六进制串 + 十进制payload字节长度`。先按 `WeaponSkin` 的 592 字节周期逐列最高频值恢复候选掩码，然后独立检查全部 13 份载荷的 `DDBL`、版本 1、UTF-16 表名、子表偏移。

共处理 49 个子表，其中 **46 个数值键子表、14263 条记录**通过目录大小、行 ID、行长度、连续覆盖和精确表尾验证；3 个字符串键子表尚未解析，不以猜测填补。行内通用字符串扫描仍可能包含偶然可打印片段；关键结论只引用明确定界的名称/展示字符串、整行身份及跨表数值关系，完整的未知字段不宣称已恢复。

## 来源与复现

原包：`D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data\StreamingAssets\f\a\fab72152d7112058`，SHA256：`06adbbe7740a65529d3c97549f2cb433b70a459c6c042928da5aeee0752f001f`。

复用 CAB：`artifacts/game-research/combat/fab72152d7112058/CAB-1bb1a21f2a4fdd434d44819c092abedd`，SHA256：`90b644e9296010f71dbd17534bbd05ec6e776a5e97dd74701a30cbc48824d9f6`。

| TextAsset | pathID | CAB payload 起点 | payload SHA256 |
| --- | --- | --- | --- |
| WeaponSkin | `-5570568234232513021` | `0x532046c` | `71a685de4053f85cf5f9f07d7252c6be08dbb961597dbb38fe1e8b64e28ebd22` |
| WeaponItem | `-3557710328813654167` | `0x52f3f8c` | `670dde639efe9fb72458fb50c565ca427249884ea8c1f472781684f177a00734` |
| ItemQualityResource | `-2779758188812044179` | `0x2db5fc4` | `9b85ae56aecd2d9a5746ce49ecf14aec0d30555428c1bf11470a7f00e5534cbf` |
| RareSkin | `5294522541388720846` | `0x3f17160` | `6f99130bfb930a105ea7a4aa376e85c2a8b17d52e1890e9998478ed13d15bd42` |
| FashionConfig | `-1888007229144722995` | `0x229bd28` | `8d27026f82d5b2eb3a5d41f23d2d286cf519a9e23af04f2c0ddcff2ebb01a928` |
| CharacterConfig | `-5656608313918041295` | `0x17735b0` | `6238cc8dac018e511138511eb6fc70ae7c8fe78173031956582e9732d9a053e2` |

XOR 不改变长度，因此 CAB payload 起点 + 解码行偏移可定位 CAB 中的原始掩码字节；它不是压缩安装包里的物理偏移。

在工作区根目录按顺序执行：

```powershell
$skinPython = 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $skinPython tools/game-research/skins/name_evidence.py
& $skinPython tools/game-research/skins/name_evidence_decode.py
& $skinPython tools/game-research/skins/name_evidence_rows.py
& $skinPython tools/game-research/skins/name_evidence_report.py
& $skinPython tools/game-research/skins/name_evidence_proto.py
```

原始导出、解码副本与全部审计均在 ignored `artifacts/game-research/chain-sword-star/names/`。主要入口是 `identity-evidence.json`；其中记录精确 row SHA256、payload/CAB 偏移、pathID、全部谪星映射和拳刃条目。`table-row-audit.json` 保留未支持子表，不隐藏解析边界；`proto-rare-evidence.json` 保留 proto 来源和字段树。未启动游戏、修改安装目录或执行游戏库。
