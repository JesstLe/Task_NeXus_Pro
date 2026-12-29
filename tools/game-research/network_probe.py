"""Extract selected hit/collider TextAssets from an already decoded CAB.

Read-only source analysis. Wire numbers are retained without inventing a schema,
units, runtime consumers, or server behavior. Does not load executable modules.
"""
from pathlib import Path
import collections
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).with_name("python")))
import UnityPy

COMBAT = ROOT / "artifacts/game-research/combat"
FOLDER = COMBAT / "e50ef81ba77ae51a"
OUTPUT = ROOT / "artifacts/game-research/network"
TARGETS = ["dynamic_server_hit_config_archive", "follow_hit_config_archive",
           "hit_group_data_archive", "hit_runtime_collider_param_archive",
           "hit_condition_visual_config_archive"]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def varint(data, pos):
    value = 0
    for i in range(10):
        if pos >= len(data):
            raise ValueError("truncated varint")
        byte = data[pos]
        pos += 1
        if i == 9 and byte > 1:
            raise ValueError("varint exceeds uint64")
        value |= (byte & 127) << (i * 7)
        if byte < 128:
            return value, pos
    raise ValueError("unterminated varint")


def wire_fields(data, base=0):
    """Strict full consumption of wire 0/1/2/5, not semantic protobuf validation."""
    pos, records = 0, []
    while pos < len(data):
        begin = pos
        key, pos = varint(data, pos)
        number, wire = key >> 3, key & 7
        if not 0 < number < 2 ** 29:
            raise ValueError("invalid field number")
        r = {"field": number, "wire": wire, "offset": base + begin}
        if wire == 0:
            r["unsigned_varint"], pos = varint(data, pos)
        elif wire in (1, 5):
            width = 8 if wire == 1 else 4
            if pos + width > len(data):
                raise ValueError("fixed-width field exceeds input")
            r["raw_hex"] = data[pos:pos + width].hex()
            pos += width
        elif wire == 2:
            length, pos = varint(data, pos)
            if pos + length > len(data):
                raise ValueError("length-delimited field exceeds input")
            r.update(value_offset=base + pos, bytes=length, data=data[pos:pos + length])
            pos += length
        else:
            raise ValueError(f"unsupported wire type {wire}")
        records.append(r)
    return records


def brief(r):
    result = {k: v for k, v in r.items() if k != "data"}
    if "data" in r:
        result["head32_hex"] = r["data"][:32].hex()
        try:
            text = r["data"].decode("utf-8")
            if text and all(c.isprintable() or c in "\r\n\t" for c in text):
                result["text_excerpt"] = text[:160]
        except UnicodeDecodeError:
            pass
    return result


def main():
    audit = json.loads((FOLDER / "block-audit.json").read_text(encoding="utf-8"))
    node = next(n for n in audit["nodes"] if not n["name"].endswith(".resS"))
    cab = FOLDER / node["name"]
    if digest(cab) != node["sha256"]:
        raise ValueError("CAB differs from audited extraction")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    env = UnityPy.load(str(cab))
    results, entries = [], []
    for name in TARGETS:
        resource_path = "assets/raw_resources/proto_bytes/" + name + ".bytes"
        obj = env.container[resource_path].deref()
        if obj.type.name != "TextAsset":
            raise ValueError("target is not TextAsset")
        raw = obj.get_raw_data()
        name_len = struct.unpack_from("<i", raw, 0)[0]
        if name_len < 0 or name_len + 4 > len(raw):
            raise ValueError("invalid TextAsset name size")
        actual_name = raw[4:4 + name_len].decode("utf-8")
        pos = (4 + name_len + 3) & ~3
        size = struct.unpack_from("<i", raw, pos)[0]
        start, end = pos + 4, pos + 4 + size
        if size < 0 or end > len(raw) or len(raw) - end > 3 or any(raw[end:]):
            raise ValueError("TextAsset length/padding mismatch")
        if actual_name != name:
            raise ValueError("TextAsset name differs from container target")
        payload = raw[start:end]
        (OUTPUT / (name + ".bytes")).write_bytes(payload)
        row = {"path": resource_path, "name": name, "path_id": obj.path_id,
               "object_offset": hex(obj.byte_start), "object_bytes": obj.byte_size,
               "payload_cab_offset": hex(obj.byte_start + start), "payload_bytes": size,
               "payload_sha256": hashlib.sha256(payload).hexdigest(),
               "head64_hex": payload[:64].hex()}
        try:
            records = wire_fields(payload)
            kinds = collections.Counter(f"{r['field']}:{r['wire']}" for r in records)
            nested_kinds = collections.Counter()
            nested_ok, nested_fail = 0, 0
            examples = []
            for record in records:
                if "data" not in record:
                    continue
                try:
                    children = wire_fields(record["data"], record["value_offset"])
                    nested_ok += 1
                    nested_kinds.update(f"{r['field']}:{r['wire']}" for r in children)
                    if len(examples) < 2:
                        examples.append({"parent": brief(record), "children": [brief(c) for c in children]})
                except ValueError:
                    nested_fail += 1
            row["wire_structure"] = {"fully_consumed": True, "top_fields": len(records),
                "top_field_wire_counts": dict(kinds), "one_level_nested_pass": nested_ok,
                "one_level_nested_fail": nested_fail, "nested_field_wire_counts": dict(nested_kinds),
                "first_two_structural_samples": examples}
        except ValueError as error:
            row["wire_structure"] = {"fully_consumed": False, "error": str(error)}
        results.append(row)
        entry_id = "network-" + name.replace("_", "-")
        summary = "已从客户端资源完整提取此 TextAsset，记录对象位置、载荷指纹和 wire 结构。名字提供研究方向，尚不能证明其规则、时间单位或服务端执行。"
        entries.append({"id": entry_id, "title": name + " 资源结构", "kind": "resource",
            "module": "网络与命中", "status": "observed", "summary": summary,
            "code": [{"language": "json", "label": "真实载荷的定位与 wire 字段摘录；没有 schema 的字段保留编号",
                      "sourceKind": "raw_excerpt", "content": json.dumps(row, ensure_ascii=False, indent=2)}],
            "relations": [{"label": "全链路地图", "target": "chain-overview", "note": "执行边仍未恢复。"},
                          {"label": "命中相关类型", "target": "network-server-hit-types", "note": "命中研究主题关联，尚未定位本资源的消费者。"},
                          {"label": "时间单位核验", "target": "chain-timing-contract", "note": "不得把 wire 值直接解释为判定窗口。"}],
            "evidence": [{"path": audit["source"], "sha256": audit["source_sha256"],
                          "detail": "原压缩容器；2240 块已由 action_probe 另行核验。"},
                         {"path": str(cab.relative_to(ROOT)), "sha256": node["sha256"],
                          "offset": row["payload_cab_offset"], "detail": "派生 CAB 内 TextAsset payload 的字节偏移，不是原压缩文件 offset 或函数 RVA。"},
                         {"path": str((OUTPUT / (name + ".bytes")).relative_to(ROOT)),
                          "sha256": row["payload_sha256"], "detail": "完整原始载荷已保存本地 ignored artifacts。"}],
            "unknowns": ["wire 结构吻合不等于已找回 protobuf schema；字段号、固定宽度数值与嵌套长度不提供业务含义。",
                         "对应方法体、字段实际消费者、碰撞算法、客户端/服务器职责、判定与覆盖优先级均未确认。"],
            "researchNotes": ["从 Reader/GenBinding 同名类型继续定位字段映射；保留原始 varint 和定宽字节，符号性与 ZigZag 解释待 schema 确认。",
                              "复现：先用 action_probe.py 解码 e/5/e50ef81ba77ae51a，再运行 network_probe.py；只读取原游戏文件。"],
            "sources": [{"title": "研究目标", "url": "../research-goal.md"}]})
    (OUTPUT / "summary.json").write_text(json.dumps({"parser": "UnityPy " + UnityPy.__version__,
        "cab": str(cab), "cab_sha256": node["sha256"], "records": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "docs/performance/reference/entries-hit-resources.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps([{k: r[k] for k in ("name", "payload_bytes", "payload_sha256")} |
        {"wire_fields": r["wire_structure"].get("top_fields"), "wire_valid": r["wire_structure"]["fully_consumed"]}
        for r in results], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
