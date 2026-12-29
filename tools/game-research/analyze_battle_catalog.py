"""Recover bounded generated-row byte grammars and cross-resource data equality.

No executable code from the game is run. Tool field aliases, float displays,
CRC candidates and matching values do not establish runtime consumers or time.
"""
from collections import Counter, defaultdict
from pathlib import Path
import ast
import hashlib
import json
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "battle-catalog"
sys.path.insert(0, str(Path(__file__).parent))
from xls_probe import Reader
from network_probe import wire_fields


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_generated(raw, table):
    r = Reader(raw)
    result = {}
    if table == "AutoAnimationClip_AnimClipInfo":
        result["key_word64"] = str(struct.unpack("<Q", r.take(8))[0])
        result["words0_8"] = [r.u32() for _ in range(9)]
        result["byte0"] = r.u8()
        result["words9_13"] = [r.u32() for _ in range(5)]
    elif table in {"AutoAnimTrackAnalysis_AttackAnimInfo", "AutoAnimTrackAnalysis_ConditionAttackAnimInfo"}:
        result["key_text"] = r.text()
        if "ConditionAttack" in table:
            result["condition_text"] = r.text()
            result["animation_text"] = r.text()
        result["words0_8"] = [r.u32() for _ in range(9)]
        result["word9"] = r.u32()
        result["text_vector0"] = r.sequence("text")
    elif table == "AutoAnimTrackAnalysis_AttackFxInfo":
        result["key_text"] = r.text()
        result["literal_text"] = r.text()
    elif table == "AutoAnimatorStates_MaxStateMachineConf":
        result["key_text"] = r.text()
        result["text_vector0"] = r.sequence("text")
        result["text0"] = r.text()
        result["tail_word16"] = struct.unpack("<H", r.take(2))[0]
    else:
        raise ValueError("No reviewed grammar for this table")
    if r.pos != len(raw):
        raise ValueError(f"Row grammar leaves {len(raw)-r.pos} bytes")
    return result


def main():
    summary = read(OUT / "summary.json")
    manifest = {r["name"]: r for r in summary["targets"]}
    parsed = {}
    grammars = []
    sources = []
    for name in ("AutoAnimationClip", "AutoAnimatorStates", "AutoAnimTrackAnalysis"):
        data = (OUT / "decoded" / (name + ".ddbl")).read_bytes()
        if sha(data) != manifest[name]["decoded_sha256"]:
            raise ValueError("Decoded source differs from frozen extraction")
        ix_path = OUT / "indices" / (name + ".json")
        index = read(ix_path)
        sources.append({"path": str(ix_path.relative_to(ROOT)), "sha256": sha(ix_path.read_bytes()), "decoded_sha256": sha(data)})
        for table in index["tables"]:
            if not table.get("rows"):
                continue
            records, failures = [], []
            for row in table["rows"]:
                raw = data[row["offset"]:row["offset"] + row["bytes"]]
                if sha(raw) != row["sha256"]:
                    raise ValueError("Indexed row hash differs")
                try:
                    fields = parse_generated(raw, table["name"])
                    records.append({"key": row["key"], "offset": row["offset"], "bytes": row["bytes"], "sha256": row["sha256"], "fields": fields})
                except (ValueError, UnicodeDecodeError) as error:
                    failures.append({"key": row["key"], "offset": row["offset"], "bytes": row["bytes"], "error": str(error)})
            grammars.append({"table": table["name"], "total_rows": len(table["rows"]), "exactly_parsed_rows": len(records),
                             "full_table_grammar": not failures, "failures": failures[:10], "failure_count": len(failures)})
            if not failures:
                parsed[table["name"]] = records

    # Animation archive field 1 records carry a word64 and UTF8 text. Preserve
    # actual field numbers and offsets; do not invent a reader's field names.
    anim_path = ART / "combat/animation_info_archive.bytes"
    anim_manifest = next(x for x in read(ART / "combat/target-archives.json") if x["name"] == "animation_info_archive")
    anim_data = anim_path.read_bytes()
    if sha(anim_data) != anim_manifest["sha256"]:
        raise ValueError("Animation archive differs from extraction manifest")
    animation_by_id, names = {}, defaultdict(list)
    animation_name_records = []
    for record in wire_fields(anim_data):
        if record["wire"] != 2:
            raise ValueError("Unexpected animation archive top-level wire")
        fields = wire_fields(record["data"], record["value_offset"])
        if record["field"] == 1:
            keys = [f for f in fields if f["field"] == 1 and f["wire"] == 0]
            texts = [f for f in fields if f["field"] == 2 and f["wire"] == 2]
            words = [f for f in fields if f["field"] == 3 and f["wire"] == 5]
            if len(keys) != 1 or len(texts) != 1 or len(words) != 1:
                raise ValueError("Animation identifier record differs")
            key = str(keys[0]["unsigned_varint"])
            if key in animation_by_id:
                raise ValueError("Duplicate animation identifier")
            text = texts[0]["data"].decode("utf-8", "strict")
            item = {"key_word64": key, "name_text": text, "record_offset": record["offset"],
                    "key_offset": keys[0]["offset"], "name_offset": texts[0]["value_offset"],
                    "field3_raw_hex": words[0]["raw_hex"]}
            animation_by_id[key] = item
            names[text].append(item)
        elif record["field"] == 2:
            item = {"record_offset": record["offset"]}
            for f in fields:
                if f["wire"] == 2:
                    item[f"field{f['field']}_text"] = f["data"].decode("utf-8", "strict")
            animation_name_records.append(item)
        else:
            raise ValueError("Unreviewed animation archive top-level field")
    joins, missing, bit_differences = [], [], []
    for row in parsed.get("AutoAnimationClip_AnimClipInfo", []):
        match = animation_by_id.get(row["key"])
        if not match:
            missing.append({k: row[k] for k in ("key", "offset", "sha256")})
            continue
        raw_word = struct.pack("<I", row["fields"]["words0_8"][0]).hex()
        joined = {"ddbl_key": row["key"], "ddbl_row_offset": row["offset"], **match,
                  "ddbl_word0_matches_wire_field3_bits": raw_word == match["field3_raw_hex"]}
        joins.append(joined)
        if not joined["ddbl_word0_matches_wire_field3_bits"]:
            bit_differences.append(joined)
    write("animation-id-joins.json", {"matches": joins, "unmatched_ddbl_rows": missing, "word0_bit_differences": bit_differences})

    # Keep complete wire position metadata for names used by generated attack
    # tables. Exact name equality is observable; runtime use remains unknown.
    hit_path = ART / "network/hit_group_data_archive.bytes"
    hit_manifest = next(x for x in read(ART / "network/summary.json")["records"] if x["name"] == "hit_group_data_archive")
    hit_data = hit_path.read_bytes()
    if sha(hit_data) != hit_manifest["payload_sha256"]:
        raise ValueError("Hit archive differs from extraction manifest")
    hit_fields = wire_fields(hit_data)
    groups = {n: [f for f in hit_fields if f["field"] == n] for n in (1, 2, 3)}
    hit_names = {}
    crc_checks = Counter()
    for ordinal, f in enumerate(groups[2]):
        text = f["data"].decode("utf-8", "strict")
        if text in hit_names:
            raise ValueError("Duplicate hit text")
        value = zlib.crc32(f["data"])
        id_field = groups[1][ordinal] if ordinal < len(groups[1]) else None
        crc_checks["equal" if id_field and (id_field.get("unsigned_varint", -1) & 0xffffffff) == value else "different"] += 1
        hit_names[text] = {"name_offset": f["value_offset"], "ordinal": ordinal,
                           "crc32_of_utf8": value, "same_ordinal_field1": id_field.get("unsigned_varint") if id_field else None,
                           "same_ordinal_field3_offset": groups[3][ordinal]["offset"] if ordinal < len(groups[3]) else None}
    attack_links = []
    hit_counts = Counter()
    for table, rows in parsed.items():
        if table not in {"AutoAnimTrackAnalysis_AttackAnimInfo", "AutoAnimTrackAnalysis_ConditionAttackAnimInfo"}:
            continue
        for row in rows:
            for text in row["fields"].get("text_vector0") or []:
                match = hit_names.get(text)
                hit_counts["matched" if match else "unmatched"] += 1
                attack_links.append({"table": table, "row_key": row["key"], "ddbl_row_offset": row["offset"], "text": text, "hit_name_match": match})
    write("attack-hit-name-joins.json", {"hit_archive_name_rows": len(hit_names), "top_level_counts": {str(k): len(v) for k, v in groups.items()},
                                       "same_ordinal_utf8_crc32_low32_checks": dict(crc_checks), "matches": attack_links})

    collider_path = ART / "network/hit_runtime_collider_param_archive.bytes"
    collider_data = collider_path.read_bytes()
    collider_manifest = next(x for x in read(ART / "network/summary.json")["records"] if x["name"] == "hit_runtime_collider_param_archive")
    if sha(collider_data) != collider_manifest["payload_sha256"]:
        raise ValueError("Collider archive differs from extraction manifest")
    colliders = {}
    collider_crc = Counter()
    for record in wire_fields(collider_data):
        if record["field"] != 1 or record["wire"] != 2:
            raise ValueError("Unreviewed collider root field")
        fields = wire_fields(record["data"], record["value_offset"])
        a = [f for f in fields if f["field"] == 2 and f["wire"] == 2]
        b = [f for f in fields if f["field"] == 4 and f["wire"] == 2]
        c = [f for f in fields if f["field"] == 3 and f["wire"] == 0]
        if len(a) != 1 or len(b) != 1 or len(c) != 1:
            raise ValueError("Collider named-field grammar differs")
        name = a[0]["data"].decode("utf-8", "strict")
        if name in colliders:
            raise ValueError("Duplicate collider effect name")
        hit_text = b[0]["data"].decode("utf-8", "strict")
        crc = zlib.crc32(a[0]["data"])
        collider_crc["equal" if crc == (c[0]["unsigned_varint"] & 0xffffffff) else "different"] += 1
        colliders[name] = {"record_offset": record["offset"], "field2_text": name, "field2_value_offset": a[0]["value_offset"],
                           "field3_unsigned_varint": str(c[0]["unsigned_varint"]), "field4_text": hit_text,
                           "field4_value_offset": b[0]["value_offset"], "hit_group_name_match": hit_names.get(hit_text),
                           "field1_subrecords": [{"offset": f["value_offset"], "bytes": len(f["data"]), "sha256": sha(f["data"])} for f in fields if f["field"] == 1 and f["wire"] == 2]}
    write("collider-named-records.json", {"records": colliders, "field2_crc32_vs_field3_low32": dict(collider_crc),
                                         "hit_group_name_matches": sum(bool(c["hit_group_name_match"]) for c in colliders.values())})

    fx_counts = Counter()
    fx_samples = []
    fx_links = []
    for row in parsed.get("AutoAnimTrackAnalysis_AttackFxInfo", []):
        text = row["fields"]["literal_text"]
        if len(text) > 10000:
            raise ValueError("FX literal exceeds declared analysis bound")
        try:
            value = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            fx_counts["not_literal_dict"] += 1
            continue
        group = [value] if isinstance(value, dict) else list(value) if isinstance(value, tuple) else None
        if not group or len(group) > 100 or not all(isinstance(item, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in item.items()) for item in group):
            fx_counts["unsupported_literal_shape"] += 1
            continue
        fx_counts["single_dict_rows" if isinstance(value, dict) else "tuple_dict_rows"] += 1
        for item in group:
            for key in item:
                fx_counts["key:" + key] += 1
            text = item.get("hitId")
            match = hit_names.get(text)
            fx_counts["hitId_name_matched" if match else "hitId_name_unmatched"] += 1
            # Explicit, reversible prefix removal; preserve both strings. It is
            # a candidate data join, not a recovered resource loader operation.
            stripped = text[len("fxattack/"):] if isinstance(text, str) and text.startswith("fxattack/") else None
            collider_match = colliders.get(stripped)
            fx_counts["prefix_removed_collider_match" if collider_match else "prefix_removed_collider_unmatched"] += 1
            fx_links.append({"row_key": row["key"], "ddbl_row_offset": row["offset"], "literal_fields": item, "hit_name_match": match,
                             "candidate_transform": "remove exact leading fxattack/", "transformed_text": stripped,
                             "collider_field2_match": collider_match})
        if len(fx_samples) < 4:
            fx_samples.append({"row_key": row["key"], "ddbl_row_offset": row["offset"], "literal_text": row["fields"]["literal_text"], "literal_dicts": group})
    write("fx-hit-name-joins.json", {"rows": fx_links, "counts": dict(fx_counts)})

    state_path = ART / "combat/anim_state_set_archive.bytes"
    state_data = state_path.read_bytes()
    state_manifest = next(x for x in read(ART / "combat/target-archives.json") if x["name"] == "anim_state_set_archive")
    if sha(state_data) != state_manifest["sha256"]:
        raise ValueError("State archive differs from extraction manifest")
    states_by_low32 = defaultdict(list)
    for record in wire_fields(state_data):
        if record["field"] != 1 or record["wire"] != 2:
            continue
        fields = wire_fields(record["data"], record["value_offset"])
        keys = [f for f in fields if f["field"] == 1 and f["wire"] == 0]
        if len(keys) != 1:
            raise ValueError("State record identifier shape differs")
        key = keys[0]["unsigned_varint"]
        states_by_low32[key & 0xffffffff].append({"raw_unsigned_varint": str(key), "record_offset": record["offset"], "field1_offset": keys[0]["offset"]})
    state_counts = Counter()
    state_joins = []
    for row in parsed.get("AutoAnimatorStates_MaxStateMachineConf", []):
        for role, text in [("key_text", row["key"]), ("text0", row["fields"]["text0"])]:
            value = zlib.crc32(text.encode("utf-8"))
            matches = states_by_low32.get(value, [])
            state_counts[role + ("_crc32_low32_matched" if matches else "_crc32_low32_unmatched")] += 1
            state_joins.append({"role": role, "text": text, "ddbl_row_offset": row["offset"], "calculated_crc32": value, "same_low32_wire_records": matches})
    write("state-name-crc-candidates.json", {"counts": dict(state_counts), "rows": state_joins, "limits": "CRC32 candidate equality only, not a proved key algorithm or runtime edge"})

    sample_names = ["female_saber_attack_heavy_02_recover", "male_ka_parry_02", "male_bow_dodge_back_double_soul_01"]
    samples = []
    clips_by_key = {r["key"]: r for r in parsed.get("AutoAnimationClip_AnimClipInfo", [])}
    for name in sample_names:
        for source in names.get(name, []):
            row = clips_by_key.get(source["key_word64"])
            if row:
                words = row["fields"]["words0_8"]
                samples.append({"name_text": name, "archive": source, "ddbl": row,
                                "words0_8_as_f32_candidate": [struct.unpack("<f", struct.pack("<I", v))[0] for v in words],
                                "field_type_unit_limit": "Float display only; original column types, units and gameplay window meaning unproved"})
    selected = {"clip_samples": samples, "fx_samples": fx_samples}
    for table, rows in parsed.items():
        if "AttackAnimInfo" in table:
            picks = [r for r in rows if r["key"] in sample_names]
            picks += [r for r in rows if "male_sword_shock" in str(r["key"])][:2]
            selected[table] = picks
    write("selected-generated-records.json", selected)
    result = {"probe_sha256": sha(Path(__file__).read_bytes()), "sources": sources,
              "grammars": grammars, "animation_archive_sha256": sha(anim_data), "hit_archive_sha256": sha(hit_data),
              "animation_join_counts": {"ddbl_rows": len(clips_by_key), "archive_identifier_rows": len(animation_by_id), "matched": len(joins),
                                        "unmatched_ddbl": len(missing), "word0_bit_differences": len(bit_differences)},
              "attack_hit_name_counts": dict(hit_counts), "hit_crc32_same_ordinal_checks": dict(crc_checks),
              "collider_archive_sha256": sha(collider_data), "collider_rows": len(colliders), "collider_crc32_vs_field3_low32": dict(collider_crc),
              "collider_hit_group_name_matches": sum(bool(c["hit_group_name_match"]) for c in colliders.values()),
              "fx_literal_counts": dict(fx_counts), "selected_clip_sample_count": len(samples), "state_name_crc_candidates": dict(state_counts),
              "limits": ["Data equality does not prove runtime reference or execution", "Field aliases and float displays have no proven time unit"]}
    write("analysis.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "sources"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
