# 动作与碰撞 proto 字段定义调查

本轮没有恢复能把动作/碰撞载荷的 wire 字段编号连接到业务字段名、类型和单位的 schema。已完成的是有边界的阴性检查：128 份现有载荷、869 个完整解析的 MonoBehaviour、生成 Reader/GenBinding 元数据与 AppRes 资源路径。没有从这些结果补造攻击、闪避、振刀或服务端判定代码。

研究工具：[`schema_probe.py`](../../tools/game-research/schema_probe.py)。参考库条目为 `schema-search-scope`、`schema-wire-not-definition`、`schema-generated-reader-gap`。本轮输出固定在被 Git 忽略的 `artifacts/game-research/schema/`，没有改写安装文件，也没有加载或执行游戏 DLL。

## 已检查范围与结果

| 范围 | 实际覆盖 | 结果及不能推出的结论 |
| --- | --- | --- |
| AppRes 路径索引 | 549,450 条路径 | `.proto`、descriptor/schema/protobuf、binding/serializ/binaryreader、明确 field 定义名称均 0 命中。只证明路径筛查结果，不能排除无关命名的资源。 |
| proto 小配置 CAB | 112 个 TextAsset，全部既有原样载荷 | 顶层 wire 完整消费；没有可识别的描述符或 `.proto` 文本。配置值可读不等于字段定义已恢复。 |
| 已提取 archive | 11 个动作/状态 archive、5 个命中/碰撞 archive | 顶层 wire 完整消费；没有可识别的描述符或 schema 文本标记。 |
| 全部上述载荷 | 128 份、42,772,703 字节 | 检查完整载荷及可按 wire 解析的 length-delimited 子节点，最大深度 8、每载荷最多 1,000,000 节点；最终没有输入触及任一上限。 |
| 已成功解析的自定义对象 | gameplay CAB 内 869 个 MonoBehaviour 的完整字段树 | 没有 descriptor/schema/fieldNumber/fieldName/fieldType/protoMember 命名字段。已有 InputConfig/ActionBreakQueue 等 Unity 字段仍有效，但没有到 proto 字段号的映射证据。 |
| 类型线索 | 677 个候选 MonoScript，含 491 个 `Gen_*_BinaryReader` 和 142 个 `GenBinding*` | 只包含标准 MonoScript 元数据。在当前 7 个序列化文件的 MonoBehaviour 引用中，候选实例数为 0；不能推断运行时不会实例化这些类。 |
| 输入完整性 | 原报告中的 5 个根级资源和 2 个派生 CAB | SHA-256 与既有取证报告一致；112 个导出载荷也逐个与其记录指纹核对。 |

其他 27 条文本/代码扩展名路径主要为字幕、字体/图集配置、泰文词典、第三方控制台文件，以及资源/数据配置版本名称。本轮仅按路径分类，没有解包这些文件，因而没有把它们认定为“不含 schema”。未据此盲目扩展扫描新包。

## 描述符检查方法

Protocol Buffers 的普通消息不自带完整类型描述；描述符是另外一种数据结构，官方可由编译器输出 `FileDescriptorSet`。因此，本工具不会把“能被 protobuf/wire 解析”当作恢复字段定义的证据。[官方说明](https://protobuf.dev/programming-guides/techniques/#self-describing-messages)

探针依据官方 [`descriptor.proto`](https://github.com/protocolbuffers/protobuf/blob/main/src/google/protobuf/descriptor.proto) 检查可识别的 `FileDescriptorProto` 与 `DescriptorProto` 候选：合法名字、非空字段声明，以及声明中的名称、编号和类型/类型名。`FileDescriptorSet` 的每个 file 子节点也会进入检查。候选若存在仍需独立核对来源和实际消费者；本轮候选数为 0。

这不是完整 protobuf 编译器。检测不覆盖仅声明 enum/service/空 message 的描述符、任意非 wire 包装、压缩/加密块或完全自定义格式。普通 wire 检查仅支持类型 0/1/2/5；其子块可能是字符串或 packed 数据，不能因为也可被当成消息解析就指定实际类型。未恢复 schema 时，varint 的有符号性、ZigZag、枚举，fixed32/64 的数值解释，以及时间/距离单位均未确定。[官方 wire 类型说明](https://protobuf.dev/programming-guides/encoding/)

检查同一字节只确定结构边界，不把“字段 3 是 fixed32”改写为“字段 3 是闪避无敌时间”。源码中的正例描述符由本项目自造，仅用来校验探针能识别描述符；另有普通数据反例和截断长度反例，三项都通过。它们不是游戏证据。

## 生成 Reader 与下一入口

以下偏移均为原始 `globalgamemanagers.assets` 文件偏移，源文件 SHA-256 为 `45e161048374e3d572984316edb37ab49fdf6fbf23f71d5ff4953012f6bc50b2`。它们是 MonoScript 对象，不是方法体地址或 IL2CPP RVA。

| 类名 | PathID | 文件偏移 | 程序集引用 |
| --- | --- | --- | --- |
| `Gen_ComboConfig_BinaryReader` | 878 | `0x88198` | `XlsCode.dll` |
| `Gen_BattleAction_BinaryReader` | 9170 | `0x175038` | `XlsCode.dll` |
| `Gen_HitAction_BinaryReader` | 16681 | `0x24bc98` | `XlsCode.dll` |
| `GenBindingCharacterStereoDodgeConfigArchive` | 553 | `0x7ed78` | `Assembly-CSharp.dll` |
| `GenBindingGlobalBattleActionEventArchive` | 1330 | `0x952e0` | `Assembly-CSharp.dll` |
| `GenBindingHitRuntimeColliderParamArchive` | 4057 | `0xe2f50` | `Assembly-CSharp.dll` |
| `GenBindingDynamicServerHitConfigArchive` | 9597 | `0x1814c0` | `Assembly-CSharp.dll` |
| `GenBindingChargeActionTransParamArchive` | 18876 | `0x28a380` | `Assembly-CSharp.dll` |
| `GenBindingComboGraphArchive` | 19416 | `0x299aa0` | `Assembly-CSharp.dll` |

前三个 Reader 与另一路已恢复的 DDBL 表容器名称吻合，是下一步查找逐列解码实现的入口；这仍是名称关联，尚未证明具体表由这些类消费。见 [`xls-format.md`](xls-format.md) 的容器证据与列 schema 缺口。

GenBinding 与已导出 archive 名称相近，只能建立待核验关联。`ProtoBufUtils` 命名空间、`Google.Protobuf.Reflection.FileDescriptor` / `FieldDescriptor` 类型的存在也不提供某个游戏消息的具体字段声明。程序集引用名不证明安装目录中存在同名可读 DLL，更不证明取得了服务端源码。

接下来需要以下任一种新证据，才能从 wire 编号推进到语义：生成 Reader/GenBinding 的真实静态方法体或静态字段、对应消息生成代码/反射初始化数据、明确描述符载荷，或可核验的字段绑定字典。当前范围内没有这些证据。无需重扫同一批类型名；获得新的内容来源后再扩展。

## 复现与产物

```powershell
python tools/game-research/schema_probe.py
```

使用 Python 3 的标准库即可；不新增解析依赖。脚本读取既有结构报告、载荷和路径索引，复核已解析源文件指纹，不重新解包 CAB。

- `summary.json`：运行版本、探针/输入指纹、检查数量、上限、结果和自造校验。
- `payloads.json`：每份载荷的路径、哈希、wire 字段编号计数、描述符候选与实际扫描节点数。
- `paths.json`：筛查表达式、命中路径与索引偏移；目录命中不冒充内容解析。
- `scripts.json`：候选类的精确对象位置、标准字段和当前范围内的 PPtr 引用结果。
- `object-fields.json`：869 个完整对象的字段名检查结果及对应结构转储文件。

本轮另修正 `structured_probe.py` 的摘要限制文字，按文件列出内嵌类型树和 MonoBehaviour 解析状态，仅运行 `--summarize-only`。根级文件无自定义类型树与两个 CAB 有类型树的事实现已分开表述；原始 `structured-probe.json` 取证结果没有重跑或改写。
