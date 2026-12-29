"""Audit one flag predicate and both alignment paths using file data only."""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
sys.path.insert(0, str(TOOLS))
from trace_memory import SymbolicMemory, extract
from stack_logic_model import term, from_term
from stack_value_model import fold_value
from pe_byte_map import map_rva
from core_static_probe import candidate_graph

OUT = ROOT / "artifacts/game-research/core-flags"
PRIOR = ROOT / "artifacts/game-research/core-logic"


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def clip(start, cell, low, high, destination):
    a, b = max(start, low), min(start + cell["bytes"], high)
    if a >= b:
        return None
    value = deepcopy(cell["value"]) if a == start and b == start + cell["bytes"] else from_term(
        extract(term(cell["value"]), (a - start) * 8, (b - a) * 8),
        f"copied_range({a:+#x},{b-a}B)", "bounded_frame_copy")
    return destination + a - low, {"bytes": b - a, "value": value}


def relocate_positive_frame(snapshot, displacement=64, count=256):
    """Known nonnegative frame bytes only; unknown copied bytes erase knowledge.

    The original physical bytes remain at old_offset+displacement. The lower
    destination then receives the original source interval. This uses an
    immutable snapshot, valid here because forward dest<src cannot clobber a
    source before it is read. Negative transient push slots are out of scope.
    """
    if displacement <= 0 or count <= 0:
        raise ValueError("Only reviewed forward lower-address copy")
    old = SymbolicMemory.from_dump("old_scratch", snapshot)
    if any(k < 0 for k in old.cells):
        raise ValueError("Negative transient slots require a separate proof")
    result = SymbolicMemory("new_scratch")
    for start, cell in old.cells.items():
        physical = start + displacement
        # Keep the physical tail beyond the overwritten destination interval.
        kept = clip(physical, cell, count, max(count, physical + cell["bytes"]), count)
        if kept:
            result.cells[kept[0]] = kept[1]
    for start, cell in old.cells.items():
        copied = clip(start, cell, 0, count, 0)
        if copied:
            result.cells[copied[0]] = copied[1]
    result.audit()
    return result.dump()


REPAIR = [
    ("0x198a0f98", [("mov", "rbp, rsp"), ("movabs", "rcx, 0x100"), ("mov", "r11w, 0x3092"),
                    ("lea", "r11, [r9 + riz - 0x80]"), ("test", "r12, 0x270f0e2d"),
                    ("and", "r11, 0xfffffffffffffff0"), ("cmc", ""), ("sub", "r11, rcx"), ("jmp", "0x1982a0e1")]),
    ("0x1982a0e1", [("mov", "rsp, r11"), ("jmp", "0x1984e4d7")]),
    ("0x1984e4d7", [("push", "rdi"), ("movsxd", "rdi, esi"), ("jmp", "0x19891171")]),
    ("0x19891171", [("push", "rsi"), ("movsxd", "rsi, r13d"), ("movsx", "esi, r8w"),
                    ("pushfq", ""), ("mov", "rsi, rbp"), ("mov", "rdi, r11"), ("jmp", "0x1988a7fd")]),
    ("0x1988a7fd", [("cld", ""), ("jmp", "0x1988e9dd")]),
    ("0x1988e9dd", [("rep movsb", "byte ptr [rdi], byte ptr [rsi]"), ("shrd", "si, cx, 0xc4"),
                    ("popfq", ""), ("jmp", "0x197d2346")]),
    ("0x197d2346", [("pop", "rsi"), ("setne", "dil"), ("movzx", "rdi, cx"), ("pop", "rdi"), ("jmp", "0x198c3d67")]),
    ("0x198c3d67", [("push", "rsi"), ("ret", "")]),
]


def main():
    summary = read(OUT / "summary.json")
    source = Path(summary["source"]["path"])
    if sha(source) != summary["source"]["sha256"]:
        raise ValueError("Original bytes changed")
    for item in summary["helper_hashes"] + summary["dependencies"]:
        if sha(ROOT / item["path"]) != item["sha256"]:
            raise ValueError("Input dependency changed")
    prior_initial, prior_steps = read(PRIOR / "initial-state.json"), read(PRIOR / "steps.json")
    saved = SymbolicMemory.from_dump("saved_stack_base", prior_initial["saved_stack"])
    chain = []
    for row in prior_steps:
        if row["step"] in (19, 21, 25):
            pos = row["input_state"]["saved_stack_offset"]
            chain.append({"stage": 18, "step": row["step"], "recipe": row["recipe"],
                          "handler_file": row["handler_file"], "input_offset_bytes": pos,
                          "operands": [saved.get(pos, 4), saved.get(pos + 4, 4)],
                          "result": row["abstract_stores"][0]["value"], "flags": row["abstract_stores"][1]["value"]})
        for e in row["abstract_stores"]:
            if e["address_domain"] == "saved_stack_base":
                saved.store(e["offset_bytes"], e["bytes"], e["value"])
    assert len(chain) == 3 and chain[0]["operands"][0] == chain[0]["operands"][1]
    assert term(chain[1]["operands"][0]) == term(chain[0]["result"])
    assert chain[1]["operands"][1]["value_u64_hex"] == "0x1"
    assert all(term(v) == term(chain[1]["result"]) for v in chain[2]["operands"])
    shifts = [r for r in read(OUT / "steps.json") if r["recipe"] == "stack_shr64_flags_v1"]
    assert len(shifts) == 1
    value = shifts[0]["abstract_stores"][0]["value"]
    expected = {"op": "extract", "arg": {"op": "not", "arg": {"op": "opaque", "symbol": chain[2]["flags"]["symbol"]}}, "lsb": 6, "bits": 1}
    assert term(value) == expected
    predicate = {"input_term": term(chain[0]["operands"][0]), "prior_steps": chain,
                 "integer_width_bits": 32, "algebra": ["NAND32(X,X)=~X", "ADD32(~X,1)=-X", "NAND32(-X,-X)=X-1"],
                 "flag_definition": "ZF is 1 iff the 32-bit result X-1 is zero",
                 "extracted_value": value, "producer_stage": 19, "producer_step": shifts[0]["step"],
                 "equivalent_boolean": "X != 1", "boolean_values": [0, 1],
                 "limits": "Conditional data equality only. X remains the low32 snapshot at RDX push 0x197c549a, not a named ABI parameter; branch consumer and gameplay meaning unknown."}

    frontier = read(OUT / "frontier.json")
    state = frontier["state"]
    assert frontier["reason"] == "branch_not_proved_taken" and state["handler_rva"] == "0x1984a1cc"
    handler_path = OUT / "handlers/rva-1984a1cc.json"
    handler = read(handler_path)
    assert handler["recognition"]["recipe"] == "frame_qword_push_v1"
    blocks = {b["rva"]: b["instructions"] for b in handler["graph"]["blocks"]}
    repair_rows = []
    for rva, pattern in REPAIR:
        rows = blocks[rva]
        assert [(r["mnemonic"], r["operands"]) for r in rows] == pattern, rva
        repair_rows.extend(rows)
    ja = next(r for b in blocks.values() for r in b if r["rva"] == "0x198a0f92")
    assert (ja["mnemonic"], ja["operands"]) == ("ja", "0x198c3d67")
    layout = read(ROOT / "artifacts/game-research/core-static/GameAssembly.dll.json")["layout"]
    raw = source.read_bytes()
    cursor = int(state["source_rva"], 16)
    reads = []
    for rva, size in ((cursor - 1, 1), (cursor - 5, 4)):
        mapped = map_rva(layout, rva, size)
        assert mapped["file_backed"]
        pos = mapped["file_offset"]
        reads.append({"rva": hex(rva), "file_offset": hex(pos), "bytes": size, "raw_hex": raw[pos:pos+size].hex()})
    numbers = [int.from_bytes(bytes.fromhex(r["raw_hex"]), "little") for r in reads]
    result = fold_value("frame_qword_push_v1", int(state["rolling_key_hex"], 16), *numbers, int(state["handler_rva"], 16))
    final = read(OUT / "final-memory.json")
    frame = SymbolicMemory.from_dump("scratch_base", final["scratch"])
    stack = SymbolicMemory.from_dump("saved_stack_base", final["saved_stack"])
    value = frame.get(result["frame_offset_bytes"])
    assert value is not None
    new_offset = state["saved_stack_offset"] - 8
    assert new_offset == -64
    stack.store(new_offset, 8, value)
    next_state = {"handler_rva": result["next_target_rva"], "source_rva": hex(cursor-5),
                  "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": new_offset}
    branches = []
    for residue in range(16):
        old_f = -384 - residue
        taken = new_offset > old_f + 320
        new_f = old_f if taken else ((new_offset - 128) // 16) * 16 - 256
        assert new_f == (old_f if residue else -448)
        branches.append({"S_mod16": residue, "old_F_offset_from_S": old_f,
                         "comparison_difference_bytes": new_offset - old_f - 320,
                         "CF": 0, "ZF": int(residue == 0), "JA_taken": taken,
                         "new_F_offset_from_S": new_f,
                         "path": "direct_dispatch" if taken else "forward_256B_frame_copy"})
    boundary = {"input_state": state, "handler_file": str(handler_path.relative_to(ROOT)),
                "source_reads": reads, "prefix_result": result, "prefix_stack_store": {"offset_bytes": new_offset, "bytes": 8, "value": value},
                "conditional_next_state": next_state, "branch_instruction": ja, "alignment_cases": branches,
                "repair_native_instructions": repair_rows,
                "repair_postconditions": {"new_F": "align_down(R9-128,16)-256", "boundary_case": "S%16=0: oldF=S-384; newF=S-448",
                    "copy_source": "oldF+[0,256)", "copy_destination": "newF+[0,256)", "copy_bytes": 256,
                    "direction": "forward after CLD", "overlap": "dest=source-64, each unread source is above all previous destinations",
                    "preserved": ["R9", "R10", "RDI rolling key via balanced push/pop", "RSI target via balanced push/pop"],
                    "end_RSP": "newF after paired saves and push RSI / RET",
                    "transient_push_slots": ["newF-8: key", "newF-16: target", "newF-24: PUSHFQ image"],
                    "flags": "PUSHFQ before CLD / POPFQ after copy; full privileged/control RFLAGS not modeled"},
                "copied_positive_frame": relocate_positive_frame(final["scratch"]),
                "saved_stack_after_prefix": stack.dump(),
                "scope": "One reviewed prefix plus conditional branch/copy postconditions. Positive scratch projection excludes transient negative slots and all unknown surrounding native memory; this is not a complete resumable native state.",
                "next_work": "Continue both geometry classes with explicit F/S residue, rather than reuse the old unchanged-frame JA contract."}
    next_path = OUT / "conditional-next-handler.json"
    next_graph = candidate_graph(raw, layout, [int(next_state["handler_rva"], 16)], {}, 48, 3072)
    next_report = {"source": summary["source"], "root_rva": next_state["handler_rva"], "graph": next_graph,
                   "recognition": None, "attempts": {},
                   "scope": "Bounded original-byte graph for the next conditional target; no rule or post-relocation continuation asserted."}
    next_path.write_text(json.dumps(next_report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    boundary["conditional_next_handler_file"] = str(next_path.relative_to(ROOT))
    dependencies = [PRIOR / n for n in ("validation.json", "initial-state.json", "steps.json")] + [OUT / n for n in ("summary.json", "steps.json", "final-memory.json", "frontier.json")] + [handler_path, next_path, Path(__file__), TOOLS / "trace_memory.py", TOOLS / "stack_logic_model.py", TOOLS / "stack_value_model.py", TOOLS / "pe_byte_map.py", TOOLS / "core_static_probe.py"]
    report = {"source": summary["source"], "dependencies": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for p in dependencies],
              "predicate": predicate, "boundary": boundary,
              "limits": "Static file bytes and pure integer/byte dictionary algebra only, not DLL execution, instruction emulation or game proof."}
    (OUT / "predicate-boundary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"predicate": predicate["equivalent_boolean"], "boundary_cases": len(branches), "repair_instructions": len(repair_rows), "next_state_conditional": next_state}))


if __name__ == "__main__":
    main()
