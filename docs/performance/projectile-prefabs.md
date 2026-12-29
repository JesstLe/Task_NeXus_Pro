# 投射物碰撞对象与命中消费者定位

更新于2026-10-23，第六阶段。原始目录只读，没有启动游戏或执行游戏DLL。

## 本阶段结果

先前381条路径候选现在全部完成源包指纹、逐块解码、严格对象读取与名称确认。381个显式资源包合计9,592,832字节，424个数据块解出14,833,014字节，包含381份CAB（10,610,478字节）及3份resS。只有点名的包被解码，没有遍历全安装目录内容。

| 范围 | Cell配置 | 胶囊 | 球 | 碰撞组件引用 |
| --- | ---: | ---: | ---: | ---: |
| 前阶段FX预制体 | 8260 | 24711 | 469 | 25180 |
| 新增投射物/链箭 | 381 | 813 | 3 | 816 |
| 合并后固定归档覆盖 | 8641 | 25524 | 472 | 25996 |

两批prefabName无重复，其集合与已保存hit_runtime_collider_param_archive的8641个名字严格相等。这只闭合该归档的对象来源，不代表全游戏全部碰撞体、完整源码或执行链。大小写特殊的wp_crossbow_yingziwushi3Discgun_bullet，已经由CAB内真实Cell.prefabName精确确认，路径casefold不再是唯一证据。

## 字段和关联

新增816组中心、半径、局部位置、层位掩码、对象名和子对象标记与归档全量对应；813个胶囊的高度/方向相等。映射路径沿用[前阶段字段说明](collider-prefabs.md)。本批没有多轴旋转，六种顺序均可解释816组结果；乘法顺序区分仍依靠前阶段375个多轴样本，不能拿新样本重复声称独立证明。

归档f3低32位与f2 UTF-8 CRC32、f4与HitGroup命中名的8641次相等，复核了既有关联。f5有5个非空字符串，全部在HitGroup名字中找到；其原字段路径、偏移、原对象HitEventID/FriendHitEventID与sweep引用保存在coverage.json。5个真实Cell的两个EventID均为空，不能把f5命名成它们。尚不清楚额外命中名的选择、合并、执行先后和用途。

f10在8641条中恒为1；默认enabled相等不能确定它的业务语义。新增381个根没有CollideCellAgent，默认0不能独立确认FX分支中f6/f9的来源。Layer、局部几何和初始enabled都不提供世界空间范围、无敌或振刀时窗。

## 真实类型和链箭Sweep引用

380个根含RangeAttackAgent，另1个chain_arrow_base根含ChainAgent及ActorEnvironmentColliderCell。9份原生内嵌schema保存于projectile-prefabs/schemas，均从原对象重新生成核验。schema是序列化字段，不是完整C#类声明、方法签名、继承或执行代码。

RangeAttackAgent有RangeStatusAnimData数组animDatas、EnableRopeEffect、RopeEffectPath、RopeLinkNode、ropeAttachActorNode、AttachTransform与rangeAgentFxGroups；380个实例中animDatas及rangeAgentFxGroups均为空，3个启用了绳索效果配置。ChainAgent保存meshNode、HasShootInAnim、ChainEffectId、ShootInDistance、FastTransform、HitDataLayer。ShootInDistance=0.05000000074505806没有时间单位证据，不能称为50毫秒。

chain_arrow_base的Cell.sweepVolumeCollider指向真实SweepVolumeCollider（pathID=-3179878807451444047，CAB offset=14672）。其frameColliders实际类型为PPtr<$CapsuleCollider>数组，3个引用依序是Cell.hit_colliders中的[1,2,3]；ActorEnvironmentColliderCell.colliders则保存全部4个引用。归档同一配置的f5为空，否定了将f5解释成这个数组的候选映射。没有扫描体积算法、采样频率、刷新方法、激活条件或窗口证据，3个引用不能推成3帧。

## 消费者查找的实际范围

对381份CAB中的全部4186个MonoBehaviour完成严格读取。以下是实际实例类计数；包内对象范围不等于每个预制体根子树：

| 类 | 实例数 |
| --- | ---: |
| `PlayerColliderCell` | 381 |
| `RangeAgentFxGroup` | 523 |
| `PrefabLoader` | 864 |
| `ActorWeaponVisualCell` | 380 |
| `RangeAttackAgent` | 380 |
| `ActorPrefabInstance` | 858 |
| `WeaponTag` | 380 |
| `LXRendererAssistant` | 406 |
| `ParticleRibbon` | 7 |
| `LX22AudioTrigger` | 1 |
| `RandomMaterialVisual` | 2 |
| `ActorEnvironmentColliderCell` | 1 |
| `SweepVolumeCollider` | 1 |
| `ChainAgent` | 1 |
| `ObiParticleHandle` | 1 |

全部9272个HitGroup名与549450条已保存AppRes路径的basename作精确与casefold比较，均无同名结果；显式目录段/hitgroup/、/hit_group/、/hitdata/、/hit_data/、/hitconfig/也无匹配。已保存的1301条标准头脚本链接中没有所查目标类型实例。本批15个实际类中也没有目标HitGroup/BlockParry实例。这只排除指定查找表示和范围，不能证明消费者不在客户端、配置仅在服务端、原对象已删除或其他编码不存在。

globalgamemanagers.assets中定位了9个目标MonoScript，指纹与原字节范围均保留。以下偏移属于原始序列化资源，不是PE RVA或方法地址：

| 类型 | pathID | 对象offset |
| --- | --- | --- |
| `ProtoBufUtils.GenBindingHitGroupDataArchive` | `2930` | `0xc3008` |
| `.BlockParryAgent` | `8873` | `0x16c990` |
| `.HitDataGroupScriptableObject` | `10028` | `0x18d8e0` |
| `.BlockParryAgentManager` | `10637` | `0x19f020` |
| `Leihuo.ReaderHitGroupDataArchive` | `15724` | `0x2307d8` |
| `Leihuo.ReaderHitGroupDataArchive` | `18671` | `0x2845c8` |
| `.HitDataGroup` | `19160` | `0x292558` |
| `.Gen_BlockParryAgentPropDefine` | `21056` | `0x2c8940` |
| `.HitDataTagScriptableObject` | `22832` | `0x2fb9b0` |

Reader/Binding/Agent名称只证明类型身份，没有恢复对应读取器、振刀状态机或调用关系。继续研究需要同版本可读字段定义或明确消费者，不能将匿名float或片段终点直接贴上前摇/有效段/后摇。

## 集中验证和复现

本批765个源包/派生节点SHA256、9份schema重现、4个独立预制体样本的19项几何字节、链箭PPtr顺序及空f5反例、9个MonoScript原字节范围均通过。完整记录为validation.json；没有游戏运行、网络、时序或性能收益验收。研究工具函数名不冒充游戏原函数。

```powershell
python -X utf8 tools/game-research/projectile_prefab_probe.py --decode --analyze
python -X utf8 tools/game-research/analyze_projectile_evidence.py
python -X utf8 tools/game-research/validate_projectile_evidence.py
python -X utf8 tools/game-research/build_projectile_reference.py
```

完整派生数据在ignored artifacts/game-research/projectile-prefabs；summary.json记录全部源包/CAB完整指纹，prefab-cells.json保存381个Cell对象图，bundle-monobehaviours.json保存4186个具名实际实例，comparisons.json保留对应和失败假设，consumer-search.json记录查找边界与类型定位。另见[开发参考库](reference/index.html#entry=projectile-coverage)。攻击、闪避、振刀执行方法和准确窗口仍未恢复，完整目标保持进行中。
