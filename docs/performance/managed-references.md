# 托管引用恢复与振刀表现数据链

更新于2026-10-23，第七阶段。全部输入来自先前已解CAB，未启动游戏、执行游戏DLL或改写安装目录。没有把表现配置当作判定算法。

## 三个早期读取失败对象的原因和修复

早期structured-probe保留三个完整性失败：ShockEffectConfig预计528字节只读192，ChainAimConfig预计21584字节只读19400，HitExtraVisualConfig预计2284字节只读1256。原始内嵌schema均含ManagedReferencesRegistry version=1；现用UnityPy 1.25.2只读取schema列出的第一条ReferencedObject，之后实际还有同格式重复记录。

本项目新增独立有界解析器，逐条读取实际类型三元组与StringPrimaryKey.value，直到完整Terminus标记，严格验证UTF-8、长度、四字节零填充、条数上限和对象EOF。类型格式有Unity官方TextDumper读取循环与终止条件的支持；解析器没有复制成游戏方法，也没有修改局部UnityPy依赖。[Unity官方源码](https://github.com/Unity-Technologies/UnityDataTools/blob/main/TextDumper/TextDumperTool.cs)；[UnityPy上游问题347](https://github.com/K0lb3/UnityPy/issues/347)。

3个对象现均消费到原始末尾：注册条数分别5、34、17，共56条；实际引用字段分别5、34、19，共58处。空类型记录没有value字节，仍占下标；空字符串、字符串“0”和空类型分开保存，不擅自归并。仅支持这些真实观察到的v1 StringPrimaryKey布局，不推广任意托管类或v2/v3。旧失败快照保持原样，新证据在managed-references目录单独保存。

## 振刀红光配置与动作数据

ShockEffectConfig.shockEffectList有5行，Id=1000..1004，Comment为空，ShockFx.id依次0..4，shockMatAnimList为空。类型树中的duration/timeMode字段没有非空本地实例，不补造持续时间。

对全部13075条BattleAction_Action按已验证字节语法读取，同一Logic候选3631144恰有下列5条，word_vector0的单元素与5个ShockEffectConfig.Id一致：

| Action ID | 静态标签 | 配置ID候选 | 实际托管键 | 归档中的路径 |
| --- | --- | --- | --- | --- |
| 3602451 | 通用地面振刀红光显示 | 1000 | `通用振刀红光3` | `battle/_common/fx_battle_male_blade_emptystep_back_03` |
| 3602463 | 双节棍地面振刀红光显示 | 1002 | `双节棍振刀红光3` | `battle/_common/fx_battle_male_nunchucks_emptystep_back_03` |
| 3602467 | 通用跳跃振刀红光显示 | 1001 | `通用振刀红光3跳跃` | `battle/_common/fx_battle_male_blade_emptystep_back_03` |
| 3602468 | 双节棍跳跃振刀红光显示 | 1003 | `双节棍振刀红光3跳跃` | `battle/_common/fx_battle_male_nunchucks_emptystep_back_03` |
| 3602557 | 【PVE】大佛振刀红光显示 | 1004 | `大佛振刀红光` | `battle/_common/fx_male_hero_monk_foxiang_emptystep_back_01` |

表中word_vector0和logic_id_candidate是研究别名，尚未恢复原列定义与执行方法。文本、分支与参数形成一致数据关联，状态为推断；不能升级成已恢复调用链。红光显示、可触发振刀、成功振刀和无敌的时点仍需实际消费者，不能互相替代。

## 特效键到资源索引

定向提取已有CAB内game_effect_table_set_archive，载荷503526字节、2378条记录，所有键的结构为记录f1.f100.f1的UTF-8文本。22个非空类型引用值中20个在归档精确找到；空字符串和字符串“0”未找到。全部20个目标都有资源路径索引，包括attack_parry→public/fx_battle_parry_001、attack_bounce→public/fx_battle_parry_002及上述5个红光键。

对全部2378条路径采用显式规则“assets/res/effect/ + casefold(路径 + .prefab)”得到2374条AppRes命中；4条未匹配保留，包括FadeIn/FadeOut的空路径与两个非空路径。资源路径命中不表示已经读出预制体或恢复其粒子/着色器行为。后续第八阶段已按其中7个键解析5个实际预制体，见[效果对象报告](parry-effects.md)，其余目标仍不自动计为完成。记录匿名字段3/4/5/6仍保留原wire与原始hex，不按数值猜时间；后续f3.f11的“架刀/拼刀”备注也另行记录。

另定向恢复ActorEffectConfig和LHYHResourceConfig共28705行DDBL容器。22个托管值直接与两表主键比较均为0；继续通过归档的字面路径，仅484条记录与LHYHResourceConfig_Effect的路径主键精确对应，1894条未对应，没有将此缺口抹平。这两份表没有新增完整逐列业务语法。主线累计17份DDBL表192758行容器证据，原有134092行完整字节语法数量未增加。

## 命中反馈与飞索配置

HitExtraVisualConfig含18条hitExtraVisualDatas、1条commonHitReactionParams、1条HitShakeCameraParams。hitResult=10实际引用attack_parry，12/13引用attack_bounce；15等分支含具名声音、visualType、applyTargetPos和offset。它们是表现选择的静态数据，不等于完整成功判定枚举。震屏rDuration=0.10000000149011612也不是振刀窗口。全部原字段、引用和对象偏移见JSON与开发参考。

ChainAimConfig含锁定Duration/半径/距离/曲线、风障反馈、材质反馈及普通/爆头血效。34个引用全部解析，blood_spike等真实键已连接特效路径。字段名没有证明时钟、秒/帧、运行时锁定分支、反弹算法或服务器权威性。

## 集中验证与复现

3个实际注册表逐条重新编码后与原始注册表段逐字节相等；独立按二进制字段重读5组Shock ID/引用下标；5个效果路径连接核验；16个合成边界案例通过，覆盖截断、错误版本、未知类型、非法UTF-8、非零填充、缺失终止、尾部字节、条数上限及越界引用。合成测试只验证研究工具，不是游戏行为证据。完整结果为validation.json。

```powershell
python -X utf8 tools/game-research/managed_reference_probe.py
python -X utf8 tools/game-research/effect_key_probe.py
python -X utf8 tools/game-research/effect_archive_probe.py
python -X utf8 tools/game-research/validate_managed_references.py
python -X utf8 tools/game-research/build_managed_reference.py
```

派生数据在ignored artifacts/game-research/managed-references。summary.json记录源CAB与原对象hash/offset、字段跨度、引用索引；各类JSON/raw.bin/schema分别保留；effect-archive.json保存全量键/路径和目标原字节。开发入口：[振刀表现配置](reference/index.html#entry=shock-effect-config)、[动作关联](reference/index.html#entry=shock-action-data-chain)。下一步可沿2374个明确资源路径点名后续实际效果对象，或继续寻找动作/命中消费者；核心执行、窗口与网络裁决仍未恢复。
