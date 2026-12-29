"""Compare named Unity fields with fixed wire locations; never infer activation time."""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib
import json
import itertools
import math
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/collider-prefabs"
sys.path.insert(0, str(Path(__file__).parent))
from network_probe import wire_fields


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    cells_path = OUT / "prefab-cells.json"
    cells = read(cells_path)
    archive = ROOT / "artifacts/game-research/network/hit_runtime_collider_param_archive.bytes"
    data = archive.read_bytes()
    manifest = next(r for r in read(ROOT / "artifacts/game-research/network/summary.json")["records"] if r["name"] == "hit_runtime_collider_param_archive")
    if sha(data) != manifest["payload_sha256"]:
        raise ValueError("Collider archive changed")
    configs = {}
    for record in wire_fields(data):
        fields = wire_fields(record["data"], record["value_offset"])
        name = next(f["data"].decode("utf-8") for f in fields if f["field"] == 2 and f["wire"] == 2)
        if name in configs:
            raise ValueError("Duplicate archive name")
        configs[name] = {"record_offset": record["offset"], "fields": fields}
    stats = defaultdict(Counter)
    source_values = defaultdict(set)
    differences = defaultdict(list)
    shape_values = Counter()
    rotation_candidates = {"".join(order): {"comparisons": 0, "within_1e_5_components": 0, "multi_axis_comparisons": 0,
                                             "multi_axis_within_1e_5_components": 0, "max_component_error": 0.0}
                           for order in itertools.permutations("xyz")}
    rows = []

    def check(label, native, fields, number, kind, context):
        source_values[label].add(str(native))
        found = [f for f in fields if f["field"] == number]
        if not found:
            stats[label]["absent_native_zero" if native in (0, 0.0, False, "") else "absent_native_nonzero"] += 1
            return
        if len(found) != 1:
            raise ValueError("Duplicate field in fixed candidate position")
        f = found[0]
        if kind == "float":
            if f["wire"] != 5:
                raise ValueError("Expected fixed32 candidate")
            expected = struct.pack("<f", native).hex()
            actual = f["raw_hex"]
            equal = actual == expected
            numeric_equal = struct.unpack("<f", bytes.fromhex(actual))[0] == native
            stats[label]["float_value_equal" if numeric_equal else "float_value_different"] += 1
        elif kind == "text":
            if f["wire"] != 2:
                raise ValueError("Expected bytes candidate")
            expected, actual = native, f["data"].decode("utf-8", "strict")
            equal = expected == actual
        else:
            if f["wire"] != 0:
                raise ValueError("Expected integer candidate")
            expected, actual = int(native), f["unsigned_varint"]
            equal = actual == expected if kind != "low32" else (actual & 0xffffffff) == (expected & 0xffffffff)
        stats[label]["equal_bits_or_value" if equal else "different_bits_or_value"] += 1
        if not equal and len(differences[label]) < 4:
            differences[label].append({**context, "native": expected, "wire": actual, "wire_tag_offset": f["offset"]})

    seen = set()
    for cell in cells:
        config = cell["cell_tree"]
        name = config["prefabName"]
        if name in seen:
            raise ValueError("Duplicate cell prefabName")
        seen.add(name)
        matched = configs.get(name)
        if not matched:
            rows.append({"name": name, "path": cell["path"], "archive_name_match": False})
            continue
        fs = matched["fields"]
        context = {"name": name, "cab": cell["cab"], "cell_path_id": cell["cell_object"]["path_id"]}
        check("outer.bodyPartGroup", config["bodyPartGroup"], fs, 7, "integer", context)
        check("rejected.cell_m_Enabled_to_f10", config["m_Enabled"], fs, 10, "integer", context)
        for source, number in [("bodyBeAttackType", 6), ("JustUseInActivity", 9)]:
            check("rejected.outer." + source + "_to_f" + str(number), config[source], fs, number, "integer", context)
        for agent in cell["agents"]:
            check("outer.EnableForceDumpColliderInfo", agent["tree"]["EnableForceDumpColliderInfo"], fs, 6, "integer", context)
            check("outer.GenProxyHurtID", agent["tree"]["GenProxyHurtID"], fs, 9, "integer", context)
            check("rejected.outer.EnableForceDumpColliderInfo_to_f10", agent["tree"]["EnableForceDumpColliderInfo"], fs, 10, "integer", context)
        override = [f for f in fs if f["field"] == 11 and f["wire"] == 2]
        if len(override) == 1:
            ofs = wire_fields(override[0]["data"], override[0]["value_offset"])
            for source, number in [("customInteractiveCollision", 1), ("interactiveFlag", 2), ("waterVelocityPower", 3),
                                   ("waterRadialPower", 4), ("windVelocityPower", 5), ("windRadialPower", 6)]:
                check("override." + source, config["interactiveCollisionOverride"][source], ofs, number,
                      "integer" if number <= 2 else "float", context)
        archive_colliders = [f for f in fs if f["field"] == 1 and f["wire"] == 2]
        count_equal = len(archive_colliders) == len(cell["hit_colliders"])
        stats["hit_colliders.count"]["equal" if count_equal else "different"] += 1
        row = {"name": name, "path": cell["path"], "archive_name_match": True, "archive_record_offset": matched["record_offset"],
               "prefab_cab": cell["cab"], "cell_path_id": cell["cell_object"]["path_id"],
               "native_count": len(cell["hit_colliders"]), "archive_count": len(archive_colliders), "collider_pairs": []}
        if count_equal:
            for ordinal, (native, wire) in enumerate(zip(cell["hit_colliders"], archive_colliders)):
                t = native["tree"]
                shape = native["object"]["type"]
                fields = wire_fields(wire["data"], wire["value_offset"])
                shape_values[(shape, next(f["unsigned_varint"] for f in fields if f["field"] == 1))] += 1
                cx = {**context, "ordinal": ordinal, "collider_path_id": native["object"]["path_id"]}
                for axis, number in [("x", 2), ("y", 3), ("z", 4)]:
                    check("collider.m_Center." + axis, t["m_Center"][axis], fields, number, "float", cx)
                if "m_Radius" in t:
                    check("collider.m_Radius", t["m_Radius"], fields, 6, "float", cx)
                if "m_Height" in t:
                    check("collider.m_Height", t["m_Height"], fields, 7, "float", cx)
                if "m_Direction" in t:
                    check("collider.m_Direction", t["m_Direction"], fields, 8, "integer", cx)
                check("collider.layer_mask_candidate", 1 << native["game_object_tree"]["m_Layer"], fields, 9, "low32", cx)
                check("collider.game_object_name", native["game_object_tree"]["m_Name"], fields, 10, "text", cx)
                check("rejected.collider.m_Enabled_to_f11", t["m_Enabled"], fields, 11, "integer", cx)
                check("rejected.collider.m_LXColliderID_to_f11", t["m_LXColliderID"], fields, 11, "integer", cx)
                check("candidate.collider.inactive_game_object_to_f11", not native["game_object_tree"]["m_IsActive"], fields, 11, "integer", cx)
                check("candidate.collider.different_game_object_to_f11", native["game_object"]["path_id"] != cell["root_object"]["path_id"], fields, 11, "integer", cx)
                for source, number in [("m_Size", 5), ("m_Rotation", 12)]:
                    if source in t:
                        nested = [f for f in fields if f["field"] == number and f["wire"] == 2]
                        if len(nested) != 1:
                            raise ValueError("Vector candidate absent/ambiguous")
                        inner = wire_fields(nested[0]["data"], nested[0]["value_offset"])
                        for n, axis in enumerate(("x", "y", "z"), 1):
                            check(("rejected." if source == "m_Rotation" else "") + "collider." + source + "." + axis, t[source][axis], inner, n, "float", cx)
                position = next(f for f in fields if f["field"] == 13 and f["wire"] == 2)
                pfs = wire_fields(position["data"], position["value_offset"])
                for number, axis in enumerate("xyz", 1):
                    value = native["transform_tree"]["m_LocalPosition"][axis]
                    check("rejected.local_position_to_f13." + axis, value, pfs, number, "float", cx)
                position12 = next(f for f in fields if f["field"] == 12 and f["wire"] == 2)
                pos12fields = wire_fields(position12["data"], position12["value_offset"])
                for number, axis in enumerate("xyz", 1):
                    check("transform.m_LocalPosition." + axis, native["transform_tree"]["m_LocalPosition"][axis], pos12fields, number, "float", cx)
                rotation = next(f for f in fields if f["field"] == 13 and f["wire"] == 2)
                rfs = wire_fields(rotation["data"], rotation["value_offset"])
                euler = [struct.unpack("<f", bytes.fromhex(next(f["raw_hex"] for f in rfs if f["field"] == n)))[0] for n in (1, 2, 3)]
                native_q = [native["transform_tree"]["m_LocalRotation"][axis] for axis in "xyzw"]
                length = math.sqrt(sum(x*x for x in native_q))
                if length == 0:
                    raise ValueError("Zero-length source quaternion")
                native_q = [v/length for v in native_q]
                axes = {}
                for axis, angle in zip("xyz", euler):
                    angle = math.radians(angle) * 0.5
                    q = [0.0, 0.0, 0.0, math.cos(angle)]
                    q["xyz".index(axis)] = math.sin(angle)
                    axes[axis] = q

                def multiply(a, b):
                    x,y,z,w = a; X,Y,Z,W = b
                    return [w*X+x*W+y*Z-z*Y, w*Y-x*Z+y*W+z*X, w*Z+x*Y-y*X+z*W, w*W-x*X-y*Y-z*Z]

                multi = sum(abs(math.sin(math.radians(a)*0.5)) > 1e-5 for a in euler) >= 2
                for order, counts in rotation_candidates.items():
                    q = [0.0, 0.0, 0.0, 1.0]
                    for axis in order:
                        q = multiply(q, axes[axis])
                    sign = 1 if sum(a*b for a,b in zip(q,native_q)) >= 0 else -1
                    error = max(abs(a-sign*b) for a,b in zip(q,native_q))
                    counts["comparisons"] += 1
                    counts["within_1e_5_components"] += error <= 1e-5
                    counts["multi_axis_comparisons"] += multi
                    counts["multi_axis_within_1e_5_components"] += multi and error <= 1e-5
                    counts["max_component_error"] = max(counts["max_component_error"], error)
                row["collider_pairs"].append({"ordinal": ordinal, "type": shape, "collider_path_id": native["object"]["path_id"],
                                               "native_cab_offset": native["object"]["cab_offset"], "archive_value_offset": wire["value_offset"],
                                               "archive_bytes": len(wire["data"]), "archive_sha256": sha(wire["data"])})
        rows.append(row)
    result = {"probe_sha256": sha(Path(__file__).read_bytes()), "source_prefabs_sha256": sha(cells_path.read_bytes()),
              "archive_sha256": sha(data), "native_cells": len(cells), "archive_configs": len(configs),
              "name_matches": sum(r["archive_name_match"] for r in rows), "rows": rows,
              "candidate_field_counts": {k: dict(v) for k, v in stats.items()}, "difference_examples": dict(differences),
              "native_value_cardinality": {k: len(v) for k, v in source_values.items()},
              "field13_degree_euler_to_local_quaternion_candidates": rotation_candidates,
              "shape_field1_cross_counts": [{"native_class": a, "wire_value": b, "count": n} for (a, b), n in shape_values.items()],
              "limits": ["Field-number/source-field equality is data evidence; no recovered Reader or consumer", "Transforms and runtime activation are not inferred from local collider values"]}
    (OUT / "comparisons.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("rows", "difference_examples")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
