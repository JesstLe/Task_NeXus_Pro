"""Resolve explicit FX prefab paths and read their Unity object/PPtr graph offline."""
from pathlib import Path
from collections import Counter
import argparse
import bisect
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
GAME = Path(r"D:\Games\yjwj\Naraka\program")
COMBAT = ROOT / "artifacts/game-research/combat"
OUT = ROOT / "artifacts/game-research/collider-prefabs"
sys.path.insert(0, str(Path(__file__).parent))
import action_probe


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def discover():
    index = (COMBAT / "appres-index.dat").read_bytes()
    audit = read(COMBAT / "index-audit.json")
    if sha(index) != audit["entry_sha256"] or sha(Path(audit["source"]).read_bytes()) != audit["sha256"]:
        raise ValueError("Installed AppRes or reused index differs")
    boundaries = []
    for match in re.finditer(rb"\x20[0-9a-f]{32}\x20[0-9a-f]{32}", index):
        value, _, start = action_probe.read_index_string(index, match.end() + 4)
        if re.fullmatch(r"[a-z0-9]/[a-z0-9]/[a-z0-9_]+", value):
            boundaries.append((start, value))
    starts = [v[0] for v in boundaries]
    paths = [p for p in read(COMBAT / "asset-paths.json") if p["path"].startswith("assets/res/effect/fxattack/") and p["path"].endswith(".prefab")]
    records, targets = {}, []
    for p in paths:
        offset = int(p["offset"], 16)
        owner = bisect.bisect_right(starts, offset) - 1
        if owner < 0:
            raise ValueError("Path has no index record owner")
        bundle = boundaries[owner][1]
        if bundle not in records:
            records[bundle] = action_probe.bundle_record(index, bundle)
        exact = [a for a in records[bundle]["assets"] if a["path"] == p["path"] and int(a["index_data_offset"], 16) == offset]
        if len(exact) != 1:
            raise ValueError("Inferred bundle does not contain the exact indexed path/offset")
        targets.append({**p, "bundle": bundle})
    result = {"source_index_sha256": audit["sha256"], "decoded_index_sha256": audit["entry_sha256"],
              "paths": targets, "bundles": list(records.values()), "selection": "Exact assets/res/effect/fxattack/ prefix and .prefab suffix"}
    write("discovery.json", result)
    return index, result


def decode(index, discovery):
    directories = []
    for rec in discovery["bundles"]:
        # Explicit small-pool bounds: no large or unrelated shared bundles.
        directories.append(action_probe.decode_resource_bundle(GAME, index, rec["bundle"], 16, True))
    if sum(d["total_decoded"] for d in directories) > 32 * 1024 * 1024:
        raise ValueError("Selected pool exceeds 32MiB total decoded limit")
    for rec in discovery["bundles"]:
        folder = COMBAT / rec["bundle"].split("/")[-1]
        saved = folder / "block-audit.json"
        if saved.exists():
            audit = read(saved)
            if all((folder / n["name"]).exists() and sha((folder / n["name"]).read_bytes()) == n["sha256"] for n in audit["nodes"]):
                continue
        action_probe.decode_resource_bundle(GAME, index, rec["bundle"], 16, False)
    return directories


def analyze(discovery):
    sys.path.insert(0, str(ROOT / "tools/game-research/python"))
    import UnityPy
    groups = {}
    for p in discovery["paths"]:
        groups.setdefault(p["bundle"], []).append(p)
    bundle_reports, cells, errors = [], [], []
    for bundle, targets in groups.items():
        folder = COMBAT / bundle.split("/")[-1]
        audit = read(folder / "block-audit.json")
        metadata = [n for n in audit["nodes"] if not n["name"].endswith(".resS")]
        if len(metadata) != 1:
            raise ValueError("Expected exactly one metadata CAB")
        cab = folder / metadata[0]["name"]
        if sha(cab.read_bytes()) != metadata[0]["sha256"]:
            raise ValueError("Decoded CAB differs from block audit")
        env = UnityPy.load(str(cab))
        objects = {o.path_id: o for o in env.objects}
        trees = {}
        scripts = {}

        def tree(obj):
            if obj.path_id not in trees:
                trees[obj.path_id] = obj.read_typetree(check_read=True)
            return trees[obj.path_id]

        def evidence(obj):
            return {"path_id": str(obj.path_id), "type": obj.type.name, "cab_offset": obj.byte_start,
                    "bytes": obj.byte_size, "sha256": sha(obj.get_raw_data())}

        def local(ptr):
            if ptr["m_FileID"] != 0 or ptr["m_PathID"] not in objects:
                raise ValueError("Unresolved/external object reference")
            return objects[ptr["m_PathID"]]

        for obj in env.objects:
            if obj.type.name == "MonoScript":
                scripts[obj.path_id] = tree(obj)
        for target in targets:
            try:
                root = env.container[target["path"]].deref()
                if root.type.name != "GameObject":
                    raise ValueError("Selected prefab does not point to GameObject")
                root_tree = tree(root)
                components = [local(p["component"]) for p in root_tree["m_Component"]]
                cell_objects = []
                agents = []
                for component in components:
                    if component.type.name != "MonoBehaviour":
                        continue
                    t = tree(component)
                    s = scripts.get(t["m_Script"]["m_PathID"]) if t["m_Script"]["m_FileID"] == 0 else None
                    if s and s["m_ClassName"] == "PlayerColliderCell":
                        cell_objects.append((component, t, s))
                    if s and s["m_ClassName"] == "CollideCellAgent":
                        agents.append({"object": evidence(component), "tree": t})
                if len(cell_objects) != 1:
                    raise ValueError(f"Expected one root PlayerColliderCell, found {len(cell_objects)}")
                obj, config, script = cell_objects[0]
                hit_colliders = []
                for ptr in config["hit_colliders"]:
                    collider = local(ptr)
                    collider_tree = tree(collider)
                    go = local(collider_tree["m_GameObject"])
                    go_tree = tree(go)
                    transforms = [local(p["component"]) for p in go_tree["m_Component"] if local(p["component"]).type.name == "Transform"]
                    if len(transforms) != 1:
                        raise ValueError("Collider GameObject Transform is ambiguous")
                    transform = transforms[0]
                    hit_colliders.append({"object": evidence(collider), "tree": collider_tree, "game_object": evidence(go),
                                          "game_object_tree": go_tree, "transform": evidence(transform), "transform_tree": tree(transform)})
                cells.append({"path": target["path"], "index_data_offset": target["offset"], "bundle": bundle,
                              "cab": str(cab.relative_to(ROOT)), "cab_sha256": metadata[0]["sha256"],
                              "root_object": evidence(root), "root_tree": root_tree, "cell_object": evidence(obj),
                              "cell_tree": config, "script_identity": script, "hit_colliders": hit_colliders, "agents": agents})
            except (ValueError, KeyError, AttributeError) as error:
                errors.append({"path": target["path"], "bundle": bundle, "error": str(error)})
        bundle_reports.append({"bundle": bundle, "source": audit["source"], "source_sha256": audit["source_sha256"],
                               "source_bytes": audit["source_bytes"], "cab": str(cab.relative_to(ROOT)), "cab_sha256": metadata[0]["sha256"],
                               "cab_bytes": metadata[0]["bytes"], "target_prefabs": len(targets), "read_objects": len(trees),
                               "object_counts": dict(Counter(o.type.name for o in env.objects)), "script_identities": list(scripts.values())})
        print(json.dumps({"bundle": bundle, "targets": len(targets), "objects_read": len(trees)}, ensure_ascii=False), flush=True)
    write("prefab-cells.json", cells)
    write("summary.json", {"probe_sha256": sha(Path(__file__).read_bytes()), "python": sys.version,
                           "bundles": bundle_reports, "indexed_prefabs": len(discovery["paths"]), "parsed_root_cells": len(cells),
                           "hit_collider_references": sum(len(c["hit_colliders"]) for c in cells),
                           "collider_types": dict(Counter(h["object"]["type"] for c in cells for h in c["hit_colliders"])),
                           "errors": errors, "error_count": len(errors),
                           "scope": "Exact FX prefab roots, direct cell/agent components and referenced colliders/GO/Transforms; unrelated objects not fully parsed"})
    print(json.dumps({"prefabs": len(discovery["paths"]), "cells": len(cells), "errors": len(errors)}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--decode", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.discover or args.decode:
        index, discovery = discover()
        print(json.dumps({"selected_prefabs": len(discovery["paths"]), "bundles": len(discovery["bundles"])}, ensure_ascii=False))
        if args.decode:
            decode(index, discovery)
    if args.analyze:
        analyze(read(OUT / "discovery.json"))


if __name__ == "__main__":
    main()
