"""Index immutable animator/charge data and actual named transition configs.

This is offline association, not recovered game execution or timing logic.
All uint64 wire values and native object/clip identifiers serialize as strings.
"""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import hashlib
import json
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "state-transitions"
sys.path.insert(0, str(Path(__file__).parent))
from network_probe import wire_fields, varint

PAYLOADS = {
    "animator_transition_archive": "d619639658c9452e2a6b8f27242b9550215f35c5173dabf855166dd148512b9b",
    "animator_transition_ex_archive": "d7aacda86d022132c225a5eab62fe59b1cca303073dec3c83fc3ff1af75a93a0",
    "charge_action_trans_param_archive": "08a0ac692bb57abd8575ceaf29eeb96ba239f1aebf5491589cf9df59f444ff21",
    "character_stereo_dodge_config_archive": "ed757fd244240ecbb9dc74c9428c77e02b93be2f9867b96d620c8b7c2990f5a9",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value, compact=False):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=None if compact else 2) + "\n", encoding="utf-8")


def u32(value):
    if not 0 <= value <= 0xffffffffffffffff:
        raise ValueError("Not uint64")
    if value >> 32 not in (0, 0xffffffff) or (value >> 32 == 0xffffffff and not value & 0x80000000):
        raise ValueError("Not a zero/sign-extended 32-bit pattern")
    return value & 0xffffffff


def fields(record):
    return wire_fields(record["data"], record["value_offset"])


def one(fs, number, wire):
    found = [f for f in fs if f["field"] == number and f["wire"] == wire]
    if len(found) != 1:
        raise ValueError("Missing or repeated field")
    return found[0]


def exact(fs, schema):
    if [(f["field"], f["wire"]) for f in fs] != schema:
        raise ValueError("Unreviewed record schema")


def raw_fields(fs, source):
    result = []
    for f in fs:
        _, start = varint(source, f["offset"])
        item = {"number": f["field"], "wire": f["wire"], "tag_offset": f["offset"], "value_offset": start}
        if f["wire"] == 0:
            value, end = varint(source, start)
            item.update(uint64=str(value), raw_hex=source[start:end].hex())
        elif f["wire"] == 5:
            item.update(raw_hex=f["raw_hex"], float32_candidate=struct.unpack("<f", bytes.fromhex(f["raw_hex"]))[0])
        elif f["wire"] == 2:
            item.update(value_offset=f["value_offset"], bytes=f["bytes"], raw_hex=f["data"].hex())
        else:
            raise ValueError("Unreviewed fixed-width type")
        result.append(item)
    return result


def origin(record):
    return {"value_offset": record["value_offset"], "bytes": len(record["data"]), "record_sha256": sha(record["data"])}


def safe_tree(value, key=""):
    if isinstance(value, dict):
        return {k: safe_tree(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [safe_tree(v, key) for v in value]
    return str(value) if key in ("m_PathID", "clipHash") else value


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-hash", type=int)
    ap.add_argument("--limit", type=int, default=8)
    args = ap.parse_args()
    if not 1 <= args.limit <= 100:
        raise ValueError("limit must be 1..100")
    if args.state_hash is not None:
        if not -0x80000000 <= args.state_hash <= 0xffffffff:
            raise ValueError("Hash must fit signed/unsigned 32 bits")
        key = args.state_hash & 0xffffffff
        state = read(OUT / "state-index.json").get(str(key))
        matched = {}
        for label, filename in [("base", "base-records.json"), ("extended", "extended-records.json")]:
            rows = [r for r in read(OUT / filename) if key in r["endpoint_hashes"]]
            matched[label] = {"count": len(rows), "shown": rows[:args.limit]}
        print(json.dumps({"scope": "Saved static pairs; direction and runtime predicates unknown", "state_hash_u32": key, "state": state, "records": matched}, ensure_ascii=False, indent=2))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = read(ART / "combat/target-archives.json")
    sources, payloads = [], {}
    for name, expected in PAYLOADS.items():
        path = ART / "combat" / (name + ".bytes")
        data = path.read_bytes()
        meta = dict(next(r for r in manifest if r["name"] == name))
        if sha(data) != expected or meta["sha256"] != expected:
            raise ValueError("Fixed payload changed")
        meta["path_id"] = str(meta["path_id"])
        sources.append({"path": str(path.relative_to(ROOT)), "sha256": expected, "bytes": len(data), "manifest": meta})
        payloads[name] = data
    flat_path = ART / "state-sets/flat-states.json"
    flat = read(flat_path)
    by_state, by_tag = defaultdict(list), defaultdict(set)
    for r in flat:
        by_state[r["state_hash"]].append(r)
        by_tag[r["short_hash"]].add(r["state_hash"])
    state_index = {str(k): {"flat_records": len(v), "animators": sorted({r["animator"] for r in v}),
                           "motion_names": sorted({r["animation"]["name"] for r in v if r["animation"]})} for k, v in by_state.items()}
    save("state-index.json", state_index)
    save("tag-index.json", {str(k): sorted(v) for k, v in by_tag.items()})
    transition_stats, pair_sets = {}, {}
    for name, label, endpoint_numbers in [("animator_transition_archive", "base", [2, 3]), ("animator_transition_ex_archive", "extended", [1, 2])]:
        data = payloads[name]
        rows, distributions, endpoint_counts, unmatched = [], defaultdict(Counter), [Counter(), Counter()], []
        schema = [(1, 0), (2, 0), (3, 0), (4, 0), (5, 5), (6, 5)] if label == "base" else [(1, 0), (2, 0), (3, 0), (4, 5), (5, 0), (6, 0), (7, 0)]
        for i, root in enumerate(wire_fields(data)):
            if (root["field"], root["wire"]) != (1, 2):
                raise ValueError("Unreviewed transition root")
            fs = fields(root)
            exact(fs, schema)
            endpoints = [u32(one(fs, n, 0)["unsigned_varint"]) for n in endpoint_numbers]
            row = {"ordinal": i, **origin(root), "fields": raw_fields(fs, data), "endpoint_hashes": endpoints}
            for j, value in enumerate(endpoints):
                endpoint_counts[j]["zero" if value == 0 else "matched" if value in by_state else "unmatched"] += 1
            if any(v and v not in by_state for v in endpoints):
                unmatched.append(row)
            for f in fs:
                distributions[f"f{f['field']}/wire{f['wire']}"][str(f.get("unsigned_varint", f.get("raw_hex")))] += 1
            rows.append(row)
        pairs = {tuple(r["endpoint_hashes"]) for r in rows}
        pair_sets[label] = pairs
        transition_stats[label] = {"records": len(rows), "endpoint_wire_fields": endpoint_numbers, "endpoint_counts": [dict(c) for c in endpoint_counts],
                                   "distinct_ordered_pairs": len(pairs), "unmatched_records": unmatched,
                                   "field_distributions": {k: dict(v) for k, v in distributions.items() if len(v) < 64}}
        save(label + "-records.json", rows, compact=True)
    pair_overlap = {"same_order_pairs": len(pair_sets["base"] & pair_sets["extended"]),
                    "reversed_pairs": len(pair_sets["base"] & {(b, a) for a, b in pair_sets["extended"]})}
    weapon_index_path = ART / "battle-catalog/indices/WeaponConfig.json"
    weapon_index = read(weapon_index_path)
    weapon_path = ART / "battle-catalog/decoded/WeaponConfig.ddbl"
    weapon_data = weapon_path.read_bytes()
    if sha(weapon_data) != weapon_index["sha256"]:
        raise ValueError("Weapon data differs")
    weapon_rows = {r["key"]: r for t in weapon_index["tables"] if t["name"] == "WeaponConfig_WeaponSuit" for r in t["rows"]}
    charge, named, numeric, config_rows = [], [], [], []
    data = payloads["charge_action_trans_param_archive"]
    for i, root in enumerate(wire_fields(data)):
        fs = fields(root)
        kind = root["field"]
        entry = {"ordinal": i, "root_field": kind, **origin(root)}
        if kind in (1, 3):
            if [(f["field"], f["wire"]) for f in fs] != [(1, 0)] + [(2, 2)] * (len(fs) - 1):
                raise ValueError("Unreviewed charge group")
            key = one(fs, 1, 0)["unsigned_varint"]
            entry.update(group_key=str(key), weapon_suit_row=weapon_rows.get(key), records=[])
            for j, child in enumerate(fs[1:]):
                cf = fields(child)
                exact(cf, [(1, 0), (2, 0), (3, 5), (4, 5), (5, 0)] if kind == 1 else [(1, 2), (2, 2), (3, 5), (4, 0)])
                row = {"group_ordinal": i, "record_ordinal": j, **origin(child), "fields": raw_fields(cf, data)}
                if kind == 1:
                    values = [u32(one(cf, n, 0)["unsigned_varint"]) for n in (1, 2)]
                    row.update(endpoint_hashes=values, endpoint_state_matches=[v in by_state for v in values])
                    numeric.append(row)
                else:
                    links = []
                    for n in (1, 2):
                        text = one(cf, n, 2)["data"].decode("utf-8")
                        key_crc = zlib.crc32(text.encode("utf-8"))
                        link = {"field": n, "name": text, "crc32_utf8": key_crc,
                                "flat_f1_state_match": key_crc in by_state, "flat_f2_tag_match": key_crc in by_tag}
                        links.append(link)
                        if text:
                            named.append({**link, "group_ordinal": i, "record_ordinal": j})
                    row["named_endpoints"] = links
                entry["records"].append(row)
        elif kind in (2, 4):
            exact(fs, [(1, 2)] + [(n, 5) for n in range(2, 10)])
            key_fields = fields(fs[0])
            exact(key_fields, [(1, 0)])
            entry.update(fields=raw_fields(fs, data), nested_key_uint64=str(key_fields[0]["unsigned_varint"]))
            config_rows.append(entry)
        else:
            raise ValueError("Unreviewed charge root")
        charge.append(entry)
    save("charge-groups.json", charge)
    save("named-state-links.json", named)
    dodge, data = [], payloads["character_stereo_dodge_config_archive"]
    for i, root in enumerate(wire_fields(data)):
        fs = fields(root)
        exact(fs, [(1, 0), (2, 2), (3, 2)])
        sub = fields(fs[2])
        exact(sub, [(1, 5), (2, 5), (3, 2), (4, 2)])
        nested = fields(sub[3])
        exact(nested, [(1, 5), (2, 5)])
        text = sub[2]["data"].decode("utf-8")
        key = zlib.crc32(text.encode("utf-8"))
        dodge.append({"ordinal": i, **origin(root), "key_uint64": str(fs[0]["unsigned_varint"]), "label": fs[1]["data"].decode("utf-8"),
                      "fields": raw_fields(sub, data), "nested_fields": raw_fields(nested, data), "name": text, "name_crc32": key,
                      "flat_f1_state_match": key in by_state, "flat_f2_tag_match": key in by_tag})
    save("stereo-dodge.json", dodge)
    animation_source = ART / "combat/animation_info_archive.bytes"
    animation_data = animation_source.read_bytes()
    animation_expected = next(r["sha256"] for r in manifest if r["name"] == "animation_info_archive")
    if sha(animation_data) != animation_expected:
        raise ValueError("Animation dictionary differs")
    animations = {}
    for r in wire_fields(animation_data):
        if r["field"] != 1:
            continue
        fs = fields(r)
        key = one(fs, 1, 0)["unsigned_varint"]
        animations[key] = {"id": str(key), "name": one(fs, 2, 2)["data"].decode("utf-8"), **origin(r)}
    native, tag_links, state_links, pose_links = [], [], [], []
    structured_path = ART / "combat-structured/structured-probe.json"
    for file in read(structured_path)["files"]:
        scripts = {o["path_id"]: o["script"]["m_ClassName"] for o in file["objects"] if o.get("script")}
        for obj in file["objects"]:
            cls = scripts.get((obj.get("m_Script") or {}).get("m_PathID"))
            if obj["type"] != "MonoBehaviour" or cls not in ("DynamicTransitionConfig", "ForceBowHoldOverrideConfig", "CrossStateInputCacheConfig"):
                continue
            tree_path = ART / "combat-structured" / obj["tree_file"]
            t = read(tree_path)["tree"]
            record = {"class": cls, "source": file["path"], "source_sha256": file["sha256"], "path_id": str(obj["path_id"]),
                      "cab_offset": obj["byte_start"], "bytes": obj["byte_size"], "tree_file": str(tree_path.relative_to(ROOT)), "tree": safe_tree(t)}
            refs = []
            if cls == "CrossStateInputCacheConfig":
                for i, row in enumerate(t["AllCacheItems"]):
                    refs += [(i, k, row[k], "tag" if k.startswith("Tag") else "state") for k in ("StateFrom", "StateTo", "TagFrom", "TagTo") if row[k]]
            elif cls == "ForceBowHoldOverrideConfig":
                for i, row in enumerate(t["forceBowHoldOverrideItemList"]):
                    refs += [(i, k, v, "tag" if k == "TagRaw" else "state") for k, v in row.items() if v]
            else:
                refs = [(i, "targetHash", row["targetHash"], "state") for i, row in enumerate(t["allData"])]
                for i, row in enumerate(t["allPoseData"]):
                    key = row["clipHash"] & 0xffffffffffffffff
                    pose_links.append({"item": i, "raw_signed_clip_hash": str(row["clipHash"]), "clip_hash_uint64": str(key), "animation": animations.get(key)})
            links = []
            for i, field, raw, domain in refs:
                key = raw & 0xffffffff
                matched = sorted(by_tag.get(key, ())) if domain == "tag" else ([key] if key in by_state else [])
                link = {"class": cls, "item": i, "field": field, "domain": domain, "raw_int32": raw, "low32": key,
                        "matching_state_hashes": matched, "other_domain_numeric_overlap": key in (by_state if domain == "tag" else by_tag)}
                links.append(link)
                (tag_links if domain == "tag" else state_links).append(link)
            record["links"] = links
            native.append(record)
    save("native-configs.json", native)
    save("pose-animation-links.json", pose_links)
    summary = {"probe_sha256": sha(Path(__file__).read_bytes()), "wire_parser_sha256": sha(Path(__file__).with_name("network_probe.py").read_bytes()),
               "sources": sources, "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p.read_bytes())} for p in [flat_path, weapon_index_path, weapon_path, animation_source, structured_path]],
               "transitions": transition_stats, "pair_overlap": pair_overlap,
               "charge": {"root_category_counts": dict(Counter(r["root_field"] for r in charge)), "numeric_records": len(numeric),
                          "numeric_endpoint_matches": sum(sum(r["endpoint_state_matches"]) for r in numeric),
                          "numeric_groups_weapon_suit_matches": sum(r["weapon_suit_row"] is not None for r in charge if r["root_field"] == 1),
                          "named_records": sum(len(r["records"]) for r in charge if r["root_field"] == 3), "nonempty_name_occurrences": len(named),
                          "distinct_names": len({r["name"] for r in named}), "name_crc_state_matches": sum(r["flat_f1_state_match"] for r in named),
                          "name_crc_tag_matches": sum(r["flat_f2_tag_match"] for r in named), "unknown_config_records": len(config_rows)},
               "native": {"objects": len(native), "tag_links": len(tag_links), "matched_tag_links": sum(bool(r["matching_state_hashes"]) for r in tag_links),
                          "state_links": len(state_links), "matched_state_links": sum(bool(r["matching_state_hashes"]) for r in state_links),
                          "pose_clip_links": len(pose_links), "pose_clip_matches": sum(r["animation"] is not None for r in pose_links)},
               "stereo_dodge": {"records": len(dodge), "name_crc_state_matches": sum(r["flat_f1_state_match"] for r in dodge), "name_crc_tag_matches": sum(r["flat_f2_tag_match"] for r in dodge)},
               "limits": ["Endpoint order is saved field order, not proven source/target direction.", "Fixed32 float interpretations retain bits; units and consumers unknown.",
                          "flat.short_hash is a legacy project alias for f2, now corroborated by named Tag fields; not a recovered native shortNameHash declaration.",
                          "minDuration/maxDuration are named native configuration data, not proven attack/dodge/parry windows."]}
    save("summary.json", summary)
    print(json.dumps({"records": {k: v["records"] for k, v in transition_stats.items()}, "pair_overlap": pair_overlap, "charge": summary["charge"], "native": summary["native"], "stereo_dodge": summary["stereo_dodge"]}))


if __name__ == "__main__":
    main()
