# 输入与动作配置消费入口：有界数据引用调查

本批取得了比增加加载器变体更接近玩法的证据：真实资源键→配置对象→脚本类型，以及事件字段→BattleAction行→Logic ID槽。**尚未取得任何实际消费函数、调用边或通用攻击/闪避/振刀窗口。** 本文的“入口”指待核对的精确数据锚点。

只读取既有结构化产物、已提取普通CAB、事件payload及已解码DDBL；不遍历游戏安装目录、不运行游戏/DLL、不分析保护代码。所有旧产物保持不变。

## 1. 优先级最高：三个真实资源键与脚本PPtr

同一CAB：`CAB-51bb9f485c2ef7121c1548b6fc4e670b`，SHA256 `f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d`，3,106,332 B。原CAB独立重读3个完整MonoBehaviour、3个MonoScript和AssetBundle完整类型树。

| 原始脚本类 | 配置对象pathID / CAB文件偏移 / 大小 | 脚本pathID / CAB文件偏移 | 精确AssetBundle容器键 |
|---|---|---|---|
| `DeviceInputConfig` | `-4900778118229796970` / `0x10b040` / 1172 B | `5165459557012595082` / `0x8dac0` | `assets/res/gameplayconfig/inputconfig.asset` |
| `ActionBreakQueueConfig` | `8322858256506176295` / `0x90320` / 252 B | `1837414810371742443` / `0x8d3a0` | `assets/res/gameplayconfig/actionbreakqueueconfig.asset` |
| `CrossStateInputCacheConfig` | `901337601927478837` / `0x183590` / 768 B | `-1798814918392357398` / `0x8eaf8` | `assets/res/gameplayconfig/cross_state_input_cache_config.asset` |

三个脚本的`m_AssemblyName`均为`Assembly-CSharp.dll`，namespace为空。`InputConfig`是对象名，类型是`DeviceInputConfig`；不得将其称为已经恢复的`InputConfigSet`类。偏移均为序列化文件位置，不是方法RVA。

`AssetBundle(pathID=1, CAB offset=0x77370)`的`m_Container`有872项。三项的`asset`均精确指向对应对象；其preloadSize均为2，preload范围恰好是该配置对象与其脚本。它们证明资源装载目录引用，不证明已经调用配置。

具体字段锚点：

- `DeviceInputConfig.Dodge.Name="Guard"`、`PositiveButton="left shift"`；`LightAttack.Name="NormalAttack"`、`PositiveButton="mouse 0"`。这是打包配置，不是本轮玩家运行绑定。
- `ActionBreakQueueConfig.checkStateInfo.setHash=-1179861089`（low32=`3115106207`）已连到44个显式状态和`common_dodge_*`动画名；`NewQuickShockKeyInterval=60.0`、`JumpQuickShockInterval=0.763199985...`、`comboInputInterval=0.20000000298...`为float，时间单位、消费时钟与QuickShock实际动作映射仍未知。
- `CrossStateInputCacheConfig.UseNewConfigEnable=1`，`AllCacheItems[7]`的`TagFrom/TagTo=878108615`、`KeepCacheType=33026`、`KeepCacheMaxTime=0.60000002384...`。State域和Tag域必须分开，不能用同值代替枚举/读取证明。

本批逐个读取既有869个完整MB树，并依据每个来源文件的externals解析真实`m_FileID/m_PathID`对。**没有其他MB直接PPtr指向这三个配置对象**；明确反向引用来自AssetBundle的3个容器项。总MB标准头1301、脚本已解析1297；另432个自定义正文未解析，因此阴性不覆盖它们、运行时按键加载或字符串查找。

下一最小可复验动作：以这3个完整资源键为查询锚点，在已经取得的可读资源加载/缓存定义中确认返回对象的保存字段和类型，再核对首次读取上述字段的位置。若没有可读定义，应记录“消费方缺失”并停止，不继续凭类名扩张加载变体。本批现有完整MB树中没有这样的持有者。

证据等级：原始序列化字段、真实PPtr、精确资源目录引用，**不含方法体或调用证明**。

## 2. 正向玩法数据链：event28 → 三条Action → 三个Logic槽

事件源`combat/global_battle_action_event_archive.bytes`，SHA256 `b48ed685eaaeef269a1bc4d4a27cb2a98be286d0cd4ce980b859edc6b69a8914`。ordinal28的外层tag offset=3602、正文offset=3605、257 B，record SHA256 `28b6708e98a993c92ec6884358dd6a1882b8682712a95f214186f1741d8f6c39`。本批从payload独立解析外层、record和f100扩展的wire边界、字段号、整数与原注释，未借用旧边表作解码器。

| 精确wire路径 | Action ID | 原行标签 | DDBL行偏移（十进制） | 后继Logic槽 / Logic行偏移 |
|---|---|---|---|---|
| `f100[0].f1[0]` | `3605853` | 【PVP天赋】振刀/吃花攻击额外怒气增长存在 | `396507` | `3631171` / `1089986` |
| `f100[0].f1[1]` | `3606009` | 【PVP天赋】纳元检查怒气大于89% | `408062` | `3631092` / `1089674` |
| `f100[0].f4[0]` | `3605940` | 【PVP天赋】振刀成功/吃花/击杀/抓受身后攻击获得怒气转化系数 1级 带计数器版本 | `403389` | `3631364` / `1090746` |

`f100.f1`的两值分别位于payload 3609、3614，`f100.f4`值位于3619；原`do:`注释分别把前两项放在前段、后一项放在后段。本批独立读DDBL的u32行ID、UTF-16标签、紧随字符串的u32槽，并校验行原字节与指纹。三个Logic行各自**只有4 B行ID**，没有函数名、参数schema或实现代码。不能把Logic ID当代码地址，也不能把前后注释认定为AND、短路、先后调用或条件执行语义。

这条链指向PVP天赋怒气相关附加事件，不是基础振刀判定窗口。它比名称搜索更强，因为有逐字节wire引用、表行与原注释相互核对；仍然只是数据层关联。

下一最小可复验动作：固定`f100`、`field3_low32=2614148375`及3个Logic ID，查可读的`GenBindingGlobalBattleActionEventArchive`字段定义与Logic-ID注册/分发表。必须取得实际成员定义/注册项或读取指令才能把f1/f4改名、连接消费函数；不得再做无目标的全ID扫描。

## 3. 精确的Reader/调用候选身份与缺口

下列都是既有`globalgamemanagers.assets`中的MonoScript元数据，不含方法体；两个同名`Leihuo.ReaderGlobalBattleActionEventArchive`是两个独立对象，尚未证明为什么重复。

| 脚本身份 | pathID | 文件偏移 | 程序集 | 当前7个序列化文件中的关联实例 |
|---|---|---|---|---|
| `ProtoBufUtils.GenBindingGlobalBattleActionEventArchive` | `1330` | `0x952e0` | `Assembly-CSharp.dll` | 0 |
| `BattleActionAssetGroup` | `5239` | `0x104ca8` | `Assembly-CSharp.dll` | 0 |
| `Gen_BattleAction_BinaryReader` | `9170` | `0x175038` | `XlsCode.dll` | 0 |
| `Gen_DoBattleAction` | `12541` | `0x1d5808` | `Assembly-CSharp.dll` | 0 |
| `GlobalBattleActionEventConfig` | `15597` | `0x22ce40` | `Assembly-CSharp.dll` | 0 |
| `Gen_DoBattleActionWithTarget` | `15960` | `0x237480` | `Assembly-CSharp.dll` | 0 |
| `Gen_BattleAction` | `17554` | `0x264b30` | `XlsCode.dll` | 0 |
| `Leihuo.ReaderGlobalBattleActionEventArchive` | `20009` | `0x2aa820` | `Assembly-CSharp.dll` | 0 |
| `Leihuo.ReaderGlobalBattleActionEventArchive` | `22788` | `0x2fa508` | `Assembly-CSharp.dll` | 0 |

下一最小可复验动作：优先固定`Gen_BattleAction_BinaryReader`（pathID9170）的真实Reader字段顺序，以及`Gen_DoBattleAction`/`Gen_DoBattleActionWithTarget`的可读定义或注册记录。先核对实际内容是否存在；MonoScript里记录`XlsCode.dll`不等于本地已取得该程序集的方法体。如果只剩元数据，这条路径应明确停在元数据边界。

## 已搜索与没有搜索的边界

- 旧输入/状态工作已完成set→state→animation的数据链接。全13,075个Action ID及701个Logic ID在flat状态组80,587个完整wire候选中的直接unsigned匹配为零；本批没有重复该扫描。
- 旧action-links的7个Action ID与5个Logic值在11个战斗归档、5个网络归档中直接varint/LE32/LE64和有界嵌套/packed候选均为零。这不是未引用或不存在的证明。
- 旧global-events全2041事件有6120个扩展整数与3474个Action ID关联，直接Logic匹配为零。73个field3值对45,984种类名CRC候选无命中，故不重复CRC猜测。
- 旧schema范围为549,450资源路径、128个payload/42,772,703 B、869个完整MB树、677个Reader/Binding候选；无descriptor/schema或候选实例。27个code-extension路径只完成分类，未解析其内容；本批不扩展到这些资源。
- 本批新增确认的是3个原CAB脚本PPtr/容器键、869完整树的目标PPtr阴性、event28的3条原字节链及9个具名元数据对象的实例阴性；**没有**新执行路径样例。
- 原生输入报告只确认UnityPlayer的`GetRawInputData`/`RegisterRawInputDevices`导入。SDL为32位PE，22个允许检查的模块没有SDL静态/延迟导入者；可读的SDL轮询链尚未接上64位主游戏。QPC字符串或CRT初始化引用不能补足动作消费函数。

## 复验与结果

运行一次：

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -X utf8 tools/game-research/input_consumer_leads_probe.py
```

结果`passed=true`，57项一致性检查；3配置、3脚本、1原AssetBundle独立复读；869个既有完整MB树PPtr核对；1事件/3Action/3Logic行原字节复核。每个输入都在处理后重新打开校验指纹，无输入变化。这里的passed只证明数据引用调查的一致性，不表示游戏执行验收通过。

- [结构化结果](../../artifacts/game-research/input-consumer-leads/summary.json)
- [完整输入指纹清单](../../artifacts/game-research/input-consumer-leads/inputs.json)
- [有界复验脚本](../../tools/game-research/input_consumer_leads_probe.py)
- 关联旧报告：[动作集合](state-sets.md)、[全局事件](global-events.md)、[字段定义调查](schema-research.md)、[原生输入边界](native-input.md)。

建议将下一阶段目标改为**真实字段读取或ID注册/分发的一条可核验边**。当前已有更直接的玩法数据证据；新增通用加载变体本身不能填补这个缺口。
