# XLS 动作表格式恢复记录

本阶段只读离线研究 BattleAction、ComboConfig、HitAction，另选同包两份对照。三份目标的周期XOR转换、DDBL容器、行索引及行内字节语法已经恢复；5份验证样本合计27,048行通过容器边界和ID一致性校验，其中三份目标和一份对照共16,427行进一步通过完整行语法验证。尚未恢复原始字段名/业务类型、游戏reader方法或攻击/闪避/振刀执行函数。

## 1. 范围与来源

原先已解出的同一资源包包含500个TextAsset。本阶段不再解压新包，先读取两个点名对照的对象目录/大小，再仅提取BattleConditionDefines（15,580字节）与HitDamage（1,463,708字节）。三份目标参与候选规则恢复，两份对照不参与频率拟合。

源文件：`D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data\StreamingAssets\f\a\fab72152d7112058`。源包SHA-256：`06adbbe7740a65529d3c97549f2cb433b70a459c6c042928da5aeee0752f001f`。派生CAB：`artifacts\game-research\combat\fab72152d7112058\CAB-1bb1a21f2a4fdd434d44819c092abedd`，SHA-256：`90b644e9296010f71dbd17534bbd05ec6e776a5e97dd74701a30cbc48824d9f6`。

没有执行游戏或DLL，没有修改游戏安装目录，没有上传载荷。完整派生数据在ignored artifacts/game-research/xls-format；本报告只保留必要片段。

| 文件 | 原始字节 | key周期 | 用途 | 原始SHA-256 | 解后SHA-256 |
| --- | ---: | ---: | --- | --- | --- |
| BattleAction | 1,092,118 | 594 | 目标 | `1bf27833db1814882af79982d8071219a67a9e8f913bd78826c619ad8bdd97a9` | `eb5ebb6b65ed512c6776644727c1d2f439535c824b6556b89e9f01b4a6236af4` |
| ComboConfig | 50,456 | 591 | 目标 | `9cfab6b1de5191cc7a9e11ba3ca312e49e46f0c8e5431951d573c23efb46354a` | `c1887618bd2590f0434def2ca1a617786f41734e25e8d27680a28d5fb68254b8` |
| HitAction | 11,158 | 589 | 目标 | `876ff8efa72aac195d9ac93d531b24b07b6928eac6e8647ecea788fc232ae2ee` | `3e249f543d8c39934ad2d489115d510f0c1e0ce6eb41de904baf3b739d6f500c` |
| BattleConditionDefines | 15,580 | 602 | 独立对照 | `e99c3d49fc1dbbc0b98efa2c5067f9d29654609960ac4026dbebd28e8d6faadf` | `65e6e0d6f2b9b67de01b97eab666aa1b349938a2e729490cdb9ba8ae012224a4` |
| HitDamage | 1,463,708 | 591 | 独立对照 | `2e12c8111f86f8686a2d57762d3472b446224f4435914cc747f57ac54bd3032e` | `23e7635911e140e6dd1610711b54fd0504b39d1b324470312de8f01e7b2a59de` |

## 2. 共享周期掩码

最初只观察到表名附近局部可读字符。将三份载荷开头与各自表名ASCII逐字节XOR，可以共同得到DDBL、固定值1与名称长度。周期统计随后出现594、591、589；每个周期位置的众数提出了候选mask。三份各自恢复的中间575字节完全一致，首尾则分别是表名与原始长度的十进制表示。

```python
# 本项目研究脚本的真实解码逻辑；不是恢复出的游戏函数。
key = name.encode("ascii") + salt + str(len(data)).encode("ascii")
decoded = bytes(value ^ key[i % len(key)] for i, value in enumerate(data))
# salt 为 575 个 ASCII 字节，不是把 575 个十六进制字符再 hex-decode。
# 当前样本 salt SHA-256:
# abf2c7de1adf29146925708e39023c46e6d6b4950aa1a263d671a6fcd689bf86
```

575字节常量是ASCII字节本身，长度为奇数也不做hex-decode。完整常量留在本地shared-mask-constant.bin。候选恢复后冻结，用同一常量直接解两份独立对照；没有为对照重新求mask。

这条转换规则已由五份完整容器支持；它不是从游戏解码函数反编译出的源代码，也不保证其他版本继续使用相同常量。XOR自反性与输出看起来像文字都不是本次成功标准。

## 3. DDBL 容器布局与严格校验

```text
// 恢复的字节布局；名称是研究工具别名，不是原始C/C++定义。
file:
  byte[4] magic = "DDBL"
  u32le fixed_value = 1       // 暂称version，未恢复原始字段名
  u32le name_utf16_units
  byte[name_utf16_units*2] name_utf16le
  u32le directory_count
  repeat directory_count:
    u32le absolute_offset    // 相对解码后的完整载荷首字节
    u32le subtable_name_utf16_units
    byte[subtable_name_utf16_units*2] subtable_name_utf16le

nonzero_offset_subtable:
  u32le row_count
  u32le index_bytes          // 所有验证样本均等于 row_count*8
  repeat row_count:
    u32le row_id
    u32le row_bytes
  repeat row_count:
    byte[row_bytes] row      // 前4字节总与索引中的row_id一致

// HitDamage有2个offset=0的目录项：记录无载荷指向，未虚构空行块。
// 每个非零子表的末尾精确等于下个非零offset，最后一表精确抵达EOF。
```

数值均按little-endian读取。目录/行偏移以解码后的完整TextAsset载荷起点为0。转换不改变长度，所以相同载荷相对位置仍对应同一原始字节位置，但原始CAB中该位置保存的是掩码后的字节。

验证包括：严格UTF-16名称与外层TextAsset一致、目录首项与头尾衔接、非零子表偏移递增且有界、index_bytes=row_count×8、表内ID唯一、所有行首ID与索引相同、行长度求和恰好抵达下一表/EOF。无需额外整表压缩步骤即可解析该结构；这不说明每列内部都不存在编码或压缩。

HitDamage首次对照检查暴露了两个offset=0项。解析器已保留此变体，将其标为没有载荷指向，row_count为null；没有伪造不存在的空行块。13个非零子表覆盖全部数据。

| 文件/子表 | 解码偏移 | 行数 |
| --- | --- | ---: |
| BattleAction_Action | `0xc6` | 13075 |
| BattleAction_ActionGroup | `0x108872` | 6 |
| BattleAction_ActionLogic | `0x108932` | 701 |
| ComboConfig_Condition | `0x94` | 1112 |
| ComboConfig_ConditionLogic | `0xc190` | 56 |
| HitAction_Action | `0x7c` | 161 |
| HitAction_ActionLogic | `0x28f6` | 30 |
| BattleConditionDefines_SoulCondition | `0x8c` | 1286 |
| HitDamage_ActionDamage | `0x1a8` | 8328 |
| HitDamage_ActionGroup | `0x129e5e` | 120 |
| HitDamage_DamageAttenuationGroup | `0x12ae9a` | 23 |
| HitDamage_DamageTempProp | `0x0` | 零偏移，无载荷指向 |
| HitDamage_EndureLevelDefence | `0x0` | 零偏移，无载荷指向 |
| HitDamage_PVEDamage | `0x12b1dc` | 1668 |
| HitDamage_PVPVEDamage | `0x157674` | 482 |

三份目标共15,141行；两份对照另有11,907行。BattleAction_ActionLogic的701行均只有4字节ID；ComboConfig_ConditionLogic的56行均8字节；HitAction_ActionLogic有28行14字节、2行16字节。名称为Logic不意味着表里已经包含算法源码。

## 4. 可继续追踪的动作记录

BattleAction_Action全部13,075行都通过ID后长度前缀UTF-16字段的严格解析，并进一步恢复后续各字段的字节结构；工具别名不代表原始列名。下面七条是表中实际文本，不是菜单字符串搜索，也不是已恢复的执行方法。

| 行ID | UTF-16文本 | 解码载荷偏移 | 行字节 |
| ---: | --- | --- | ---: |
| 3601464 | 闪避消耗精力 | `0x20f57` | 64 |
| 3601719 | 振刀斩杀动作打击 | `0x233bb` | 46 |
| 3602451 | 通用地面振刀红光显示 | `0x2d508` | 58 |
| 3603790 | 检查“打闪避层不打无敌层”能否命中 | `0x3f970` | 72 |
| 3603800 | 检查【默认打击层】是否能够命中（即检查对方闪避、无敌层能否躲掉） | `0x3fbe8` | 102 |
| 3605426 | 李寻欢奥义特殊闪避开启化解判定 | `0x59857` | 68 |
| 3605427 | 李寻欢奥义特殊闪避关闭化解判定 | `0x5989b` | 68 |

例如3603790/3603800提供了打击层、闪避层和无敌层关系的定向入口，但具体位值、判定条件与调用时间仍未知。红光显示记录不能替代振刀生效时窗；李寻欢奥义的化解开关不能外推为通用闪避。完整七行bytes及每行SHA-256已写selected-records.json并收入参考库。

## 4.1 全行语法、Logic对应和条件表核验

```text
# 字节语法别名；不是游戏源类/字段名。word32仅表示32位bit模式。
text      := u32le utf16_units + utf16le[utf16_units]
nullable(T) := u8 flag; if flag==1: u32le count + T[count]; if flag==0: no payload
W := nullable(word32)
M := nullable(W)
S := nullable(text)

BattleAction_Action :=
  u32 id, text text0, u32 logic_id_candidate, word32 word0,
  W word_vector0, M word_matrix0, word32 word1,
  W word_vector1, M word_matrix1, text text1, S text_vector0, W word_vector2
BattleAction_ActionGroup := u32 id, text text0
BattleAction_ActionLogic := u32 id

ComboConfig_Condition :=
  u32 id, u32 logic_id_candidate, word32 word0,
  W word_vector0, M word_matrix0, W word_vector1, S text_vector0, u8 trailing_byte
ComboConfig_ConditionLogic := u32 id, word32 word0

HitAction_Action :=
  u32 id, u32 logic_id_candidate,
  W word_vector0, M word_matrix0, W word_vector1, S text_vector0, text text0
HitAction_ActionLogic := u32 id, text text0, word32 word0

BattleConditionDefines_SoulCondition := u32 id
# 每行均严格抵达索引给出的row_bytes末尾；保留None与空列表的区别。
# word32可能原本是整数/float/flags/引用等；这里不强制确定业务类型。
```

三份目标15,141行全部按以上语法精确抵达行尾，未使用跳过未知尾字节的方法。BattleConditionDefines_SoulCondition的1,286行也已完整验证，但它们仅含ID，没有可恢复的列字典或条件表达式。HitDamage在本阶段仅验证容器/索引，不声称逐列语法已恢复。

| 来源列 | 全部行 | 命中对应Logic表ID | 用到的不同ID |
| --- | ---: | ---: | ---: |
| BattleAction_Action / logic_id_candidate | 13,075 | 13,075 | 678 |
| ComboConfig_Condition / logic_id_candidate | 1,112 | 1,112 | 54 |
| HitAction_Action / logic_id_candidate | 161 | 161 | 30 |

BattleAction_Action的候选列紧跟text0；HitAction_Action和ComboConfig_Condition的候选列位于行内+4。ActionGroup的6行仅ID+文本，在文本后立即结束，没有Logic字段。

两条命中层检查记录3603790、3603800都对应Logic候选ID3631368，word0都为1，word_vector0分别为[14]和[1]。这给出真实参数差异，但尚不能把14/1定名为位掩码或层枚举。

HitAction_ActionLogic的短文本为s/c/cs，后续32位槽为0/1。字母不能未经执行代码证明就自动解释为server/client。字段slot中的可读字符串、整数和float外观都必须与消费者关联后才能获得业务含义。

## 5. 已完成与尚未完成

已完成：三表解码、七个目标子表的完整索引及行内字节语法、两个独立对照、源/解后/行三级指纹、动作文本/Logic数值对应与定向记录。

尚未完成：字段的原始业务名称/类型和枚举、Gen_*_BinaryReader方法体、行与动作状态的选择关系、读取消费条件、碰撞/网络权威链。行中的数字仍不能因为外观像float就解释成秒、毫秒、帧或判定窗口。

下一步应围绕明确行ID和对应生成reader继续：例如将3603790/3603800与已定位命中层对象/引用关联，核验该行各字节的列定义，再找读取逻辑。前一阶段的combat报告保留当时未知状态，新参考条目xls-*负责记录此次增量。

## 6. 复现与文件

```powershell
python -X utf8 tools/game-research/xls_probe.py --holdout-directory
python -X utf8 tools/game-research/xls_probe.py --include-holdouts
```

前提是上一阶段的固定原样三表、target-xls.json和同包派生CAB存在；脚本核验它们的hash。脚本不从游戏进程取数据、不调用DLL。本模块通过PATH调用 `C:\Program Files\Python312\python.exe`，本次集中验证再次实测为Python 3.12.10；这与其他模块的固定执行器分开记录，不将其写成未经本模块执行的3.12.14。点名TextAsset提取使用本地UnityPy 1.25.2；XOR和DDBL解析部分只依赖Python标准库。

- tools/game-research/xls_probe.py：研究工具源码，非游戏源码。
- artifacts/game-research/xls-format/format-summary.json：全部来源/解后指纹与验证摘要。
- raw/*.bytes / decoded/*.ddbl：固定原始副本及解后副本。
- *-index.json：每个子表所有行的ID、偏移、长度与hash。
- *-records.json：三目标及BattleConditionDefines全部行的逐字段字节offset/bytes/value；别名不等于原字段名。
- row-links.json：全部Logic候选数值对应与源字段偏移。
- holdout-directory.json：扩展到两份对照前的对象大小/位置。
- selected-records.json：七条定向动作记录。
- docs/performance/reference/entries-xls-format.json：API式参考条目与关联。

## 7. 集中反例与字段偏移验证

```powershell
python -X utf8 tools/game-research/xls_probe.py --validate-existing
```

此模式只读取已固定hash的decoded副本，在内存中构造反例，不重新解包、不调用DLL、不修改原样或解码载荷。此次19个案例通过：5份原样基线、12个应拒绝的损坏案例、1个真实零偏移变体和1个合法数值变更对照。另有3603790、3603800两条记录的字段偏移直接字节抽查。

12个反例覆盖：容器截断、容器尾随字节、异常名称长度、异常行数、索引字节数不符、重复索引ID、载荷ID与索引不符、行截断、行尾随字节、异常数组长度、非法可空标记，以及把有实际载荷的目录项改成零偏移。全部被解析器拒绝，具体错误保存在validation.json。HitDamage原有两个零偏移项仍被正确接受。

| 行ID | 字段 | decoded绝对偏移 | 直接读取的字节 | 解析值 |
| ---: | --- | --- | --- | --- |
| 3603790 | logic_id_candidate | `0x3f99a` | `08 69 37 00` | 3631368 |
| 3603790 | word0 | `0x3f99e` | `01 00 00 00` | 1 |
| 3603790 | word_vector0 | `0x3f9a2` | `01 01 00 00 00 0e 00 00 00` | flag=1，count=1，值[14] |
| 3603800 | logic_id_candidate | `0x3fc30` | `08 69 37 00` | 3631368 |
| 3603800 | word0 | `0x3fc34` | `01 00 00 00` | 1 |
| 3603800 | word_vector0 | `0x3fc38` | `01 01 00 00 00 01 00 00 00` | flag=1，count=1，值[1] |

这里的源文件为decoded/BattleAction.ddbl，SHA-256 `eb5ebb6b65ed512c6776644727c1d2f439535c824b6556b89e9f01b4a6236af4`。抽查直接从这些偏移取字节，以little-endian重新读取，并与字段输出逐一比较。

边界：保持结构合法的32位值变更仍可被语法解析器接受。本次将word0由1改为2作为对照，解析成功但行hash改变；因此不能声称语法能检测所有内容篡改或证明数值业务合法。固定文件hash负责识别内容变化，字段语法负责结构边界。

完整记录：`artifacts/game-research/xls-format/validation.json`，含实际sys.executable、完整sys.version、脚本hash、输入hash、每个反例及抽查字节。此次解释器为 `3.12.10 (tags/v3.12.10:0cc8128, Apr 8 2025, 12:21:36) [MSC v.1943 64 bit (AMD64)]`。
