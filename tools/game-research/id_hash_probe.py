"""Test bounded fixed-parameter hashes and invert shared-seed hypotheses.

Negative results reject only the explicitly tested input representation and
algorithm. They do not prove IDs random, encrypted or generated on a server.
"""
from collections import Counter
from pathlib import Path
import hashlib
import importlib.metadata
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/id-hash"
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "python"))
import xxhash
import cityhash
import mmh3
from hash_seed_models import MASK, fnv64, murmur64a, infer_fnv_seed, infer_murmur64a_seed, infer_xxh64_short_seed


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def data_for(name, encoding, terminated=False):
    return (name + ("\0" if terminated else "")).encode(encoding)


def inverse_cases():
    result = []
    for encoding in ("utf-8", "utf-16-le"):
        for terminated in (False, True):
            for label, inverse in [("fnv1a", lambda b, y: infer_fnv_seed(b, y, True)), ("fnv1", lambda b, y: infer_fnv_seed(b, y, False)),
                                   ("murmur64a", infer_murmur64a_seed), ("xxh64-short", infer_xxh64_short_seed)]:
                result.append(({"algorithm": label, "encoding": encoding, "nul_terminated": terminated, "byte_length_max_exclusive": 32 if label == "xxh64-short" else None}, inverse))
    return result


def fixed_candidates():
    result = []
    seeds = (0, 1, 1337, 0xc70f6907, 0xc58f1a7b, 0xdeadbeef, 0x9747b28c)
    for enc in ("utf-8", "utf-16-le"):
        for algorithm in ("md5", "sha1", "sha256", "sha512", "blake2b", "blake2s"):
            for part in ("first8", "last8"):
                for order in ("little", "big"):
                    def digest(name, enc=enc, a=algorithm, p=part, o=order):
                        raw = hashlib.new(a, name.encode(enc)).digest()
                        return int.from_bytes(raw[:8] if p == "first8" else raw[-8:], o)
                    result.append(({"algorithm": algorithm, "encoding": enc, "digest_part": part, "byte_order": order}, digest))
        for algorithm, xor_first in [("fnv1a", True), ("fnv1", False)]:
            for seed in (14695981039346656037, 0):
                result.append(({"algorithm": algorithm, "encoding": enc, "seed": str(seed)}, lambda n, e=enc, s=seed, x=xor_first: fnv64(n.encode(e), s, x)))
        for seed in seeds:
            for algorithm, fun in [("xxh64", xxhash.xxh64_intdigest), ("xxh3-64", xxhash.xxh3_64_intdigest), ("murmur64a", murmur64a)]:
                result.append(({"algorithm": algorithm, "encoding": enc, "seed": str(seed)}, lambda n, e=enc, s=seed, f=fun: f(n.encode(e), s)))
        for seed in (0, 1, 1337):
            for part in ("low64", "high64", "xor64"):
                def xx128(name, e=enc, s=seed, p=part):
                    h = xxhash.xxh3_128_intdigest(name.encode(e), s)
                    return h & MASK if p == "low64" else h >> 64 if p == "high64" else (h & MASK) ^ (h >> 64)
                result.append(({"algorithm": "xxh3-128", "encoding": enc, "seed": str(seed), "part": part}, xx128))
        for algorithm, fun, part in [("CityHash64", cityhash.CityHash64, "whole"), ("CityHash128", cityhash.CityHash128, "low64"), ("CityHash128", cityhash.CityHash128, "high64")]:
            result.append(({"algorithm": algorithm, "encoding": enc, "part": part}, lambda n, e=enc, f=fun, p=part: (f(n.encode(e)) >> 64) if p == "high64" else f(n.encode(e)) & MASK))
        for seed in (0, 1, 1337, 0x9747b28c):
            for x64 in (True, False):
                for half in (0, 1):
                    result.append(({"algorithm": "Murmur3", "encoding": enc, "seed": str(seed), "x64": x64, "half": half},
                                   lambda n, e=enc, s=seed, x=x64, h=half: mmh3.hash128(n.encode(e), s, x) >> (64 * h) & MASK))
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    path = ROOT / "artifacts/game-research/animation-names/motions.json"
    rows = read(path)
    old_validation = read(path.with_name("validation.json"))
    if not old_validation["passed"] or sha(path.read_bytes()) != old_validation["outputs_sha256"][path.name]:
        raise ValueError("Validated source pairs changed")
    sample_ordinals = list(range(0, len(rows), len(rows) // 128))[:128]
    sample = [rows[i] for i in sample_ordinals]
    screenings = []
    for params, fun in fixed_candidates():
        matches = [sample_ordinals[i] for i, r in enumerate(sample) if fun(r["name"]) == int(r["id"])]
        screenings.append({"parameters": params, "sample_records": len(sample), "matching_ordinals": matches, "matching_count": len(matches)})
    save("fixed-candidate-screenings.json", screenings)
    inversions = []
    for params, inverse in inverse_cases():
        seeds = Counter()
        examples = []
        first_seed = None
        eligible = 0
        for i, row in enumerate(rows):
            data = data_for(row["name"], params["encoding"], params["nul_terminated"])
            if params["byte_length_max_exclusive"] is not None and len(data) >= params["byte_length_max_exclusive"]:
                continue
            seed = inverse(data, int(row["id"]))
            seeds[seed] += 1
            eligible += 1
            if first_seed is None:
                first_seed = seed
            if not examples or seed != first_seed and len(examples) < 3:
                examples.append({"ordinal": i, "name": row["name"], "id": row["id"], "payload_value_offset": row["value_offset"],
                                 "record_sha256": row["record_sha256"], "input_hex": data.hex(), "inferred_seed": str(seed)})
        inversions.append({"parameters": params, "eligible_records": eligible, "distinct_inferred_seeds": len(seeds),
                           "shared_fixed_seed_fits": len(seeds) == 1, "largest_seed_bucket": seeds.most_common(1)[0][1] if seeds else 0,
                           "first_seed": str(first_seed) if first_seed is not None else None, "first_seed_match_count": seeds[first_seed] if first_seed is not None else 0,
                           "counterexamples": examples})
    save("seed-inferences.json", inversions)
    libraries = []
    import xxhash._xxhash
    for name, module in [("xxhash", xxhash._xxhash), ("cityhash", cityhash), ("mmh3", mmh3)]:
        library = Path(module.__file__)
        libraries.append({"distribution": name, "version": importlib.metadata.version(name), "binary": str(library.relative_to(ROOT)), "sha256": sha(library.read_bytes())})
    summary = {"probe_sha256": sha(Path(__file__).read_bytes()), "model_sha256": sha(Path(__file__).with_name("hash_seed_models.py").read_bytes()),
               "source_pairs": {"path": str(path.relative_to(ROOT)), "sha256": sha(path.read_bytes()), "records": len(rows)},
               "original_payload": read(path.with_name("summary.json"))["source"], "libraries": libraries,
               "xxhash_underlying_version": xxhash.XXHASH_VERSION, "sample_ordinals": sample_ordinals,
               "fixed_candidate_count": len(screenings), "fixed_positive_candidates": sum(bool(r["matching_count"]) for r in screenings),
               "inverse_cases": len(inversions), "cases_with_at_least_two_seed_values": sum(r["distinct_inferred_seeds"] > 1 for r in inversions),
               "shared_seed_fitting_cases": sum(r["shared_fixed_seed_fits"] for r in inversions),
               "limits": ["Negative only for exact tested algorithms/encoding/termination/digest views; no arbitrary input transformations or all algorithms claim.",
                          "XXH64 inverse covers only encoded byte lengths <32; other cases cover all saved names.",
                          "Model inverses and candidate code are project research tools, never game disassembly or native APIs.",
                          "The 64-bit game ID function, its input construction and native consumer remain unknown."]}
    save("summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("fixed_candidate_count", "fixed_positive_candidates", "inverse_cases", "cases_with_at_least_two_seed_values", "shared_seed_fitting_cases")}))


if __name__ == "__main__":
    main()
