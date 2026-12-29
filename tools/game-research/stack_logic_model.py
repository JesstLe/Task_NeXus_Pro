"""Reviewed native value slices and pure 64-bit value expressions."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).parent / "python"))
import capstone as cs
from capstone.x86 import X86_OP_MEM
from stack_value_model import selected_candidate, ALLOWED, rotate, TAIL
from context_transport_model import register_family

NOR = [("left_load", "mov", "rdx, qword ptr [r9]"), ("right_load", "mov", "r11, qword ptr [r9 + 8]"),
       ("left_not", "not", "rdx"), ("right_not", "not", "r11"), ("value_and", "and", "rdx, r11"),
       ("result_store", "mov", "qword ptr [r9 + 8], rdx"), ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r9]"),
       ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "ecx, dword ptr [r10]"), ("word_xor", "xor", "ecx, edi"),
       ("word_not", "not", "ecx"), ("word_sub", "sub", "ecx, 0x798c63d1"), ("word_ror", "ror", "ecx, 3"),
       ("word_add", "add", "ecx, 0x2f29438e"), ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ecx"),
       ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rcx, ecx"), ("target_add", "add", "rsi, rcx"),
       ("dispatch_push", "push", "rsi"), ("dispatch", "ret", "")]
LOAD = [("address_load", "mov", "rbx, qword ptr [r9]"), ("indirect_load", "mov", "rbp, qword ptr ss:[rbx]"),
        ("result_store", "mov", "qword ptr [r9], rbp"), ("word_pointer", "sub", "r10, 4"),
        ("word_load", "mov", "eax, dword ptr [r10]"), ("word_xor", "xor", "eax, edi"), ("word_rol1", "rol", "eax, 1"),
        ("word_dec", "dec", "eax"), ("word_rol2", "rol", "eax, 2"), ("word_inc", "inc", "eax"),
        ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], eax"), ("key_restore", "pop", "rdi"),
        ("word_sign", "movsxd", "rax, eax"), ("target_add", "add", "rsi, rax")]
RESET = [("cursor_assign", "mov", "r9, qword ptr [r9]"), ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "ecx, dword ptr [r10]"),
         ("word_xor", "xor", "ecx, edi"), ("word_add", "add", "ecx, 0x29896f60"), ("word_rol1", "rol", "ecx, 1"),
         ("word_not", "not", "ecx"), ("word_rol2", "rol", "ecx, 2"),
         ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ecx"), ("key_restore", "pop", "rdi"),
         ("word_sign", "movsxd", "rcx, ecx"), ("target_add", "add", "rsi, rcx")]
PUSH32 = [("value_pointer", "sub", "r10, 4"), ("value_load", "mov", "eax, dword ptr [r10]"), ("value_xor", "xor", "eax, edi"),
          ("value_not1", "not", "eax"), ("value_dec", "dec", "eax"), ("value_neg", "neg", "eax"), ("value_not2", "not", "eax"),
          ("value_add1", "add", "eax, 0x58037221"), ("value_rol", "rol", "eax, 1"), ("value_add2", "add", "eax, 0x20227bd0"),
          ("key1_save", "push", "rdi"), ("key1_update", "xor", "dword ptr [rsp], eax"), ("key1_restore", "pop", "rdi"),
          ("stack_allocate", "sub", "r9, 4"), ("value_store", "mov", "dword ptr [r9], eax"),
          ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "r8d, dword ptr [r10]"), ("word_xor", "xor", "r8d, edi"),
          ("word_inc", "inc", "r8d"), ("word_not", "not", "r8d"), ("word_dec", "dec", "r8d"), ("word_xor2", "xor", "r8d, 0x513e0a72"),
          ("key2_save", "push", "rdi"), ("key2_update", "xor", "dword ptr [rsp], r8d"), ("key2_restore", "pop", "rdi"),
          ("word_sign", "movsxd", "r8, r8d"), ("target_add", "add", "rsi, r8")]
LOAD32 = [("address_load", "mov", "rdx, qword ptr [r9]"), ("indirect_load", "mov", "r8d, dword ptr ss:[rdx]"),
          ("stack_advance", "add", "r9, 4"), ("result_store", "mov", "dword ptr [r9], r8d"),
          ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "ebx, dword ptr [r10]"), ("word_xor", "xor", "ebx, edi"),
          ("word_rol1", "rol", "ebx, 1"), ("word_dec", "dec", "ebx"), ("word_xor2", "xor", "ebx, 0x3d276aa0"), ("word_rol2", "rol", "ebx, 2"),
          ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ebx"), ("key_restore", "pop", "rdi"),
          ("word_sign", "movsxd", "rbx, ebx"), ("target_add", "add", "rsi, rbx")]
NAND32 = [("left_load", "mov", "edx, dword ptr [r9]"), ("right_load", "mov", "r11d, dword ptr [r9 + 4]"),
          ("stack_allocate", "sub", "r9, 4"), ("left_not", "not", "edx"), ("right_not", "not", "r11d"),
          ("value_or", "or", "edx, r11d"), ("result_store", "mov", "dword ptr [r9 + 8], edx"),
          ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r9]"),
          ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "edx, dword ptr [r10]"), ("word_xor", "xor", "edx, edi"),
          ("word_sub", "sub", "edx, 0x334b453d"), ("word_neg", "neg", "edx"), ("word_inc", "inc", "edx"),
          ("word_rol", "rol", "edx, 1"), ("word_xor2", "xor", "edx, 0x2f2b0a55"),
          ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"), ("key_restore", "pop", "rdi"),
          ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rsi, rdx")]
ADD32 = [("left_load", "mov", "ecx, dword ptr [r9]"), ("right_load", "mov", "r11d, dword ptr [r9 + 4]"),
         ("stack_allocate", "sub", "r9, 4"), ("value_add", "add", "ecx, r11d"), ("result_store", "mov", "dword ptr [r9 + 8], ecx"),
         ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r9]"),
         ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "eax, dword ptr [r10]"), ("word_xor", "xor", "eax, edi"),
         ("word_sub", "sub", "eax, 0x7f98594b"), ("word_ror", "ror", "eax, 3"), ("word_add1", "add", "eax, 0x1e1b0806"),
         ("word_not", "not", "eax"), ("word_add2", "add", "eax, 0x5ea8524a"),
         ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], eax"), ("key_restore", "pop", "rdi"),
         ("word_sign", "movsxd", "rax, eax"), ("target_add", "add", "rsi, rax")]
CONTEXT32 = [("source_load", "mov", "r8d, dword ptr [r9]"), ("stack_advance", "add", "r9, 4"),
             ("operand_pointer", "sub", "r10, 1"), ("operand_load", "movzx", "eax, byte ptr [r10]"),
             ("operand_xor", "xor", "al, dil"), ("operand_rol", "rol", "al, 1"), ("operand_add", "add", "al, 0xf6"),
             ("operand_xor2", "xor", "al, 0x56"), ("operand_sub", "sub", "al, 0xbb"), ("operand_neg", "neg", "al"),
             ("operand_xor3", "xor", "al, 0xb5"), ("operand_ror", "ror", "al, 1"), ("key_byte_update", "xor", "dil, al"),
             ("frame_store", "mov", "dword ptr [rsp + rax], r8d"), ("word_pointer", "sub", "r10, 4"),
             ("word_load", "mov", "eax, dword ptr [r10]"), ("word_xor", "xor", "eax, edi"), ("word_swap", "bswap", "eax"),
             ("word_neg1", "neg", "eax"), ("word_sub", "sub", "eax, 0x205a3de1"), ("word_xor2", "xor", "eax, 0x42992d95"),
             ("word_neg2", "neg", "eax"), ("word_ror", "ror", "eax, 1"),
             ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], eax"), ("key_restore", "pop", "rdi"),
             ("word_sign", "movsxd", "rax, eax"), ("target_add", "add", "rsi, rax")]


def review_plain(graph, recipe, roles, rule_guards, memory_roles, flag_roles=None, cursor_writes=None, guarded=False, common_specs=None, stack_override=None, additional_flags=()):
    path, reason = selected_candidate(graph, int(guarded))
    if reason:
        return {"supported": False, "reason": reason}
    rows = [r for b in path["blocks"] for r in b["instructions"]]
    jump = (rows[-1]["mnemonic"], rows[-1]["operands"]) == ("jmp", "rsi")
    checkpoints = roles + ([("dispatch", "jmp", "rsi")] if jump else [("dispatch_push", "push", "rsi"), ("dispatch", "ret", "")])
    points, cursor = {}, 0
    for label, mnemonic, operands in checkpoints:
        at = next((i for i in range(cursor, len(rows)) if (rows[i]["mnemonic"], rows[i]["operands"]) == (mnemonic, operands)), None)
        if at is None:
            return {"supported": False, "reason": "checkpoint_missing", "missing": label}
        points[label], cursor = at, at + 1
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    decoded = []
    for row in rows:
        ins = list(decoder.disasm(bytes.fromhex(row["bytes"]), int(row["rva"], 16)))
        if len(ins) != 1 or (ins[0].size, ins[0].mnemonic, ins[0].op_str) != (len(bytes.fromhex(row["bytes"])), row["mnemonic"], row["operands"]):
            return {"supported": False, "reason": "instruction_text_bytes_mismatch"}
        decoded.append(ins[0])
    writes = [{register_family(decoder.reg_name(n)) for n in i.regs_access()[1]} for i in decoded]
    def indexes(labels):
        return [points[x] for x in labels]
    def span(reg, start, end, labels):
        return reg, 0 if start is None else points[start], len(rows) if end is None else points[end] + 1, indexes(labels)
    stack_labels = (stack_override if stack_override is not None else (["flags_save", "flags_store"] if "flags_save" in points else []) + ["key_save", "key_restore"]) + ([] if jump else ["dispatch_push", "dispatch"])
    specs = [span(*g) for g in common_specs] if common_specs is not None else [span("r9", None, None, cursor_writes or []), span("r10", None, None, ["word_pointer"]), span("rsp", None, None, stack_labels),
             span("rsi", None, None, ["target_add"]), span("rdi", None, "key_save", []), span("rdi", "key_restore", None, ["key_restore"])]
    if common_specs is not None:
        specs.append(span("rsp", None, None, stack_labels))
    specs += [span(*g) for g in rule_guards]
    guards = []
    for reg, start, end, expected in specs:
        actual = [j for j in range(start, end) if reg in writes[j]]
        if actual != expected:
            return {"supported": False, "reason": "live_write_mismatch", "family": reg, "actual": actual, "expected": expected}
        guards.append({"family": reg, "span": [start, end], "writes": [rows[j]["rva"] for j in actual]})
    all_flag_spans = ([flag_roles] if flag_roles else []) + list(additional_flags)
    for first, last in all_flag_spans:
        if any("rflags" in w or "eflags" in w for w in writes[points[first] + 1:points[last]]):
            return {"supported": False, "reason": "retained_flags_overwritten", "span": [first, last]}
        if any(i.mnemonic == "bswap" and i.operands[0].size == 2 for i in decoded[points[first] + 1:points[last]]):
            return {"supported": False, "reason": "undefined_bswap_width_in_flags_span", "span": [first, last]}
    memory = []
    allowed_memory = set(indexes(memory_roles))
    for j, i in enumerate(decoded):
        if i.mnemonic not in ALLOWED | {"cdqe"} and not i.mnemonic.startswith(("set", "cmov")):
            return {"supported": False, "reason": "unmodeled_instruction"}
        if i.mnemonic in ("push", "pushfq", "pop", "ret") and j not in indexes(stack_labels):
            return {"supported": False, "reason": "unmodeled_stack_effect"}
        if i.mnemonic == "ja" and (not guarded or j != points["guard_ja"]):
            return {"supported": False, "reason": "unmodeled_condition"}
        for op in i.operands:
            if op.type == X86_OP_MEM and i.mnemonic not in ("lea", "nop"):
                if j not in allowed_memory:
                    return {"supported": False, "reason": "unmodeled_memory"}
                memory.append({"rva": rows[j]["rva"], "bytes": op.size, "access": op.access})
    return {"supported": True, "recipe": recipe, "selected_candidate_block_rvas": [b["rva"] for b in path["blocks"]],
            "checkpoints": {k: {"index": j, "instruction": rows[j]} for k, j in points.items()}, "live_register_guards": guards,
            "retained_flags_span": {"from": flag_roles[0], "to": flag_roles[1], "intervening_writes": []} if flag_roles else None, "memory_operands": memory,
            "retained_flags_spans": [{"from": first, "to": last, "intervening_writes": []} for first, last in all_flag_spans],
            "requires_taken_branch_proof": guarded, "conditional_candidate": path["branches"][0] if guarded else None,
            "dispatch_form": "jmp_rsi" if jump else "push_rsi_ret", "candidate_instruction_records": len(rows),
            "limits": "Fixed reviewed memory/register/DWORD projection; normal-completion/unchanged-bytes assumptions. No x64/DLL execution or emulation."}


def recognize_nor(graph):
    guards = [("rdx", "left_load", "result_store", ["left_load", "left_not", "value_and"]),
              ("r11", "right_load", "value_and", ["right_load", "right_not"]),
              ("rcx", "word_load", "target_add", [r[0] for r in NOR if r[0].startswith("word_") and r[0] != "word_pointer"])]
    return review_plain(graph, "stack_nor64_flags_v1", NOR[:-2], guards,
                        ["left_load", "right_load", "result_store", "flags_store", "word_load", "key_word_update"], ("value_and", "flags_save"))


def recognize_load(graph):
    guards = [("rbx", "address_load", "indirect_load", ["address_load"]), ("rbp", "indirect_load", "result_store", ["indirect_load"]),
              ("rax", "word_load", "target_add", [r[0] for r in LOAD if r[0].startswith("word_") and r[0] != "word_pointer"])]
    return review_plain(graph, "stack_indirect_qword_load_v1", LOAD, guards, ["address_load", "indirect_load", "result_store", "word_load", "key_word_update"])


def recognize_reset(graph):
    guards = [("rcx", "word_load", "target_add", [r[0] for r in RESET if r[0].startswith("word_") and r[0] != "word_pointer"]),
              ("rbx", "frame_limit", "stack_compare", ["frame_limit"])]
    return review_plain(graph, "saved_cursor_reset_v1", RESET + TAIL[:-2], guards,
                        ["cursor_assign", "word_load", "key_word_update"], ("stack_compare", "guard_ja"), ["cursor_assign"], True)


def recognize_push32(graph):
    common = [("r9", None, None, ["stack_allocate"]), ("r10", None, None, ["value_pointer", "word_pointer"]), ("rsi", None, None, ["target_add"]),
              ("rdi", None, "key1_save", []), ("rdi", "key1_restore", "key2_save", ["key1_restore"]), ("rdi", "key2_restore", None, ["key2_restore"])]
    guards = [("rax", "value_load", "value_store", [r[0] for r in PUSH32 if r[0].startswith("value_") and r[0] not in ("value_pointer", "value_store")]),
              ("r8", "word_load", "target_add", [r[0] for r in PUSH32 if r[0].startswith("word_") and r[0] != "word_pointer"]),
              ("rbx", "frame_limit", "stack_compare", ["frame_limit"])]
    return review_plain(graph, "constant_dword_push_v1", PUSH32 + TAIL[:-2], guards,
                        ["value_load", "key1_update", "value_store", "word_load", "key2_update"], ("stack_compare", "guard_ja"), guarded=True,
                        common_specs=common, stack_override=["key1_save", "key1_restore", "key2_save", "key2_restore"])


def recognize_load32(graph):
    guards = [("rdx", "address_load", "indirect_load", ["address_load"]), ("r8", "indirect_load", "result_store", ["indirect_load"]),
              ("rbx", "word_load", "target_add", [r[0] for r in LOAD32 if r[0].startswith("word_") and r[0] != "word_pointer"])]
    return review_plain(graph, "stack_indirect_dword_load_v1", LOAD32, guards,
                        ["address_load", "indirect_load", "result_store", "word_load", "key_word_update"], cursor_writes=["stack_advance"])


def recognize_nand32(graph):
    guards = [("rdx", "left_load", "result_store", ["left_load", "left_not", "value_or"]), ("r11", "right_load", "value_or", ["right_load", "right_not"]),
              ("rdx", "word_load", "target_add", [r[0] for r in NAND32 if r[0].startswith("word_") and r[0] != "word_pointer"]),
              ("rbx", "frame_limit", "stack_compare", ["frame_limit"])]
    return review_plain(graph, "stack_nand32_flags_v1", NAND32 + TAIL[:-2], guards,
                        ["left_load", "right_load", "result_store", "flags_store", "word_load", "key_word_update"],
                        ("value_or", "flags_save"), ["stack_allocate"], True, additional_flags=[("stack_compare", "guard_ja")])


def recognize_add32(graph):
    guards = [("rcx", "left_load", "result_store", ["left_load", "value_add"]), ("r11", "right_load", "value_add", ["right_load"]),
              ("rax", "word_load", "target_add", [r[0] for r in ADD32 if r[0].startswith("word_") and r[0] != "word_pointer"]),
              ("rbx", "frame_limit", "stack_compare", ["frame_limit"])]
    return review_plain(graph, "stack_add32_flags_v1", ADD32 + TAIL[:-2], guards,
                        ["left_load", "right_load", "result_store", "flags_store", "word_load", "key_word_update"],
                        ("value_add", "flags_save"), ["stack_allocate"], True, additional_flags=[("stack_compare", "guard_ja")])


def recognize_context32(graph):
    common = [("r9", None, None, ["stack_advance"]), ("r10", None, None, ["operand_pointer", "word_pointer"]), ("rsi", None, None, ["target_add"]),
              ("rdi", None, "key_save", ["key_byte_update"]), ("rdi", "key_restore", None, ["key_restore"])]
    guards = [("r8", "source_load", "frame_store", ["source_load"]),
              ("rax", "operand_load", "frame_store", [r[0] for r in CONTEXT32 if r[0].startswith("operand_") and r[0] != "operand_pointer"]),
              ("rax", "word_load", "target_add", [r[0] for r in CONTEXT32 if r[0].startswith("word_") and r[0] != "word_pointer"])]
    return review_plain(graph, "context_dword_transport_v1", CONTEXT32, guards,
                        ["source_load", "operand_load", "frame_store", "word_load", "key_word_update"], common_specs=common)


def nor_dispatch(key, word, target):
    mask = (1 << 32) - 1
    n = (~(word ^ (key & mask))) & mask
    n = (n - 0x798c63d1) & mask
    n = (rotate(n, 32, 29) + 0x2f29438e) & mask
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def load_dispatch(key, word, target):
    n = rotate(word ^ (key & 0xffffffff), 32, 1)
    n = (rotate((n - 1) % (1 << 32), 32, 2) + 1) % (1 << 32)
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def reset_dispatch(key, word, target):
    n = ((word ^ (key & 0xffffffff)) + 0x29896f60) % (1 << 32)
    n = rotate((~rotate(n, 32, 1)) % (1 << 32), 32, 2)
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def push32_dispatch(key, encoded, word, target):
    mask = (1 << 32) - 1
    value = (~(encoded ^ (key & mask))) & mask
    value = (value - 1) & mask
    value = (-value) & mask
    value = (~value) & mask
    value = (value + 0x58037221) & mask
    value = (rotate(value, 32, 1) + 0x20227bd0) & mask
    intermediate = key ^ value
    n = ((word ^ (intermediate & mask)) + 1) & mask
    n = (((~n) & mask) - 1) & mask
    n ^= 0x513e0a72
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_value_u32": value, "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(intermediate ^ n)}


def load32_dispatch(key, word, target):
    n = (rotate(word ^ (key & 0xffffffff), 32, 1) - 1) % (1 << 32)
    n = rotate(n ^ 0x3d276aa0, 32, 2)
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def nand32_dispatch(key, word, target):
    n = ((word ^ (key & 0xffffffff)) - 0x334b453d) % (1 << 32)
    n = rotate((-n + 1) % (1 << 32), 32, 1) ^ 0x2f2b0a55
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def add32_dispatch(key, word, target):
    n = ((word ^ (key & 0xffffffff)) - 0x7f98594b) % (1 << 32)
    n = (rotate(n, 32, 29) + 0x1e1b0806) % (1 << 32)
    n = ((~n) + 0x5ea8524a) % (1 << 32)
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def context32_dispatch(key, operand, word, target):
    mask = (1 << 32) - 1
    slot = rotate(operand ^ (key & 255), 8, 1)
    slot = ((slot + 0xf6) & 255) ^ 0x56
    slot = ((-(slot - 0xbb)) & 255) ^ 0xb5
    slot = rotate(slot, 8, 7)
    intermediate = key ^ slot
    n = word ^ (intermediate & mask)
    n = int.from_bytes(n.to_bytes(4, "little"), "big")
    n = (-n - 0x205a3de1) & mask
    n = rotate((-(n ^ 0x42992d95)) & mask, 32, 31)
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"frame_offset_bytes": slot, "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(intermediate ^ n)}


def constant(n):
    return {"op": "const", "hex": hex(n % (1 << 64))}


def term(value):
    if "term" in value:
        return value["term"]
    if "value_u64_hex" in value:
        return constant(int(value["value_u64_hex"], 16))
    if value.get("base") == "saved_stack_base":
        return {"op": "address", "base": "saved_stack_base", "offset_bytes": value["offset_bytes"]}
    return {"op": "opaque", "symbol": value["symbol"]}


def not64(a):
    if a["op"] == "const":
        return constant(~int(a["hex"], 16))
    if a["op"] == "not":
        return a["arg"]
    if a["op"] == "add":
        x, y = a["args"]
        for inverted, literal in ((x, y), (y, x)):
            if inverted["op"] == "not" and literal["op"] == "const":
                # ~(~x+c) == x-c modulo 2^64; no pointer value is guessed.
                return add64(inverted["arg"], constant(-int(literal["hex"], 16)))
    return {"op": "not", "arg": a}


def or64(a, b):
    if a == b:
        return a
    if a == not64(b) or b == not64(a):
        return constant(-1)
    if a["op"] == b["op"] == "const":
        return constant(int(a["hex"], 16) | int(b["hex"], 16))
    for literal, other in ((a, b), (b, a)):
        if literal == constant(0):
            return other
        if literal == constant(-1):
            return literal
    return {"op": "or", "args": sorted([a, b], key=lambda x: json.dumps(x, sort_keys=True))}


def add64(a, b):
    if a["op"] == b["op"] == "const":
        return constant(int(a["hex"], 16) + int(b["hex"], 16))
    for literal, other in ((a, b), (b, a)):
        if literal == constant(0):
            return other
        if literal["op"] == "const" and other["op"] == "address":
            n = int(literal["hex"], 16)
            signed = n if n < 1 << 63 else n - (1 << 64)
            return {**other, "offset_bytes": other["offset_bytes"] + signed}
    return {"op": "add", "args": sorted([a, b], key=lambda x: json.dumps(x, sort_keys=True))}


def and64(a, b):
    if a == b:
        return a
    if a == not64(b) or b == not64(a):
        return constant(0)
    if a["op"] == b["op"] == "const":
        return constant(int(a["hex"], 16) & int(b["hex"], 16))
    for literal, other in ((a, b), (b, a)):
        if literal == constant(0):
            return literal
        if literal == constant(-1):
            return other
    return {"op": "and", "args": sorted([a, b], key=lambda x: json.dumps(x, sort_keys=True))}


def from_term(t, label, source):
    value = {"symbol": label, "source": source, "term": t}
    if t["op"] == "const":
        value.update(symbol=t["hex"], value_u64_hex=t["hex"])
    if t["op"] == "address":
        value.update(base=t["base"], offset_bytes=t["offset_bytes"], symbol=f"saved_stack_base{t['offset_bytes']:+#x}")
    return value


def symbolic_nor64(left, right, step):
    t = not64(or64(term(left), term(right)))
    result = from_term(t, f"nor64_result(phase18_step{step})", "symbolic_nor64")
    known = {"CF": 0, "OF": 0}
    if "value_u64_hex" in result:
        n = int(result["value_u64_hex"], 16)
        known.update(ZF=int(n == 0), SF=(n >> 63), PF=int((n & 255).bit_count() % 2 == 0))
    flags = {"symbol": f"pushfq_after_nor64(phase18_step{step})", "source": "pushfq_after_nor64",
             "operands": [left["symbol"], right["symbol"]], "result_term": t, "known_arithmetic_bits": known,
             "undefined_arithmetic_bits": ["AF"], "limits": "Only proved AND status bits; full RFLAGS/system/control bits remain unknown."}
    return result, flags


def symbolic_add(left, right, step):
    t = add64(term(left), term(right))
    result = from_term(t, f"add64_result(phase18_step{step})", "symbolic_add64_terms")
    zero = term(left) == constant(0) or term(right) == constant(0)
    flags = {"symbol": f"pushfq_after_add64(phase18_step{step})", "source": "pushfq_after_add64",
             "operands": [left["symbol"], right["symbol"]], "known_arithmetic_bits": {"CF": 0, "OF": 0, "AF": 0} if zero else {},
             "limits": "Full flags remain unknown; expression simplification is bitvector algebra, not a host value read."}
    return result, flags


def symbolic_nand32(left, right, step):
    # Import here to avoid a module initialization cycle with the range helper.
    from trace_memory import extract
    t = extract(not64(and64(extract(term(left), 0, 32), extract(term(right), 0, 32))), 0, 32)
    result = from_term(t, f"nand32_result(phase18_step{step})", "symbolic_nand32")
    known = {"CF": 0, "OF": 0}
    if "value_u64_hex" in result:
        n = int(result["value_u64_hex"], 16)
        known.update(ZF=int(n == 0), SF=(n >> 31), PF=int((n & 255).bit_count() % 2 == 0))
    flags = {"symbol": f"pushfq_after_nand32(phase18_step{step})", "source": "pushfq_after_nand32",
             "operands": [left["symbol"], right["symbol"]], "result_term": t, "known_arithmetic_bits": known,
             "undefined_arithmetic_bits": ["AF"], "limits": "32-bit OR result status only; full RFLAGS unknown; AF undefined."}
    return result, flags


def symbolic_add32(left, right, step):
    from trace_memory import extract
    t = extract(add64(extract(term(left), 0, 32), extract(term(right), 0, 32)), 0, 32)
    result = from_term(t, f"add32_result(phase18_step{step})", "symbolic_add32")
    flags = {"symbol": f"pushfq_after_add32(phase18_step{step})", "source": "pushfq_after_add32",
             "operands": [left["symbol"], right["symbol"]], "known_arithmetic_bits": {}, "limits": "Full flags unknown; carry/overflow not guessed from symbolic operands."}
    return result, flags
