"""Publish source-backed global-event links and explicitly inferred data roles."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"global-events"
DOC=ROOT/"docs/performance"
sys.path.insert(0,str(Path(__file__).parent))
from global_event_probe import locate,comment_relation


def read(name):return json.loads((OUT/name).read_text(encoding="utf-8"))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def block(value,label):return {"language":"json","label":label,"sourceKind":"raw_excerpt","content":json.dumps(value,ensure_ascii=False,indent=2)}


def main():
    s,v=read("summary.json"),read("validation.json");events=read("events.json");edges=read("edges.json");actions=read("referenced-actions.json");roles=read("role-corroboration.json")
    if not v["passed"] or v["validator_sha256"]!=sha(Path(__file__).with_name("validate_global_events.py")):
        raise ValueError("Validation missing or stale")
    if s["probe_sha256"]!=sha(Path(__file__).with_name("global_event_probe.py")):raise ValueError("Probe changed")
    cab=v["original_payload_slice_verified"]
    evidence=[{"path":s["source"],"sha256":s["payload_sha256"],"detail":"385101字节真实全局事件载荷；以下wire偏移属于此载荷。"},
              {"path":cab["cab"],"sha256":cab["cab_sha256"],"offset":s["source_manifest"]["object_offset"],"detail":f"TextAsset pathID={s['source_manifest']['path_id']}；payload CAB offset={cab['payload_cab_offset']}，已独立复读取切片。"},
              {"path":s["action_source"],"sha256":s["action_source_sha256"],"detail":"解码后的BattleAction DDBL；行偏移与wire/原CAB分开记账。"}]
    common={"module":"全局动作事件与数据关联","sources":[{"title":"全局事件与BattleAction关联报告","url":"../global-events.md"}]}
    scope={k:s[k] for k in ["event_records","category_wire_fields","extension_wire_fields","action_rows_checked","logic_ids_checked","matched_integer_occurrences","unique_action_ids","records_with_edges","combat_comment_records","stats","comment_relation_counts"]}
    entries=[{**common,"id":"global-event-scope","title":"全局事件2041条：6120处扩展字段连接BattleAction行","kind":"research_map","status":"observed",
              "summary":"在固定global_battle_action_event_archive中，对明确扩展字段做有界wire检查。2041条记录分布在74个实际根字段号/54个扩展字段号；2028条有Action ID候选，共6120处、3474个不同Action ID。原始整数、行ID、行字节和中文标签均已核验；不称为已恢复函数调用。",
              "code":[block(scope,"实际记录、范围和正负结果；wire号不是类数量"),block(s["records_without_extensions"],"另1个无扩展裸记录：外层f1同值只单独保留，不混入6120条关联")],
              "evidence":evidence,"relations":[{"label":"动作行精确连接","target":"global-event-action-links"},{"label":"条件/动作角色佐证","target":"global-event-comment-roles"},{"label":"旧12个目标的阴性范围","target":"action-links-scope"}],
              "unknowns":["仅覆盖这一份固定全局事件载荷，没有据此宣布其他归档或全部13075个Action都已恢复。","3,474个Action ID连接是数据证据；实际Reader、消费函数、回调分发和联网裁决未恢复。","2041根记录出现74个wire号，不代表74个完整C#类型或已反编译方法。"]}]
    samples=[]
    by_id={a["id"]:a for a in actions}
    for ordinal in [0,28,103,136]:
        event=events[ordinal];selected=[edges[i] for i in event["edge_indices"]]
        samples.append({"event":event,"edges":selected,"referenced_rows":[by_id[e["unsigned_value"]] for e in selected]})
    entries.append({**common,"id":"global-event-action-links","title":"事件扩展 → 原始varint → Action行：完整坐标与复读证据","kind":"data_relation","status":"inferred",
                    "summary":"6120处直接unsigned wire整数全部等于BattleAction_Action行ID；匹配原标签、Logic候选、全行hash及参数数据。没有直接匹配701个ActionLogic行ID。每条边保存含重复序号的wire路径、tag/value偏移、编码hex和DDBL行偏移，避免将标签同值当作调用关系。",
                    "code":[block(samples,"4个真实事件及全部直接Action行：通用条件、PVP振刀增益、闪避落雷、PVE振刀恢复"),
                             {"language":"python","label":"本项目有界结构定位器；只解释原始unsigned整数，不是游戏执行器","sourceKind":"project_source","content":inspect.getsource(locate)}],
                    "evidence":evidence+[{"path":"artifacts/game-research/global-events/edges.json","sha256":sha(OUT/"edges.json"),"detail":"全量6120处边，不以示例冒充全部证据。"},
                                         {"path":"artifacts/game-research/global-events/referenced-actions.json","sha256":sha(OUT/"referenced-actions.json"),"detail":"3474个被引用Action的完整字段/原字节/偏移；研究别名不冒充原列名。"}],
                    "relations":[{"label":"DDBL字段恢复方法","target":"xls-action-records"},{"label":"角色与备注佐证","target":"global-event-comment-roles"},{"label":"窗口缺口","target":"combat-window-evidence-gap"}],
                    "unknowns":["匹配仅检查扩展体中直接wire0整数；没有将packed、ZigZag、定宽或任意字节模式算作覆盖。","严格子消息消费仍不能证明原protobuf声明类型；本结果保持关联推断。","旧7个Action ID和5个Logic候选在这一载荷中仍无匹配，新结果来自扩大到全部Action行的不同查询集合。"]})
    top_roles=[{"normalized_path":k,"counts":v} for k,v in sorted(roles.items(),key=lambda kv:-sum(kv[1].values()))[:14]]
    entries.append({**common,"id":"global-event-comment-roles","title":"do:备注对条件/执行候选角色的双重佐证","kind":"data_relation","status":"inferred",
                    "summary":"3050处Action标签仅出现在备注do:之前，2519处仅在之后；另20处两侧都有、167处无该标签、364处没有do:分隔符，全部保留。字段路径f110.f1.f2、f110.f1.f3多数对应前段，f110.f2.f5/f3多数对应后段；这支持数据角色候选，不证明条件求值和实际执行规则。",
                    "code":[block(top_roles,"按扩展字段路径汇总全部对应与反例；去重复序号只为汇总"),
                             {"language":"python","label":"研究工具的原备注位置分类；没有执行条件或动作","sourceKind":"project_source","content":inspect.getsource(comment_relation)}],
                    "evidence":evidence[:1]+[{"path":"artifacts/game-research/global-events/role-corroboration.json","sha256":sha(OUT/"role-corroboration.json"),"detail":"完整路径分类，未把no_do/缺标签/双侧样本过滤掉。"}],
                    "relations":[{"label":"原始动作行与位模式","target":"global-event-action-links"},{"label":"执行类型缺口","target":"global-event-dispatch-gap"}],
                    "unknowns":["do:是资源内作者备注，不是已恢复的if/then机器代码。","AND/OR/取反、短路顺序、动作调度、attacker/defender选择及错误回退均缺实际Reader或消费者。","备注中的15s、无敌计时器等是静态标签，不能据此确认通用闪避或无敌窗口。"]})
    combat=[e for e in events if e["combat_text_match"]]
    selected_combat=[{"ordinal":e["ordinal"],"category_wire_field":e["category_wire_field"],"extension_field":e["extension_field"],"comment":e["comment"],
                      "links":[{k:edges[i][k] for k in ["unsigned_value","action_label","wire_path","comment_relation"]} for i in e["edge_indices"]]} for e in combat[:16]]
    entries.append({**common,"id":"global-event-combat-index","title":"154条振刀/闪避/无敌相关事件与离线查询CLI","kind":"research_map","status":"observed",
                    "summary":"2041条原备注中154条命中振刀/闪避/无敌字样。可通过研究CLI按Action ID或原备注查询已保存快照；当前样本3605940对应3条事件，闪避字样共67条。大部分是魂玉/天赋/增益反应，不能当作通用动作状态机或成功判定实现。",
                    "code":[block(selected_combat,"前16个相关记录示例；完整154条由events.json及CLI按原文取得"),
                             {"language":"powershell","label":"真实研究CLI命令；查询只读已保存数据，不操作游戏","sourceKind":"project_source","content":"python -X utf8 tools/game-research/global_event_probe.py --action-id 3605940\npython -X utf8 tools/game-research/global_event_probe.py --text 闪避 --limit 3\npython -X utf8 tools/game-research/global_event_probe.py --action-id 3601464\n# 最后一项在本载荷中的结果为0，不能据此证明整个客户端没有该动作。"},block(v["cli_cases"],"真实CLI验收；没有以合成事件充当游戏数据")],
                    "evidence":evidence[:1]+[{"path":"artifacts/game-research/global-events/events.json","sha256":sha(OUT/"events.json"),"detail":"2041条完整备注、类别wire号、原字节hash及6120处边索引。"}],
                    "relations":[{"label":"范围与地址坐标","target":"global-event-scope"},{"label":"实际角色候选","target":"global-event-comment-roles"}],
                    "unknowns":["命中关键词不是完整状态覆盖，裸动作、间接引用、不同名字或未检查归档仍可能存在。","CLI查询的是已保存静态版本快照，不连接游戏进程或实时事件。"]})
    entries.append({**common,"id":"global-event-dispatch-gap","title":"事件分发：74个wire分类、73个hash值与未恢复类型","kind":"note","status":"unknown",
                    "summary":"记录分布在74个不同根wire号，实际扩展体用54个wire号；73个record.f3低32位值尚无原枚举/类映射。对22992个已读取MonoScript的类名/命名空间类名共45984次CRC32表达尝试均无匹配；不把hash或wire号命名成原回调函数。",
                    "code":[block(s["categories"],"全部分类号、扩展号与实际field3值；没有伪造C#类名"),block(s["records_without_extensions"],"ordinal47只有f1=3601703，含义保留未知；与Action标签同值单独记候选")],
                    "evidence":evidence[:1]+[{"path":"artifacts/game-research/global-events/summary.json","sha256":sha(OUT/"summary.json"),"detail":"CRC表达计数包含同一无命名空间类的重复形式；不是45984个不同类型。"}],
                    "relations":[{"label":"已取得的数据边","target":"global-event-action-links"},{"label":"受保护方法与未恢复代码","target":"chain-coverage"}],
                    "unknowns":["field3来源算法、wire分类业务含义、事件注册、触发、线程/时钟及回调执行方法均未恢复。","一个无扩展裸记录的f1等于Action行ID，不足以确认它是事件ID还是直接动作引用。","现有配置关系没有补齐核心攻击/振刀/闪避时窗、输入到动作调用、服务器确认等缺口。"]})
    (DOC/"reference/entries-global-events.json").write_text(json.dumps(entries,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=f"""# 全局动作事件与BattleAction数据关联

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
"""
    (DOC/"global-events.md").write_text(report,encoding="utf-8")
    print(json.dumps({"entries":len(entries),"event_records":len(events),"edges":len(edges),"referenced_actions":len(actions)}))


if __name__=="__main__":main()
