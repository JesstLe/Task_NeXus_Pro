"""Trace the two new guarded qword transport recipes in all32 cases."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-layouts"
PRIOR = ROOT / "artifacts/game-research/core-branches"
sys.path.insert(0, str(TOOLS))
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from word_trace_memory import WordTraceMemory
from layout_transport_model import recognize_layout, decode_transport, decode_constant, decode_frame, decode_add, decode_cursor
from flag_flow_model import scoped_binary
from layout_terminal_model import recognize_terminal, terminal_dispatch
from geometry_probe import runtime_target
from geometry_memory import frame_condition
from branch_constraints import narrow_value, preferred_from_loaded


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
            raise ValueError("Frozen Phase21 evidence changed")
    for item in prior["helper_hashes"]+prior["dependencies"]+validation["independent_helpers"]:
        if sha(ROOT / item["path"]) != item["sha256"]:
            raise ValueError("Frozen helper changed")
    source = Path(prior["source"]["path"])
    if sha(source) != prior["source"]["sha256"]:
        raise ValueError("Original DLL changed")
    raw = source.read_bytes()
    layout_map = read(ROOT / "artifacts/game-research/core-static/GameAssembly.dll.json")["layout"]
    handlers, cases, next_layout_files = {}, [], set()
    for meta in prior["cases"]:
        parent = read(ROOT / meta["path"])
        boolean, residue = parent["boolean_value"], parent["S_mod16"]
        layout = "reverse" if boolean == 0 else "forward"
        contract = parent["frontier"]["next_contract"]
        assert (contract["source_cursor_register"], contract["saved_cursor_register"], contract["dispatch_target_register"]) == (("r11", "r8", "rbx") if layout == "reverse" else ("r8", "r11", "rbp"))
        state = {"handler_rva": contract["target_rva"], "source_cursor_rva": contract["source_cursor_rva"],
                 "rolling_key_hex": contract["rolling_key_hex"], "saved_cursor_offset_from_S": contract["saved_cursor_offset_from_S"],
                 "frame_offset_from_S": contract["frame_offset_from_S"]}
        memory = WordTraceMemory.from_dump("saved_stack_base", parent["frontier"]["post_memory"])
        initial = {"parent_file": meta["path"], "parent_sha256": meta["sha256"], "contract": contract,
                   "state": deepcopy(state), "memory": deepcopy(memory.dump())}
        steps, seen = [], set()
        for step in range(args.max_steps):
            identity = json.dumps([state, memory.dump()], sort_keys=True)
            if identity in seen:
                frontier = {"reason": "repeated_projected_state", "state": state}
                break
            seen.add(identity)
            target = int(state["handler_rva"], 16)
            identity_root = layout, target
            if identity_root not in handlers:
                graph = candidate_graph(raw, layout_map, [target], {}, 48, 3072)
                recognition = recognize_layout(graph, layout)
                path = OUT / "handlers" / f"{layout}-{target:x}.json"
                report = {"source": prior["source"], "layout": layout, "root_rva": hex(target), "graph": graph, "recognition": recognition}
                save(path, report)
                handlers[identity_root] = path, report
            path, report = handlers[identity_root]
            proof = report["recognition"]
            if not proof["supported"]:
                frontier = {"reason": "no_reviewed_layout_recipe", "state": state, "handler_file": str(path.relative_to(ROOT)), "recognition": proof}
                terminal = recognize_terminal(report["graph"]) if layout == "reverse" else {"supported": False}
                if terminal["supported"]:
                    saved = state["saved_cursor_offset_from_S"]
                    pointer = memory.get(saved)
                    preferred = preferred_from_loaded(pointer)
                    rva = preferred-int(layout_map["image_base"], 16)-4
                    mapping = map_rva(layout_map, rva, 4)
                    if not mapping["file_backed"]:
                        frontier["reason"] = "terminal_source_without_original_file_bytes"
                    else:
                        pos = mapping["file_offset"]
                        code = raw[pos:pos+4]
                        result = terminal_dispatch(preferred, int.from_bytes(code, "little"))
                        next_rva = int(result["next_target_rva"],16)
                        next_path = OUT / "handlers" / f"next-rdi-r11-{next_rva:x}.json"
                        if str(next_path.relative_to(ROOT)) not in next_layout_files:
                            save(next_path, {"source": prior["source"], "layout": "rdi_reverse_r11_key_r9_dispatch", "root_rva": hex(next_rva),
                                             "graph": candidate_graph(raw, layout_map, [next_rva], {}, 48, 3072), "recognition": None})
                            next_layout_files.add(str(next_path.relative_to(ROOT)))
                        post = WordTraceMemory.from_dump("saved_stack_base", memory.dump())
                        value = {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "terminal_key_save_residual"}
                        at = state["frame_offset_from_S"]-8
                        before = post.get(at)
                        post.store(at,8,value)
                        frontier.update(reason="register_contract_changed", layout_transition=terminal,
                            pointer_read={"offset_from_S":saved,"bytes":8,"value":pointer,"preferred_va":hex(preferred)},
                            source_read={"rva":hex(rva),"file_offset":hex(pos),"bytes":4,"raw_hex":code.hex()},
                            result=result, next_contract={**{k:terminal[k] for k in ("source_cursor_register","saved_cursor_register","rolling_key_register","dispatch_target_register","source_direction")},
                                "target_rva":result["next_target_rva"],"source_cursor_rva":hex(rva),"rolling_key_hex":result["rolling_key_hex"],
                                "saved_cursor_offset_from_S":saved+8,"frame_offset_from_S":state["frame_offset_from_S"],"scratch_base_register":"rsp"},
                            effect={"offset_from_S":at,"bytes":8,"value":value,"overwritten":before,"purpose":"terminal_native_key_residual"},
                            post_memory=post.dump(), next_handler_file=str(next_path.relative_to(ROOT)))
                break
            cursor, saved, frame = int(state["source_cursor_rva"], 16), state["saved_cursor_offset_from_S"], state["frame_offset_from_S"]
            if proof["recipe"].startswith("layout_indirect_"):
                address = memory.get(saved)
                try:
                    preferred = preferred_from_loaded(address)
                    rva = preferred-int(layout_map["image_base"], 16)
                    mapping = map_rva(layout_map, rva, 8)
                except (ValueError, TypeError):
                    preferred, rva, mapping = None, None, {"file_backed": False, "reason": "unknown_address_expression"}
                frontier = {"reason": "indirect_source_without_original_file_bytes" if not mapping["file_backed"] else "indirect_file_value_and_relocations_not_reviewed",
                            "state": state, "handler_file": str(path.relative_to(ROOT)), "recognition": proof,
                            "uncommitted_indirect_read": {"address_value": address, "address_source_offset_from_S": saved,
                                "preferred_va": hex(preferred) if preferred is not None else None, "rva": hex(rva) if rva is not None else None,
                                "bytes": 8, "mapping": mapping, "instruction": proof["checkpoints"]["indirect_load"]["instruction"],
                                "limits": "Original virtual span is not an on-disk value; no zero-fill, process read or DLL execution assumed. Trace remains at pre-read state."}}
                break
            constant = proof["recipe"].startswith("layout_constant_")
            frame_push = proof["recipe"].startswith("layout_frame_")
            add = proof["recipe"].startswith("layout_add64_")
            cursor_push = proof["recipe"].startswith("layout_cursor_")
            width = 8 if constant else 0 if add or cursor_push else 1
            positions = (([(cursor-width, width)] if width else [])+[(cursor-width-4, 4)]) if layout == "reverse" else (([(cursor, width)] if width else [])+[(cursor+width, 4)])
            reads = []
            for rva, size in positions:
                mapping = map_rva(layout_map, rva, size)
                if not mapping["file_backed"]:
                    raise ValueError("Source lacks original file bytes")
                at = mapping["file_offset"]
                reads.append({"rva": hex(rva), "file_offset": hex(at), "bytes": size, "raw_hex": raw[at:at+size].hex()})
            word = int.from_bytes(bytes.fromhex(reads[-1]["raw_hex"]), "little")
            operand = int.from_bytes(bytes.fromhex(reads[0]["raw_hex"]), "little") if width else None
            result = (decode_add if add else decode_cursor)(layout, int(state["rolling_key_hex"], 16), word, target) if add or cursor_push else (decode_constant if constant else decode_frame if frame_push else decode_transport)(layout, int(state["rolling_key_hex"], 16), operand, word, target)
            read_at = frame+result["frame_offset_bytes"] if frame_push else saved
            value = {"symbol": result["decoded_value_hex"], "value_u64_hex": result["decoded_value_hex"], "source": "decoded_file_literal"} if constant else memory.get(read_at)
            if cursor_push:
                value = {"symbol": f"S{saved:+#x}", "source": "symbolic_stack_address", "base": "saved_stack_base", "offset_bytes": saved}
            condition = frame_condition(saved-8, frame, residue) if constant or frame_push or cursor_push else None
            if condition and not condition["JA_taken"]:
                frontier = {"reason": "new_layout_frame_repair_not_reviewed", "state": state,
                            "handler_file": str(path.relative_to(ROOT)), "uncommitted_candidate": {"source_reads": reads, "result": result, "condition": condition}}
                break
            if value is None or (add and memory.get(saved+8) is None):
                frontier = {"reason": "unknown_saved_source_bytes", "state": state, "handler_file": str(path.relative_to(ROOT))}
                break
            value_reads = [] if constant or cursor_push else [{"offset_from_S": read_at, "bytes": 8, "value": deepcopy(value)}]
            if add:
                right = memory.get(saved+8)
                value_reads.append({"offset_from_S": saved+8, "bytes": 8, "value": deepcopy(right)})
                label = f"phase22_b{boolean}_a{residue}_step{step}"
                summed, flags = scoped_binary("stack_add64_flags_v1", value, right, label)
                for v in (summed, flags):
                    v["symbol"] = v["symbol"].replace(f"phase19_step{label}", label)
                stores = [(saved+8, summed, "add64_result"), (saved, flags, "add64_flags")]
            else:
                stores = [(saved-8 if constant or frame_push or cursor_push else frame+result["frame_offset_bytes"], value, "constant_qword_push" if constant else "saved_cursor_push" if cursor_push else "frame_qword_push" if frame_push else "qword_frame_transport")]
            stores.append((frame-8, narrow_value(runtime_target(int(result["next_target_rva"], 16)), boolean) if proof["dispatch_form"].endswith("_ret") else {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "key_save_residual"},
                           "native_dispatch_residual" if proof["dispatch_form"].endswith("_ret") else "native_key_residual"))
            effects = []
            for at, v, purpose in stores:
                before = memory.get(at)
                memory.store(at, 8, v)
                effects.append({"offset_from_S": at, "bytes": 8, "value": deepcopy(v), "overwritten": deepcopy(before), "purpose": purpose})
            next_state = {"handler_rva": result["next_target_rva"], "source_cursor_rva": hex(cursor+(-(width+4) if layout == "reverse" else width+4)),
                          "rolling_key_hex": result["rolling_key_hex"], "saved_cursor_offset_from_S": saved+(0 if add else -8 if constant or frame_push or cursor_push else 8), "frame_offset_from_S": frame}
            steps.append({"step": step, "recipe": proof["recipe"], "input_state": state,
                          "handler_file": str(path.relative_to(ROOT)), "handler_sha256": sha(path), "source_reads": reads,
                          "value_reads": value_reads, "result": result,
                          "branch_condition": condition,
                          "effects": effects, "output_state": next_state})
            state = next_state
        else:
            frontier = {"reason": "projection_step_bound", "state": state}
        case = {"boolean_value": boolean, "S_mod16": residue, "layout": layout, "constraints": parent["constraints"],
                "initial": initial, "steps": steps, "final_memory": memory.dump(), "frontier": frontier}
        case_path = OUT / "cases" / f"b{boolean}-residue-{residue:02d}.json"
        save(case_path, case)
        cases.append({"boolean_value": boolean, "S_mod16": residue, "layout": layout, "path": str(case_path.relative_to(ROOT)),
                      "sha256": sha(case_path), "projected_steps": len(steps), "frontier": frontier})
    helpers = ("layout_transport_probe.py", "layout_transport_model.py", "layout_terminal_model.py", "word_trace_memory.py", "trace_memory.py", "geometry_memory.py", "geometry_probe.py", "branch_constraints.py", "flag_flow_model.py", "stack_logic_model.py", "stack_value_model.py", "context_transport_model.py", "core_static_probe.py", "pe_byte_map.py")
    summary = {"source": prior["source"], "cases": cases, "max_steps_per_case": args.max_steps,
               "total_conditional_step_instances": sum(c["projected_steps"] for c in cases),
               "different_layout_root_pairs": len(handlers), "different_native_instruction_addresses": len({r["rva"] for _, h in handlers.values() for b in h["graph"]["blocks"] for r in b["instructions"]}),
               "next_layout_handler_files": sorted(next_layout_files),
               "helper_hashes": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in helpers],
               "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in (PRIOR / "summary.json", PRIOR / "validation.json")],
               "limits": ["Reviewed transport/constant shapes in explicit forward/reverse register layouts; no arbitrary native interpretation.", "All32 conditional cases retained; byte dictionaries are partial known memory, not actual process/native state.", "JA candidates require a separate positive geometry proof; new-layout frame-repair paths remain unreviewed.", "No game/DLL execution, host stack access, gameplay or timing proof."]}
    save(OUT / "summary.json", summary)
    print(json.dumps({"cases": len(cases), "step_counts": dict(Counter(str(c["projected_steps"]) for c in cases)), "frontiers": dict(Counter(c["frontier"]["reason"] for c in cases)), "roots": len(handlers)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
