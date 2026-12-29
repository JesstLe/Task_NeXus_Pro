# 蓝梦与拳刃新谪星候选调查

日期：2026-10-23。游戏目录只读；派生输出仅 `artifacts/game-research/chain-sword-star/new-stars/`。

## 当前结论

**确认存在：** 安装包中有一个内部名称为 `LX22/Effect/Character/Mutatable/ch_ornament_lanmeng_s_zhexingweiba` 的实际 Unity Shader 对象，已导出原始字节和可读类型树。这比索引关键词更强：完整逻辑路径、实际对象内部名、pathID、对象范围均对应。

**尚未确认：** 这个 Shader 对应哪款蓝梦新谪星、完整模型与贴图是否已包含、正式名称及上线状态。已成功读取全部 453 条索引内蓝梦相关材质，没有材质通过同 CAB/pathID 直接引用它。这个结论只覆盖明确的 `lanmeng` 材质路径范围，不能据此声称整个客户端不存在引用。

**拳刃仍是未确认：** 资源索引具有多个 punch 家族，但没有直接 zhexing/明确新谪星配置链。`qilin` 是现有麒麟魄、`zhenmo` 是现有叩心的资源家族，不应当作新谪星交付。`fcalw/fclaw` 不能凭 claw 字面当作拳刃。此次不导出这些旧家族冒充新目标。

## 导出的实际 Shader

逻辑路径：

`assets/1stparty/packageext/shadergraph/shaders/effect/character/mutatable/ch_ornament_lanmeng_s_zhexingweiba.shadergraph`

| 字段 | 值 |
|---|---|
| 源包 | `5/b/5b3ef4d003274edb` |
| 源文件长度 | 303,083,520 bytes |
| 源 SHA256 | `9a9031ade522512cb1cf9a32cbe7bc9afa630ffccfe45693c8884f579d00f5e4` |
| CAB | `CAB-9fccbd5598a9de4edd5c3477ae34ca13` |
| CAB 全长 | 659,712,772 bytes |
| 对象类型 | Shader |
| pathID | `8556679408887837704` |
| CAB 对象字节偏移 | 516,815,568 |
| 对象字节数 | 182,572 |
| 原始对象 SHA256 | `3c227c8c39aae94ff44c8b529aa90b31c8727f8e499eec25b529b42f1a628426` |

派生文件：

- `new-stars/exact-objects/ch_ornament_lanmeng_s_zhexingweiba__8556679408887837704.bin`
- `new-stars/exact-objects/ch_ornament_lanmeng_s_zhexingweiba__8556679408887837704.json`
- `new-stars/exact-objects/manifest.json`
- `new-stars/exact-objects/lazy-block-audit.json`
- `new-stars/shader-summary.json`

类型树中存在 25 个材质参数，包括 `_MainTex`（Hair ID Texture）、`_PatternMaskTexture`（Pattern Mask Atlas）和颜色/法线参数。它是客户端序列化的编译后 Shader 资源，不是原始 ShaderGraph 工程或完整可复编译源码。

唯一 `m_Dependencies` 指向同 CAB 的 pathID `6034231041006315562`。已独立读取，其内部名为 `Hidden/Shader Graph/FallbackError`，是通用回退 Shader，并非皮肤模型依赖。该依赖 CAB 偏移 160,605,528，2,832 bytes，SHA256 `3374e9563deb140d3c506e7682c7298f57c5d0e7e33c35e47c2dc8deaaafa67e`；见 `shader-dependency-evidence.json`。

## 材质引用核查

范围为 AppRes 索引中完整路径包含 `lanmeng` 且以 `.mat` 结尾的 453 条路径，分布在 72 个包。只解析这些明确的 Material 对象，比较 `m_Shader` 的 CAB 与 pathID，不执行 Shader、不跟随任意外部依赖。

- 成功：72 包、453 条材质；直接引用命中 0。
- 未解析：0 包、0 条材质。此前 11 包、30 条材质的头部变体已完成有界补跑。
- 已成功核查的蓝梦主角色包包含 188 条材质，未命中该 Shader。
- 成功范围累计按需解压 28,228,864 bytes；未解出整包。
- 候选路径集合与实际读取集合完全一致；全部对象范围均位于对应 CAB 内。

完整结果为 `new-stars/shader-reference-audit.json`。头部变体补跑前的结果保留为 `shader-reference-audit-before-header-variation.json`。补跑明确支持两种长度关系：`declared_total = source_size + 30`，或压缩目录不超过 4 KiB 时 `declared_total = source_size + 30 - directory_zero_padding`。后一种声明长度未计入目录的零填充；目录、每块压缩/解压边界、零填充、文件末端以及索引 MD5 和源 SHA256 检查继续保留。11 个原失败包全部满足后一关系，不需要忽略长度校验。

## 候选目录与 ss1 线索

已核验索引中的 5,493 条 `lanmeng|punch|fcalw|fclaw` 路径属于 487 个包；每条保留 AppRes 解压 data 偏移、包名和源长度。`candidate-paths.json` 与 `candidate-bundles.json` 是候选目录，不是谪星确认清单。

`lanmeng-ss1-xinghua-candidates.json` 单列 51 条同时明确属于蓝梦的 ss1/xinghua 路径：

| 包 | 源长度 | 线索 |
|---|---:|---|
| `5/8/589302f25ec7b3dd` | 9,101,312 | 花朵/xinghua/plane04 骨架 |
| `5/b/5b3ef4d003274edb` | 303,083,520 | `lx22standardcharacterclothlanmengss1.shader` |
| `5/c/5c851bafca6c83f7` | 91,066,368 | xinghua 特效与状态动画 |
| `7/0/703bf5d2127b0f95` | 4,919,296 | ss1 过场花朵模型、六张贴图和过场特效 |
| `7/0/70f8fc181cbfd91c` | 398,721,024 | 花瓣/莲子过场模型 |
| `8/b/8b85161a4bc2dc45` | 70,086,656 | ss1 展示过场与预设角色 |

没有在这些已定位路径中找到与谪星尾巴 Shader 直接连接的主衣服/尾巴模型。因此这些过场道具保留候选清单，没有导出冒充用户要找的新谪星本体。`xinghua` 宽泛子串还会命中其他英雄的 `xinghuan`（星环）等资源，已排除这种纯相似字串污染。

配置协作结果见同目录名称证据报告及 `names/`：蓝梦 3402734 是品质 5 占坑，但当前 ActorTemp→ActorVisualPart 仍落到通用 `ch_f_lanmeng_lv_b0`；RareSkin 主表 33 条未提供蓝梦 34027xx 或拳刃 23130xx 的确定关联。故没有导出通用 b0 当作新皮肤。

## 实现、验证与复现

`tools/game-research/skins/star_assets.py` 实现：

- 复用已有索引与容器研究，重验 AppRes 与索引 SHA256。
- 先检查块目录及总解压量，再用只读 seek/read 虚拟 CAB 按需解压；LZ4 缓存上限 8 MiB，单次读取上限 16 MiB，累计解压工作量上限 128 MiB。
- 目标 Shader 的 659.7 MB CAB 实际仅解压 706,864 bytes、6 个块。原文件偏移、块长及解压块 SHA256 保存在审计中。
- 使用 `env.file.container` 和当前文件对象表，不调用会自动解析 preload 并查找其他文件的 `env.container`；同时阻断 `SerializedFile.load_dependencies` 与 `Environment.find_file`。
- 初次材质核查触发 UnityPy 自动 preload 路径后已中止并修复；最终 72 包结果来自限制完善后的重跑，未沿用不完整结果。

集中验证记录为 `new-stars/verification.json`：目标原始对象长度和 SHA256 一致、类型树内部名与逻辑路径一致、453 条路径与 72 包覆盖完整、所有对象范围均位于对应 CAB 内。`shader-summary.json` 同步记录了最终计数。安装文件保持只读；没有启动游戏、修改安装文件或执行游戏 DLL/Shader。

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/star_assets.py --discover

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/star_assets.py --inspect-bundle 5/b/5b3ef4d003274edb --pattern zhexingweiba --logical assets/1stparty/packageext/shadergraph/shaders/effect/character/mutatable/ch_ornament_lanmeng_s_zhexingweiba.shadergraph

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/star_assets.py --find-shader-ref 8556679408887837704 --pattern lanmeng
```

本轮在已定义范围完成后收束。仍待完成的是具体皮肤名称/ID/稀有度/上线状态的直接证据，以及与目标谪星 Shader 直接连接的模型/贴图链；没有用候选数量替代这些确认。

## 2026-10-23 扩大英雄及武器范围

用户取消“仅蓝梦和拳刃”的假设限制。新增 `material_reference_scan.py`，按实际 Material 对象扫描，不再只看资源路径名。第一阶段覆盖英雄主体、挂饰和武器的3781个包、37397个Material对象，包含FBX内嵌但没有独立索引路径的材质；0个失败。594个材质命中已定位的可变外观Shader集合，但仍没有蓝梦 `zhexingweiba` Shader的直接材质引用。该阶段范围外仍有共享/场景/效果包，正在扩大检查，不能将阶段结果概括为全客户端不存在。

同时核对 RareSkinPreview 112行、Variation 111行、CaptureConfig 6行和ColorfulSkin 58行。已命名的30条谪星时装/武器全部包含在已解析的33条RareSkin主记录中，没有发现名字为谪星但主表遗漏的另一条时装/武器记录。该结论不覆盖未命名占坑资源、服务器配置或后续更新。

扩展检索单列了配置末端的两个非蓝梦/拳刃目标：RareSkin1031→横刀2312046“谪星·泣珠痕”（资源族 `hengdao_shenhai`），RareSkin1032→时装3401652“谪星·夜影浮香”，文本明确“殷紫萍专属”。横刀具有展示prefab、网格asset、鲛人FBX和炼形rule路径；殷紫萍该行的ActorTemp1210944却仍落到 `ch_f_jiantianshi_lv_s6_billboard` 等占坑部件。不能仅凭行号靠后就称为本次未上架新款，也不能用该billboard冒充时装主体。

磁盘的16247个资源包与当前索引包名集合完全一致，没有发现未编入AppRes的额外散落包。证据在 `yunqing/unindexed-bundles.json` 及材质扫描审计；全量扫描完成后追加最终结果。

## 全量扫描完成

16247包、84885个Material对象已查完，最终0失败。在95个已定位的可变外观/云庆ss0目标Shader中，92个找到实际材质使用者，3个没有找到：蓝梦 `ch_ornament_lanmeng_s_zhexingweiba` 和两个通用Shader `cloth_mask2_oxide_wear_opaque`、`crystal_mask2_periodic2_transparent`。蓝梦这一条是未匹配项中唯一带具体角色语义的Shader，但这仍只能作为预埋线索，不能替代完整模型、具体皮肤身份和是否属于本次未上架新款的证明。

扩大范围后，没有找到另一条可直接确认的未上架英雄/武器谪星链。横刀“谪星·泣珠痕”和殷紫萍“谪星·夜影浮香”保存为配置候选，不以编号靠后宣称新品；蓝梦与拳刃原目标也没有被这些候选替换。全量实际材质名称中包含拳刃家族的条目亦已回查，没有额外发现独立索引遗漏的同名嵌入材质；通用材质或运行时创建材质不在该命名推论内。

最终使用统计、未使用Shader和限制记录于 `material-scan/global-summary.json`。当前仍缺的是目标完整主体与材质的实际引用；后续应优先对新增/变化的资源或配置做差异追踪，避免把同一快照的重复全扫当作新进展。

## 部件预览期间的追加追踪

为补充Material扫描之外的运行时引用线索，新增 `followup_skin_references.py`，仅检查已明确选择的星宿尾巴、蓝兔尾巴和蓝梦ss1杏花展示三个prefab层级。共201个对象，包含16个MonoBehaviour，未在原始对象字节内命中目标谪星尾巴Shader的64位对象ID，也没有命中zhexing/RareSkin/Shader字符串。杏花展示有1个MonoBehaviour缺少引用类型树，已保留失败记录；没有把这部分声称为完整解析。

这是三个具体层级内的限定检查，不排除外部配置、其他prefab、间接引用或运行时创建材质。当前没有新增可确认的完整新谪星模型。证据为 `new-stars/prefab-runtime-followup.json`；游戏文件保持只读。
