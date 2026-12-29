"""Close the saved collider-name set and record bounded consumer searches.

No method execution, DLL loading, inferred timing unit, or automatic dependency
discovery. All binary/object offsets keep their own source coordinate system.
"""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import re
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "projectile-prefabs"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
from network_probe import wire_fields
import UnityPy


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    previous = read(ART / "collider-prefabs/prefab-cells.json")
    secondary = read(OUT / "prefab-cells.json")
    cells = previous + secondary
    names = [c["cell_tree"]["prefabName"] for c in cells]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate native prefab identity")
    payload = ART / "network/hit_runtime_collider_param_archive.bytes"
    data = payload.read_bytes()
    manifest = read(ART / "network/summary.json")
    record = next(r for r in manifest["records"] if r["name"] == payload.stem)
    if sha(data) != record["payload_sha256"]:
        raise ValueError("Collider payload changed")
    configs = {}
    for root in wire_fields(data):
        fs = wire_fields(root["data"], root["value_offset"])
        if root["field"] != 1 or root["wire"] != 2:
            raise ValueError("Unreviewed root record")
        name = next(f["data"].decode("utf-8") for f in fs if f["field"] == 2)
        if name in configs:
            raise ValueError("Duplicate archive identity")
        configs[name] = fs
    if set(names) != set(configs):
        raise ValueError("Native/archived identity sets differ")
    hit_data = (ART / "network/hit_group_data_archive.bytes").read_bytes()
    hit_record = next(r for r in manifest["records"] if r["name"] == "hit_group_data_archive")
    if sha(hit_data) != hit_record["payload_sha256"]:
        raise ValueError("HitGroup payload changed")
    hit_names = {f["data"].decode("utf-8"): f["value_offset"] for f in wire_fields(hit_data) if f["field"] == 2}
    f5_examples, stats = [], Counter()
    sweep_extra = {e["name"]: e for e in read(OUT / "extra-components.json") if e["sweep"]}
    for cell in cells:
        name = cell["cell_tree"]["prefabName"]
        fs = configs[name]
        f2, f3, f4, f5 = [next(f for f in fs if f["field"] == n) for n in (2, 3, 4, 5)]
        stats["f3_matches_crc32_f2_low32"] += (f3["unsigned_varint"] & 0xffffffff) == zlib.crc32(f2["data"])
        stats["f4_hit_group_name_match"] += f4["data"].decode("utf-8") in hit_names
        stats["f5_empty"] += not f5["data"]
        if f5["data"]:
            text = f5["data"].decode("utf-8")
            stats["f5_nonempty"] += 1
            stats["f5_nonempty_hit_group_match"] += text in hit_names
            f5_examples.append({"name": name, "field5_text": text, "field5_value_offset": f5["value_offset"],
                                "hit_group_name_offset": hit_names.get(text),
                                "native_HitEventID": cell["cell_tree"]["HitEventID"],
                                "native_FriendHitEventID": cell["cell_tree"]["FriendHitEventID"],
                                "native_sweep_pointer": cell["cell_tree"]["sweepVolumeCollider"]})
        if name in sweep_extra:
            stats["sweep_present_but_f5_empty"] += not f5["data"]
            sweep_extra[name]["archive_field5"] = {"value_offset": f5["value_offset"], "bytes": len(f5["data"]), "raw_hex": f5["data"].hex()}
    shapes = Counter(h["object"]["type"] for c in cells for h in c["hit_colliders"])
    write("coverage.json", {"analyzer_sha256": sha(Path(__file__).read_bytes()), "archive_sha256": sha(data),
                            "archive_configs": len(configs), "native_cells": len(cells), "fx_cells": len(previous),
                            "projectile_cells": len(secondary), "collider_references": sum(shapes.values()),
                            "shape_counts": dict(shapes), "set_equality": True, "field_counts": dict(stats),
                            "field5_nonempty_examples": f5_examples, "sweep_counterexamples": list(sweep_extra.values()),
                            "limits": "The exact saved archive is covered; not every hitbox in the game. Field equality is not a recovered reader or activation algorithm."})

    # Read every MonoBehaviour in this explicitly selected 10.6MB CAB pool.
    # The scope is a whole selected bundle, not only the root prefab subtree.
    summary = read(OUT / "summary.json")
    mb_rows, class_counts, field_sets, script_counts = [], Counter(), defaultdict(set), Counter()
    for bundle in summary["bundles"]:
        cab = ROOT / bundle["cab"]
        if sha(cab.read_bytes()) != bundle["cab_sha256"]:
            raise ValueError("CAB changed")
        env = UnityPy.load(str(cab))
        objects = {o.path_id: o for o in env.objects}
        scripts = {i: o.read_typetree(check_read=True) for i, o in objects.items() if o.type.name == "MonoScript"}
        script_counts.update(s["m_ClassName"] for s in scripts.values())
        for obj in objects.values():
            if obj.type.name != "MonoBehaviour":
                continue
            t = obj.read_typetree(check_read=True)
            ptr = t["m_Script"]
            script = scripts.get(ptr["m_PathID"]) if ptr["m_FileID"] == 0 else None
            label = script["m_ClassName"] if script else "unresolved_script"
            class_counts[label] += 1
            field_sets[label].update(t)
            mb_rows.append({"cab": bundle["cab"], "path_id": str(obj.path_id), "cab_offset": obj.byte_start,
                            "object_sha256": sha(obj.get_raw_data()), "script": script, "tree": t})
    write("bundle-monobehaviours.json", mb_rows)

    # Compare all known hit names to all saved index path basenames. A negative
    # result only excludes this representation in this index snapshot.
    paths_path = ART / "combat/asset-paths.json"
    paths = read(paths_path)
    exact, folded = [], []
    folded_names = defaultdict(list)
    for name in hit_names:
        folded_names[name.casefold()].append(name)
    folder_tokens = ["/hitgroup/", "/hit_group/", "/hitdata/", "/hit_data/", "/hitconfig/"]
    folder_matches = {token: [] for token in folder_tokens}
    for p in paths:
        stem = Path(p["path"]).stem
        if stem in hit_names:
            exact.append(p)
        elif stem.casefold() in folded_names:
            folded.append({**p, "hit_name_candidates": folded_names[stem.casefold()]})
        for token in folder_tokens:
            if token in p["path"].casefold():
                folder_matches[token].append(p)
    type_names = {"HitDataGroupScriptableObject", "HitDataGroup", "HitDataTagScriptableObject", "ReaderHitGroupDataArchive",
                  "GenBindingHitGroupDataArchive", "BlockParryAgent", "BlockParryAgentManager", "Gen_BlockParryAgentPropDefine"}
    structured = read(ART / "combat-structured/structured-probe.json")
    locators = []
    for f in structured["files"]:
        selected = [o for o in f["objects"] if (o.get("script") or {}).get("m_ClassName") in type_names]
        if not selected:
            continue
        raw = Path(f["path"]).read_bytes()
        if sha(raw) != f["sha256"]:
            raise ValueError("Type locator source changed")
        for o in selected:
            segment = raw[o["byte_start"]:o["byte_start"] + o["byte_size"]]
            locators.append({"source": f["path"], "source_sha256": f["sha256"], "path_id": str(o["path_id"]),
                             "object_offset": o["byte_start"], "object_bytes": o["byte_size"],
                             "object_sha256": sha(segment), "script": o["script"], "method_bodies_available": False})
    links = read(ART / "combat-structured/monobehaviour-script-links.json")
    matching_links = [l for l in links if (l.get("script") or {}).get("m_ClassName") in type_names]
    write("consumer-search.json", {"analyzer_sha256": sha(Path(__file__).read_bytes()), "asset_paths_sha256": sha(paths_path.read_bytes()),
        "index_paths_checked": len(paths), "hit_names_checked": len(hit_names), "exact_hit_basename_paths": exact,
        "casefold_only_hit_basename_paths": folded, "literal_folder_token_paths": folder_matches,
        "projectile_bundle_mono_behaviours": len(mb_rows), "projectile_bundle_class_counts": dict(class_counts),
        "projectile_bundle_class_fields": {k: sorted(v) for k, v in field_sets.items()}, "projectile_bundle_mono_script_counts": dict(script_counts),
        "projectile_exact_consumer_class_hits": {k: v for k, v in class_counts.items() if k in type_names},
        "saved_standard_header_links_checked": len(links), "saved_standard_header_links_matching_target_types": matching_links,
        "target_type_locators": locators,
        "limits": ["All MonoBehaviours in only these 381 selected CABs, not all game objects or all bundles.",
                   "Global saved links can have only standard headers; missing business schemas are not silently synthesized.",
                   "Path/name absence does not prove server separation, unused client logic, or absence from other encodings.",
                   "MonoScript type identity/offset is not a recovered method signature, body or call edge."]})
    print(json.dumps({"native_cells": len(cells), "colliders": sum(shapes.values()), "projectile_bundle_mono_behaviours": len(mb_rows),
                      "class_counts": dict(class_counts), "hit_name_path_matches": len(exact) + len(folded), "type_locators": len(locators)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
