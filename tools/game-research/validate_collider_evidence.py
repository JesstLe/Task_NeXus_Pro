"""Grouped read-only source, embedded-schema and independent object spot checks."""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/collider-prefabs"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
import UnityPy
from network_probe import wire_fields


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    report = read(OUT / "summary.json")
    comparisons = read(OUT / "comparisons.json")
    assert report["probe_sha256"] == sha(Path(__file__).with_name("collider_prefab_probe.py").read_bytes())
    assert comparisons["probe_sha256"] == sha(Path(__file__).with_name("compare_collider_archive.py").read_bytes())
    assert comparisons["source_prefabs_sha256"] == sha((OUT / "prefab-cells.json").read_bytes())
    assert report["error_count"] == 0 and report["parsed_root_cells"] == report["indexed_prefabs"] == comparisons["name_matches"]
    hashes = []
    for bundle in report["bundles"]:
        for source, expected in [(Path(bundle["source"]), bundle["source_sha256"]), (ROOT / bundle["cab"], bundle["cab_sha256"])]:
            assert sha(source.read_bytes()) == expected
            hashes.append({"path": str(source), "sha256": expected, "passed": True})
    sources = {}
    checks = []
    for schema in read(OUT / "schemas.json"):
        path = ROOT / schema["cab"]
        if schema["cab"] not in sources:
            sources[schema["cab"]] = {str(o.path_id): o for o in UnityPy.load(str(path)).objects}
        obj = sources[schema["cab"]][schema["path_id"]]
        assert obj.byte_start == schema["cab_offset"] and sha(obj.get_raw_data()) == schema["object_sha256"]
        structure = obj.dump_typetree_structure()
        schema_path = ROOT / schema["schema_path"]
        assert structure == schema_path.read_text(encoding="utf-8")
        assert schema["schema_sha256"] == sha(schema_path.read_bytes())
        obj.read_typetree(check_read=True)
        checks.append({"class": schema["class"], "schema_reproduced_from_source": True, "text_normalization": "universal newlines only; saved-file hash separately verified"})
    # Spot-check the asymmetric airattack pair using independent object reads,
    # bypassing the saved native field snapshots and comparison routine.
    bundle = next(b for b in report["bundles"] if b["bundle"] == "5/e/5ecc7645085dafec")
    env = UnityPy.load(str(ROOT / bundle["cab"]))
    objects = {o.path_id: o for o in env.objects}
    go = env.container["assets/res/effect/fxattack/fxattack_airattack_attack_01.prefab"].deref().read_typetree(check_read=True)
    cell = next(objects[p["component"]["m_PathID"]].read_typetree(check_read=True) for p in go["m_Component"]
                if objects[p["component"]["m_PathID"]].type.name == "MonoBehaviour" and
                "hit_colliders" in objects[p["component"]["m_PathID"]].read_typetree(check_read=True))
    archive_path = ROOT / "artifacts/game-research/network/hit_runtime_collider_param_archive.bytes"
    data = archive_path.read_bytes()
    assert sha(data) == comparisons["archive_sha256"]
    config = None
    for record in wire_fields(data):
        fields = wire_fields(record["data"], record["value_offset"])
        if any(f["field"] == 2 and f.get("data") == b"fxattack_airattack_attack_01" for f in fields):
            config = fields
            break
    assert config is not None
    archived = [f for f in config if f["field"] == 1]
    spot_checks = []
    for i, ptr in enumerate(cell["hit_colliders"]):
        obj = objects[ptr["m_PathID"]]
        tree = obj.read_typetree(check_read=True)
        fs = wire_fields(archived[i]["data"], archived[i]["value_offset"])
        for label, n in [("m_Radius", 6), ("m_Height", 7)]:
            field = next(f for f in fs if f["field"] == n)
            actual = struct.pack("<f", tree[label]).hex()
            assert actual == field["raw_hex"]
            spot_checks.append({"ordinal": i, "native_path_id": str(obj.path_id), "field": label, "native_value": tree[label],
                                "wire_field": n, "wire_tag_offset": field["offset"], "raw_float32_hex": actual, "passed": True})
    assert len(archived) == len(cell["hit_colliders"]) == 2
    assert spot_checks[0]["raw_float32_hex"] != spot_checks[2]["raw_float32_hex"]  # order is discriminating
    exact = [k for k in comparisons["candidate_field_counts"] if not k.startswith(("rejected.", "candidate."))]
    for k in exact:
        counts = comparisons["candidate_field_counts"][k]
        assert not any("different" in name or "absent" in name for name in counts)
        if k in comparisons["native_value_cardinality"]:
            assert comparisons["native_value_cardinality"][k] > 1
    rotations = comparisons["field13_degree_euler_to_local_quaternion_candidates"]
    selected = rotations["yxz"]
    assert selected["comparisons"] == selected["within_1e_5_components"] == 25180
    assert selected["multi_axis_comparisons"] == selected["multi_axis_within_1e_5_components"] == 375
    assert all(v["multi_axis_within_1e_5_components"] < 375 for k,v in rotations.items() if k != "yxz")
    result = {"passed": True, "script_sha256": sha(Path(__file__).read_bytes()), "source_hash_checks": hashes,
              "schemas_reproduced": checks, "independent_geometry_spots": spot_checks,
              "exact_field_candidates_checked": exact, "rotation_order_discrimination": True,
              "limits": "Data/schema/geometry evidence only; no game DLL, runtime activation, world-space range or timing verification"}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "source_hash_checks": len(hashes), "embedded_schemas": len(checks), "geometry_spots": len(spot_checks), "field_candidates": len(exact)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
