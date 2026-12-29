# 全局动作事件与BattleAction数据关联

更新于2026-10-23，第九阶段。原始游戏文件只读；未运行游戏、执行DLL或注入进程。

## 本阶段取得的执行链入口

从已解global_battle_action_event_archive出发，核对全部13075个BattleAction_Action行ID及701个ActionLogic行ID。固定385101字节载荷含2041条记录，分布于74个不同根wire字段号，54个扩展wire字段号。对明确扩展体中的原始unsigned wire0整数作有界结构定位，得到6120处Action ID关联、3474个不同Action ID，2028条记录有边；没有直接匹配ActionLogic ID。

每条边保存重复序号完整wire路径、tag/value位置、原varint编码、DDBL行偏移、完整行hash和原标签。定位器只解释严格完整消费的候选子消息，仍不声称原protobuf字段声明已恢复。未检查packed、ZigZag、定宽等替代表示；本批没有触及每扩展最大深度8/50000节点上限。

最初探索全根字段曾得到6121处、3475个ID；正式范围只将扩展字段中的6120处计为关联，另一个ordinal47的裸记录单独保留。该记录只有外层f1=3601703，与Action“满耐久修复武器（有）”同值，不能在无schema情况下确定是事件ID还是动作引用。没有删除这个候选，也没有混入正式边数。

## 备注与动作角色的交叉佐证

资源原备注包含实际do:文本。6120处关联中，3050个Action标签只出现在do:之前，2519个只出现在之后；20个两侧都有、167个未出现、364个无do:，均完整保存。

例如ordinal28原文描述PVP天赋怒气增益：f100.f1[0]/[1]分别引用3605853“振刀/吃花攻击额外怒气增长存在”和3606009“纳元检查怒气大于89%”，f100.f4[0]引用3605940“振刀成功/吃花/击杀/抓受身后攻击获得怒气转化系数”。标签前的业务前缀保留在JSON原文，文中仅为便于阅读摘述。实际条件如何求值、AND/OR/取反、短路和调度顺序尚无代码。

结构更复杂的f110.f1.f2/f3多数关联前段标签，f110.f2.f5/f3多数关联后段；完整计数和反例在role-corroboration.json。作者备注不是机器代码，不能把这个数据模型改写成已恢复的if/then调用实现。

## 振刀、闪避与无敌相关索引

154条事件原备注含振刀/闪避/无敌字样，覆盖PVP天赋、PVE魂玉、肉鸽增益、命中反应等上下文。例子包括闪避引雷、振刀恢复属性、振刀反击伤害提高及特殊无敌计时器。这些反应配置不等于通用动作状态机；标签中的15s、无敌、振刀成功不能替代触发判定和准确窗口。

已提供静态研究CLI，查已保存同版本快照，不连接游戏：

```powershell
python -X utf8 tools/game-research/global_event_probe.py --action-id 3605940
python -X utf8 tools/game-research/global_event_probe.py --text 闪避 --limit 3
python -X utf8 tools/game-research/global_event_probe.py --action-id 3601464
```

三项真实结果分别为3条、67条（仅展示3条）、0条。limit范围1..100；可重复查询，输出原备注、wire类别、精确偏移和关联Action字段。零结果只针对本载荷快照，不能证明整个客户端没有该动作。

## 类型映射及范围边界

74个wire号不是74个已恢复C#类。73个record.f3低32位值与已有22992个MonoScript的类名、命名空间类名作45984次CRC32表达比对，0匹配；重复形式另计，不称为45984个不同类型。实际事件枚举、Reader、回调注册、线程、时钟和消费方法仍未恢复。

早期7个Action行及5个Logic候选的12个目标值，在这份载荷中仍为0匹配。本轮使用全部Action行得到另一组具体关联，两个结果范围不同，不互相否定。完整客户端输入采样→动作执行→成功判定→网络确认链仍有缺口。

## 集中验证和产物

原CAB完整SHA与payload切片独立复读一致；2041条记录原hash、6120个整数原字节、3474个Action行头/UTF-16标签/Logic槽与原字节hash均通过。保留裸记录单独计数及旧12目标阴性结果；6项工具合成边界/位置案例、3项真实CLI验收通过。合成案例不充当游戏行为证据。

```powershell
python -X utf8 tools/game-research/global_event_probe.py
python -X utf8 tools/game-research/validate_global_events.py
python -X utf8 tools/game-research/build_global_event_reference.py
```

派生产物在ignored artifacts/game-research/global-events：events.json保存所有记录与备注，edges.json保存全量6120边，referenced-actions.json保存3474行完整字段，role-corroboration.json保存角色佐证及反例，summary.json/validation.json记录源指纹、范围和核验。开发入口：[事件索引](reference/index.html#entry=global-event-scope)。下一步沿具体Action参数与事件型式查实际消费者或状态/动作归档，而非继续泛搜关键字；未恢复核心攻击、闪避、振刀有效窗口或服务器裁决。
