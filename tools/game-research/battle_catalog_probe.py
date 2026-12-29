"""Targeted DDBL expansion from the already decoded XLS CAB; never runs game code.

Directory mode reads Unity container/object metadata. Decode mode reads only the
explicit allowlist, applies the previously frozen mask, and requires strict
container consumption. New field meanings are deliberately left unresolved.
"""
from pathlib import Path
import argparse
from collections import Counter
import datetime
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/battle-catalog"
XLS = ROOT / "artifacts/game-research/xls-format"
CAB = ROOT / "artifacts/game-research/combat/fab72152d7112058/CAB-1bb1a21f2a4fdd434d44819c092abedd"
CAB_SHA = "90b644e9296010f71dbd17534bbd05ec6e776a5e97dd74701a30cbc48824d9f6"
PARSER_SHA = "4a280e27951d9a2894fbe227fccd34ab939c0a05ad18c910f5c094b0141add6d"
MASK_SHA = "abf2c7de1adf29146925708e39023c46e6d6b4950aa1a263d671a6fcd689bf86"
SELECTED = {
    "battleconfig": "Gameplay parameters; inspect subtable names before assigning semantics",
    "battlescriptconfig": "Named script/config links that may locate real consumers",
    "battlefieldaction": "Action definitions adjacent to BattleAction",
    "autoanimtrackanalysis": "Generated animation-track data; may distinguish tags from timings",
    "autoanimationclip": "Generated animation identifiers, not an assumed gameplay clock",
    "autoanimatorstates": "Generated state identifiers for joining existing archives",
    "weaponconfig": "Weapon-context branches for actions and hits",
    "skillconfig": "Skill-context branches; not assumed to be generic dodge/parry",
    "passiveskillconfig": "Passive/context overrides",
    "eventconditionconfig": "Condition definitions adjacent to existing condition IDs",
}
MAX_OBJECT = 16 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024


def parse_indexed(data, expected_name):
    """Infer only a unique byte grammar: u32/u64/length-prefixed UTF16 keys.

    Each candidate must consume index_bytes exactly, repeat every key at the
    start of its row, and end exactly at the next table or EOF. These are byte
    representations, not recovered source language types or key semantics.
    """
    from xls_probe import Reader
    r = Reader(data)
    if r.take(4) != b"DDBL" or r.u32() != 1 or r.text() != expected_name:
        raise ValueError("Unmatched DDBL header/name")
    count = r.u32()
    if not 1 <= count <= 128:
        raise ValueError("Subtable count exceeds bound")
    directory = [{"offset": r.u32(), "name": r.text()} for _ in range(count)]
    active = [t for t in directory if t["offset"]]
    if not active or active[0]["offset"] != r.pos or len({t["name"] for t in directory}) != count:
        raise ValueError("Directory coverage/name invariant failed")
    result = {"name": expected_name, "bytes": len(data), "sha256": sha(data), "header_bytes": r.pos, "tables": []}
    for t in directory:
        if not t["offset"]:
            result["tables"].append({**t, "status": "zero_offset_no_payload", "row_count": None, "rows": []})
            continue
        i = active.index(t)
        end = active[i + 1]["offset"] if i + 1 < len(active) else len(data)
        start = t["offset"]
        if not 0 < start < end <= len(data):
            raise ValueError("Subtable boundary failed")
        head = Reader(data, start, end)
        n, index_bytes = head.u32(), head.u32()
        index_start, index_end = head.pos, head.pos + index_bytes
        if n > 200000 or index_end > end:
            raise ValueError("Index size bound failed")
        candidates = []
        failures = {}
        for kind in ("word32", "word64", "utf16_text"):
            try:
                ix = Reader(data, index_start, index_end)
                rows = []
                keys = set()
                for _ in range(n):
                    key_at = ix.pos
                    if kind == "word32":
                        key = ix.u32()
                    elif kind == "word64":
                        key = struct.unpack("<Q", ix.take(8))[0]
                    else:
                        key = ix.text()
                    key_raw = data[key_at:ix.pos]
                    size = ix.u32()
                    if key in keys or size < len(key_raw):
                        raise ValueError("Duplicate key or row shorter than encoded key")
                    keys.add(key)
                    rows.append({"key": str(key) if kind == "word64" else key, "bytes": size,
                                 "key_encoded_hex": key_raw.hex(), "index_key_offset": key_at})
                if ix.pos != index_end or index_end + sum(row["bytes"] for row in rows) != end:
                    raise ValueError("Index/row lengths do not consume table")
                pos = index_end
                for row in rows:
                    value = data[pos:pos + row["bytes"]]
                    key_raw = bytes.fromhex(row["key_encoded_hex"])
                    if not value.startswith(key_raw):
                        raise ValueError("Row does not repeat index key")
                    row.update(offset=pos, sha256=sha(value), head32=value[:32].hex(), key_bytes=len(key_raw))
                    pos += row["bytes"]
                if pos != end:
                    raise ValueError("Table EOF differs")
                candidates.append({"key_encoding": kind if n else "empty_no_key_evidence", "rows": rows})
            except (ValueError, UnicodeDecodeError, struct.error) as error:
                failures[kind] = str(error)
        if n == 0:
            candidates = candidates[:1]
        if len(candidates) != 1:
            raise ValueError(f"Key grammar ambiguous or invalid: {t['name']} candidates={len(candidates)} failures={failures}")
        chosen = candidates[0]
        result["tables"].append({**t, "end_exclusive": end, "row_count": n, "index_bytes": index_bytes,
                                 "payload_offset": index_end, "exact_end": True, "all_row_keys_match": True,
                                 "row_length_histogram": dict(sorted(Counter(row["bytes"] for row in chosen["rows"]).items())),
                                 "rejected_key_grammars": failures, **chosen})
    result.update(exact_file_consumption=True, total_rows=sum(t["row_count"] or 0 for t in result["tables"]))
    return result


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--directory-only", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if sha(CAB.read_bytes()) != CAB_SHA:
        raise ValueError("Previously decoded CAB changed")
    parser_path = Path(__file__).with_name("xls_probe.py")
    if sha(parser_path.read_bytes()) != PARSER_SHA:
        raise ValueError("Reviewed DDBL parser changed")
    mask = (XLS / "shared-mask-constant.bin").read_bytes()
    if len(mask) != 575 or sha(mask) != MASK_SHA:
        raise ValueError("Previously frozen mask changed")
    sys.path.insert(0, str(ROOT / "tools/game-research/python"))
    import UnityPy
    from xls_probe import decode
    env = UnityPy.load(str(CAB))
    directory, pointers = [], {}
    for logical, ptr in sorted(env.container.items()):
        obj = ptr.deref()
        stem = Path(logical).stem.lower()
        row = {"logical_path": logical, "path_id": str(obj.path_id), "cab_object_offset": obj.byte_start,
               "object_bytes": obj.byte_size, "object_type": obj.type.name, "selected": stem in SELECTED}
        if row["selected"]:
            if stem in pointers:
                raise ValueError("Duplicate selected directory name")
            pointers[stem] = obj
            row["selection_reason"] = SELECTED[stem]
        directory.append(row)
    if set(pointers) != set(SELECTED):
        raise ValueError("Explicit targets missing from fixed container")
    total = sum(row["object_bytes"] for row in directory if row["selected"])
    if total > MAX_TOTAL or any(obj.type.name != "TextAsset" or obj.byte_size > MAX_OBJECT for obj in pointers.values()):
        raise ValueError("Selected objects exceed the declared type/size bounds")
    write("directory.json", {"source_cab": str(CAB.relative_to(ROOT)), "source_cab_sha256": CAB_SHA,
                            "entries": directory, "selected_count": len(pointers), "selected_object_bytes": total,
                            "scope": "Container/object metadata only; unselected payloads were not read"})
    if args.directory_only:
        print(json.dumps({"metadata_entries": len(directory), "selected": [r for r in directory if r["selected"]], "selected_bytes": total}, ensure_ascii=False))
        return
    for folder in ("raw", "decoded", "indices"):
        (OUT / folder).mkdir(exist_ok=True)
    results = []
    for stem, obj in sorted(pointers.items()):
        raw = obj.get_raw_data()
        name_len = struct.unpack_from("<I", raw)[0]
        if name_len > 256:
            raise ValueError("Unexpected TextAsset name length")
        name = raw[4:4 + name_len].decode("utf-8", "strict")
        if not name.isascii() or not name.isalnum() or name.lower() != stem:
            raise ValueError("Outer name differs from directory")
        size_at = (4 + name_len + 3) // 4 * 4
        size = struct.unpack_from("<I", raw, size_at)[0]
        begin, end = size_at + 4, size_at + 4 + size
        if end > len(raw) or (end + 3) // 4 * 4 != len(raw) or any(raw[end:]):
            raise ValueError("TextAsset framing/padding differs")
        payload = raw[begin:end]
        decoded, key = decode(payload, name, mask)
        (OUT / "raw" / (name + ".bytes")).write_bytes(payload)
        (OUT / "decoded" / (name + ".ddbl")).write_bytes(decoded)
        try:
            index = parse_indexed(decoded, name)
        except (ValueError, UnicodeDecodeError) as error:
            results.append({"name": name, "path_id": str(obj.path_id), "cab_object_offset": obj.byte_start,
                            "object_bytes": obj.byte_size, "payload_cab_offset": obj.byte_start + begin,
                            "payload_bytes": len(payload), "payload_sha256": sha(payload), "decoded_sha256": sha(decoded),
                            "mask_period": len(key), "exact_file_consumption": False, "parse_error": str(error)})
            print(json.dumps({"name": name, "parse_error": str(error)}, ensure_ascii=False), flush=True)
            continue
        write("indices/" + name + ".json", index)
        results.append({"name": name, "path_id": str(obj.path_id), "cab_object_offset": obj.byte_start,
                        "object_bytes": obj.byte_size, "payload_cab_offset": obj.byte_start + begin,
                        "payload_bytes": len(payload), "payload_sha256": sha(payload), "decoded_sha256": sha(decoded),
                        "mask_period": len(key), "exact_file_consumption": index["exact_file_consumption"],
                        "total_rows": index["total_rows"],
                        "tables": [{k: v for k, v in table.items() if k != "rows"} for table in index["tables"]]})
        print(json.dumps({"name": name, "rows": index["total_rows"], "tables": [(t["name"], t["row_count"]) for t in index["tables"]]}, ensure_ascii=False), flush=True)
    write("summary.json", {"created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                           "python": sys.version, "python_executable": sys.executable, "probe_sha256": sha(Path(__file__).read_bytes()),
                           "source_cab": str(CAB.relative_to(ROOT)), "source_cab_sha256": CAB_SHA,
                           "parser_sha256": PARSER_SHA, "mask_sha256": MASK_SHA, "targets": results,
                           "scope": "Ten explicitly selected TextAssets. Container/row indices only; no field schema or execution methods recovered here."})


if __name__ == "__main__":
    main()
