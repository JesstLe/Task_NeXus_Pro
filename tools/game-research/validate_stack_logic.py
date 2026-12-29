"""Independent source-byte, bitvector and byte-shadow checks; no native runtime."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT, PRIOR = ROOT / "artifacts/game-research/core-logic", ROOT / "artifacts/game-research/core-stack"
TOOLS = Path(__file__).parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "python")]
import capstone as cs
from capstone.x86 import X86_OP_IMM
import stack_logic_model as logic
from trace_memory import SymbolicMemory, extract, concatenate
from context_transport_model import recognize_transport, register_family
from stack_value_model import recognize_value, frame_guard
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_stack_values import independent_fold as old_fold
from validate_core_context import fold as context_fold

READERS = {"stack_nor64_flags_v1": logic.recognize_nor, "stack_indirect_qword_load_v1": logic.recognize_load,
           "saved_cursor_reset_v1": logic.recognize_reset, "constant_dword_push_v1": logic.recognize_push32,
           "stack_indirect_dword_load_v1": logic.recognize_load32, "stack_nand32_flags_v1": logic.recognize_nand32,
           "stack_add32_flags_v1": logic.recognize_add32, "context_dword_transport_v1": logic.recognize_context32}
DISPATCH = {"stack_nor64_flags_v1": logic.nor_dispatch, "stack_indirect_qword_load_v1": logic.load_dispatch,
            "saved_cursor_reset_v1": logic.reset_dispatch, "constant_dword_push_v1": logic.push32_dispatch,
            "stack_indirect_dword_load_v1": logic.load32_dispatch, "stack_nand32_flags_v1": logic.nand32_dispatch,
            "stack_add32_flags_v1": logic.add32_dispatch, "context_dword_transport_v1": logic.context32_dispatch}
M64 = (1 << 64) - 1


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def formula(kind, key, operand, word, target):
    u = lambda n, bits=32: n % (1 << bits)
    def left(n, bits, shift):
        text = f"{u(n, bits):0{bits}b}"
        return int(text[shift:] + text[:shift], 2)
    if kind not in READERS:
        if kind == "context_qword_transport_v1":
            r = context_fold(key, operand, word, target)
            r["next_target_rva"] = r["target_rva"]
            return r
        return old_fold(kind, key, operand, word, target)
    extra, intermediate = {}, key
    if kind == "constant_dword_push_v1":
        # not/dec/neg/not simplifies to -3-(raw xor key) modulo 2^32.
        value = u(-3 - (operand ^ u(key)) + 0x58037221)
        value = u(left(value, 32, 1) + 0x20227bd0)
        intermediate ^= value
        n = u(-u((word ^ u(intermediate)) + 1) - 2) ^ 0x513e0a72
        extra = {"decoded_value_u32": value, "key_after_operand_hex": hex(intermediate)}
    elif kind == "stack_nor64_flags_v1":
        n = left(~(word ^ u(key)) - 0x798c63d1, 32, 29)
        n = u(n + 0x2f29438e)
    elif kind == "stack_indirect_qword_load_v1":
        n = u(left(left(word ^ u(key), 32, 1) - 1, 32, 2) + 1)
    elif kind == "saved_cursor_reset_v1":
        n = left(~left((word ^ u(key)) + 0x29896f60, 32, 1), 32, 2)
    elif kind == "stack_indirect_dword_load_v1":
        n = left(u(left(word ^ u(key), 32, 1) - 1) ^ 0x3d276aa0, 32, 2)
    elif kind == "stack_nand32_flags_v1":
        n = left(0x334b453d + 1 - (word ^ u(key)), 32, 1) ^ 0x2f2b0a55
    elif kind == "stack_add32_flags_v1":
        n = left((word ^ u(key)) - 0x7f98594b, 32, 29)
        n = u(~u(n + 0x1e1b0806) + 0x5ea8524a)
    else:
        slot = left(operand ^ u(key, 8), 8, 1)
        slot = u(slot + 246, 8) ^ 86
        slot = u(187 - slot, 8) ^ 181
        slot = left(slot, 8, 7)
        intermediate ^= slot
        n = int.from_bytes((word ^ u(intermediate)).to_bytes(4, "big"), "little")
        n = left(-((u(-n - 0x205a3de1)) ^ 0x42992d95), 32, 31)
        extra = {"frame_offset_bytes": slot, "key_after_operand_hex": hex(intermediate)}
    signed = int.from_bytes(n.to_bytes(4, "little"), "little", signed=True)
    return {**extra, "decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(intermediate ^ n)}


def random_word(label, env):
    return env.setdefault(label, int.from_bytes(hashlib.sha256((str(env["seed"]) + label).encode()).digest()[:8], "little"))


def evaluate(t, env):
    op = t["op"]
    if op == "const":
        return int(t["hex"], 16)
    if op == "address":
        assert t["base"] == "saved_stack_base"
        return (env["S"] + t["offset_bytes"]) & M64
    if op == "opaque":
        return random_word(t["symbol"], env)
    if op == "not":
        return ~evaluate(t["arg"], env) & M64
    if op in ("or", "and", "add"):
        a, b = [evaluate(n, env) for n in t["args"]]
        return (a | b) if op == "or" else (a & b) if op == "and" else ((a + b) & M64)
    if op == "extract":
        return (evaluate(t["arg"], env) >> t["lsb"]) & ((1 << t["bits"]) - 1)
    if op == "concat_le":
        result, at = 0, 0
        for p in t["parts"]:
            result |= (evaluate(p["term"], env) & ((1 << p["bits"]) - 1)) << at
            at += p["bits"]
        assert at <= 64
        return result
    raise AssertionError(op)


def value_number(value, env):
    if "term" in value:
        return evaluate(value["term"], env)
    if "value_u64_hex" in value:
        return int(value["value_u64_hex"], 16)
    if value.get("base") == "saved_stack_base":
        return (env["S"] + value["offset_bytes"]) & M64
    return random_word(value["symbol"], env)


def shadow_read(memory, offset, size):
    if any(offset + j not in memory for j in range(size)):
        return None
    return int.from_bytes(bytes(memory[offset + j] for j in range(size)), "little")


def shadow_store(memory, offset, size, value):
    for j, n in enumerate((value % (1 << (size * 8))).to_bytes(size, "little")):
        memory[offset + j] = n


def flag_word(record, op, a, b, result, bits, env):
    mask = (1 << bits) - 1
    known = {"CF": int(a + b > mask), "OF": int(bool((~(a ^ b) & (a ^ result)) & (1 << (bits - 1)))),
             "AF": int(bool((a ^ b ^ result) & 16)), "SF": (result >> (bits - 1)) & 1,
             "ZF": int(result == 0), "PF": int((result & 255).bit_count() % 2 == 0)}
    if op == "logical":
        known["CF"], known["OF"] = 0, 0
        del known["AF"]
        assert record["undefined_arithmetic_bits"] == ["AF"]
    for name, expected in record["known_arithmetic_bits"].items():
        assert known[name] == expected
    value = random_word(record["symbol"], env)
    for name, bit in {"CF": 0, "PF": 2, "AF": 4, "ZF": 6, "SF": 7, "OF": 11}.items():
        if name in known:
            value = (value & ~(1 << bit)) | (known[name] << bit)
    env[record["symbol"]] = value
    return value


def main():
    s, steps, initial, final, frontier = [read(OUT / n) for n in ("summary.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json")]
    assert sha(TOOLS / "stack_logic_probe.py") == s["probe_sha256"]
    for f in s["helper_hashes"] + s["dependencies"]:
        assert sha(ROOT / f["path"]) == f["sha256"]
    prior = read(PRIOR / "final-memory.json")
    assert initial["state"] == read(PRIOR / "frontier.json")["state"]
    for name in ("scratch", "saved_stack"):
        assert initial[name] == {k: {"bytes": 8, "value": v} for k, v in sorted(prior[name].items(), key=lambda x: int(x[0]))}
    raw = Path(s["source"]["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == s["source"]["sha256"]
    layout, _ = manual_pe(raw)
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    paths = sorted({r["handler_file"] for r in steps} | {frontier["handler_file"]})
    different, edges, spans, flags_checks, cases = {}, 0, 0, 0, {}
    for path in paths:
        report = read(ROOT / path)
        graph, proof = report["graph"], report["recognition"]
        for kind, expected in report["attempts"].items():
            actual = READERS[kind](graph) if kind in READERS else recognize_transport(graph) if kind == "context_qword_transport_v1" else recognize_value(graph, kind)
            assert actual == expected
        local = {}
        for block in graph["blocks"]:
            for row in block["instructions"]:
                rva, code = int(row["rva"], 16), bytes.fromhex(row["bytes"])
                pos = independent_offset(layout, rva, len(code))
                assert pos == int(row["file_offset"], 16) and raw[pos:pos + len(code)] == code
                assert int(row["va"], 16) == int(layout["image_base"], 16) + rva
                decoded = list(decoder.disasm(code, rva))
                assert len(decoded) == 1 and (decoded[0].mnemonic, decoded[0].op_str, decoded[0].size) == (row["mnemonic"], row["operands"], len(code))
                local[row["rva"]] = decoded[0]
                if row["rva"] in different:
                    assert different[row["rva"]] == row
                different[row["rva"]] = row
        for edge in graph["edges"]:
            i = local[edge["from"]]
            assert i.group(cs.CS_GRP_JUMP) and i.operands[0].type == X86_OP_IMM
            assert int(edge["to"], 16) == (i.address + i.size if edge["kind"] == "conditional_fallthrough" else i.operands[0].imm)
            edges += 1
        if proof:
            cases.setdefault(proof["recipe"], report)
            selected = set(proof.get("selected_candidate_block_rvas", [b["rva"] for b in graph["blocks"]]))
            rows = [r for b in graph["blocks"] if b["rva"] in selected for r in b["instructions"]]
            for guard in proof["live_register_guards"]:
                actual = [r["rva"] for r in rows[slice(*guard["span"])] if guard["family"] in {register_family(decoder.reg_name(n)) for n in local[r["rva"]].regs_access()[1]}]
                assert actual == guard["writes"]
                spans += 1
            fs = proof.get("retained_flags_spans", [proof.get("retained_flags_span")])
            for span in fs:
                if not span or not span["from"]:
                    continue
                first, last = [proof["checkpoints"][span[k]]["index"] for k in ("from", "to")]
                assert not any(decoder.reg_name(n) in ("rflags", "eflags") for r in rows[first + 1:last] for n in local[r["rva"]].regs_access()[1])
                flags_checks += 1
    state = initial["state"]
    for num, row in enumerate(steps):
        assert row["step"] == num and row["input_state"] == state and sha(ROOT / row["handler_file"]) == row["handler_sha256"]
        kind, cursor = row["recipe"], int(state["source_rva"], 16)
        width = 8 if kind == "constant_qword_push_v1" else 4 if kind == "constant_dword_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1", "context_dword_transport_v1") else 0
        locations = ([(cursor - width, width)] if width else []) + [(cursor - width - 4, 4)]
        assert len(row["source_reads"]) == len(locations)
        for item, (rva, size) in zip(row["source_reads"], locations):
            pos = independent_offset(layout, rva, size)
            assert (int(item["rva"], 16), int(item["file_offset"], 16), item["bytes"], item["raw_hex"]) == (rva, pos, size, raw[pos:pos + size].hex())
        operand = int.from_bytes(bytes.fromhex(row["source_reads"][0]["raw_hex"]), "little") if width else None
        word = int.from_bytes(bytes.fromhex(row["source_reads"][-1]["raw_hex"]), "little")
        expected = formula(kind, int(state["rolling_key_hex"], 16), operand, word, int(state["handler_rva"], 16))
        assert {k: row["result"][k] for k in expected} == expected, (num, kind)
        out = row["output_state"]
        assert (out["handler_rva"], out["rolling_key_hex"], out["source_rva"]) == (expected["next_target_rva"], expected["rolling_key_hex"], hex(cursor - width - 4))
        if row["conditional_proof"]:
            assert row["conditional_proof"] == frame_guard(out["saved_stack_offset"]) and row["conditional_proof"]["proved_taken"]
            assert all(out["saved_stack_offset"] + 64 + residue > 0 for residue in range(16))
        state = out
    assert state == frontier["state"] and frontier == s["frontier"]
    semantic_stores = 0
    for sample in range(32):
        env = {"seed": sample, "S": 0x100000000 + sample * 0x10000 + sample % 16}
        shadow = {"scratch_base": {}, "saved_stack_base": {}}
        for name, domain in (("scratch", "scratch_base"), ("saved_stack", "saved_stack_base")):
            for pos, cell in initial[name].items():
                shadow_store(shadow[domain], int(pos), cell["bytes"], value_number(cell["value"], env))
        for row in steps:
            offset, kind, result = row["input_state"]["saved_stack_offset"], row["recipe"], row["result"]
            stores, expected = row["abstract_stores"], []
            stack, frame = shadow["saved_stack_base"], shadow["scratch_base"]
            if kind in ("stack_nor64_flags_v1", "stack_add64_flags_v1", "stack_nand32_flags_v1", "stack_add32_flags_v1"):
                size = 4 if "32" in kind else 8
                a, b = shadow_read(stack, offset, size), shadow_read(stack, offset + size, size)
                assert a is not None and b is not None
                mask = (1 << (size * 8)) - 1
                number = (~(a | b) & mask) if "nor64" in kind else (~(a & b) & mask) if "nand32" in kind else ((a + b) & mask)
                flag = flag_word(stores[1]["value"], "logical" if "nor" in kind or "nand" in kind else "add", a, b, number, size * 8, env)
                new = offset - 4 if size == 4 else offset
                expected = [("saved_stack_base", new + 8, size, number), ("saved_stack_base", new, 8, flag)]
                assert row["output_state"]["saved_stack_offset"] == new
            elif kind == "saved_cursor_reset_v1":
                number = shadow_read(stack, offset, 8)
                assert number == env["S"] + row["output_state"]["saved_stack_offset"]
                assert row["abstract_reads"][0]["value"]["offset_bytes"] == row["output_state"]["saved_stack_offset"]
            elif kind in ("stack_indirect_qword_load_v1", "stack_indirect_dword_load_v1"):
                size = 4 if "dword" in kind else 8
                address = shadow_read(stack, offset, 8)
                pos = stores[0]["load_provenance"]["source_offset_bytes"]
                assert address == env["S"] + pos
                number = shadow_read(stack, pos, size)
                assert number is not None
                new = offset + 4 if size == 4 else offset
                expected = [("saved_stack_base", new, size, number)]
                assert row["output_state"]["saved_stack_offset"] == new
            elif kind == "saved_cursor_push_v1":
                expected = [("saved_stack_base", offset - 8, 8, env["S"] + offset)]
                assert row["output_state"]["saved_stack_offset"] == offset - 8
            elif kind in ("constant_qword_push_v1", "constant_dword_push_v1"):
                size = 4 if "dword" in kind else 8
                number = result["decoded_value_u32"] if size == 4 else int(result["decoded_value_hex"], 16)
                expected = [("saved_stack_base", offset - size, size, number)]
                assert row["output_state"]["saved_stack_offset"] == offset - size
            elif kind == "frame_qword_push_v1":
                number = shadow_read(frame, result["frame_offset_bytes"], 8)
                assert number is not None
                expected = [("saved_stack_base", offset - 8, 8, number)]
                assert row["output_state"]["saved_stack_offset"] == offset - 8
            elif kind in ("context_qword_transport_v1", "context_dword_transport_v1"):
                size = 4 if "dword" in kind else 8
                number = shadow_read(stack, offset, size)
                assert number is not None
                pos = result["frame_offset_bytes"] if size == 4 else result["context_frame_offset"]
                expected = [("scratch_base", pos, size, number)]
                assert row["output_state"]["saved_stack_offset"] == offset + size
            else:
                raise AssertionError(kind)
            assert len(expected) == len(stores)
            for store, (domain, pos, size, number) in zip(stores, expected):
                assert (store["address_domain"], store["offset_bytes"], store["bytes"]) == (domain, pos, size)
                assert value_number(store["value"], env) % (1 << (size * 8)) == number
                before = shadow_read(shadow[domain], pos, size)
                assert (store["overwritten"] is None and before is None) or (store["overwritten"] is not None and value_number(store["overwritten"], env) == before)
                shadow_store(shadow[domain], pos, size, number)
                semantic_stores += 1
        for name, domain in (("scratch", "scratch_base"), ("saved_stack", "saved_stack_base")):
            dumped = {}
            for pos, cell in final[name].items():
                assert not any(int(pos) + j in dumped for j in range(cell["bytes"]))
                shadow_store(dumped, int(pos), cell["bytes"], value_number(cell["value"], env))
            assert shadow[domain] == dumped
    synthetic_formula = 0
    for kind, helper in DISPATCH.items():
        for key in (0, 0xff, 0xffffffff, 0x100000000, 0xffffffffffffffff):
            for word in (0, 1, 0x7fffffff, 0x80000000, 0xffffffff):
                operands = range(256) if kind == "context_dword_transport_v1" else (0, 1, 0x7fffffff, 0x80000000, 0xffffffff) if kind == "constant_dword_push_v1" else (None,)
                for operand in operands:
                    actual = helper(key, operand, word, 0x19000000) if kind in ("constant_dword_push_v1", "context_dword_transport_v1") else helper(key, word, 0x19000000)
                    assert actual == formula(kind, key, operand, word, 0x19000000), kind
                    synthetic_formula += 1
    algebra = 0
    address = {"op": "address", "base": "saved_stack_base", "offset_bytes": 144}
    simplified = logic.not64(logic.add64(logic.not64(address), logic.constant(64)))
    assert simplified == {**address, "offset_bytes": 80}
    for seed in range(256):
        env = {"seed": seed, "S": random_word("base", {"seed": seed})}
        x = {"op": "opaque", "symbol": "x"}
        y = {"op": "opaque", "symbol": "y"}
        a, b = evaluate(x, env), evaluate(y, env)
        for t, expected in ((logic.not64(logic.not64(x)), a), (logic.or64(x, x), a), (logic.and64(x, x), a),
                            (logic.or64(x, logic.not64(x)), M64), (logic.and64(x, logic.not64(x)), 0),
                            (logic.not64(logic.or64(x, y)), ~(a | b) & M64), (logic.not64(logic.and64(x, y)), ~(a & b) & M64)):
            assert evaluate(t, env) == expected
            algebra += 1
        for c in (0, 1, 64, (1 << 63), M64):
            t = logic.not64(logic.add64(logic.not64(x), logic.constant(c)))
            assert evaluate(t, env) == (a - c) & M64
            algebra += 1
    memory_cases = 0
    for sample in range(32):
        env = {"seed": sample, "S": 0x10000 + sample}
        for start in range(9):
            opaque = {"symbol": "original_word"}
            mem = SymbolicMemory("fixture", {0: opaque, 8: {"symbol": "neighbor"}})
            shadow = {}
            shadow_store(shadow, 0, 8, value_number(opaque, env))
            shadow_store(shadow, 8, 8, value_number({"symbol": "neighbor"}, env))
            value = {"symbol": "literal", "value_u64_hex": "0x89abcdef"}
            mem.store(start, 4, value)
            shadow_store(shadow, start, 4, 0x89abcdef)
            for at in range(9):
                for size in (4, 8):
                    loaded = mem.get(at, size)
                    assert loaded is not None and value_number(loaded, env) == shadow_read(shadow, at, size)
                    memory_cases += 1
            assert mem.get(20, 4) is None
    parts = [(extract(address, 0, 32), 32), (extract(address, 32, 32), 32)]
    assert concatenate(parts) == address
    negative = []
    def insert(report, label, code, mnemonic, operands):
        graph = deepcopy(report["graph"])
        rva = report["recognition"]["checkpoints"][label]["instruction"]["rva"]
        for block in graph["blocks"]:
            for j, r in enumerate(block["instructions"]):
                if r["rva"] == rva:
                    block["instructions"].insert(j, {"rva": "0x70000000", "bytes": code, "mnemonic": mnemonic, "operands": operands})
                    return graph
        raise AssertionError(label)
    def reject(kind, name, graph):
        actual = READERS[kind](graph)
        assert not actual["supported"], (kind, name)
        negative.append({"recipe": kind, "name": name, "reason": actual["reason"]})
    for kind in READERS:
        report = cases[kind]
        roles = report["recognition"]["checkpoints"]
        key_role = "key_save" if "key_save" in roles else "key1_save"
        reject(kind, "extra_live_write", insert(report, "word_load", "49ffca", "dec", "r10"))
        reject(kind, "extra_memory", insert(report, key_role, "488b00", "mov", "rax, qword ptr [rax]"))
        reject(kind, "extra_stack", insert(report, key_role, "50", "push", "rax"))
        graph = deepcopy(report["graph"])
        graph["truncated"] = True
        reject(kind, "graph_bound", graph)
        graph = deepcopy(report["graph"])
        rva = roles["word_load"]["instruction"]["rva"]
        for b in graph["blocks"]:
            for r in b["instructions"]:
                if r["rva"] == rva:
                    r["bytes"] = r["bytes"][:-2] + "00"
        reject(kind, "display_bytes_disagree", graph)
        for span in report["recognition"]["retained_flags_spans"]:
            reject(kind, "retained_flags_changed_" + span["to"], insert(report, span["to"], "f9", "stc", ""))
            reject(kind, "undefined_bswap_width_" + span["to"], insert(report, span["to"], "660fc9", "bswap", "cx"))
    for name in ("scratch", "saved_stack"):
        restored = SymbolicMemory.from_dump(name, final[name])
        assert restored.dump() == final[name]
        # Snapshot restore must own its dictionaries, not mutate the input.
        key = next(iter(restored.cells))
        restored.cells[key]["value"]["symbol"] = "synthetic_restored_copy"
        assert final[name][str(key)]["value"]["symbol"] != "synthetic_restored_copy"
    outputs = [OUT / n for n in ("summary.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json")] + [ROOT / p for p in paths]
    for p in outputs:
        safe_json(read(p))
    result = {"passed": True, "validator_sha256": sha(Path(__file__)),
              "independent_helpers": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in ("validate_core_static.py", "validate_core_context.py", "validate_stack_values.py")],
              "different_native_instruction_addresses": len(different), "relative_edge_records": edges, "live_write_span_checks": spans,
              "retained_flags_span_checks": flags_checks, "projected_steps": len(steps), "byte_shadow_environments": 32,
              "byte_shadow_store_checks": semantic_stores, "synthetic_formula_cases": synthetic_formula,
              "synthetic_algebra_cases": algebra, "synthetic_partial_memory_read_checks": memory_cases,
              "synthetic_negative_fixtures": negative, "cursor_identity": {"input": "S+144", "equivalence": "~(~x+64)=x-64 modulo2^64", "output": "S+80"},
              "store_width_counts": s["store_width_counts"], "frontier_remains_unproven": True,
              "outputs_sha256": {str(p.relative_to(ROOT)): sha(p) for p in outputs},
              "limits": "Independent pure bitvector/byte-shadow fixtures, not native instruction emulation, runtime reachability, game execution or gameplay/window validation."}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("outputs_sha256", "synthetic_negative_fixtures")}))


if __name__ == "__main__":
    main()
