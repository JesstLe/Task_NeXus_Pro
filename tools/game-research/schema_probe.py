"""寻找离线配置的显式 schema；只读已保存证据，不执行游戏代码。

仅写 artifacts/game-research/schema。wire 兼容不等于字段语义恢复；描述符
检测是保守候选筛查，不能排除压缩、加密、自定义描述或位于未检查文件的定义。
"""
from __future__ import annotations

import collections
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parents[2]
STRUCTURED = BASE / "artifacts/game-research/combat-structured"
COMBAT = BASE / "artifacts/game-research/combat"
OUTPUT = BASE / "artifacts/game-research/schema"
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")
QUALIFIED = re.compile(r"^\.?[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*$")
SCHEMA_KEY = re.compile(r"descriptor|schema|field_?number|field_?name|field_?type|proto_?member", re.I)
MAX_DEPTH = 8
MAX_NODES = 1_000_000


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(name, value):
    target = OUTPUT / name
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=True, indent=2), encoding="utf-8")
    tmp.replace(target)


def varint(data, pos):
    value = 0
    for i in range(10):
        if pos >= len(data):
            raise ValueError("truncated varint")
        byte = data[pos]
        pos += 1
        if i == 9 and byte > 1:
            raise ValueError("uint64 overflow")
        value |= (byte & 127) << (7 * i)
        if byte < 128:
            return value, pos
    raise ValueError("unterminated varint")


def wire_fields(data):
    """只确定 wire 边界，不给值指定有符号性、单位或业务名字。"""
    pos, fields = 0, []
    while pos < len(data):
        begin = pos
        tag, pos = varint(data, pos)
        number, wire = tag >> 3, tag & 7
        if not 0 < number < 2**29:
            raise ValueError("invalid field number")
        if wire == 0:
            value, pos = varint(data, pos)
            start = None
        elif wire in (1, 5):
            start = pos
            pos += 8 if wire == 1 else 4
            value = data[start:pos]
        elif wire == 2:
            size, pos = varint(data, pos)
            start = pos
            pos += size
            value = data[start:pos]
        else:
            raise ValueError(f"unsupported wire type {wire}; groups are not decoded")
        if pos > len(data):
            raise ValueError("field exceeds payload")
        fields.append((number, wire, value, begin, start))
    return fields


def one(fields, number, wire, required=True):
    rows = [v for n, w, v, _, _ in fields if n == number and w == wire]
    if len(rows) != 1:
        if not rows and not required:
            return None
        raise ValueError(f"expected one field {number}/{wire}")
    return rows[0]


def ascii_name(value, pattern=IDENTIFIER):
    text = value.decode("ascii")
    if not pattern.fullmatch(text):
        raise ValueError("invalid descriptor identifier")
    return text


def field_descriptor(data):
    """按官方 descriptor.proto 的 name/number/label/type 四元组筛查。"""
    fs = wire_fields(data)
    name = ascii_name(one(fs, 1, 2))
    number = one(fs, 3, 0)
    label = one(fs, 4, 0, False)
    kind = one(fs, 5, 0, False)
    type_name = one(fs, 6, 2, False)
    if not 0 < number < 2**29 or 19000 <= number <= 19999:
        raise ValueError("invalid protobuf field number")
    if label not in (None, 1, 2, 3) or (kind is not None and not 1 <= kind <= 18):
        raise ValueError("invalid descriptor label/type")
    if type_name is not None:
        type_name = ascii_name(type_name, QUALIFIED)
    if kind is None and type_name is None:
        raise ValueError("descriptor has no type")
    return {"name": name, "number": number, "label": label, "type": kind, "type_name": type_name}


def message_descriptor(data):
    fs = wire_fields(data)
    name = ascii_name(one(fs, 1, 2))
    fields = [field_descriptor(v) for n, w, v, _, _ in fs if (n, w) == (2, 2)]
    if not fields or len({f["number"] for f in fields}) != len(fields):
        raise ValueError("no unique field declarations")
    return {"name": name, "fields": fields}


def file_descriptor(data):
    fs = wire_fields(data)
    name = one(fs, 1, 2).decode("utf-8")
    if not name.endswith(".proto") or any(ord(c) < 32 for c in name):
        raise ValueError("no recognizable .proto filename")
    messages = [message_descriptor(v) for n, w, v, _, _ in fs if (n, w) == (4, 2)]
    if not messages:
        raise ValueError("no message with field declarations")
    return {"name": name, "messages": messages}


def descriptor_candidates(data):
    """检查完整载荷和有限深度的 length-delimited 子节点；超限明确记录。"""
    queue = [(data, 0, 0)]
    checked, parsed, candidates = 0, 0, []
    depth_pruned = 0
    while queue and checked < MAX_NODES:
        value, offset, depth = queue.pop()
        checked += 1
        try:
            fields = wire_fields(value)
        except ValueError:
            continue
        parsed += 1
        # FileDescriptorSet 中每个 file 也会作为子节点被检查；普通
        # ParseFromString 成功可仅意味着未知字段，不能据此声称描述符有效。
        # 两种描述符都必须有恰好一个可读的 field 1 名字；先排除普通
        # 数值记录，减少大表重复解析。这不改变后续严格字段检查。
        names = [v for n, w, v, _, _ in fields if (n, w) == (1, 2)]
        possible_name = len(names) == 1 and bool(names[0]) and len(names[0]) <= 1024 and all(32 <= c < 127 for c in names[0])
        parsers = (("FileDescriptorProto", file_descriptor), ("DescriptorProto", message_descriptor)) if possible_name else ()
        for kind, parse in parsers:
            try:
                candidates.append({"kind": kind, "offset": offset, "depth": depth,
                                   "definition": parse(value)})
            except (ValueError, UnicodeDecodeError):
                pass
        children = [(v, offset + start, depth + 1) for _, w, v, _, start in fields if w == 2 and v]
        if depth < MAX_DEPTH:
            queue.extend(reversed(children))
        else:
            depth_pruned += len(children)
    return {"checked_nodes": checked, "wire_compatible_nodes": parsed,
            "pending_nodes_at_limit": len(queue), "depth_pruned_children": depth_pruned,
            "candidates": candidates}


def scan_paths():
    path = COMBAT / "asset-paths.json"
    patterns = {"proto_source": r"\.proto$", "descriptor_or_schema": r"descriptor|schema|protobuf",
                "binding_or_serializer": r"binding|serializ|binaryreader",
                "field_definition": r"field[_/-]?(?:desc|define|dictionary|mapping|schema)",
                "code_source": r"\.(?:cs|lua|dll|js|json|xml|yaml|yml|txt)$"}
    hits, count, previous = {key: [] for key in patterns}, 0, {}
    # 现有索引 JSON 一条 path 一行；逐行消费避免同时载入 94 MB 索引。
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            line = line.strip().rstrip(",")
            for key in ("offset", "prefix_offset", "path"):
                if line.startswith('"' + key + '":'):
                    previous[key] = json.loads(line.split(":", 1)[1])
                    if key == "path":
                        count += 1
                        for label, pattern in patterns.items():
                            if re.search(pattern, previous[key], re.I):
                                hits[label].append(dict(previous))
    return {"path": str(path.relative_to(BASE)), "sha256": digest(path), "path_count": count,
            "patterns": patterns, "matches": hits}


def walk_keys(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            name = prefix + "." + key if prefix else key
            if SCHEMA_KEY.search(key):
                yield {"field": name, "value_type": type(item).__name__,
                       "value": item if isinstance(item, (str, int, float, bool)) else "<structured>"}
            yield from walk_keys(item, name)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk_keys(item, f"{prefix}[{index}]")


def self_check():
    # 自造描述符正例，以及结构可读却不是描述符的反例，均不冒充游戏证据。
    field = b"\x0a\x05value\x18\x07\x20\x01\x28\x02"
    message = b"\x0a\x05Probe\x12" + bytes([len(field)]) + field
    file = b"\x0a\x0bprobe.proto\x22" + bytes([len(message)]) + message
    wrapped = b"\x0a" + bytes([len(file)]) + file
    assert descriptor_candidates(wrapped)["candidates"]
    assert not descriptor_candidates(b"\x0a\x04\x08\x01\x10\x02")["candidates"]
    try:
        wire_fields(b"\x0a\xff")
    except ValueError:
        pass
    else:
        raise AssertionError("truncated length accepted")
    return {"synthetic_descriptor": "passed", "data_not_descriptor": "passed", "truncated_length": "passed"}


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    structured_path = STRUCTURED / "structured-probe.json"
    report = json.loads(structured_path.read_text(encoding="utf-8"))
    summary = json.loads((STRUCTURED / "summary.json").read_text(encoding="utf-8"))
    links = json.loads((STRUCTURED / "monobehaviour-script-links.json").read_text(encoding="utf-8"))
    source_audit, script_rows, mb_rows, payloads = [], [], [], []
    for source in report["files"]:
        path = Path(source["path"])
        actual = digest(path)
        if actual != source["sha256"]:
            raise ValueError(f"source changed: {path}")
        source_audit.append({"path": str(path), "sha256": actual, "matches_prior_report": True})
        for obj in source.get("objects", []):
            if obj["type"] == "MonoScript":
                script = obj.get("script", {})
                name = script.get("m_ClassName", "")
                if re.search(r"GenBinding|BinaryReader|Descriptor|ProtoBuf|Serializer", name, re.I):
                    refs = [row for row in links if row["script_file"] == path.name.lower() and row["script_path_id"] == obj["path_id"]]
                    script_rows.append({"source": path.name, "path_id": str(obj["path_id"]), "byte_start": obj["byte_start"],
                                        "byte_size": obj["byte_size"], "fields": obj.get("fields"),
                                        "class": name, "namespace": script.get("m_Namespace"),
                                        "assembly": script.get("m_AssemblyName"), "referencing_objects": refs})
            if obj["type"] == "MonoBehaviour" and obj.get("parse_status") == "full":
                tree_path = STRUCTURED / obj["tree_file"]
                tree = json.loads(tree_path.read_text(encoding="utf-8"))["tree"]
                mb_rows.append({"source": path.name, "path_id": str(obj["path_id"]), "name": obj.get("m_Name"),
                                "tree_file": obj["tree_file"], "schema_key_hits": list(walk_keys(tree))})
    for asset in summary["text_assets"]:
        payload = asset.get("payload")
        if payload:
            path = STRUCTURED / payload["file"]
            if digest(path) != payload["sha256"]:
                raise ValueError(f"payload changed: {path}")
            payloads.append((path, asset["name"], "proto_config_cab", payload["sha256"]))
    for folder, glob, category in ((COMBAT, "*_archive.bytes", "selected_archive"),
                                    (BASE / "artifacts/game-research/network", "*.bytes", "selected_hit_archive")):
        payloads.extend((path, path.stem, category, digest(path)) for path in sorted(folder.glob(glob)))
    payload_rows = []
    for path, name, category, sha in payloads:
        data = path.read_bytes()
        row = {"path": str(path.relative_to(BASE)), "name": name, "category": category,
               "bytes": len(data), "sha256": sha, "head32_hex": data[:32].hex()}
        try:
            fields = wire_fields(data)
            row["top_level_wire"] = {"status": "full", "fields": len(fields),
                                     "tag_counts": dict(collections.Counter(f"{n}:{w}" for n, w, *_ in fields))}
        except ValueError as error:
            row["top_level_wire"] = {"status": "failed", "reason": str(error)}
        row["descriptor_scan"] = descriptor_candidates(data)
        row["schema_text_markers"] = [{"offset": match.start(), "text": match.group().decode("ascii")}
                                      for match in re.finditer(rb"[A-Za-z_0-9./-]{1,100}\.proto\b|FieldNumber|FileDescriptorProto|FileDescriptorSet|ProtoMember", data)]
        row["proto_source_text"] = bool(re.search(rb'\bsyntax\s*=\s*"proto[23]"', data)
                                        and re.search(rb"\bmessage\s+[A-Za-z_]\w*\s*\{", data))
        payload_rows.append(row)
    path_report = scan_paths()
    write_json("paths.json", path_report)
    write_json("scripts.json", script_rows)
    write_json("object-fields.json", mb_rows)
    write_json("payloads.json", payload_rows)
    result = {"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "python": sys.version, "unity_parser_from_prior_report": report["parser_version"],
              "probe_sha256": digest(Path(__file__)), "structured_report_sha256": digest(structured_path),
              "source_audit": source_audit, "self_check": self_check(),
              "scope": {"asset_paths": path_report["path_count"], "source_files": len(source_audit),
                        "payloads": len(payload_rows), "payload_bytes": sum(x["bytes"] for x in payload_rows),
                        "full_monobehaviours": len(mb_rows), "script_candidates": len(script_rows)},
              "findings": {"path_matches": {key: len(value) for key, value in path_report["matches"].items()},
                           "payload_full_wire": sum(x["top_level_wire"]["status"] == "full" for x in payload_rows),
                           "descriptor_candidates": sum(len(x["descriptor_scan"]["candidates"]) for x in payload_rows),
                           "schema_text_markers": sum(len(x["schema_text_markers"]) for x in payload_rows),
                           "proto_source_texts": sum(x["proto_source_text"] for x in payload_rows),
                           "monobehaviours_with_schema_key_hits": sum(bool(x["schema_key_hits"]) for x in mb_rows),
                           "script_candidates_with_instances": sum(bool(x["referencing_objects"]) for x in script_rows)},
              "limits": {"nested_depth": MAX_DEPTH, "max_nodes_per_payload": MAX_NODES,
                         "payloads_at_node_limit": [x["name"] for x in payload_rows if x["descriptor_scan"]["pending_nodes_at_limit"]],
                         "payloads_at_depth_limit": [x["name"] for x in payload_rows if x["descriptor_scan"]["depth_pruned_children"]]},
              "boundary": "未把 wire 相容性、类名或静态配置字段当作 proto schema；未执行 DLL，未检查受保护方法体，未穷举所有包。"}
    write_json("summary.json", result)
    print(json.dumps({key: result[key] for key in ("scope", "findings", "limits", "self_check")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
