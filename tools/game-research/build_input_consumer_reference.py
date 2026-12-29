"""Build three input/action reference entries from two explicitly frozen probes.

This builder runs neither probe and never expands their research scope. Required
SHA arguments prevent an intermediate native investigation from being published.
All input manifests and their complete byte hashes are checked before writing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
ART = ROOT / "artifacts/game-research"
DOC = ROOT / "docs/performance"
OUTPUT = DOC / "reference/entries-input-consumers.json"
LIMIT = 180000


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def local(path):
    path = Path(str(path).replace("\\", "/"))
    return path if path.is_absolute() else ROOT / path


def rel(path):
    path = Path(path)
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path).replace("\\", "/")


def block(value, label):
    content = json.dumps(value, ensure_ascii=False, indent=2)
    assert len(content.encode("utf-8")) <= 200000, label
    return {"language": "json", "sourceKind": "raw_excerpt", "label": label, "content": content}


def rows_blocks(rows, label):
    """Preserve every supplied record, bounding UTF-8 bytes rather than chars."""
    if not rows:
        return [block([], label + "，明确空结果")]
    result, pending = [], []
    for row in rows:
        candidate = json.dumps(pending + [row], ensure_ascii=False, indent=2)
        if pending and len(candidate.encode("utf-8")) > LIMIT:
            result.append(block(pending, f"{label}，第{len(result) + 1}组"))
            pending = []
        pending.append(row)
        assert len(json.dumps(pending, ensure_ascii=False, indent=2).encode("utf-8")) <= 200000, label
    if pending:
        result.append(block(pending, f"{label}，第{len(result) + 1}组"))
    return result


def source_blocks(path, label):
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    result, pending, first, size = [], [], 1, 0
    for number, line in enumerate(lines, 1):
        line_size = len(line.encode("utf-8"))
        assert line_size <= LIMIT, path
        if pending and size + line_size > LIMIT:
            result.append({"language": "python", "sourceKind": "project_source",
                           "label": f"{label}，原行{first}..{number - 1}", "content": "".join(pending)})
            pending, first, size = [], number, 0
        pending.append(line)
        size += line_size
    if pending:
        result.append({"language": "python", "sourceKind": "project_source",
                       "label": f"{label}，原行{first}..{len(lines)}", "content": "".join(pending)})
    assert "".join(c["content"] for c in result) == path.read_text(encoding="utf-8")
    return result


def evidence(path, detail):
    path = local(path)
    return {"path": rel(path), "sha256": sha(path), "detail": detail}


def relations(*pairs):
    return [{"label": label, "target": target} for label, target in pairs]


def verify_bundle(name, probe_name, summary_sha, probe_sha):
    summary_path = ART / name / "summary.json"
    probe_path = TOOLS / probe_name
    assert len(summary_sha) == len(probe_sha) == 64
    assert sha(summary_path) == summary_sha, f"summary is not frozen: {name}"
    assert sha(probe_path) == probe_sha, f"probe is not frozen: {probe_name}"
    summary = read(summary_path)
    assert summary["passed"] is True and summary["probe_sha256"] == probe_sha
    manifest_ref = summary["input_manifest"]
    manifest_path = local(manifest_ref["path"])
    assert sha(manifest_path) == manifest_ref["sha256"]
    manifest = read(manifest_path)
    inputs = manifest["inputs"]
    assert len(inputs) == manifest_ref["count"] and inputs
    seen = set()
    for item in inputs:
        path = local(item["path"])
        key = str(path.resolve()).lower()
        assert key not in seen, item["path"]
        seen.add(key)
        assert path.stat().st_size == item["bytes"] and sha(path) == item["sha256"], item["path"]
    if name == "input-consumer-leads":
        assert all(c["passed"] is True for c in summary["checks"])
    else:
        assert name == "input-consumer-native"
        validation = summary["validation"]
        assert validation["all_three_source_hashes_match_fixed_index"] is True
        assert validation["resource_key_bindings"] == 3
        assert validation["exact_search_count_rechecks"] == 36
    return summary, inputs, [evidence(summary_path, "本批明确冻结的passed结果；不等于游戏行为验收"),
                             evidence(manifest_path, "全输入闭包：每个输入当前长度及完整SHA均已复读"),
                             evidence(probe_path, "完整本项目研究代码，不是游戏消费函数源码")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for prefix in ("leads", "native"):
        parser.add_argument(f"--{prefix}-summary-sha256", required=True)
        parser.add_argument(f"--{prefix}-probe-sha256", required=True)
    args = parser.parse_args()
    leads, lead_inputs, lead_evidence = verify_bundle(
        "input-consumer-leads", "input_consumer_leads_probe.py", args.leads_summary_sha256, args.leads_probe_sha256)
    native, native_inputs, native_evidence = verify_bundle(
        "input-consumer-native", "input_consumer_native_probe.py", args.native_summary_sha256, args.native_probe_sha256)
    assert len(leads["configs"]) == 3 and len(leads["event"]["chains"]) == 3
    assert leads["reverse_reference_audit"]["exported_full_MB_trees"] == 869
    assert leads["reverse_reference_audit"]["target_object_PPtr_matches"] == []
    assert len(leads["named_consumer_metadata"]) == 9
    assert all(r["selected_instance_count"] == 0 for r in leads["named_consumer_metadata"])
    verify_native_scope(native, native_inputs, leads)
    frozen_inputs = {item["path"]: item for item in lead_inputs}
    report_path = ROOT / "artifacts/game-research/combat-structured/structured-probe.json"
    assert rel(report_path) in frozen_inputs
    report = read(report_path)
    cab_path = local(leads["assetbundle"]["source"]["path"])
    raw_cab = cab_path.read_bytes()
    original_slices = []
    for config in leads["configs"]:
        for part in ("object", "script"):
            item = config[part]
            raw = raw_cab[item["cab_offset"]:item["cab_offset"] + item["bytes"]]
            assert hashlib.sha256(raw).hexdigest() == item["raw_sha256"]
            original_slices.append({"class": config["class"], "part": part, **item, "raw_hex": raw.hex()})
    script_metadata = []
    for f in report["files"]:
        if Path(f["path"]).name != cab_path.name:
            continue
        for config in leads["configs"]:
            row = next(o for o in f["objects"] if o["path_id"] == config["script"]["path_id"])
            script_metadata.append({"source": config["source"], "location": config["script"], "script": row["script"]})
    payload = local(leads["event"]["source"]["path"]).read_bytes()
    event = leads["event"]
    event_raw = payload[event["value_offset"]:event["value_offset"] + event["bytes"]]
    assert hashlib.sha256(event_raw).hexdigest() == event["record_sha256"]
    action_source = ROOT / "artifacts/game-research/global-events/referenced-actions.json"
    assert rel(action_source) in frozen_inputs
    action_ids = {r["action"]["id"] for r in event["chains"]}
    selected_actions = [r for r in read(action_source) if r["id"] in action_ids]
    assert len(selected_actions) == 3
    metadata_source = next(f for f in report["files"] if Path(f["path"]).name == "globalgamemanagers.assets")
    selected_metadata = []
    for candidate in leads["named_consumer_metadata"]:
        obj = next(o for o in metadata_source["objects"] if o["path_id"] == candidate["path_id"])
        assert obj["byte_start"] == candidate["file_offset"]
        selected_metadata.append({**candidate, "original_standard_metadata": obj["script"]})
    common = {"module": "输入与动作消费入口", "sources": [
        {"title": "真实配置、资源键及动作链调查", "url": "../input-consumer-leads.md"},
        {"title": "配置/事件最终结果", "url": "../../../artifacts/game-research/input-consumer-leads/summary.json"},
        {"title": "原生可见范围最终结果", "url": "../../../artifacts/game-research/input-consumer-native/summary.json"},
        {"title": "完整本项目数据复验脚本", "url": "../../../tools/game-research/input_consumer_leads_probe.py"},
        {"title": "完整本项目原生精确可见性脚本", "url": "../../../tools/game-research/input_consumer_native_probe.py"},
    ]}
    entries = [
        {**common, "id": "input-consumer-config", "title": "三个真实输入配置：原CAB脚本PPtr、资源键与反向引用",
         "kind": "data_relation", "status": "observed",
         "summary": "原CAB独立复读DeviceInputConfig、ActionBreakQueueConfig、CrossStateInputCacheConfig及各自MonoScript；AssetBundle三个精确资源键和preload范围真实指向对象/脚本。869个完整MB树没有其他PPtr持有这三个配置；432个未解析正文及运行时资源加载不在该阴性范围。",
         "code": [block(leads["assetbundle"], "原AssetBundle的准确CAB位置、大小和字节SHA；序列化数据不是函数"),
                  *rows_blocks(leads["configs"], "三对象完整真实类型树、PPtr和容器记录"),
                  *rows_blocks(script_metadata, "三个原CAB脚本的全部标准MonoScript字段"),
                  *rows_blocks(original_slices, "6个原序列化对象的完整原始字节及准确位置；不作为反汇编"),
                  block(leads["reverse_reference_audit"], "实际完整树反向PPtr核对与未解析边界"),
                  block(leads["state_links"], "继承的44状态连接；不补造时间单位或动作枚举"),
                  *rows_blocks(leads["checks"], "本批独立原CAB/wire/DDBL复读及一致性检查"),
                  *source_blocks(TOOLS / "input_consumer_leads_probe.py", "完整本项目有界调查与复验代码；不是游戏方法"),
                  *rows_blocks(lead_inputs, "全部输入来源/长度/SHA闭包；逐文件复读通过")],
         "evidence": lead_evidence + [evidence(cab_path, "原普通CAB；3配置+3脚本+1 AssetBundle复读，安装目录不变")],
         "relations": relations(("旧输入字段", "combat-input-config"), ("QuickShock队列", "combat-action-break-queue"),
                                ("跨状态缓存", "combat-cross-state-input-cache"), ("状态域与44成员", "input-state-guard-links"),
                                ("事件与Logic缺口", "input-consumer-event"), ("原生可见范围", "input-consumer-native"),
                                ("初始化层最新边界", "logic-next")),
         "unknowns": ["InputConfig是对象名，原脚本类为DeviceInputConfig；未取得名为InputConfigSet的消费方法。",
                      "资源目录引用不证明运行时已装载或读取；所有脚本文件位置均不是方法RVA。",
                      "输入位枚举、缓存时间单位、消费时钟、读取字段的实际函数及准确判定窗口均未知。"]},
        {**common, "id": "input-consumer-event", "title": "event28的原字节链：f100 → 三Action → 三个仅ID的Logic行",
         "kind": "data_relation", "status": "observed",
         "summary": "精确257B事件正文在payload3605，f100两条f1和一条f4整数连接Action3605853/3606009/3605940，继而连接Logic3631171/3631092/3631364。Logic行均只有4B行ID，没有实现。另列九个Reader/GenBinding/DoBattleAction等MonoScript对象身份，当前七文件没有关联实例。",
         "code": [block(event, "完整event28、原wire路径/偏移/varint和3条Action→Logic原字节链"),
                  block({"payload_offset": event["value_offset"], "bytes": event["bytes"], "sha256": event["record_sha256"],
                         "raw_hex": event_raw.hex()}, "真实257B事件正文；field3/wire号没有命名成回调函数"),
                  *rows_blocks(selected_actions, "三条Action全部原字段别名、完整rawhex、行偏移与SHA"),
                  *rows_blocks(selected_metadata, "9个已有MonoScript身份及完整标准元数据；无方法体，两个同名Reader分列"),
                  block(leads["prior_search_scope"], "旧完整查询的明确范围与阴性；本批没有重新做全ID扫描"),
                  block(leads["conclusion"], "项目下一研究目标与尚未取得的消费/时间/窗口证据")],
         "evidence": lead_evidence + [evidence(action_source, "3条所引Action的完整数据取自此冻结3474行集合"),
                                      evidence(local(event["source"]["path"]), "真实事件payload；偏移域与CAB/DDBL分别标明")],
         "relations": relations(("全局6120数据关联", "global-event-action-links"), ("原do备注角色限制", "global-event-comment-roles"),
                                ("Reader字段定义缺口", "schema-generated-reader-gap"), ("事件分发缺口", "global-event-dispatch-gap"),
                                ("原DDBL行格式", "xls-action-records"), ("真实配置入口", "input-consumer-config"),
                                ("原生可见范围", "input-consumer-native"), ("初始化层最新边界", "logic-next")),
         "unknowns": ["这是PVP怒气增益反应配置，不是基础振刀成功窗口。",
                      "do备注和数据前后关系不证明AND/OR、短路、调用顺序或实际触发。",
                      "Logic ID不是代码地址；Gen/Reader类名不等于已经获得字段schema、注册项或调用体。"]},
        native_entry(common, native, native_inputs, native_evidence),
    ]
    expected_ids = ["input-consumer-config", "input-consumer-event", "input-consumer-native"]
    assert [entry["id"] for entry in entries] == expected_ids
    for entry in entries:
        for code in entry["code"]:
            assert len(code["content"].encode("utf-8")) <= 200000
            assert code["sourceKind"] in {"raw_excerpt", "project_source", "disassembly"}
    OUTPUT.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"entries": len(entries), "source_blocks": sum(len(e["code"]) for e in entries),
                      "input_hashes_verified": {"leads": len(lead_inputs), "native": len(native_inputs)},
                      "output_sha256": sha(OUTPUT), "builder_sha256": sha(Path(__file__))}, ensure_ascii=False))


def native_entry(common, native, native_inputs, native_evidence):
    """Keep the entire bounded native report; no missing subsection is inferred."""
    result_keys = ('counts', 'scope', 'encodings', 'limits')
    covered = set(result_keys) | {'needles', 'files'}
    codes = [block({key: native[key] for key in result_keys}, "精确查询结果、范围与未确认事项"),
             *rows_blocks(native['needles'], "六个实际类型名与完整资源键"),
             *rows_blocks(native['files'], "三原生文件的完整36项查询与PE映射"),
             block({key: value for key, value in native.items() if key not in covered}, "完整版本、输入指纹与复验元数据")]
    counts = native["counts"]
    return {**common, "id": "input-consumer-native", "title": f"三个PE的36项精确名称/资源键查询：{counts['exact_byte_occurrences']}处磁盘字节命中",
            "kind": "research_map", "status": "observed",
            "summary": f"只核对主EXE、UnityPlayer.dll、GameAssembly.dll实际磁盘共{counts['original_unique_bytes']}字节，6个固定类型名/精确资源键×UTF-8及UTF-16LE，共36组合，命中{counts['exact_byte_occurrences']}处。直接引用审核启动{counts['direct_reference_audits_started']}次，证明的原生加载调用者为0。完整坐标/映射及阴性范围全部保留，不推广至未观察的运行时映像。",
            "code": [*codes,
                     *source_blocks(TOOLS / "input_consumer_native_probe.py", "完整本项目原生精确可见性代码；不是游戏函数源码"),
                     *rows_blocks(native_inputs, "原生调查全部输入闭包；磁盘文件完整SHA逐项复读")],
            "evidence": native_evidence,
            "relations": relations(("真实资源键来源", "input-consumer-config"), ("Action与Reader身份", "input-consumer-event"),
                                   ("旧Unity Raw Input导入", "input-native-unity-imports"),
                                   ("旧SDL边界", "input-native-scope"), ("Reader/类型缺口", "schema-generated-reader-gap"),
                                   ("初始化层最新边界", "logic-next"), ("判定窗口证据缺口", "combat-window-evidence-gap")),
            "unknowns": ["磁盘静态精确字符串范围不是整个运行时、所有编码或全部安装文件的穷举。",
                         "MonoScript、字符串、数据引用和实际读取/调用是不同证据等级。",
                         "本条不增加已恢复玩法函数数量，也没有游戏实测帧数或输入延迟结论。"]}


def verify_native_scope(native, native_inputs, leads):
    assert len(native_inputs) == 5 and len(native["files"]) == 3
    assert native["encodings"] == ["UTF8", "UTF16LE"]
    expected_text = {r["class"] for r in leads["configs"]} | {r["container_key"] for r in leads["configs"]}
    needles = native["needles"]
    assert len(needles) == 6 and {r["text"] for r in needles} == expected_text
    by_id = {r["id"]: r for r in needles}
    pairs = {(key, encoding) for key in by_id for encoding in native["encodings"]}
    input_by_path = {str(local(item["path"]).resolve()).lower(): item for item in native_inputs}
    expected_files = {"NarakaBladepoint.exe", "UnityPlayer.dll", "GameAssembly.dll"}
    assert {r["file"] for r in native["files"]} == expected_files
    total, started, mapped = 0, 0, 0
    for file in native["files"]:
        item = input_by_path[str(local(file["path"]).resolve()).lower()]
        assert file["bytes"] == item["bytes"] and file["sha256"] == item["sha256"]
        assert file["fixed_fingerprint_verified"] is True and file["pe"]["machine"] == "0x8664"
        assert len(file["searches"]) == 12
        assert {(r["needle_id"], r["encoding"]) for r in file["searches"]} == pairs
        file_total = 0
        for search in file["searches"]:
            assert search["text"] == by_id[search["needle_id"]]["text"]
            assert search["count"] == len(search["hits"])
            file_total += search["count"]
            mapped += sum(r["file_backed"] for r in search["hits"])
        total += file_total
        audit = file["direct_reference_audit"]
        if not file_total:
            assert audit["performed"] is False and audit["references"] == []
        started += audit["performed"]
    counts = native["counts"]
    assert counts["original_PE_files"] == 3 and counts["exact_patterns"] == 6
    assert counts["file_pattern_encoding_pairs"] == 36 and counts["exact_byte_occurrences"] == total
    assert counts["original_unique_bytes"] == sum(r["bytes"] for r in native["files"])
    assert counts["direct_reference_audits_started"] == started and counts["native_loading_callers_proved"] == 0
    assert native["validation"]["hit_original_byte_rechecks"] == total
    assert native["validation"]["mapped_hit_roundtrips"] == mapped


if __name__ == "__main__":
    main()
