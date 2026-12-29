"""Publish data-equivalent set operations, bitmaps and actual input-config links."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"state-sets"
DOC=ROOT/"docs/performance"
sys.path.insert(0,str(Path(__file__).parent))
from state_set_model import reconstruct,compile_words,bitmap_contains


def read(name):return json.loads((OUT/name).read_text(encoding="utf-8"))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def block(value,label):return {"language":"json","label":label,"sourceKind":"raw_excerpt","content":json.dumps(value,ensure_ascii=False,indent=2)}


def main():
    s,v=read("summary.json"),read("validation.json");configs=read("input-config-links.json");defs=read("definitions.json")
    if not v["passed"] or v["validator_sha256"]!=sha(Path(__file__).with_name("validate_state_sets.py")):raise ValueError("Validation missing or stale")
    if s["probe_sha256"]!=sha(Path(__file__).with_name("state_set_probe.py")) or s["model_sha256"]!=sha(Path(__file__).with_name("state_set_model.py")):raise ValueError("Analysis changed")
    evidence=[{"path":r["path"],"sha256":r["sha256"],"detail":f"固定原样载荷；TextAsset pathID={r['manifest']['path_id']}，payload CAB offset={r['manifest']['payload_cab_offset']}；wire坐标属于此文件。"} for r in s["sources"]]
    common={"module":"状态集合与输入配置","sources":[{"title":"状态集合重建、位图与输入配置报告","url":"../state-sets.md"}]}
    scope={k:s[k] for k in ["flat_state_records","distinct_flat_state_hashes","direct_motion_id_counts","blend_motion_id_counts","set_definitions","state_membership_rows","saved_membership_pairs","model_counts","fixed_point","bitmap_positions","bitmap_rows","bitmap_word_lengths","bitmap_rows_exact","alias_groups","alias_groups_exact_flat"]}
    entries=[{**common,"id":"state-set-scope","title":"状态集合全量重建：2327个定义与683610条保存关系","kind":"research_map","status":"observed",
              "summary":"复用3个固定载荷，读出36个可播放动作组、57774个状态记录、23092个不同状态hash；状态集合归档保存2327个定义、20007条状态成员记录。离线模型重建全部2327个集合，与683610条保存成员关系完全一致；这是数据等价证据，不是原生方法恢复。",
              "code":[block(scope,"各自粒度与全量比较计数；状态记录、不同hash与成员关系分开"),block(s["model_counts"],"消融反例：去掉集合引用或标签分组展开都不能全量吻合")],
              "evidence":evidence+[{"path":"artifacts/game-research/state-sets/reconstructed-sets.json","sha256":sha(OUT/"reconstructed-sets.json"),"detail":"全部2327个重建结果；包含空集合，不省略无成员定义。"}],
              "relations":[{"label":"实际离线重建函数","target":"state-set-reconstruction"},{"label":"保存位图","target":"state-set-bitmap"},{"label":"输入配置引用","target":"input-state-guard-links"}],
              "unknowns":["复原的是可验证的数据关系和离线等价操作，没有取得游戏调用该关系的原生函数。","类名、时钟、更新条件、线程及动作有效窗口尚未由这些关系证明。"]}]
    guard=next(c for c in configs if c["class"]=="ActionBreakQueueConfig");cache=next(c for c in configs if c["class"]=="CrossStateInputCacheConfig")
    examples=[d for d in defs if d["set_hash"]==guard["set_hash_u32"]]+[next(d for d in defs if d["referenced_sets"] and d["short_hashes"]),next(d for d in defs if d["excluded_states"])]
    mapping=[{"wire":"record.f1","research_alias":"set_hash"},{"wire":"record.f2[]","research_alias":"direct_states"},{"wire":"record.f3[]","research_alias":"short_hashes", "semantic_note":"旧研究别名；第十一阶段具名Tag字段全部匹配flat f2，不能称为原生shortNameHash"},
             {"wire":"record.f4[]","research_alias":"referenced_sets"},{"wire":"record.f5[]","research_alias":"layer_ordinals"},{"wire":"record.f6[]","research_alias":"excluded_states"}]
    entries.append({**common,"id":"state-set-reconstruction","title":"状态集合算法：按索引展开标签分组、排除与引用并集","kind":"algorithm_reconstruction","status":"inferred",
                    "signature":"state_set_model.reconstruct(definitions, by_layer_short, ...) — 本项目离线数据重建函数，不是游戏方法签名",
                    "summary":"候选公式先合并直接状态及按flat记录索引筛选的标签分组状态，处理排除项，再求引用集合并集的不动点。2次改变后第3轮稳定，与2327个定义全部吻合。去掉引用只匹配2181个，去掉标签分组展开只匹配1563个。排除在并集前/后两种顺序本快照均吻合，原始顺序不能据此确定。",
                    "code":[{"language":"python","label":"真实离线重建代码；可复现全量关系，未冒充反编译原方法","sourceKind":"project_source","content":inspect.getsource(reconstruct)},
                             block(mapping,"wire字段到研究别名的推断映射；并非原C#字段声明"),block(examples,"3个实际定义及原位/hash；所有输入值来自载荷")],
                    "evidence":evidence+[{"path":"artifacts/game-research/state-sets/definitions.json","sha256":sha(OUT/"definitions.json"),"detail":"全量输入定义，wire偏移与record SHA256逐条保留。"}],
                    "relations":[{"label":"原数据与反例范围","target":"state-set-scope"},{"label":"状态/动画连接","target":"state-motion-links"},{"label":"位图查询","target":"state-set-bitmap"}],
                    "unknowns":["本数据无法区分排除项在引用并集前或后处理；合成反例证明这两种操作在其他数据上确实可不同。","不动点公式与保存数据全量一致，仍不能证明原游戏使用同样循环、容器、计算时机或缓存策略。","f5是通过全量重建支持的flat子记录序号选择，不赋予未取得的原枚举名。"]})
    bm=read("bitmaps.json");sample_keys=list(bm["states"])[:2]
    entries.append({**common,"id":"state-set-bitmap","title":"451项索引与15个uint32词：20007条保存位图完全对应","kind":"algorithm_reconstruction","status":"inferred",
                    "summary":"归档根f4保存451个不同集合hash的有序索引，根f3有20007条状态位图，各15个32位词。按index//32和1<<(index%32)重建后，300105个保存词全部相等；每行最后29个未索引位为0。其余1876个集合没有该索引，不能将缺索引当作成员关系false。",
                    "code":[{"language":"python","label":"离线构造保存位图；不是已恢复的运行时内存布局","sourceKind":"project_source","content":inspect.getsource(compile_words)},
                             {"language":"python","label":"离线查询；无索引显式返回None","sourceKind":"project_source","content":inspect.getsource(bitmap_contains)},
                             block({"positions_first_12":list(bm["positions"].items())[:12],"source_state_word_samples":{k:bm["states"][k] for k in sample_keys},"word_count":15,"indexed_bits":451},"实际有序映射和两行保存值")],
                    "evidence":evidence+[{"path":"artifacts/game-research/state-sets/bitmaps.json","sha256":sha(OUT/"bitmaps.json"),"detail":"全部20007行15词；索引顺序来自原f4，不按hash排序。"}],
                    "relations":[{"label":"全量集合重建","target":"state-set-reconstruction"},{"label":"无位图索引的输入guard实例","target":"input-state-guard-links"}],
                    "unknowns":["保存数据可以离线位查询，不证明原程序的加载顺序、内存地址、并发更新或实际查询函数。","位图成员关系是状态分类，不提供进入/退出时间，也不直接代表无敌或振刀有效期。"]})
    flat=read("flat-states.json")
    motion_samples=[]
    for name_part in ("common_dodge_back_01","common_sprint_slide_in_01"):
        motion_samples.append(next(r for r in flat if r["animation"] and r["animation"]["name"]==name_part))
    entries.append({**common,"id":"state-motion-links","title":"可播放状态 → 64位动画ID：52940个直接引用与17025个节点引用","kind":"data_relation","status":"inferred",
                    "summary":"57774个flat状态记录中的52940个非零f6值全部精确匹配animation_info_archive的64位ID；节点f7.f9另有17025个非零值也全部匹配。964个标签分组分组与flat对应有963组完全一致，1组少1个成员，差异保留。对全部Action/Logic ID的直接wire检索为0，不把播放状态分类误当动作执行代码。",
                    "code":[block({"direct":s["direct_motion_id_counts"],"node_f7_f9":s["blend_motion_id_counts"],"alias_groups":s["alias_groups"],"alias_groups_exact":s["alias_groups_exact_flat"],"differences":s["alias_group_differences"],"action_id_scan":s["all_action_id_scan"]},"原始ID连接、零引用与差异；没有补造BlendTree权重算法"),block(motion_samples,"2个实际状态/动画ID连接；64位ID以十进制字符串保留")],
                    "evidence":evidence+[{"path":"artifacts/game-research/state-sets/flat-states.json","sha256":sha(OUT/"flat-states.json"),"detail":"全部57774个原记录及引用；record offset/hash保留。"}],
                    "relations":[{"label":"状态选择规则","target":"state-set-reconstruction"},{"label":"输入字段连接","target":"input-state-guard-links"},{"label":"另一载荷中的Action ID连接","target":"global-event-action-links"}],
                    "unknowns":["节点f7的数据支持动画引用关系，没有取得原生混合方程、父子索引语义或状态转换判断。","扫描36个动作组、80587个完整候选节点中无Action/Logic ID，只排除所查直接wire表示。","名称含dodge、shock、attack不自动证明当前播放、动作触发、碰撞窗口或成功判定。"]})
    native_evidence=[{"path":c["source"],"sha256":c["source_sha256"],"offset":hex(c["cab_offset"]),"detail":f"实际{c['class']} pathID={c['path_id']}；完整类型树已从此CAB独立复读。"} for c in configs]
    entries.append({**common,"id":"input-state-guard-links","title":"ActionBreakQueue.checkStateInfo：44状态集合及跨状态缓存连接","kind":"data_relation","status":"inferred",
                    "summary":"真实ActionBreakQueueConfig.checkStateInfo.setHash=-1179861089按32位原位模式对应3115106207，命中定义并重建44个成员，可连接common_dodge等动画名。该集合不在451项位图索引中，离线查询保留显式集合路径。CrossStateInputCacheConfig中30个非零StateFrom/StateTo字段全连接实际flat状态；8个Tag字段不混作State；第十一阶段已全部匹配flat字段2，详见状态与标签域条目。",
                    "code":[block({k:v for k,v in guard.items() if k!="tree"},"输入队列配置原位置、44个实际成员及关联动画名"),block(guard["tree"],"完整实际ActionBreakQueueConfig；配置值没有改称已确认生效时窗"),
                             block(cache["references"],"第十阶段历史结果：仅按flat f1检索38个字段；Tag对f2的补充连接见新条目"),
                             {"language":"powershell","label":"只读静态查询；None表示无保存位图索引","sourceKind":"project_source","content":"python -X utf8 tools/game-research/state_set_probe.py --set-hash -1179861089 --state-hash 88990524"},block(v["cli_cases"],"两项真实CLI验收：有/无位图索引分别处理")],
                    "evidence":native_evidence+evidence,"relations":[{"label":"原输入队列字段","target":"action-break-queue-config"},{"label":"跨状态缓存字段","target":"cross-state-input-cache-config"},{"label":"模型和运算顺序边界","target":"state-set-reconstruction"},{"label":"后续状态/标签域证据","target":"state-tag-domains"}],
                    "unknowns":["44个状态和闪避动画名只是配置关系，不证明这些状态允许振刀取消、输入缓存保留或某个分支实际启用。","KeepCacheType/KeepCacheMaxTime、QuickShockEnable及HeroStatus仍需消费者代码；没有因静态值推定速度收益或时间单位。","TagFrom/TagTo共8项已在第十一阶段全部匹配flat f2；1项还与f1重合，不能将两域混同。原生加载及比较函数仍未知。"]})
    # Match existing stable IDs, without inventing identifiers for old entries.
    prior=[]
    for path in (DOC/"reference").glob("entries-*.json"):
        if path.name=="entries-state-sets.json":continue
        prior+=json.loads(path.read_text(encoding="utf-8"))
    for relation,term in [(entries[-1]["relations"][0],"ActionBreakQueueConfig"),(entries[-1]["relations"][1],"CrossStateInputCacheConfig")]:
        matches=[r for r in prior if term in r["title"]]
        if len(matches)!=1:raise ValueError("Old input entry identity is ambiguous")
        relation["target"]=matches[0]["id"]
    (DOC/"reference/entries-state-sets.json").write_text(json.dumps(entries,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=f"""# 状态集合算法重建、位图与输入配置连接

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
"""
    (DOC/"state-sets.md").write_text(report,encoding="utf-8")
    print(json.dumps({"entries":len(entries),"sets":s["set_definitions"],"membership_pairs":s["saved_membership_pairs"],"guard_states":44}))


if __name__=="__main__":main()
