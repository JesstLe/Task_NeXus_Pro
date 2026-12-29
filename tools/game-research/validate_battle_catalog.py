"""One grouped check of extended DDBL boundaries, real clip values and join offsets."""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/battle-catalog"
sys.path.insert(0, str(Path(__file__).parent))
from battle_catalog_probe import parse_indexed
from analyze_battle_catalog import parse_generated


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    results = []
    decoded = {}
    extraction = read(OUT / "summary.json")
    for target in extraction["targets"]:
        name = target["name"]
        data = (OUT / "decoded" / (name + ".ddbl")).read_bytes()
        assert sha(data) == target["decoded_sha256"]
        parsed = parse_indexed(data, name)
        assert parsed["total_rows"] == target["total_rows"] and parsed["exact_file_consumption"]
        decoded[name] = (data, parsed)
        results.append({"name": "baseline_" + name, "passed": True, "rows": parsed["total_rows"]})

    # Compatibility uses the five older, independently fixed inputs. Different
    # key-parser candidates must preserve every row boundary and row hash.
    older = read(ROOT / "artifacts/game-research/xls-format/format-summary.json")
    for target in older["targets"]:
        name = target["name"]
        data = (ROOT / "artifacts/game-research/xls-format/decoded" / (name + ".ddbl")).read_bytes()
        assert sha(data) == target["decoded_sha256"]
        actual = parse_indexed(data, name)
        original = read(ROOT / "artifacts/game-research/xls-format" / (name + "-index.json"))
        assert [(t["name"], [(r["offset"], r["bytes"], r["sha256"]) for r in t["rows"]]) for t in actual["tables"]] == [(t["name"], [(r["offset"], r["bytes"], r["sha256"]) for r in t["rows"]]) for t in original["tables"]]
        results.append({"name": "compatibility_" + name, "passed": True, "rows": actual["total_rows"]})

    def reject(name, operation):
        try:
            operation()
        except (ValueError, UnicodeDecodeError):
            results.append({"name": name, "expected": "reject", "passed": True})
        else:
            raise AssertionError("Corrupted input accepted: " + name)

    for name in ("BattlefieldAction", "AutoAnimationClip", "AutoAnimatorStates"):
        data, index = decoded[name]
        reject("truncated_" + name, lambda: parse_indexed(data[:-1], name))
        reject("trailing_byte_" + name, lambda: parse_indexed(data + b"\0", name))
        row = index["tables"][0]["rows"][0]
        altered = bytearray(data)
        altered[row["offset"]] ^= 1
        reject("index_payload_key_mismatch_" + name, lambda: parse_indexed(bytes(altered), name))

    for name, table in [("AutoAnimationClip", "AutoAnimationClip_AnimClipInfo"),
                        ("AutoAnimatorStates", "AutoAnimatorStates_MaxStateMachineConf"),
                        ("AutoAnimTrackAnalysis", "AutoAnimTrackAnalysis_AttackAnimInfo")]:
        data, index = decoded[name]
        selected = next(t for t in index["tables"] if t["name"] == table)["rows"][0]
        raw = data[selected["offset"]:selected["offset"] + selected["bytes"]]
        reject("record_truncated_" + table, lambda: parse_generated(raw[:-1], table))
        reject("record_trailing_byte_" + table, lambda: parse_generated(raw + b"\0", table))

    # Independent strict Unity type-tree read: selected clip word0 is exactly
    # m_StopTime for these three objects. This establishes no gameplay window.
    sys.path.insert(0, str(ROOT / "tools/game-research/python"))
    import UnityPy
    folder = ROOT / "artifacts/game-research/combat/024c31a42ea70a3f"
    audit = read(folder / "block-audit.json")
    node = next(n for n in audit["nodes"] if n["name"] == "CAB-941288add7ce8a5772a70ca8e701ed6b")
    cab = folder / node["name"]
    assert sha(cab.read_bytes()) == node["sha256"]
    env = UnityPy.load(str(cab))
    picks = read(OUT / "selected-generated-records.json")["clip_samples"]
    previous = read(ROOT / "artifacts/game-research/combat/animation-samples.json")
    objects = {str(obj.path_id): obj for obj in env.objects}
    clip_checks = []
    for sample in picks:
        identity = next(p for p in previous if p["name"] == sample["name_text"])
        obj = objects[str(identity["path_id"])]
        tree = obj.read_typetree(check_read=True)
        bits = struct.pack("<f", tree["m_MuscleClip"]["m_StopTime"])
        expected = struct.pack("<I", sample["ddbl"]["fields"]["words0_8"][0])
        assert tree["m_Name"] == sample["name_text"] and bits == expected
        clip_checks.append({"name": tree["m_Name"], "path_id": str(obj.path_id), "cab_offset": obj.byte_start,
                            "object_sha256": sha(obj.get_raw_data()), "m_StopTime": tree["m_MuscleClip"]["m_StopTime"],
                            "raw_float32_hex": bits.hex(), "ddbl_row_offset": sample["ddbl"]["offset"],
                            "ddbl_word0_offset": sample["ddbl"]["offset"] + 8, "passed": True})
    assert len(clip_checks) == 3
    result = {"passed": True, "python_executable": sys.executable, "python": sys.version,
              "script_sha256": sha(Path(__file__).read_bytes()), "cases": results, "case_count": len(results),
              "clip_cab": str(cab.relative_to(ROOT)), "clip_cab_sha256": node["sha256"], "clip_checks": clip_checks,
              "limits": ["Three clip word0/m_StopTime equalities do not label every table column", "No DLL/game execution; no runtime timing validation"]}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "cases": len(results), "real_clip_checks": len(clip_checks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
