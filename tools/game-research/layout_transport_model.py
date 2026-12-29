"""Static, guarded qword transport rules for two reviewed register layouts."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent / "python"))
import capstone as cs
from capstone.x86 import X86_OP_MEM, X86_OP_IMM
from context_transport_model import register_family
from stack_value_model import ALLOWED, selected_candidate

REVERSE = [
    ("source_load", "mov", "rdx, qword ptr [r8]"), ("saved_advance", "add", "r8, 8"),
    ("operand_pointer", "sub", "r11, 1"), ("operand_load", "movzx", "ecx, byte ptr [r11]"),
    ("operand_xor", "xor", "cl, dil"), ("operand_ror1", "ror", "cl, 1"),
    ("operand_inc1", "inc", "cl"), ("operand_ror2", "ror", "cl, 1"), ("operand_inc2", "inc", "cl"),
    ("key_byte_update", "xor", "dil, cl"), ("frame_store", "mov", "qword ptr [rsp + rcx], rdx"),
    ("word_pointer", "sub", "r11, 4"), ("word_load", "mov", "ecx, dword ptr [r11]"),
    ("word_xor", "xor", "ecx, edi"), ("word_dec", "dec", "ecx"), ("word_ror", "ror", "ecx, 3"),
    ("word_not", "not", "ecx"), ("word_neg", "neg", "ecx"), ("key_save", "push", "rdi"),
    ("key_word_update", "xor", "dword ptr [rsp], ecx"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "rcx, ecx"), ("target_add", "add", "rbx, rcx"),
    ("dispatch_push", "push", "rbx"), ("dispatch", "ret", "")]
FORWARD = [
    ("source_load", "mov", "rbx, qword ptr [r11]"), ("saved_advance", "add", "r11, 8"),
    ("operand_load", "movzx", "r10d, byte ptr [r8]"), ("operand_pointer", "add", "r8, 1"),
    ("operand_xor", "xor", "r10b, dil"), ("operand_not", "not", "r10b"),
    ("operand_add", "add", "r10b, 0xbf"), ("operand_ror1", "ror", "r10b, 1"),
    ("operand_xor2", "xor", "r10b, 0xaa"), ("operand_ror2", "ror", "r10b, 1"),
    ("key_byte_update", "xor", "dil, r10b"), ("frame_store", "mov", "qword ptr [rsp + r10], rbx"),
    ("word_load", "mov", "r10d, dword ptr [r8]"), ("word_pointer", "add", "r8, 4"),
    ("word_xor", "xor", "r10d, edi"), ("word_neg1", "neg", "r10d"), ("word_inc", "inc", "r10d"),
    ("word_ror", "ror", "r10d, 2"), ("word_add1", "add", "r10d, 0x1aef6e43"), ("word_neg2", "neg", "r10d"),
    ("word_sub", "sub", "r10d, 0x23b46e71"), ("word_xor2", "xor", "r10d, 0x52cc269e"), ("word_add2", "add", "r10d, 0x12c6ada"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], r10d"), ("key_restore", "pop", "rdi"),
    ("word_sign", "movsxd", "r10, r10d"), ("target_add", "add", "rbp, r10"), ("dispatch", "jmp", "rbp")]


def reviewed_write_families(ins, decoder):
    """Correct only three exact sign-extension encodings' conservative defs.

    Intel SDM: AX/EAX/RAX is read and unchanged; only DX/EDX/RDX is written.
    Capstone5.0.7 includes the accumulator in its conservative implicit defs.
    The scratch result is never evaluated here; family liveness stays guarded.
    """
    names = [decoder.reg_name(n) for n in ins.regs_access()[1]]
    expected = {"6699": "cwd", "99": "cdq", "4899": "cqo"}
    corrected = expected.get(ins.bytes.hex()) == ins.mnemonic and ins.op_str == ""
    return ({"rdx"} if corrected else {register_family(n) for n in names}), (
        {"rva": hex(ins.address), "bytes": ins.bytes.hex(), "mnemonic": ins.mnemonic,
         "capstone_writes": names, "reviewed_write_families": ["rdx"], "unchanged_family": "rax",
         "basis": "Intel SDM CWD/CDQ/CQO: sign bit copied into data register; accumulator unchanged; flags unaffected"} if corrected else None)


def review_layout(graph, layout, recipe, roles, guards, memory_roles, stack_labels, selected=None, flags_pairs=()):
    """Match named effects and isolate dead scratch; no native evaluation."""
    if graph.get("truncated"):
        return {"supported": False, "reason": "native_graph_bound"}
    blocks = selected["blocks"] if selected is not None else graph["blocks"]
    if not blocks or any(b["stop"] != "direct_jump" for b in blocks[:-1]) or blocks[-1]["stop"] not in ("indirect_jump_unresolved", "return_target_unresolved"):
        return {"supported": False, "reason": "different_dispatch_boundary"}
    if selected is None and any(e["kind"] != "direct_jump" for e in graph["edges"]):
        return {"supported": False, "reason": "nonlinear_edge"}
    rows = [r for b in blocks for r in b["instructions"]]
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    decoded, points, cursor = [], {}, 0
    for r in rows:
        ins = list(decoder.disasm(bytes.fromhex(r["bytes"]), int(r["rva"], 16)))
        if len(ins) != 1 or (ins[0].mnemonic, ins[0].op_str, ins[0].size) != (r["mnemonic"], r["operands"], len(bytes.fromhex(r["bytes"]))):
            return {"supported": False, "reason": "display_bytes_disagree"}
        decoded.append(ins[0])
    for label, mnemonic, operands in roles:
        at = next((i for i in range(cursor, len(rows)) if (rows[i]["mnemonic"], rows[i]["operands"]) == (mnemonic, operands)), None)
        if at is None:
            return {"supported": False, "reason": "checkpoint_missing", "missing": label}
        points[label], cursor = at, at+1
    if points["dispatch"] != len(rows)-1:
        return {"supported": False, "reason": "dispatch_not_terminal"}
    effects = [reviewed_write_families(ins, decoder) for ins in decoded]
    writes = [item[0] for item in effects]
    flags = []
    for first, last in flags_pairs:
        a, b = points[first], points[last]
        if a >= b or any(writes[j] & {"rflags", "eflags"} for j in range(a+1, b)):
            return {"supported": False, "reason": "value_flags_clobbered"}
        flags.append({"from": first, "to": last, "purpose": "Saved flags retain the reviewed value operation"})
    if selected is not None:
        if len(selected["branches"]) != 1 or "guard_ja" not in points or "stack_compare" not in points:
            return {"supported": False, "reason": "different_guard_count"}
        a, b = points["stack_compare"], points["guard_ja"]
        if any(writes[j] & {"rflags", "eflags"} for j in range(a+1, b)):
            return {"supported": False, "reason": "comparison_flags_clobbered"}
        if selected["branches"][0]["rva"] != rows[b]["rva"]:
            return {"supported": False, "reason": "different_guard_address"}
        flags.append({"from": "stack_compare", "to": "guard_ja", "purpose": "JA uses only reviewed CMP's CF/ZF; taken condition proved per state separately"})
    live = []
    for family, first, last, labels in guards:
        a, b = (0 if first is None else points[first]), (len(rows) if last is None else points[last]+1)
        actual = [i for i in range(a, b) if family in writes[i]]
        expected = [points[label] for label in labels]
        if actual != expected:
            return {"supported": False, "reason": "live_write_mismatch", "family": family, "actual": actual, "expected": expected}
        live.append({"family": family, "span": [a, b], "writes": [rows[i]["rva"] for i in actual]})
    allowed_memory, allowed_stack = {points[k] for k in memory_roles}, {points[k] for k in stack_labels}
    memory = []
    for j, ins in enumerate(decoded):
        extra = {"98": "cwde", "4898": "cdqe", "6698": "cbw", "9f": "lahf"}.get(ins.bytes.hex()) == ins.mnemonic and ins.op_str == ""
        if ins.mnemonic not in ALLOWED and not ins.mnemonic.startswith(("set", "cmov")) and not extra:
            return {"supported": False, "reason": "unreviewed_instruction", "mnemonic": ins.mnemonic}
        if ins.group(cs.CS_GRP_CALL):
            return {"supported": False, "reason": "call_not_reviewed"}
        if ins.mnemonic in ("push", "pushfq", "pop", "ret") and j not in allowed_stack:
            return {"supported": False, "reason": "unreviewed_stack_effect"}
        if ins.group(cs.CS_GRP_JUMP):
            if j == points["dispatch"]:
                pass
            elif selected is not None and j == points["guard_ja"] and ins.mnemonic == "ja":
                pass
            elif ins.mnemonic != "jmp" or not ins.operands or ins.operands[0].type != X86_OP_IMM:
                return {"supported": False, "reason": "unreviewed_control_edge"}
        for op in ins.operands:
            if op.type == X86_OP_MEM and ins.mnemonic not in ("lea", "nop"):
                if j not in allowed_memory:
                    return {"supported": False, "reason": "unreviewed_memory"}
                memory.append({"rva": rows[j]["rva"], "bytes": op.size, "access": op.access})
    for a, b in zip(blocks, blocks[1:]):
        last = a["instructions"][-1]
        i = decoded[next(j for j, r in enumerate(rows) if r["rva"] == last["rva"])]
        expected_mnemonic = "ja" if selected is not None and last["rva"] == selected["branches"][0]["rva"] else "jmp"
        if i.mnemonic != expected_mnemonic or i.operands[0].type != X86_OP_IMM or i.operands[0].imm != int(b["rva"], 16):
            return {"supported": False, "reason": "not_one_direct_chain"}
        edges = [e for e in graph["edges"] if e["from"] == last["rva"]]
        if expected_mnemonic == "jmp" and (len(edges) != 1 or edges[0]["kind"] != "direct_jump" or edges[0]["to"] != b["rva"]):
            return {"supported": False, "reason": "different_direct_edge"}
    return {"supported": True, "layout": layout, "recipe": recipe,
            "selected_candidate_block_rvas": [b["rva"] for b in blocks], "candidate_instruction_records": len(rows),
            "checkpoints": {label: {"index": at, "instruction": rows[at]} for label, at in points.items()},
            "live_register_guards": live, "memory_operands": memory, "retained_flags_spans": flags,
            "conditional_candidates": selected["branches"] if selected is not None else [],
            "register_effect_adjustments": [item[1] for item in effects if item[1] is not None],
            "limits": "One direct native chain and named guarded data/key/width effects; unknown scratch is not evaluated. Normal-completion/unchanged-byte assumptions, not a native interpreter."}


def recognize_transport(graph, layout):
    if layout not in ("reverse", "forward"):
        return {"supported": False, "reason": "unknown_layout"}
    root_roles = REVERSE[:-2] if layout == "reverse" else FORWARD[:-1]
    saved, source, target, data, word = ("r8", "r11", "rbx", "rdx", "rcx") if layout == "reverse" else ("r11", "r8", "rbp", "rbx", "r10")
    rows = [r for b in graph["blocks"] for r in b["instructions"]]
    endings = [(r["mnemonic"], r["operands"]) for r in rows[-2:]]
    if endings and endings[-1] == ("jmp", target):
        roles = root_roles+[("dispatch", "jmp", target)]
        stack = ["key_save", "key_restore"]
        dispatch_form = "jmp_"+target
    elif endings == [("push", target), ("ret", "")]:
        roles = root_roles+[("dispatch_push", "push", target), ("dispatch", "ret", "")]
        stack = ["key_save", "key_restore", "dispatch_push", "dispatch"]
        dispatch_form = "push_"+target+"_ret"
    else:
        return {"supported": False, "reason": "different_dispatch_register"}
    operand_writes = [k for k, _, _ in roles if k.startswith("operand_") and k != "operand_pointer"]
    word_writes = [k for k, _, _ in roles if k.startswith("word_") and k != "word_pointer"]
    guards = [(saved, None, None, ["saved_advance"]), (source, None, None, ["operand_pointer", "word_pointer"]),
              (target, None, None, ["target_add"]), ("rsp", None, None, stack),
              ("rdi", None, "key_save", ["key_byte_update"]), ("rdi", "key_restore", None, ["key_restore"]),
              (data, "source_load", "frame_store", ["source_load"]),
              (word, "operand_load", "frame_store", operand_writes), (word, "word_load", "target_add", word_writes)]
    proof = review_layout(graph, layout, "layout_context_qword_"+layout+"_v1", roles, guards,
                          ["source_load", "operand_load", "frame_store", "word_load", "key_word_update"], stack)
    if proof["supported"]:
        proof["dispatch_form"] = dispatch_form
    return proof


REVERSE_CONSTANT = [
    ("value_pointer", "sub", "r11, 8"), ("value_load", "mov", "rcx, qword ptr [r11]"),
    ("value_xor", "xor", "rcx, rdi"), ("value_inc", "inc", "rcx"),
    ("value_xor2", "xor", "rcx, 0x2f0c5364"), ("value_dec", "dec", "rcx"),
    ("value_rol", "rol", "rcx, 7"), ("value_xor3", "xor", "rcx, 0x339c5a3b"),
    ("key_value_update", "xor", "rdi, rcx"), ("stack_allocate", "sub", "r8, 8"),
    ("stack_store", "mov", "qword ptr [r8], rcx"), ("word_pointer", "sub", "r11, 4"),
    ("word_load", "mov", "edx, dword ptr [r11]"), ("word_xor", "xor", "edx, edi"),
    ("word_swap1", "bswap", "edx"), ("word_rol", "rol", "edx, 1"),
    ("word_inc", "inc", "edx"), ("word_swap2", "bswap", "edx"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rbx, rdx")]
FORWARD_CONSTANT = [
    ("value_load", "mov", "rax, qword ptr [r8]"), ("value_pointer", "add", "r8, 8"),
    ("value_xor", "xor", "rax, rdi"), ("value_ror", "ror", "rax, 7"),
    ("value_inc1", "inc", "rax"), ("value_neg", "neg", "rax"), ("value_inc2", "inc", "rax"),
    ("key_value_update", "xor", "rdi, rax"), ("stack_allocate", "sub", "r11, 8"),
    ("stack_store", "mov", "qword ptr [r11], rax"), ("word_load", "mov", "edx, dword ptr [r8]"),
    ("word_pointer", "add", "r8, 4"), ("word_xor", "xor", "edx, edi"),
    ("word_add", "add", "edx, 0x3a571f2b"), ("word_xor2", "xor", "edx, 0xef10f7"),
    ("word_inc", "inc", "edx"), ("word_ror", "ror", "edx, 1"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rbp, rdx")]


def recognize_constant(graph, layout):
    if layout not in ("reverse", "forward"):
        return {"supported": False, "reason": "unknown_layout"}
    selected, reason = selected_candidate(graph, 1)
    if reason:
        return {"supported": False, "reason": reason}
    saved, source, target, value = ("r8", "r11", "rbx", "rcx") if layout == "reverse" else ("r11", "r8", "rbp", "rax")
    roles = (REVERSE_CONSTANT if layout == "reverse" else FORWARD_CONSTANT)+[
        ("frame_limit", "lea", "r9, [rsp + 0x140]"), ("stack_compare", "cmp", saved+", r9"),
        ("guard_ja", "ja", selected["branches"][0]["taken"]),
        ("dispatch_push", "push", target), ("dispatch", "ret", "")]
    stack = ["key_save", "key_restore", "dispatch_push", "dispatch"]
    guards = [(saved, None, None, ["stack_allocate"]), (source, None, None, ["value_pointer", "word_pointer"]),
              (target, None, None, ["target_add"]), ("rsp", None, None, stack),
              ("rdi", None, "key_save", ["key_value_update"]), ("rdi", "key_restore", None, ["key_restore"]),
              (value, "value_load", "stack_store", [k for k, _, _ in roles if k.startswith("value_") and k != "value_pointer"]),
              ("rdx", "word_load", "target_add", [k for k, _, _ in roles if k.startswith("word_") and k != "word_pointer"]),
              ("r9", "frame_limit", "stack_compare", ["frame_limit"])]
    proof = review_layout(graph, layout, "layout_constant_qword_"+layout+"_v1", roles, guards,
                          ["value_load", "stack_store", "word_load", "key_word_update"], stack, selected)
    if proof["supported"]:
        proof["dispatch_form"] = "push_"+target+"_ret"
    return proof


REVERSE_FRAME = [
    ("operand_pointer", "sub", "r11, 1"), ("operand_load", "movzx", "esi, byte ptr [r11]"),
    ("operand_xor", "xor", "sil, dil"), ("operand_dec", "dec", "sil"),
    ("operand_xor2", "xor", "sil, 0xe9"), ("operand_not", "not", "sil"),
    ("operand_sub", "sub", "sil, 4"), ("operand_rol", "rol", "sil, 1"),
    ("key_byte_update", "xor", "dil, sil"), ("frame_load", "mov", "rax, qword ptr [rsp + rsi]"),
    ("stack_allocate", "sub", "r8, 8"), ("stack_store", "mov", "qword ptr [r8], rax"),
    ("word_pointer", "sub", "r11, 4"), ("word_load", "mov", "r9d, dword ptr [r11]"),
    ("word_xor", "xor", "r9d, edi"), ("word_inc1", "inc", "r9d"),
    ("word_xor2", "xor", "r9d, 0x225821b6"), ("word_inc2", "inc", "r9d"), ("word_not", "not", "r9d"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], r9d"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "r9, r9d"), ("target_add", "add", "rbx, r9")]
FORWARD_FRAME = [
    ("operand_load", "movzx", "esi, byte ptr [r8]"), ("operand_pointer", "add", "r8, 1"),
    ("operand_xor", "xor", "sil, dil"), ("operand_ror", "ror", "sil, 1"),
    ("operand_dec", "dec", "sil"), ("operand_xor2", "xor", "sil, 0x60"), ("operand_neg", "neg", "sil"),
    ("key_byte_update", "xor", "dil, sil"), ("frame_load", "mov", "rbx, qword ptr [rsp + rsi]"),
    ("stack_allocate", "sub", "r11, 8"), ("stack_store", "mov", "qword ptr [r11], rbx"),
    ("word_load", "mov", "r10d, dword ptr [r8]"), ("word_pointer", "add", "r8, 4"),
    ("word_xor", "xor", "r10d, edi"), ("word_swap1", "bswap", "r10d"),
    ("word_add", "add", "r10d, 0xe042b5c"), ("word_swap2", "bswap", "r10d"), ("word_ror", "ror", "r10d, 1"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], r10d"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "r10, r10d"), ("target_add", "add", "rbp, r10")]


def recognize_frame(graph, layout):
    if layout not in ("reverse", "forward"):
        return {"supported": False, "reason": "unknown_layout"}
    selected, reason = selected_candidate(graph, 1)
    if reason:
        return {"supported": False, "reason": reason}
    saved, source, target, value, word = ("r8", "r11", "rbx", "rax", "r9") if layout == "reverse" else ("r11", "r8", "rbp", "rbx", "r10")
    roles = (REVERSE_FRAME if layout == "reverse" else FORWARD_FRAME)+[
        ("frame_limit", "lea", "r9, [rsp + 0x140]"), ("stack_compare", "cmp", saved+", r9"),
        ("guard_ja", "ja", selected["branches"][0]["taken"]),
        ("dispatch_push", "push", target), ("dispatch", "ret", "")]
    stack = ["key_save", "key_restore", "dispatch_push", "dispatch"]
    guards = [(saved, None, None, ["stack_allocate"]), (source, None, None, ["operand_pointer", "word_pointer"]),
              (target, None, None, ["target_add"]), ("rsp", None, None, stack),
              ("rdi", None, "key_save", ["key_byte_update"]), ("rdi", "key_restore", None, ["key_restore"]),
              (value, "frame_load", "stack_store", ["frame_load"]),
              ("rsi", "operand_load", "frame_load", [k for k, _, _ in roles if k.startswith("operand_") and k != "operand_pointer"]),
              (word, "word_load", "target_add", [k for k, _, _ in roles if k.startswith("word_") and k != "word_pointer"]),
              ("r9", "frame_limit", "stack_compare", ["frame_limit"])]
    proof = review_layout(graph, layout, "layout_frame_qword_"+layout+"_v1", roles, guards,
                          ["operand_load", "frame_load", "stack_store", "word_load", "key_word_update"], stack, selected)
    if proof["supported"]:
        proof["dispatch_form"] = "push_"+target+"_ret"
    return proof


REVERSE_ADD = [
    ("left_load", "mov", "r9, qword ptr [r8]"), ("right_load", "mov", "rcx, qword ptr [r8 + 8]"),
    ("value_add", "add", "r9, rcx"), ("result_store", "mov", "qword ptr [r8 + 8], r9"),
    ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r8]"),
    ("word_pointer", "sub", "r11, 4"), ("word_load", "mov", "ecx, dword ptr [r11]"),
    ("word_xor", "xor", "ecx, edi"), ("word_add", "add", "ecx, 0x3db711fc"),
    ("word_rol", "rol", "ecx, 3"), ("word_not", "not", "ecx"), ("word_neg", "neg", "ecx"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], ecx"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rcx, ecx"), ("target_add", "add", "rbx, rcx")]
FORWARD_ADD = [
    ("left_load", "mov", "rax, qword ptr [r11]"), ("right_load", "mov", "r9, qword ptr [r11 + 8]"),
    ("value_add", "add", "rax, r9"), ("result_store", "mov", "qword ptr [r11 + 8], rax"),
    ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r11]"),
    ("word_load", "mov", "edx, dword ptr [r8]"), ("word_pointer", "add", "r8, 4"),
    ("word_xor", "xor", "edx, edi"), ("word_swap", "bswap", "edx"),
    ("word_ror", "ror", "edx, 1"), ("word_neg", "neg", "edx"), ("word_inc", "inc", "edx"),
    ("word_xor2", "xor", "edx, 0x292b01b9"), ("word_add", "add", "edx, 0x2073bb9"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rbp, rdx")]


def recognize_add(graph, layout):
    if layout not in ("reverse", "forward"):
        return {"supported": False, "reason": "unknown_layout"}
    saved, source, target, value, right, word = ("r8", "r11", "rbx", "r9", "rcx", "rcx") if layout == "reverse" else ("r11", "r8", "rbp", "rax", "r9", "rdx")
    roles = REVERSE_ADD if layout == "reverse" else FORWARD_ADD
    rows = [r for b in graph["blocks"] for r in b["instructions"]]
    endings = [(r["mnemonic"], r["operands"]) for r in rows[-2:]]
    stack = ["flags_save", "flags_store", "key_save", "key_restore"]
    if endings and endings[-1] == ("jmp", target):
        roles = roles+[("dispatch", "jmp", target)]
        dispatch_form = "jmp_"+target
    elif endings == [("push", target), ("ret", "")]:
        roles = roles+[("dispatch_push", "push", target), ("dispatch", "ret", "")]
        stack += ["dispatch_push", "dispatch"]
        dispatch_form = "push_"+target+"_ret"
    else:
        return {"supported": False, "reason": "different_dispatch_register"}
    guards = [(saved, None, None, []), (source, None, None, ["word_pointer"]),
              (target, None, None, ["target_add"]), ("rsp", None, None, stack),
              ("rdi", None, "key_save", []), ("rdi", "key_restore", None, ["key_restore"]),
              (value, "left_load", "result_store", ["left_load", "value_add"]),
              (right, "right_load", "value_add", ["right_load"]),
              (word, "word_load", "target_add", [k for k, _, _ in roles if k.startswith("word_") and k != "word_pointer"])]
    proof = review_layout(graph, layout, "layout_add64_"+layout+"_v1", roles, guards,
                          ["left_load", "right_load", "result_store", "flags_store", "word_load", "key_word_update"], stack,
                          flags_pairs=[("value_add", "flags_save")])
    if proof["supported"]:
        proof["dispatch_form"] = dispatch_form
    return proof


REVERSE_CURSOR = [
    ("cursor_copy", "mov", "rdx, r8"), ("stack_allocate", "sub", "r8, 8"),
    ("stack_store", "mov", "qword ptr [r8], rdx"), ("word_pointer", "sub", "r11, 4"),
    ("word_load", "mov", "r9d, dword ptr [r11]"), ("word_xor", "xor", "r9d, edi"),
    ("word_xor2", "xor", "r9d, 0x7c1e2421"), ("word_ror", "ror", "r9d, 3"),
    ("word_swap", "bswap", "r9d"), ("word_neg", "neg", "r9d"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], r9d"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "r9, r9d"), ("target_add", "add", "rbx, r9")]


def recognize_cursor(graph, layout):
    if layout != "reverse":
        return {"supported": False, "reason": "unreviewed_cursor_layout"}
    selected, reason = selected_candidate(graph, 1)
    if reason:
        return {"supported": False, "reason": reason}
    roles = REVERSE_CURSOR+[("frame_limit", "lea", "r9, [rsp + 0x140]"), ("stack_compare", "cmp", "r8, r9"),
        ("guard_ja", "ja", selected["branches"][0]["taken"]), ("dispatch_push", "push", "rbx"), ("dispatch", "ret", "")]
    stack = ["key_save", "key_restore", "dispatch_push", "dispatch"]
    guards = [("r8", None, None, ["stack_allocate"]), ("r11", None, None, ["word_pointer"]),
              ("rbx", None, None, ["target_add"]), ("rsp", None, None, stack),
              ("rdi", None, "key_save", []), ("rdi", "key_restore", None, ["key_restore"]),
              ("rdx", "cursor_copy", "stack_store", ["cursor_copy"]),
              ("r9", "word_load", "target_add", [k for k, _, _ in roles if k.startswith("word_") and k != "word_pointer"]),
              ("r9", "frame_limit", "stack_compare", ["frame_limit"])]
    proof = review_layout(graph, layout, "layout_cursor_push_reverse_v1", roles, guards,
                          ["stack_store", "word_load", "key_word_update"], stack, selected)
    if proof["supported"]:
        proof["dispatch_form"] = "push_rbx_ret"
    return proof


FORWARD_READ = [
    ("address_load", "mov", "r9, qword ptr [r11]"), ("indirect_load", "mov", "rbx, qword ptr [r9]"),
    ("indirect_store", "mov", "qword ptr [r11], rbx"), ("word_load", "mov", "eax, dword ptr [r8]"),
    ("word_pointer", "add", "r8, 4"), ("word_xor", "xor", "eax, edi"),
    ("word_sub", "sub", "eax, 0xc8931d4"), ("word_rol", "rol", "eax, 3"), ("word_neg", "neg", "eax"),
    ("word_ror", "ror", "eax, 3"), ("word_dec", "dec", "eax"),
    ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], eax"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rax, eax"), ("target_add", "add", "rbp, rax"),
    ("dispatch", "jmp", "rbp")]


def recognize_read(graph, layout):
    if layout != "forward":
        return {"supported": False, "reason": "unreviewed_indirect_layout"}
    roles = FORWARD_READ
    stack = ["key_save", "key_restore"]
    guards = [("r11", None, None, []), ("r8", None, None, ["word_pointer"]),
              ("rbp", None, None, ["target_add"]), ("rsp", None, None, stack),
              ("rdi", None, "key_save", []), ("rdi", "key_restore", None, ["key_restore"]),
              ("r9", "address_load", "indirect_load", ["address_load"]),
              ("rbx", "indirect_load", "indirect_store", ["indirect_load"]),
              ("rax", "word_load", "target_add", [k for k, _, _ in roles if k.startswith("word_") and k != "word_pointer"])]
    proof = review_layout(graph, layout, "layout_indirect_qword_forward_v1", roles, guards,
                          ["address_load", "indirect_load", "indirect_store", "word_load", "key_word_update"], stack)
    if proof["supported"]:
        proof["dispatch_form"] = "jmp_rbp"
    return proof


def recognize_layout(graph, layout):
    attempts = {"transport": recognize_transport(graph, layout), "constant": recognize_constant(graph, layout), "frame": recognize_frame(graph, layout), "add": recognize_add(graph, layout), "cursor": recognize_cursor(graph, layout), "indirect_read": recognize_read(graph, layout)}
    supported = [p for p in attempts.values() if p["supported"]]
    if len(supported) > 1:
        return {"supported": False, "reason": "ambiguous_reviewed_recipe", "attempts": attempts}
    return supported[0] if supported else {"supported": False, "reason": "no_reviewed_layout_recipe", "attempts": attempts}


def rotate_right(value, bits, count):
    mask = (1 << bits)-1
    return ((value >> count) | (value << (bits-count))) & mask


def decode_transport(layout, key, operand, word, target):
    slot = operand ^ (key & 255)
    if layout == "reverse":
        slot = (rotate_right(slot, 8, 1)+1) & 255
        slot = (rotate_right(slot, 8, 1)+1) & 255
    elif layout == "forward":
        slot = ((~slot)+0xbf) & 255
        slot = rotate_right(slot, 8, 1) ^ 0xaa
        slot = rotate_right(slot, 8, 1)
    else:
        raise ValueError("Unknown reviewed layout")
    intermediate = key ^ slot
    n = word ^ (intermediate & 0xffffffff)
    if layout == "reverse":
        n = rotate_right((n-1) & 0xffffffff, 32, 3)
        n = (~n) & 0xffffffff
        n = (-n) & 0xffffffff
    else:
        n = (-n+1) & 0xffffffff
        n = rotate_right(n, 32, 2)
        n = (n+0x1aef6e43) & 0xffffffff
        n = (-n-0x23b46e71) & 0xffffffff
        n = ((n ^ 0x52cc269e)+0x012c6ada) & 0xffffffff
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"frame_offset_bytes": slot, "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target+signed), "rolling_key_hex": hex(intermediate ^ n)}


def decode_constant(layout, key, operand, word, target):
    mask = (1 << 64)-1
    value = operand ^ key
    if layout == "reverse":
        value = (((value+1) & mask) ^ 0x2f0c5364)-1
        value = rotate_right(value & mask, 64, 57) ^ 0x339c5a3b
    elif layout == "forward":
        value = (-rotate_right(value, 64, 7)) & mask
    else:
        raise ValueError("Unknown reviewed layout")
    intermediate = key ^ value
    n = word ^ (intermediate & 0xffffffff)
    if layout == "reverse":
        n = int.from_bytes(n.to_bytes(4, "little"), "big")
        n = (rotate_right(n, 32, 31)+1) & 0xffffffff
        n = int.from_bytes(n.to_bytes(4, "little"), "big")
    else:
        n = ((n+0x3a571f2b) & 0xffffffff) ^ 0x00ef10f7
        n = rotate_right((n+1) & 0xffffffff, 32, 1)
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"decoded_value_hex": hex(value), "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target+signed), "rolling_key_hex": hex(intermediate ^ n)}


def decode_frame(layout, key, operand, word, target):
    slot = operand ^ (key & 255)
    if layout == "reverse":
        slot = (((~(((slot-1) & 255) ^ 0xe9)) & 255)-4) & 255
        slot = rotate_right(slot, 8, 7)
    elif layout == "forward":
        slot = (-(((rotate_right(slot, 8, 1)-1) & 255) ^ 0x60)) & 255
    else:
        raise ValueError("Unknown reviewed layout")
    intermediate = key ^ slot
    n = word ^ (intermediate & 0xffffffff)
    if layout == "reverse":
        n = (~(((((n+1) & 0xffffffff) ^ 0x225821b6)+1) & 0xffffffff)) & 0xffffffff
    else:
        n = int.from_bytes(n.to_bytes(4, "little"), "big")
        n = (n+0x0e042b5c) & 0xffffffff
        n = int.from_bytes(n.to_bytes(4, "little"), "big")
        n = rotate_right(n, 32, 1)
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"frame_offset_bytes": slot, "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target+signed), "rolling_key_hex": hex(intermediate ^ n)}


def decode_add(layout, key, word, target):
    n = word ^ (key & 0xffffffff)
    if layout == "reverse":
        n = rotate_right((n+0x3db711fc) & 0xffffffff, 32, 29)
        n = (-((~n) & 0xffffffff)) & 0xffffffff
    elif layout == "forward":
        n = int.from_bytes(n.to_bytes(4, "little"), "big")
        n = rotate_right(n, 32, 1)
        n = ((-n+1) & 0xffffffff) ^ 0x292b01b9
        n = (n+0x02073bb9) & 0xffffffff
    else:
        raise ValueError("Unknown reviewed layout")
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target+signed), "rolling_key_hex": hex(key ^ n)}


def decode_cursor(layout, key, word, target):
    if layout != "reverse":
        raise ValueError("Unreviewed cursor layout")
    n = rotate_right(word ^ (key & 0xffffffff) ^ 0x7c1e2421, 32, 3)
    n = (-int.from_bytes(n.to_bytes(4, "little"), "big")) & 0xffffffff
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target+signed), "rolling_key_hex": hex(key ^ n)}
