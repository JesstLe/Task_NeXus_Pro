"""Independently check file bytes, guarded branches and symbolic stack effects."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/core-stack"
PRIOR, CORE = OUT.parent / "core-context", OUT.parent / "core-static"
TOOLS = Path(__file__).parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "python")]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from stack_value_model import recognize_value, fold_value, frame_guard, symbolic_add64
from context_transport_model import recognize_transport, register_family
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_core_context import fold as independent_context_fold


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def independent_fold(kind, key, operand, word, target):
    def u(v, bits):
        return v % (1 << bits)
    def right(v, bits, shift):
        return u((u(v, bits) >> shift) | (u(v, bits) << (bits - shift)), bits)
    def swap(v, bits):
        return int.from_bytes(u(v, bits).to_bytes(bits // 8, "big"), "little")
    intermediate, extra = key, {}
    if kind == "constant_qword_push_v1":
        v = u(operand ^ key, 64)
        v = u((v << 1) | (v >> 63), 64)
        v = u(v + 1, 64)  # neg/dec/neg under modulo 2^64.
        value = right(swap(v, 64), 64, 1)
        extra["decoded_value_hex"] = hex(value)
        intermediate ^= value
        n = u((word ^ u(intermediate, 32)) + 1, 32) ^ 0x27700290
        n = u(-(n - 1), 32)
        n = swap(n, 32)
        n = right(-(n + 0x6b88627f), 32, 3)
    elif kind == "frame_qword_push_v1":
        slot = right(operand ^ u(key, 8), 8, 1) ^ 182
        slot = u(slot + 119, 8) ^ 199
        extra["frame_offset_bytes"] = slot
        intermediate ^= slot
        n = swap(word ^ u(intermediate, 32), 32)
        n = right(swap(n + 0x5059406b, 32), 32, 3)
    elif kind == "stack_add64_flags_v1":
        n = u((word ^ u(key, 32)) - 1, 32)
        n = u((n << 1) | (n >> 31), 32)
        n = right(u(n + 1, 32) ^ 0x137f5c72, 32, 3) ^ 0x174a2375
    elif kind == "saved_cursor_push_v1":
        n = swap(word ^ u(key, 32) ^ 0x3522628f, 32)
        n = swap(n + 0x11fe3012, 32)
        n = swap(right(n, 32, 3) + 0x0b0e3802, 32)
    elif kind == "stack_indirect_qword_store_v1":
        n = u(-(word ^ u(key, 32)) + 0x6c1c67d0, 32)
        n = u((n ^ 0x59827513) - 1, 32)
    else:
        raise ValueError(kind)
    signed = int.from_bytes(n.to_bytes(4, "little"), "little", signed=True)
    return {**extra, "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(intermediate ^ n)}


def main():
    s, steps, initial, final, frontier = [read(OUT / name) for name in ("summary.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json")]
    assert sha(TOOLS / "stack_value_probe.py") == s["probe_sha256"]
    for f in s["helper_hashes"] + s["dependencies"]:
        assert sha(ROOT / f["path"]) == f["sha256"], f
    raw = Path(s["source"]["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == s["source"]["sha256"]
    layout, _ = manual_pe(raw)
    assert layout == read(CORE / "GameAssembly.dll.json")["layout"]
    assert initial["state"] == read(PRIOR / "frontier.json")["state"]
    prior_writes = read(PRIOR / "frame-writes.json")
    assert {int(k): v["symbol"] for k, v in initial["scratch"].items()} == {r["offset"]: r["value_symbol"] for r in prior_writes}
    assert {int(k): v["symbol"] for k, v in initial["saved_stack"].items()} == {r["saved_stack_offset"]: r["symbol"] for r in read(PRIOR / "saved-stack-sources.json")}
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    # Check the exact bootstrap frame contract, not an assumed ABI alignment.
    original_core = read(CORE / "GameAssembly.dll.json")
    bootstrap = [r for b in original_core["graph"]["blocks"] for r in b["instructions"] if 0x197c555d <= int(r["rva"], 16) <= 0x197c7c6c]
    expected_frame = {0x197c555d: ("mov", "r9, rsp"), 0x197c556a: ("sub", "rsp, 0x180"), 0x197c5571: ("and", "rsp, 0xfffffffffffffff0")}
    for rva, expected in expected_frame.items():
        assert next((r["mnemonic"], r["operands"]) for r in bootstrap if int(r["rva"], 16) == rva) == expected
    bootstrap_writes = {"r9": [], "rsp": []}
    for row in bootstrap:
        i = next(decoder.disasm(bytes.fromhex(row["bytes"]), int(row["rva"], 16)))
        for reg in bootstrap_writes:
            if reg in {register_family(decoder.reg_name(n)) for n in i.regs_access()[1]}:
                bootstrap_writes[reg].append(row["rva"])
    assert bootstrap_writes == {"r9": ["0x197c555d"], "rsp": ["0x197c556a", "0x197c5571", "0x197c7c61", "0x197c7c65"]}
    paths = sorted({r["handler_file"] for r in steps} | {frontier["handler_file"]})
    unique, edges, guards, retained_flags, supported = {}, 0, 0, 0, {}
    reports = {}
    for path in paths:
        report = read(ROOT / path)
        graph, proof = report["graph"], report["recognition"]
        reports[path] = report
        for kind, expected in report["attempts"].items():
            actual = recognize_transport(graph) if kind == "context_qword_transport_v1" else recognize_value(graph, kind)
            assert expected == actual
        local = {}
        for block in graph["blocks"]:
            for row in block["instructions"]:
                rva, code = int(row["rva"], 16), bytes.fromhex(row["bytes"])
                pos = independent_offset(layout, rva, len(code))
                assert pos == int(row["file_offset"], 16) and raw[pos:pos + len(code)] == code
                assert int(row["va"], 16) == int(layout["image_base"], 16) + rva
                ins = list(decoder.disasm(code, rva))
                assert len(ins) == 1 and (ins[0].size, ins[0].mnemonic, ins[0].op_str) == (len(code), row["mnemonic"], row["operands"])
                if row["rva"] in unique:
                    assert unique[row["rva"]] == row
                unique[row["rva"]] = row
                local[row["rva"]] = ins[0]
        for edge in graph["edges"]:
            i = local[edge["from"]]
            assert i.group(cs.CS_GRP_JUMP) and i.operands[0].type == X86_OP_IMM
            assert int(edge["to"], 16) == (i.address + i.size if edge["kind"] == "conditional_fallthrough" else i.operands[0].imm)
            edges += 1
        if proof:
            supported.setdefault(proof["recipe"], report)
            selected = set(proof.get("selected_candidate_block_rvas", [b["rva"] for b in graph["blocks"]]))
            rows = [r for b in graph["blocks"] if b["rva"] in selected for r in b["instructions"]]
            for guard in proof["live_register_guards"]:
                actual = [r["rva"] for r in rows[slice(*guard["span"])] if guard["family"] in {register_family(decoder.reg_name(n)) for n in local[r["rva"]].regs_access()[1]}]
                assert actual == guard["writes"]
                guards += 1
            flag_span = proof.get("retained_flags_span")
            if flag_span and flag_span["from"]:
                start, end = [proof["checkpoints"][flag_span[k]]["index"] for k in ("from", "to")]
                assert not any(decoder.reg_name(n) in ("rflags", "eflags") for r in rows[start + 1:end] for n in local[r["rva"]].regs_access()[1])
                retained_flags += 1
    frames, values = [{int(k): v for k, v in initial[n].items()} for n in ("scratch", "saved_stack")]
    state = initial["state"]
    branch_samples, store_count, indirect = 0, 0, []
    for num, row in enumerate(steps):
        assert row["step"] == num and row["input_state"] == state
        assert sha(ROOT / row["handler_file"]) == row["handler_sha256"]
        kind, cursor, offset = row["recipe"], int(state["source_rva"], 16), state["saved_stack_offset"]
        width = 8 if kind == "constant_qword_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1") else 0
        expected_reads = ([(cursor - width, width)] if width else []) + [(cursor - width - 4, 4)]
        assert len(row["source_reads"]) == len(expected_reads)
        for item, (rva, size) in zip(row["source_reads"], expected_reads):
            pos = independent_offset(layout, rva, size)
            assert int(item["rva"], 16) == rva and int(item["file_offset"], 16) == pos and item["bytes"] == size
            assert raw[pos:pos + size].hex() == item["raw_hex"]
        operand = int.from_bytes(bytes.fromhex(row["source_reads"][0]["raw_hex"]), "little") if width else None
        word = int.from_bytes(bytes.fromhex(row["source_reads"][-1]["raw_hex"]), "little")
        key, target = int(state["rolling_key_hex"], 16), int(state["handler_rva"], 16)
        if kind == "context_qword_transport_v1":
            expected_result = independent_context_fold(key, operand, word, target)
            expected_result["next_target_rva"] = expected_result["target_rva"]
        else:
            expected_result = independent_fold(kind, key, operand, word, target)
        assert {k: row["result"][k] for k in expected_result} == expected_result
        if row["conditional_proof"]:
            assert row["conditional_proof"] == frame_guard(offset - 8)
            assert row["conditional_proof"]["proved_taken"]
            for residue in range(16):
                for high in (0x10000, 0x100000000, 0x7fff00000000):
                    saved_base = high + residue
                    frame_base = ((saved_base - 384) // 16) * 16
                    left, right = saved_base + offset - 8, frame_base + 320
                    cf, zf = int(left < right), int(left == right)
                    assert (cf, zf) == (0, 0)
                    assert left - right == row["conditional_proof"]["all_sixteen_differences_bytes"][residue]
                    branch_samples += 1
        stores = row["abstract_stores"]
        if kind == "constant_qword_push_v1":
            assert stores[0]["value"]["value_u64_hex"] == expected_result["decoded_value_hex"]
            expected_effects = [("saved_stack_base", offset - 8, stores[0]["value"])]
            next_offset = offset - 8
        elif kind == "frame_qword_push_v1":
            loaded = frames[expected_result["frame_offset_bytes"]]
            assert stores[0]["value"] == {**loaded, "source": "scratch_qword_copy", "frame_offset": expected_result["frame_offset_bytes"]}
            expected_effects = [("saved_stack_base", offset - 8, stores[0]["value"])]
            next_offset = offset - 8
        elif kind == "saved_cursor_push_v1":
            assert stores[0]["value"] == {"symbol": f"saved_stack_base+0x{offset:x}", "source": "symbolic_stack_address", "base": "saved_stack_base", "offset_bytes": offset}
            expected_effects, next_offset = [("saved_stack_base", offset - 8, stores[0]["value"])], offset - 8
        elif kind == "stack_add64_flags_v1":
            a, b = values[offset], values[offset + 8]
            actual, flags = stores[0]["value"], stores[1]["value"]
            la, lb = a.get("value_u64_hex"), b.get("value_u64_hex")
            if la == "0x0" or lb == "0x0":
                assert actual == (b if la == "0x0" else a)
                assert flags["known_arithmetic_bits"] == {"CF": 0, "OF": 0, "AF": 0}
            elif la is not None and lb is not None:
                assert int(actual["value_u64_hex"], 16) == (int(la, 16) + int(lb, 16)) % (1 << 64)
            elif a.get("base") == "saved_stack_base" or b.get("base") == "saved_stack_base":
                addr, literal = (a, int(lb, 16)) if a.get("base") else (b, int(la, 16))
                signed = int.from_bytes(literal.to_bytes(8, "little"), "little", signed=True)
                assert actual["base"] == "saved_stack_base" and actual["offset_bytes"] == addr["offset_bytes"] + signed
            else:
                assert actual["source"] == "symbolic_add64" and actual["operands"] == [a["symbol"], b["symbol"]]
            assert flags["operands"] == [a["symbol"], b["symbol"]] and flags["source"] == "pushfq_after_add64"
            expected_effects, next_offset = [("saved_stack_base", offset + 8, actual), ("saved_stack_base", offset, flags)], offset
        elif kind == "stack_indirect_qword_store_v1":
            address, value = values[offset], values[offset + 8]
            assert address["base"] == "saved_stack_base" and address["offset_bytes"] % 8 == 0
            assert stores[0]["address_proof"]["expression"] == address and stores[0]["address_proof"]["no_host_memory_access"]
            expected_effects, next_offset = [("saved_stack_base", address["offset_bytes"], value)], offset + 16
            indirect.append({"step": num, "destination_offset_bytes": address["offset_bytes"], "value_symbol": value["symbol"]})
        else:
            expected_effects, next_offset = [("scratch_base", expected_result["context_frame_offset"], values[offset])], offset + 8
            assert row["result"]["stored_symbol"] == values[offset]["symbol"]
        assert len(expected_effects) == len(stores)
        for store, (domain, position, value) in zip(stores, expected_effects):
            memory = values if domain == "saved_stack_base" else frames
            assert (store["address_domain"], store["offset_bytes"], store["bytes"], store["value"], store["overwritten"]) == (domain, position, 8, value, memory.get(position))
            # Prevent an implicit alias between separate abstract address domains.
            if domain == "saved_stack_base":
                assert position % 8 == 0 and position + 384 > 320
            else:
                assert 0 <= position <= 255
            for old in list(memory):
                if old < position + 8 and position < old + 8:
                    del memory[old]
            memory[position] = value
            store_count += 1
        state = {"handler_rva": expected_result["next_target_rva"], "source_rva": hex(cursor - width - 4), "rolling_key_hex": expected_result["rolling_key_hex"], "saved_stack_offset": next_offset}
        assert row["output_state"] == state
    assert state == frontier["state"] and frontier == s["frontier"]
    assert {"scratch": {str(k): v for k, v in frames.items()}, "saved_stack": {str(k): v for k, v in values.items()}} == final
    assert dict(Counter(r["recipe"] for r in steps)) == s["recipe_counts"] and len(steps) == s["new_projected_steps"] == 59
    # Independent formulas use different arithmetic decompositions/byte orders.
    synthetic = 0
    for kind in supported:
        if kind == "context_qword_transport_v1":
            continue
        for key in (0, 0xff, 0x80000000, 0xffffffff, 0x100000000, 0xffffffffffffffff):
            for word in (0, 1, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff):
                operands = range(256) if kind == "frame_qword_push_v1" else (0, 1, (1 << 63) - 1, 1 << 63, (1 << 64) - 1) if kind == "constant_qword_push_v1" else (None,)
                for operand in operands:
                    assert fold_value(kind, key, operand, word, 0x19000000) == independent_fold(kind, key, operand, word, 0x19000000)
                    synthetic += 1
    negatives = []
    def reject(kind, name, graph):
        result = recognize_value(graph, kind)
        assert not result["supported"], (kind, name)
        negatives.append({"recipe": kind, "name": name, "reason": result["reason"]})
    def insert(report, anchor, code, mnemonic, operands):
        graph = deepcopy(report["graph"])
        rva = report["recognition"]["checkpoints"][anchor]["instruction"]["rva"]
        for block in graph["blocks"]:
            for j, row in enumerate(block["instructions"]):
                if row["rva"] == rva:
                    block["instructions"].insert(j, {"rva": "0x70000000", "bytes": code, "mnemonic": mnemonic, "operands": operands})
                    return graph
        raise AssertionError("No anchor")
    for kind, report in supported.items():
        if kind == "context_qword_transport_v1":
            continue
        reject(kind, "extra_live_r10_write", insert(report, "word_load", "49ffca", "dec", "r10"))
        reject(kind, "unreviewed_memory", insert(report, "key_save", "488b00", "mov", "rax, qword ptr [rax]"))
        reject(kind, "extra_stack_push", insert(report, "key_save", "50", "push", "rax"))
        graph = deepcopy(report["graph"])
        graph["truncated"] = True
        reject(kind, "graph_bound", graph)
        role = report["recognition"]["checkpoints"]["word_load"]["instruction"]["rva"]
        graph = deepcopy(report["graph"])
        for block in graph["blocks"]:
            for row in block["instructions"]:
                if row["rva"] == role:
                    row["bytes"] = row["bytes"][:-2] + "00"
        reject(kind, "text_byte_mismatch", graph)
        flagspan = report["recognition"].get("retained_flags_span")
        if flagspan and flagspan["from"]:
            reject(kind, "retained_flags_changed", insert(report, flagspan["to"], "f9", "stc", ""))
    boundary = []
    for offset in (-80, -65, -64, -63, 0, 120, 144):
        expected = all(offset + 64 + residue > 0 for residue in range(16))
        assert frame_guard(offset)["proved_taken"] == expected
        boundary.append({"offset": offset, "proved_taken": expected})
    assert not frame_guard(144, allocation=400)["proved_taken"]
    # Zero identities, literal wrap, symbolic addresses and opaque values.
    scalar = lambda v: {"symbol": hex(v), "value_u64_hex": hex(v)}
    opaque = {"symbol": "opaque_snapshot"}
    for a, b in ((0, 0), (0xffffffffffffffff, 1), (1 << 63, 1 << 63)):
        value, flags = symbolic_add64(scalar(a), scalar(b), 0)
        assert int(value["value_u64_hex"], 16) == (a + b) % (1 << 64)
    assert symbolic_add64(opaque, scalar(0), 0)[0] == opaque
    assert symbolic_add64(scalar(0), opaque, 0)[0] == opaque
    for literal in (8, 0xffffffffffffffe0):
        value, _ = symbolic_add64({"symbol": "S+144", "base": "saved_stack_base", "offset_bytes": 144}, scalar(literal), 0)
        assert value["offset_bytes"] == 144 + int.from_bytes(literal.to_bytes(8, "little"), "little", signed=True)
    assert "value_u64_hex" not in symbolic_add64(opaque, {"symbol": "other"}, 0)[0]
    outputs = [OUT / n for n in ("summary.json", "initial-state.json", "steps.json", "final-memory.json", "frontier.json")] + [ROOT / p for p in paths]
    for p in outputs:
        safe_json(read(p))
    result = {"passed": True, "validator_sha256": sha(Path(__file__)),
              "independent_helpers": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in ("validate_core_static.py", "validate_core_context.py")],
              "different_native_instruction_addresses": len(unique), "relative_edge_checks_including_unselected_candidates": edges,
              "live_write_span_checks": guards, "retained_flags_span_checks": retained_flags, "bootstrap_frame_contract_writes": bootstrap_writes,
              "projected_steps": len(steps), "abstract_qword_stores": store_count, "indirect_stack_destinations": indirect,
              "conditional_branch_proofs": s["branch_proofs"], "independent_branch_address_samples": branch_samples,
              "synthetic_formula_cases": synthetic, "synthetic_negative_recognition_fixtures": negatives, "guard_boundary_cases": boundary,
              "final_state": state, "frontier_remains_unproven": True,
              "outputs_sha256": {str(p.relative_to(ROOT)): sha(p) for p in outputs},
              "limits": "Static source-byte, symbolic address and conditional algebra verification. No actual stack/memory access, game execution, native emulation, runtime reachability, full VM or gameplay/window proof."}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("outputs_sha256", "synthetic_negative_recognition_fixtures", "guard_boundary_cases")}))


if __name__ == "__main__":
    main()
