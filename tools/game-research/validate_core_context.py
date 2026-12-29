"""Concentrated source-byte, transport algebra and reject-on-unknown checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/core-context"
CORE = OUT.parent / "core-static"
TOOLS = Path(__file__).parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "python")]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from context_transport_model import recognize_transport, register_family
from entry_dispatch_model import first_context_transfer
from validate_core_static import manual_pe, independent_offset, safe_json


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fold(key, operand, word, target):
    # Explicit width conversions; independent of the production helper's masks.
    def u(n, bits):
        return n % (1 << bits)
    def rotate(n, bits, shift):
        shift %= bits
        return u((u(n, bits) << shift) | (u(n, bits) >> (bits - shift)), bits)
    slot = rotate(rotate(operand ^ (key % 256), 8, 7) ^ 14, 8, 1)
    slot = u(slot + 239, 8)
    next_key = (key // 256) * 256 + ((key % 256) ^ slot)
    n = u(~(word ^ u(next_key, 32)), 32)
    n = u(n + 197872888, 32)
    n = int.from_bytes(n.to_bytes(4, "big"), "little")
    n = u(~n, 32)
    signed = int.from_bytes(n.to_bytes(4, "little"), "little", signed=True)
    return {"context_frame_offset": slot, "store_bytes": 8, "key_after_operand": hex(next_key),
            "decoded_u32": n, "signed_offset": signed, "target_rva": hex(target + signed),
            "rolling_key_hex": hex(next_key ^ n)}


def main():
    summary = read(OUT / "summary.json")
    assert sha(TOOLS / "context_transport_probe.py") == summary["probe_sha256"]
    for f in summary["helper_hashes"] + summary["dependencies"]:
        assert sha(ROOT / f["path"]) == f["sha256"], f
    raw = Path(summary["source"]["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == summary["source"]["sha256"]
    layout, _ = manual_pe(raw)
    assert layout == read(CORE / "GameAssembly.dll.json")["layout"]
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    steps, writes, saved = [read(OUT / n) for n in ("transport-steps.json", "frame-writes.json", "saved-stack-sources.json")]
    frontier = read(OUT / "frontier.json")
    paths = sorted({s["handler_file"] for s in steps} | {frontier["handler_file"]})
    graphs = [(p, read(ROOT / p)) for p in paths]
    prior_graph = read(CORE / "main-first-target.json")["graph"]
    prior_proof = recognize_transport(prior_graph)
    assert prior_proof["supported"] and prior_proof == read(OUT / "prior-first-recipe.json")
    original_rows, edge_count, guard_count, forms = {}, 0, 0, Counter()
    for name, report in graphs + [("prior", {"graph": prior_graph, "recognition": prior_proof})]:
        graph = report["graph"]
        proof = recognize_transport(graph)
        assert proof == report["recognition"], name
        local = {}
        for block in graph["blocks"]:
            for row in block["instructions"]:
                rva = int(row["rva"], 16)
                code = bytes.fromhex(row["bytes"])
                pos = independent_offset(layout, rva, len(code))
                assert pos is not None and int(row["file_offset"], 16) == pos
                assert raw[pos:pos + len(code)] == code
                ins = next(decoder.disasm(code, rva))
                assert (ins.size, ins.mnemonic, ins.op_str) == (len(code), row["mnemonic"], row["operands"])
                assert int(row["va"], 16) == int(layout["image_base"], 16) + rva
                if rva in original_rows:
                    assert original_rows[rva] == row
                original_rows[rva] = row
                local[row["rva"]] = ins
        for edge in graph["edges"]:
            ins = local[edge["from"]]
            assert ins.group(cs.CS_GRP_JUMP) or ins.group(cs.CS_GRP_CALL)
            assert len(ins.operands) == 1 and ins.operands[0].type == X86_OP_IMM
            expected = ins.address + ins.size if edge["kind"] == "conditional_fallthrough" else ins.operands[0].imm
            assert expected == int(edge["to"], 16), edge
            edge_count += 1
        if proof["supported"]:
            forms[proof["dispatch_form"]] += 1
            flat = [r for b in graph["blocks"] for r in b["instructions"]]
            # Recheck every retained live-write span from fresh Capstone output.
            for guard in proof["live_register_guards"]:
                actual = []
                for row in flat[guard["span"][0]:guard["span"][1]]:
                    families = {register_family(decoder.reg_name(r)) for r in local[row["rva"]].regs_access()[1]}
                    if guard["family"] in families:
                        actual.append(row["rva"])
                assert actual == guard["writes"]
                guard_count += 1
    dispatch = read(CORE / "dispatch-reconstruction.json")
    assert [r["push_instruction"] for r in saved[:17]] == list(reversed(dispatch["callee_pushes_before_seed_read"]))
    assert [r["saved_stack_offset"] for r in saved] == list(range(0, 152, 8))
    call, push = saved[17]["source_instruction"], saved[18]["source_instruction"]
    entry = read(CORE / "GameAssembly.dll.json")["graph"]["blocks"][0]["instructions"]
    assert (push, call) == (entry[0], entry[1])
    return_rva = int(call["rva"], 16) + 5
    assert saved[17]["return_rva"] == hex(return_rva)
    assert saved[17]["preferred_va"] == hex(int(layout["image_base"], 16) + return_rva)
    seed_signed = int.from_bytes(bytes.fromhex(push["bytes"])[1:], "little", signed=True)
    assert int(saved[18]["value_u64_hex"], 16) == seed_signed % (1 << 64)
    prior = dispatch["first_context_transfer"]["known_state_at_next_target"]
    expected_state = {"handler_rva": prior["rsi_rva"], "source_rva": prior["r10_current_rva"],
                      "rolling_key_hex": prior["rdi_key_hex"], "saved_stack_offset": 8}
    assert writes[0] == {"step": "prior_first_transport", "offset": 64, "bytes": 8, "value_symbol": "DIR64_load_delta", "saved_stack_offset": 0}
    by_offset = {r["saved_stack_offset"]: r for r in saved}
    for num, s in enumerate(steps):
        assert s["step"] == num and s["input_state"] == expected_state
        assert sha(ROOT / s["handler_file"]) == s["handler_sha256"]
        cursor = int(expected_state["source_rva"], 16)
        operand, word = s["operand"], s["word"]
        for item, rva, size in ((operand, cursor - 1, 1), (word, cursor - 5, 4)):
            pos = independent_offset(layout, rva, size)
            assert int(item["rva"], 16) == rva and int(item["file_offset"], 16) == pos
            assert raw[pos:pos + size].hex() == item["raw_hex"]
        result = fold(int(expected_state["rolling_key_hex"], 16), int(operand["raw_hex"], 16),
                      int.from_bytes(bytes.fromhex(word["raw_hex"]), "little"), int(expected_state["handler_rva"], 16))
        assert {k: s["result"][k] for k in result} == result
        effect = s["frame_write"]
        assert effect == writes[num + 1]
        assert effect["saved_stack_offset"] == expected_state["saved_stack_offset"]
        assert effect["value_symbol"] == by_offset[effect["saved_stack_offset"]]["symbol"] == s["result"]["stored_symbol"]
        assert effect["offset"] == result["context_frame_offset"] and effect["bytes"] == 8
        overlaps = [r["step"] for r in writes[:num + 1] if r["offset"] < effect["offset"] + 8 and effect["offset"] < r["offset"] + 8]
        assert effect["overlaps_prior_steps"] == overlaps == []
        expected_state = {"handler_rva": result["target_rva"], "source_rva": hex(cursor - 5),
                          "rolling_key_hex": result["rolling_key_hex"], "saved_stack_offset": (num + 2) * 8}
        assert s["output_state"] == expected_state
    assert frontier == summary["frontier"] and frontier["state"] == expected_state
    assert frontier["recognition"]["reason"] == "unmodeled_call_or_conditional_edge"
    assert len(steps) == 18 and len(writes) == len(saved) == 19
    assert summary["known_saved_sources_copied"] == 19 and summary["uncopied_known_offsets"] == []
    assert all(r["offset"] % 8 == 0 and 0 <= r["offset"] <= 384 - 8 for r in writes)
    synthetic_count = 0
    for key in (0, 0xff, 0x80000000, 0xffffffff, 0xffffffffffffffff):
        for operand in range(256):
            for word in (0, 1, 0x7fffffff, 0x80000000, 0xffffffff):
                result = fold(key, operand, word, 0x18000000)
                actual = first_context_transfer({"rolling_key_hex": hex(key), "target_rva": "0x18000000"}, operand, word)
                assert {k: actual[k] for k in result} == result
                synthetic_count += 1
    negative = []
    def reject(name, graph):
        result = recognize_transport(graph)
        assert not result["supported"], name
        negative.append({"name": name, "rejection": result["reason"]})
    def insert(name, code, mnemonic, operands, anchor):
        graph = deepcopy(prior_graph)
        anchor_rva = prior_proof["checkpoints"][anchor]["instruction"]["rva"]
        for block in graph["blocks"]:
            at = next((n for n, row in enumerate(block["instructions"]) if row["rva"] == anchor_rva), None)
            if at is not None:
                block["instructions"].insert(at, {"rva": "0x7fff0000", "bytes": code, "mnemonic": mnemonic, "operands": operands})
                break
        reject(name, graph)
    for family, code, operands, anchor in [("r9", "49ffc1", "r9", "operand_pointer"), ("r10", "49ffca", "r10", "operand_pointer"),
                                           ("rsp", "48ffc4", "rsp", "operand_pointer"), ("rsi", "48ffc6", "rsi", "operand_pointer"),
                                           ("rbx", "48ffc3", "rbx", "frame_store"), ("rdx", "48ffc2", "rdx", "frame_store"),
                                           ("rbp", "48ffc5", "rbp", "word_xor"), ("rdi", "48ffc7", "rdi", "key_save")]:
        insert("unexpected_live_write_" + family, code, "inc" if family != "r10" else "dec", operands, anchor)
    insert("unmodeled_memory_read", "488b00", "mov", "rax, qword ptr [rax]", "operand_pointer")
    insert("extra_stack_push", "50", "push", "rax", "operand_pointer")
    insert("potential_divide_exception", "48f7f1", "div", "rcx", "operand_pointer")
    graph = deepcopy(prior_graph)
    graph["truncated"] = True
    reject("native_bound", graph)
    graph = deepcopy(prior_graph)
    graph["edges"].append({"from": "0x1", "to": "0x2", "kind": "conditional_taken"})
    reject("conditional_edge", graph)
    graph = deepcopy(prior_graph)
    row_rva = prior_proof["checkpoints"]["operand_add"]["instruction"]["rva"]
    for block in graph["blocks"]:
        for row in block["instructions"]:
            if row["rva"] == row_rva:
                row["bytes"] = "80c2ee"
    reject("display_text_does_not_match_bytes", graph)
    graph = deepcopy(prior_graph)
    for block in graph["blocks"]:
        block["instructions"] = [r for r in block["instructions"] if r["rva"] != row_rva]
    reject("missing_transform", graph)
    for path in [OUT / "summary.json", OUT / "transport-steps.json", OUT / "saved-stack-sources.json", OUT / "frame-writes.json", OUT / "frontier.json"]:
        safe_json(read(path))
    outputs = [OUT / n for n in ("summary.json", "transport-steps.json", "saved-stack-sources.json", "frame-writes.json", "frontier.json", "prior-first-recipe.json")]
    outputs += [ROOT / p for p in paths]
    result = {"passed": True, "validator_sha256": sha(Path(__file__)), "independent_pe_reader_sha256": sha(TOOLS / "validate_core_static.py"),
              "source_sha256": summary["source"]["sha256"], "different_native_instruction_addresses_with_prior": len(original_rows),
              "relative_transfer_checks": edge_count, "live_write_span_checks": guard_count, "dispatch_forms_with_prior": dict(forms),
              "new_file_byte_transports": len(steps), "total_saved_source_frame_writes": len(writes), "synthetic_width_cases": synthetic_count,
              "negative_recognition_fixtures": negative, "frontier_remains_unproven": True,
              "outputs_sha256": {str(p.relative_to(ROOT)): sha(p) for p in outputs},
              "limits": "Source byte and conditional algebra checks only. Fixtures are synthetic safety checks. No game/DLL execution, emulation, runtime reachability or gameplay/window validation."}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("outputs_sha256", "negative_recognition_fixtures")}))


if __name__ == "__main__":
    main()
