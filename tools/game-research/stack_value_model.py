"""Reviewed fixed stack-value projections, not an arbitrary instruction emulator."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / "python"))
import capstone as cs
from capstone.x86 import X86_OP_MEM, X86_OP_IMM
from context_transport_model import register_family

CONST = [
    ("value_pointer", "sub", "r10, 8"), ("value_load", "mov", "rbp, qword ptr [r10]"),
    ("value_xor", "xor", "rbp, rdi"), ("value_rol", "rol", "rbp, 1"),
    ("value_neg1", "neg", "rbp"), ("value_dec", "dec", "rbp"), ("value_neg2", "neg", "rbp"),
    ("value_swap", "bswap", "rbp"), ("value_ror", "ror", "rbp, 1"),
    ("key_value_update", "xor", "rdi, rbp"), ("stack_allocate", "sub", "r9, 8"),
    ("stack_store", "mov", "qword ptr [r9], rbp"), ("word_pointer", "sub", "r10, 4"),
    ("word_load", "mov", "edx, dword ptr [r10]"), ("word_xor", "xor", "edx, edi"),
    ("word_inc", "inc", "edx"), ("word_xor2", "xor", "edx, 0x27700290"),
    ("word_dec", "dec", "edx"), ("word_neg1", "neg", "edx"), ("word_swap", "bswap", "edx"),
    ("word_add", "add", "edx, 0x6b88627f"), ("word_neg2", "neg", "edx"), ("word_ror", "ror", "edx, 3"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rsi, rdx")]
FRAME = [
    ("operand_pointer", "sub", "r10, 1"), ("operand_load", "movzx", "ecx, byte ptr [r10]"),
    ("operand_xor", "xor", "cl, dil"), ("operand_ror", "ror", "cl, 1"),
    ("operand_xor2", "xor", "cl, 0xb6"), ("operand_add", "add", "cl, 0x77"),
    ("operand_xor3", "xor", "cl, 0xc7"), ("key_byte_update", "xor", "dil, cl"),
    ("frame_load", "mov", "rbp, qword ptr [rsp + rcx]"), ("stack_allocate", "sub", "r9, 8"),
    ("stack_store", "mov", "qword ptr [r9], rbp"), ("word_pointer", "sub", "r10, 4"),
    ("word_load", "mov", "ebx, dword ptr [r10]"), ("word_xor", "xor", "ebx, edi"),
    ("word_swap1", "bswap", "ebx"), ("word_add", "add", "ebx, 0x5059406b"),
    ("word_swap2", "bswap", "ebx"), ("word_ror", "ror", "ebx, 3"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ebx"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "rbx, ebx"), ("target_add", "add", "rsi, rbx")]
TAIL = [("frame_limit", "lea", "rbx, [rsp + 0x140]"), ("stack_compare", "cmp", "r9, rbx"),
        ("guard_ja", "ja", "0x198c3d67"), ("dispatch_push", "push", "rsi"), ("dispatch", "ret", "")]
ADD = [
    ("left_load", "mov", "rbx, qword ptr [r9]"), ("right_load", "mov", "rdx, qword ptr [r9 + 8]"),
    ("value_add", "add", "rbx, rdx"), ("result_store", "mov", "qword ptr [r9 + 8], rbx"),
    ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r9]"),
    ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "ecx, dword ptr [r10]"),
    ("word_xor", "xor", "ecx, edi"), ("word_dec", "dec", "ecx"), ("word_rol", "rol", "ecx, 1"),
    ("word_inc", "inc", "ecx"), ("word_xor2", "xor", "ecx, 0x137f5c72"),
    ("word_ror", "ror", "ecx, 3"), ("word_xor3", "xor", "ecx, 0x174a2375"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ecx"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "rcx, ecx"), ("target_add", "add", "rsi, rcx"),
    ("dispatch_push", "push", "rsi"), ("dispatch", "ret", "")]
CURSOR = [
    ("cursor_copy", "mov", "r11, r9"), ("stack_allocate", "sub", "r9, 8"), ("stack_store", "mov", "qword ptr [r9], r11"),
    ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "ebp, dword ptr [r10]"), ("word_xor", "xor", "ebp, edi"),
    ("word_xor2", "xor", "ebp, 0x3522628f"), ("word_swap1", "bswap", "ebp"), ("word_add1", "add", "ebp, 0x11fe3012"),
    ("word_swap2", "bswap", "ebp"), ("word_ror", "ror", "ebp, 3"), ("word_add2", "add", "ebp, 0xb0e3802"), ("word_swap3", "bswap", "ebp"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ebp"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "rbp, ebp"), ("target_add", "add", "rsi, rbp")]
STORE = [
    ("address_load", "mov", "rcx, qword ptr [r9]"), ("source_load", "mov", "r11, qword ptr [r9 + 8]"),
    ("stack_advance", "add", "r9, 0x10"), ("indirect_store", "mov", "qword ptr ss:[rcx], r11"),
    ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "edx, dword ptr [r10]"), ("word_xor", "xor", "edx, edi"),
    ("word_neg", "neg", "edx"), ("word_add", "add", "edx, 0x6c1c67d0"), ("word_xor2", "xor", "edx, 0x59827513"), ("word_dec", "dec", "edx"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rsi, rdx"), ("dispatch", "jmp", "rsi")]
ALLOWED = {"mov", "movabs", "movzx", "movsx", "movsxd", "lea", "add", "sub", "xor", "or", "and", "adc", "sbb", "neg", "not", "inc", "dec",
           "rol", "ror", "rcl", "rcr", "sal", "shl", "shr", "sar", "shld", "shrd", "bswap", "btr", "bts", "btc", "bt", "bsf", "bsr",
           "pop", "push", "pushfq", "cmp", "test", "stc", "clc", "cmc", "xchg", "xadd", "nop", "jmp", "ja", "ret", "imul", "mul", "cwd", "cdq", "cqo"}


def selected_candidate(graph, required_branches=1):
    """Collect a reviewed path candidate; any JA condition is proved separately."""
    if graph["truncated"] or len(graph["root_rvas"]) != 1:
        return None, "bounded_or_multiple_root_graph"
    blocks = {b["rva"]: b for b in graph["blocks"]}
    current, path, seen, branches = graph["root_rvas"][0], [], set(), []
    while current not in seen:
        seen.add(current)
        b = blocks.get(current)
        if not b or not b["instructions"]:
            return None, "missing_candidate_block"
        path.append(b)
        last = b["instructions"][-1]
        terminal = (last["mnemonic"], last["operands"])
        if terminal in (("ret", ""), ("jmp", "rsi")):
            expected_stop = "return_target_unresolved" if terminal[0] == "ret" else "indirect_jump_unresolved"
            if len(branches) != required_branches or b["stop"] != expected_stop:
                return None, "different_dispatch_boundary"
            return {"blocks": path, "branches": branches}, None
        if last["mnemonic"] not in ("jmp", "ja") or not last["operands"].startswith("0x"):
            return None, "unreviewed_control_effect"
        edges = [e for e in graph["edges"] if e["from"] == last["rva"]]
        if last["mnemonic"] == "jmp":
            if len(edges) != 1 or edges[0]["to"] != last["operands"] or edges[0]["kind"] != "direct_jump":
                return None, "unmatched_direct_edge"
        else:
            taken = [e for e in edges if e["to"] == last["operands"]]
            fall = [e for e in edges if e["kind"] == "conditional_fallthrough"]
            if len(edges) != 2 or len(taken) != 1 or len(fall) != 1:
                return None, "unmatched_conditional_edges"
            if int(fall[0]["to"], 16) != int(last["rva"], 16) + len(bytes.fromhex(last["bytes"])):
                return None, "bad_fallthrough_address"
            branches.append({"rva": last["rva"], "taken": last["operands"], "unselected": fall[0]["to"]})
        current = last["operands"]
    return None, "candidate_cycle"


def recognize_value(graph, kind):
    if kind not in ("constant_qword_push_v1", "frame_qword_push_v1", "stack_add64_flags_v1", "saved_cursor_push_v1", "stack_indirect_qword_store_v1"):
        raise ValueError("Unreviewed projection kind")
    is_add, is_cursor, is_store = kind == "stack_add64_flags_v1", kind == "saved_cursor_push_v1", kind == "stack_indirect_qword_store_v1"
    selected, reason = selected_candidate(graph, 0 if is_add or is_store else 1)
    if reason:
        return {"supported": False, "reason": reason}
    rows = [r for b in selected["blocks"] for r in b["instructions"]]
    checkpoints = STORE if is_store else ADD if is_add else (CURSOR if is_cursor else CONST if kind == "constant_qword_push_v1" else FRAME) + TAIL
    dispatch_jump = selected["blocks"][-1]["instructions"][-1]["mnemonic"] == "jmp"
    if dispatch_jump:
        if not is_add and not is_store:
            return {"supported": False, "reason": "different_guarded_dispatch"}
        if not is_store:
            checkpoints = checkpoints[:-2] + [("dispatch", "jmp", "rsi")]
    elif is_store:
        checkpoints = checkpoints[:-1] + [("dispatch_push", "push", "rsi"), ("dispatch", "ret", "")]
    points, cursor = {}, 0
    for label, mnemonic, operands in checkpoints:
        found = next((j for j in range(cursor, len(rows)) if (rows[j]["mnemonic"], rows[j]["operands"]) == (mnemonic, operands)), None)
        if found is None:
            return {"supported": False, "reason": "checkpoint_missing", "missing": label}
        points[label] = found
        cursor = found + 1
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    decoded = []
    for row in rows:
        ins = list(decoder.disasm(bytes.fromhex(row["bytes"]), int(row["rva"], 16)))
        if len(ins) != 1 or (ins[0].size, ins[0].mnemonic, ins[0].op_str) != (len(bytes.fromhex(row["bytes"])), row["mnemonic"], row["operands"]):
            return {"supported": False, "reason": "instruction_text_bytes_mismatch"}
        decoded.append(ins[0])
    writes = [{register_family(decoder.reg_name(reg)) for reg in ins.regs_access()[1]} for ins in decoded]
    def indexes(labels):
        return [points[x] for x in labels]
    def span(family, begin, end, labels):
        return family, 0 if begin is None else points[begin], len(rows) if end is None else points[end] + 1, indexes(labels)
    specs = [] if is_add or is_cursor or is_store else [span("r9", None, None, ["stack_allocate"]),
             span("r10", None, None, ["value_pointer" if kind == "constant_qword_push_v1" else "operand_pointer", "word_pointer"]),
             span("rsp", None, None, ["key_save", "key_restore", "dispatch_push", "dispatch"]),
             span("rsi", None, None, ["target_add"]), span("rbx", "frame_limit", "stack_compare", ["frame_limit"]),
             span("rdi", None, "key_save", ["key_value_update" if kind == "constant_qword_push_v1" else "key_byte_update"]),
             span("rdi", "key_restore", None, ["key_restore"])]
    if is_store:
        specs = [span("r9", None, None, ["stack_advance"]), span("r10", None, None, ["word_pointer"]),
                 span("rsp", None, None, ["key_save", "key_restore"] + ([] if dispatch_jump else ["dispatch_push", "dispatch"])), span("rsi", None, None, ["target_add"]),
                 span("rdi", None, "key_save", []), span("rdi", "key_restore", None, ["key_restore"]),
                 span("rcx", "address_load", "indirect_store", ["address_load"]), span("r11", "source_load", "indirect_store", ["source_load"]),
                 span("rdx", "word_load", "target_add", [x[0] for x in STORE if x[0].startswith("word_") and x[0] != "word_pointer"])]
        memory_labels = ["address_load", "source_load", "indirect_store", "word_load", "key_word_update"]
    elif is_add:
        specs = [span("r9", None, None, []), span("r10", None, None, ["word_pointer"]),
                 span("rsp", None, None, ["flags_save", "flags_store", "key_save", "key_restore"] + ([] if dispatch_jump else ["dispatch_push", "dispatch"])),
                 span("rsi", None, None, ["target_add"]), span("rdi", None, "key_save", []), span("rdi", "key_restore", None, ["key_restore"]),
                 span("rbx", "left_load", "result_store", ["left_load", "value_add"]), span("rdx", "right_load", "value_add", ["right_load"]),
                 span("rcx", "word_load", "target_add", [x[0] for x in ADD if x[0].startswith("word_") and x[0] != "word_pointer"])]
        memory_labels = ["left_load", "right_load", "result_store", "flags_store", "word_load", "key_word_update"]
    elif is_cursor:
        specs = [span("r9", None, None, ["stack_allocate"]), span("r10", None, None, ["word_pointer"]),
                 span("rsp", None, None, ["key_save", "key_restore", "dispatch_push", "dispatch"]),
                 span("rsi", None, None, ["target_add"]), span("rdi", None, "key_save", []), span("rdi", "key_restore", None, ["key_restore"]),
                 span("r11", "cursor_copy", "stack_store", ["cursor_copy"]), span("rbx", "frame_limit", "stack_compare", ["frame_limit"]),
                 span("rbp", "word_load", "target_add", [x[0] for x in CURSOR if x[0].startswith("word_") and x[0] != "word_pointer"])]
        memory_labels = ["stack_store", "word_load", "key_word_update"]
    elif kind == "constant_qword_push_v1":
        specs += [span("rbp", "value_load", "stack_store", [x[0] for x in CONST if x[0].startswith("value_") and x[0] != "value_pointer"]),
                  span("rdx", "word_load", "target_add", [x[0] for x in CONST if x[0].startswith("word_") and x[0] != "word_pointer"])]
        memory_labels = ["value_load", "stack_store", "word_load", "key_word_update"]
    else:
        specs += [span("rbp", "frame_load", "stack_store", ["frame_load"]),
                  span("rcx", "operand_load", "frame_load", [x[0] for x in FRAME if x[0].startswith("operand_") and x[0] != "operand_pointer"]),
                  span("rbx", "word_load", "target_add", [x[0] for x in FRAME if x[0].startswith("word_") and x[0] != "word_pointer"])]
        memory_labels = ["operand_load", "frame_load", "stack_store", "word_load", "key_word_update"]
    guards = []
    for family, start, end, expected in specs:
        actual = [j for j in range(start, end) if family in writes[j]]
        if actual != expected:
            return {"supported": False, "reason": "live_write_mismatch", "family": family, "expected": expected, "actual": actual}
        guards.append({"family": family, "span": [start, end], "writes": [rows[j]["rva"] for j in actual]})
    flags_from, flags_to = (None, None) if is_store else ("value_add", "flags_save") if is_add else ("stack_compare", "guard_ja")
    if not is_store and any("rflags" in w or "eflags" in w for w in writes[points[flags_from] + 1:points[flags_to]]):
        return {"supported": False, "reason": "retained_flags_overwritten"}
    memory = []
    allowed_memory = set(indexes(memory_labels))
    for j, ins in enumerate(decoded):
        if ins.mnemonic not in ALLOWED and not ins.mnemonic.startswith(("set", "cmov")):
            return {"supported": False, "reason": "unmodeled_instruction", "rva": rows[j]["rva"]}
        stack_labels = (["flags_save", "flags_store"] if is_add else []) + ["key_save", "key_restore"] + ([] if dispatch_jump else ["dispatch_push", "dispatch"])
        if ins.mnemonic in ("push", "pushfq", "pop", "ret") and j not in indexes(stack_labels):
            return {"supported": False, "reason": "unmodeled_stack_effect", "rva": rows[j]["rva"]}
        if ins.mnemonic == "ja" and (is_add or j != points["guard_ja"]):
            return {"supported": False, "reason": "unmodeled_condition"}
        for op in ins.operands:
            if op.type == X86_OP_MEM and ins.mnemonic not in ("lea", "nop"):
                if j not in allowed_memory:
                    return {"supported": False, "reason": "unmodeled_memory", "rva": rows[j]["rva"]}
                memory.append({"rva": rows[j]["rva"], "bytes": op.size, "access": op.access})
        if ins.mnemonic in ("jmp", "ja"):
            if dispatch_jump and j == points["dispatch"]:
                continue
            if len(ins.operands) != 1 or ins.operands[0].type != X86_OP_IMM or int(rows[j]["operands"], 16) != ins.operands[0].imm:
                return {"supported": False, "reason": "different_jump_encoding"}
    return {"supported": True, "recipe": kind, "selected_candidate_block_rvas": [b["rva"] for b in selected["blocks"]],
            "conditional_candidate": None if is_add or is_store else selected["branches"][0], "checkpoints": {k: {"index": j, "instruction": rows[j]} for k, j in points.items()},
            "live_register_guards": guards, "retained_flags_span": {"from": flags_from, "to": flags_to, "intervening_writes": []}, "memory_operands": memory,
            "candidate_instruction_records": len(rows), "requires_taken_branch_proof": not is_add and not is_store, "dispatch_form": "jmp_rsi" if dispatch_jump else "push_rsi_ret",
            "limits": "Candidate projection only until stack inequality is proved. Assumes normal completion and unchanged code/data; unknown registers remain symbols. No game execution/emulation."}


def frame_guard(saved_stack_offset, allocation=384, alignment=16, limit=320):
    """S=saved base; F=align_down(S-allocation,alignment), without address wrap."""
    if allocation != 384 or alignment != 16 or limit != 320:
        return {"proved_taken": False, "reason": "different_frame_contract"}
    differences = [saved_stack_offset + allocation + residue - limit for residue in range(alignment)]
    return {"proved_taken": min(differences) > 0, "saved_stack_offset_after_push": saved_stack_offset,
            "scratch_base_expression": "F = S - 384 - (S mod 16)", "comparison_expression": "(S + offset) > (F + 320)",
            "all_sixteen_differences_bytes": differences, "cf": 0 if min(differences) >= 0 else None,
            "zf": 0 if min(differences) > 0 else None, "assumptions": "Ordinary valid stack addresses with no 64-bit address wrap; unchanged scratch base; all S mod16 cases included."}


def rotate(value, bits, amount):
    amount %= bits
    value %= 1 << bits
    return ((value << amount) | (value >> ((bits - amount) % bits))) % (1 << bits)


def byte_swap(value, bits):
    return int.from_bytes((value % (1 << bits)).to_bytes(bits // 8, "little"), "big")


def fold_value(kind, key, encoded_value, encoded_word, target_rva):
    u32, u64 = (1 << 32) - 1, (1 << 64) - 1
    if kind == "constant_qword_push_v1":
        v = rotate(encoded_value ^ key, 64, 1)
        v = (-v) & u64
        v = (v - 1) & u64
        v = (-v) & u64
        value = rotate(byte_swap(v, 64), 64, 63)
        intermediate_key = key ^ value
        word = ((encoded_word ^ (intermediate_key & u32)) + 1) & u32
        word ^= 0x27700290
        word = (word - 1) & u32
        word = byte_swap((-word) & u32, 32)
        word = (word + 0x6b88627f) & u32
        word = rotate((-word) & u32, 32, 29)
        extra = {"decoded_value_hex": hex(value)}
    elif kind == "frame_qword_push_v1":
        offset = rotate(encoded_value ^ (key & 0xff), 8, 7) ^ 0xb6
        offset = ((offset + 0x77) & 0xff) ^ 0xc7
        intermediate_key = key ^ offset
        word = byte_swap(encoded_word ^ (intermediate_key & u32), 32)
        word = (word + 0x5059406b) & u32
        word = rotate(byte_swap(word, 32), 32, 29)
        extra = {"frame_offset_bytes": offset}
    elif kind == "stack_add64_flags_v1":
        intermediate_key = key
        word = ((encoded_word ^ (key & u32)) - 1) & u32
        word = (rotate(word, 32, 1) + 1) & u32
        word ^= 0x137f5c72
        word = rotate(word, 32, 29) ^ 0x174a2375
        extra = {}
    elif kind == "saved_cursor_push_v1":
        intermediate_key = key
        word = encoded_word ^ (key & u32) ^ 0x3522628f
        word = (byte_swap(word, 32) + 0x11fe3012) & u32
        word = (rotate(byte_swap(word, 32), 32, 29) + 0x0b0e3802) & u32
        word = byte_swap(word, 32)
        extra = {}
    elif kind == "stack_indirect_qword_store_v1":
        intermediate_key = key
        word = (-(encoded_word ^ (key & u32)) + 0x6c1c67d0) & u32
        word = ((word ^ 0x59827513) - 1) & u32
        extra = {}
    else:
        raise ValueError("Unreviewed projection kind")
    signed = word if word < 1 << 31 else word - (1 << 32)
    return {**extra, "key_after_operand_hex": hex(intermediate_key), "decoded_offset_u32": word, "signed_offset": signed,
            "next_target_rva": hex(target_rva + signed), "rolling_key_hex": hex(intermediate_key ^ word)}


def symbolic_add64(left, right, step):
    """Only evaluate literal pairs or x+0; other snapshots remain expressions."""
    a, b = left.get("value_u64_hex"), right.get("value_u64_hex")
    if a is not None and b is not None:
        value = (int(a, 16) + int(b, 16)) % (1 << 64)
        result = {"symbol": hex(value), "value_u64_hex": hex(value), "source": "literal_add64"}
    elif a == "0x0":
        result = dict(right)
    elif b == "0x0":
        result = dict(left)
    elif (left.get("base") == "saved_stack_base" and b is not None) or (right.get("base") == "saved_stack_base" and a is not None):
        address, literal = (left, int(b, 16)) if b is not None else (right, int(a, 16))
        signed = literal if literal < (1 << 63) else literal - (1 << 64)
        offset = address["offset_bytes"] + signed
        result = {"symbol": f"saved_stack_base{offset:+#x}", "source": "symbolic_address_add64", "base": "saved_stack_base", "offset_bytes": offset}
    else:
        result = {"symbol": f"add64_result(step{step})", "source": "symbolic_add64", "operands": [left["symbol"], right["symbol"]]}
    flags = {"symbol": f"pushfq_after_add64(step{step})", "source": "pushfq_after_add64",
             "operands": [left["symbol"], right["symbol"]], "known_arithmetic_bits": {"CF": 0, "OF": 0, "AF": 0} if a == "0x0" or b == "0x0" else {},
             "limits": "Full RFLAGS value unknown; other bits and unknown operands are not invented."}
    return result, flags
