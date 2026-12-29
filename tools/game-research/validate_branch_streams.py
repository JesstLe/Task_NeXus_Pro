"""Check both constrained branches against original bytes and byte oracles."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-branches"
PRIOR = ROOT / "artifacts/game-research/core-geometry"
sys.path[:0] = [str(TOOLS), str(TOOLS / "python")]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_flag_flow import formula, number, evaluate, flatten, random_word, shadow_read, shadow_store, flag_word
from context_transport_model import register_family
from branch_stream_probe import recognize_all
from branch_constraints import constraints, narrow_memory, rewrite, preferred_from_loaded, FLAG, RDX, FLAG_FREE, RDX_FREE
from layout_switch_model import recognize_layout_switch, layout_dispatch
from stack_logic_model import term


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def environment(boolean, residue, sample):
    env = {"seed": sample, "S": 0x100000000+sample*65536+residue}
    free = random_word(FLAG_FREE, env)
    env[FLAG] = (free & ~0x841) | ((1-boolean) << 6)
    full = random_word(RDX_FREE, env)
    x = (1 if boolean == 0 else (0, 2, 0x7fffffff, 0x80000000, 0xffffffff)[sample % 5])
    env[RDX] = (full & 0xffffffff00000000) | x
    delta = random_word("DIR64_load_delta", env)
    env["runtime_image_base"] = (0x180000000+delta) % (1 << 64)
    return env


def independent_layout(recipe, preferred, word):
    mod = 1 << 32
    n = word ^ (preferred % mod)
    if recipe == "layout_switch_reverse_v1":
        bits = f"{n:032b}"
        n = int(bits[2:]+bits[:2], 2)
        n = (n+0x1fed2e37) % mod
        n = struct.unpack("<I", struct.pack(">I", n))[0] ^ 0x545d6720
        anchor = 0x197d6033
    else:
        assert recipe == "layout_switch_forward_v1"
        n = (n-0x0f2f0079) % mod
        n = (-n) % mod
        n = (n+1) % mod
        bits = f"{n:032b}"
        n = int(bits[1:]+bits[:1], 2)
        anchor = 0x1987173f
    signed = struct.unpack("<i", n.to_bytes(4, "little"))[0]
    return {"normalized_key_hex": hex(preferred), "decoded_offset_u32": n, "signed_offset": signed,
            "next_target_rva": hex(anchor+signed), "rolling_key_hex": hex(preferred ^ n)}


def main():
    s = read(OUT / "summary.json")
    for item in s["helper_hashes"]+s["dependencies"]:
        assert sha(ROOT / item["path"]) == item["sha256"]
    for path, expected in read(PRIOR / "validation.json")["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    raw = Path(s["source"]["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == s["source"]["sha256"]
    layout, directories = manual_pe(raw)
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    cases = [read(ROOT / c["path"]) for c in s["cases"]]
    assert {(c["boolean_value"], c["S_mod16"]) for c in cases} == {(b, a) for b in (0, 1) for a in range(16)}
    paths = sorted({r["handler_file"] for c in cases for r in c["steps"]} | {c["frontier"]["handler_file"] for c in cases} | set(s["next_layout_handler_files"]))
    native, edges, spans, flag_spans, fixed_profile_rows = {}, 0, 0, 0, 0
    for path in paths:
        h = read(ROOT / path)
        if h["attempts"]:
            assert recognize_all(h["graph"]) == h["attempts"]
        local = {}
        for block in h["graph"]["blocks"]:
            for row in block["instructions"]:
                rva, code = int(row["rva"], 16), bytes.fromhex(row["bytes"])
                pos = independent_offset(layout, rva, len(code))
                assert pos == int(row["file_offset"], 16) and raw[pos:pos+len(code)] == code
                decoded = list(decoder.disasm(code, rva))
                assert len(decoded) == 1 and (decoded[0].mnemonic, decoded[0].op_str, decoded[0].size) == (row["mnemonic"], row["operands"], len(code))
                assert int(row["va"], 16) == int(layout["image_base"], 16)+rva
                local[row["rva"]] = decoded[0]
                if row["rva"] in native:
                    assert native[row["rva"]] == row
                native[row["rva"]] = row
        for edge in h["graph"]["edges"]:
            ins = local[edge["from"]]
            assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type == X86_OP_IMM
            assert int(edge["to"], 16) == (ins.address+ins.size if edge["kind"] == "conditional_fallthrough" else ins.operands[0].imm)
            edges += 1
        proof = h["recognition"]
        if not proof:
            continue
        selected = set(proof.get("selected_candidate_block_rvas", [b["rva"] for b in h["graph"]["blocks"]]))
        omitted = {r["rva"] for r in proof.get("projection_omissions", [])}
        rows = [r for b in h["graph"]["blocks"] if b["rva"] in selected for r in b["instructions"] if r["rva"] not in omitted]
        for p in proof["checkpoints"].values():
            assert rows[p["index"]] == p["instruction"]
        for guard in proof["live_register_guards"]:
            actual = [r["rva"] for r in rows[slice(*guard["span"])] if guard["family"] in {register_family(decoder.reg_name(n)) for n in local[r["rva"]].regs_access()[1]}]
            assert actual == guard["writes"]
            spans += 1
        for f in proof.get("retained_flags_spans", [proof.get("retained_flags_span")]):
            if f and f["from"]:
                a, b = [proof["checkpoints"][f[k]]["index"] for k in ("from", "to")]
                assert not any(decoder.reg_name(n) in ("rflags", "eflags") for r in rows[a+1:b] for n in local[r["rva"]].regs_access()[1])
                flag_spans += 1
        if proof.get("profile_kind") == "whole_fixed_native_instruction_signature":
            canonical = "\n".join("|".join((r["rva"], r["bytes"], r["mnemonic"], r["operands"])) for r in rows)
            assert hashlib.sha256(canonical.encode()).hexdigest() == proof["signature"]
            assert len(rows) == proof["instructions"]
            fixed_profile_rows += len(rows)
    # Independently recover every recorded DIR64 entry rather than trust pefile.
    reloc_rva, reloc_size = directories[5]
    start = independent_offset(layout, reloc_rva, reloc_size)
    cursor, relocations = start, {}
    while cursor < start+reloc_size:
        page, size = struct.unpack_from("<II", raw, cursor)
        assert size >= 8 and size % 2 == 0 and cursor+size <= start+reloc_size
        for (v,) in struct.iter_unpack("<H", raw[cursor+8:cursor+size]):
            relocations[page+(v & 4095)] = v >> 12
        cursor += size
    assert all(relocations[r] == 10 for r in (0x197d6024, 0x19871722))
    source_flags = read(ROOT / "artifacts/game-research/core-flags/predicate-boundary.json")["predicate"]["prior_steps"][-1]["flags"]
    assert source_flags["symbol"] == FLAG and source_flags["known_arithmetic_bits"] == {"CF": 0, "OF": 0}
    narrowed_cells, store_checks, reads_checked, step_checks, layout_checks = 0, 0, 0, 0, 0
    recipes = Counter()
    all_states = {}
    for meta, case in zip(s["cases"], cases):
        assert sha(ROOT / meta["path"]) == meta["sha256"]
        boolean, residue = case["boolean_value"], case["S_mod16"]
        parent = read(ROOT / case["initial"]["parent_file"])
        assert sha(ROOT / case["initial"]["parent_file"]) == case["initial"]["parent_sha256"]
        alternative = next(a for a in parent["frontier"]["alternatives"] if a["boolean_value"] == boolean)
        assert case["constraints"] == case["initial"]["constraints"] == constraints(boolean)
        assert case["initial"]["state"] == alternative["state"] and case["initial"]["frame_offset_from_S"] == alternative["frame_offset_from_S"]
        assert set(case["initial"]["memory"]) == set(alternative["memory"])
        assert len(case["steps"]) == meta["projected_steps"] == 44
        for sample in range(16):
            env = environment(boolean, residue, sample)
            memory = flatten(case["initial"]["memory"], env)
            assert memory == flatten(alternative["memory"], env)
            for k, cell in alternative["memory"].items():
                assert case["initial"]["memory"][k]["bytes"] == cell["bytes"]
                narrowed_cells += 1
            state, frame = case["initial"]["state"], case["initial"]["frame_offset_from_S"]
            for j, row in enumerate(case["steps"]):
                assert row["step"] == j and row["input_state"] == state and row["input_frame_offset_from_S"] == frame
                assert sha(ROOT / row["handler_file"]) == row["handler_sha256"]
                kind = row["recipe"]
                assert kind in ("context_qword_transport_v1", "constant_qword_push_v1", "frame_qword_push_v1", "stack_add64_flags_v1")
                cursor = int(state["source_rva"], 16)
                width = 8 if kind == "constant_qword_push_v1" else 1 if kind in ("context_qword_transport_v1", "frame_qword_push_v1") else 0
                locations = ([(cursor-width, width)] if width else [])+[(cursor-width-4, 4)]
                assert len(locations) == len(row["source_reads"])
                for item, (rva, size) in zip(row["source_reads"], locations):
                    pos = independent_offset(layout, rva, size)
                    assert (item["rva"], int(item["file_offset"], 16), item["bytes"], item["raw_hex"]) == (hex(rva), pos, size, raw[pos:pos+size].hex())
                operand = int.from_bytes(bytes.fromhex(row["source_reads"][0]["raw_hex"]), "little") if width else None
                word = int.from_bytes(bytes.fromhex(row["source_reads"][-1]["raw_hex"]), "little")
                expected = formula(kind, int(state["rolling_key_hex"], 16), operand, word, int(state["handler_rva"], 16))
                assert all(row["result"][k] == val for k, val in expected.items()), (boolean, j, kind)
                pos = state["saved_stack_offset"]
                def load(at, size):
                    nonlocal reads_checked
                    n = shadow_read(memory, at, size)
                    assert n is not None
                    reads_checked += 1
                    return n
                if kind == "context_qword_transport_v1":
                    n = load(pos, 8)
                    outputs = [(frame+expected["context_frame_offset"], n)]
                    new = pos+8
                elif kind == "frame_qword_push_v1":
                    n = load(frame+expected["frame_offset_bytes"], 8)
                    new = pos-8
                    outputs = [(new, n)]
                elif kind == "constant_qword_push_v1":
                    new = pos-8
                    outputs = [(new, int(expected["decoded_value_hex"], 16))]
                else:
                    a, b = load(pos, 8), load(pos+8, 8)
                    n = (a+b) % (1 << 64)
                    flag_record = row["effects"][1]["value"]
                    flags = flag_word(flag_record, "add", a, b, n, 64, env)
                    new = pos
                    outputs = [(pos+8, n), (pos, flags)]
                for read_record in row["value_reads"]:
                    assert number(read_record["value"], env) == shadow_read(memory, read_record["offset_from_S"], read_record["bytes"])
                proof = row["conditional_proof"]
                if proof:
                    diff = new-frame-320
                    assert (proof["difference_bytes"], proof["CF"], proof["ZF"], proof["JA_taken"]) == (diff, int(diff<0), int(diff==0), diff>0)
                    assert diff > 0 and row["repair_instruction_rvas"] is None
                assert row["output_frame_offset_from_S"] == frame
                # No repair occurs in these44 steps; final save slot is checked
                # against actual native dispatch shape, not copied from effects.
                report = read(ROOT / row["handler_file"])
                dispatch = report["recognition"]["checkpoints"]["dispatch"]["instruction"]
                if dispatch["mnemonic"] == "ret":
                    n = (env["runtime_image_base"]+int(expected["next_target_rva"], 16)) % (1 << 64)
                    purpose = "native_dispatch_residual"
                else:
                    assert (dispatch["mnemonic"], dispatch["operands"]) == ("jmp", "rsi")
                    n = int(expected["rolling_key_hex"], 16)
                    purpose = "native_key_residual"
                outputs.append((frame-8, n))
                assert len(outputs) == len(row["effects"])
                for index, (at, n) in enumerate(outputs):
                    event = row["effects"][index]
                    assert (event["kind"], event["offset_from_S"], event["bytes"]) == ("store", at, 8)
                    assert event["purpose"] == (purpose if index == len(outputs)-1 else "data")
                    assert number(event["value"], env) == n, (boolean, residue, sample, j, index)
                    before = shadow_read(memory, at, 8)
                    assert (before is None and event["overwritten"] is None) or (event["overwritten"] is not None and number(event["overwritten"], env) == before)
                    shadow_store(memory, at, 8, n)
                    store_checks += 1
                state = {"handler_rva": expected["next_target_rva"], "source_rva": hex(cursor-width-4), "rolling_key_hex": expected["rolling_key_hex"], "saved_stack_offset": new}
                assert row["output_state"] == state
                step_checks += 1
                if sample == 0:
                    recipes[kind] += 1
            assert flatten(case["final_memory"], env) == memory and case["final_frame_offset_from_S"] == frame
            f = case["frontier"]
            assert f["reason"] == "register_layout_contract_change" and f["state"] == state
            p = f["profile"]
            assert p == read(ROOT / f["handler_file"])["recognition"]
            pref = 0x198e50f1a if boolean == 0 else 0x198e61591
            assert number(f["source_pointer_value"], env) == shadow_read(memory, -80, 8)
            assert number(f["source_pointer_value"], env) == (pref+env["DIR64_load_delta"]) % (1 << 64)
            assert preferred_from_loaded(f["source_pointer_value"]) == pref
            data_rva = pref-0x180000000+(-4 if boolean == 0 else 0)
            data_at = independent_offset(layout, data_rva, 4)
            item = f["source_read"]
            assert (item["rva"], int(item["file_offset"], 16), item["raw_hex"]) == (hex(data_rva), data_at, raw[data_at:data_at+4].hex())
            field = 0x197d6024 if boolean == 0 else 0x19871722
            field_at = independent_offset(layout, field, 8)
            assert (f["dir64_field"]["rva"], int(f["dir64_field"]["file_offset"], 16), f["dir64_field"]["type"], f["dir64_field"]["raw_hex"]) == (hex(field), field_at, 10, "00"*8)
            assert raw[field_at:field_at+8] == bytes(8)
            decoded = independent_layout(p["recipe"], pref, int.from_bytes(raw[data_at:data_at+4], "little"))
            assert decoded == f["result"]
            c = f["next_contract"]
            assert (c["source_cursor_register"], c["saved_cursor_register"], c["dispatch_target_register"]) == (("r11", "r8", "rbx") if boolean == 0 else ("r8", "r11", "rbp"))
            assert (c["source_cursor_rva"], c["saved_cursor_offset_from_S"], c["target_rva"], c["rolling_key_hex"], c["frame_offset_from_S"]) == (hex(data_rva+(0 if boolean == 0 else 4)), -72, decoded["next_target_rva"], decoded["rolling_key_hex"], frame)
            effect = f["effects"][0]
            assert len(f["effects"]) == 1 and effect["offset_from_S"] == frame-8 and effect["bytes"] == 8
            n = ((env["runtime_image_base"]+int(decoded["next_target_rva"], 16)) % (1 << 64)) if boolean == 0 else int(decoded["rolling_key_hex"], 16)
            assert number(effect["value"], env) == n and number(effect["overwritten"], env) == shadow_read(memory, frame-8, 8)
            post = dict(memory)
            shadow_store(post, frame-8, 8, n)
            assert flatten(f["post_memory"], env) == post
            layout_checks += 1
        all_states[boolean, residue] = tuple(case["frontier"]["next_contract"][k] for k in ("source_cursor_register", "saved_cursor_register", "target_rva", "source_cursor_rva", "rolling_key_hex"))
    assert len(all_states) == 32
    assert all(all_states[b, a] == all_states[b, 0] for b in (0, 1) for a in range(16))
    refinement_fixtures = 0
    for b in (0, 1):
        for seed in range(256):
            env = environment(b, seed % 16, seed)
            for t in ({"op": "opaque", "symbol": FLAG}, {"op": "extract", "arg": {"op": "opaque", "symbol": RDX}, "lsb": 0, "bits": 32},
                      {"op": "extract", "arg": {"op": "not", "arg": {"op": "opaque", "symbol": FLAG}}, "lsb": 6, "bits": 1},
                      {"op": "opaque", "symbol": "runtime_image_base"}):
                assert evaluate(t, env) == evaluate(rewrite(t, b), env)
                refinement_fixtures += 1
        assert rewrite({"op": "opaque", "symbol": "unrelated_flags"}, b) == {"op": "opaque", "symbol": "unrelated_flags"}
    formula_fixtures = 0
    for recipe in ("layout_switch_reverse_v1", "layout_switch_forward_v1"):
        for pref in (0, 1, 0xffffffff, 0x100000000, 0xffffffffffffffff):
            for word in (0, 1, 0x7fffffff, 0x80000000, 0xffffffff):
                assert layout_dispatch(recipe, pref, word) == independent_layout(recipe, pref, word)
                formula_fixtures += 1
    negative = []
    for b in (0, 1):
        f = next(c for c in cases if c["boolean_value"] == b)["frontier"]
        h = read(ROOT / f["handler_file"])
        assert recognize_layout_switch(h["graph"])["supported"]
        for name in ("changed_byte", "changed_text", "extra_instruction", "truncated", "wrong_root"):
            graph = deepcopy(h["graph"])
            row = graph["blocks"][0]["instructions"][0]
            if name == "changed_byte":
                row["bytes"] = "90"+row["bytes"][2:]
            elif name == "changed_text":
                row["operands"] = "rax, rax"
            elif name == "extra_instruction":
                graph["blocks"][0]["instructions"].append({"rva": "0x70000000", "bytes": "50", "mnemonic": "push", "operands": "rax"})
            elif name == "truncated":
                graph["truncated"] = True
            else:
                graph["blocks"][0]["rva"] = "0x70000000"
            p = recognize_layout_switch(graph)
            assert not p["supported"]
            negative.append({"recipe": f["profile"]["recipe"], "fixture": name, "reason": p["reason"]})
    for b in (-1, 2, 17):
        try:
            constraints(b)
            raise AssertionError("invalid Boolean accepted")
        except ValueError:
            negative.append({"fixture": "invalid_boolean", "value": b})
    for t in ({"op": "opaque", "symbol": "unrelated"}, {"op": "const", "hex": "0x100000"},
              {"op": "add", "args": [{"op": "opaque", "symbol": "DIR64_load_delta"}]*2}):
        try:
            preferred_from_loaded({"symbol": "invalid_pointer", "term": t})
            raise AssertionError("unproved pointer accepted")
        except ValueError:
            negative.append({"fixture": "unproved_pointer"})
    outputs = [OUT / "summary.json"]+[ROOT / m["path"] for m in s["cases"]]+[ROOT / p for p in paths]
    for path in outputs:
        safe_json(read(path))
    result = {"passed": True, "validator_sha256": sha(Path(__file__)), "case_count": 32,
        "steps_per_case": 44, "conditional_step_instances": 1408, "recipe_counts_case_instances": dict(recipes),
        "different_native_instruction_addresses": len(native), "relative_edge_records": edges,
        "live_write_span_checks": spans, "retained_flags_span_checks": flag_spans, "whole_fixed_profile_instruction_checks": fixed_profile_rows,
        "shadow_environments_per_case": 16, "initial_narrowed_cell_checks": narrowed_cells,
        "shadow_store_checks": store_checks, "shadow_value_reads": reads_checked, "shadow_step_checks": step_checks,
        "layout_transition_checks": layout_checks, "refinement_fixture_checks": refinement_fixtures,
        "layout_formula_boundary_checks": formula_fixtures, "negative_fixtures": negative,
        "independent_helpers": [{"path": str((TOOLS / n).relative_to(ROOT)), "sha256": sha(TOOLS / n)} for n in ("validate_core_static.py", "validate_flag_flow.py", "validate_stack_logic.py", "validate_stack_values.py", "validate_core_context.py")],
        "outputs_sha256": {str(p.relative_to(ROOT)): sha(p) for p in outputs},
        "limits": "Conditional file-byte and pure bit/byte projections only; no native execution/emulation, full machine snapshot, ABI meaning or gameplay timing proven"}
    save = OUT / "validation.json"
    save.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("outputs_sha256", "negative_fixtures", "independent_helpers")}))


if __name__ == "__main__":
    main()
