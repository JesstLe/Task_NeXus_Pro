# 状态集合算法重建、位图与输入配置连接

更新于2026-10-23，第十阶段。复用3份已解载荷，原始目录只读，不运行游戏或执行DLL。以下算法是本项目离线数据重建，不冒充反编译的原生方法。

## 全量关系重建

all_flat_playable_animators_archive有36个动作组、57774条状态记录和23092个不同状态hash。anim_state_set_archive保存2327个集合定义、20007条状态到集合关系，合计683610条成员关系。animation_info_archive提供实际64位动画ID与名称。

按保存数据推断的字段别名如下，不是取得了原C#声明：定义f1=set_hash、f2=直接状态、f3=字段2标签/分组hash（旧研究别名short_hash）、f4=引用集合、f5=flat子记录索引选择、f6=排除状态。候选规则为：合并直接状态和按f5索引筛选的f3标签分组状态，处理排除，再求引用集合并集的不动点。2轮结果改变、第3轮检查稳定，全部2327个定义与保存关系完全一致，683610条成员没有差异；空集合也保留。

消融核对：不合并引用集合仅2181个定义相等；不展开标签分组仅1563个相等，排除了只靠直接列表或简单反向索引解释全部关系。每个输入定义、原位置/hash、输出集合与完整操作代码均已保存。

排除在引用并集前或后两种公式都在当前快照达到2327/2327。合成反例证明两种公式在其他数据上可以产生不同结果，因此原程序的精确求值顺序仍未知；没有因为一个公式可用就称其为原始实现。实际循环、容器、生成/加载时机及运行时消费函数均未恢复。

## 保存位图的精确等价

归档根f4提供451个集合hash的有序索引；根f3保存20007行、每行15个32位词。对每个索引i，用word=i//32、mask=1<<(i%32)编译其成员关系，全部300105个保存词相等。最后一个词只使用3位，剩余29位均为0。索引顺序直接沿用载荷，不按hash排序。

这451项只覆盖2327个集合的一部分，其他1876项没有该索引；无索引返回None，不能当False。离线完整集合路径与保存位图路径分别提供，未声称原游戏使用相同Python查询、内存布局或更新方式。

## 状态到动画ID

57774条flat状态中4834个f6为0，其他52940个全部精确匹配animation_info_archive的64位ID；节点f7.f9中4856个为0，17025个非零引用全部匹配。原ID保存为十进制字符串，避免JavaScript数字精度损失。

归档根f5的964个标签分组分组与flat数据有963组完全一致；short_hash=3155022568的保存组仅有2059121813，flat另有1233988443，差异未抹平。这些辅助分组不替代模型的实际按索引展开。没有从引用关系推定BlendTree混合方程或播放状态机实现。

另按全部13075个Action和701个Logic ID，对36组flat数据的80587个完整wire候选节点定位，直接unsigned整数匹配为0，最大深度12、每组250000节点界限未触及。该阴性结果只针对此载荷及表示；与前阶段全局事件的6120个正关联范围不同。

## 接回实际输入配置

ActionBreakQueueConfig.checkStateInfo.setHash实际值-1179861089，按同一32位原位模式为3115106207，命中集合定义并得到44个状态，可连接common_dodge_back/front/left/right等真实动画名。这个集合没有451项位图索引，所以只能在本离线快照用显式集合查询，不能硬套一个位位置。

这建立了具名输入配置→集合hash→实际状态→动画ID/名称的数据链，没有证明44个状态都允许振刀取消，或某个分支当前启用。原DiffAttackShockEnable、QuickShockConfig、interval及缓存字段原样保留，没有改称实际有效窗口或性能收益。

CrossStateInputCacheConfig的19项配置中，30个非零StateFrom/StateTo字段全部连接flat状态；8个TagFrom/TagTo字段单独处理。第十一阶段补充发现8项全部匹配flat f2，另一个ForceBowHoldOverride对象的2个TagRaw也全部匹配f2；f2的short_hash仅为旧研究别名，不是取得了shortNameHash声明。其中1个Tag值还与f1状态hash重合，不能混用两个字段域。上述代码块保留第十阶段仅按f1检索的历史结果；新连接见[状态/标签域](reference/index.html#entry=state-tag-domains)。KeepCacheType、KeepCacheMaxTime和事件消费规则尚需代码。

```powershell
python -X utf8 tools/game-research/state_set_probe.py --set-hash -1179861089 --state-hash 88990524
```

该命令查询同版本静态快照：重建成员关系为true，stored_bitmap_membership为null，明确区别无索引与false。不操作游戏。

## 集中核验与复现

3份原CAB payload切片和hash、57774条状态原记录、2327个集合的683610条关系、300105个独立算术拼接位图词均核验。两个具名输入对象从原CAB完整类型树独立复读；6项合成案例覆盖运算顺序歧义、正引用循环、索引筛选、缺失引用、词边界及未知位图索引，2项真实CLI查询通过。合成数据不是游戏行为证据。

```powershell
python -X utf8 tools/game-research/state_set_probe.py
python -X utf8 tools/game-research/validate_state_sets.py
python -X utf8 tools/game-research/build_state_set_reference.py
```

ignored artifacts/game-research/state-sets中definitions.json/reconstructed-sets.json保存全量定义/结果，flat-states.json保存全部状态及动画引用，state-memberships.json/bitmaps.json保存原关系和词，input-config-links.json保存输入字段连接。summary.json记录源指纹、错误模型、分组差异及Action阴性范围，validation.json记录核验。开发入口：[状态集合](reference/index.html#entry=state-set-scope)。下一步需要实际消费者，才能从正确的静态集合成员关系推进到输入消费、动作状态进入/退出、判定有效窗口和网络确认。
