"""Independent original-byte, integer, sparse-byte and alignment checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-flags"
PRIOR = ROOT / "artifacts/game-research/core-logic"
sys.path[:0] = [str(TOOLS), str(TOOLS / "python")]
import capstone as cs
from capstone.x86 import X86_OP_IMM
import flag_flow_model as model
from word_trace_memory import WordTraceMemory
from trace_memory import SymbolicMemory
from stack_logic_model import term
from context_transport_model import recognize_transport, register_family
from stack_value_model import recognize_value, frame_guard
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_stack_logic import READERS as OLD_READERS, formula as old_formula, random_word, shadow_read, shadow_store
from flag_boundary_audit import relocate_positive_frame

M64 = (1 << 64) - 1
NEW_READERS = {"stack_nand64_flags_v1": model.recognize_nand64,
               "stack_indirect_qword_load_lahf_v1": model.recognize_load_lahf,
               "constant_word_push_v1": model.recognize_push16,
               "stack_shr64_flags_v1": model.recognize_shr64,
               "stack_nor64_dead_bswap16_v1": model.recognize_nor64_dead_bswap}


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def recognize(kind, graph):
    if kind in NEW_READERS:
        return NEW_READERS[kind](graph)
    if kind in OLD_READERS:
        return OLD_READERS[kind](graph)
    return recognize_transport(graph) if kind == "context_qword_transport_v1" else recognize_value(graph, kind)


def formula(kind, key, operand, word, target):
    """Independent integer formulas; no native instruction evaluator."""
    u = lambda n, bits=32: n % (1 << bits)
    def rot(n, bits, shift):
        s = f"{u(n, bits):0{bits}b}"
        return int(s[shift:] + s[:shift], 2)
    if kind == "stack_indirect_qword_load_lahf_v1":
        kind = "stack_indirect_qword_load_v1"
    if kind == "stack_nor64_dead_bswap16_v1":
        kind = "stack_nor64_flags_v1"
    if kind not in ("stack_nand64_flags_v1", "constant_word_push_v1", "stack_shr64_flags_v1"):
        return old_formula(kind, key, operand, word, target)
    extra, intermediate = {}, key
    if kind == "stack_nand64_flags_v1":
        n = rot((word ^ u(key) ^ 0x7ac60bd4) + 1, 32, 1)
        n = u((n ^ 0x18f63bf0) + 0x10a645f0)
    elif kind == "constant_word_push_v1":
        v = u(~(rot((operand ^ u(key, 16)) - 0x7089, 16, 15) + 1), 16)
        intermediate = key ^ v
        # NOT(NOT(x)-1)=x+1, all arithmetic modulo2^32.
        n = u((word ^ u(intermediate)) - 0x3d541da0 + 1 + 0x21c42a5a)
        extra = {"decoded_value_u16": v, "key_after_operand_hex": hex(intermediate)}
    else:
        n = rot(1 - (word ^ u(key)) - 0x14af7199, 32, 1)
    signed = int.from_bytes(n.to_bytes(4, "little"), "little", signed=True)
    return {**extra, "decoded_offset_u32": n, "signed_offset": signed,
            "next_target_rva": hex(target + signed), "rolling_key_hex": hex(intermediate ^ n)}


def evaluate(t, env):
    op = t["op"]
    if op == "const":
        return int(t["hex"], 16)
    if op == "opaque":
        return random_word(t["symbol"], env)
    if op == "address":
        assert t["base"] == "saved_stack_base"
        return (env["S"] + t["offset_bytes"]) & M64
    if op == "not":
        return ~evaluate(t["arg"], env) & M64
    if op in ("and", "or", "add"):
        a, b = [evaluate(n, env) for n in t["args"]]
        return a & b if op == "and" else a | b if op == "or" else (a + b) & M64
    if op == "extract":
        return (evaluate(t["arg"], env) >> t["lsb"]) % (1 << t["bits"])
    if op == "shr":
        return evaluate(t["arg"], env) >> t["count"]
    if op == "concat_le":
        result, at = 0, 0
        for p in t["parts"]:
            result |= (evaluate(p["term"], env) % (1 << p["bits"])) << at
            at += p["bits"]
        assert at <= 64
        return result
    raise AssertionError(op)


def number(value, env):
    return evaluate(term(value), env)


def flag_word(record, kind, a, b, result, bits, env):
    known = {"SF": (result >> (bits-1)) & 1, "ZF": int(result == 0), "PF": int((result & 255).bit_count() % 2 == 0)}
    undefined = []
    if kind == "logical":
        known.update(CF=0, OF=0)
        undefined = ["AF"]
    elif kind == "shr":
        count = b & 63
        assert 1 <= count <= 63
        known["CF"] = (a >> (count-1)) & 1
        undefined = ["AF"]
        if count == 1:
            known["OF"] = a >> 63
        else:
            undefined.append("OF")
    else:
        known.update(CF=int(a+b >= 1 << bits), OF=int(bool((~(a ^ b) & (a ^ result)) & (1 << (bits-1)))), AF=int(bool((a ^ b ^ result) & 16)))
    assert record.get("undefined_arithmetic_bits", []) == undefined
    assert all(known[k] == v for k, v in record["known_arithmetic_bits"].items())
    n = random_word(record["symbol"], env)
    for key, bit in {"CF": 0, "PF": 2, "AF": 4, "ZF": 6, "SF": 7, "OF": 11}.items():
        if key in known:
            n = (n & ~(1 << bit)) | (known[key] << bit)
    env[record["symbol"]] = n
    return n


def flatten(snapshot, env):
    result = {}
    for pos, cell in snapshot.items():
        assert not any(int(pos)+j in result for j in range(cell["bytes"]))
        shadow_store(result, int(pos), cell["bytes"], number(cell["value"], env))
    return result


def main():
    s, steps, initial, final, frontier, audit = [read(OUT / n) for n in ("summary.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json", "predicate-boundary.json")]
    assert sha(TOOLS / "flag_flow_probe.py") == s["probe_sha256"]
    for item in s["helper_hashes"] + s["dependencies"] + audit["dependencies"]:
        assert sha(ROOT / item["path"]) == item["sha256"], item["path"]
    pv = read(PRIOR / "validation.json")
    for path, expected in pv["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    old = read(PRIOR / "final-memory.json")
    assert initial["state"] == read(PRIOR / "frontier.json")["state"]
    assert all(initial[name] == old[name] for name in ("scratch", "saved_stack"))
    raw = Path(s["source"]["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == s["source"]["sha256"] == audit["source"]["sha256"]
    layout, _ = manual_pe(raw)
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    paths = sorted({r["handler_file"] for r in steps} | {audit["boundary"]["handler_file"], audit["boundary"]["conditional_next_handler_file"]})
    native, edges, spans, flags_count, omission_count, cases = {}, 0, 0, 0, 0, {}
    for path in paths:
        report = read(ROOT / path)
        graph, proof = report["graph"], report["recognition"]
        for kind, expected in report["attempts"].items():
            assert recognize(kind, graph) == expected, (path, kind)
        local = {}
        for block in graph["blocks"]:
            for r in block["instructions"]:
                rva, code = int(r["rva"], 16), bytes.fromhex(r["bytes"])
                pos = independent_offset(layout, rva, len(code))
                assert pos == int(r["file_offset"], 16) and raw[pos:pos+len(code)] == code
                assert int(r["va"], 16) == int(layout["image_base"], 16) + rva
                decoded = list(decoder.disasm(code, rva))
                assert len(decoded) == 1 and (decoded[0].mnemonic, decoded[0].op_str, decoded[0].size) == (r["mnemonic"], r["operands"], len(code))
                local[r["rva"]] = decoded[0]
                if r["rva"] in native:
                    assert native[r["rva"]] == r
                native[r["rva"]] = r
        for edge in graph["edges"]:
            i = local[edge["from"]]
            assert i.group(cs.CS_GRP_JUMP) and i.operands[0].type == X86_OP_IMM
            assert int(edge["to"], 16) == (i.address+i.size if edge["kind"] == "conditional_fallthrough" else i.operands[0].imm)
            edges += 1
        if not proof:
            continue
        cases.setdefault(proof["recipe"], report)
        selected = set(proof.get("selected_candidate_block_rvas", [b["rva"] for b in graph["blocks"]]))
        omitted = {r["rva"] for r in proof.get("projection_omissions", [])}
        original = [r for b in graph["blocks"] if b["rva"] in selected for r in b["instructions"]]
        rows = [r for r in original if r["rva"] not in omitted]
        assert omitted <= {r["rva"] for r in original}
        for r in proof.get("projection_omissions", []):
            assert r == native[r["rva"]]
            assert (r["bytes"], r["mnemonic"], r["operands"]) in [("9f", "lahf", ""), ("660fc9", "bswap", "cx")]
            omission_count += 1
        for role in proof["checkpoints"].values():
            assert rows[role["index"]] == role["instruction"]
        for guard in proof["live_register_guards"]:
            actual = [r["rva"] for r in rows[slice(*guard["span"])] if guard["family"] in {register_family(decoder.reg_name(n)) for n in local[r["rva"]].regs_access()[1]}]
            assert actual == guard["writes"]
            spans += 1
        for f in proof.get("retained_flags_spans", [proof.get("retained_flags_span")]):
            if f and f["from"]:
                a, b = [proof["checkpoints"][f[k]]["index"] for k in ("from", "to")]
                assert not any(decoder.reg_name(n) in ("rflags", "eflags") for r in rows[a+1:b] for n in local[r["rva"]].regs_access()[1])
                flags_count += 1

    state = initial["state"]
    formulas = 0
    for j, row in enumerate(steps):
        assert row["step"] == j and row["input_state"] == state
        assert sha(ROOT / row["handler_file"]) == row["handler_sha256"]
        kind, cursor = row["recipe"], int(state["source_rva"], 16)
        width = 8 if kind == "constant_qword_push_v1" else 4 if kind == "constant_dword_push_v1" else 2 if kind == "constant_word_push_v1" else 1 if kind in ("frame_qword_push_v1", "context_qword_transport_v1", "context_dword_transport_v1") else 0
        locs = ([(cursor-width, width)] if width else []) + [(cursor-width-4, 4)]
        assert len(locs) == len(row["source_reads"])
        for item, (rva, size) in zip(row["source_reads"], locs):
            pos = independent_offset(layout, rva, size)
            assert (int(item["rva"], 16), int(item["file_offset"], 16), item["bytes"], item["raw_hex"]) == (rva, pos, size, raw[pos:pos+size].hex())
        operand = int.from_bytes(bytes.fromhex(row["source_reads"][0]["raw_hex"]), "little") if width else None
        word = int.from_bytes(bytes.fromhex(row["source_reads"][-1]["raw_hex"]), "little")
        expected = formula(kind, int(state["rolling_key_hex"], 16), operand, word, int(state["handler_rva"], 16))
        assert {k: row["result"][k] for k in expected} == expected, (j, kind)
        out = row["output_state"]
        assert (out["handler_rva"], out["rolling_key_hex"], out["source_rva"]) == (expected["next_target_rva"], expected["rolling_key_hex"], hex(cursor-width-4))
        if row["conditional_proof"]:
            assert row["conditional_proof"] == frame_guard(out["saved_stack_offset"]) and row["conditional_proof"]["proved_taken"]
        state = out
        formulas += 1
    assert state == frontier["state"] == s["frontier"]["state"]
    stores_count = 0
    for sample in range(32):
        env = {"seed": sample, "S": 0x100000000+sample*65536+sample%16}
        shadow = {"scratch_base": flatten(initial["scratch"], env), "saved_stack_base": flatten(initial["saved_stack"], env)}
        for row in steps:
            kind, pos, result, stores = row["recipe"], row["input_state"]["saved_stack_offset"], row["result"], row["abstract_stores"]
            stack, frame, expected = shadow["saved_stack_base"], shadow["scratch_base"], []
            if kind in ("stack_nor64_flags_v1", "stack_nor64_dead_bswap16_v1", "stack_nand64_flags_v1", "stack_add64_flags_v1", "stack_nand32_flags_v1", "stack_add32_flags_v1"):
                size = 4 if "32" in kind else 8
                a, b = shadow_read(stack, pos, size), shadow_read(stack, pos+size, size)
                assert a is not None and b is not None
                mask = (1 << (size*8))-1
                n = (~(a | b) & mask) if "nor64" in kind else (~(a & b) & mask) if "nand" in kind else (a+b) & mask
                flags = flag_word(stores[1]["value"], "logical" if "nor" in kind or "nand" in kind else "add", a, b, n, size*8, env)
                new = pos-4 if size == 4 else pos
                expected = [("saved_stack_base", new+8, size, n), ("saved_stack_base", new, 8, flags)]
            elif kind == "stack_shr64_flags_v1":
                a, raw_count = shadow_read(stack, pos, 8), shadow_read(stack, pos+8, 1)
                count = raw_count & 63
                assert count != 0 and row["input_preconditions"]["effective_count"] == count
                n = a >> count
                flags = flag_word(stores[1]["value"], "shr", a, count, n, 64, env)
                expected = [("saved_stack_base", pos+2, 8, n), ("saved_stack_base", pos-6, 8, flags)]
                new = pos-6
            elif kind in ("stack_indirect_qword_load_v1", "stack_indirect_qword_load_lahf_v1", "stack_indirect_dword_load_v1"):
                size = 4 if "dword" in kind else 8
                p = stores[0]["load_provenance"]["source_offset_bytes"]
                assert shadow_read(stack, pos, 8) == env["S"]+p
                n = shadow_read(stack, p, size)
                assert n is not None
                new = pos+4 if size == 4 else pos
                expected = [("saved_stack_base", new, size, n)]
            elif kind == "saved_cursor_push_v1":
                new = pos-8
                expected = [("saved_stack_base", new, 8, env["S"]+pos)]
            elif kind in ("constant_qword_push_v1", "constant_word_push_v1", "constant_dword_push_v1"):
                size = 8 if "qword" in kind else 2 if "word_push" in kind and "dword" not in kind else 4
                n = int(result["decoded_value_hex"], 16) if size == 8 else result["decoded_value_u16" if size == 2 else "decoded_value_u32"]
                new = pos-size
                expected = [("saved_stack_base", new, size, n)]
            elif kind == "frame_qword_push_v1":
                n = shadow_read(frame, result["frame_offset_bytes"], 8)
                assert n is not None
                new = pos-8
                expected = [("saved_stack_base", new, 8, n)]
            elif kind in ("context_qword_transport_v1", "context_dword_transport_v1"):
                size = 4 if "dword" in kind else 8
                n = shadow_read(stack, pos, size)
                assert n is not None
                dest = result["frame_offset_bytes"] if size == 4 else result["context_frame_offset"]
                new = pos+size
                expected = [("scratch_base", dest, size, n)]
            else:
                raise AssertionError(kind)
            assert row["output_state"]["saved_stack_offset"] == new and len(stores) == len(expected)
            for store, (domain, at, size, n) in zip(stores, expected):
                assert (store["address_domain"], store["offset_bytes"], store["bytes"]) == (domain, at, size)
                assert number(store["value"], env) % (1 << (size*8)) == n, (sample, row["step"], kind)
                before = shadow_read(shadow[domain], at, size)
                assert (before is None and store["overwritten"] is None) or (store["overwritten"] is not None and number(store["overwritten"], env) == before)
                shadow_store(shadow[domain], at, size, n)
                stores_count += 1
        assert shadow["scratch_base"] == flatten(final["scratch"], env)
        assert shadow["saved_stack_base"] == flatten(final["saved_stack"], env)

    for kind, helper in (("stack_nand64_flags_v1", model.nand64_dispatch), ("constant_word_push_v1", model.push16_dispatch), ("stack_shr64_flags_v1", model.shr64_dispatch)):
        for key in (0, 255, 65535, 0xffffffff, 0x100000000, M64):
            for word in (0, 1, 0x7fffffff, 0x80000000, 0xffffffff):
                for operand in ((0, 1, 32767, 32768, 65535) if kind == "constant_word_push_v1" else (None,)):
                    actual = helper(key, operand, word, 0x19000000) if operand is not None else helper(key, word, 0x19000000)
                    assert actual == formula(kind, key, operand, word, 0x19000000)
                    formulas += 1

    predicate = audit["predicate"]
    xterm = {"op": "extract", "arg": {"op": "opaque", "symbol": "snapshot(rdx@0x197c549a)"}, "lsb": 0, "bits": 32}
    assert predicate["input_term"] == xterm
    chain = predicate["prior_steps"]
    assert [r["step"] for r in chain] == [19, 21, 25]
    assert [r["recipe"] for r in chain] == ["stack_nand32_flags_v1", "stack_add32_flags_v1", "stack_nand32_flags_v1"]
    prior_mem = SymbolicMemory.from_dump("saved_stack_base", read(PRIOR / "initial-state.json")["saved_stack"])
    for row in read(PRIOR / "steps.json"):
        if row["step"] in (19, 21, 25):
            c = next(c for c in chain if c["step"] == row["step"])
            pos = row["input_state"]["saved_stack_offset"]
            assert c["operands"] == [prior_mem.get(pos, 4), prior_mem.get(pos+4, 4)]
            assert c["result"] == row["abstract_stores"][0]["value"] and c["flags"] == row["abstract_stores"][1]["value"]
        for e in row["abstract_stores"]:
            if e["address_domain"] == "saved_stack_base":
                prior_mem.store(e["offset_bytes"], e["bytes"], e["value"])
    assert all(term(v) == xterm for v in chain[0]["operands"])
    assert term(chain[1]["operands"][0]) == term(chain[0]["result"]) and number(chain[1]["operands"][1], {"seed": 0}) == 1
    assert all(term(v) == term(chain[1]["result"]) for v in chain[2]["operands"])
    shift = steps[predicate["producer_step"]]
    assert shift["recipe"] == "stack_shr64_flags_v1" and predicate["extracted_value"] == shift["abstract_stores"][0]["value"]
    assert term(predicate["extracted_value"]) == {"op": "extract", "arg": {"op": "not", "arg": {"op": "opaque", "symbol": chain[2]["flags"]["symbol"]}}, "lsb": 6, "bits": 1}
    algebra_cases = 0
    for seed in range(1024):
        x = [0, 1, 2, 0x7fffffff, 0x80000000, 0xffffffff][seed] if seed < 6 else random_word("X", {"seed": seed}) & 0xffffffff
        env = {"seed": seed, "snapshot(rdx@0x197c549a)": (random_word("upper", {"seed": seed}) & (M64 ^ 0xffffffff)) | x}
        expected = [(~x)&0xffffffff, (-x)&0xffffffff, (x-1)&0xffffffff]
        for c, n in zip(chain, expected):
            assert number(c["result"], env) == n
            algebra_cases += 1
        f = random_word("full_flags", env)
        env[chain[2]["flags"]["symbol"]] = (f & ~64) | (int(expected[-1] == 0) << 6)
        assert number(predicate["extracted_value"], env) == int(x != 1)
        algebra_cases += 1
    # Exhaust all low7 combinations, including arbitrary AF, and high unknown bits.
    source_term = shift["input_preconditions"]["normalized_source"]
    flags_a, flags_b = "pushfq_after_add32(phase18_step21)", "pushfq_after_nand32(phase18_step25)"
    mask_cases = 0
    for a in range(128):
        for b in range(128):
            env = {"seed": a*128+b, flags_a: a, flags_b: b}
            assert evaluate(source_term, env) >> 6 == ((~b) >> 6) & 1
            mask_cases += 1
    for seed in range(1024):
        env = {"seed": seed, "S": random_word("S", {"seed": seed})}
        before = term({"symbol": "left"})
        after = term({"symbol": "right"})
        trees = [{"op": "not", "arg": {"op": op, "args": [before, after]}} for op in ("and", "or")]
        trees += [source_term, {"op": "extract", "arg": source_term, "lsb": 6, "bits": 1}]
        for t in trees:
            assert evaluate(t, env) == evaluate(model.normalize(t), env)
            algebra_cases += 1
        assert evaluate(source_term, env) >> 6 == ((~random_word(flags_b, env)) >> 6) & 1
        mask_cases += 1

    memory_cases, copy_cases = 0, 0
    for sample in range(16):
        env = {"seed": sample, "S": 0x100000+sample}
        for size in (2, 4, 8):
            for at in range(16):
                mem = WordTraceMemory("fixture", {0: {"symbol": "low"}, 8: {"symbol": "high"}, 16: {"symbol": "tail"}})
                shadow = flatten(mem.dump(), env)
                value = {"symbol": "insert", "value_u64_hex": "0x0123456789abcdef"}
                mem.store(at, size, value)
                shadow_store(shadow, at, size, number(value, env))
                assert flatten(mem.dump(), env) == shadow
                restored = WordTraceMemory.from_dump("fixture", mem.dump())
                assert restored.dump() == mem.dump()
                for pos in range(24):
                    for width in (1, 2, 4, 8):
                        got, expected = restored.get(pos, width), shadow_read(shadow, pos, width)
                        assert (got is None and expected is None) or (got is not None and number(got, env) == expected), (sample, size, at, pos, width, got, expected)
                        memory_cases += 1
        for mode in range(3):
            snap = deepcopy(final["scratch"]) if mode == 0 else {str(i): {"bytes": min(8, 320-i), "value": {"symbol": f"cell{i}"}} for i in range(0, 320, 8) if mode == 1 or i % 24 != 0}
            original = flatten(snap, env)
            expected = {pos+64: n for pos, n in original.items()}
            # Independent bytewise forward-copy oracle including unknown holes.
            for pos in range(256):
                src, dst = pos+64, pos
                if src in expected:
                    expected[dst] = expected[src]
                else:
                    expected.pop(dst, None)
            projected = relocate_positive_frame(snap)
            assert flatten(projected, env) == expected
            copy_cases += 1
            if mode == 0:
                assert projected == audit["boundary"]["copied_positive_frame"]
    boundary = audit["boundary"]
    for case in boundary["alignment_cases"]:
        a = case["S_mod16"]
        S = 0x100000+a
        old_f = (S-384) & ~15
        r9 = S-64
        taken = r9 > old_f+320
        new_f = old_f if taken else ((r9-128) & ~15)-256
        assert (case["old_F_offset_from_S"], case["comparison_difference_bytes"], case["JA_taken"], case["new_F_offset_from_S"]) == (old_f-S, a, taken, new_f-S)
        assert case["CF"] == 0 and case["ZF"] == int(a == 0)
    assert len(boundary["alignment_cases"]) == 16
    # Check every repair instruction is the original native row; branch false edge too.
    report = read(ROOT / boundary["handler_file"])
    all_rows = {r["rva"]: r for b in report["graph"]["blocks"] for r in b["instructions"]}
    assert all(r == all_rows[r["rva"]] for r in boundary["repair_native_instructions"])
    assert any((e["from"], e["to"], e["kind"]) == ("0x198a0f92", "0x198a0f98", "conditional_fallthrough") for e in report["graph"]["edges"])
    result = formula("frame_qword_push_v1", int(state["rolling_key_hex"], 16), *[int.from_bytes(bytes.fromhex(r["raw_hex"]), "little") for r in boundary["source_reads"]], int(state["handler_rva"], 16))
    assert all(boundary["prefix_result"][k] == v for k, v in result.items())
    for item in boundary["source_reads"]:
        pos = independent_offset(layout, int(item["rva"], 16), item["bytes"])
        assert int(item["file_offset"], 16) == pos and raw[pos:pos+item["bytes"]].hex() == item["raw_hex"]
    assert boundary["prefix_stack_store"]["value"] == SymbolicMemory.from_dump("scratch_base", final["scratch"]).get(result["frame_offset_bytes"])

    negative = []
    def insert(report, label, code, mnemonic, operands):
        g = deepcopy(report["graph"])
        point = report["recognition"]["checkpoints"][label]["instruction"]["rva"]
        for b in g["blocks"]:
            for i, r in enumerate(b["instructions"]):
                if r["rva"] == point:
                    b["instructions"].insert(i, {"rva": "0x70000000", "bytes": code, "mnemonic": mnemonic, "operands": operands})
                    return g
        raise AssertionError(label)
    for kind in NEW_READERS:
        r = cases[kind]
        roles = r["recognition"]["checkpoints"]
        for name, point, code, mnemonic, operands in [("pointer_write", "word_load", "49ffca", "dec", "r10"),
                ("unknown_memory", "word_load", "488b00", "mov", "rax, qword ptr [rax]"),
                ("extra_stack", "word_load", "50", "push", "rax")]:
            p = recognize(kind, insert(r, point, code, mnemonic, operands))
            assert not p["supported"], (kind, name)
            negative.append({"recipe": kind, "fixture": name, "reason": p["reason"]})
        for span in r["recognition"].get("retained_flags_spans", [r["recognition"].get("retained_flags_span")]):
            if span and span["to"]:
                p = recognize(kind, insert(r, span["to"], "f9", "stc", ""))
                assert not p["supported"], kind
                negative.append({"recipe": kind, "fixture": "retained_flags_write_"+span["to"], "reason": p["reason"]})
        g = deepcopy(r["graph"])
        g["truncated"] = True
        assert not recognize(kind, g)["supported"]
        negative.append({"recipe": kind, "fixture": "truncated_graph"})
    for count in (0, 64, 128, 192):
        try:
            model.symbolic_shr64({"symbol": "unknown"}, count, "fixture")
            raise AssertionError("zero effective shift accepted")
        except ValueError:
            negative.append({"recipe": "stack_shr64_flags_v1", "fixture": "zero_effective_count", "raw_count": count})
    for raw_count in (1, 2, 6, 63, 65, 127, 255):
        for n in (0, 1, M64, 1 << 63):
            value, flags, pre = model.symbolic_shr64({"symbol": "literal", "value_u64_hex": hex(n)}, raw_count, "fixture")
            env = {"seed": raw_count+n}
            assert number(value, env) == n >> (raw_count & 63)
            flag_word(flags, "shr", n, raw_count, n >> (raw_count & 63), 64, env)
            algebra_cases += 1
    for width in (0, 1, 3, 16):
        try:
            WordTraceMemory("fixture").store(0, width, {"symbol": "x"})
            raise AssertionError("unreviewed width accepted")
        except ValueError:
            negative.append({"fixture": "unreviewed_store_width", "width": width})
    outputs = [OUT / n for n in ("summary.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json", "predicate-boundary.json")] + [ROOT / p for p in paths]
    for p in outputs:
        safe_json(read(p))
    validation = {"passed": True, "validator_sha256": sha(Path(__file__)), "projected_steps": len(steps),
        "different_native_instruction_addresses": len(native), "relative_edge_records": edges, "live_write_span_checks": spans,
        "retained_flags_span_checks": flags_count, "reviewed_omission_instructions": omission_count,
        "byte_shadow_environments": 32, "byte_shadow_store_checks": stores_count,
        "independent_formula_cases": formulas, "algebra_and_predicate_cases": algebra_cases,
        "arbitrary_flags_mask_cases": mask_cases, "partial_memory_read_checks": memory_cases,
        "sparse_overlap_copy_cases": copy_cases, "alignment_cases": 16, "negative_fixtures": negative,
        "independent_helpers": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in ("validate_core_static.py", "validate_stack_logic.py", "validate_stack_values.py", "validate_core_context.py")],
        "outputs_sha256": {str(p.relative_to(ROOT)): sha(p) for p in outputs},
        "limits": "File-backed static slices and independent pure integer/byte fixtures. Both branch paths remain conditional; no native execution, reachability, gameplay/window or performance proof."}
    (OUT / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in validation.items() if k not in ("outputs_sha256", "negative_fixtures", "independent_helpers")}))


if __name__ == "__main__":
    main()
