# 碰撞预制体、真实类型树与wire字段恢复

2026-10-23。目标安装目录只读，本阶段未启动游戏、加载游戏DLL或运行游戏代码。

## 范围和直接对象关系

按AppRes精确前缀`assets/res/effect/fxattack/`及`.prefab`后缀，定位9个普通资源包、8,260个预制体。它们全部具备一个根PlayerColliderCell；其hit_colliders通过本地PPtr直接引用25,180个组件：24,711个CapsuleCollider、469个SphereCollider。共有61,573个对象按严格类型树完整读取，目标对象图错误为0。包内其他对象仅枚举类型/位置，未宣称全部解析。

| 包 | 原始字节 | 目标预制体 | 原始SHA256 |
| --- | ---: | ---: | --- |
| 5/e/5ecc7645085dafec | 454,656 | 1,000 | `d3a0e45431f7aa110dfd3f30bcea998e6ac9b81658b2b59f06c30a5e28a742b5` |
| 6/0/60d4d18034531eea | 405,504 | 998 | `a7c847600202e8f621ab29646356cacd9bc86b0f0f7efbd8a5cff9a0eee1e0f5` |
| 6/d/6ddb4bfdb6ad3f3a | 618,496 | 1,000 | `26a8c37b639f4a18eb8ca96563e4e4e4569d2a29ede20b7f4b019a7aa1009c3a` |
| 9/6/966f388d166ab1d0 | 135,168 | 262 | `46b6dfc0708dd98fd265cf000bd3a951372f1c4eb6c51a88cc6e0d95d96cdd85` |
| 9/8/98324fe1c509c523 | 405,504 | 1,000 | `0e80baf93822111dc23ba25f73d3ce67a2d17b02362f227c36abbc2facf0db06` |
| a/9/a9638811245cd210 | 421,888 | 1,000 | `4f31ef0f38921791e0dc48ccc8bfd095b0c5141b335fd525ba232b1665ca3af9` |
| b/2/b260447df451dfb5 | 438,272 | 1,000 | `73acaef8a8928c13633cbf29e684f1f02b537234537b10ec64e9bc7e9c9b9284` |
| d/f/dff6753b997499a7 | 475,136 | 1,000 | `6e41fea49e39d48317c04227b97a0d87a23af2c369b492491de55aa9f2ae792a` |
| f/a/faa68d2c1f01ca84 | 495,616 | 1,000 | `e6bd4b714a57e8bb68b5eb1d97c89f3bba291c8f9fade813e68990e0a9700e0e` |

原包累计3,850,240字节，派生CAB累计11,147,167字节。逐块LZ4、长度、4KiB零填充、索引MD5与文件末尾均校验；源/派生指纹和对象offset/pathID/raw hash保存于summary.json与prefab-cells.json。

## 真实类型、字段与引用

MonoScript确认PlayerColliderCell和CollideCellAgent属于Assembly-CSharp.dll。前者的真实类型树包含prefabName、bodyPartGroup、bodyBeAttackType、JustUseInActivity、moveAnchorOffset、HitEventID、FriendHitEventID、hit_colliders、sweepVolumeCollider和interactiveCollisionOverride；后者直接引用playerColliderCell、SimpleAnimation，另有EnableForceDumpColliderInfo及GenProxyHurtID。类型树来自资源内嵌数据，未生成IL2CPP替代schema。anim此前笼统称为Animator，现已按真实类型修正；完整引用及轨道见[后续动画报告](collider-animation.md)。

实际保存6份schema：PlayerColliderCell、CollideCellAgent、CapsuleCollider、SphereCollider、GameObject和Transform。类型树文字重读只统一换行符，另对保存文件字节hash复核；Windows的CRLF差异没有当作schema变化。字段类型和PPtr已取得，原C#方法、可见性与完整类源码未恢复。

## 与归档字段的对应

8,260个prefabName全部精确匹配hit_runtime_collider_param_archive的配置名；每条hit_colliders长度与归档重复字段长度都相等，再按原序号比较。wire路径中的n/i从0起；偏移属于提取后的wire载荷，CAB对象offset另存，两者不是PE RVA。

| wire路径 | 对应的具名字段或明确变换 | 样本数 |
| --- | --- | ---: |
| `f1[n].f1[i].f1` | CapsuleCollider=>0; SphereCollider=>1 | 25,180 |
| `f1[n].f1[i].f2/f3/f4` | Collider.m_Center.x/y/z | 25,180 |
| `f1[n].f1[i].f6` | Collider.m_Radius | 25,180 |
| `f1[n].f1[i].f7/f8` | CapsuleCollider.m_Height / m_Direction | 24,711 |
| `f1[n].f1[i].f9` | 1 << Collider所属GameObject.m_Layer | 25,180 |
| `f1[n].f1[i].f10` | Collider所属GameObject.m_Name | 25,180 |
| `f1[n].f1[i].f11` | Collider所属GameObject与Cell根GameObject不同 | 25,180 |
| `f1[n].f1[i].f12.f1/f2/f3` | Transform.m_LocalPosition.x/y/z | 25,180 |

中心、半径、高度、方向和位置均保留原始float32或整数位模式比较。来源值有辨识力：半径154种、高度470种、方向3种，中心各轴分别669/373/893种值。数据对应不是仅靠全部为零的巧合。

外层f7与PlayerColliderCell.bodyPartGroup、f6与CollideCellAgent.EnableForceDumpColliderInfo、f9与GenProxyHurtID均8260/8260相等；GenProxyHurtID实际有15种值。外层f11子消息的6项interactiveCollisionOverride字段也全量相等，各字段都有多个取值。原Reader尚未取得，因此业务字段命名关联标为推断，原始名称/类型树及数值相等本身是观察事实。

## 旋转与已否定假设

子消息f12是局部位置的三分量，25,180组逐字节相等。f13的三分量按角度转换为轴四元数，乘法表达式qY*qX*qZ与全部局部Quaternion等价（归一化并允许q/-q；最大单分量阈值1e-5，实测最大约1.39e-7）。375个多轴样本全通过，其余5种顺序各有反例。该表示由全量数学比对支持，不冒充已恢复的导出函数。

最初把f12当Euler或把f13当位置，都有反例，记录在rejected-hypotheses.json。把f11当Collider.m_Enabled有3,706个反例；它与“Collider所属GameObject不同于Cell根GameObject”的布尔值全量对应。把外层f6当bodyBeAttackType有846个反例，正确的具名来源关联为EnableForceDumpColliderInfo；外层f9与JustUseInActivity也有28个反例。所有失败结果保留，不能因多数默认零相等就认定schema。

## 范围和时间的缺口

这些是静态局部尺寸、中心和姿态，不保证运行时世界范围或以米计量。父级缩放、动画、位置更新、启用/失效、覆盖、网络校正仍需消费者。Layer索引14、位掩码16384和BattleAction里的14/1来自不同字段域；没有消费代码，不能将它们等同为闪避/无敌层规则。

第四阶段结束时，归档其余381个配置名各找到一个预制体路径：380个精确basename，1个`wp_crossbow_yingziwushi3Discgun_bullet`仅由casefold匹配到路径，当时尚未读包或核验对象。后续第六阶段已全部解出381个实际Cell及816个碰撞引用，大小写特殊候选也由真实prefabName确认，两批合并严格覆盖固定8641条归档集合，见[投射物后续报告](projectile-prefabs.md)。本页保留8260个FX对象的独立范围。动画支路见[第五阶段报告](collider-animation.md)；实际消费者和有效窗口仍缺失。

## 集中验证与复现

本批18个源包/CAB指纹通过；6份schema从原对象重新生成文本并验证保存文件hash；airattack的两个非对称胶囊体独立读对象后，4项半径/高度字节与wire位置吻合。另核验21组完整对应关系具有多个原生取值，以及375个多轴旋转的顺序区分。报告为validation.json。没有真实游戏、世界空间或时间验收。

```powershell
python -X utf8 tools/game-research/collider_prefab_probe.py --discover
python -X utf8 tools/game-research/collider_prefab_probe.py --decode --analyze
python -X utf8 tools/game-research/compare_collider_archive.py
python -X utf8 tools/game-research/collider_schema_probe.py
python -X utf8 tools/game-research/validate_collider_evidence.py
python -X utf8 tools/game-research/build_collider_reference.py
```

完整派生数据位于ignored artifacts/game-research/collider-prefabs；可检索条目见[开发参考库](reference/index.html#entry=collider-prefab-scope)。PlayerColliderCell等是真实类型名，脚本函数名是本项目研究工具；运行时执行方法与精确判定窗口继续保留缺口。
