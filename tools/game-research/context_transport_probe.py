"""Extend the fixed bootstrap by guarded context-copy recipe recognition."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "core-context"
CORE = ART / "core-static"
GAME = Path(r"D:\Games\yjwj\Naraka\program")
sys.path.insert(0, str(Path(__file__).parent))
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from entry_dispatch_model import first_context_transfer
from context_transport_model import recognize_transport


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-transports", type=int, default=64)
    args = ap.parse_args()
    if not 1 <= args.max_transports <= 512:
        raise ValueError("Transport bound outside offline budget")
    (OUT / "handlers").mkdir(parents=True, exist_ok=True)
    core = read(CORE / "GameAssembly.dll.json")
    dispatch = read(CORE / "dispatch-reconstruction.json")
    original_validation = read(CORE / "validation.json")
    for name in ("GameAssembly.dll.json", "dispatch-reconstruction.json", "main-first-target.json"):
        if sha((CORE / name).read_bytes()) != original_validation["outputs_sha256"][name]:
            raise ValueError("Previously validated bootstrap changed")
    data = (GAME / core["file"]).read_bytes()
    if sha(data) != core["sha256"]:
        raise ValueError("Original core file changed")
    layout = core["layout"]
    saved = []
    for index, push in enumerate(reversed(dispatch["callee_pushes_before_seed_read"])):
        saved.append({"saved_stack_offset": index * 8, "symbol": "DIR64_load_delta" if index == 0 else f"snapshot({push['operands'] or push['mnemonic']}@{push['rva']})",
                      "push_instruction": push})
    entry = next(b for b in core["graph"]["blocks"] if int(b["rva"], 16) == layout["entry_rva"])["instructions"]
    entry_push, entry_call = entry[:2]
    if (entry_push["mnemonic"], entry_call["mnemonic"]) != ("push", "call"):
        raise ValueError("Original entry stack contract changed")
    return_rva = int(entry_call["rva"], 16) + len(bytes.fromhex(entry_call["bytes"]))
    saved.append({"saved_stack_offset": len(saved) * 8, "symbol": "entry_call_return_va(+DIR64_load_delta)",
                  "source_instruction": entry_call, "preferred_va": hex(int(layout["image_base"], 16) + return_rva), "return_rva": hex(return_rva)})
    seed32 = dispatch["entry_seed_u32"]
    saved.append({"saved_stack_offset": len(saved) * 8, "symbol": "entry_seed_sign_extended_imm32",
                  "source_instruction": entry_push, "value_u64_hex": hex(seed32 if seed32 < (1 << 31) else seed32 + (1 << 64) - (1 << 32))})
    by_offset = {r["saved_stack_offset"]: r for r in saved}
    prior = dispatch["first_context_transfer"]["known_state_at_next_target"]
    state = {"handler_rva": prior["rsi_rva"], "source_rva": prior["r10_current_rva"], "rolling_key_hex": prior["rdi_key_hex"],
             "saved_stack_offset": prior["r9_relative_to_saved_stack_start"]}
    first_check = recognize_transport(read(CORE / "main-first-target.json")["graph"])
    if not first_check["supported"]:
        raise ValueError("Known first transport no longer recognized")
    save(OUT / "prior-first-recipe.json", first_check)
    frame_writes = [{"step": "prior_first_transport", "offset": 64, "bytes": 8, "value_symbol": "DIR64_load_delta", "saved_stack_offset": 0}]
    steps, handlers, seen = [], {}, set()
    for step in range(args.max_transports):
        if tuple(state.values()) in seen:
            stop = {"reason": "repeated_static_state", "state": state}
            break
        seen.add(tuple(state.values()))
        rva = int(state["handler_rva"], 16)
        if rva not in handlers:
            graph = candidate_graph(data, layout, [rva], {}, 32, 2048)
            proof = recognize_transport(graph)
            report = {"source_file": core["file"], "source_sha256": core["sha256"], "root_rva": hex(rva), "graph": graph, "recognition": proof}
            path = OUT / "handlers" / f"rva-{rva:x}.json"
            save(path, report)
            handlers[rva] = (path, report)
        path, handler = handlers[rva]
        proof = handler["recognition"]
        if not proof["supported"]:
            stop = {"reason": "recipe_not_proven", "state": state, "handler_file": str(path.relative_to(ROOT)), "recognition": proof}
            break
        cursor = int(state["source_rva"], 16)
        byte_at, word_at = map_rva(layout, cursor - 1), map_rva(layout, cursor - 5, 4)
        if not byte_at["file_backed"] or not word_at["file_backed"]:
            stop = {"reason": "source_not_file_backed", "state": state}
            break
        operand = data[byte_at["file_offset"]]
        word = int.from_bytes(data[word_at["file_offset"]:word_at["file_offset"] + 4], "little")
        result = first_context_transfer({"rolling_key_hex": state["rolling_key_hex"], "target_rva": state["handler_rva"]}, operand, word)
        saved_value = by_offset.get(state["saved_stack_offset"])
        symbol = saved_value["symbol"] if saved_value else f"opaque_saved_stack_qword(+{state['saved_stack_offset']})"
        result["stored_symbol"] = symbol
        effect = {"step": step, "offset": result["context_frame_offset"], "bytes": 8, "value_symbol": symbol, "saved_stack_offset": state["saved_stack_offset"]}
        overlaps = [r for r in frame_writes if r["offset"] < effect["offset"] + 8 and effect["offset"] < r["offset"] + 8]
        effect["overlaps_prior_steps"] = [r["step"] for r in overlaps]
        next_state = {"handler_rva": result["target_rva"], "source_rva": hex(cursor - 5), "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": state["saved_stack_offset"] + 8}
        steps.append({"step": step, "input_state": state, "handler_file": str(path.relative_to(ROOT)), "handler_sha256": sha(path.read_bytes()),
                      "operand": {"rva": hex(cursor - 1), "file_offset": hex(byte_at["file_offset"]), "raw_hex": bytes([operand]).hex()},
                      "word": {"rva": hex(cursor - 5), "file_offset": hex(word_at["file_offset"]), "raw_hex": word.to_bytes(4, "little").hex()},
                      "result": result, "frame_write": effect, "output_state": next_state})
        frame_writes.append(effect)
        state = next_state
    else:
        stop = {"reason": "transport_bound", "state": state}
    save(OUT / "transport-steps.json", steps)
    save(OUT / "frame-writes.json", frame_writes)
    save(OUT / "saved-stack-sources.json", saved)
    save(OUT / "frontier.json", stop)
    unique_instructions = {(int(i["rva"], 16), i["bytes"]) for _, report in handlers.values() for b in report["graph"]["blocks"] for i in b["instructions"]}
    known_copied = {r["saved_stack_offset"] for r in frame_writes} & set(by_offset)
    helpers = ["context_transport_model.py", "core_static_probe.py", "pe_byte_map.py", "entry_dispatch_model.py"]
    summary = {"probe_sha256": sha(Path(__file__).read_bytes()), "helper_hashes": [{"path": str(Path(__file__).with_name(n).relative_to(ROOT)), "sha256": sha(Path(__file__).with_name(n).read_bytes())} for n in helpers],
               "source": {"path": str(GAME / core["file"]), "sha256": core["sha256"]},
               "dependencies": [{"path": str((CORE / n).relative_to(ROOT)), "sha256": sha((CORE / n).read_bytes())} for n in ("GameAssembly.dll.json", "dispatch-reconstruction.json", "validation.json", "main-first-target.json")],
               "known_first_recipe_supported": first_check["supported"], "new_transport_steps": len(steps), "total_frame_writes_with_prior": len(frame_writes),
               "distinct_handler_roots_inspected": len(handlers), "distinct_native_instruction_addresses": len(unique_instructions),
               "supported_handler_roots": sum(r["recognition"]["supported"] for _, r in handlers.values()),
               "known_saved_stack_sources": len(saved), "known_saved_sources_copied": len(known_copied), "uncopied_known_offsets": sorted(set(by_offset) - known_copied),
               "native_initial_save_pushes": len(dispatch["callee_pushes_before_seed_read"]),
               "frame_offsets": [r["offset"] for r in frame_writes], "overlapping_frame_writes": sum(bool(r.get("overlaps_prior_steps")) for r in frame_writes),
               "frontier": stop, "max_transports": args.max_transports,
               "limits": ["Static native-slice recognition and file-byte folding only; no DLL loading/execution or emulation.",
                          "Unknown saved CPU/stack values remain symbols; no host memory read/write is performed.",
                          "Data bytes are modeled as the original file bytes under prior relocation assumptions, not observed runtime pages.",
                          "One exact recipe family, not full VM/opcode semantics, metadata reader or gameplay method recovery.",
                          "Assumes normal completion and unchanged native/file-stream bytes; no runtime reachability or platform mitigation compatibility proved."]}
    save(OUT / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("new_transport_steps", "supported_handler_roots", "distinct_handler_roots_inspected", "distinct_native_instruction_addresses", "known_saved_sources_copied", "uncopied_known_offsets", "frame_offsets", "overlapping_frame_writes", "frontier")}))


if __name__ == "__main__":
    main()
