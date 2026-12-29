# 状态转换归档、状态/标签域与具名配置连接

更新于2026-10-23，第十一阶段。仅复用已经解出的4份固定载荷和配置CAB；安装目录只读，不启动游戏或执行程序集。本批新增的是可复现的数据结构与关联，未恢复原生状态转换函数体。

## 实际覆盖和地址域

animator_transition_archive有18285条记录，animator_transition_ex_archive有97173条，共115458条。前者逐条6字段、后者7字段全部消费，保留varint原字节、uint64十进制字符串、fixed32原位和float32候选。记录偏移属于派生payload，source manifest的payload_cab_offset属于CAB；两者不混用为PE RVA。

基础记录f2/f3的非零端点各18284条匹配flat状态f1；序号18062的983601675与926760655均未匹配，原样保留。扩展记录f1/f2的全部非零端点均匹配；f1=0另列，没有命名为AnyState。基础有15875个不同有序对，扩展97173个；同序交集337对、反序交集172对，不能凭交集决定源/目标方向。

原f1小整数、f3/f5/f6/f7的枚举/flags及fixed32业务含义仍缺具名定义。数据中出现0.2、1.0或组合位值，不足以赋予秒、帧、归一化时间或有效窗口。每条记录可按原位置复读，不把这115458条记录称作115458个已反编译函数。

## 蓄力参数的四类根结构

charge_action_trans_param_archive共有29个根记录：f1为14组、f2为4条、f3为7组、f4为4条。f1的1164条子记录含两个数值端点、两个fixed32和一个varint；2328个端点全部匹配状态f1。14组键全部匹配WeaponConfig_WeaponSuit实际DDBL行，保留行offset/SHA256，不从武器ID推导原消费者。

f3的40条子记录包含两个原始UTF-8名称、一个fixed32和一个varint。共80个名称槽中78个非空，27个不同名称；78次CRC32全匹配flat f1，0次匹配flat f2。attack_101→attack_102_prepare等是该归档原始文本及有序保存字段，不等于已取得放刀、蓄力或取消条件。

f2/f4的8个配置记录与上述结构不同：f1是嵌套消息，内含114/118/209/220等整数；其余f2..f9为8个fixed32。没有把嵌套键错误地当成武器套装组，也没有补造这些数值的业务名称或单位。两个空名称保留，不补造状态。

## 修正状态字段解释

CrossStateInputCacheConfig的8个TagFrom/TagTo全部匹配flat f2；ForceBowHoldOverrideConfig的2个TagRaw也全部匹配f2。两个对象的36个非零StateFrom/StateTo/StateRaw/StateRedirect分别全部匹配flat f1。加上78次具名状态CRC只匹配f1的证据，f2更有依据解释为标签/分组hash。

第十阶段输出键short_hash/short_hashes、Python参数by_layer_short/use_short保留作为项目兼容别名，文档已改称标签分组，不能把旧研究别名冒充原生shortNameHash。集合模型使用的数值和计算过程均不变，2327个定义/683610条关系仍沿用原全量验证。部分hash同时出现在f1与f2，两个域有数值交集，仍须按原生字段分开处理。

实际ForceBowHoldOverrideConfig有4条配置，完整StateRaw、TagRaw、StateRedirect已保存。它们提供静态重定向引用关系；启用条件、优先级和运行时执行函数未取得。

## DynamicTransitionConfig：具名配置与姿态动画

pathID=7238401818594797093，CAB offset=0x183f10，19796字节，完整内嵌类型树已从原CAB复读。Enable=1、EnableOverrideAll=0；7个allData目标targetHash全部匹配状态f1，minDuration约0.05、maxDuration约0.2为原float32数据。每条poseData含左右脚、颈部、左右手5个具名位置。

282条allPoseData的clipHash以int64原位重新解释为uint64后全部匹配animation_info_archive实际ID/名称。原有符号和无符号值都存十进制字符串，避免JavaScript精度损失。DynamicTransitionRangeMin=0、Max约0.3、ScaleFactor=0.5均原样保留。

这些字段支持姿态/动画数据关系，不足以恢复混合算法、坐标空间、距离计算、插值或时间单位。minDuration/maxDuration不能改称攻击、闪避无敌或振刀有效窗口，也没有据此宣称输入延迟降低。

## 立体闪避的已知与阴性

character_stereo_dodge_config_archive的7条记录保存默认、席拉、万钧、巫真、李寻欢、黄曦等作者备注，以及hadi_flydodge、fuwenshi_stereododge、wanjun_stereododge_f1、wanjun_stereododge、wuzhen_uniqueskilldodge、lixunhuan_V2_dodge等原始字符串。外层f1/f2为fixed32，嵌套f4内只有两个fixed32，不补造三维向量。

7次名称CRC32均未匹配本批flat f1/f2；这只排除当前表示候选，不证明服务端实现或代码不可得。20/0.8及-90/90等值没有单位证据，不称作速度、角度或无敌时长。

## 集中核验和复现

本批4份payload从固定CAB按原位切片相等；115458个转换记录的所有字段原字节/偏移/float位重现；57774条flat记录的f1/f2从原payload独立复读；1164数值子记录、78次非空名称CRC、武器套装原行、3个完整原生类型树、53个具名字段及282个clip连接通过集中核验。7条立体闪避记录保留阴性结果。全部新JSON无不安全64位整数，2项真实CLI查询和越界输入拒绝通过。

```powershell
python -X utf8 tools/game-research/transition_probe.py
python -X utf8 tools/game-research/validate_transitions.py
python -X utf8 tools/game-research/build_state_set_reference.py
python -X utf8 tools/game-research/build_transition_reference.py
python -X utf8 tools/game-research/transition_probe.py --state-hash 770101480 --limit 2
```

查询仅返回当前保存快照中的有序对和状态/动画关联，不读取游戏内存、触发动作或预测当前窗口。983601675的真实CLI反例会返回已保存的基础记录，但state=null，明确保留未匹配而非伪造状态。

全量输出在ignored artifacts/game-research/state-transitions：base-records.json、extended-records.json、charge-groups.json、named-state-links.json、native-configs.json、pose-animation-links.json、stereo-dodge.json、state-index.json、tag-index.json。summary.json记录字段分布、固定源指纹、依赖和限制；validation.json记录独立复核与输出指纹。可检索入口：[状态转换](reference/index.html#entry=transition-archive-scope)。

## 未恢复环节与下一步

已有早期State/Tag名字CRC条目作为局部线索；下一步可进一步全量核对animation_info_archive根f2的37518条记录。初读结构是f1名称、f2 fixed32、重复f3/f4名称，不能将这些列表预先视作一一配对或把fixed32当作已确认时长。应将原名称、CRC、动画名及flat状态/标签逐项关联，并保留不匹配和重名，再用具体键缩小Reader/消费者定位。

后续第十二阶段已完成上述37518条具名记录的全量关联，取得9536个状态名和893个标签名，并证明两组ID及标签并集关系；5806条长度不同排除了下标配对，详见[动画名称报告](animation-names.md)。原生Reader和消费者仍未取得。

仍需要同版本生成Reader/字段声明或实际原生消费者，将端点方向、匿名fixed32及flags、重定向优先级和启用条件与执行分支连接；再沿状态进入/退出、碰撞启用、命中反馈和网络确认查证实际窗口。本批只能建立更具体的查找键和原位置，核心函数、准确振刀/无敌窗口及服务器裁决仍未恢复。全链路目标保持进行中；已交付TN4.2软件包不覆盖，真实游戏仍暂缓。离线页面验收记录见reference/README.md，与本节静态数据核验分开。
