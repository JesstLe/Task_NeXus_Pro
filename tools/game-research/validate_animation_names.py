"""Independently re-read named animation sets, raw records and ID partitions."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import math
import struct
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "animation-names"
sys.path.insert(0, str(Path(__file__).parent))
from network_probe import wire_fields, varint


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def origin(saved, raw):
    assert (saved["value_offset"], saved["bytes"], saved["record_sha256"]) == (raw["value_offset"], len(raw["data"]), sha(raw["data"]))


def check_fixed(saved, raw):
    assert saved["tag_offset"] == raw["offset"] and saved["raw_hex"] == raw["raw_hex"]
    assert math.isfinite(saved["float32_candidate"])
    assert struct.pack("<f", saved["float32_candidate"]).hex() == raw["raw_hex"]


def safe_json(value):
    if isinstance(value, dict):
        for v in value.values():
            safe_json(v)
    elif isinstance(value, list):
        for v in value:
            safe_json(v)
    elif isinstance(value, int):
        assert abs(value) <= 2 ** 53 - 1


def main():
    s = read(OUT / "summary.json")
    assert s["probe_sha256"] == sha(Path(__file__).with_name("animation_names_probe.py").read_bytes())
    assert s["wire_parser_sha256"] == sha(Path(__file__).with_name("network_probe.py").read_bytes())
    for d in s["dependencies"]:
        assert sha((ROOT / d["path"]).read_bytes()) == d["sha256"]
    source = s["source"]
    data = (ROOT / source["path"]).read_bytes()
    assert sha(data) == source["sha256"] and len(data) == source["bytes"]
    meta = read(ART / "network/summary.json")
    cab = Path(meta["cab"])
    assert sha(cab.read_bytes()) == meta["cab_sha256"]
    with cab.open("rb") as stream:
        stream.seek(int(source["manifest"]["payload_cab_offset"], 16))
        assert stream.read(len(data)) == data
    roots = wire_fields(data)
    raw_motions = [r for r in roots if r["field"] == 1]
    raw_names = [r for r in roots if r["field"] == 2]
    assert len(roots) == len(raw_motions) + len(raw_names)
    flat = read(ART / "state-sets/flat-states.json")
    flat_source = ART / "combat/all_flat_playable_animators_archive.bytes"
    flat_data = flat_source.read_bytes()
    old = read(ART / "state-sets/summary.json")
    assert sha(flat_data) == next(r["sha256"] for r in old["sources"] if Path(r["path"]).stem == flat_source.stem)
    states = defaultdict(set)
    direct, blend = Counter(), Counter()
    for row in flat:
        start = row["state_value_offset"]
        # This offset is validated against the actual complete length-delimited
        # record table below; do not infer a record end from the next JSON row.
        states[row["state_hash"]].add(row["short_hash"])
        if row["motion_id"] != "0":
            direct[row["motion_id"]] += 1
        for n in row["blend_nodes"]:
            if n["motion_id"] != "0":
                blend[n["motion_id"]] += 1
    actual_flat = {}
    for root in wire_fields(flat_data):
        for layer in [f for f in wire_fields(root["data"], root["value_offset"]) if f["field"] == 5]:
            for row in [f for f in wire_fields(layer["data"], layer["value_offset"]) if f["field"] == 2]:
                actual_flat[row["value_offset"]] = row
    for row in flat:
        raw = actual_flat[row["state_value_offset"]]
        assert row["state_record_sha256"] == sha(raw["data"])
        fs = wire_fields(raw["data"], raw["value_offset"])
        assert row["state_hash"] == next(f["unsigned_varint"] & 0xffffffff for f in fs if f["field"] == 1)
        assert row["short_hash"] == next(f["unsigned_varint"] & 0xffffffff for f in fs if f["field"] == 2)
        assert row["motion_id"] == str(next(f["unsigned_varint"] for f in fs if f["field"] == 6))
        node_ids = [str(next(f["unsigned_varint"] for f in wire_fields(n["data"]) if f["field"] == 9)) for n in fs if n["field"] == 7]
        assert node_ids == [n["motion_id"] for n in row["blend_nodes"]]
    tags = {v for a in states.values() for v in a}
    motions = read(OUT / "motions.json")
    generated = (ART / "battle-catalog/decoded/AutoAnimationClip.ddbl").read_bytes()
    gen_index = read(ART / "battle-catalog/indices/AutoAnimationClip.json")
    gen_rows = {r["key"]: r for t in gen_index["tables"] if t["name"] == "AutoAnimationClip_AnimClipInfo" for r in t["rows"]}
    by_name, zero, nonzero, matched = {}, set(), set(), set()
    generated_count = 0
    for saved, raw in zip(motions, raw_motions, strict=True):
        origin(saved, raw)
        fs = wire_fields(raw["data"], raw["value_offset"])
        assert isinstance(saved["id"], str) and int(saved["id"]) == fs[0]["unsigned_varint"]
        assert saved["name"] == fs[1]["data"].decode("utf-8") and saved["name_value_offset"] == fs[1]["value_offset"]
        assert saved["name"] not in by_name
        by_name[saved["name"]] = saved
        check_fixed(saved["fixed32_f3"], fs[2])
        for record, f in zip(saved["unknown_varints"], fs[3:], strict=True):
            _, at = varint(data, f["offset"])
            value, end = varint(data, at)
            assert int(record["uint64"]) == value and isinstance(record["uint64"], str)
            assert record["raw_hex"] == data[at:end].hex() and record["tag_offset"] == f["offset"]
        assert (saved["flat_direct_ref_count"], saved["flat_blend_ref_count"]) == (direct[saved["id"]], blend[saved["id"]])
        (zero if fs[2]["raw_hex"] == "00000000" else nonzero).add(saved["id"])
        wr = saved["generated_row"]
        if wr is not None:
            actual = gen_rows[saved["id"]]
            assert all(wr[k] == actual[k] for k in wr)
            fragment = generated[wr["offset"]:wr["offset"] + wr["bytes"]]
            assert sha(fragment) == wr["sha256"] and str(struct.unpack_from("<Q", fragment)[0]) == saved["id"]
            generated_count += 1
            matched.add(saved["id"])
        else:
            assert saved["id"] not in gen_rows
    flat_ids = set(direct) | set(blend)
    assert zero == flat_ids and nonzero == matched and len(zero) == 27371 and len(nonzero) == 74286
    rows = read(OUT / "named-records.json")
    state_names, tag_names = defaultdict(lambda: [set(), []]), defaultdict(lambda: [set(), []])
    counts, named_ids = Counter(), set()
    for i, (saved, raw) in enumerate(zip(rows, raw_names, strict=True)):
        origin(saved, raw)
        fs = wire_fields(raw["data"], raw["value_offset"])
        assert saved["ordinal"] == i and saved["clip_name"] == fs[0]["data"].decode("utf-8")
        assert saved["clip_name_value_offset"] == fs[0]["value_offset"]
        motion = by_name[saved["clip_name"]]
        assert saved["motion_id"] == motion["id"] and saved["motion_id"] in nonzero
        named_ids.add(saved["motion_id"])
        check_fixed(saved["fixed32_f2"], fs[1])
        assert saved["fixed32_f2"]["raw_hex"] == motion["fixed32_f3"]["raw_hex"]
        raw_states = [r for r in fs if r["field"] == 3]
        raw_tags = [r for r in fs if r["field"] == 4]
        for links, raw_list, index, domain in [(saved["state_names"], raw_states, state_names, states), (saved["tag_names"], raw_tags, tag_names, tags)]:
            for link, f in zip(links, raw_list, strict=True):
                assert link["name"] == f["data"].decode("utf-8") and link["name"]
                assert link["value_offset"] == f["value_offset"] and link["bytes"] == len(f["data"])
                key = zlib.crc32(f["data"])
                assert key == link["crc32_utf8"] and key in domain
                index[key][0].add(link["name"])
                index[key][1].append(i)
        stored_tags = {zlib.crc32(f["data"]) for f in raw_tags}
        # Derive the union from the independently re-read flat records rather
        # than trusting the probe's saved boolean or its tag index.
        computed_tags = {t for f in raw_states for t in states[zlib.crc32(f["data"]) ]}
        assert stored_tags == computed_tags and saved["tag_set_equal_flat_union"]
        assert saved["motion_id"] not in flat_ids and not saved["flat_motion_id_used"]
        counts["state_occurrences"] += len(raw_states)
        counts["tag_occurrences"] += len(raw_tags)
        counts["unequal_list_lengths"] += len(raw_states) != len(raw_tags)
    for filename, index in [("state-name-index.json", state_names), ("tag-name-index.json", tag_names)]:
        expected = {str(k): {"names": sorted(v[0]), "named_record_ordinals": v[1]} for k, v in index.items()}
        assert read(OUT / filename) == expected
    domains = read(OUT / "id-domains.json")
    expected_domains = {"zero_f3_ids": zero, "nonzero_f3_ids": nonzero, "flat_direct_or_blend_ids": flat_ids,
                        "generated_matched_ids": matched, "generated_unmatched_ids": set(gen_rows) - matched,
                        "named_record_ids": named_ids, "nonzero_without_named_record_ids": nonzero - named_ids}
    assert all(set(domains[k]) == values and len(domains[k]) == len(values) for k, values in expected_domains.items())
    assert s["domain_counts"] == {k: len(v) for k, v in expected_domains.items()}
    assert len(state_names) == 9536 and len(tag_names) == 893 and len(named_ids) == len(rows) == 37518
    assert counts == {"state_occurrences": 50453, "tag_occurrences": 38899, "unequal_list_lengths": 5806}
    assert read(OUT / "tag-union-discrepancies.json") == []
    cli = []
    for query in [("--state-hash", "770101480"), ("--tag-hash", "878108615"), ("--text", "parry")]:
        run = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("animation_names_probe.py")), *query, "--limit", "2"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
        result = json.loads(run.stdout)
        assert result["matches"] > 0 and len(result["shown"]) == 2
        cli.append({"query": list(query), "matches": result["matches"], "shown": len(result["shown"])})
    invalid = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("animation_names_probe.py")), "--state-hash", "4294967296"], capture_output=True, text=True)
    assert invalid.returncode != 0 and "Hash must fit" in invalid.stderr
    for path in OUT.glob("*.json"):
        safe_json(read(path))
    result = {"passed": True, "validator_sha256": sha(Path(__file__).read_bytes()), "original_cab_payload_slice": True,
              "motion_records": len(motions), "named_records": len(rows), "independent_flat_records": len(flat), "generated_row_byte_checks": generated_count,
              "name_crc_occurrences": dict(counts), "tag_union_exact_records": len(rows), "id_partitions_exact": True,
              "safe_json_integers": True, "cli_cases": cli, "invalid_hash_rejected": True,
              "outputs_sha256": {p.name: sha(p.read_bytes()) for p in OUT.glob("*.json") if p.name != "validation.json"},
              "limits": "Whole saved-data relationships; no native timing, selection or execution claim."}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "outputs_sha256"}))


if __name__ == "__main__":
    main()
