"""Validate config field bytes, original set membership and named feedback joins."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "state-feedback"
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "python"))
from network_probe import wire_fields
from transition_probe import safe_tree
import UnityPy


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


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
    assert s["probe_sha256"] == sha(Path(__file__).with_name("state_feedback_probe.py").read_bytes())
    for d in s["dependencies"] + s["helpers"]:
        assert sha((ROOT / d["path"]).read_bytes()) == d["sha256"]
    cab = ROOT / s["config_cab"]["path"]
    assert sha(cab.read_bytes()) == s["config_cab"]["sha256"]
    objects = {str(o.path_id): o for o in UnityPy.load(str(cab)).objects}
    native = read(OUT / "native-objects.json")
    trees, fields = {}, {}
    traced, padding = 0, 0
    for record in native:
        obj = objects[record["path_id"]]
        raw = obj.get_raw_data()
        assert (obj.byte_start, obj.byte_size, sha(raw)) == (record["cab_offset"], record["bytes"], record["object_sha256"])
        tree = obj.read_typetree(check_read=True)
        assert safe_tree(tree) == record["tree"]
        trees[record["class"]] = tree
        fields[record["class"]] = {x["path"]: x for x in record["trace"]}
        covered = bytearray(len(raw))
        for f in record["trace"]:
            at, end = f["object_relative_offset"], f["end"]
            assert 0 <= at < end <= len(raw) and raw[at:end].hex() == f["raw_hex"]
            assert not any(covered[at:end])
            covered[at:end] = b"\1" * (end - at)
            if f["type"] == "string":
                size = struct.unpack_from("<i", raw, at)[0]
                assert size >= 0 and at + 4 + size <= end
                assert raw[at + 4:at + 4 + size].decode("utf-8") == f["value"]
            else:
                formats = {"float": "<f", "int": "<i", "SInt64": "<q", "UInt8": "<B"}
                code = formats[f["type"]]
                value = struct.unpack_from(code, raw, at)[0]
                assert value == (int(f["value"]) if f["type"] == "SInt64" else f["value"])
                assert struct.pack(code, value) == raw[at:at + struct.calcsize(code)]
            traced += 1
        for array in record["arrays"]:
            at = array["object_relative_offset"]
            assert struct.unpack_from("<i", raw, at)[0] == array["count"]
            assert not any(covered[at:at + 4])
            covered[at:at + 4] = b"\1" * 4
        gaps = [i for i, yes in enumerate(covered) if not yes]
        assert all(raw[i] == 0 for i in gaps)
        padding += len(gaps)
    assert traced == s["leaf_field_traces"] == 12337
    set_source = ART / "combat/anim_state_set_archive.bytes"
    set_raw = set_source.read_bytes()
    original_meta = read(ART / "state-sets/summary.json")
    assert sha(set_raw) == next(x["sha256"] for x in original_meta["sources"] if Path(x["path"]).stem == set_source.stem)
    wanted = {1228661203, 1698899533, 1060969106}
    actual_members, defined = defaultdict(set), set()
    for root in wire_fields(set_raw):
        if root["field"] not in (1, 2):
            continue
        fs = wire_fields(root["data"])
        first = next(f["unsigned_varint"] & 0xffffffff for f in fs if f["field"] == 1)
        if root["field"] == 1:
            defined.add(first)
        else:
            for f in fs:
                if f["field"] == 2 and f["unsigned_varint"] & 0xffffffff in wanted:
                    actual_members[f["unsigned_varint"] & 0xffffffff].add(first)
    set_links = read(OUT / "set-links.json")
    array_names = {"StateSetSoundConfig": "stateSetSounds", "StateSetEffectConfig": "stateSetEvent", "StateSetVisualConfig": "visualConfigs"}
    for link in set_links:
        value = trees[link["class"]][array_names[link["class"]]][link["item"]][link["field"]]
        key = value & 0xffffffff
        assert value == link["raw_value"] and key == link["low32"]
        assert link["known_set"] == (key in defined) and link["zero_value"] == (key == 0)
        if link["known_set"]:
            assert set(link["state_hashes"]) == actual_members[key]
        else:
            assert link["state_hashes"] is None
    assert {k: len(v) for k, v in actual_members.items()} == {1228661203: 226, 1698899533: 8, 1060969106: 55}
    assert 167044934 not in defined and 4150927410 not in defined and 0 not in defined
    fx_meta = read(ART / "managed-references/effect-archive.json")
    fx_raw = (ART / "managed-references/game_effect_table_set_archive.bytes").read_bytes()
    assert sha(fx_raw) == fx_meta["payload_sha256"]
    fx_cab = ROOT / fx_meta["source_cab"]
    assert sha(fx_cab.read_bytes()) == fx_meta["source_cab_sha256"]
    with fx_cab.open("rb") as stream:
        stream.seek(fx_meta["payload_cab_offset"])
        assert stream.read(len(fx_raw)) == fx_raw
    effects = read(OUT / "effect-links.json")
    for e in effects:
        config = trees["StateSetEffectConfig"]["stateSetEvent"][e["item"]]
        assert e["config"] == config["effectConfigs"][e["effect_item"]] and e["config_id"] == config["id"]
        r = e["archive"]
        assert r["key"] == e["config"]["fxName"]
        at = r["record_value_offset"]
        assert sha(fx_raw[at:at + r["record_bytes"]]) == r["record_sha256"]
        for key, offset in [(r["key"], r["key_value_offset"]), (r["literal_path"], r["path_value_offset"])]:
            raw_text = key.encode("utf-8")
            assert fx_raw[offset:offset + len(raw_text)] == raw_text
    assert len(effects) == 32 and len({e["config"]["fxName"] for e in effects}) == 26
    audio = read(ART / "audio/audio-probe.json")
    audio_raw = Path(audio["source"]).read_bytes()
    assert sha(audio_raw) == audio["sha256"]
    getter = next(f for f in audio["functions"] if f["rva"] == "0x76de0")
    start, size = int(getter["file_offset"], 16), int(getter["end_exclusive"], 16) - int(getter["rva"], 16)
    assert sha(audio_raw[start:start + size]) == getter["snippet_sha256"]
    for sound in read(OUT / "sound-links.json"):
        row = trees["StateSetSoundConfig"]["stateSetSounds"][sound["item"]]
        assert sound["tree"] == row and sound["event_name"] == row["SoundParam"]["eventName"]
        accumulator = 2166136261
        for char in sound["event_name"].lower().encode("ascii"):
            accumulator = ((accumulator * 16777619) % (2 ** 32)) ^ char
        assert accumulator == sound["event_id_short_ascii_model"]
    cache = next(r for r in read(ART / "state-transitions/native-configs.json") if r["class"] == "CrossStateInputCacheConfig")
    input_links = read(OUT / "input-feedback-links.json")
    for e in input_links:
        raw_value = cache["tree"]["AllCacheItems"][e["cache_item"]][e["cache_field"]]
        assert raw_value & 0xffffffff == e["state_hash"] and e["state_hash"] in actual_members[e["set_hash"]]
    assert [(x["cache_item"], x["cache_field"], x["state_hash"]) for x in input_links] == [(0, "StateFrom", 3372505573), (1, "StateFrom", 1275979626)]
    animation_source = ART / "combat/animation_info_archive.bytes"
    animation_data = animation_source.read_bytes()
    animation_meta = read(ART / "animation-names/summary.json")["source"]
    assert sha(animation_data) == animation_meta["sha256"]
    actual_motions = {r["value_offset"]: r for r in wire_fields(animation_data) if r["field"] == 1}
    warps = read(OUT / "motion-warp-links.json")
    groups = defaultdict(list)
    for saved, raw in zip(warps, trees["MotionWarpingRuntimeData"]["allData"], strict=True):
        key = struct.unpack("<Q", struct.pack("<q", raw["clipHash"]))[0]
        assert saved["clip_hash_uint64"] == str(key) and saved["raw_signed_clip_hash"] == str(raw["clipHash"])
        assert saved["config"] == safe_tree(raw) and saved["body_size"] == raw["bodySize"]
        m = saved["animation"]
        record = actual_motions[m["value_offset"]]
        fs = wire_fields(record["data"])
        assert fs[0]["unsigned_varint"] == key and fs[1]["data"].decode("utf-8") == m["name"]
        assert sha(record["data"]) == m["record_sha256"] and fs[2]["raw_hex"] != "00000000" and saved["nonzero_archive_f3"]
        groups[saved["clip_hash_uint64"]].append(saved)
    bodies = {90001, 90005, 90006, 91001, 91002, 91004}
    assert len(groups) == 178 and len(warps) == 1068
    assert len({(x["clip_hash_uint64"], x["body_size"]) for x in warps}) == 1068
    assert all({x["body_size"] for x in v} == bodies for v in groups.values())
    for row in read(OUT / "motion-warp-groups.json"):
        g = groups[row["clip_id"]]
        assert row["body_sizes"] == sorted(x["body_size"] for x in g)
        for field, same in row["fields_equal_across_bodies"].items():
            assert same == (len({json.dumps(x["config"][field], sort_keys=True) for x in g}) == 1)
    cli = []
    name = "male_unarmed_ceiling_dodge_front_01"
    for body, count in [(None, 6), (90001, 1), (1, 0)]:
        args = [sys.executable, "-X", "utf8", str(Path(__file__).with_name("state_feedback_probe.py")), "--clip-name", name]
        if body is not None:
            args += ["--body-size", str(body)]
        run = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
        value = json.loads(run.stdout)
        assert value["matches"] == count
        cli.append({"clip_name": name, "body_size": body, "matches": count})
    for path in OUT.glob("*.json"):
        safe_json(read(path))
    report = {"passed": True, "validator_sha256": sha(Path(__file__).read_bytes()), "native_object_rereads": 4, "raw_leaf_field_checks": traced,
              "untraced_zero_padding_bytes": padding, "actual_set_member_counts": {str(k): len(v) for k, v in actual_members.items()},
              "explicit_unmatched_visual_set_values": [167044934, 4150927410], "zero_effect_set_values": 15,
              "effect_source_slice_and_record_checks": len(effects), "native_audio_getter_snippet_match": True, "sound_name_id_model_checks": 2,
              "input_cache_membership_joins": len(input_links), "motion_warp_record_checks": len(warps), "complete_clip_body_matrix": [178, 6],
              "cli_cases": cli, "safe_json_integers": True,
              "outputs_sha256": {p.name: sha(p.read_bytes()) for p in OUT.glob("*.json") if p.name != "validation.json"},
              "limits": "Actual schema/bytes and static data links; no DLL execution, playback, consumer branch or combat window validation."}
    (OUT / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "outputs_sha256"}))


if __name__ == "__main__":
    main()
