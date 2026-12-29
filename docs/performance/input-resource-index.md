# 输入资源索引复核与注册材料缺口

本批只复核一条已知AppRes记录和三个精确键。**这是既有索引→bundle→对象映射的重复验证，新增消费函数/原生加载边/注册边均为0。** 没有把新偏移记录当成新的执行链进展。

## 原始索引字段

原`AppRes.info`为单`data`条目的ZIP，5,804,915 B，SHA256 `4dcfa82586c2d0348d3e8fc82d7533f84bdca33344ade6113bdec575195d1471`。本批重新解ZIP并校验CRC，得到53,157,531 B，与已保存`appres-index.dat`逐字节相等；SHA256 `c514892ddfd4324febcfed11e86f87d8844295ffbc7e7e6efc1264f6c7273dd2`。

以下偏移全部属于解压后的data，不能用作ZIP磁盘偏移或CAB对象偏移。

| 字段位置 | 原始语法与值 | 当前含义 |
|---|---|---|
| `0x1b99cd5` | 7bit长度`20`，随后32B ASCII `bca1e8f0a76222465518d3d8480d7280` | 未知；不猜哈希算法 |
| `0x1b99cf6` | 7bit长度`20`，随后32B ASCII `c37f368a463553bfefc43b7c733ab4b9` | 与同版本原bundle的完整MD5相等 |
| `0x1b99d17` | 4B LE u32 = 1,421,312 | 与原bundle长度相等 |
| `0x1b99d1b` | 7bit长度`14`，随后20B `a/8/a89c86ec6df2a5d1` | 实际包相对路径；ID生成算法未知 |
| `0x1b99d30` | LE i32 -1、i32 2、u16 232 | 保存原数值，不替第二项发明业务枚举 |
| `0x1b99d3a..0x1b9db24` | 232个7bit长度+UTF-8路径 | 完整消费到该记录末尾，无截断 |

原bundle SHA256 `fdf9415cc5acbfe62057ec4c4df5646633a8d47e47c293443117d2b6943281bc`。MD5只是同版本原数据的身份检验；没有恢复游戏计算或使用该字段的函数。

## 三键到对象的精确关联

| 原脚本类 | 此记录内ordinal | 长度前缀偏移 / 路径偏移 | UTF-8长度 / 原前缀hex | CAB对象pathID |
|---|---|---|---|---|
| `ActionBreakQueueConfig` | 0 | `0x1b99d3a` / `0x1b99d3b` | 54 / `36` | `8322858256506176295` |
| `DeviceInputConfig` | 18 | `0x1b9a13d` / `0x1b9a13e` | 43 / `2b` | `-4900778118229796970` |
| `CrossStateInputCacheConfig` | 64 | `0x1b9ab25` / `0x1b9ab26` | 62 / `3e` | `901337601927478837` |

原CAB `CAB-51bb9f485c2ef7121c1548b6fc4e670b` 长3,106,332 B，SHA256 `f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d`。本批独立复读其AssetBundle完整类型树，三个`m_Container.asset`精确PPtr及三个对象完整树与上批冻结结果相等。

**原压缩bundle→CAB解压关系沿用先前完整71块审计，本批没有再次解码全部压缩块。** 本批重新核对原bundle/CAB指纹、完整232路径记录、三个旧asset-paths/focused-paths记录和原CAB键/对象。这条映射在旧`combat-resource-index`与`block-audit.json`中已存在；没有发现额外注册结构。

## 转查XlsCode/GenReader材料

现有549,450个资源路径和52,736文件清单中，对`XlsCode.dll`、`Assembly-CSharp.dll`、`Gen_BattleAction_BinaryReader`、`Gen_BattleAction`、`Gen_DoBattleAction`、`ReaderGlobalBattleActionEventArchive`作明确的大小写折叠字面子串查询，均0条。查询只针对路径文本，不是文件内容或方法定义。旧文件清单排除了Plugins、DownloadCache、il2cpp_data和super，不能推广为全安装缺失。

只对下列9个明确位置查询存在性，没有递归扫描：

| 精确位置（相对program） | 本次状态 | 文件字节数 |
|---|---|---|
| `XlsCode.dll` | 不存在 | — |
| `Assembly-CSharp.dll` | 不存在 | — |
| `NarakaBladepoint_Data/Managed` | 不存在 | — |
| `NarakaBladepoint_Data/Managed/XlsCode.dll` | 不存在 | — |
| `NarakaBladepoint_Data/Managed/Assembly-CSharp.dll` | 不存在 | — |
| `NarakaBladepoint_Data/ScriptingAssemblies.json` | 不存在 | — |
| `NarakaBladepoint_Data/scriptingassemblies.json` | 不存在 | — |
| `NarakaBladepoint_Data/il2cpp_data/Metadata/global-metadata.dat` | 存在 | 92476000 |
| `NarakaBladepoint_Data/il2cpp_data_super/Metadata/global-metadata.dat` | 存在 | 80908000 |

后两份metadata仅核对存在与大小，本批没有读取其内容、重算其SHA或重试解码。原`core-static`与REA报告的非标准头部/未恢复注册结果只作为旧边界引用，不当作本批新恢复事实。七个缺失路径不排除包内、其他模块、不同命名或运行时生成的注册内容。

现有`Gen_BattleAction_BinaryReader`/`Gen_DoBattleAction`等材料仍停留在上批公开的MonoScript元数据。资源目录、MD5与类名不足以得到实际字段读取、Logic-ID注册/分发代码；此分支当前没有更直接的新玩法执行证据。

## 复验

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -X utf8 tools/game-research/input_resource_index_probe.py
```

`passed=true`，259项检查；所有12个输入在完成后重新读取SHA无变化。该passed只对应有界数据/来源一致性。没有重复三PE的36组合字符串查询，没有研究皮肤、运行游戏/DLL、访问进程或新增保护代码分析。

- [完整结构化记录及232路径](../../artifacts/game-research/input-resource-index/summary.json)
- [输入指纹闭包](../../artifacts/game-research/input-resource-index/inputs.json)
- [完整有界项目代码](../../tools/game-research/input_resource_index_probe.py)
- 既有证据：[三配置与消费入口边界](input-consumer-leads.md)、[早期资源映射](combat-research.md)、[原Reader缺口](schema-research.md)。
