# 永劫无间定制动画资源索引

## 目标与范围

建立能按皮肤中文名、配置 ID、英雄专属描述或资源路径查找的本地目录，为玩家捏脸、皮肤、发型和单人/多人动画制作做准备。读取当前本机测试服，游戏安装只读；不以“索引里存在”代表“已适配可接单”。

## 2026-11-09 实施

- 已复核测试服 AppRes.info SHA256 仍为 `24929cc69424b84863808ac6b1a2d1cdbf771e2c0ff15ea71fd0afe7f847ac61`，可复用 2026-11-03 快照。
- 新增 `tools/game-research/skins/resource_catalog.py`。解析有明确边界的 bundle 目录，存资源路径与多标签；逐行哈希核验已经解码的配置，保留 ID、名称、原始字符串、源行偏移与来源哈希。
- 皮肤到资源的同名匹配明确标记为候选，不把图标命中当成完整模型绑定。资源路径的 hair/face/animation 标签仅用于发现，不当成发型或可用动作的数量。
- 生产状态独立记录：未导出、已有 Blender 外观交付，以及尚未验证的客户捏脸导入/人物动作。
- 已完成目录和查询模块，集中检查覆盖、SQLite 完整性、中文及 ID 查询；结果见下。

## 本轮完成结果

| 内容 | 数量及含义 |
|---|---|
| 资源路径 | 522352 条，逻辑路径无重复 |
| bundle | 16482 个，文件全部存在，大小与目录相符；未逐包读取全部 payload 做哈希 |
| 已核验配置 | 48 个表、14520 行 |
| 服装 | 1435 条 FashionBody 配置记录 |
| 武器皮肤 | 1455 条 WeaponSkin 配置记录 |
| 英雄配置 | 38 行，其中性别字段 female/male 各 17，未标记 4；不可直接当成 38 名已上线可捏脸英雄 |
| 发型/脸型/动画路径线索 | hair 12425、face 5646、animation 83160 条非互斥路径标签；含相关贴图/材质/元数据，绝非独立发型或可用动作数量 |
| 资源候选关联 | 7258 条精确 basename 匹配，仍需验证实际 Renderer/依赖绑定 |
| 既有 Blender 交付 | 妖刀姬 3400718、阔刀 2310486、云庆 3403513、链剑 2312127 共 4 项，人物自定义脸型及人体动作状态仍未标成可用 |

发现并排除了 `need_replace` 占坑引用带来的 488736 条无效候选膨胀；原始配置中该占坑文字仍保留作证据。同时排除 male/female/default 通用标识参与皮肤关联。

发型和捏脸业务表已定位路径：`hairconfig.bytes`、`hairitem.bytes`、`haireffect.bytes`、`hairhighlightdyeing.bytes`、`heroface.bytes`、`avatarface.bytes`，以及 avatar_face 相关归档。目前纳入全路径目录，未在本轮解码为完整发型商品/兼容关系表。

2026-11-09 胡桃专项适配已另行读取上述 6 张业务表，并定位 3400260“谪星·风之絮语”和神品发型“初樱绮梦”。已解码一份客户提供的版本 2 捏脸分享数据，迁移 328 对参数、恢复 103 骨架并编排 5 秒转头挥手动作；脸颈焊接和基础权重 -1 索引问题已修复。进度与逐项验收见 `kurumi-custom-animation.md`。这些专项结果尚未批量回写通用目录制作状态；不能据此宣称全部英雄、发型或游戏动作已适配。

完成 11 项集中检查：中文英雄专属描述查询、中文皮肤名查询、ID 查询、发型路径查询、空结果、SQLite 完整性、外键、占坑排除、资源路径唯一性、每条物品的制作状态完整性，以及未把人体动作标成可用。结果在 `artifacts/game-research/animation-resource-catalog/verification.json`。所有原始配置行已逐行核对哈希，源目录在构建前后指纹一致。

## 查询方式

```powershell
python tools/game-research/skins/resource_catalog.py --build
python tools/game-research/skins/resource_catalog.py --query 胡桃 --kind outfit
python tools/game-research/skins/resource_catalog.py --query 寂雪寒
python tools/game-research/skins/resource_catalog.py --query 3400718
python tools/game-research/skins/resource_catalog.py --query hair --limit 10
```

默认不带参数显示统计。查询只读 SQLite。索引构建先写独立临时库，完成后替换派生目录中的成品库；不更改原始提取物、游戏文件或用户 Blender 工程。

输出：`artifacts/game-research/animation-resource-catalog/resources.sqlite`、`summary.json`。

## 尚需落实的制作适配

1. 发型物品表的完整名称/ID、英雄及服装兼容关系；已存在路径索引不能替代该业务表。
2. 完整皮肤到 Actor/Renderer、模型、材质、贴图和骨架的逐套可信依赖关系；处理占坑和多形态。
3. 各英雄捏脸编辑权限及用户脸型数据的导入、匹配和定妆验收；妖刀姬星格妆发不等于通用自由捏脸已打通。
4. 动作名称、持续时间、骨架适配、重定向、表情与衣发稳定性；多人互动需额外记录接触点和穿插测试。
5. 正式服目录的独立快照和对比；目录版本变更时先刷新证据再增量更新。

商业制作库应逐项记录“已索引 / 已导出 / 材质可预览 / 人物动作可用 / 客户捏脸可用 / 多人交互通过”，避免把单个可渲染样例泛化到所有皮肤。
