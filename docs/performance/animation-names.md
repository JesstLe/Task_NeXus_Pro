# 动画名称、状态/标签集合与ID域

更新于2026-10-23，第十二阶段。本批复用已解出的animation_info_archive及AutoAnimationClip DDBL，不新增源包解码，不执行游戏DLL或启动游戏。这里记录原位数据与关联证据，未取得原生状态转换、动画选择或战斗执行函数。

## 全量格式与地址

固定payload共10270566字节，SHA256=2ee85fb03dd72ec63c2053524944dbe7beb21606428fa726c2a65d6506b2fa0e。根f1有101657条，根f2有37518条，共139175个根记录均完整消费。

根f1每条依次为f1 varint64 ID、f2 UTF-8名称、f3 fixed32、f4/f5/f6三个varint。101657个ID与名称均各自唯一。无具名定义的字段只按原序号保存，fixed32保留hex及有限float32位解释候选；varint64全部以十进制字符串输出。原字段声明及业务单位未知。

根f2每条为f1 UTF-8名称、f2 fixed32、若干f3 UTF-8名称及若干f4 UTF-8名称。37518个f1名称各自唯一，全部精确匹配根f1名称；对应f2与根f1.f3的fixed32原位全部逐字节相等。这不能单独解释为真实片段时长或判定窗口。

每条记录的value_offset属于payload；源manifest中的payload_cab_offset属于CAB。具体TextAsset pathID、源hash、记录hash、字符串offset、字段tag_offset和DDBL行offset在artifacts内保存，不把这些偏移当PE RVA。

## 两组ID不能直接互换

根f1的f3原位为00000000的27371个ID，集合严格等于flat状态直接f6和节点f7.f9所引用的全部非零ID。其他74286个ID，集合严格等于AutoAnimationClip_AnimClipInfo表能够匹配本归档的全部ID。生成表仍有466个ID在本归档未匹配，未抹去这一原有差异。

根f2的37518个具名记录ID全部在非零组，与flat直接/混合引用ID没有交集；剩余36768个非零ID没有根f2具名记录。例如common_dodge_front_01的归档ID为17819918997362327288，f3为00000000，flat直接引用3次、没有生成表行；6V6_dimaiyi_born_01的ID为16146140600510460022，f3为0000c03f，有实际生成表行，但不是flat直接/混合引用ID。

这把之前使用同一“动画ID”称呼的不同数据组分开。组名取自原位特征和实际引用集合，不声称恢复了原生类/枚举。运行时如何从状态、角色/武器变体、覆盖和混合规则选择具体动画，尚需代码。

此前生成表研究已记录38697个word0与归档字段3的位差异，并以3份实际AnimationClip核对过word0与m_StopTime。这里新增的是根f2字段与根f1字段相等，不能传递成所有归档float等于片段终点，更不能当作无敌/振刀/攻击生效时间。

## 状态名与标签名全量连接

根f2.f3共有50453次名称出现、9536个不同名称。按原UTF-8字节CRC32，全部匹配flat状态f1。f4共有38899次名称出现、893个不同名称，全部匹配flat标签f2。两个列表都没有空名称；各自名称域内没有发现不同名称CRC碰撞。

这些结果加深了第十一阶段具名State/Tag字段的关联，支持f3/f4分别作为状态名/标签名来源的解释，没有恢复调用CRC32的游戏函数。flat状态域与标签域有112个数值交集；f3名称有711次也落入标签域，f4名称有2805次也落入状态域，不能因同值就混用。

当前根f2名字覆盖9536/23092个状态hash、893/964个标签hash。余13556状态hash、71标签hash完整保留为未命名项，没有从相似动画名或去前后缀规则补造名字。状态hash 1233988443在不同flat上下文具有894086517和3155022568两个Tag，保留多值和上下文，不能压成单值字典。

## 标签并集与一一配对反例

对每条具名记录，令S为f3名称CRC的集合、T为f4名称CRC的集合，从原flat状态记录取得每个s对应的全部标签。37518条均满足T = union(flat_tags[s] for s in S)，没有差异记录。

但是5806条记录的f3/f4列表长度不同。例如catapult_interacting_01有catapult_enter_01和catapult_enter_02两个状态名，只有catapult_enter一个标签名。这直接排除了按列表下标zip成原始对应关系的做法。本批比较的是集合关系，原列表顺序、重复项及原位置仍保留；不据数据等价补造原生循环、赋值或求值顺序。

## 离线索引接口

```powershell
python -X utf8 tools/game-research/animation_names_probe.py --state-hash 770101480 --limit 2
python -X utf8 tools/game-research/animation_names_probe.py --tag-hash 878108615 --limit 2
python -X utf8 tools/game-research/animation_names_probe.py --text parry --limit 2
```

三项真实CLI分别得到112、541、133条静态记录，只展示limit限定的结果。状态770101480对应attack_101，标签878108615对应dinner_hurt。parry只作原文包含查询；必须延续已核对的attack_parry“架刀”、attack_bounce“拼刀”与振刀红光区别，不能把133条查询结果当成功振刀事件。

输出包含原名称列表、字符串偏移、记录hash和64位ID字符串，不读取游戏内存或当前状态，不执行动作。state-name-index/tag-name-index按hash返回实际名字和所有具名记录序号；未命名项保持未知。仅支持一种查询条件，hash限定32位原位，limit为1..100。

## 集中核验与复现

```powershell
python -X utf8 tools/game-research/animation_names_probe.py
python -X utf8 tools/game-research/validate_animation_names.py
python -X utf8 tools/game-research/build_animation_name_reference.py
```

原CAB的10MB payload切片、全部139175根记录、57774条flat原状态/标签/直接及节点ID、74286个实际生成表行的行hash/ID原字节、89352次名称CRC、37518个标签并集及完整ID集合等式已集中核验。3项CLI和越界输入拒绝通过；新JSON全部检查无不安全64位整数。原生游戏执行与真实窗口不在此验收范围。

全量派生输出位于ignored artifacts/game-research/animation-names：motions.json保存全部101657个ID，named-records.json保存37518条具名记录，state-name-index/tag-name-index保存名字反向索引，id-domains.json保存7组完整ID集合，tag-union-discrepancies.json为空。summary.json记录源/依赖hash、未命名项、分布与限制；validation.json记录独立字节复核及全部输出hash。可检索入口：[动画名称与域](reference/index.html#entry=animation-name-scope)。离线页面整体验收另见reference/README.md，不与静态数据核验混用。

## 未恢复与下一步

已有更具体的状态名、标签名、两组ID及原位，可继续核对转换归档端点/flags与具名动画选择配置、生成Reader/Binding或实际消费者。需要代码证明角色/武器变体覆盖、混合、状态进入/退出和碰撞激活后，才能推导真实执行窗口及网络确认。

本模块没有取得核心攻击、闪避、振刀函数体、原生ID计算、准确窗口或服务器裁决。没有因为名称/float/集合全量相等就宣称恢复运行逻辑或提升游戏性能。全链路目标保持进行中；真实游戏暂缓、已交付TN4.2软件包保持原快照。
