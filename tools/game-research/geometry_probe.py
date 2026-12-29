"""Continue each of the 16 alignment cases using reviewed file-byte recipes."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-geometry"
PRIOR = ROOT / "artifacts/game-research/core-flags"
sys.path.insert(0, str(TOOLS))
import flag_flow_probe as old
import flag_flow_model as model
from geometry_memory import initial_memory, frame_condition, copy_forward_256
from stack_logic_model import term
from flag_boundary_audit import REPAIR
from source_switch_model import recognize_switch, pointer_cases, switch_dispatch


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


READERS = {"context_qword_transport_v1": old.recognize_transport,
    "stack_nor64_flags_v1": old.recognize_nor, "stack_indirect_qword_load_v1": old.recognize_load,
    "saved_cursor_reset_v1": old.recognize_reset, "constant_dword_push_v1": old.recognize_push32,
    "stack_indirect_dword_load_v1": old.recognize_load32, "stack_nand32_flags_v1": old.recognize_nand32,
    "stack_add32_flags_v1": old.recognize_add32, "context_dword_transport_v1": old.recognize_context32,
    "stack_nand64_flags_v1": model.recognize_nand64, "stack_indirect_qword_load_lahf_v1": model.recognize_load_lahf,
    "constant_word_push_v1": model.recognize_push16, "stack_shr64_flags_v1": model.recognize_shr64,
    "stack_nor64_dead_bswap16_v1": model.recognize_nor64_dead_bswap,
    "source_cursor_switch_v1": recognize_switch}
LEGACY = ("constant_qword_push_v1", "frame_qword_push_v1", "stack_add64_flags_v1", "saved_cursor_push_v1", "stack_indirect_qword_store_v1")


def recognize_all(graph):
    return {**{k: old.recognize_value(graph, k) for k in LEGACY}, **{k: f(graph) for k, f in READERS.items()}}


def dispatch(kind, key, operand, word, target):
    fn = {"stack_nor64_flags_v1": old.nor_dispatch, "stack_nor64_dead_bswap16_v1": old.nor_dispatch,
          "stack_indirect_qword_load_v1": old.load_dispatch, "stack_indirect_qword_load_lahf_v1": old.load_dispatch,
          "saved_cursor_reset_v1": old.reset_dispatch, "stack_indirect_dword_load_v1": old.load32_dispatch,
          "stack_nand32_flags_v1": old.nand32_dispatch, "stack_add32_flags_v1": old.add32_dispatch,
          "stack_nand64_flags_v1": model.nand64_dispatch, "stack_shr64_flags_v1": model.shr64_dispatch}
    if kind in fn:
        return fn[kind](key, word, target)
    if kind in ("constant_dword_push_v1", "context_dword_transport_v1", "constant_word_push_v1"):
        f = old.push32_dispatch if kind == "constant_dword_push_v1" else old.context32_dispatch if kind == "context_dword_transport_v1" else model.push16_dispatch
        return f(key, operand, word, target)
    if kind == "context_qword_transport_v1":
        r = old.first_context_transfer({"rolling_key_hex": hex(key), "target_rva": hex(target)}, operand, word)
        return {**r, "next_target_rva": r["target_rva"]}
    return old.fold_value(kind, key, operand, word, target)


def runtime_target(rva):
    return {"symbol": f"runtime_image_base+{rva:#x}", "source": "projected_dispatch_target_pointer",
            "term": {"op": "add", "args": [{"op": "opaque", "symbol": "runtime_image_base"}, {"op": "const", "hex": hex(rva)}]}}


def project(kind, state, memory, frame, result, label):
    """Only the named value effects. Native stack residuals handled separately."""
    pos, events, reads = state["saved_stack_offset"], [], []
    def load(at, size=8, purpose="saved_value"):
        value = memory.get(at, size)
        if value is None:
            raise ValueError(f"Unknown {purpose} at S{at:+#x}/{size}B")
        reads.append({"offset_from_S": at, "bytes": size, "value": deepcopy(value), "purpose": purpose})
        return value
    def store(at, size, value, purpose="data"):
        before = memory.get(at, size)
        memory.store(at, size, value)
        events.append({"kind": "store", "offset_from_S": at, "bytes": size, "value": deepcopy(value), "overwritten": deepcopy(before), "purpose": purpose})
    preconditions = None
    if kind in ("constant_qword_push_v1", "constant_dword_push_v1", "constant_word_push_v1"):
        size = 8 if kind == "constant_qword_push_v1" else 4 if kind == "constant_dword_push_v1" else 2
        n = int(result["decoded_value_hex"], 16) if size == 8 else result["decoded_value_u32" if size == 4 else "decoded_value_u16"]
        store(pos-size, size, {"symbol": hex(n), "value_u64_hex": hex(n), "source": "decoded_file_literal"})
        new = pos-size
    elif kind == "frame_qword_push_v1":
        value = load(frame+result["frame_offset_bytes"], 8, "scratch_qword")
        new = pos-8
        store(new, 8, value)
    elif kind == "saved_cursor_push_v1":
        new = pos-8
        store(new, 8, {"symbol": f"S{pos:+#x}", "source": "symbolic_stack_address", "base": "saved_stack_base", "offset_bytes": pos})
    elif kind in ("context_qword_transport_v1", "context_dword_transport_v1"):
        size = 4 if "dword" in kind else 8
        dest = result["frame_offset_bytes"] if size == 4 else result["context_frame_offset"]
        value = load(pos, size)
        store(frame+dest, size, value)
        new = pos+size
    elif kind in ("stack_add64_flags_v1", "stack_nor64_flags_v1", "stack_nor64_dead_bswap16_v1", "stack_nand64_flags_v1", "stack_nand32_flags_v1", "stack_add32_flags_v1"):
        size = 4 if "32" in kind else 8
        a, b = load(pos, size), load(pos+size, size)
        semantic = "stack_nor64_flags_v1" if kind == "stack_nor64_dead_bswap16_v1" else kind
        value, flags = model.scoped_binary(semantic, a, b, label)
        for v in (value, flags):
            v["symbol"] = v["symbol"].replace(f"phase19_step{label}", label)
        new = pos-4 if size == 4 else pos
        store(new+8, size, value)
        store(new, 8, flags)
    elif kind == "stack_shr64_flags_v1":
        value, count = load(pos), load(pos+8, 1)
        if "value_u64_hex" not in count:
            raise ValueError("Unknown shift count")
        value, flags, preconditions = model.symbolic_shr64(value, int(count["value_u64_hex"], 16), label)
        for v in (value, flags):
            v["symbol"] = v["symbol"].replace(f"phase19_step{label}", label)
        new = pos-6
        store(new+8, 8, value)
        store(new, 8, flags)
    elif kind == "saved_cursor_reset_v1":
        address = load(pos)
        if address.get("base") != "saved_stack_base":
            raise ValueError("Cursor is not a proved S-relative address")
        new = address["offset_bytes"]
    elif kind in ("stack_indirect_qword_load_v1", "stack_indirect_qword_load_lahf_v1", "stack_indirect_dword_load_v1", "stack_indirect_qword_store_v1"):
        address = load(pos)
        if address.get("base") != "saved_stack_base":
            raise ValueError("Indirect address is not a proved S-relative address")
        at = address["offset_bytes"]
        if kind == "stack_indirect_qword_store_v1":
            value = load(pos+8)
            store(at, 8, value)
            new = pos+16
        else:
            size = 4 if "dword" in kind else 8
            value = load(at, size, "indirect_value")
            new = pos+4 if size == 4 else pos
            store(new, size, value)
    else:
        raise ValueError("No named value rule")
    return new, reads, events, preconditions


def repair_proof(report):
    blocks = {b["rva"]: b["instructions"] for b in report["graph"]["blocks"]}
    for rva, pattern in REPAIR:
        if rva not in blocks or [(r["mnemonic"], r["operands"]) for r in blocks[rva]] != pattern:
            raise ValueError("Repair path is not the exact reviewed native shape")
    return [r["rva"] for rva, _ in REPAIR for r in blocks[rva]]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-steps", type=int, default=128)
    args = ap.parse_args()
    if not 1 <= args.max_steps <= 512:
        raise ValueError("Projection bound must be1..512")
    (OUT / "handlers").mkdir(parents=True, exist_ok=True)
    (OUT / "cases").mkdir(exist_ok=True)
    prior, validation = read(PRIOR / "summary.json"), read(PRIOR / "validation.json")
    for path, expected in validation["outputs_sha256"].items():
        if sha(ROOT / path) != expected:
            raise ValueError("Frozen Phase19 evidence changed")
    deps = prior["helper_hashes"]+prior["dependencies"]+validation["independent_helpers"]+read(PRIOR / "predicate-boundary.json")["dependencies"]
    for item in deps:
        if sha(ROOT / item["path"]) != item["sha256"]:
            raise ValueError("Frozen helper changed")
    source = Path(prior["source"]["path"])
    if sha(source) != prior["source"]["sha256"]:
        raise ValueError("Original source changed")
    data = source.read_bytes()
    layout = read(ROOT / "artifacts/game-research/core-static/GameAssembly.dll.json")["layout"]
    saved = read(PRIOR / "final-memory.json")
    entry = read(PRIOR / "frontier.json")["state"]
    import pefile
    pe = pefile.PE(data=data, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_BASERELOC"]])
    relocations = {e.rva: e.type for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    delta_rva = 0x197c5582
    delta_map = old.map_rva(layout, delta_rva, 8)
    if relocations.get(delta_rva) != 10 or data[delta_map["file_offset"]:delta_map["file_offset"]+8] != bytes(8):
        raise ValueError("Switch's zero immediate is not the proved DIR64 field")
    boolean_term = read(PRIOR / "predicate-boundary.json")["predicate"]["extracted_value"]["term"]
    handlers, cases, switch_targets = {}, [], {}
    for residue in range(16):
        frame = -384-residue
        memory = initial_memory(saved, frame)
        state = deepcopy(entry)
        initial = {"S_mod16": residue, "frame_offset_from_S": frame, "state": state, "memory": memory.dump()}
        steps, seen = [], set()
        for step in range(args.max_steps):
            identity = json.dumps([state, frame, memory.dump()], sort_keys=True)
            if identity in seen:
                frontier = {"reason": "repeated_projected_state", "state": state}
                break
            seen.add(identity)
            target = int(state["handler_rva"], 16)
            if target not in handlers:
                graph = old.candidate_graph(data, layout, [target], {}, 48, 3072)
                attempts = recognize_all(graph)
                supported = [p for p in attempts.values() if p["supported"]]
                if len(supported) > 1:
                    raise ValueError("Ambiguous reviewed rule")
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
            if kind == "source_cursor_switch_v1":
                value = memory.get(state["saved_stack_offset"])
                alternatives = pointer_cases(value, boolean_term)
                next_cases = []
                for alternative in alternatives:
                    preferred = int(alternative["preferred_pointer_va"], 16)
                    source_rva = preferred-int(layout["image_base"], 16)-4
                    mapped = old.map_rva(layout, source_rva, 4)
                    if not mapped["file_backed"]:
                        raise ValueError("Switched source is not file backed")
                    at = mapped["file_offset"]
                    word = int.from_bytes(data[at:at+4], "little")
                    decoded = switch_dispatch(preferred, word)
                    next_target = int(decoded["next_target_rva"], 16)
                    if next_target not in switch_targets:
                        graph = old.candidate_graph(data, layout, [next_target], {}, 48, 3072)
                        attempts = recognize_all(graph)
                        supported = [p for p in attempts.values() if p["supported"]]
                        if len(supported) > 1:
                            raise ValueError("Ambiguous successor shape")
                        next_path = OUT / "handlers" / f"switch-target-{next_target:x}.json"
                        save(next_path, {"source": prior["source"], "root_rva": hex(next_target), "graph": graph,
                             "recognition": supported[0] if supported else None, "attempts": attempts,
                             "scope": "Conditional next target graph only; not added to committed three-step case trace"})
                        switch_targets[next_target] = str(next_path.relative_to(ROOT))
                    next_memory = type(memory).from_dump("saved_stack_base", memory.dump())
                    residual = {"symbol": decoded["rolling_key_hex"], "value_u64_hex": decoded["rolling_key_hex"], "source": "key_save_residual"}
                    before = next_memory.get(frame-8)
                    next_memory.store(frame-8, 8, residual)
                    next_state = {"handler_rva": decoded["next_target_rva"], "source_rva": hex(source_rva), "rolling_key_hex": decoded["rolling_key_hex"], "saved_stack_offset": state["saved_stack_offset"]+8}
                    next_cases.append({**alternative, "source_read": {"rva": hex(source_rva), "file_offset": hex(at), "bytes": 4, "raw_hex": data[at:at+4].hex()},
                        "result": decoded, "state": next_state, "frame_offset_from_S": frame, "handler_file": switch_targets[next_target],
                        "effects": [{"kind": "store", "offset_from_S": frame-8, "bytes": 8, "value": residual, "overwritten": before, "purpose": "native_key_residual"}],
                        "memory": next_memory.dump()})
                frontier = {"reason": "conditional_source_switch", "state": state, "handler_file": str(path.relative_to(ROOT)),
                            "source_pointer_value": value, "dir64_field": {"rva": hex(delta_rva), "type": 10, "file_offset": hex(delta_map["file_offset"]), "raw_hex": "00"*8},
                            "boolean_term": boolean_term, "alternatives": next_cases,
                            "limits": "Both X classes retained; no branch chosen or actual machine/game state inferred"}
                break
            width = 8 if kind == "constant_qword_push_v1" else 4 if kind == "constant_dword_push_v1" else 2 if kind == "constant_word_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1", "context_dword_transport_v1") else 0
            reads = []
            for rva, size in (([(cursor-width, width)] if width else [])+[(cursor-width-4, 4)]):
                mapped = old.map_rva(layout, rva, size)
                if not mapped["file_backed"]:
                    raise ValueError("No original file data for source")
                at = mapped["file_offset"]
                reads.append({"rva": hex(rva), "file_offset": hex(at), "bytes": size, "raw_hex": data[at:at+size].hex()})
            operand = int.from_bytes(bytes.fromhex(reads[0]["raw_hex"]), "little") if width else None
            word = int.from_bytes(bytes.fromhex(reads[-1]["raw_hex"]), "little")
            result = dispatch(kind, key, operand, word, target)
            working = type(memory).from_dump("saved_stack_base", memory.dump())
            frame_before_attempt = frame
            try:
                new, value_reads, events, preconditions = project(kind, state, working, frame, result, f"phase20_a{residue}_step{step}")
                condition = frame_condition(new, frame, residue) if proof.get("require_taken_branch") else None
                # Older recipes use require_taken_branch only for guarded tails.
                if "guard_ja" in proof.get("checkpoints", {}):
                    condition = frame_condition(new, frame, residue)
                old_frame = frame
                def store(at, value, purpose):
                    before = working.get(at)
                    working.store(at, 8, value)
                    events.append({"kind": "store", "offset_from_S": at, "bytes": 8, "value": deepcopy(value), "overwritten": deepcopy(before), "purpose": purpose})
                if condition and not condition["JA_taken"]:
                    witness = repair_proof(report)
                    # The balanced key save/update/pop leaves the updated key.
                    store(frame-8, {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "key_save_residual"}, "native_key_residual_before_repair")
                    frame = condition["new_frame_offset_from_S"]
                    store(frame-8, {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "repair_saved_key"}, "repair_push_key")
                    store(frame-16, runtime_target(int(result["next_target_rva"], 16)), "repair_push_target")
                    store(frame-24, {"symbol": f"pushfq_image(phase20_a{residue}_step{step}_repair)", "source": "repair_pushfq_image_unknown", "limits": "Actual image remains symbolic; full system/control flags not reconstructed"}, "repair_push_flags")
                    events.append(copy_forward_256(working, old_frame, frame))
                else:
                    witness = None
                target_value = runtime_target(int(result["next_target_rva"], 16))
                dispatch_form = proof.get("dispatch_form", "")
                checkpoint = proof["checkpoints"]["dispatch"]["instruction"]
                if checkpoint["mnemonic"] == "ret":
                    store(frame-8, target_value, "native_dispatch_residual")
                elif checkpoint["mnemonic"] == "jmp" and checkpoint["operands"] == "rsi":
                    store(frame-8, {"symbol": result["rolling_key_hex"], "value_u64_hex": result["rolling_key_hex"], "source": "key_save_residual"}, "native_key_residual")
                else:
                    raise ValueError("Unsupported residual stack form")
            except ValueError as error:
                frame = frame_before_attempt
                frontier = {"reason": "unproved_value_or_geometry", "detail": str(error), "state": state, "handler_file": str(path.relative_to(ROOT))}
                break
            next_state = {"handler_rva": result["next_target_rva"], "source_rva": hex(cursor-width-4), "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": new}
            steps.append({"step": step, "recipe": kind, "input_state": state, "input_frame_offset_from_S": old_frame,
                          "handler_file": str(path.relative_to(ROOT)), "handler_sha256": sha(path), "source_reads": reads,
                          "result": result, "value_reads": value_reads, "input_preconditions": preconditions, "effects": events,
                          "conditional_proof": condition, "repair_instruction_rvas": witness,
                          "output_state": next_state, "output_frame_offset_from_S": frame})
            memory, state = working, next_state
        else:
            frontier = {"reason": "projection_step_bound", "state": state}
        case = {"S_mod16": residue, "initial": initial, "steps": steps,
                "final_memory": memory.dump(), "final_frame_offset_from_S": frame, "frontier": frontier}
        case_path = OUT / "cases" / f"residue-{residue:02d}.json"
        save(case_path, case)
        cases.append({"S_mod16": residue, "path": str(case_path.relative_to(ROOT)), "sha256": sha(case_path),
                      "projected_steps": len(steps), "repairs": sum(bool(r["repair_instruction_rvas"]) for r in steps),
                      "final_frame_offset_from_S": frame, "frontier": frontier})
    helpers = ("geometry_memory.py", "geometry_probe.py", "source_switch_model.py", "flag_flow_probe.py", "flag_flow_model.py", "word_trace_memory.py", "flag_boundary_audit.py", "stack_logic_model.py", "trace_memory.py", "stack_value_model.py", "context_transport_model.py", "entry_dispatch_model.py", "core_static_probe.py", "pe_byte_map.py")
    summary = {"source": prior["source"], "cases": cases, "max_steps_per_case": args.max_steps,
        "total_case_steps": sum(c["projected_steps"] for c in cases), "total_conditional_repairs": sum(c["repairs"] for c in cases),
        "different_handler_roots": len(handlers), "conditional_target_graphs": list(switch_targets.values()),
        "different_native_instruction_addresses": len({r["rva"] for _, h in handlers.values() for b in h["graph"]["blocks"] for r in b["instructions"]}),
        "helper_hashes": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in helpers],
        "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in (PRIOR / "summary.json", PRIOR / "validation.json", PRIOR / "frontier.json", PRIOR / "final-memory.json", PRIOR / "predicate-boundary.json")],
        "limits": ["Pure conditional file-byte rules and S-relative sparse dictionaries; no DLL execution, native instruction emulation or host memory access.", "Every S residue is retained. Projected memory includes modeled transient save/dispatch slots, not a complete native machine state.", "New rules or missing sources stop independently; no gameplay or runtime reachability inferred."]}
    save(OUT / "summary.json", summary)
    print(json.dumps({"case_count": len(cases), "step_counts": [c["projected_steps"] for c in cases], "repair_counts": [c["repairs"] for c in cases], "frontier_reasons": dict(Counter(c["frontier"]["reason"] for c in cases)), "different_handler_roots": len(handlers)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
