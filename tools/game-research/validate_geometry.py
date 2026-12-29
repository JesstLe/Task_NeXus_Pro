"""Independent native-byte, physical-byte and conditional-source checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-geometry"
PRIOR = ROOT / "artifacts/game-research/core-flags"
sys.path[:0] = [str(TOOLS), str(TOOLS / "python")]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_flag_flow import formula, evaluate, number, flatten, random_word, shadow_read, shadow_store
from context_transport_model import register_family
from geometry_probe import recognize_all
from geometry_memory import copy_forward_256, frame_condition
from word_trace_memory import WordTraceMemory
from source_switch_model import recognize_switch, pointer_cases, switch_dispatch


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    s = read(OUT / "summary.json")
    for item in s["helper_hashes"] + s["dependencies"]:
        assert sha(ROOT / item["path"]) == item["sha256"]
    prior_validation = read(PRIOR / "validation.json")
    for path, expected in prior_validation["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    raw = Path(s["source"]["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == s["source"]["sha256"]
    layout, directories = manual_pe(raw)
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    cases = [read(ROOT / c["path"]) for c in s["cases"]]
    assert [c["S_mod16"] for c in cases] == list(range(16))
    paths = sorted({r["handler_file"] for c in cases for r in c["steps"]} |
                   {c["frontier"]["handler_file"] for c in cases} | set(s["conditional_target_graphs"]))
    native, edges, spans, flag_spans = {}, 0, 0, 0
    for path in paths:
        h = read(ROOT / path)
        assert recognize_all(h["graph"]) == h["attempts"]
        local = {}
        for b in h["graph"]["blocks"]:
            for r in b["instructions"]:
                rva, code = int(r["rva"], 16), bytes.fromhex(r["bytes"])
                pos = independent_offset(layout, rva, len(code))
                assert pos == int(r["file_offset"], 16) and raw[pos:pos+len(code)] == code
                decoded = list(decoder.disasm(code, rva))
                assert len(decoded) == 1 and (decoded[0].mnemonic, decoded[0].op_str, decoded[0].size) == (r["mnemonic"], r["operands"], len(code))
                assert int(r["va"], 16) == int(layout["image_base"], 16)+rva
                local[r["rva"]] = decoded[0]
                if r["rva"] in native:
                    assert native[r["rva"]] == r
                native[r["rva"]] = r
        for e in h["graph"]["edges"]:
            i = local[e["from"]]
            assert i.group(cs.CS_GRP_JUMP) and i.operands[0].type == X86_OP_IMM
            assert int(e["to"], 16) == (i.address+i.size if e["kind"] == "conditional_fallthrough" else i.operands[0].imm)
            edges += 1
        p = h["recognition"]
        if p:
            selected = set(p.get("selected_candidate_block_rvas", [b["rva"] for b in h["graph"]["blocks"]]))
            omitted = {r["rva"] for r in p.get("projection_omissions", [])}
            rows = [r for b in h["graph"]["blocks"] if b["rva"] in selected for r in b["instructions"] if r["rva"] not in omitted]
            for checkpoint in p["checkpoints"].values():
                assert rows[checkpoint["index"]] == checkpoint["instruction"]
            for guard in p["live_register_guards"]:
                actual = [r["rva"] for r in rows[slice(*guard["span"])] if guard["family"] in {register_family(decoder.reg_name(n)) for n in local[r["rva"]].regs_access()[1]}]
                assert actual == guard["writes"]
                spans += 1
            for span in p.get("retained_flags_spans", [p.get("retained_flags_span")]):
                if span and span["from"]:
                    a, b = [p["checkpoints"][span[k]]["index"] for k in ("from", "to")]
                    assert not any(decoder.reg_name(n) in ("rflags", "eflags") for r in rows[a+1:b] for n in local[r["rva"]].regs_access()[1])
                    flag_spans += 1
    reloc_rva, reloc_bytes = directories[5]
    at = independent_offset(layout, reloc_rva, reloc_bytes)
    cursor, relocs = at, {}
    while cursor < at+reloc_bytes:
        page, size = struct.unpack_from("<II", raw, cursor)
        assert size >= 8 and size % 2 == 0 and cursor+size <= at+reloc_bytes
        for (v,) in struct.iter_unpack("<H", raw[cursor+8:cursor+size]):
            relocs[page+(v & 4095)] = v >> 12
        cursor += size
    assert relocs[0x197c5582] == 10
    assert raw[independent_offset(layout, 0x197c5582, 8):independent_offset(layout, 0x197c5582, 8)+8] == bytes(8)
    prior_memory = read(PRIOR / "final-memory.json")
    state0 = read(PRIOR / "frontier.json")["state"]
    repair_steps, branch_cases, shadow_stores, pointer_checks = Counter(), 0, 0, 0
    byte_copies, final_states = 0, set()
    for meta, c in zip(s["cases"], cases):
        assert sha(ROOT / meta["path"]) == meta["sha256"]
        a = c["S_mod16"]
        assert c["initial"]["state"] == state0 and c["initial"]["frame_offset_from_S"] == -384-a
        expected_initial = {str(int(k)-384-a): deepcopy(v) for k, v in prior_memory["scratch"].items()}
        assert not (set(expected_initial) & set(prior_memory["saved_stack"]))
        expected_initial.update(prior_memory["saved_stack"])
        assert c["initial"]["memory"] == expected_initial
        assert len(c["steps"]) == meta["projected_steps"] == 3
        for sample in range(16):
            env = {"seed": sample, "S": 0x100000000+65536*sample+a}
            delta = random_word("DIR64_load_delta", env)
            env["runtime_image_base"] = (int(layout["image_base"], 16)+delta) % (1 << 64)
            memory = flatten(c["initial"]["memory"], env)
            frame, state = -384-a, state0
            for j, row in enumerate(c["steps"]):
                assert row["step"] == j and row["recipe"] == "frame_qword_push_v1"
                assert row["input_state"] == state and row["input_frame_offset_from_S"] == frame
                assert sha(ROOT / row["handler_file"]) == row["handler_sha256"]
                start = int(state["source_rva"], 16)
                for item, rva, size in zip(row["source_reads"], (start-1, start-5), (1, 4)):
                    pos = independent_offset(layout, rva, size)
                    assert (item["rva"], int(item["file_offset"], 16), item["bytes"], item["raw_hex"]) == (hex(rva), pos, size, raw[pos:pos+size].hex())
                operand = int(row["source_reads"][0]["raw_hex"], 16)
                word = int.from_bytes(bytes.fromhex(row["source_reads"][1]["raw_hex"]), "little")
                expected = formula(row["recipe"], int(state["rolling_key_hex"], 16), operand, word, int(state["handler_rva"], 16))
                assert all(row["result"][k] == v for k, v in expected.items())
                new_vsp = state["saved_stack_offset"]-8
                source_pos = frame+expected["frame_offset_bytes"]
                source_value = shadow_read(memory, source_pos, 8)
                assert source_value is not None
                assert len(row["value_reads"]) == 1 and row["value_reads"][0]["offset_from_S"] == source_pos
                assert number(row["value_reads"][0]["value"], env) == source_value
                S = env["S"]
                oldF = S+frame
                cmp = S+new_vsp-(oldF+320)
                taken = cmp > 0
                newF = oldF if taken else (((S+new_vsp-128) & ~15)-256)
                p = row["conditional_proof"]
                assert (p["difference_bytes"], p["CF"], p["ZF"], p["JA_taken"], p["new_frame_offset_from_S"]) == (cmp, int(cmp<0), int(cmp==0), taken, newF-S)
                event_index = 0
                def check_store(at, n, purpose):
                    nonlocal event_index, shadow_stores
                    e = row["effects"][event_index]
                    event_index += 1
                    assert (e["kind"], e["offset_from_S"], e["bytes"], e["purpose"]) == ("store", at, 8, purpose)
                    assert number(e["value"], env) == n
                    before = shadow_read(memory, at, 8)
                    assert (before is None and e["overwritten"] is None) or (e["overwritten"] is not None and number(e["overwritten"], env) == before)
                    shadow_store(memory, at, 8, n)
                    shadow_stores += 1
                check_store(new_vsp, source_value, "data")
                key = int(expected["rolling_key_hex"], 16)
                target = (env["runtime_image_base"]+int(expected["next_target_rva"], 16)) % (1 << 64)
                if not taken:
                    assert row["repair_instruction_rvas"] and len(row["repair_instruction_rvas"]) == 34
                    assert all(r in native for r in row["repair_instruction_rvas"])
                    check_store(frame-8, key, "native_key_residual_before_repair")
                    frame = newF-S
                    check_store(frame-8, key, "repair_push_key")
                    check_store(frame-16, target, "repair_push_target")
                    flag_value = row["effects"][event_index]["value"]
                    assert flag_value["source"] == "repair_pushfq_image_unknown" and flag_value["symbol"] == f"pushfq_image(phase20_a{a}_step{j}_repair)"
                    check_store(frame-24, number(flag_value, env), "repair_push_flags")
                    copy = row["effects"][event_index]
                    event_index += 1
                    assert (copy["kind"], copy["source_offset_from_S"], copy["destination_offset_from_S"], copy["bytes"]) == ("copy_256", oldF-S, frame, 256)
                    known = 0
                    for byte in range(256):
                        src, dst = oldF-S+byte, frame+byte
                        if src in memory:
                            memory[dst] = memory[src]
                            known += 1
                        else:
                            memory.pop(dst, None)
                    assert (copy["known_source_bytes"], copy["unknown_source_bytes"]) == (known, 256-known)
                    byte_copies += 1
                    if sample == 0:
                        repair_steps[j] += 1
                else:
                    assert row["repair_instruction_rvas"] is None
                check_store(frame-8, target, "native_dispatch_residual")
                assert event_index == len(row["effects"])
                assert row["output_frame_offset_from_S"] == frame
                state = {"handler_rva": expected["next_target_rva"], "source_rva": hex(start-5), "rolling_key_hex": expected["rolling_key_hex"], "saved_stack_offset": new_vsp}
                assert state == row["output_state"]
                branch_cases += 1
            assert c["final_frame_offset_from_S"] == frame and flatten(c["final_memory"], env) == memory
            frontier = c["frontier"]
            assert frontier["reason"] == "conditional_source_switch" and frontier["state"] == state
            assert state["handler_rva"] == "0x198850b2"
            assert number(frontier["source_pointer_value"], env) == shadow_read(memory, -80, 8)
            assert [p["boolean_value"] for p in frontier["alternatives"]] == [0, 1]
            for successor in frontier["alternatives"]:
                b = successor["boolean_value"]
                pref = 0x195451574 if b == 0 else 0x19545148e
                assert int(successor["preferred_pointer_va"], 16) == pref
                for d in (0, 65536, -65536, 1 << 32, -(1 << 32)):
                    branch_env = dict(env)
                    f = random_word("arbitrary_flags", branch_env)
                    branch_env["pushfq_after_nand32(phase18_step25)"] = (f & ~64) | ((1-b) << 6)
                    branch_env["DIR64_load_delta"] = d % (1 << 64)
                    assert number(frontier["source_pointer_value"], branch_env) == (pref+d) % (1 << 64)
                    # Same relocated-zero subtraction removes any tested delta.
                    assert ((pref+d) % (1 << 64)-d) % (1 << 64) == pref
                    pointer_checks += 1
                item = successor["source_read"]
                rva = pref-int(layout["image_base"], 16)-4
                at = independent_offset(layout, rva, 4)
                assert (item["rva"], int(item["file_offset"], 16), item["raw_hex"]) == (hex(rva), at, raw[at:at+4].hex())
                n = int.from_bytes(raw[at:at+4], "little") ^ (pref % (1 << 32))
                n = (n+0x2bfd132e) % (1 << 32)
                n = (-n) % (1 << 32)
                n = (~n) % (1 << 32)
                n = (-n) % (1 << 32)
                signed = struct.unpack("<i", n.to_bytes(4, "little"))[0]
                target = 0x197c5591+signed
                key = pref ^ n
                expected_state = {"handler_rva": hex(target), "source_rva": hex(rva), "rolling_key_hex": hex(key), "saved_stack_offset": -72}
                assert successor["state"] == expected_state and successor["frame_offset_from_S"] == frame
                assert successor["result"] == {"normalized_key_hex": hex(pref), "decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target), "rolling_key_hex": hex(key)}
                assert switch_dispatch(pref, int.from_bytes(raw[at:at+4], "little")) == successor["result"]
                expected_memory = dict(memory)
                assert len(successor["effects"]) == 1
                effect = successor["effects"][0]
                assert (effect["kind"], effect["offset_from_S"], effect["bytes"], effect["purpose"]) == ("store", frame-8, 8, "native_key_residual")
                assert number(effect["value"], env) == key
                before = shadow_read(memory, frame-8, 8)
                assert before is not None and number(effect["overwritten"], env) == before
                shadow_store(expected_memory, frame-8, 8, key)
                assert flatten(successor["memory"], env) == expected_memory
                final_states.add((a, b, tuple(expected_state.values()), frame))
    assert repair_steps == {0: 1, 1: 8, 2: 7} and len(final_states) == 32
    # Arbitrary sparse intervals and both actually observed frame displacements.
    copy_fixtures = 0
    for displacement in (16, 64, 80, 128, 256, 272):
        for sample in range(16):
            env = {"seed": sample, "S": 0x100000}
            snap = {str(i): {"bytes": 7 if i % 16 else 8, "value": {"symbol": f"cell{i}"}} for i in range(-64, 384, 8) if (i+sample)%24}
            mem = WordTraceMemory.from_dump("saved_stack_base", snap)
            shadow = flatten(snap, env)
            for i in range(256):
                if i in shadow:
                    shadow[i-displacement] = shadow[i]
                else:
                    shadow.pop(i-displacement, None)
            copy_forward_256(mem, 0, -displacement)
            assert flatten(mem.dump(), env) == shadow
            copy_fixtures += 1
    negative = []
    h = read(ROOT / cases[0]["frontier"]["handler_file"])
    assert recognize_switch(h["graph"])["supported"]
    def insert(label, code, mnemonic, operands):
        g = deepcopy(h["graph"])
        point = h["recognition"]["checkpoints"][label]["instruction"]["rva"]
        for b in g["blocks"]:
            for j, r in enumerate(b["instructions"]):
                if r["rva"] == point:
                    b["instructions"].insert(j, {"rva": "0x70000000", "bytes": code, "mnemonic": mnemonic, "operands": operands})
                    return g
        raise AssertionError(label)
    for label, code, mnemonic, operands in [("word_load", "49ffca", "dec", "r10"), ("key_normalize", "49ffc3", "inc", "r11"),
        ("key_save", "48ffc7", "inc", "rdi"), ("word_load", "488b00", "mov", "rax, qword ptr [rax]"), ("key_save", "50", "push", "rax")]:
        p = recognize_switch(insert(label, code, mnemonic, operands))
        assert not p["supported"]
        negative.append({"fixture": label+":"+mnemonic+" "+operands, "reason": p["reason"]})
    g = deepcopy(h["graph"])
    g["truncated"] = True
    assert not recognize_switch(g)["supported"]
    negative.append({"fixture": "truncated_graph"})
    try:
        pointer_cases({"symbol": "unrelated"}, cases[0]["frontier"]["boolean_term"])
        raise AssertionError("unrelated pointer accepted")
    except ValueError:
        negative.append({"fixture": "unrelated_pointer_source"})
    for a, f in ((16, -384), (0, -385), (-1, -383)):
        try:
            frame_condition(-64, f, a)
            raise AssertionError("bad alignment accepted")
        except ValueError:
            negative.append({"fixture": "invalid_residue_or_frame", "residue": a, "frame": f})
    outputs = [OUT / "summary.json"] + [ROOT / c["path"] for c in s["cases"]] + [ROOT / p for p in paths]
    for p in outputs:
        safe_json(read(p))
    result = {"passed": True, "validator_sha256": sha(Path(__file__)), "case_count": 16, "steps_per_case": 3,
        "conditional_successor_cases": len(final_states), "different_native_instruction_addresses": len(native),
        "relative_edge_records": edges, "live_write_span_checks": spans, "retained_flags_span_checks": flag_spans,
        "shadow_environments_per_case": 16, "shadow_store_checks": shadow_stores, "actual_path_copy_checks": byte_copies,
        "alignment_branch_checks": branch_cases, "source_pointer_delta_checks": pointer_checks,
        "repair_step_histogram": dict(repair_steps), "sparse_copy_fixture_cases": copy_fixtures, "negative_fixtures": negative,
        "independent_helpers": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in ("validate_core_static.py", "validate_flag_flow.py", "validate_stack_logic.py", "validate_stack_values.py", "validate_core_context.py")],
        "outputs_sha256": {str(p.relative_to(ROOT)): sha(p) for p in outputs},
        "limits": "Independent pure integer/physical-byte projections; no native runtime/emulation, full machine state, ABI parameter identity, gameplay consumer or timing proof"}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("outputs_sha256", "independent_helpers", "negative_fixtures")}))


if __name__ == "__main__":
    main()
