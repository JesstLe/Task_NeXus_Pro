"""Recover named state/tag sets and exact ID partitions, without timing claims."""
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
OUT = ART / "animation-names"
EXPECTED = "2ee85fb03dd72ec63c2053524944dbe7beb21606428fa726c2a65d6506b2fa0e"
sys.path.insert(0, str(Path(__file__).parent))
from network_probe import wire_fields, varint


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value, compact=False):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=None if compact else 2) + "\n", encoding="utf-8")


def origin(record):
    return {"value_offset": record["value_offset"], "bytes": len(record["data"]), "record_sha256": sha(record["data"])}


def fixed(field):
    return {"tag_offset": field["offset"], "raw_hex": field["raw_hex"], "float32_candidate": struct.unpack("<f", bytes.fromhex(field["raw_hex"]))[0]}


def text(field):
    return {"name": field["data"].decode("utf-8"), "value_offset": field["value_offset"], "bytes": field["bytes"], "crc32_utf8": zlib.crc32(field["data"])}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-hash", type=int)
    ap.add_argument("--tag-hash", type=int)
    ap.add_argument("--text")
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()
    if not 1 <= args.limit <= 100:
        raise ValueError("limit must be 1..100")
    if sum(v is not None for v in (args.state_hash, args.tag_hash, args.text)) > 1:
        raise ValueError("Choose one query")
    if args.state_hash is not None or args.tag_hash is not None or args.text is not None:
        rows = read(OUT / "named-records.json")
        if args.text is not None:
            selected = [r for r in rows if args.text in r["clip_name"] or any(args.text in x["name"] for x in r["state_names"] + r["tag_names"])]
        else:
            key = args.state_hash if args.state_hash is not None else args.tag_hash
            if not -0x80000000 <= key <= 0xffffffff:
                raise ValueError("Hash must fit signed/unsigned 32 bits")
            domain = "state_names" if args.state_hash is not None else "tag_names"
            selected = [r for r in rows if any(x["crc32_utf8"] == key & 0xffffffff for x in r[domain])]
        print(json.dumps({"scope": "Saved static name sets; no live selection or execution windows", "matches": len(selected), "shown": selected[:args.limit]}, ensure_ascii=False, indent=2))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    source = ART / "combat/animation_info_archive.bytes"
    data = source.read_bytes()
    if sha(data) != EXPECTED:
        raise ValueError("Immutable animation payload differs")
    manifest = dict(next(r for r in read(ART / "combat/target-archives.json") if r["name"] == source.stem))
    if manifest["sha256"] != EXPECTED:
        raise ValueError("Manifest differs")
    manifest["path_id"] = str(manifest["path_id"])
    flat_path = ART / "state-sets/flat-states.json"
    flat = read(flat_path)
    by_state, by_tag, direct, blend = defaultdict(set), defaultdict(set), Counter(), Counter()
    for r in flat:
        by_state[r["state_hash"]].add(r["short_hash"])
        by_tag[r["short_hash"]].add(r["state_hash"])
        if r["motion_id"] != "0":
            direct[r["motion_id"]] += 1
        for n in r["blend_nodes"]:
            if n["motion_id"] != "0":
                blend[n["motion_id"]] += 1
    flat_ids = set(direct) | set(blend)
    generated_index_path = ART / "battle-catalog/indices/AutoAnimationClip.json"
    generated_path = ART / "battle-catalog/decoded/AutoAnimationClip.ddbl"
    generated_index = read(generated_index_path)
    if sha(generated_path.read_bytes()) != generated_index["sha256"]:
        raise ValueError("Generated table differs")
    generated_rows = {r["key"]: r for t in generated_index["tables"] if t["name"] == "AutoAnimationClip_AnimClipInfo" for r in t["rows"]}
    motions, by_name, pending = {}, {}, []
    for r in wire_fields(data):
        fs = wire_fields(r["data"], r["value_offset"])
        if r["field"] == 2:
            pending.append((r, fs))
            continue
        if r["field"] != 1 or [(f["field"], f["wire"]) for f in fs] != [(1, 0), (2, 2), (3, 5), (4, 0), (5, 0), (6, 0)]:
            raise ValueError("Unreviewed animation root schema")
        key = str(fs[0]["unsigned_varint"])
        name = fs[1]["data"].decode("utf-8")
        if key in motions or name in by_name:
            raise ValueError("Duplicate motion ID or name")
        unknowns = []
        for f in fs[3:]:
            _, at = varint(data, f["offset"])
            value, end = varint(data, at)
            unknowns.append({"field": f["field"], "tag_offset": f["offset"], "uint64": str(value), "raw_hex": data[at:end].hex()})
        generated = generated_rows.get(key)
        row = {"id": key, "name": name, **origin(r), "name_value_offset": fs[1]["value_offset"], "fixed32_f3": fixed(fs[2]),
               "unknown_varints": unknowns, "flat_direct_ref_count": direct[key], "flat_blend_ref_count": blend[key],
               "generated_row": {k: generated[k] for k in ("offset", "bytes", "sha256")} if generated else None}
        motions[key] = row
        by_name[name] = row
    zero = {k for k, r in motions.items() if r["fixed32_f3"]["raw_hex"] == "00000000"}
    nonzero = set(motions) - zero
    named_rows, state_index, tag_index = [], defaultdict(lambda: {"names": set(), "named_record_ordinals": []}), defaultdict(lambda: {"names": set(), "named_record_ordinals": []})
    distributions, stats, list_lengths = Counter(), Counter(), Counter()
    discrepancies = []
    for i, (r, fs) in enumerate(pending):
        schema = [(f["field"], f["wire"]) for f in fs]
        if schema[:2] != [(1, 2), (2, 5)] or any(n not in (3, 4) or w != 2 for n, w in schema[2:]) or [n for n, _ in schema[2:]] != sorted(n for n, _ in schema[2:]):
            raise ValueError("Unreviewed named schema")
        name = fs[0]["data"].decode("utf-8")
        motion = by_name.get(name)
        state_names = [text(f) for f in fs[2:] if f["field"] == 3]
        tag_names = [text(f) for f in fs[2:] if f["field"] == 4]
        state_hashes = {x["crc32_utf8"] for x in state_names}
        tag_hashes = {x["crc32_utf8"] for x in tag_names}
        mapped_tags = set().union(*(by_state.get(k, set()) for k in state_hashes))
        if not motion:
            raise ValueError("Named clip absent from root1")
        row = {"ordinal": i, **origin(r), "clip_name": name, "clip_name_value_offset": fs[0]["value_offset"], "motion_id": motion["id"],
               "fixed32_f2": fixed(fs[1]), "state_names": state_names, "tag_names": tag_names,
               "tag_set_equal_flat_union": tag_hashes == mapped_tags,
               "flat_motion_id_used": motion["id"] in flat_ids}
        named_rows.append(row)
        stats["fixed32_f2_equal_root1_f3"] += fs[1]["raw_hex"] == motion["fixed32_f3"]["raw_hex"]
        stats["tag_sets_equal_flat_union"] += tag_hashes == mapped_tags
        stats["unequal_name_list_lengths"] += len(state_names) != len(tag_names)
        stats["named_id_in_flat_motion_ids"] += motion["id"] in flat_ids
        list_lengths[f"{len(state_names)}/{len(tag_names)}"] += 1
        distributions[str(schema)] += 1
        if tag_hashes != mapped_tags:
            discrepancies.append({"ordinal": i, "tag_hashes": sorted(tag_hashes), "flat_tags": sorted(mapped_tags)})
        for names, index, domain, other_domain, label in [(state_names, state_index, by_state, by_tag, "state"), (tag_names, tag_index, by_tag, by_state, "tag")]:
            for item in names:
                k = item["crc32_utf8"]
                stats[label + "_name_occurrences"] += 1
                stats[label + "_crc_matches"] += k in domain
                stats[label + "_crc_other_domain_overlap"] += k in other_domain
                stats[label + "_empty_names"] += not item["name"]
                index[k]["names"].add(item["name"])
                index[k]["named_record_ordinals"].append(i)
    named_ids = {r["motion_id"] for r in named_rows}
    for name, index in [("state-name-index.json", state_index), ("tag-name-index.json", tag_index)]:
        save(name, {str(k): {"names": sorted(v["names"]), "named_record_ordinals": v["named_record_ordinals"]} for k, v in index.items()})
    save("motions.json", list(motions.values()), compact=True)
    save("named-records.json", named_rows, compact=True)
    domains = {"zero_f3_ids": sorted(zero), "nonzero_f3_ids": sorted(nonzero), "flat_direct_or_blend_ids": sorted(flat_ids),
               "generated_matched_ids": sorted(set(generated_rows) & set(motions)), "generated_unmatched_ids": sorted(set(generated_rows) - set(motions)),
               "named_record_ids": sorted(named_ids), "nonzero_without_named_record_ids": sorted(nonzero - named_ids)}
    save("id-domains.json", domains, compact=True)
    save("tag-union-discrepancies.json", discrepancies)
    summary = {"probe_sha256": sha(Path(__file__).read_bytes()), "wire_parser_sha256": sha(Path(__file__).with_name("network_probe.py").read_bytes()),
               "source": {"path": str(source.relative_to(ROOT)), "bytes": len(data), "sha256": EXPECTED, "manifest": manifest},
               "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p.read_bytes())} for p in (flat_path, generated_index_path, generated_path)],
               "root1_records": len(motions), "root1_unique_names": len(by_name), "named_records": len(named_rows),
               "distinct_named_clip_names": len({r["clip_name"] for r in named_rows}),
               "domain_counts": {k: len(v) for k, v in domains.items()},
               "id_set_equalities": {"zero_f3_equals_flat_direct_or_blend": zero == flat_ids, "nonzero_f3_equals_generated_matched": nonzero == set(generated_rows) & set(motions),
                                    "named_ids_subset_of_nonzero": named_ids <= nonzero, "named_ids_disjoint_from_flat_motion_ids": named_ids.isdisjoint(flat_ids)},
               "named_counts": dict(stats), "unique_named_states": len(state_index), "unique_named_tags": len(tag_index),
               "domain_hash_overlap": len(set(by_state) & set(by_tag)),
               "state_name_crc_collisions": {str(k): sorted(v["names"]) for k, v in state_index.items() if len(v["names"]) > 1},
               "tag_name_crc_collisions": {str(k): sorted(v["names"]) for k, v in tag_index.items() if len(v["names"]) > 1},
               "flat_state_hashes_without_root2_name": sorted(set(by_state) - set(state_index)),
               "flat_tag_hashes_without_root2_name": sorted(set(by_tag) - set(tag_index)),
               "flat_state_hashes_with_multiple_tag_values": {str(k): sorted(v) for k, v in by_state.items() if len(v) > 1},
               "list_length_distribution": dict(list_lengths), "wire_schema_distribution": dict(distributions),
               "limits": ["Exact ID-set/byte equality and CRC associations, not recovered runtime selection code.",
                          "Repeated state/tag name lists are sets of references, not proven positional pairs.",
                          "f2/f3 fixed32 units and runtime readers remain unknown; zero/nonzero groups use observed bit patterns only.",
                          "No attack, dodge, parry, invulnerability or network judgment window follows from name or float data."]}
    save("summary.json", summary)
    print(json.dumps({"root1": len(motions), "named_records": len(named_rows), "domain_counts": summary["domain_counts"], "id_equalities": summary["id_set_equalities"], "named_counts": summary["named_counts"], "distinct_states": len(state_index), "distinct_tags": len(tag_index)}))


if __name__ == "__main__":
    main()
