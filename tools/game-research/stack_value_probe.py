"""Guarded file-byte projections from the Phase16 frontier; never execute DLLs."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT, PRIOR, CORE = ART / "core-stack", ART / "core-context", ART / "core-static"
TOOLS = Path(__file__).parent
sys.path.insert(0, str(TOOLS))
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from stack_value_model import recognize_value, frame_guard, fold_value, symbolic_add64
from context_transport_model import recognize_transport
from entry_dispatch_model import first_context_transfer


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-steps", type=int, default=128)
    args = ap.parse_args()
    if not 1 <= args.max_steps <= 1024:
        raise ValueError("Static projection budget outside allowed range")
    (OUT / "handlers").mkdir(parents=True, exist_ok=True)
    validation = read(PRIOR / "validation.json")
    for name, expected in validation["outputs_sha256"].items():
        if sha(ROOT / name) != expected:
            raise ValueError("Prior validated evidence changed: " + name)
    prior = read(PRIOR / "summary.json")
    for f in prior["helper_hashes"] + prior["dependencies"]:
        if sha(ROOT / f["path"]) != f["sha256"]:
            raise ValueError("Prior source/helper changed")
    source = Path(prior["source"]["path"])
    if sha(source) != prior["source"]["sha256"]:
        raise ValueError("Original DLL changed")
    data = source.read_bytes()
    layout = read(CORE / "GameAssembly.dll.json")["layout"]
    state = read(PRIOR / "frontier.json")["state"]
    frames = {r["offset"]: {"symbol": r["value_symbol"], "source": "phase16_frame", "saved_stack_offset": r["saved_stack_offset"]} for r in read(PRIOR / "frame-writes.json")}
    values = {r["saved_stack_offset"]: {"symbol": r["symbol"], "source": "phase16_saved_stack", **({"value_u64_hex": r["value_u64_hex"]} if "value_u64_hex" in r else {})} for r in read(PRIOR / "saved-stack-sources.json")}
    initial = deepcopy({"state": state, "scratch": frames, "saved_stack": values})
    steps, handlers, seen = [], {}, set()
    for step in range(args.max_steps):
        identity = tuple(state.values())
        if identity in seen:
            frontier = {"reason": "repeated_projected_state", "state": state}
            break
        seen.add(identity)
        target = int(state["handler_rva"], 16)
        if target not in handlers:
            graph = candidate_graph(data, layout, [target], {}, 48, 3072)
            attempts = {k: recognize_value(graph, k) for k in ("constant_qword_push_v1", "frame_qword_push_v1", "stack_add64_flags_v1", "saved_cursor_push_v1", "stack_indirect_qword_store_v1")}
            attempts["context_qword_transport_v1"] = recognize_transport(graph)
            supported = [p for p in attempts.values() if p["supported"]]
            if len(supported) > 1:
                raise ValueError("Ambiguous reviewed recipe")
            report = {"source": prior["source"], "root_rva": hex(target), "graph": graph, "recognition": supported[0] if supported else None, "attempts": attempts}
            path = OUT / "handlers" / f"rva-{target:x}.json"
            save(path, report)
            handlers[target] = path, report
        path, report = handlers[target]
        proof = report["recognition"]
        if not proof:
            frontier = {"reason": "no_reviewed_recipe", "state": state, "handler_file": str(path.relative_to(ROOT)), "attempts": report["attempts"]}
            break
        kind, cursor, key = proof["recipe"], int(state["source_rva"], 16), int(state["rolling_key_hex"], 16)
        width = 8 if kind == "constant_qword_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1") else 0
        reads = []
        for rva, size in (([(cursor - width, width)] if width else []) + [(cursor - width - 4, 4)]):
            mapping = map_rva(layout, rva, size)
            if not mapping["file_backed"]:
                raise ValueError("Next encoded bytes lack file backing")
            raw = data[mapping["file_offset"]:mapping["file_offset"] + size]
            reads.append({"rva": hex(rva), "file_offset": hex(mapping["file_offset"]), "bytes": size, "raw_hex": raw.hex()})
        word = int.from_bytes(bytes.fromhex(reads[-1]["raw_hex"]), "little")
        encoded = int.from_bytes(bytes.fromhex(reads[0]["raw_hex"]), "little") if width else None
        if kind == "stack_indirect_qword_store_v1":
            offset = state["saved_stack_offset"]
            address, value = values.get(offset), values.get(offset + 8)
            if not address or address.get("base") != "saved_stack_base" or value is None:
                frontier = {"reason": "indirect_store_address_or_value_unproven", "state": state, "address": address}
                break
            destination = address["offset_bytes"]
            if destination % 8 or not frame_guard(min(offset, destination))["proved_taken"]:
                frontier = {"reason": "indirect_store_alignment_or_separation_unproven", "state": state, "address": address}
                break
            new_offset, condition = offset + 16, None
            result = fold_value(kind, key, None, word, target)
            effect = {"address_domain": "saved_stack_base", "offset_bytes": destination, "bytes": 8, "value": value, "overwritten": values.get(destination),
                      "address_proof": {"expression": address, "mode": "64bit flat SS; source prefix36 preserved", "no_host_memory_access": True}}
            values[destination] = value
            effects = [effect]
        elif kind == "stack_add64_flags_v1":
            new_offset = state["saved_stack_offset"]
            condition = None
            if not frame_guard(new_offset)["proved_taken"]:
                frontier = {"reason": "stack_scratch_separation_unproven", "state": state}
                break
            left, right = values.get(new_offset), values.get(new_offset + 8)
            if left is None or right is None:
                frontier = {"reason": "stack_add_operand_unproven", "state": state}
                break
            result = fold_value(kind, key, None, word, target)
            value, flags = symbolic_add64(left, right, step)
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset + 8, "bytes": 8, "value": value, "overwritten": right},
                       {"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 8, "value": flags, "overwritten": left}]
            values[new_offset + 8], values[new_offset] = value, flags
        elif kind != "context_qword_transport_v1":
            new_offset = state["saved_stack_offset"] - 8
            condition = frame_guard(new_offset)
            if not condition["proved_taken"]:
                frontier = {"reason": "conditional_guard_unproven", "state": state, "handler_file": str(path.relative_to(ROOT)), "guard": condition}
                break
            result = fold_value(kind, key, encoded, word, target)
            if kind == "constant_qword_push_v1":
                value = {"symbol": result["decoded_value_hex"], "value_u64_hex": result["decoded_value_hex"], "source": "decoded_file_qword"}
            elif kind == "saved_cursor_push_v1":
                value = {"symbol": f"saved_stack_base+0x{state['saved_stack_offset']:x}", "source": "symbolic_stack_address", "base": "saved_stack_base", "offset_bytes": state["saved_stack_offset"]}
            else:
                offset = result["frame_offset_bytes"]
                if offset not in frames:
                    frontier = {"reason": "frame_source_not_proven", "state": state, "handler_file": str(path.relative_to(ROOT)), "frame_offset": offset}
                    break
                value = {**frames[offset], "source": "scratch_qword_copy", "frame_offset": offset}
            effect = {"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 8, "value": value, "overwritten": values.get(new_offset)}
            values[new_offset] = value
            effects = [effect]
        else:
            result = first_context_transfer({"rolling_key_hex": hex(key), "target_rva": hex(target)}, encoded, word)
            new_offset = state["saved_stack_offset"] + 8
            value = values.get(state["saved_stack_offset"])
            if value is None:
                frontier = {"reason": "saved_stack_source_not_proven", "state": state}
                break
            offset = result["context_frame_offset"]
            result["stored_symbol"] = value["symbol"]
            effect = {"address_domain": "scratch_base", "offset_bytes": offset, "bytes": 8, "value": value, "overwritten": frames.get(offset)}
            for old_offset in list(frames):
                if old_offset < offset + 8 and offset < old_offset + 8:
                    frames.pop(old_offset)
            frames[offset] = value
            result = {**result, "next_target_rva": result["target_rva"]}
            condition = None
            effects = [effect]
        next_state = {"handler_rva": result["next_target_rva"], "source_rva": hex(cursor - width - 4), "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": new_offset}
        steps.append({"step": step, "recipe": kind, "input_state": state, "handler_file": str(path.relative_to(ROOT)), "handler_sha256": sha(path),
                      "source_reads": reads, "result": result, "conditional_proof": condition, "abstract_stores": effects, "output_state": next_state})
        state = next_state
    else:
        frontier = {"reason": "projection_step_bound", "state": state}
    save(OUT / "initial-state.json", initial)
    save(OUT / "steps.json", steps)
    save(OUT / "final-memory.json", {"scratch": frames, "saved_stack": values})
    save(OUT / "frontier.json", frontier)
    unique = {(i["rva"], i["bytes"]) for _, h in handlers.values() for b in h["graph"]["blocks"] for i in b["instructions"]}
    helper_names = ("stack_value_model.py", "context_transport_model.py", "entry_dispatch_model.py", "core_static_probe.py", "pe_byte_map.py")
    summary = {"source": prior["source"], "probe_sha256": sha(Path(__file__)),
               "architecture_reference": {"url": "https://cdrdv2-public.intel.com/671436/253665-sdm-vol-1.pdf", "document": "Intel SDM Volume1 253665-078US December2022", "section": "3.4.2.1 Segment Registers in 64-Bit Mode", "scope": "Ordinary 64-bit flat addressing; no special address-masking mode assumed; prefix36 preserved in original bytes. This edition is a fixed reference, not a claim to be latest."},
               "helper_hashes": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in helper_names],
               "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in (PRIOR / "validation.json", PRIOR / "summary.json", PRIOR / "frontier.json", PRIOR / "frame-writes.json", PRIOR / "saved-stack-sources.json", CORE / "GameAssembly.dll.json", CORE / "dispatch-reconstruction.json")],
               "new_projected_steps": len(steps), "recipe_counts": dict(Counter(s["recipe"] for s in steps)),
               "different_handler_roots": len(handlers), "supported_handler_roots": sum(bool(h["recognition"]) for _, h in handlers.values()),
               "different_native_instruction_addresses": len(unique), "branch_proofs": sum(bool(s["conditional_proof"]) for s in steps),
               "max_steps": args.max_steps, "frontier": frontier,
               "limits": ["Only reviewed static recipe projections and file-byte folding; no native instruction/DLL execution or emulation.",
                          "Branch proof assumes valid ordinary stack addresses without 64-bit wrap and unchanged aligned scratch base; all16residues checked.",
                          "Unknown snapshots remain symbols; abstract stores do not access host memory.",
                          "No full VM, metadata Reader, gameplay method, combat window, runtime reachability or performance claim."]}
    save(OUT / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("new_projected_steps", "recipe_counts", "different_handler_roots", "different_native_instruction_addresses", "branch_proofs", "frontier")}))


if __name__ == "__main__":
    main()
