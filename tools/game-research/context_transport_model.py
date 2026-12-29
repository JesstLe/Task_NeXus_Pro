"""Recognize one exact transport recipe by native data-flow guards.

This is a static slice recognizer, not an x64 or game-DLL emulator. Unmodeled
effects/control flow reject the recipe instead of guessing runtime values.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / "python"))
import capstone as cs
from capstone.x86 import X86_OP_MEM

CHECKPOINTS = [
    ("load_saved", "mov", "rbx, qword ptr [r9]"), ("advance_saved", "add", "r9, 8"),
    ("operand_pointer", "sub", "r10, 1"), ("operand_load", "movzx", "edx, byte ptr [r10]"),
    ("operand_xor_key", "xor", "dl, dil"), ("operand_ror", "ror", "dl, 1"),
    ("operand_xor_constant", "xor", "dl, 0xe"), ("operand_rol", "rol", "dl, 1"),
    ("operand_add", "add", "dl, 0xef"), ("key_byte_update", "xor", "dil, dl"),
    ("frame_store", "mov", "qword ptr [rsp + rdx], rbx"),
    ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "ebp, dword ptr [r10]"),
    ("word_xor", "xor", "ebp, edi"), ("word_not1", "not", "ebp"),
    ("word_add", "add", "ebp, 0xbcb4cf8"), ("word_swap", "bswap", "ebp"),
    ("word_not2", "not", "ebp"), ("key_save", "push", "rdi"),
    ("key_word_update", "xor", "dword ptr [rsp], ebp"), ("key_restore", "pop", "rdi"),
    ("word_sign_extend", "movsxd", "rbp, ebp"), ("target_add", "add", "rsi, rbp"),
    ("dispatch", "jmp", "rsi")]


def register_family(name):
    conventional = {"a": "rax", "b": "rbx", "c": "rcx", "d": "rdx"}
    for letter, root in conventional.items():
        if name in (root, "e" + letter + "x", letter + "x", letter + "h", letter + "l"):
            return root
    for root, names in {"rsi": ("rsi", "esi", "si", "sil"), "rdi": ("rdi", "edi", "di", "dil"),
                        "rsp": ("rsp", "esp", "sp", "spl"), "rbp": ("rbp", "ebp", "bp", "bpl")}.items():
        if name in names:
            return root
    for n in range(8, 16):
        if name in (f"r{n}", f"r{n}d", f"r{n}w", f"r{n}b"):
            return f"r{n}"
    return name


def recognize_transport(graph):
    if graph["truncated"]:
        return {"supported": False, "reason": "native_graph_bound"}
    if any(e["kind"] != "direct_jump" for e in graph["edges"]):
        return {"supported": False, "reason": "unmodeled_call_or_conditional_edge"}
    if not graph["blocks"] or graph["blocks"][-1]["stop"] not in ("indirect_jump_unresolved", "return_target_unresolved"):
        return {"supported": False, "reason": "no_indirect_dispatch_boundary"}
    if any(b["stop"] != "direct_jump" for b in graph["blocks"][:-1]):
        return {"supported": False, "reason": "unmodeled_native_boundary"}
    rows = [i for b in graph["blocks"] for i in b["instructions"]]
    end = [(i["mnemonic"], i["operands"]) for i in rows[-2:]]
    jump = bool(rows) and (rows[-1]["mnemonic"], rows[-1]["operands"]) == ("jmp", "rsi")
    push_return = end == [("push", "rsi"), ("ret", "")]
    if not jump and not push_return:
        return {"supported": False, "reason": "different_dispatch_register"}
    checkpoints = CHECKPOINTS if jump else CHECKPOINTS[:-1] + [("dispatch_push", "push", "rsi"), ("dispatch", "ret", "")]
    # A single unconditional chain must explain the native block order.
    for left, right in zip(graph["blocks"], graph["blocks"][1:]):
        ends = [e for e in graph["edges"] if e["from"] == left["instructions"][-1]["rva"]]
        if len(ends) != 1 or ends[0]["to"] != right["rva"]:
            return {"supported": False, "reason": "native_path_not_single_chain"}
    points, cursor = {}, 0
    for name, mnemonic, operands in checkpoints:
        found = next((j for j in range(cursor, len(rows)) if (rows[j]["mnemonic"], rows[j]["operands"]) == (mnemonic, operands)), None)
        if found is None:
            return {"supported": False, "reason": "checkpoint_missing", "missing_checkpoint": name,
                    "matched_checkpoints": len(points), "native_instructions": len(rows)}
        points[name] = found
        cursor = found + 1
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    decoded = [next(decoder.disasm(bytes.fromhex(r["bytes"]), int(r["rva"], 16))) for r in rows]
    if any((i.mnemonic, i.op_str, i.size) != (r["mnemonic"], r["operands"], len(bytes.fromhex(r["bytes"]))) for i, r in zip(decoded, rows)):
        return {"supported": False, "reason": "instruction_text_bytes_mismatch"}
    writes = [{register_family(decoder.reg_name(reg)) for reg in i.regs_access()[1]} for i in decoded]
    def indices(names):
        return [points[x] for x in names]
    guard_specs = [
        ("r9", 0, len(rows), indices(["advance_saved"])),
        ("r10", 0, len(rows), indices(["operand_pointer", "word_pointer"])),
        ("rsp", 0, len(rows), indices(["key_save", "key_restore"] + ([] if jump else ["dispatch_push", "dispatch"]))),
        ("rsi", 0, len(rows), indices(["target_add"])),
        ("rbx", points["load_saved"], points["frame_store"] + 1, indices(["load_saved"])),
        ("rdx", points["operand_load"], points["frame_store"] + 1, indices(["operand_load", "operand_xor_key", "operand_ror", "operand_xor_constant", "operand_rol", "operand_add"])),
        ("rbp", points["word_load"], len(rows), indices(["word_load", "word_xor", "word_not1", "word_add", "word_swap", "word_not2", "word_sign_extend"])),
        ("rdi", 0, points["key_save"] + 1, indices(["key_byte_update"])),
        ("rdi", points["key_restore"], len(rows), indices(["key_restore"]))]
    guards = []
    for family, start, end, expected in guard_specs:
        actual = [j for j in range(start, end) if family in writes[j]]
        if actual != expected:
            return {"supported": False, "reason": "live_register_write_mismatch", "family": family,
                    "expected_rvas": [rows[j]["rva"] for j in expected], "actual_rvas": [rows[j]["rva"] for j in actual]}
        guards.append({"family": family, "span": [start, end], "writes": [rows[j]["rva"] for j in actual]})
    allowed = {"mov", "movabs", "movzx", "movsx", "movsxd", "lea", "add", "sub", "xor", "or", "and", "adc", "sbb", "neg", "not", "inc", "dec",
               "rol", "ror", "rcl", "rcr", "sal", "shl", "shr", "sar", "shld", "shrd", "bswap", "btr", "bts", "btc", "bt", "bsf", "bsr",
               "pop", "push", "cmp", "test", "stc", "clc", "cmc", "xchg", "xadd", "nop", "jmp", "ret", "imul", "mul", "cwd", "cdq", "cqo"}
    permitted_memory = set(indices(["load_saved", "operand_load", "frame_store", "word_load", "key_word_update"]))
    memory = []
    for j, i in enumerate(decoded):
        if i.mnemonic not in allowed and not i.mnemonic.startswith(("set", "cmov")):
            return {"supported": False, "reason": "unmodeled_instruction_effect", "rva": rows[j]["rva"], "mnemonic": i.mnemonic}
        if i.mnemonic in ("push", "pop", "ret") and j not in indices(["key_save", "key_restore"] + ([] if jump else ["dispatch_push", "dispatch"])):
            return {"supported": False, "reason": "unmodeled_stack_effect", "rva": rows[j]["rva"]}
        for op in i.operands:
            if op.type != X86_OP_MEM or i.mnemonic in ("lea", "nop"):
                continue
            if j not in permitted_memory:
                return {"supported": False, "reason": "unmodeled_memory_effect", "rva": rows[j]["rva"]}
            memory.append({"rva": rows[j]["rva"], "access": op.access, "bytes": op.size})
    return {"supported": True, "recipe": "context_qword_transport_v1", "dispatch_form": "jmp_rsi" if jump else "push_rsi_ret",
            "dispatch_stack_net_bytes": 0, "checkpoints": {k: {"index": v, "instruction": rows[v]} for k, v in points.items()},
            "live_register_guards": guards, "memory_operands": memory, "native_instruction_records": len(rows),
            "limits": "One fixed recipe with explicit memory/live-write guards; dead register math is not evaluated, unknown values remain symbolic. Conditional on normal instruction completion and unchanged code/data; no actual execution/reachability proof."}
