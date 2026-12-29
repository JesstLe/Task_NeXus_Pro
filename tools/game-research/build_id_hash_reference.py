"""Publish bounded hash exclusions; never label tool formulas as game code."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/id-hash"
DOC = ROOT / "docs/performance"
TOOLS = Path(__file__).parent


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def evidence(name, detail):
    path = OUT / name
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "detail": detail}


def main():
    s, v = read("summary.json"), read("validation.json")
    if not v["passed"] or v["validator_sha256"] != sha(TOOLS / "validate_id_hash.py"):
        raise ValueError("Validation missing or stale")
    if s["probe_sha256"] != sha(TOOLS / "id_hash_probe.py") or s["model_sha256"] != sha(TOOLS / "hash_seed_models.py"):
        raise ValueError("Candidate code changed")
    for name, expected in v["outputs_sha256"].items():
        if sha(OUT / name) != expected:
            raise ValueError("Validated artifact changed: " + name)
    cases = read("seed-inferences.json")
    fixed = read("fixed-candidate-screenings.json")
    totals = {"source_pairs": s["source_pairs"]["records"], "fixed_candidates": s["fixed_candidate_count"], "fixed_sample_size": len(s["sample_ordinals"]),
              "fixed_candidates_with_any_matches": s["fixed_positive_candidates"], "inverse_hypotheses": s["inverse_cases"], "shared_seed_fitting_cases": s["shared_seed_fitting_cases"],
              "independent_real_pair_forward_checks": sum(x["eligible_records"] for x in v["full_inverse_cases"]),
              "synthetic_checks": v["cross_language_synthetic_forward_and_inverse_checks"] + v["xxh64_library_synthetic_checks"] + v["xor_inverse_checks"]}
    common = {"module": "ID算法候选验证", "sources": [{"title": "64位ID候选排除与逆推报告", "url": "../id-hash.md"}]}
    src = s["original_payload"]
    source_ev = {"path": src["path"], "sha256": src["sha256"], "offset": src["manifest"]["payload_cab_offset"],
                 "detail": f"原TextAsset pathID={src['manifest']['path_id']}；offset属于CAB。101657个名称/ID对从payload原记录复读，反例offset属于payload。"}
    entries = [{**common, "id": "id-hash-candidate-scope", "title": "64位ID算法调查：154个固定候选与16个固定种子假设均未成立", "kind": "research_map", "status": "observed",
                "summary": "已检查128个确定性样本上的154个明确参数候选，全部0匹配。对FNV1/FNV1a、Murmur64A及短输入XXH64另作数学逆推，共16组编码/结束符组合；全部需要不同种子，无法用共享固定种子解释。这是有限候选排除，尚未恢复实际游戏ID函数，也不证明ID随机、加密或在服务端生成。",
                "code": [block(totals, "原始记录、样本/全量范围和独立正向核验分开计数"), block(fixed[:4], "154个固定参数筛选中的4个实际结果；完整定义和结果另存"), block(s["libraries"], "本地研究库版本与二进制指纹；不是游戏DLL")],
                "evidence": [source_ev, s["source_pairs"], evidence("fixed-candidate-screenings.json", "154个完整参数定义、128样本匹配序号"), evidence("seed-inferences.json", "16组逆推范围、种子统计及原位反例"), evidence("validation.json", "原CAB/记录复读、Rust/xxHash正向核验和输出指纹")],
                "relations": [{"label": "原始名称与ID两组范围", "target": "animation-id-domains"}, {"label": "逆推算法代码和边界", "target": "id-hash-seed-inference"}, {"label": "实际方法缺口", "target": "id-hash-native-gap"}],
                "unknowns": s["limits"]}]
    concise = [{k: value for k, value in row.items() if k != "counterexamples"} for row in cases]
    entries.append({**common, "id": "id-hash-seed-inference", "title": "本项目逆推工具：乘法模逆、右移异或逆与种子不一致反例", "kind": "algorithm_hypothesis", "status": "inferred",
                    "signature": "infer_fnv_seed / infer_murmur64a_seed / infer_xxh64_short_seed — 本项目候选验证函数，不是游戏方法",
                    "summary": "对可逆候选，逐个名称/ID对反推出唯一初始种子，再比较能否共享同一值。FNV/Murmur的12组表示各检查全部101657条；XXH64仅支持编码后长度<32字节的输入，4组分别检查32299/29422/1739/1533条。16组的每个推得种子均各不相同，最大共享桶都为1，已有两个不同种子反例即可排除各自固定种子假设。",
                    "code": [{"language": "python", "label": "完整项目候选/逆推源码；绝非反编译的游戏哈希方法", "sourceKind": "project_source", "content": (TOOLS / "hash_seed_models.py").read_text(encoding="utf-8")},
                             block(concise, "16组完整计数与输入表示；未支持的XXH64长输入不算入范围"),
                             block(cases[0]["counterexamples"][:2], "FNV1a/UTF-8原记录的两个实际反例：所需种子不同且各自正向还原ID")],
                    "evidence": [source_ev, evidence("seed-inferences.json", "全部16组参数及带源偏移/hash的反例"), {"path": "tools/game-research/hash_seed_models.py", "sha256": sha(TOOLS / "hash_seed_models.py"), "detail": "项目数学模型；模2^64、乘法逆元、循环移位和异或右移逆，原生实现未知"}],
                    "relations": [{"label": "独立验证与未恢复范围", "target": "id-hash-native-gap"}, {"label": "已证实的32位名字关联另列", "target": "animation-state-tag-names"}],
                    "unknowns": ["这些工具只排除明确候选；不是对任意seed、任意前后缀/输入构造、算法或组合的全局搜索。", "XXH64结论只覆盖所查短输入；没有把此逆函数扩展成未经证明的多lane长输入逆推。", "实际ID可能取决于未取得的其他输入或不同函数，目前没有足够证据选定任何一种解释。"],
                    "sources": common["sources"] + [{"title": "FNV参考定义 RFC 9923", "url": "https://datatracker.ietf.org/doc/rfc9923/"},
                                                   {"title": "Austin Appleby MurmurHash2原参考代码", "url": "https://github.com/aappleby/smhasher/blob/master/src/MurmurHash2.cpp"},
                                                   {"title": "xxHash v0.8.3算法说明", "url": "https://github.com/Cyan4973/xxHash/blob/v0.8.3/doc/xxhash_spec.md"}]})
    entries.append({**common, "id": "id-hash-native-gap", "title": "独立正向核验通过，但真实ID生成方法和Reader仍未恢复", "kind": "research_gap", "status": "unknown",
                    "summary": "101657个源名称/ID对均从原CAB payload复读；16组逆推经Rust或xxHash库独立正向运算，共1284877次还原原ID，另485项边界/Unicode/异或逆检查通过。它们证明候选排除所用数学和实现一致，不能证明实际游戏使用这些函数。未新增核心玩法方法、哈希生成调用或判定窗口。",
                    "code": [block({k: value for k, value in v.items() if k not in ("outputs_sha256", "full_inverse_cases")}, "独立核验报告；合成案例与真实名称/ID对分开"),
                             {"language": "rust", "label": "独立固定宽度正向核验器源码；本项目工具，未执行游戏模块", "sourceKind": "project_source", "content": (TOOLS / "hash_reference.rs").read_text(encoding="utf-8")},
                             {"language": "powershell", "label": "可复现候选验证与参考库生成", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/id_hash_probe.py\npython -X utf8 tools/game-research/validate_id_hash.py\npython -X utf8 tools/game-research/build_id_hash_reference.py"}],
                    "evidence": [evidence("validation.json", "Rust源/编译器/工具指纹、1284877次真实正向核验及485项边界检查"),
                                 {"path": "tools/game-research/hash_reference.rs", "sha256": sha(TOOLS / "hash_reference.rs"), "detail": "独立语言的研究正向实现，没有把项目工具反汇编成游戏代码"}],
                    "relations": [{"label": "全链路未恢复范围", "target": "chain-coverage"}, {"label": "动画选择与字段限制", "target": "animation-id-domains"}, {"label": "候选数据和模型", "target": "id-hash-candidate-scope"}],
                    "unknowns": ["64位ID原函数、输入构造/标准化、Reader/Binding调用路径和64位核心方法映射仍未知。", "128个样本的固定参数阴性不扩称全101657条均已计算所有154种算法；全量范围属于16组逆推，各自长度限制明确。", "不继续把盲猜seed当作主要定位路径；下一步核对可读类型、生成Reader和明确输入构造/消费者。"]})
    (DOC / "reference/entries-id-hash.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = """# 64位ID算法候选排除与种子逆推

更新于2026-10-23，第十三阶段。本批复用101657个已验证名称/ID对，不新增游戏源包解码，不启动游戏或执行游戏DLL。结论是明确候选不成立，尚未识别实际64位游戏ID生成函数、Reader或消费者。项目工具公式与原生代码恢复严格分开。

## 固定参数候选与范围

输入来自animation_info_archive根f1完整记录，名字和ID均唯一。motions.json与前阶段验证指纹一致，并再次从原CAB的payload逐条核对名字、uint64 ID、offset和记录SHA256。

在原顺序每794条选取、取前128项，筛选154个完整参数候选：MD5/SHA1/SHA256/SHA512/BLAKE2b/BLAKE2s摘要首/末8字节和两种字节序；FNV1/FNV1a；XXH64/XXH3-64及XXH3-128截半/XOR；Murmur64A；CityHash64/128；Murmur3 x64/x86的两个64位部分。各自编码和固定seed清单完整记录在fixed-candidate-screenings.json，全部0/128匹配。

这不是对所有算法、所有seed或所有输入构造的穷举，更不是全101657项都执行了全部154种固定参数组合。一个反例即可否定某个确定公式适用于全部名称；128个样本不能证明实际算法属于哪一类。

候选公式参考[FNV RFC 9923](https://datatracker.ietf.org/doc/rfc9923/)、[Austin Appleby公开MurmurHash2代码](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash2.cpp)及[xxHash v0.8.3说明](https://github.com/Cyan4973/xxHash/blob/v0.8.3/doc/xxhash_spec.md)。这些是公开算法参考，不是永劫无间源码。

## 从数学逆运算排除共享固定seed

继续猜固定常量收益有限。对FNV1/FNV1a和Murmur64A，逐步逆转模2^64的乘法与异或；奇数乘数在该模数下有唯一乘法逆元。右移异或y=x XOR (x>>s)也可通过有限次移位异或精确逆转。XXH64对<32字节输入的单累加器路径同样可逐步逆转乘法、循环移位和异或。

本项目hash_seed_models.py包含完整正向和逆推函数；它们是验证假设的研究代码，没有游戏原生地址或函数签名。参考库明确标为project_source，没有将自编函数冒充反编译结果。

每个候选分别使用UTF-8/UTF-16LE，并区分不加结束符与追加一个NUL字符，合计16组。FNV1/FNV1a/Murmur64A的12组各覆盖全部101657项；XXH64仅取编码后长度<32字节，4组分别32299、29422、1739、1533项。结束符在编码之前追加，因此UTF-16LE的NUL是两个零字节。

每一组推得的种子在该组全不相同，最大相同种子桶为1。两个不同种子的原位反例已足以排除该组共享固定seed，全部输入又复核了统计。这里不排除不同输入构造、其他算法或组合，也不推断ID随机、加密或在服务端生成。32位状态/标签CRC关联仍成立，与64位ID问题属于不同域。

## 独立正向核验

仅有逆函数自身返回结果还不足以排除实现错误。validate_id_hash.py从原payload复读101657个真实名字/ID对，再把各个推得seed和同一输入交给独立正向实现：FNV/Murmur由本项目Rust固定宽度核验器计算，XXH64由固定xxhash库计算。合计1284877次正向结果全部等于原ID。这验证了逆推与对应候选运算，不能反向证明原游戏使用该候选。

另有485项合成/边界检查，覆盖0、1、高位和全1种子，0..128字节的多个长度边界、Unicode、NUL、右移异或逆和XXH64长输入明确拒绝。合成案例不当作游戏行为证据。Rust源、编译器版本、生成工具hash与全部输出hash记录在validation.json。

研究依赖仅安装在被忽略的tools/game-research/python：xxhash 3.6.0（内部xxHash 0.8.2）、cityhash 0.4.10、mmh3 5.2.0。固定wheel SHA256和安装来源在id-hash目录的两个pip report中，运行二进制指纹在summary中。这些是离线研究工具，不是游戏DLL，未更改应用运行栈或游戏目录。

## API和可复现文件

项目数学函数：infer_fnv_seed(data,result,xor_first)、infer_murmur64a_seed(data,result)、infer_xxh64_short_seed(data,result)、undo_xor_right(value,shift)。均使用明确的64位原位运算。XXH64输入长度上限按编码后字节计算，不按字符数；>=32明确拒绝，不把未实现分支算作阴性。

```powershell
python -X utf8 tools/game-research/id_hash_probe.py
python -X utf8 tools/game-research/validate_id_hash.py
python -X utf8 tools/game-research/build_id_hash_reference.py
```

validator需要本机Rust编译器，用于生成独立正向工具。游戏目录只读，工具、PDB与分析结果写入ignored artifacts/game-research/id-hash。fixed-candidate-screenings.json保存154项完整参数和样本结果；seed-inferences.json保存16组范围、唯一seed计数和反例的原名字/ID/offset/hash；summary.json保存固定源和研究依赖指纹；validation.json保存全部集中核验。所有64位ID/seed在JSON中为字符串，无不安全JavaScript整数。可检索入口：[ID算法候选验证](reference/index.html#entry=id-hash-candidate-scope)。页面验收另见reference/README.md。

## 未恢复与下一步

本轮没有恢复实际ID哈希函数、输入标准化/拼接、原生Reader/Binding或保护核心的方法映射；也没有得到新的攻击、闪避、振刀执行窗口。已取得的名字与数据引用仍可精确查询，不必在未知ID算法上强行替换公式。

后续把重点转向可读类型、实际输入构造和调用者/Reader定位；新的算法假设须由这些线索引出，避免无限增加热门哈希候选。受保护核心和消费者缺口依旧明确记录，全链路目标继续进行。已交付TN4.2便携包不覆盖，真实游戏仍暂缓。
"""
    (DOC / "id-hash.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), **totals}))


if __name__ == "__main__":
    main()
