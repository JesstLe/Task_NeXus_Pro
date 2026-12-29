"""Continue the immutable Phase18 trace with reviewed 64-bit status operations."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT, PRIOR, CORE = ART / "core-flags", ART / "core-logic", ART / "core-static"
TOOLS = Path(__file__).parent
sys.path.insert(0, str(TOOLS))
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from stack_value_model import recognize_value, fold_value, frame_guard
from context_transport_model import recognize_transport
from entry_dispatch_model import first_context_transfer
from stack_logic_model import recognize_nor, nor_dispatch, recognize_load, load_dispatch, recognize_reset, reset_dispatch, recognize_push32, push32_dispatch, recognize_load32, load32_dispatch, recognize_nand32, nand32_dispatch, recognize_add32, add32_dispatch, recognize_context32, context32_dispatch, symbolic_nor64, symbolic_nand32, symbolic_add32, symbolic_add
from word_trace_memory import WordTraceMemory
from flag_flow_model import recognize_nand64, nand64_dispatch, scoped_binary, recognize_load_lahf, recognize_push16, push16_dispatch, recognize_shr64, shr64_dispatch, symbolic_shr64, recognize_nor64_dead_bswap


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-steps", type=int, default=256)
    args = ap.parse_args()
    if not 1 <= args.max_steps <= 2048:
        raise ValueError("File-byte projection bound outside allowed range")
    (OUT / "handlers").mkdir(parents=True, exist_ok=True)
    prior, validation = read(PRIOR / "summary.json"), read(PRIOR / "validation.json")
    for path, expected in validation["outputs_sha256"].items():
        if sha(ROOT / path) != expected:
            raise ValueError("Prior validated evidence changed")
    for f in prior["helper_hashes"] + prior["dependencies"] + validation["independent_helpers"]:
        if sha(ROOT / f["path"]) != f["sha256"]:
            raise ValueError("Prior helper or dependency changed")
    source = Path(prior["source"]["path"])
    if sha(source) != prior["source"]["sha256"]:
        raise ValueError("Original fixed DLL changed")
    data = source.read_bytes()
    layout = read(CORE / "GameAssembly.dll.json")["layout"]
    state = read(PRIOR / "frontier.json")["state"]
    memory = read(PRIOR / "final-memory.json")
    frames, values = [WordTraceMemory.from_dump(n, memory[n]) for n in ("scratch", "saved_stack")]
    initial = deepcopy({"state": state, "memory_format": "disjoint_byte_spans_v1", "scratch": frames.dump(), "saved_stack": values.dump()})
    steps, handlers, seen = [], {}, set()
    for step in range(args.max_steps):
        identity = (tuple(state.values()), json.dumps([frames.dump(), values.dump()], sort_keys=True))
        if identity in seen:
            frontier = {"reason": "repeated_full_symbolic_state", "state": state}
            break
        seen.add(identity)
        target = int(state["handler_rva"], 16)
        if target not in handlers:
            graph = candidate_graph(data, layout, [target], {}, 48, 3072)
            attempts = {kind: recognize_value(graph, kind) for kind in ("constant_qword_push_v1", "frame_qword_push_v1", "stack_add64_flags_v1", "saved_cursor_push_v1", "stack_indirect_qword_store_v1")}
            attempts["context_qword_transport_v1"] = recognize_transport(graph)
            attempts["stack_nor64_flags_v1"] = recognize_nor(graph)
            attempts["stack_indirect_qword_load_v1"] = recognize_load(graph)
            attempts["saved_cursor_reset_v1"] = recognize_reset(graph)
            attempts["constant_dword_push_v1"] = recognize_push32(graph)
            attempts["stack_indirect_dword_load_v1"] = recognize_load32(graph)
            attempts["stack_nand32_flags_v1"] = recognize_nand32(graph)
            attempts["stack_add32_flags_v1"] = recognize_add32(graph)
            attempts["context_dword_transport_v1"] = recognize_context32(graph)
            attempts["stack_nand64_flags_v1"] = recognize_nand64(graph)
            attempts["stack_indirect_qword_load_lahf_v1"] = recognize_load_lahf(graph)
            attempts["constant_word_push_v1"] = recognize_push16(graph)
            attempts["stack_shr64_flags_v1"] = recognize_shr64(graph)
            attempts["stack_nor64_dead_bswap16_v1"] = recognize_nor64_dead_bswap(graph)
            supported = [v for v in attempts.values() if v["supported"]]
            if len(supported) > 1:
                raise ValueError("Ambiguous reviewed rule")
            report = {"source": prior["source"], "root_rva": hex(target), "graph": graph, "recognition": supported[0] if supported else None, "attempts": attempts}
            path = OUT / "handlers" / f"rva-{target:x}.json"
            save(path, report)
            handlers[target] = path, report
        path, report = handlers[target]
        proof = report["recognition"]
        if not proof:
            frontier = {"reason": "no_reviewed_recipe", "state": state, "handler_file": str(path.relative_to(ROOT)), "attempts": report["attempts"]}
            break
        kind, cursor, offset = proof["recipe"], int(state["source_rva"], 16), state["saved_stack_offset"]
        key = int(state["rolling_key_hex"], 16)
        width = 8 if kind == "constant_qword_push_v1" else 4 if kind == "constant_dword_push_v1" else 2 if kind == "constant_word_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1", "context_dword_transport_v1") else 0
        reads = []
        for rva, size in (([(cursor - width, width)] if width else []) + [(cursor - width - 4, 4)]):
            mapping = map_rva(layout, rva, size)
            if not mapping["file_backed"]:
                raise ValueError("Encoded source lacks original file bytes")
            raw = data[mapping["file_offset"]:mapping["file_offset"] + size]
            reads.append({"rva": hex(rva), "file_offset": hex(mapping["file_offset"]), "bytes": size, "raw_hex": raw.hex()})
        operand = int.from_bytes(bytes.fromhex(reads[0]["raw_hex"]), "little") if width else None
        word = int.from_bytes(bytes.fromhex(reads[-1]["raw_hex"]), "little")
        condition = None
        abstract_reads = []
        preconditions = None
        if kind == "stack_shr64_flags_v1":
            value, count_value = values.get(offset), values.get(offset + 8, 1)
            if value is None or count_value is None or "value_u64_hex" not in count_value:
                frontier = {"reason": "shift_source_or_count_unproven", "state": state, "count": count_value, "handler_file": str(path.relative_to(ROOT))}
                break
            raw_count = int(count_value["value_u64_hex"], 16)
            if raw_count & 63 == 0:
                frontier = {"reason": "shift_nonzero_precondition_failed", "state": state, "count": count_value}
                break
            value, flags, preconditions = symbolic_shr64(value, raw_count, step)
            new_offset = offset - 6
            condition = frame_guard(new_offset)
            if not condition["proved_taken"]:
                frontier = {"reason": "shift_stack_guard_unproven", "state": state}
                break
            result = shr64_dispatch(key, word, target)
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset + 8, "bytes": 8, "value": value, "overwritten": values.get(new_offset + 8)},
                       {"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 8, "value": flags, "overwritten": values.get(new_offset)}]
            values[new_offset + 8], values[new_offset] = value, flags
        elif kind == "constant_word_push_v1":
            new_offset = offset - 2
            condition = frame_guard(new_offset)
            if not condition["proved_taken"]:
                frontier = {"reason": "word_push_guard_unproven", "state": state}
                break
            result = push16_dispatch(key, operand, word, target)
            value = {"symbol": hex(result["decoded_value_u16"]), "value_u64_hex": hex(result["decoded_value_u16"]), "source": "decoded_file_word", "stored_bytes": 2}
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 2, "value": value, "overwritten": values.get(new_offset, 2)}]
            values.store(new_offset, 2, value)
        elif kind == "context_dword_transport_v1":
            value = values.get(offset, 4)
            if value is None:
                frontier = {"reason": "dword_context_source_unproven", "state": state}
                break
            result = context32_dispatch(key, operand, word, target)
            position = result["frame_offset_bytes"]
            effects = [{"address_domain": "scratch_base", "offset_bytes": position, "bytes": 4, "value": value, "overwritten": frames.get(position, 4)}]
            frames.store(position, 4, value)
            new_offset = offset + 4
        elif kind in ("stack_nand32_flags_v1", "stack_add32_flags_v1"):
            left, right = values.get(offset, 4), values.get(offset + 4, 4)
            new_offset = offset - 4
            condition = frame_guard(new_offset)
            if left is None or right is None or not condition["proved_taken"]:
                frontier = {"reason": "nand32_sources_or_guard_unproven", "state": state}
                break
            value, flags = scoped_binary(kind, left, right, step)
            result = nand32_dispatch(key, word, target) if kind == "stack_nand32_flags_v1" else add32_dispatch(key, word, target)
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset + 8, "bytes": 4, "value": value, "overwritten": values.get(new_offset + 8, 4)},
                       {"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 8, "value": flags, "overwritten": values.get(new_offset)}]
            values.store(new_offset + 8, 4, value)
            values.store(new_offset, 8, flags)
        elif kind == "constant_dword_push_v1":
            new_offset = offset - 4
            condition = frame_guard(new_offset)
            if not condition["proved_taken"]:
                frontier = {"reason": "dword_push_guard_unproven", "state": state}
                break
            result = push32_dispatch(key, operand, word, target)
            value = {"symbol": hex(result["decoded_value_u32"]), "value_u64_hex": hex(result["decoded_value_u32"]), "source": "decoded_file_dword", "stored_bytes": 4}
            before = values.get(new_offset, 4)
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 4, "value": value, "overwritten": before}]
            values.store(new_offset, 4, value)
        elif kind == "saved_cursor_reset_v1":
            address = values.get(offset)
            if not address or address.get("base") != "saved_stack_base":
                frontier = {"reason": "cursor_reset_source_unproven", "state": state, "value": address, "handler_file": str(path.relative_to(ROOT))}
                break
            new_offset = address["offset_bytes"]
            condition = frame_guard(new_offset)
            if not condition["proved_taken"]:
                frontier = {"reason": "cursor_reset_guard_unproven", "state": state, "value": address}
                break
            abstract_reads = [{"address_domain": "saved_stack_base", "offset_bytes": offset, "bytes": 8, "value": address}]
            result, effects = reset_dispatch(key, word, target), []
        elif kind in ("stack_add64_flags_v1", "stack_nor64_flags_v1", "stack_nand64_flags_v1", "stack_nor64_dead_bswap16_v1"):
            if not frame_guard(offset)["proved_taken"]:
                frontier = {"reason": "stack_scratch_separation_unproven", "state": state}
                break
            left, right = values.get(offset), values.get(offset + 8)
            if left is None or right is None:
                frontier = {"reason": "binary_operands_unproven", "state": state}
                break
            semantic_kind = "stack_nor64_flags_v1" if kind == "stack_nor64_dead_bswap16_v1" else kind
            value, flags = scoped_binary(semantic_kind, left, right, step)
            result = nand64_dispatch(key, word, target) if semantic_kind == "stack_nand64_flags_v1" else nor_dispatch(key, word, target) if semantic_kind == "stack_nor64_flags_v1" else fold_value(kind, key, None, word, target)
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": offset + 8, "bytes": 8, "value": value, "overwritten": right},
                       {"address_domain": "saved_stack_base", "offset_bytes": offset, "bytes": 8, "value": flags, "overwritten": left}]
            values[offset + 8], values[offset] = value, flags
            new_offset = offset
        elif kind in ("stack_indirect_qword_load_v1", "stack_indirect_qword_load_lahf_v1", "stack_indirect_dword_load_v1"):
            address = values.get(offset)
            if not address or address.get("base") != "saved_stack_base":
                frontier = {"reason": "indirect_load_address_unproven", "state": state, "address": address, "handler_file": str(path.relative_to(ROOT))}
                break
            position = address["offset_bytes"]
            load_bytes = 4 if kind == "stack_indirect_dword_load_v1" else 8
            value = values.get(position, load_bytes)
            if value is None or not frame_guard(min(offset, position))["proved_taken"]:
                frontier = {"reason": "indirect_load_range_or_source_unproven", "state": state, "address": address}
                break
            new_offset = offset + 4 if load_bytes == 4 else offset
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": load_bytes, "value": value, "overwritten": values.get(new_offset, load_bytes),
                        "load_provenance": {"address_expression": address, "source_offset_bytes": position, "bytes": load_bytes, "no_host_memory_access": True}}]
            values.store(new_offset, load_bytes, value)
            result = load32_dispatch(key, word, target) if load_bytes == 4 else load_dispatch(key, word, target)
        elif kind == "stack_indirect_qword_store_v1":
            address, value = values.get(offset), values.get(offset + 8)
            if not address or address.get("base") != "saved_stack_base" or value is None:
                frontier = {"reason": "indirect_address_or_value_unproven", "state": state, "address": address, "handler_file": str(path.relative_to(ROOT))}
                break
            position = address["offset_bytes"]
            if not frame_guard(min(offset, position))["proved_taken"]:
                frontier = {"reason": "indirect_alignment_or_separation_unproven", "state": state}
                break
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": position, "bytes": 8, "value": value, "overwritten": values.get(position), "address_expression": address}]
            values[position] = value
            result, new_offset = fold_value(kind, key, None, word, target), offset + 16
        elif kind == "context_qword_transport_v1":
            value = values.get(offset)
            if value is None:
                frontier = {"reason": "saved_source_unproven", "state": state}
                break
            result = first_context_transfer({"rolling_key_hex": hex(key), "target_rva": hex(target)}, operand, word)
            position = result["context_frame_offset"]
            result.update(stored_symbol=value["symbol"], next_target_rva=result["target_rva"])
            effects = [{"address_domain": "scratch_base", "offset_bytes": position, "bytes": 8, "value": value, "overwritten": frames.get(position)}]
            frames[position], new_offset = value, offset + 8
        else:
            new_offset = offset - 8
            condition = frame_guard(new_offset)
            if not condition["proved_taken"]:
                frontier = {"reason": "branch_not_proved_taken", "state": state, "proof": condition}
                break
            result = fold_value(kind, key, operand, word, target)
            if kind == "constant_qword_push_v1":
                value = {"symbol": result["decoded_value_hex"], "value_u64_hex": result["decoded_value_hex"], "source": "decoded_file_qword"}
            elif kind == "saved_cursor_push_v1":
                value = {"symbol": f"saved_stack_base+0x{offset:x}", "source": "symbolic_stack_address", "base": "saved_stack_base", "offset_bytes": offset}
            else:
                position = result["frame_offset_bytes"]
                loaded = frames.get(position)
                if loaded is None:
                    frontier = {"reason": "frame_source_unproven", "state": state, "frame_offset_bytes": position}
                    break
                value = {**loaded, "source": "scratch_qword_copy", "frame_offset": position}
            effects = [{"address_domain": "saved_stack_base", "offset_bytes": new_offset, "bytes": 8, "value": value, "overwritten": values.get(new_offset)}]
            values[new_offset] = value
        next_state = {"handler_rva": result["next_target_rva"], "source_rva": hex(cursor - width - 4), "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": new_offset}
        steps.append({"step": step, "recipe": kind, "input_state": state, "handler_file": str(path.relative_to(ROOT)), "handler_sha256": sha(path),
                      "source_reads": reads, "result": result, "conditional_proof": condition, "input_preconditions": preconditions, "abstract_reads": abstract_reads, "abstract_stores": effects, "output_state": next_state})
        state = next_state
    else:
        frontier = {"reason": "projection_step_bound", "state": state}
    save(OUT / "initial-state.json", initial)
    save(OUT / "steps.json", steps)
    save(OUT / "final-memory.json", {"memory_format": "disjoint_byte_spans_v1", "scratch": frames.dump(), "saved_stack": values.dump()})
    save(OUT / "frontier.json", frontier)
    unique = {(i["rva"], i["bytes"]) for _, h in handlers.values() for b in h["graph"]["blocks"] for i in b["instructions"]}
    helpers = ("flag_flow_model.py", "word_trace_memory.py", "stack_logic_model.py", "trace_memory.py", "stack_value_model.py", "context_transport_model.py", "entry_dispatch_model.py", "core_static_probe.py", "pe_byte_map.py")
    summary = {"source": prior["source"], "probe_sha256": sha(Path(__file__)),
               "memory_format": "disjoint_byte_spans_v1",
               "architecture_references": [{"url": "https://cdrdv2.intel.com/v1/dl/getContent/671199", "section": "AND Flags Affected, PDF page179 (one-based)", "document": "Intel SDM Volume2A 253666-093US September2026"},
                                           {"url": "https://cdrdv2.intel.com/v1/dl/getContent/671241", "section": "OR Flags Affected, PDF page172 (one-based)", "document": "Intel SDM Volume2B from official manual listing, retrieved2026-10-23"},
                                           {"url": "https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf", "section": "BSWAP PDF239: 16-bit destination undefined; Flags Affected None. LAHF PDF691: AH flags image, flags unchanged, x64 CPUID feature required", "document": "Intel SDM Volume2A 253666-082US December2023, retrieved2026-10-23"},
                                           {"url": "https://cdrdv2-public.intel.com/789573/252046-sdm-change-document.pdf", "section": "SAL/SAR/SHL/SHR: REX.W count mask63; zero count preserves flags, nonzero status rules", "document": "Intel SDM instruction change document, retrieved2026-10-23"}],
               "helper_hashes": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in helpers],
               "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in (PRIOR / "validation.json", PRIOR / "summary.json", PRIOR / "frontier.json", PRIOR / "final-memory.json", CORE / "GameAssembly.dll.json")],
               "projected_steps": len(steps), "recipe_counts": dict(Counter(s["recipe"] for s in steps)), "abstract_stores": sum(len(r["abstract_stores"]) for r in steps),
               "store_width_counts": dict(Counter(str(e["bytes"]) for r in steps for e in r["abstract_stores"])),
               "different_handler_roots": len(handlers), "supported_handler_roots": sum(bool(h["recognition"]) for _, h in handlers.values()),
               "different_native_instruction_addresses": len(unique), "branch_proofs": sum(bool(s["conditional_proof"]) for s in steps),
               "max_steps": args.max_steps, "frontier": frontier,
               "limits": ["Reviewed native slices and pure bitvector/file-byte algebra only; no native execution/emulation or host memory access.",
                          "All prior normal-completion, unchanged-byte, flat64bit-SS and nonwrapping stack assumptions remain conditional.",
                          "Unknown snapshots/control flags remain symbols; term simplification is not metadata or gameplay method recovery."]}
    save(OUT / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("projected_steps", "recipe_counts", "abstract_stores", "store_width_counts", "different_handler_roots", "different_native_instruction_addresses", "frontier")}))


if __name__ == "__main__":
    main()
