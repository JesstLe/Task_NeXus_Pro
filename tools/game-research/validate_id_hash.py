"""Check shared-seed exclusions with original pairs and independent forwards."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/id-hash"
sys.path.insert(0, str(Path(__file__).parent))
from network_probe import wire_fields
from id_hash_probe import inverse_cases, fixed_candidates, data_for
from hash_seed_models import MASK, fnv64, murmur64a, infer_fnv_seed, infer_murmur64a_seed, infer_xxh64_short_seed, undo_xor_right
import xxhash


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def native_hash(executable, algorithm, inputs):
    data = b"".join(struct.pack("<QI", seed, len(raw)) + raw for seed, raw in inputs)
    run = subprocess.run([str(executable), algorithm], input=data, capture_output=True, check=True)
    assert len(run.stdout) == 8 * len(inputs)
    return [x[0] for x in struct.iter_unpack("<Q", run.stdout)]


def check_safe(value):
    if isinstance(value, dict):
        for v in value.values():
            check_safe(v)
    elif isinstance(value, list):
        for v in value:
            check_safe(v)
    elif isinstance(value, int):
        assert abs(value) <= 2 ** 53 - 1


def main():
    s = read(OUT / "summary.json")
    assert s["probe_sha256"] == sha(Path(__file__).with_name("id_hash_probe.py").read_bytes())
    assert s["model_sha256"] == sha(Path(__file__).with_name("hash_seed_models.py").read_bytes())
    pairs_path = ROOT / s["source_pairs"]["path"]
    assert sha(pairs_path.read_bytes()) == s["source_pairs"]["sha256"]
    rows = read(pairs_path)
    source = s["original_payload"]
    payload = (ROOT / source["path"]).read_bytes()
    assert sha(payload) == source["sha256"]
    cab_meta = read(ROOT / "artifacts/game-research/network/summary.json")
    cab = Path(cab_meta["cab"])
    assert sha(cab.read_bytes()) == cab_meta["cab_sha256"]
    with cab.open("rb") as stream:
        stream.seek(int(source["manifest"]["payload_cab_offset"], 16))
        assert stream.read(len(payload)) == payload
    actual = [r for r in wire_fields(payload) if r["field"] == 1]
    for saved, raw in zip(rows, actual, strict=True):
        fs = wire_fields(raw["data"], raw["value_offset"])
        assert saved["value_offset"] == raw["value_offset"] and saved["record_sha256"] == sha(raw["data"])
        assert str(fs[0]["unsigned_varint"]) == saved["id"] and fs[1]["data"].decode("utf-8") == saved["name"]
    for dep in s["libraries"]:
        assert sha((ROOT / dep["binary"]).read_bytes()) == dep["sha256"]
    rustc = shutil.which("rustc")
    if not rustc:
        raise ValueError("Rust compiler required for independent fixed-width forward checks")
    reference = Path(__file__).with_name("hash_reference.rs")
    executable = OUT / "hash-reference.exe"
    subprocess.run([rustc, "--edition=2021", "-O", str(reference), "-o", str(executable)], cwd=ROOT, capture_output=True, check=True)
    synthetic_inputs = []
    for seed in (0, 1, MASK, 1 << 63, 0x123456789abcdef0):
        for length in (0, 1, 2, 3, 4, 7, 8, 9, 15, 16, 17, 23, 24, 25, 31, 32, 33, 63, 64, 65, 127, 128):
            synthetic_inputs.append((seed, bytes((i * 37 + 11) % 256 for i in range(length))))
        synthetic_inputs += [(seed, "攻击闪避\0".encode("utf-8")), (seed, "攻击闪避\0".encode("utf-16-le"))]
    for algorithm in ("fnv1a", "fnv1", "murmur64a"):
        output = native_hash(executable, algorithm, synthetic_inputs)
        for (seed, raw), result in zip(synthetic_inputs, output, strict=True):
            if algorithm == "murmur64a":
                assert murmur64a(raw, seed) == result and infer_murmur64a_seed(raw, result) == seed
            else:
                xor_first = algorithm == "fnv1a"
                assert fnv64(raw, seed, xor_first) == result and infer_fnv_seed(raw, result, xor_first) == seed
    xx_synthetic = 0
    for seed, raw in synthetic_inputs:
        if len(raw) < 32:
            assert infer_xxh64_short_seed(raw, xxhash.xxh64_intdigest(raw, seed)) == seed
            xx_synthetic += 1
        else:
            try:
                infer_xxh64_short_seed(raw, 0)
            except ValueError:
                pass
            else:
                raise AssertionError("XXH64 inverse accepted unsupported length")
    xor_checks = 0
    for shift in (1, 7, 13, 29, 32, 33, 47, 63):
        for value in (0, 1, MASK, 1 << 63, 0x123456789abcdef0):
            assert undo_xor_right(value ^ (value >> shift), shift) == value
            xor_checks += 1
    inverse_results = read(OUT / "seed-inferences.json")
    case_checks = []
    for saved, (params, inverse) in zip(inverse_results, inverse_cases(), strict=True):
        assert saved["parameters"] == params
        seeds = Counter()
        inputs, expected_ids = [], []
        for row in rows:
            raw = data_for(row["name"], params["encoding"], params["nul_terminated"])
            if params["byte_length_max_exclusive"] is not None and len(raw) >= params["byte_length_max_exclusive"]:
                continue
            inferred = inverse(raw, int(row["id"]))
            seeds[inferred] += 1
            inputs.append((inferred, raw))
            expected_ids.append(int(row["id"]))
        if params["algorithm"] == "xxh64-short":
            forwarded = [xxhash.xxh64_intdigest(raw, seed) for seed, raw in inputs]
        else:
            forwarded = native_hash(executable, params["algorithm"], inputs)
        assert forwarded == expected_ids
        assert len(seeds) == saved["distinct_inferred_seeds"] > 1
        assert len(inputs) == saved["eligible_records"] and seeds.most_common(1)[0][1] == saved["largest_seed_bucket"]
        assert not saved["shared_fixed_seed_fits"]
        assert seeds[int(saved["first_seed"])] == saved["first_seed_match_count"]
        assert len({r["inferred_seed"] for r in saved["counterexamples"]}) >= 2
        for e in saved["counterexamples"]:
            r = rows[e["ordinal"]]
            raw = data_for(r["name"], params["encoding"], params["nul_terminated"])
            assert e["name"] == r["name"] and e["id"] == r["id"] and e["record_sha256"] == r["record_sha256"]
            assert e["payload_value_offset"] == r["value_offset"] and e["input_hex"] == raw.hex()
            assert str(inverse(raw, int(r["id"]))) == e["inferred_seed"]
        case_checks.append({"parameters": params, "eligible_records": len(inputs), "distinct_seed_values": len(seeds), "independent_forward_roundtrips": len(forwarded)})
    samples = [rows[i] for i in s["sample_ordinals"]]
    fixed = read(OUT / "fixed-candidate-screenings.json")
    for saved, (params, fun) in zip(fixed, fixed_candidates(), strict=True):
        assert saved["parameters"] == params and saved["sample_records"] == len(samples) == 128
        matched = [s["sample_ordinals"][i] for i, row in enumerate(samples) if fun(row["name"]) == int(row["id"])]
        assert matched == saved["matching_ordinals"] and len(matched) == saved["matching_count"] == 0
    for path in OUT.glob("*.json"):
        check_safe(read(path))
    report = {"passed": True, "validator_sha256": sha(Path(__file__).read_bytes()), "source_pair_record_checks": len(rows), "original_cab_slice_equal": True,
              "rust_compiler": subprocess.run([rustc, "--version"], capture_output=True, text=True, check=True).stdout.strip(),
              "rust_source_sha256": sha(reference.read_bytes()), "rust_helper_sha256": sha(executable.read_bytes()),
              "cross_language_synthetic_forward_and_inverse_checks": len(synthetic_inputs) * 3, "xxh64_library_synthetic_checks": xx_synthetic,
              "xor_inverse_checks": xor_checks, "full_inverse_cases": case_checks, "fixed_candidate_screenings": len(fixed),
              "safe_json_integers": True,
              "outputs_sha256": {p.name: sha(p.read_bytes()) for p in OUT.glob("*.json") if p.name != "validation.json"},
              "limits": "Mathematical and cross-implementation checks validate only explicit candidate exclusions, not the actual game hash or native method."}
    (OUT / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "source_pairs": len(rows), "cases": len(case_checks), "independent_real_pair_forward_checks": sum(x["eligible_records"] for x in case_checks), "synthetic_checks": len(synthetic_inputs) * 3 + xx_synthetic + xor_checks, "fixed_candidates": len(fixed)}))


if __name__ == "__main__":
    main()
