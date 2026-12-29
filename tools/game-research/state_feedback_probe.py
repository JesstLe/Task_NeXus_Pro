"""Join actual state feedback configs and a complete motion-warp data matrix."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "state-feedback"
CAB = ART / "combat/a89c86ec6df2a5d1/CAB-51bb9f485c2ef7121c1548b6fc4e670b"
EXPECTED = "f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d"
OBJECTS = {"StateSetSoundConfig": "2197781511685136223", "StateSetEffectConfig": "7477043277082411637",
           "StateSetVisualConfig": "-876540322546143694", "MotionWarpingRuntimeData": "8562471871579344345"}
sys.path.insert(0, str(Path(__file__).parent))
from typetree_trace import read_with_trace
from transition_probe import safe_tree
from build_audio_reference import short_ascii_hash
import UnityPy


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clip-name")
    ap.add_argument("--body-size", type=int)
    args = ap.parse_args()
    if args.clip_name is not None:
        rows = [r for r in read(OUT / "motion-warp-links.json") if r["animation"]["name"] == args.clip_name and (args.body_size is None or r["body_size"] == args.body_size)]
        print(json.dumps({"scope": "Saved motion correction configuration; runtime algorithm and units unconfirmed", "matches": len(rows), "records": rows}, ensure_ascii=False, indent=2))
        return
    if args.body_size is not None:
        raise ValueError("body-size requires clip-name")
    OUT.mkdir(parents=True, exist_ok=True)
    if sha(CAB.read_bytes()) != EXPECTED:
        raise ValueError("Fixed config CAB changed")
    env = UnityPy.load(str(CAB))
    objects = {str(o.path_id): o for o in env.objects}
    native = []
    trees = {}
    for cls, pid in OBJECTS.items():
        obj = objects[pid]
        tree, fields, arrays, schema = read_with_trace(obj)
        if tree != read(ART / "combat-structured" / f"{CAB.name}.{pid}.MonoBehaviour.json")["tree"]:
            raise ValueError("Saved structured tree differs")
        trees[cls] = tree
        native.append({"class": cls, "path_id": pid, "source": str(CAB.relative_to(ROOT)), "source_sha256": EXPECTED,
                       "cab_offset": obj.byte_start, "bytes": obj.byte_size, "object_sha256": sha(obj.get_raw_data()),
                       "tree": safe_tree(tree), "trace": fields, "arrays": arrays, "schema": schema})
    save("native-objects.json", native)
    sets_path = ART / "state-sets/reconstructed-sets.json"
    flat_path = ART / "state-sets/flat-states.json"
    motion_path = ART / "animation-names/motions.json"
    effect_path = ART / "managed-references/effect-archive.json"
    cache_path = ART / "state-transitions/native-configs.json"
    by_set = {r["set_hash"]: r["state_hashes"] for r in read(sets_path)}
    flat = read(flat_path)
    motions = {r["id"]: r for r in read(motion_path)}
    state_names = read(ART / "animation-names/state-name-index.json")
    rows_by_state = defaultdict(list)
    for r in flat:
        rows_by_state[r["state_hash"]].append(r)
    memberships = []
    for cls, array, field in [("StateSetSoundConfig", "stateSetSounds", "StateSet"), ("StateSetEffectConfig", "stateSetEvent", "setId"), ("StateSetVisualConfig", "visualConfigs", "stateSet")]:
        for i, item in enumerate(trees[cls][array]):
            key = item[field] & 0xffffffff
            members = by_set.get(key)
            matched_rows = [r for s in (members or []) for r in rows_by_state[s]]
            memberships.append({"class": cls, "item": i, "field": field, "raw_value": item[field], "low32": key,
                                "zero_value": key == 0, "known_set": members is not None, "state_hashes": members,
                                "named_states": [{"hash": s, "names": state_names[str(s)]["names"]} for s in (members or []) if str(s) in state_names],
                                "direct_motion_names": sorted({r["animation"]["name"] for r in matched_rows if r["animation"]})})
    save("set-links.json", memberships)
    sounds = []
    for i, item in enumerate(trees["StateSetSoundConfig"]["stateSetSounds"]):
        name = item["SoundParam"]["eventName"]
        sounds.append({"item": i, "event_name": name, "event_id_short_ascii_model": short_ascii_hash(name),
                       "set_hash": item["StateSet"] & 0xffffffff, "tree": item, "native_hash_rva": "0x76de0"})
    save("sound-links.json", sounds)
    effect = read(effect_path)
    fx = {r["key"]: r for r in effect["records"]}
    effect_links = []
    for i, item in enumerate(trees["StateSetEffectConfig"]["stateSetEvent"]):
        for j, config in enumerate(item["effectConfigs"]):
            effect_links.append({"item": i, "effect_item": j, "config_id": item["id"], "set_id": item["setId"],
                                 "config": config, "archive": fx.get(config["fxName"])})
    save("effect-links.json", effect_links)
    cache = next(r for r in read(cache_path) if r["class"] == "CrossStateInputCacheConfig")
    input_links = []
    for reference in cache["links"]:
        if reference["domain"] != "state":
            continue
        for link in memberships:
            if link["known_set"] and reference["low32"] in link["state_hashes"]:
                input_links.append({"cache_item": reference["item"], "cache_field": reference["field"], "state_hash": reference["low32"],
                                    "class": link["class"], "config_item": link["item"], "set_hash": link["low32"]})
    save("input-feedback-links.json", input_links)
    warps, by_clip = [], defaultdict(list)
    for i, item in enumerate(trees["MotionWarpingRuntimeData"]["allData"]):
        key = str(item["clipHash"] & ((1 << 64) - 1))
        motion = motions.get(key)
        row = {"item": i, "raw_signed_clip_hash": str(item["clipHash"]), "clip_hash_uint64": key, "body_size": item["bodySize"],
               "animation": {k: motion[k] for k in ("id", "name", "value_offset", "record_sha256")} if motion else None,
               "nonzero_archive_f3": motion is not None and motion["fixed32_f3"]["raw_hex"] != "00000000", "config": safe_tree(item)}
        warps.append(row)
        by_clip[key].append(row)
    save("motion-warp-links.json", warps)
    per_clip = []
    for key, rows in by_clip.items():
        fields = ("startTime", "endTime", "totalOffset", "totalRotationY", "MatchBones", "MatchBonePos")
        equality = {field: len({json.dumps(r["config"][field], sort_keys=True) for r in rows}) == 1 for field in fields}
        per_clip.append({"clip_id": key, "name": rows[0]["animation"]["name"] if rows[0]["animation"] else None,
                         "body_sizes": sorted(r["body_size"] for r in rows), "config_items": [r["item"] for r in rows], "fields_equal_across_bodies": equality})
    save("motion-warp-groups.json", per_clip)
    dependencies = [sets_path, flat_path, motion_path, effect_path, cache_path, ART / "animation-names/state-name-index.json", ART / "managed-references/game_effect_table_set_archive.bytes", ART / "audio/audio-probe.json"]
    helper_paths = ["typetree_trace.py", "transition_probe.py", "build_audio_reference.py", "network_probe.py"]
    summary = {"probe_sha256": sha(Path(__file__).read_bytes()), "helpers": [{"path": str(Path(__file__).with_name(n).relative_to(ROOT)), "sha256": sha(Path(__file__).with_name(n).read_bytes())} for n in helper_paths],
               "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p.read_bytes())} for p in dependencies],
               "config_cab": {"path": str(CAB.relative_to(ROOT)), "sha256": EXPECTED}, "objects": len(native), "leaf_field_traces": sum(len(r["trace"]) for r in native),
               "set_link_counts": {cls: dict(Counter("zero" if r["zero_value"] else "matched" if r["known_set"] else "unmatched" for r in memberships if r["class"] == cls)) for cls in OBJECTS if cls != "MotionWarpingRuntimeData"},
               "known_set_member_counts": [{"class": r["class"], "item": r["item"], "set_hash": r["low32"], "states": len(r["state_hashes"])} for r in memberships if r["known_set"]],
               "effect_references": len(effect_links), "different_effect_keys": len({r["config"]["fxName"] for r in effect_links}), "effect_archive_matches": sum(r["archive"] is not None for r in effect_links),
               "sound_events": len(sounds), "input_feedback_joins": len(input_links),
               "warp": {"records": len(warps), "different_clip_ids": len(by_clip), "animation_matches": sum(r["animation"] is not None for r in warps),
                        "body_size_counts": dict(Counter(r["body_size"] for r in warps)), "clip_body_pairs_unique": len({(r["clip_hash_uint64"], r["body_size"]) for r in warps}) == len(warps),
                        "six_body_groups": sum(len(r["body_sizes"]) == len(set(r["body_sizes"])) == 6 for r in per_clip),
                        "per_field_equal_group_counts": {field: sum(r["fields_equal_across_bodies"][field] for r in per_clip) for field in per_clip[0]["fields_equal_across_bodies"]},
                        "name_prefix_groups": dict(Counter(r["name"].split("_")[0] for r in per_clip)),
                        "name_keyword_counts": {word: sum(word in r["name"] for r in per_clip) for word in ("attack", "dodge", "shock", "parry", "hurt", "wall", "beam", "climb")},
                        "with_match_bones": sum(bool(r["config"]["MatchBones"]) for r in warps), "start_min": min(r["config"]["startTime"] for r in warps), "end_max": max(r["config"]["endTime"] for r in warps)},
               "limits": ["Static references and embedded schemas, not recovered config consumers or actual playback.", "Unmatched Visual IDs and zero effect setId remain unknown, never forced into known sets.",
                          "Motion correction start/end and sound/effect delays retain unknown time/space units; not combat windows."]}
    save("summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("objects", "leaf_field_traces", "set_link_counts", "known_set_member_counts", "effect_references", "effect_archive_matches", "input_feedback_joins", "warp")}))


if __name__ == "__main__":
    main()
