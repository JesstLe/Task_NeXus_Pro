"""Save actual embedded Unity schemas and locate the remaining archive names."""
from pathlib import Path
from collections import Counter
import bisect
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/collider-prefabs"
COMBAT = ROOT / "artifacts/game-research/combat"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
import UnityPy
from action_probe import read_index_string, bundle_record
from network_probe import wire_fields


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    summary = read(OUT / "summary.json")
    wanted = {"PlayerColliderCell", "CollideCellAgent", "CapsuleCollider", "SphereCollider", "GameObject", "Transform"}
    schemas = []
    schema_dir = OUT / "schemas"
    schema_dir.mkdir(exist_ok=True)
    for bundle in summary["bundles"][:1]:
        cab = ROOT / bundle["cab"]
        if sha(cab.read_bytes()) != bundle["cab_sha256"]:
            raise ValueError("CAB fingerprint changed")
        env = UnityPy.load(str(cab))
        scripts = {o.path_id: o.read_typetree(check_read=True) for o in env.objects if o.type.name == "MonoScript"}
        for obj in env.objects:
            label = obj.type.name
            if label == "MonoBehaviour":
                t = obj.read_typetree(check_read=True)
                s = scripts.get(t["m_Script"]["m_PathID"]) if t["m_Script"]["m_FileID"] == 0 else None
                label = s["m_ClassName"] if s else "unresolved"
            if label not in wanted:
                continue
            if not getattr(obj.serialized_type, "node", None):
                raise ValueError("Schema is not embedded in source")
            structure = obj.dump_typetree_structure()
            path = schema_dir / (label + ".typetree.txt")
            path.write_text(structure, encoding="utf-8")
            schemas.append({"class": label, "schema_path": str(path.relative_to(ROOT)), "schema_sha256": sha(path.read_bytes()),
                            "cab": bundle["cab"], "cab_sha256": bundle["cab_sha256"], "path_id": str(obj.path_id),
                            "cab_offset": obj.byte_start, "object_bytes": obj.byte_size, "object_sha256": sha(obj.get_raw_data()),
                            "embedded_type_tree": True})
            wanted.remove(label)
            if not wanted:
                break
    if wanted:
        raise ValueError("Expected source schemas missing: " + str(wanted))
    (OUT / "schemas.json").write_text(json.dumps(schemas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cells = read(OUT / "prefab-cells.json")
    names = {c["cell_tree"]["prefabName"] for c in cells}
    archive_path = ROOT / "artifacts/game-research/network/hit_runtime_collider_param_archive.bytes"
    archive_data = archive_path.read_bytes()
    comparisons = read(OUT / "comparisons.json")
    if sha(archive_data) != comparisons["archive_sha256"]:
        raise ValueError("Archive fingerprint changed")
    all_names = set()
    for record in wire_fields(archive_data):
        fs = wire_fields(record["data"])
        all_names.add(next(f["data"].decode("utf-8") for f in fs if f["field"] == 2 and f["wire"] == 2))
    remaining = all_names - names
    index = (COMBAT / "appres-index.dat").read_bytes()
    audit = read(COMBAT / "index-audit.json")
    if sha(index) != audit["entry_sha256"]:
        raise ValueError("Index snapshot changed")
    paths = read(COMBAT / "asset-paths.json")
    matches = {name: [] for name in remaining}
    folded = {name.casefold(): name for name in remaining}
    if len(folded) != len(remaining):
        raise ValueError("Remaining names collide under casefold")
    for p in paths:
        if not p["path"].endswith(".prefab"):
            continue
        stem = Path(p["path"]).stem
        name = folded.get(stem.casefold())
        if name:
            matches[name].append({**p, "match_kind": "exact_basename" if stem == name else "casefold_basename_candidate"})
    boundaries = []
    for m in re.finditer(rb"\x20[0-9a-f]{32}\x20[0-9a-f]{32}", index):
        name, _, start = read_index_string(index, m.end() + 4)
        if re.fullmatch(r"[a-z0-9]/[a-z0-9]/[a-z0-9_]+", name):
            boundaries.append((start, name))
    starts = [b[0] for b in boundaries]
    records = {}
    for name, found in matches.items():
        for p in found:
            owner = boundaries[bisect.bisect_right(starts, int(p["offset"], 16)) - 1][1]
            if owner not in records:
                records[owner] = bundle_record(index, owner)
            record = records[owner]
            if sum(a["path"] == p["path"] and a["index_data_offset"] == p["offset"] for a in record["assets"]) != 1:
                raise ValueError("Exact candidate path/offset not in owner record")
            p.update(bundle=owner, declared_source_bytes=record["declared_size"])
    result = {"indexed_only": True, "decoded_index_sha256": sha(index), "remaining_archive_names": len(remaining),
              "matched_unique_paths": sum(len(v) == 1 for v in matches.values()), "unmatched_names": [k for k,v in matches.items() if not v],
              "candidate_kinds": dict(Counter(v[0]["match_kind"] for v in matches.values() if len(v) == 1)),
              "candidate_bundle_count": len(records), "matches": matches,
              "scope": "Index metadata only for secondary candidates; no new source bundles read, decoded or analyzed"}
    (OUT / "remaining-archive-paths.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"embedded_schemas": len(schemas), **{k:v for k,v in result.items() if k not in ("matches", "scope")}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
