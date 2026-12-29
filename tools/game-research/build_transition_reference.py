"""Publish state pairs, named CRC evidence and actual native config links."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "state-transitions"
DOC = ROOT / "docs/performance"
sys.path.insert(0, str(Path(__file__).parent))
from transition_probe import u32


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def evidence(name, detail):
    return {"path": str((OUT / name).relative_to(ROOT)), "sha256": sha(OUT / name), "detail": detail}


def main():
    s, v = read("summary.json"), read("validation.json")
    if not v["passed"] or v["validator_sha256"] != sha(Path(__file__).with_name("validate_transitions.py")):
        raise ValueError("Validation missing or stale")
    if s["probe_sha256"] != sha(Path(__file__).with_name("transition_probe.py")):
        raise ValueError("Probe changed")
    for name, expected in v["outputs_sha256"].items():
        if sha(OUT / name) != expected:
            raise ValueError("Validated output changed: " + name)
    source_evidence = [{"path": r["path"], "sha256": r["sha256"], "offset": r["manifest"]["payload_cab_offset"],
                        "detail": f"TextAsset pathID={r['manifest']['path_id']}；offset属于CAB，条目中的record/field offset属于该载荷；完整payload已从CAB切片复核。"} for r in s["sources"]]
    native = read("native-configs.json")
    native_evidence = [{"path": o["source"], "sha256": o["source_sha256"], "offset": hex(o["cab_offset"]),
                        "detail": f"实际内嵌类型树{ o['class'] }；pathID={o['path_id']}，对象{o['bytes']}字节；已从CAB完整复读，未执行程序集。"} for o in native]
    common = {"module": "状态转换与标签", "sources": [{"title": "状态转换归档及配置连接报告", "url": "../state-transitions.md"}]}
    summary_stats = {k: s[k] for k in ("pair_overlap", "charge", "native", "stereo_dodge", "limits")}
    transitions = {key: {k: val for k, val in value.items() if k != "field_distributions"} for key, value in s["transitions"].items()}
    entries = [{**common, "id": "transition-archive-scope", "title": "两份转换归档：18285条基础记录、97173条扩展记录", "kind": "research_map", "status": "observed",
                "summary": "复用4份固定载荷，不新增全盘解包。两份转换归档共115458条，逐条保留原始字段、varint字节、fixed32原位和偏移；可与实际flat状态及动画索引连接。基础记录有1对两端都未匹配，扩展记录全部非零端点均匹配。数据记录不等于已恢复状态转换执行函数。",
                "code": [block(transitions, "各字段序号、匹配/零值/未匹配与反例原记录"), block(summary_stats, "其他具名连接与证据边界")],
                "evidence": source_evidence + [evidence("summary.json", "固定载荷指纹、字段分布及关联计数"), evidence("validation.json", "原CAB切片、全部记录、原生类型树、64位精度和CLI集中核验")],
                "relations": [{"label": "原始字段与顺序歧义", "target": "transition-wire-fields"}, {"label": "具名蓄力状态", "target": "charge-transition-state-links"}, {"label": "实际播放状态与动画", "target": "state-motion-links"}],
                "unknowns": ["匿名字段的原生声明、读取函数、比较操作、进入/退出方向、优先级及线程未取得。", "本批没有新增核心攻击、闪避或振刀函数体，也没有证明精确判定窗口。"]}]
    base = read("base-records.json")
    extended = read("extended-records.json")
    entries.append({**common, "id": "transition-wire-fields", "title": "转换字段保留原位：端点顺序、0值和fixed32单位仍待确认", "kind": "data_relation", "status": "inferred",
                    "summary": "基础记录取f2/f3、扩展记录取f1/f2，按同一32位原位模式与状态f1连接。基础归档有15875个不同有序对，扩展有97173个。两者同序重合337对、反序重合172对，不能据重合单独确定方向。扩展首端点0单列，不擅自叫AnyState；float32候选保留原字节，不附秒/帧或归一化时间单位。",
                    "code": [block({"base": base[0], "extended": extended[0], "unmatched_base": s["transitions"]["base"]["unmatched_records"]}, "实际首记录与唯一未匹配对；varint uint64以字符串保留"),
                             block({k: r["field_distributions"] for k, r in s["transitions"].items()}, "低基数字段完整分布；hex为原fixed32，枚举/flags名称未知"),
                             {"language": "python", "label": "本项目32位位模式检查；不是游戏函数", "sourceKind": "project_source", "content": inspect.getsource(u32)}],
                    "evidence": source_evidence[:2] + [evidence("base-records.json", "18285个完整记录、6字段和原位置"), evidence("extended-records.json", "97173个完整记录、7字段和原位置")],
                    "relations": [{"label": "集合成员与位图另行处理", "target": "state-set-bitmap"}, {"label": "状态域与标签域区分", "target": "state-tag-domains"}],
                    "unknowns": ["f1/f3等小整数不能无依据命名为layer、角色、条件枚举或更新模式。", "fixed32读成有限float是位解释候选；未取得定义时，0.2、1.0等值不能当作振刀/取消/无敌窗口。", "原始两个归档的合并、覆盖、查找方向和零值语义未确认。"]})
    charge = read("charge-groups.json")
    named = read("named-state-links.json")
    weapon_groups = [{"group_key": r["group_key"], "records": len(r["records"]), "weapon_suit_row": r["weapon_suit_row"]} for r in charge if r["root_field"] == 1]
    entries.append({**common, "id": "charge-transition-state-links", "title": "蓄力参数四类结构：武器套装与78次具名状态CRC连接", "kind": "data_relation", "status": "inferred",
                    "summary": "charge_action_trans_param_archive的四个根类别分别解析：f1有14组1164条数值端点记录，14组ID全匹配WeaponConfig_WeaponSuit，2328个端点全匹配状态f1；f3有7组40条具名记录，78个非空名称的UTF-8 CRC32全匹配状态f1，0个匹配状态f2。另8条f2/f4记录的键是嵌套消息，不能错误地套用数值组结构。",
                    "code": [block(s["charge"], "类别、记录和匹配范围"), block(weapon_groups, "14个武器套装连接，保留DDBL行offset/hash"),
                             block(named[:8], "实际状态字符串及CRC32；78次中27个不同名称"),
                             block([next(r for r in charge if r["root_field"] == n) for n in (2, 4)], "两个不同类别的实际配置；嵌套键和fixed32都保留未知语义")],
                    "evidence": [source_evidence[2], evidence("charge-groups.json", "四类根结构全部29条；1164数值/40具名子记录"), evidence("named-state-links.json", "78次实际非空名称、字段和CRC32连接")]
                                + [r for r in s["dependencies"] if "WeaponConfig" in r["path"]],
                    "relations": [{"label": "原生成表恢复", "target": "battle-catalog-scope"}, {"label": "hash域解释修正", "target": "state-tag-domains"}, {"label": "原始转换记录", "target": "transition-wire-fields"}],
                    "unknowns": ["attack_101等字符串为此归档的原样文本；CRC吻合支持状态标识关系，不提供完整状态路径、函数名或调用。", "两条空名称保留，不补造状态；这些字段也没有证明蓄力开始、放刀时点或可取消条件。", "root f2/f4嵌套键114/118/209/220及8个fixed32字段的原声明、单位和消费者仍未知。"]})
    cache = next(o for o in native if o["class"] == "CrossStateInputCacheConfig")
    bow = next(o for o in native if o["class"] == "ForceBowHoldOverrideConfig")
    tag_refs = [r for o in (cache, bow) for r in o["links"] if r["domain"] == "tag"]
    tag_brief = [{k: v for k, v in r.items() if k != "matching_state_hashes"} | {"matching_state_count": len(r["matching_state_hashes"])} for r in tag_refs]
    entries.append({**common, "id": "state-tag-domains", "title": "状态字段1与标签字段2：修正旧short_hash研究别名", "kind": "field_mapping", "status": "inferred",
                    "summary": "具名CrossStateInputCache字段的8个TagFrom/TagTo值、ForceBowHoldOverride的2个TagRaw值全部匹配flat状态字段2；相应36个非零State字段全部匹配字段1。另78次具名状态字符串CRC全部匹配f1、没有匹配f2。故f2更有证据支持标签/分组hash，旧short_hash仅保留为项目兼容别名，不能冒充原生shortNameHash字段。",
                    "code": [block(tag_brief, "10个真实Tag字段：记录序号、原int32、low32、分组成员数"), block(bow, "实际ForceBowHoldOverrideConfig及State/Tag分别连接；64位PPtr字符串化"),
                             block({"flat_f1": "具名状态CRC及State字段连接", "flat_f2": "具名Tag字段连接，旧输出键short_hash", "definition_f3": "按flat f2匹配的分组选择；旧输出键short_hashes", "set_model": "2327定义与683610关系不变；仅修正人类解释"}, "研究解释更新与兼容边界")],
                    "evidence": native_evidence + [evidence("native-configs.json", "3个完整原生配置、53个具名字段连接"), evidence("tag-index.json", "flat f2到实际f1成员的完整反向索引")],
                    "relations": [{"label": "旧集合算法与历史别名", "target": "state-set-reconstruction"}, {"label": "原输入队列与缓存连接", "target": "input-state-guard-links"}, {"label": "具名状态字符串", "target": "charge-transition-state-links"}, {"label": "后续全量状态/标签名称", "target": "animation-state-tag-names"}],
                    "unknowns": ["数值域关联支持字段解释，但没有取得原生结构声明、赋值或比较函数。", "部分Tag值也恰好是f1状态值，两域有交集；不能以某个值同时命中就强行共用域。", "旧短名解释已修正；原生Hash算法、字符串大小写/命名空间及全游戏所有状态覆盖仍需更强证据。"]})
    dynamic = next(o for o in native if o["class"] == "DynamicTransitionConfig")
    poses = read("pose-animation-links.json")
    tree = dynamic["tree"]
    entries.append({**common, "id": "dynamic-transition-config-links", "title": "动态转换配置：7个目标状态、282个姿态clip引用", "kind": "data_relation", "status": "inferred",
                    "summary": "实际DynamicTransitionConfig含Enable、EnableOverrideAll、7条allData及282条allPoseData。7个targetHash全匹配状态f1；282个clipHash按int64原位转换uint64后全部精确匹配animation_info_archive。minDuration/maxDuration及姿态关节位置保留实际字段和值，未据此补造混合公式或战斗窗口。",
                    "code": [block({"Enable": tree["Enable"], "EnableOverrideAll": tree["EnableOverrideAll"], "allData": tree["allData"],
                                     "DynamicTransitionRangeMin": tree["DynamicTransitionRangeMin"], "DynamicTransitionRangeMax": tree["DynamicTransitionRangeMax"], "DynamicTransitionScaleFactor": tree["DynamicTransitionScaleFactor"]}, "实际7个目标配置；原生具名字段不等于消费者函数"),
                             block(dynamic["links"], "7个targetHash原int32与状态连接"), block(poses[:3], "282条中的3个实际动画引用；有符号和无符号64位值分别保留为字符串"),
                             block({"first_allPoseData": tree["allPoseData"][0], "allPoseData_count": len(tree["allPoseData"])}, "实际姿态数据样本；坐标空间和单位未确认")],
                    "evidence": [o for o in native_evidence if "DynamicTransitionConfig" in o["detail"]] + [evidence("pose-animation-links.json", "全部282条实际clipHash连接")],
                    "relations": [{"label": "实际动画字典", "target": "state-motion-links"}, {"label": "匿名转换归档", "target": "transition-wire-fields"}],
                    "unknowns": ["minDuration/maxDuration名称含时长，但当前未取得时间基准、单位、启用路径和实际应用算法。", "姿态位置、RangeMin/Max及ScaleFactor不足以推断距离公式、插值方式或运行时分支。", "动画混合配置与输入延迟、攻击生效、无敌和振刀成功判定属于不同证据问题。"]})
    dodge = read("stereo-dodge.json")
    entries.append({**common, "id": "stereo-dodge-archive", "title": "立体闪避归档：7条角色备注及未匹配的行为名称", "kind": "asset", "status": "observed",
                    "summary": "character_stereo_dodge_config_archive实际有7条记录，包含默认、席拉、万钧、巫真、李寻欢、黄曦等原始备注。保存hadi_flydodge等行为字符串、两个外层fixed32及内层两个fixed32；这些字符串的CRC32全部未匹配本批flat状态或标签，不能硬接成已找到的状态执行逻辑。",
                    "code": [block([{k: r[k] for k in ("ordinal", "key_uint64", "label", "name", "name_crc32", "flat_f1_state_match", "flat_f2_tag_match")} for r in dodge], "7条原始备注、行为名和阴性范围"), block(dodge[0], "默认记录全部字段；嵌套f4只有两个fixed32，不补造Vector3或时间单位")],
                    "evidence": [source_evidence[3], evidence("stereo-dodge.json", "全部7条记录、原位置、hash和fixed32原位")],
                    "relations": [{"label": "已匹配的状态/标签域", "target": "state-tag-domains"}, {"label": "静态事件中闪避备注", "target": "global-event-combat-index"}],
                    "unknowns": ["未匹配只排除本快照的UTF-8 CRC32候选，不能证明名称无效、在服务端或不执行。", "固定数值20/0.8、-90/90等的业务字段、单位和消费者未知；不当作无敌秒数、速度或角度。"]})
    # Locate the existing table entry by source identity rather than inventing an ID.
    previous = []
    for path in (DOC / "reference").glob("entries-*.json"):
        if path.name != "entries-state-transitions.json":
            previous += json.loads(path.read_text(encoding="utf-8"))
    candidates = [r for r in previous if r["id"] == "battle-catalog-scope"]
    if not candidates:
        candidates = [r for r in previous if any("battle-catalog.md" in t.get("url", "") for t in r.get("sources", []))]
        if not candidates:
            raise ValueError("Missing table reference")
        entries[2]["relations"][0]["target"] = candidates[0]["id"]
    (DOC / "reference/entries-state-transitions.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = f"""# 状态转换归档、状态/标签域与具名配置连接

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
"""
    # Use the actual object coordinate, not a manually maintained hexadecimal.
    report = report.replace("CAB offset=0x183f10", "CAB offset=" + hex(dynamic["cab_offset"]))
    (DOC / "state-transitions.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "transition_records": sum(r["records"] for r in s["transitions"].values()), "named_crc": len(named), "pose_links": len(poses)}))


if __name__ == "__main__":
    main()
