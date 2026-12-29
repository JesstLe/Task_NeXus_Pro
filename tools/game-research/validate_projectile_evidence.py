"""One consolidated, independently reread acceptance pass for the projectile module."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import struct
import sys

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


def main():
    summary, comparison = read(OUT / "summary.json"), read(OUT / "comparisons.json")
    coverage, search = read(OUT / "coverage.json"), read(OUT / "consumer-search.json")
    cells, extra = read(OUT / "prefab-cells.json"), read(OUT / "extra-components.json")
    scripts = [(summary, "wrapper_sha256", "projectile_prefab_probe.py"),
               (summary, "graph_helper_sha256", "collider_prefab_probe.py"),
               (comparison, "probe_sha256", "compare_collider_archive.py"),
               (coverage, "analyzer_sha256", "analyze_projectile_evidence.py"),
               (search, "analyzer_sha256", "analyze_projectile_evidence.py")]
    for record, key, name in scripts:
        assert record[key] == sha(Path(__file__).with_name(name).read_bytes())
    assert summary["error_count"] == 0
    assert summary["parsed_root_cells"] == comparison["name_matches"] == len(cells) == len(extra) == 381
    assert comparison["source_prefabs_sha256"] == sha((OUT / "prefab-cells.json").read_bytes())
    hashes, blocks = [], 0
    for bundle in summary["bundles"]:
        audit_path = ART / "combat" / bundle["bundle"].split("/")[-1] / "block-audit.json"
        audit = read(audit_path)
        assert audit["file_end_exact"] and audit["source_sha256"] == bundle["source_sha256"]
        targets = [(Path(bundle["source"]), bundle["source_sha256"])]
        targets += [(audit_path.parent / n["name"], n["sha256"]) for n in audit["nodes"]]
        for path, expected in targets:
            assert sha(path.read_bytes()) == expected
            hashes.append({"path": str(path), "sha256": expected, "passed": True})
        blocks += len(audit["blocks"])
    assert len(hashes) == 765 and blocks == 424
    cached = {}

    def objects(cab):
        if cab not in cached:
            env = UnityPy.load(str(ROOT / cab))
            cached[cab] = env, {str(o.path_id): o for o in env.objects}
        return cached[cab]

    schemas = []
    for label, s in read(OUT / "schemas.json").items():
        _, objs = objects(s["cab"])
        obj = objs[s["object_path_id"]]
        assert obj.byte_start == s["object_offset"] and sha(obj.get_raw_data()) == s["object_sha256"]
        file = ROOT / s["path"]
        assert sha(file.read_bytes()) == s["sha256"]
        assert obj.dump_typetree_structure() == file.read_text(encoding="utf-8")
        schemas.append(label)
    data = (ART / "network/hit_runtime_collider_param_archive.bytes").read_bytes()
    assert sha(data) == comparison["archive_sha256"] == coverage["archive_sha256"]
    configs = {}
    for r in wire_fields(data):
        fs = wire_fields(r["data"], r["value_offset"])
        configs[next(f["data"].decode("utf-8") for f in fs if f["field"] == 2)] = fs
    samples = ["chain_arrow_base", "device_sniper_bullet_01", "wp_crossbow_yingziwushi3Discgun_bullet"]
    sphere_cell = next(c for c in cells if any(h["object"]["type"] == "SphereCollider" for h in c["hit_colliders"]))
    samples.append(sphere_cell["cell_tree"]["prefabName"])
    spots, independent_sweep = [], None
    for name in samples:
        c = next(c for c in cells if c["cell_tree"]["prefabName"] == name)
        env, objs = objects(c["cab"])
        root = env.container[c["path"]].deref().read_typetree(check_read=True)
        # Locate the Cell by its actual script identity, not a saved tree's keys.
        native_cells = []
        for cp in root["m_Component"]:
            assert cp["component"]["m_FileID"] == 0
            obj = objs[str(cp["component"]["m_PathID"])]
            if obj.type.name != "MonoBehaviour":
                continue
            tree = obj.read_typetree(check_read=True)
            script = objs[str(tree["m_Script"]["m_PathID"])].read_typetree(check_read=True)
            if script["m_ClassName"] == "PlayerColliderCell":
                native_cells.append(tree)
        assert len(native_cells) == 1 and native_cells[0]["prefabName"] == name
        native = native_cells[0]
        archived = [f for f in configs[name] if f["field"] == 1]
        assert len(archived) == len(native["hit_colliders"])
        for i, ptr in enumerate(native["hit_colliders"]):
            assert ptr["m_FileID"] == 0
            obj = objs[str(ptr["m_PathID"])]
            tree = obj.read_typetree(check_read=True)
            fs = wire_fields(archived[i]["data"], archived[i]["value_offset"])
            assert next(f["unsigned_varint"] for f in fs if f["field"] == 1) == {"CapsuleCollider": 0, "SphereCollider": 1}[obj.type.name]
            for label, n in [("m_Radius", 6), ("m_Height", 7)]:
                if label not in tree:
                    continue
                f = next(f for f in fs if f["field"] == n)
                assert struct.pack("<f", tree[label]).hex() == f["raw_hex"]
                spots.append({"name": name, "ordinal": i, "native_class": obj.type.name, "native_path_id": str(obj.path_id),
                              "field": label, "wire_field": n, "wire_offset": f["offset"], "raw_hex": f["raw_hex"]})
        if name == "chain_arrow_base":
            sweep = objs[str(native["sweepVolumeCollider"]["m_PathID"])].read_typetree(check_read=True)
            ids = [p["m_PathID"] for p in native["hit_colliders"]]
            indices = [ids.index(p["m_PathID"]) for p in sweep["frameColliders"]]
            assert indices == [1, 2, 3]
            assert next(f["data"] for f in configs[name] if f["field"] == 5) == b""
            independent_sweep = {"indices": indices, "field5_is_empty": True, "no_timing_inferred": True}
    exact = [k for k in comparison["candidate_field_counts"] if not k.startswith(("rejected.", "candidate."))]
    for key in exact:
        assert not any("different" in k or "absent" in k for k in comparison["candidate_field_counts"][key])
    assert comparison["candidate_field_counts"]["candidate.collider.different_game_object_to_f11"] == {"equal_bits_or_value": 816}
    previous = read(ART / "collider-prefabs/prefab-cells.json")
    union = [c["cell_tree"]["prefabName"] for c in previous + cells]
    assert len(union) == len(set(union)) == len(configs) == 8641
    assert set(union) == set(configs)
    assert coverage["shape_counts"] == {"CapsuleCollider": 25524, "SphereCollider": 472}
    assert coverage["field_counts"]["f5_nonempty_hit_group_match"] == 5
    mb = read(OUT / "bundle-monobehaviours.json")
    counts = Counter((r["script"] or {}).get("m_ClassName", "unresolved_script") for r in mb)
    assert len(mb) == search["projectile_bundle_mono_behaviours"] == 4186
    assert dict(counts) == search["projectile_bundle_class_counts"] and "unresolved_script" not in counts
    assert not search["projectile_exact_consumer_class_hits"]
    assert search["index_paths_checked"] == 549450 and search["hit_names_checked"] == 9272
    assert not search["exact_hit_basename_paths"] and not search["casefold_only_hit_basename_paths"]
    assert not any(search["literal_folder_token_paths"].values())
    assert not search["saved_standard_header_links_matching_target_types"]
    assert len(search["target_type_locators"]) == 9
    raw_files = {}
    for locator in search["target_type_locators"]:
        if locator["source"] not in raw_files:
            raw_files[locator["source"]] = Path(locator["source"]).read_bytes()
        raw = raw_files[locator["source"]]
        assert sha(raw) == locator["source_sha256"]
        segment = raw[locator["object_offset"]:locator["object_offset"] + locator["object_bytes"]]
        assert sha(segment) == locator["object_sha256"]
        assert locator["script"]["m_ClassName"].encode("utf-8") in segment
    report = {"passed": True, "validator_sha256": sha(Path(__file__).read_bytes()), "source_hash_checks": hashes,
              "block_audits_considered": blocks, "schemas_reproduced": schemas, "independent_geometry_spots": spots,
              "independent_prefab_samples": samples, "independent_sweep_counterexample": independent_sweep,
              "exact_secondary_field_candidates_checked": exact, "identity_set_closed": True,
              "whole_selected_bundle_mono_behaviours": len(mb), "type_locator_range_hash_checks": len(search["target_type_locators"]),
              "limits": "Offline data/identity/schema evidence; no runtime consumer, timing, networking, or gameplay verification."}
    (OUT / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "source_hash_checks": len(hashes), "schemas": len(schemas), "geometry_spots": len(spots),
                      "independent_prefabs": len(samples), "type_locators": len(search["target_type_locators"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
