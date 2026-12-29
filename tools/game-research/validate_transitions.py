"""Validate raw archive slices, every saved record and named/native joins."""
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
OUT = ART / "state-transitions"
sys.path.insert(0, str(Path(__file__).parent))
from network_probe import wire_fields, varint


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_record(saved, record):
    assert saved["value_offset"] == record["value_offset"]
    assert saved["bytes"] == len(record["data"])
    assert saved["record_sha256"] == sha(record["data"])


def verify_fields(saved, fields, data):
    assert len(saved) == len(fields)
    for actual, raw in zip(saved, fields):
        assert (actual["number"], actual["wire"], actual["tag_offset"]) == (raw["field"], raw["wire"], raw["offset"])
        _, at = varint(data, raw["offset"])
        if raw["wire"] == 0:
            value, end = varint(data, at)
            assert isinstance(actual["uint64"], str) and int(actual["uint64"]) == value
            assert actual["raw_hex"] == data[at:end].hex() and actual["value_offset"] == at
        elif raw["wire"] == 5:
            assert actual["value_offset"] == at and actual["raw_hex"] == data[at:at + 4].hex()
            assert math.isfinite(actual["float32_candidate"])
            assert struct.pack("<f", actual["float32_candidate"]) == data[at:at + 4]
        elif raw["wire"] == 2:
            assert actual["value_offset"] == raw["value_offset"] and actual["bytes"] == len(raw["data"])
            assert actual["raw_hex"] == raw["data"].hex()
        else:
            raise AssertionError("Unreviewed field")


def safe_integer_check(value):
    if isinstance(value, dict):
        for v in value.values():
            safe_integer_check(v)
    elif isinstance(value, list):
        for v in value:
            safe_integer_check(v)
    elif isinstance(value, int):
        assert abs(value) <= 2 ** 53 - 1, "Unsafe JSON integer"


def compare_native(saved, actual, key=""):
    if isinstance(actual, dict):
        assert set(saved) == set(actual)
        for k in actual:
            compare_native(saved[k], actual[k], k)
    elif isinstance(actual, list):
        assert len(saved) == len(actual)
        for a, b in zip(saved, actual):
            compare_native(a, b, key)
    elif key in ("m_PathID", "clipHash"):
        assert isinstance(saved, str) and int(saved) == actual
    else:
        assert saved == actual


def main():
    s = read(OUT / "summary.json")
    assert s["probe_sha256"] == sha(Path(__file__).with_name("transition_probe.py").read_bytes())
    assert s["wire_parser_sha256"] == sha(Path(__file__).with_name("network_probe.py").read_bytes())
    for dep in s["dependencies"]:
        assert sha((ROOT / dep["path"]).read_bytes()) == dep["sha256"]
    cab_meta = read(ART / "network/summary.json")
    cab = Path(cab_meta["cab"])
    assert sha(cab.read_bytes()) == cab_meta["cab_sha256"]
    payloads = {}
    for src in s["sources"]:
        data = (ROOT / src["path"]).read_bytes()
        assert sha(data) == src["sha256"] and len(data) == src["bytes"]
        with cab.open("rb") as stream:
            stream.seek(int(src["manifest"]["payload_cab_offset"], 16))
            assert stream.read(len(data)) == data
        payloads[Path(src["path"]).stem] = data
    flat = read(ART / "state-sets/flat-states.json")
    state, tag = defaultdict(set), defaultdict(set)
    flat_source = ART / "combat/all_flat_playable_animators_archive.bytes"
    flat_data = flat_source.read_bytes()
    state_meta = read(ART / "state-sets/summary.json")
    assert sha(flat_data) == next(r["sha256"] for r in state_meta["sources"] if Path(r["path"]).stem == flat_source.stem)
    by_offset = {}
    for root in wire_fields(flat_data):
        for layer in [r for r in wire_fields(root["data"], root["value_offset"]) if r["field"] == 5]:
            for r in [r for r in wire_fields(layer["data"], layer["value_offset"]) if r["field"] == 2]:
                by_offset[r["value_offset"]] = r
    for row in flat:
        raw = by_offset[row["state_value_offset"]]
        assert row["state_record_sha256"] == sha(raw["data"])
        values = {r["field"]: r["unsigned_varint"] for r in wire_fields(raw["data"]) if r["wire"] == 0}
        assert values[1] & 0xffffffff == row["state_hash"] and values[2] & 0xffffffff == row["short_hash"]
        state[row["state_hash"]].add(row["short_hash"])
        tag[row["short_hash"]].add(row["state_hash"])
    counts, pair_sets = {}, {}
    for label, name, numbers in [("base", "animator_transition_archive", [2, 3]), ("extended", "animator_transition_ex_archive", [1, 2])]:
        data = payloads[name]
        rows = read(OUT / (label + "-records.json"))
        raw_rows = wire_fields(data)
        assert len(rows) == len(raw_rows) == s["transitions"][label]["records"]
        endpoint_counts = [Counter(), Counter()]
        for i, (row, raw) in enumerate(zip(rows, raw_rows)):
            verify_record(row, raw)
            fs = wire_fields(raw["data"], raw["value_offset"])
            verify_fields(row["fields"], fs, data)
            ends = [next(f["unsigned_varint"] for f in fs if f["field"] == n) % (2 ** 32) for n in numbers]
            assert row["ordinal"] == i and row["endpoint_hashes"] == ends
            for j, v in enumerate(ends):
                endpoint_counts[j]["zero" if v == 0 else "matched" if v in state else "unmatched"] += 1
        assert [dict(c) for c in endpoint_counts] == s["transitions"][label]["endpoint_counts"]
        pair_sets[label] = {tuple(r["endpoint_hashes"]) for r in rows}
        assert len(pair_sets[label]) == s["transitions"][label]["distinct_ordered_pairs"]
        counts[label] = len(rows)
        safe_integer_check(rows)
    assert s["pair_overlap"] == {"same_order_pairs": len(pair_sets["base"] & pair_sets["extended"]),
                                  "reversed_pairs": len(pair_sets["base"] & {tuple(reversed(p)) for p in pair_sets["extended"]})}
    assert counts == {"base": 18285, "extended": 97173}
    charge = read(OUT / "charge-groups.json")
    data = payloads["charge_action_trans_param_archive"]
    weapon = (ART / "battle-catalog/decoded/WeaponConfig.ddbl").read_bytes()
    named, numeric, weapon_checks = [], 0, 0
    for entry, raw in zip(charge, wire_fields(data), strict=True):
        verify_record(entry, raw)
        assert entry["root_field"] == raw["field"]
        fs = wire_fields(raw["data"], raw["value_offset"])
        if raw["field"] in (1, 3):
            assert int(entry["group_key"]) == fs[0]["unsigned_varint"]
            wr = entry["weapon_suit_row"]
            if wr:
                fragment = weapon[wr["offset"]:wr["offset"] + wr["bytes"]]
                assert sha(fragment) == wr["sha256"] and struct.unpack_from("<I", fragment)[0] == int(entry["group_key"])
                weapon_checks += 1
            for item, raw_item in zip(entry["records"], fs[1:], strict=True):
                verify_record(item, raw_item)
                sub = wire_fields(raw_item["data"], raw_item["value_offset"])
                verify_fields(item["fields"], sub, data)
                if raw["field"] == 1:
                    ends = [f["unsigned_varint"] & 0xffffffff for f in sub[:2]]
                    assert item["endpoint_hashes"] == ends and all(v in state for v in ends)
                    numeric += 1
                else:
                    for link, field in zip(item["named_endpoints"], sub[:2], strict=True):
                        text = field["data"].decode("utf-8")
                        key = zlib.crc32(field["data"])
                        assert link["name"] == text and link["crc32_utf8"] == key
                        assert link["flat_f1_state_match"] == (key in state) and link["flat_f2_tag_match"] == (key in tag)
                        if text:
                            named.append(link)
        else:
            verify_fields(entry["fields"], fs, data)
            assert int(entry["nested_key_uint64"]) == wire_fields(fs[0]["data"])[0]["unsigned_varint"]
    assert numeric == 1164 and len(named) == 78 and len({r["name"] for r in named}) == 27
    assert all(r["flat_f1_state_match"] and not r["flat_f2_tag_match"] for r in named)
    dodge = read(OUT / "stereo-dodge.json")
    data = payloads["character_stereo_dodge_config_archive"]
    for saved, raw in zip(dodge, wire_fields(data), strict=True):
        verify_record(saved, raw)
        fs = wire_fields(raw["data"], raw["value_offset"])
        assert saved["key_uint64"] == str(fs[0]["unsigned_varint"]) and saved["label"] == fs[1]["data"].decode("utf-8")
        sub = wire_fields(fs[2]["data"], fs[2]["value_offset"])
        verify_fields(saved["fields"], sub, data)
        verify_fields(saved["nested_fields"], wire_fields(sub[3]["data"], sub[3]["value_offset"]), data)
        assert saved["name"] == sub[2]["data"].decode("utf-8") and saved["name_crc32"] == zlib.crc32(sub[2]["data"])
        assert saved["name_crc32"] not in state and saved["name_crc32"] not in tag
    sys.path.insert(0, str(Path(__file__).parent / "python"))
    import UnityPy
    envs, actual_native = {}, {}
    native = read(OUT / "native-configs.json")
    native_counts = Counter()
    for obj in native:
        if obj["source"] not in envs:
            path = Path(obj["source"])
            assert sha(path.read_bytes()) == obj["source_sha256"]
            envs[obj["source"]] = {str(o.path_id): o for o in UnityPy.load(str(path)).objects}
        source_obj = envs[obj["source"]][obj["path_id"]]
        assert (source_obj.byte_start, source_obj.byte_size) == (obj["cab_offset"], obj["bytes"])
        t = source_obj.read_typetree(check_read=True)
        compare_native(obj["tree"], t)
        actual_native[obj["class"]] = t
        for link in obj["links"]:
            array = t["AllCacheItems"] if obj["class"] == "CrossStateInputCacheConfig" else t["forceBowHoldOverrideItemList"] if obj["class"] == "ForceBowHoldOverrideConfig" else t["allData"]
            raw_value = array[link["item"]][link["field"]]
            assert raw_value == link["raw_int32"] and (raw_value & 0xffffffff) == link["low32"]
            key = link["low32"]
            expected = sorted(tag[key]) if link["domain"] == "tag" else [key] if key in state else []
            assert expected == link["matching_state_hashes"] and expected
            native_counts[link["domain"]] += 1
    animation_data = (ART / "combat/animation_info_archive.bytes").read_bytes()
    motion = {}
    for r in wire_fields(animation_data):
        if r["field"] == 1:
            fs = wire_fields(r["data"])
            motion[fs[0]["unsigned_varint"]] = (fs[1]["data"].decode("utf-8"), r)
    poses = read(OUT / "pose-animation-links.json")
    for p, raw in zip(poses, actual_native["DynamicTransitionConfig"]["allPoseData"], strict=True):
        assert isinstance(p["raw_signed_clip_hash"], str) and int(p["raw_signed_clip_hash"]) == raw["clipHash"]
        # Reinterpret the actual signed int64 bytes, independently of masking.
        key = struct.unpack("<Q", struct.pack("<q", raw["clipHash"]))[0]
        assert str(key) == p["clip_hash_uint64"] == p["animation"]["id"]
        name, r = motion[key]
        assert p["animation"]["name"] == name
        verify_record(p["animation"], r)
    assert len(poses) == 282 and native_counts == {"tag": 10, "state": 43}
    cli_cases = []
    for key in (770101480, 983601675):
        run = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("transition_probe.py")), "--state-hash", str(key), "--limit", "2"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
        value = json.loads(run.stdout)
        assert value["state_hash_u32"] == key and any(r["count"] for r in value["records"].values())
        assert (value["state"] is None) == (key == 983601675)
        cli_cases.append({"state_hash_u32": key, "known_state": value["state"] is not None, "pair_counts": {k: v["count"] for k, v in value["records"].items()}})
    invalid = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("transition_probe.py")), "--state-hash", "4294967296"], capture_output=True, text=True)
    assert invalid.returncode != 0 and "Hash must fit" in invalid.stderr
    for path in OUT.glob("*.json"):
        safe_integer_check(read(path))
    result = {"passed": True, "validator_sha256": sha(Path(__file__).read_bytes()), "cab_payload_slice_checks": 4,
              "flat_state_hash_record_checks": len(flat), "transition_record_checks": counts,
              "charge_numeric_records": numeric, "weapon_suit_row_checks": weapon_checks, "nonempty_named_state_crc_checks": len(named),
              "native_object_rereads": len(native), "native_field_joins": dict(native_counts), "pose_clip_joins": len(poses), "stereo_dodge_records": len(dodge),
              "safe_json_integers": True, "cli_cases": cli_cases, "invalid_cli_hash_rejected": True,
              "outputs_sha256": {p.name: sha(p.read_bytes()) for p in OUT.glob("*.json") if p.name != "validation.json"},
              "limits": "Static data associations only; endpoint direction, timing units, native consumers and execution windows remain unverified."}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
