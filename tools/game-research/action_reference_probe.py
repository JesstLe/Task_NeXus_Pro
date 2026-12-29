"""Cross-locate fixed BattleAction integers in already extracted wire payloads.

Reads only workspace evidence. Exact numeric/bit-pattern matches are candidate
associations, never proof of an enum, schema, runtime consumer, or action call.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path
import struct
import sys

BASE = Path(__file__).resolve().parents[2]
OUTPUT = BASE / "artifacts/game-research/action-links"
XLS = BASE / "artifacts/game-research/xls-format"
PINNED = {
    "artifacts/game-research/xls-format/selected-records.json": "d0238f93976d60a5a9046b7661f8285150a13f7ae89169fd8c015081939cfb2e",
    "artifacts/game-research/xls-format/BattleAction-index.json": "99f71c0eef8c78712b35ae066b3ec6de1f839de5d7f04d5a18eeb7361dd3d0fe",
    "artifacts/game-research/xls-format/decoded/BattleAction.ddbl": "eb5ebb6b65ed512c6776644727c1d2f439535c824b6556b89e9f01b4a6236af4",
    "artifacts/game-research/combat/target-archives.json": "164679523878b7fd6a3f590436035e646f205696d2c660f82976dc3cf22319de",
    "artifacts/game-research/network/summary.json": "30dda0fd348f8cddcc11836822cab6c3f7a535cf8c4af519715d261a6081bded",
    "tools/game-research/schema_probe.py": "c2c255a02102eccc4e32894b42e87dfea8f8ee7f03a125619a64c2649dcb5062",
}
MAX_DEPTH = 12
MAX_NODES = 2_000_000
MAX_FIELDS = 8_000_000
MAX_HITS = 50_000
MAX_PACKED_ELEMENTS = 2_000_000
EXPECTED_ROW_IDS = [3601464, 3601719, 3602451, 3603790, 3603800, 3605426, 3605427]
LIMIT_COUNTERS = ["nodes_pruned_at_limit", "nodes_pruned_at_field_limit", "children_pruned_at_depth_limit",
                  "hits_not_retained_at_limit", "packed_element_limit_containers"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode_varint(number):
    out = bytearray()
    while number >= 128:
        out.append((number & 127) | 128)
        number >>= 7
    out.append(number)
    return bytes(out)


def raw_pattern_diagnostic(data, targets):
    """Independent byte-pattern check; never promoted to a wire-field match."""
    result = []
    for target in sorted(targets):
        encodings = {"canonical_unsigned_varint": encode_varint(target),
                     "little_endian_u32": target.to_bytes(4, "little"), "little_endian_u64": target.to_bytes(8, "little")}
        row = {"target": target, "encodings": {}}
        for label, needle in encodings.items():
            pos, count, examples = data.find(needle), 0, []
            while pos >= 0:
                count += 1
                if len(examples) < 20:
                    examples.append(pos)
                pos = data.find(needle, pos+1)
            row["encodings"][label] = {"hex": needle.hex(" "), "count": count, "first_20_offsets": examples}
        result.append(row)
    return result


def load_pinned(relative):
    data = (BASE / relative).read_bytes()
    if sha(data) != PINNED[relative]:
        raise ValueError(f"Fixed evidence changed: {relative}")
    return data


def json_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def source_targets():
    selected = json.loads(load_pinned("artifacts/game-research/xls-format/selected-records.json"))
    index = json.loads(load_pinned("artifacts/game-research/xls-format/BattleAction-index.json"))
    decoded = load_pinned("artifacts/game-research/xls-format/decoded/BattleAction.ddbl")
    if sorted(x["id"] for x in selected) != EXPECTED_ROW_IDS:
        raise ValueError("Selected row set changed")
    logic = {row["id"]: row for table in index["tables"] if table["name"] == "BattleAction_ActionLogic" for row in table["rows"]}
    rows, targets = [], collections.defaultdict(list)
    for record in selected:
        raw = bytes.fromhex(record["raw_record_hex"])
        offset = record["offset"]
        if len(raw) != record["bytes"] or sha(raw) != record["sha256"] or decoded[offset:offset+len(raw)] != raw:
            raise ValueError(f"Selected row bytes differ: {record['id']}")
        row_id, chars = struct.unpack_from("<II", raw)
        after = 8 + 2 * chars
        label = raw[8:after].decode("utf-16-le")
        if row_id != record["id"] or after != record["after_text_offset_in_row"] or label != record["utf16_after_id"]:
            raise ValueError("Selected record framing differs")
        value = struct.unpack_from("<I", raw, after)[0]
        logic_row = logic.get(value)
        if logic_row:
            logic_bytes = decoded[logic_row["offset"]:logic_row["offset"] + logic_row["bytes"]]
            if sha(logic_bytes) != logic_row["sha256"] or struct.unpack_from("<I", logic_bytes)[0] != value:
                raise ValueError("ActionLogic row reference differs")
        row = {"row_id": row_id, "label": label, "source_table": record["table"],
               "decoded_row_offset": offset, "row_bytes": len(raw), "row_sha256": sha(raw),
               "post_text_u32": value, "post_text_offset_in_row": after,
               "post_text_offset_in_decoded_file": offset + after, "post_text_raw_hex": raw[after:after+4].hex(" "),
               "present_in_ActionLogic_id_set": bool(logic_row),
               "matching_ActionLogic_row": {k: logic_row[k] for k in ["id", "offset", "bytes", "sha256"]} if logic_row else None}
        rows.append(row)
        targets[row_id].append({"role": "selected_row_id", "source_row_id": row_id, "label": label})
        targets[value].append({"role": "u32_immediately_after_label", "source_row_id": row_id, "label": label})
    if not all(row["present_in_ActionLogic_id_set"] for row in rows):
        raise ValueError("Expected numeric membership in the fixed ActionLogic ID set differs")
    return rows, dict(targets)


def sources():
    combat = json.loads(load_pinned("artifacts/game-research/combat/target-archives.json"))
    network = json.loads(load_pinned("artifacts/game-research/network/summary.json"))
    result = []
    for row in combat:
        result.append({"path": row["export"].replace("\\", "/"), "name": row["name"], "category": "combat",
                       "sha256": row["sha256"], "bytes": row["bytes"], "payload_cab_offset": row["payload_cab_offset"],
                       "unity_path_id": str(row["path_id"])})
    for row in network["records"]:
        result.append({"path": "artifacts/game-research/network/" + row["name"] + ".bytes", "name": row["name"],
                       "category": "network", "sha256": row["payload_sha256"], "bytes": row["payload_bytes"],
                       "payload_cab_offset": row["payload_cab_offset"], "unity_path_id": str(row["path_id"])})
    actual = {p.relative_to(BASE).as_posix() for folder, glob in [(BASE / "artifacts/game-research/combat", "*_archive.bytes"),
              (BASE / "artifacts/game-research/network", "*.bytes")] for p in folder.glob(glob)}
    if actual != {r["path"] for r in result} or len(result) != 16:
        raise ValueError("Fixed 11 combat / 5 network payload set changed")
    return sorted(result, key=lambda r: r["path"])


def field_rows(data, base, fields):
    seen, result = collections.Counter(), []
    for index, (number, wire, value, begin, start) in enumerate(fields):
        occurrence = seen[number]
        seen[number] += 1
        _, tag_end = varint(data, begin)
        end = fields[index+1][3] if index+1 < len(fields) else len(data)
        value_start = tag_end if wire == 0 else start
        result.append({"number": number, "wire": wire, "value": value, "begin": begin,
                       "value_start": value_start, "end": end, "occurrence": occurrence,
                       "tag_hex": data[begin:tag_end].hex(" "), "absolute_tag": base+begin,
                       "absolute_value": base+value_start})
    return result


def brief_fields(rows):
    result = []
    for f in rows[:20]:
        row = {"field": f["number"], "wire": f["wire"], "occurrence": f["occurrence"], "tag_offset": f["absolute_tag"]}
        if f["wire"] == 0:
            row["unsigned_raw_value"] = f["value"]
        else:
            row.update(bytes=len(f["value"]), head16_hex=f["value"][:16].hex(" "))
            if f["wire"] == 2 and len(f["value"]) <= 120:
                try:
                    text = f["value"].decode("utf-8")
                    if text and all(c.isprintable() for c in text):
                        row["utf8_text_candidate"] = text
                except UnicodeDecodeError:
                    pass
        result.append(row)
    return {"fields_total": len(rows), "fields_shown": len(result), "first_fields": result}


def scan_payload(data, targets):
    counts = collections.Counter()
    failures = collections.Counter()
    hits = []
    fixed_needles = {(width, target): target.to_bytes(width, "little") for width in [4, 8] for target in targets}

    def add_hit(target, mode, raw, value_offset, f, path, parent, top, packed_index=None, ambiguous=False):
        counts["matched_interpretations"] += 1
        if len(hits) >= MAX_HITS:
            counts["hits_not_retained_at_limit"] += 1
            return
        row = {"target": target, "match_mode": mode, "field_path": path,
               "path_text": "/".join(f"f{x['field']}[{x['occurrence']}]" for x in path),
               "tag_offset": f["absolute_tag"], "value_offset": value_offset, "raw_value_hex": raw.hex(" "),
               "field_tag_hex": f["tag_hex"], "nested_message_edges_are_candidates": len(path) > 1,
               "top_level_occurrence": top, "parent_summary": parent}
        if packed_index is not None:
            row.update(packed_element_index=packed_index, container_also_wire_compatible=ambiguous,
                       packed_interpretation_requires_schema=True)
        hits.append(row)

    def packed(f, path, parent, top, compatible):
        value = f["value"]
        if not value:
            return
        counts["packed_varint_attempts"] += 1
        pos, elements, candidates = 0, 0, []
        try:
            while pos < len(value) and elements < MAX_PACKED_ELEMENTS:
                begin = pos
                number, pos = varint(value, pos)
                if number in targets:
                    candidates.append((number, begin, pos, elements))
                elements += 1
            if pos < len(value):
                counts["packed_element_limit_containers"] += 1
            else:
                counts["packed_varint_full_containers"] += 1
                for number, begin, end, element in candidates:
                    add_hit(number, "packed_unsigned_varint_candidate", value[begin:end], f["absolute_value"]+begin,
                            f, path, parent, top, element, compatible)
        except ValueError:
            counts["packed_varint_rejected_containers"] += 1
        for width in [4, 8]:
            if len(value) % width:
                continue
            counts[f"packed_fixed{width*8}_aligned_containers"] += 1
            for target in targets:
                needle = fixed_needles[width, target]
                start = value.find(needle)
                while start >= 0:
                    if start % width == 0:
                        add_hit(target, f"packed_fixed{width*8}_unsigned_bit_pattern_candidate", needle,
                                f["absolute_value"]+start, f, path, parent, top, start//width, compatible)
                    start = value.find(needle, start+1)

    def walk(value, base, fields, prefix, depth, top):
        if counts["wire_nodes_visited"] >= MAX_NODES:
            counts["nodes_pruned_at_limit"] += 1
            return
        counts["wire_nodes_visited"] += 1
        counts["max_depth_seen"] = max(counts["max_depth_seen"], depth)
        if counts["wire_fields_visited"] + len(fields) > MAX_FIELDS:
            counts["nodes_pruned_at_field_limit"] += 1
            return
        counts["wire_fields_visited"] += len(fields)
        rows = field_rows(value, base, fields)
        summary = brief_fields(rows)
        if depth == 1 and top:
            top = dict(top, candidate_record_summary=summary)
        for index, f in enumerate(rows):
            path = prefix + [{"field": f["number"], "wire": f["wire"], "occurrence": f["occurrence"]}]
            selected_top = top if top else {"ordinal_zero_based": index, "field": f["number"], "wire": f["wire"],
                 "occurrence": f["occurrence"], "tag_offset": f["absolute_tag"], "value_offset": f["absolute_value"],
                 "encoded_bytes": f["end"]-f["begin"], "candidate_record_only": f["wire"] == 2}
            if f["wire"] == 0 and f["value"] in targets:
                add_hit(f["value"], "wire0_unsigned_varint", value[f["value_start"]:f["end"]], f["absolute_value"], f, path, summary, selected_top)
            elif f["wire"] in (1, 5):
                number = int.from_bytes(f["value"], "little")
                if number in targets:
                    add_hit(number, f"wire{f['wire']}_unsigned_bit_pattern", f["value"], f["absolute_value"], f, path, summary, selected_top)
            elif f["wire"] == 2:
                counts["length_delimited_containers"] += 1
                nested = None
                if depth >= MAX_DEPTH:
                    counts["children_pruned_at_depth_limit"] += 1
                else:
                    counts["nested_wire_attempts"] += 1
                    try:
                        nested = wire_fields(f["value"])
                        counts["nested_wire_full_containers"] += 1
                    except ValueError as error:
                        failures[str(error)] += 1
                        counts["nested_wire_rejected_containers"] += 1
                packed(f, path, summary, selected_top, nested is not None)
                if nested is not None:
                    walk(f["value"], f["absolute_value"], nested, path, depth+1, selected_top)

    try:
        top_fields = wire_fields(data)
    except ValueError as error:
        return {"top_level_full_wire": False, "top_level_error": str(error), "counts": {}, "hits": [], "scope_complete_within_method": False}
    walk(data, 0, top_fields, [], 0, None)
    limits = [name for name in LIMIT_COUNTERS if counts[name]]
    return {"top_level_full_wire": True, "top_level_fields": len(top_fields), "counts": dict(counts),
            "nested_rejection_reasons": dict(failures), "scope_complete_within_method": not limits,
            "limit_flags": limits, "hits": hits}


def synthetic_checks():
    target = 3603790
    encoded = encode_varint(target)
    child = b"\x10" + encoded
    sample = b"\x0a" + encode_varint(len(child)) + child
    report = scan_payload(sample, {target})
    matches = [h for h in report["hits"] if h["match_mode"] == "wire0_unsigned_varint"]
    assert len(matches) == 1 and matches[0]["path_text"] == "f1[0]/f2[0]" and matches[0]["value_offset"] == 3
    assert bytes.fromhex(matches[0]["raw_value_hex"]) == encoded
    assert report["scope_complete_within_method"] and not report["limit_flags"]
    assert not scan_payload(b"\x0a\xff", {target})["top_level_full_wire"]
    packed_sample = b"\x1a" + encode_varint(len(encoded)) + encoded
    assert any(h["match_mode"] == "packed_unsigned_varint_candidate" for h in scan_payload(packed_sample, {target})["hits"])
    assert not scan_payload(b"\x08\x01", {target})["hits"]
    return {"nested_path_and_offset": "passed", "truncation_rejected": "passed", "packed_candidate_separate": "passed", "nonmatch": "passed", "limit_flag_exact_names": "passed",
            "scope": "Synthetic parser checks only; not game evidence."}


def build_docs(report):
    rows = report["source_rows"]
    target_table = "\n".join(f"| {r['row_id']} | {r['label']} | {r['post_text_u32']} | `{r['post_text_raw_hex']}` | {r['post_text_offset_in_decoded_file']} |" for r in rows)
    file_table = "\n".join(f"| {r['name']} | {r['bytes']} | {len(r['matches'])} | {r['unique_value_offsets']} | {r['scope_complete_within_method']} |" for r in report["payloads"])
    modes = report["aggregate"]["matches_by_mode"]
    sample = [h for f in report["payloads"] for h in f["matches"][:3]][:24]
    source_rows = [{"path": path, "sha256": digest, "detail": "固定输入证据；原始/派生地址域分别记录。"} for path, digest in PINNED.items() if path.endswith("selected-records.json") or path.endswith("BattleAction.ddbl")]
    common_sources = [{"title": "动作整数交叉定位记录", "url": "../action-links.md"},
                      {"title": "只读定位脚本", "url": "../../../tools/game-research/action_reference_probe.py"}]
    entries = [{
        "id": "action-links-scope", "title": "动作 ID 跨归档定位：范围、编码与阴性结果", "kind": "research_map",
        "module": "动作与动画", "status": "observed",
        "summary": f"固定 7 条 BattleAction_Action 记录的行 ID 及文本后首个 u32，共 {len(report['targets'])} 个去重正整数；检查 11 份 combat 和 5 份 network 归档共 {report['aggregate']['bytes']} 字节。只记录 wire 编码或位模式中的同值位置，不把它们命名为执行引用。",
        "code": [{"language": "json", "label": "实际扫描范围与限制", "sourceKind": "raw_excerpt",
                  "content": json.dumps({"limits": report["limits"], "aggregate": report["aggregate"], "payloads": [{k: f[k] for k in ["path", "sha256", "bytes", "top_level_full_wire", "counts", "scope_complete_within_method", "negative_targets"]} for f in report["payloads"]]}, ensure_ascii=False, indent=2)}],
        "relations": [{"label": "DDBL 目标行", "target": "xls-action-records"}, {"label": "数值来源", "target": "action-links-xls-values"}, {"label": "候选位置", "target": "action-links-wire-candidates"}],
        "evidence": source_rows,
        "unknowns": ["length-delimited 可同时解释为 message、bytes、string 或 packed 标量；完整消费不决定 schema。",
                     "未进行 ZigZag/有符号值转换，也未将 fixed32/fixed64 位模式解释为 float/double；阴性结果只限记录的方法和16份固定载荷。",
                     "没有消费者方法体；同值不证明调用、枚举、碰撞层定义或服务器裁决。"],
        "researchNotes": ["沿候选位置所在父记录继续核对 schema/GenBinding；在字段名字未恢复前保留编号及原始字节。", "复现脚本只读工作区派生证据，不读取/启动游戏、加载 DLL 或改写原始安装文件。"], "sources": common_sources,
    }, {
        "id": "action-links-xls-values", "title": "7 条动作标签记录与文本后 u32 的来源", "kind": "field",
        "module": "动作与动画", "status": "observed",
        "summary": "逐条核对 decoded BattleAction.ddbl 中的行字节、行 hash、ID、UTF-16 标签和文本结束位置。文本后 u32 的5个去重值都可在 BattleAction_ActionLogic 的 ID 集合中定位；这里只确认数值存在，不给该列命名为 ActionLogic 引用或运行时调用。",
        "code": [{"language": "json", "label": "真实目标行与后续4字节；业务列名未知", "sourceKind": "raw_excerpt", "content": json.dumps(rows, ensure_ascii=False, indent=2)}],
        "relations": [{"label": "原始DDBL研究", "target": "xls-action-records"}, {"label": "跨归档候选", "target": "action-links-wire-candidates"}],
        "evidence": source_rows,
        "unknowns": ["表中中文文本是配置标签，不是已执行行为的日志或测试结果。", "文本后固定宽度字段的业务名称、类型约束及消费者未知。"],
        "researchNotes": ["3603790 与 3603800 的文本后 u32 均为 3631368；3605426 与3605427 均为3631512。这是可复核数值关系，不能据此指定碰撞规则或开启/关闭逻辑。"], "sources": common_sources,
    }, {
        "id": "action-links-wire-candidates", "title": "动作整数的 wire 检索结果与缺口", "kind": "research_map",
        "module": "动作与动画", "status": "inferred" if sample else "observed",
        "summary": f"本批保留 {report['aggregate']['matched_interpretations']} 个匹配解释、{report['aggregate']['unique_file_target_offsets']} 个文件/目标值/字节偏移组合。原始编码和偏移属于直接观察；跨表业务关联仍为候选。各文件完整命中保存为 artifacts/game-research/action-links/<归档名>.json，summary.json 汇总所有命中。",
        "code": [{"language": "json", "label": "每个文件最多3项、总计最多24项的位置摘录；空数组表示本批无命中，未产生字段路径或父级摘录", "sourceKind": "raw_excerpt", "content": json.dumps(sample, ensure_ascii=False, indent=2)},
                 {"language": "json", "label": "全部查询值的计数与阴性结果", "sourceKind": "raw_excerpt", "content": json.dumps(report["target_results"], ensure_ascii=False, indent=2)}],
        "relations": [{"label": "方法边界", "target": "action-links-scope"}, {"label": "源值核验", "target": "action-links-xls-values"}, {"label": "缺少字段schema", "target": "xls-column-schema-gap"}],
        "evidence": [{"path": f["path"], "sha256": f["sha256"], "detail": "受检wire载荷；若有命中，位置为载荷内文件偏移，不是压缩包偏移或函数RVA。本批无命中载荷也保留指纹。"} for f in report["payloads"]],
        "unknowns": ["路径 fN[k] 的 k 为该父消息内同字段号的零起始出现序号；顶层项仅作记录定位，未认定 schema 主键。",
                     "packed解释与嵌套message解释可能覆盖同一字节，计数分别保留，不能当成多条执行边。",
                     "父记录中的其他数字/文本仅作定位上下文，不给未识别字段赋业务含义。"],
        "researchNotes": ["本批零命中，不能据此推断动作未引用。下一步优先取得同版本字段定义或消费者，确认归档是否存储这些ID以及采用的编码/转换；只有出现明确关联线索后再查其他资源。",
                          "后续若产生候选，用 payload SHA256+value_offset+raw_value_hex 复核同一位置，再依据 schema 判断是否为合法引用。"], "sources": common_sources,
    }]
    reference = BASE / "docs/performance/reference"
    known = {e["id"] for e in entries}
    for path in reference.glob("entries-*.json"):
        if path.name != "entries-action-links.json":
            known.update(e["id"] for e in json.loads(path.read_text(encoding="utf-8-sig")))
    missing = [r["target"] for e in entries for r in e["relations"] if r["target"] not in known]
    if missing:
        raise ValueError(f"Missing reference ids: {missing}")
    json_write(reference / "entries-action-links.json", entries)
    content = f"""# 动作整数在 wire 归档中的交叉定位

更新：2026-10-23。本阶段定位固定 ID/整数的字节与字段路径；**没有恢复运行时消费者或执行调用关系**。

## 目标值的来源

从既有 `xls-format/selected-records.json` 的7行出发，重新核对 decoded `BattleAction.ddbl` 的文件指纹、行字节、行 hash、ID、UTF-16标签及标签后4字节。5个去重的后续 u32 均存在于 `BattleAction_ActionLogic` 的 ID 集合，业务列含义未恢复。

| 行 ID | 行内中文标签 | 标签后 u32 | 原始 LE 字节 | decoded 文件中的值偏移（十进制） |
| --- | --- | --- | --- | --- |
{target_table}

以上7个行ID和5个后续值共12个查询数。标签是静态配置文本，不能作为行为已经执行的证据。

## 扫描与结果

仅检查已有11份 `combat/*_archive.bytes` 与5份 `network/*.bytes`，合计 {report['aggregate']['bytes']:,} 字节。payload hash 与固定提取manifest逐一核对。已保存 {report['aggregate']['matched_interpretations']} 个匹配解释、{report['aggregate']['unique_file_target_offsets']} 个文件/目标值/偏移组合；不同解释可能覆盖同一字节。

| 归档 | 字节数 | 匹配解释数 | 文件内目标值/偏移组合 | 在方法限制内完成 |
| --- | --- | --- | --- | --- |
{file_table}

按模式计数：`{json.dumps(modes, ensure_ascii=False, sort_keys=True)}`。每个值在每个文件的阴性结果、完整命中、父级和顶层摘要见 `artifacts/game-research/action-links/summary.json`；各归档另有独立 JSON，避免以文档摘录冒充全部结果。

独立 canonical unsigned varint / LE32 / LE64 字节模式诊断累计 {report['aggregate'].get('raw_pattern_occurrences', '未记录')} 次出现；这项诊断与严格wire结果分开保存。**本批零命中，未产生真实字段路径、顶层命中记录或父级命中摘要**，没有以合成样本补充游戏结果。

## 边界和地址约定

- 复用固定SHA的 `schema_probe.py::wire_fields`，每个根载荷及候选子消息必须严格消费全部字节。只有通过的 length-delimited 子块继续递归；失败原因和数量保留。
- `wire0_unsigned_varint` 只比较未做 ZigZag/符号转换的原始非负整数；wire1/5 仅比较 LE 位模式，不假定 fixed/sfixed/float/double 类型。
- 每个 length-delimited 块另行尝试完整 packed varint，以及长度/对齐满足4或8字节的 packed定宽位模式。它们明确标为候选，不替代message/bytes/string schema；同一位置可能有多种解释。
- `fN[k]` 表示父消息中字段号N的第k次出现（k从0起），字段路径同时保留 wire。`tag_offset` / `value_offset` 为归档载荷内字节偏移；`payload_cab_offset` 为提取前 CAB 的不同地址域。两者都不是RVA。
- 保存顶层字段的零起始 ordinal、字段tag/value位置和候选记录前20字段；直接父级同样最多摘录20字段并注明总字段数。任何“字段1数字”都不自动命名为记录主键。
- 最大嵌套深度{MAX_DEPTH}、每文件最多{MAX_NODES:,}个成功wire节点/{MAX_FIELDS:,}字段、每容器最多{MAX_PACKED_ELEMENTS:,}个packed元素、每文件最多保留{MAX_HITS:,}命中。实际限额标记为 `{json.dumps(report['aggregate']['files_with_limits'], ensure_ascii=False)}`。阴性结果只在这些方法和固定输入内成立。
- 不扫描未导出的资源、受保护代码或反作弊模块；不执行DLL、不启动游戏，不从同值推出碰撞层枚举、技能调用、判定时窗或服务器职责。

## 复现与验证

```powershell
& 'C:\\Users\\Administrator\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe' tools/game-research/action_reference_probe.py
```

脚本固定输入manifest、DDBL和解析器SHA；指纹变化立即报错。单批运行包括嵌套偏移/路径、截断拒绝、packed单列、阴性样本的合成检查。这些检查只验证定位器，不是游戏证据。脚本只改本模块 artifacts、本文和 `reference/entries-action-links.json`，不重新构建portal。

## 后续研究

1. 本批零命中后，优先取得同版本schema/Reader/GenBinding字段定义或真实消费者，确认这些归档是否存储所选ID，以及是否采用其他编码、索引、重映射或未检查的数据源；目前未证明其中任何一种解释。
2. 只有出现明确的类型、字段或资源引用线索后再检查其他归档，不扩大到无目标新包。若后续出现packed候选，先确认容器声明类型。
3. 消费者代码出现之前，数字相等一律保留候选等级；当前无命中不能证明动作未被引用，也不能从标签推导执行行为。
"""
    (BASE / "docs/performance/action-links.md").write_text(content, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-only", action="store_true", help="Regenerate this module's docs from its existing summary without re-reading payloads.")
    args = parser.parse_args()
    if args.render_only:
        build_docs(json.loads((OUTPUT / "summary.json").read_text(encoding="utf-8")))
        return
    load_pinned("tools/game-research/schema_probe.py")
    global wire_fields, varint
    from schema_probe import wire_fields, varint
    rows, targets = source_targets()
    checks = synthetic_checks()
    payloads = []
    for source in sources():
        data = (BASE / source["path"]).read_bytes()
        if len(data) != source["bytes"] or sha(data) != source["sha256"]:
            raise ValueError(f"Payload differs from fixed extraction: {source['path']}")
        result = scan_payload(data, targets)
        hits = result.pop("hits")
        for hit in hits:
            hit["payload"] = source["name"]
            hit["target_provenance"] = targets[hit["target"]]
            raw = bytes.fromhex(hit["raw_value_hex"])
            if data[hit["value_offset"]:hit["value_offset"]+len(raw)] != raw:
                raise AssertionError("Recorded hit bytes differ from payload")
        record = dict(source, **result, matches=hits, raw_pattern_diagnostic=raw_pattern_diagnostic(data, targets),
                      unique_value_offsets=len({(h["target"], h["value_offset"]) for h in hits}),
                      negative_targets=sorted(set(targets) - {h["target"] for h in hits}))
        json_write(OUTPUT / (source["name"] + ".json"), record)
        payloads.append(record)
        print(json.dumps({"file": source["name"], "hits": len(hits), "full_wire": result["top_level_full_wire"],
                          "limits": result.get("limit_flags", [])}), flush=True)
    all_hits = [h for p in payloads for h in p["matches"]]
    target_results = [{"target": value, "provenance": targets[value],
                       "by_file_and_mode": {p["name"]: dict(collections.Counter(h["match_mode"] for h in p["matches"] if h["target"] == value)) for p in payloads},
                       "matched_interpretations": sum(h["target"] == value for h in all_hits)} for value in sorted(targets)]
    report = {"schema": 1, "python": sys.version, "probe_sha256": sha(Path(__file__).read_bytes()),
              "pinned_metadata_sources": PINNED, "source_rows": rows, "targets": sorted(targets), "synthetic_checks": checks,
              "limits": {"max_depth": MAX_DEPTH, "max_nodes_per_payload": MAX_NODES, "max_fields_per_payload": MAX_FIELDS,
                         "max_hits_per_payload": MAX_HITS, "max_packed_elements_per_container": MAX_PACKED_ELEMENTS},
              "payloads": payloads, "target_results": target_results,
              "aggregate": {"files": len(payloads), "bytes": sum(p["bytes"] for p in payloads), "matched_interpretations": len(all_hits),
                            "unique_file_target_offsets": len({(h["payload"], h["target"], h["value_offset"]) for h in all_hits}),
                            "matches_by_mode": dict(collections.Counter(h["match_mode"] for h in all_hits)),
                            "raw_pattern_occurrences": sum(v["count"] for p in payloads for row in p["raw_pattern_diagnostic"] for v in row["encodings"].values()),
                            "files_with_limits": [p["name"] for p in payloads if not p["scope_complete_within_method"]],
                            "targets_with_no_matches": [r["target"] for r in target_results if not r["matched_interpretations"]]}}
    json_write(OUTPUT / "summary.json", report)
    build_docs(report)
    print(json.dumps(report["aggregate"], ensure_ascii=False))


if __name__ == "__main__":
    main()
