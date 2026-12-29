"""Publish the complete named animation/state/tag data chain and its limits."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/animation-names"
DOC = ROOT / "docs/performance"
sys.path.insert(0, str(Path(__file__).parent))
from animation_names_probe import text


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def evidence(filename, detail):
    path = OUT / filename
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "detail": detail}


def main():
    s, v = read("summary.json"), read("validation.json")
    if not v["passed"] or v["validator_sha256"] != sha(Path(__file__).with_name("validate_animation_names.py")):
        raise ValueError("Validation missing or stale")
    if s["probe_sha256"] != sha(Path(__file__).with_name("animation_names_probe.py")):
        raise ValueError("Analysis changed")
    for name, expected in v["outputs_sha256"].items():
        if sha(OUT / name) != expected:
            raise ValueError("Validated artifact changed: " + name)
    src = s["source"]
    source_evidence = {"path": src["path"], "sha256": src["sha256"], "offset": src["manifest"]["payload_cab_offset"],
                       "detail": f"原TextAsset pathID={src['manifest']['path_id']}，此offset属于CAB；本模块record/字符串偏移属于10270566字节payload。完整切片已核验。"}
    common = {"module": "动画名称与域", "sources": [{"title": "动画名称、状态/标签集合与ID域报告", "url": "../animation-names.md"}]}
    coverage = {k: s[k] for k in ("root1_records", "root1_unique_names", "named_records", "distinct_named_clip_names", "domain_counts", "id_set_equalities", "named_counts", "unique_named_states", "unique_named_tags", "domain_hash_overlap")}
    coverage.update(unmatched_state_name_hashes=len(s["flat_state_hashes_without_root2_name"]), unmatched_tag_name_hashes=len(s["flat_tag_hashes_without_root2_name"]))
    entries = [{**common, "id": "animation-name-scope", "title": "动画具名归档全量：101657个ID与37518条名称关系", "kind": "research_map", "status": "observed",
                "summary": "对固定animation_info_archive全部139175个根记录严格解析：101657个不同ID/不同名称，37518条具名关系也无重名。50453次状态名CRC匹配flat f1，38899次标签名CRC匹配flat f2；全部37518条标签集合等于各自状态经flat得到的标签并集。这里恢复的是字节结构与数据关系，没有取得原生选择和执行方法。",
                "code": [block(coverage, "全量粒度、ID集合等式与名称覆盖；次数不是不同状态数")],
                "evidence": [source_evidence, evidence("summary.json", "固定源、依赖、列表长度分布、未匹配hash及限制"), evidence("validation.json", "原CAB切片、139175根记录、74286生成行及CLI集中核验")],
                "relations": [{"label": "动画ID域与反例", "target": "animation-id-domains"}, {"label": "状态/标签名字", "target": "animation-state-tag-names"}, {"label": "标签集合并集", "target": "animation-tag-union"}],
                "unknowns": ["没有恢复原生Reader、运行时动画选择、混合/替换、优先级或业务窗口。", "本归档的名称覆盖仍缺13556个flat状态hash和71个标签hash；不以未命名项推断服务端职责。"]}]
    motions = read("motions.json")
    named = read("named-records.json")
    domains = read("id-domains.json")
    root2_sample = named[0]
    samples = [next(r for r in motions if r["name"] == "common_dodge_front_01"), next(r for r in motions if r["id"] == root2_sample["motion_id"])]
    entries.append({**common, "id": "animation-id-domains", "title": "零fixed32的27371个ID与非零74286个ID：两组精确分离", "kind": "data_relation", "status": "inferred",
                    "summary": "根f1记录的f3原位为00000000的27371个ID，集合严格等于flat直接或混合节点使用的全部非零ID。其余74286个ID，严格等于AutoAnimationClip生成表能够匹配本归档的ID集合。37518个具名记录ID都在非零组，与flat引用ID不相交；还有36768个非零ID无此具名记录。两组不按名称或时长强行互换。",
                    "code": [block({"counts": s["domain_counts"], "equalities": s["id_set_equalities"], "first_ids": {k: v[:2] for k, v in domains.items()}}, "保留全体集合的计数与样本；64位ID均为十进制字符串"),
                             block(samples, "实际common_dodge_front_01零字段记录，与具名记录对应的非零记录；引用/生成行分开")],
                    "evidence": [source_evidence, evidence("id-domains.json", "7组全量ID集合与466个生成表未匹配项"), evidence("motions.json", "101657条完整字段与实际生成行引用")]
                                + [d for d in s["dependencies"] if "AutoAnimationClip" in d["path"]],
                    "relations": [{"label": "flat实际播放引用", "target": "state-motion-links"}, {"label": "此前生成动画表关联", "target": "catalog-animation-join"}, {"label": "具名记录连接", "target": "animation-state-tag-names"}],
                    "unknowns": ["零/非零组是原位及集合关系命名，不是已恢复的原生类型、enum或角色选择算法。", "root f1.f3与具名记录f2全量逐位相等，不表示它们等于真实AnimationClip终点或DDBL word0；此前已有38697处word0与归档字段不等的反例。", "ID计算函数、动画覆盖/变体选择和两组如何在运行时连接仍需消费者代码。"]})
    ambiguity = {"crc_cross_domain_overlap_values": s["domain_hash_overlap"], "state_name_occurrences_in_tag_domain": s["named_counts"]["state_crc_other_domain_overlap"],
                 "tag_name_occurrences_in_state_domain": s["named_counts"]["tag_crc_other_domain_overlap"], "state_name_crc_collisions": s["state_name_crc_collisions"],
                 "tag_name_crc_collisions": s["tag_name_crc_collisions"], "state_hashes_with_multiple_tag_values": s["flat_state_hashes_with_multiple_tag_values"],
                 "unmatched_state_name_hashes": len(s["flat_state_hashes_without_root2_name"]), "unmatched_tag_name_hashes": len(s["flat_tag_hashes_without_root2_name"])}
    state_ix, tag_ix = read("state-name-index.json"), read("tag-name-index.json")
    entries.append({**common, "id": "animation-state-tag-names", "title": "9536个状态名与893个标签名：全量CRC连接及域交集", "kind": "field_mapping", "status": "inferred",
                    "summary": "根f2记录保存名称f1、fixed32 f2、重复名称f3及重复名称f4。f3共50453次/9536个不同名称，CRC全匹配flat状态f1；f4共38899次/893个不同名称，CRC全匹配flat标签f2。两个域有112个数值交集，不能只凭同值混用；本批各自名称域内没有不同名称CRC碰撞。",
                    "code": [block(root2_sample, "实际第一条具名记录：动画名、ID、状态名/标签名、字符串原位"),
                             block(ambiguity, "跨域重合、一个状态的多标签反例、未命名范围与CRC碰撞检查"),
                             {"language": "python", "label": "本项目名称及UTF-8 CRC提取函数；不是恢复的游戏哈希调用", "sourceKind": "project_source", "content": inspect.getsource(text)},
                             block({"state_770101480": state_ix["770101480"], "tag_878108615": tag_ix["878108615"]}, "两个可查询的名字索引，保存全部具名记录序号")],
                    "evidence": [source_evidence, evidence("state-name-index.json", "9536个不同状态hash的名字及具名记录反向索引"), evidence("tag-name-index.json", "893个不同标签hash的名字及具名记录反向索引")],
                    "relations": [{"label": "具名Tag字段的另一条证据", "target": "state-tag-domains"}, {"label": "早期State/Tag局部名字对应", "target": "combat-state-hash-correspondence"}, {"label": "蓄力具名状态另一范围", "target": "charge-transition-state-links"}],
                    "unknowns": ["CRC数值对应支持此静态关系，没有证明实际调用CRC32的游戏函数、大小写规范或完整字符串路径。", "9536状态名仅覆盖23092个flat状态hash的一部分；未将动画名等候选字符串自动补成其余状态名。", "状态hash 1233988443在不同flat上下文有两个Tag值，不能强制压成单值映射。"]})
    unequal = next(r for r in named if len(r["state_names"]) != len(r["tag_names"]))
    entries.append({**common, "id": "animation-tag-union", "title": "37518条标签并集完全相等；5806条反例排除按下标配对", "kind": "data_relation", "status": "inferred",
                    "summary": "每条具名记录分别计算S=CRC(f3名称列表)、T=CRC(f4名称列表)，从原flat状态记录取得各s的标签集合。全部37518条满足T=并集(flat标签[s])。5806条记录的两份原列表长度不同，证明不能按zip一一配对；比较只支持集合关系，未恢复原程序的循环或消费顺序。",
                    "code": [block({"records_exact": s["named_counts"]["tag_sets_equal_flat_union"], "unequal_lengths": s["named_counts"]["unequal_name_list_lengths"], "list_lengths_state_tag": s["list_length_distribution"]}, "全部37518条集合核对及长度分布"),
                             block(unequal, "真实反例catapult_interacting_01：2个状态名对1个标签名，保留原顺序/偏移")],
                    "evidence": [source_evidence, evidence("named-records.json", "37518条原始名字列表和独立派生的并集核对结果"), evidence("tag-union-discrepancies.json", "全量差异列表为空，不伪造一一映射")],
                    "relations": [{"label": "实际名称与hash域", "target": "animation-state-tag-names"}, {"label": "此前状态集合算法", "target": "state-set-reconstruction"}],
                    "unknowns": ["这里是同一静态快照的集合等价，不是生成器或运行时执行算法恢复。", "集合关系不包含列表顺序语义、转移条件、采样时点、混合权重或状态激活时间。"]})
    entries.append({**common, "id": "animation-name-query", "title": "离线名称查询CLI：按状态hash、标签hash或原文定位", "kind": "tool", "status": "observed",
                    "signature": "animation_names_probe.py --state-hash INT | --tag-hash INT | --text TEXT [--limit 1..100] — 本项目静态索引工具",
                    "summary": "只查当前保存的具名记录：attack_101状态770101480匹配112条，dinner_hurt标签878108615匹配541条，parry原文字样匹配133条。输出保留完整原记录、名称原位和64位ID字符串。parry只是文本查询，不能自动当成振刀成功事件。",
                    "code": [{"language": "powershell", "label": "实际可用CLI；无游戏内存读取或动作执行", "sourceKind": "project_source",
                              "content": "python -X utf8 tools/game-research/animation_names_probe.py --state-hash 770101480 --limit 2\npython -X utf8 tools/game-research/animation_names_probe.py --tag-hash 878108615 --limit 2\npython -X utf8 tools/game-research/animation_names_probe.py --text parry --limit 2"},
                             block(v["cli_cases"], "3项真实CLI验收计数；另有32位越界拒绝")],
                    "evidence": [evidence("validation.json", "3项实际CLI、原记录/行字节核验和全部输出指纹"),
                                 {"path": "tools/game-research/animation_names_probe.py", "sha256": sha(Path(__file__).with_name("animation_names_probe.py")), "detail": "本项目静态索引脚本，未冒充游戏API或方法体"}],
                    "relations": [{"label": "原位记录与覆盖范围", "target": "animation-name-scope"}, {"label": "静态有序对CLI", "target": "transition-wire-fields"}, {"label": "架刀/拼刀原备注区别", "target": "parry-effect-scope"}],
                    "unknowns": ["查询条数是本快照的静态记录数，不是正在运行的动画、网络事件或可操作窗口数量。", "同名攻击/闪避/架刀文本可能有多性别、武器或模式变体，实际选择规则仍缺消费者。"]})
    (DOC / "reference/entries-animation-names.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = """# 动画名称、状态/标签集合与ID域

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
"""
    (DOC / "animation-names.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "root_records": len(motions) + len(named), "state_names": s["unique_named_states"], "tag_names": s["unique_named_tags"]}))


if __name__ == "__main__":
    main()
