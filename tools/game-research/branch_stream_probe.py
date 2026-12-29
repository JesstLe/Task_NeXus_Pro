"""Continue both X classes and all frame residues from frozen Phase20 cases."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-branches"
PRIOR = ROOT / "artifacts/game-research/core-geometry"
sys.path.insert(0, str(TOOLS))
import geometry_probe as geo
from geometry_memory import frame_condition, copy_forward_256
from branch_constraints import constraints, narrow_memory, narrow_value, preferred_from_loaded
from source_switch_model import switch_dispatch
from layout_switch_model import recognize_layout_switch, layout_dispatch


def recognize_all(graph):
    return {**geo.recognize_all(graph), "layout_switch_v1": recognize_layout_switch(graph)}


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-steps", type=int, default=128)
    args = ap.parse_args()
    if not 1 <= args.max_steps <= 1024:
        raise ValueError("Per-case bound must be1..1024")
    (OUT / "handlers").mkdir(parents=True, exist_ok=True)
    (OUT / "cases").mkdir(exist_ok=True)
    prior, validation = read(PRIOR / "summary.json"), read(PRIOR / "validation.json")
    for path, expected in validation["outputs_sha256"].items():
        if sha(ROOT / path) != expected:
            raise ValueError("Frozen Phase20 outputs changed")
    for item in prior["helper_hashes"]+prior["dependencies"]+validation["independent_helpers"]:
        if sha(ROOT / item["path"]) != item["sha256"]:
            raise ValueError("Frozen dependency changed")
    source = Path(prior["source"]["path"])
    if sha(source) != prior["source"]["sha256"]:
        raise ValueError("Original game file changed")
    raw = source.read_bytes()
    layout = read(ROOT / "artifacts/game-research/core-static/GameAssembly.dll.json")["layout"]
    import pefile
    pe = pefile.PE(data=raw, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_BASERELOC"]])
    relocations = {e.rva: e.type for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    handlers, cases, next_layout_graphs = {}, [], {}
    for parent in prior["cases"]:
        prior_case = read(ROOT / parent["path"])
        residue = prior_case["S_mod16"]
        for alternative in prior_case["frontier"]["alternatives"]:
            boolean = alternative["boolean_value"]
            condition = constraints(boolean)
            frame = alternative["frame_offset_from_S"]
            memory = narrow_memory(alternative["memory"], boolean)
            state = deepcopy(alternative["state"])
            initial = {"parent_file": parent["path"], "parent_sha256": parent["sha256"],
                       "constraints": condition, "frame_offset_from_S": frame, "state": deepcopy(state), "memory": memory.dump()}
            steps, seen = [], set()
            for step in range(args.max_steps):
                signature = json.dumps([state, frame, memory.dump()], sort_keys=True)
                if signature in seen:
                    frontier = {"reason": "repeated_projected_state", "state": state}
                    break
                seen.add(signature)
                target = int(state["handler_rva"], 16)
                if target not in handlers:
                    graph = geo.old.candidate_graph(raw, layout, [target], {}, 48, 3072)
                    attempts = recognize_all(graph)
                    supported = [p for p in attempts.values() if p["supported"]]
                    if len(supported) > 1:
                        raise ValueError("Ambiguous reviewed shape")
                    report = {"source": prior["source"], "root_rva": hex(target), "graph": graph,
                              "recognition": supported[0] if supported else None, "attempts": attempts}
                    path = OUT / "handlers" / f"rva-{target:x}.json"
                    save(path, report)
                    handlers[target] = path, report
                path, report = handlers[target]
                proof = report["recognition"]
                if not proof:
                    frontier = {"reason": "no_reviewed_recipe", "state": state, "handler_file": str(path.relative_to(ROOT))}
                    break
                kind, cursor, key = proof["recipe"], int(state["source_rva"], 16), int(state["rolling_key_hex"], 16)
                if kind.startswith("layout_switch_"):
                    value = memory.get(state["saved_stack_offset"])
                    if value is None:
                        raise ValueError("Missing layout-switch source pointer")
                    preferred = preferred_from_loaded(value)
                    delta_rva = int(proof["delta_field_rva"], 16)
                    delta_map = geo.old.map_rva(layout, delta_rva, 8)
                    if relocations.get(delta_rva) != 10 or not delta_map["file_backed"] or raw[delta_map["file_offset"]:delta_map["file_offset"]+8] != bytes(8):
                        raise ValueError("Layout delta field is not raw-zero DIR64")
                    read_rva = preferred-int(layout["image_base"], 16)+proof["source_read_bias"]
                    mapped = geo.old.map_rva(layout, read_rva, 4)
                    if not mapped["file_backed"]:
                        raise ValueError("Layout source has no original DWORD")
                    pos = mapped["file_offset"]
                    decoded = layout_dispatch(kind, preferred, int.from_bytes(raw[pos:pos+4], "little"))
                    next_target = int(decoded["next_target_rva"], 16)
                    if next_target not in next_layout_graphs:
                        graph = geo.old.candidate_graph(raw, layout, [next_target], {}, 48, 3072)
                        next_path = OUT / "handlers" / f"layout-target-{next_target:x}.json"
                        save(next_path, {"source": prior["source"], "root_rva": hex(next_target), "graph": graph,
                            "scope": "Different register layout; old R10/R9/RSI recipe contracts not applied", "recognition": None, "attempts": {}})
                        next_layout_graphs[next_target] = str(next_path.relative_to(ROOT))
                    next_memory = type(memory).from_dump("saved_stack_base", memory.dump())
                    if proof["dispatch_form"] == "push_rbx_ret":
                        residual = narrow_value(geo.runtime_target(next_target), boolean)
                        purpose = "native_dispatch_residual"
                    else:
                        residual = {"symbol": decoded["rolling_key_hex"], "value_u64_hex": decoded["rolling_key_hex"], "source": "key_save_residual"}
                        purpose = "native_key_residual"
                    before = next_memory.get(frame-8)
                    next_memory.store(frame-8, 8, residual)
                    frontier = {"reason": "register_layout_contract_change", "state": state, "handler_file": str(path.relative_to(ROOT)),
                        "source_pointer_value": value, "profile": proof, "source_read": {"rva": hex(read_rva), "file_offset": hex(pos), "bytes": 4, "raw_hex": raw[pos:pos+4].hex()},
                        "dir64_field": {"rva": hex(delta_rva), "type": 10, "raw_hex": "00"*8, "file_offset": hex(delta_map["file_offset"])},
                        "result": decoded, "next_contract": {"source_cursor_register": proof["source_register"],
                            "saved_cursor_register": proof["saved_cursor_register"], "dispatch_target_register": proof["target_register"],
                            "key_register": "rdi", "scratch_base_register": "rsp", "source_cursor_rva": hex(read_rva+proof["source_advance_after_read"]),
                            "saved_cursor_offset_from_S": state["saved_stack_offset"]+8, "frame_offset_from_S": frame,
                            "target_rva": decoded["next_target_rva"], "rolling_key_hex": decoded["rolling_key_hex"],
                            "note": "R9 retains the same advanced S-relative cursor, but subsequent source/dispatch contract changes; no complete register snapshot claimed"},
                        "post_memory": next_memory.dump(), "effects": [{"kind": "store", "offset_from_S": frame-8, "bytes": 8, "value": residual, "overwritten": before, "purpose": purpose}],
                        "next_handler_file": next_layout_graphs[next_target]}
                    break
                old_frame = frame
                working = type(memory).from_dump("saved_stack_base", memory.dump())
                events, value_reads, preconditions, branch, witness = [], [], None, None, None
                def store(at, value, purpose):
                    before = working.get(at)
                    working.store(at, 8, value)
                    events.append({"kind": "store", "offset_from_S": at, "bytes": 8, "value": deepcopy(value), "overwritten": deepcopy(before), "purpose": purpose})
                try:
                    if kind == "source_cursor_switch_v1":
                        value = memory.get(state["saved_stack_offset"])
                        if value is None:
                            raise ValueError("No known source-pointer bytes")
                        preferred = preferred_from_loaded(value)
                        cursor = preferred-int(layout["image_base"], 16)
                        width = 0
                        source_positions = [(cursor-4, 4)]
                        value_reads = [{"offset_from_S": state["saved_stack_offset"], "bytes": 8, "value": value, "purpose": "source_pointer"}]
                        preconditions = {"preferred_pointer_va": hex(preferred), "dir64_field_rva": "0x197c5582", "normal_standard_relocation": True}
                    else:
                        width = 8 if kind == "constant_qword_push_v1" else 4 if kind == "constant_dword_push_v1" else 2 if kind == "constant_word_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1", "context_dword_transport_v1") else 0
                        source_positions = ([(cursor-width, width)] if width else [])+[(cursor-width-4, 4)]
                    reads = []
                    for rva, size in source_positions:
                        mapped = geo.old.map_rva(layout, rva, size)
                        if not mapped["file_backed"]:
                            raise ValueError("Encoded source lacks file-backed bytes")
                        pos = mapped["file_offset"]
                        reads.append({"rva": hex(rva), "file_offset": hex(pos), "bytes": size, "raw_hex": raw[pos:pos+size].hex()})
                    word = int.from_bytes(bytes.fromhex(reads[-1]["raw_hex"]), "little")
                    operand = int.from_bytes(bytes.fromhex(reads[0]["raw_hex"]), "little") if width else None
                    if kind == "source_cursor_switch_v1":
                        result = switch_dispatch(preferred, word)
                        new = state["saved_stack_offset"]+8
                    else:
                        result = geo.dispatch(kind, key, operand, word, target)
                        new, value_reads, events, preconditions = geo.project(kind, state, working, frame, result, f"phase21_b{boolean}_a{residue}_step{step}")
                        if "guard_ja" in proof.get("checkpoints", {}):
                            branch = frame_condition(new, frame, residue)
                    if branch and not branch["JA_taken"]:
                        witness = geo.repair_proof(report)
                        key_value = {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "key_save_residual"}
                        store(frame-8, key_value, "native_key_residual_before_repair")
                        frame = branch["new_frame_offset_from_S"]
                        store(frame-8, key_value, "repair_push_key")
                        store(frame-16, narrow_value(geo.runtime_target(int(result["next_target_rva"], 16)), boolean), "repair_push_target")
                        store(frame-24, {"symbol": f"pushfq_image(phase21_b{boolean}_a{residue}_step{step}_repair)", "source": "repair_pushfq_image_unknown"}, "repair_push_flags")
                        events.append(copy_forward_256(working, old_frame, frame))
                    dispatch = proof["checkpoints"]["dispatch"]["instruction"]
                    if dispatch["mnemonic"] == "ret":
                        residual = narrow_value(geo.runtime_target(int(result["next_target_rva"], 16)), boolean)
                        store(frame-8, residual, "native_dispatch_residual")
                    elif dispatch["mnemonic"] == "jmp" and dispatch["operands"] == "rsi":
                        store(frame-8, {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "key_save_residual"}, "native_key_residual")
                    else:
                        raise ValueError("Unreviewed native stack dispatch form")
                except ValueError as error:
                    frame = old_frame
                    frontier = {"reason": "unproved_source_value_or_geometry", "detail": str(error), "state": state,
                                "handler_file": str(path.relative_to(ROOT)), "attempted_recipe": kind}
                    break
                next_state = {"handler_rva": result["next_target_rva"], "source_rva": hex(cursor-width-4), "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": new}
                steps.append({"step": step, "recipe": kind, "input_state": state, "input_frame_offset_from_S": old_frame,
                    "handler_file": str(path.relative_to(ROOT)), "handler_sha256": sha(path), "source_reads": reads,
                    "result": result, "value_reads": value_reads, "input_preconditions": preconditions,
                    "effects": events, "conditional_proof": branch, "repair_instruction_rvas": witness,
                    "output_state": next_state, "output_frame_offset_from_S": frame})
                memory, state = working, next_state
            else:
                frontier = {"reason": "projection_step_bound", "state": state}
            case = {"S_mod16": residue, "boolean_value": boolean, "initial": initial,
                    "steps": steps, "final_memory": memory.dump(), "final_frame_offset_from_S": frame,
                    "constraints": condition, "frontier": frontier}
            path = OUT / "cases" / f"b{boolean}-residue-{residue:02d}.json"
            save(path, case)
            cases.append({"S_mod16": residue, "boolean_value": boolean, "path": str(path.relative_to(ROOT)), "sha256": sha(path),
                          "projected_steps": len(steps), "recipe_counts": dict(Counter(r["recipe"] for r in steps)),
                          "frame_offset_from_S": frame, "frontier": frontier})
    helpers = ("branch_constraints.py", "branch_stream_probe.py", "layout_switch_model.py", "geometry_probe.py", "geometry_memory.py", "source_switch_model.py", "flag_flow_probe.py", "flag_flow_model.py", "word_trace_memory.py", "flag_boundary_audit.py", "stack_logic_model.py", "trace_memory.py", "stack_value_model.py", "context_transport_model.py", "entry_dispatch_model.py", "core_static_probe.py", "pe_byte_map.py")
    summary = {"source": prior["source"], "cases": cases, "max_steps_per_case": args.max_steps,
               "total_conditional_step_instances": sum(c["projected_steps"] for c in cases),
               "different_handler_roots": len(handlers), "next_layout_handler_files": list(next_layout_graphs.values()),
               "different_native_instruction_addresses": len({r["rva"] for _, h in handlers.values() for b in h["graph"]["blocks"] for r in b["instructions"]}),
               "helper_hashes": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in helpers],
               "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in (PRIOR / "summary.json", PRIOR / "validation.json", ROOT / "artifacts/game-research/core-flags/predicate-boundary.json")],
               "limits": ["Both X classes and all16 residues retained; full flags are not constants.", "Reviewed file-byte rules and sparse integer/byte dictionaries only; no DLL execution, instruction emulation or host memory access.", "Unknown rules/sources stop each case independently; not a complete machine state or gameplay proof."]}
    save(OUT / "summary.json", summary)
    print(json.dumps({"cases": len(cases), "step_counts": dict(Counter(str(c["projected_steps"]) for c in cases)), "frontier_reasons": dict(Counter(c["frontier"]["reason"] for c in cases)), "roots": len(handlers)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
