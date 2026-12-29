"""Reviewed NAND64 slice and stage-scoped symbolic status-word provenance."""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent / "python"))
import capstone as cs
from stack_logic_model import review_plain, rotate, term, not64, and64, or64, add64, constant, from_term
from trace_memory import extract
from stack_value_model import TAIL
from stack_logic_model import symbolic_nor64, symbolic_add, symbolic_nand32, symbolic_add32, recognize_load, recognize_nor
from context_transport_model import register_family

NAND64 = [("left_load", "mov", "r11, qword ptr [r9]"), ("right_load", "mov", "r8, qword ptr [r9 + 8]"),
          ("left_not", "not", "r11"), ("right_not", "not", "r8"), ("value_or", "or", "r11, r8"),
          ("result_store", "mov", "qword ptr [r9 + 8], r11"), ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r9]"),
          ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "edx, dword ptr [r10]"), ("word_xor", "xor", "edx, edi"),
          ("word_xor2", "xor", "edx, 0x7ac60bd4"), ("word_inc", "inc", "edx"), ("word_rol", "rol", "edx, 1"),
          ("word_xor3", "xor", "edx, 0x18f63bf0"), ("word_add", "add", "edx, 0x10a645f0"),
          ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"), ("key_restore", "pop", "rdi"),
          ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rsi, rdx")]
PUSH16 = [("value_pointer", "sub", "r10, 2"), ("value_load", "movzx", "ebp, word ptr [r10]"), ("value_xor", "xor", "bp, di"),
          ("value_sub", "sub", "bp, 0x7089"), ("value_ror", "ror", "bp, 1"), ("value_inc", "inc", "bp"), ("value_not", "not", "bp"),
          ("key_half_update", "xor", "di, bp"), ("stack_allocate", "sub", "r9, 2"), ("value_store", "mov", "word ptr [r9], bp"),
          ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "edx, dword ptr [r10]"), ("word_xor", "xor", "edx, edi"),
          ("word_sub", "sub", "edx, 0x3d541da0"), ("word_not1", "not", "edx"), ("word_dec", "dec", "edx"),
          ("word_not2", "not", "edx"), ("word_add", "add", "edx, 0x21c42a5a"),
          ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], edx"), ("key_restore", "pop", "rdi"),
          ("word_sign", "movsxd", "rdx, edx"), ("target_add", "add", "rsi, rdx")]
SHR64 = [("source_load", "mov", "r11, qword ptr [r9]"), ("count_load", "mov", "cl, byte ptr [r9 + 8]"),
         ("stack_allocate", "sub", "r9, 6"), ("value_shift", "shr", "r11, cl"), ("result_store", "mov", "qword ptr [r9 + 8], r11"),
         ("flags_save", "pushfq", ""), ("flags_store", "pop", "qword ptr [r9]"),
         ("word_pointer", "sub", "r10, 4"), ("word_load", "mov", "eax, dword ptr [r10]"), ("word_xor", "xor", "eax, edi"),
         ("word_dec", "dec", "eax"), ("word_neg", "neg", "eax"), ("word_sub", "sub", "eax, 0x14af7199"), ("word_rol", "rol", "eax, 1"),
         ("key_save", "push", "rdi"), ("key_word_update", "xor", "dword ptr [rsp], eax"), ("key_restore", "pop", "rdi"),
         ("word_sign", "movsxd", "rax, eax"), ("target_add", "add", "rsi, rax")]


def recognize_nand64(graph):
    guards = [("r11", "left_load", "result_store", ["left_load", "left_not", "value_or"]),
              ("r8", "right_load", "value_or", ["right_load", "right_not"]),
              ("rdx", "word_load", "target_add", [r[0] for r in NAND64 if r[0].startswith("word_") and r[0] != "word_pointer"])]
    return review_plain(graph, "stack_nand64_flags_v1", NAND64, guards,
                        ["left_load", "right_load", "result_store", "flags_store", "word_load", "key_word_update"], ("value_or", "flags_save"))


def recognize_push16(graph):
    common = [("r9", None, None, ["stack_allocate"]), ("r10", None, None, ["value_pointer", "word_pointer"]), ("rsi", None, None, ["target_add"]),
              ("rdi", None, "key_save", ["key_half_update"]), ("rdi", "key_restore", None, ["key_restore"])]
    guards = [("rbp", "value_load", "value_store", [r[0] for r in PUSH16 if r[0].startswith("value_") and r[0] not in ("value_pointer", "value_store")]),
              ("rdx", "word_load", "target_add", [r[0] for r in PUSH16 if r[0].startswith("word_") and r[0] != "word_pointer"]),
              ("rbx", "frame_limit", "stack_compare", ["frame_limit"])]
    return review_plain(graph, "constant_word_push_v1", PUSH16 + TAIL[:-2], guards,
                        ["value_load", "value_store", "word_load", "key_word_update"], ("stack_compare", "guard_ja"), guarded=True, common_specs=common)


def recognize_shr64(graph):
    original = [r for b in graph["blocks"] for r in b["instructions"]]
    omitted = [r for r in original if r["mnemonic"] == "lahf"]
    if len(omitted) != 1 or (omitted[0]["bytes"], omitted[0]["operands"]) != ("9f", ""):
        return {"supported": False, "reason": "no_single_reviewed_lahf"}
    projected = deepcopy(graph)
    for b in projected["blocks"]:
        b["instructions"] = [r for r in b["instructions"] if r["rva"] != omitted[0]["rva"]]
    guards = [("r11", "source_load", "result_store", ["source_load", "value_shift"]), ("rcx", "count_load", "value_shift", ["count_load"]),
              ("rax", "word_load", "target_add", [r[0] for r in SHR64 if r[0].startswith("word_") and r[0] != "word_pointer"]),
              ("rbx", "frame_limit", "stack_compare", ["frame_limit"])]
    proof = review_plain(projected, "stack_shr64_flags_v1", SHR64 + TAIL[:-2], guards,
                         ["source_load", "count_load", "result_store", "flags_store", "word_load", "key_word_update"],
                         ("value_shift", "flags_save"), ["stack_allocate"], True, additional_flags=[("stack_compare", "guard_ja")])
    if not proof["supported"]:
        return proof
    roles = proof["checkpoints"]
    if not original.index(omitted[0]) < next(j for j, r in enumerate(original) if r["rva"] == roles["value_shift"]["instruction"]["rva"]):
        return {"supported": False, "reason": "lahf_not_before_flag_kill"}
    proof.update(projection_omissions=omitted, requires_known_nonzero_count=True,
                 omitted_effect_proof={"written_family": "rax", "written_register": "ah", "pre_shift_rax_reads_may_exist": True,
                                       "protected_sinks": ["r11", "rcx", "r9", "rsp", "rsi", "rdi"],
                                       "full_eax_kill": roles["word_load"]["instruction"]["rva"], "status_flags_redefined_by_nonzero_shift": True},
                 limits="LAHF scratch may be read by dead RAX math; all data/address/key sinks guarded, EAX later killed, status flags defined/undefined by a separately proved known nonzero SHR count. No arbitrary native evaluation.")
    return proof


def recognize_nor64_dead_bswap(graph):
    rows = [r for b in graph["blocks"] for r in b["instructions"]]
    omitted = [r for r in rows if (r["mnemonic"], r["operands"]) == ("bswap", "cx")]
    if len(omitted) != 1 or omitted[0]["bytes"] != "660fc9":
        return {"supported": False, "reason": "no_single_reviewed_bswap_cx"}
    projected = deepcopy(graph)
    for block in projected["blocks"]:
        block["instructions"] = [r for r in block["instructions"] if r["rva"] != omitted[0]["rva"]]
    proof = recognize_nor(projected)
    if not proof["supported"]:
        return {"supported": False, "reason": "nor_projection_unproven", "projection": proof}
    roles = proof["checkpoints"]
    at = rows.index(omitted[0])
    locate = lambda label: next(j for j, r in enumerate(rows) if r["rva"] == roles[label]["instruction"]["rva"])
    if not locate("value_and") < at < locate("flags_save") < locate("word_load"):
        return {"supported": False, "reason": "bswap_not_in_reviewed_dead_span"}
    proof.update(recipe="stack_nor64_dead_bswap16_v1", projection_omissions=omitted,
                 omitted_effect_proof={"written_family": "rcx", "written_register": "cx", "destination_result": "undefined",
                                       "flags_affected": "None per Intel BSWAP reference", "full_ecx_kill": roles["word_load"]["instruction"]["rva"],
                                       "data_address_key_sinks_guarded": True},
                 limits="One exact BSWAP CX destination result remains undefined and is discarded before full ECX load. Intel specifies no flags affected; no concrete CX value or actual reachability assumed.")
    return proof


def nand64_dispatch(key, word, target):
    mask = (1 << 32) - 1
    n = ((word ^ (key & mask) ^ 0x7ac60bd4) + 1) & mask
    n = ((rotate(n, 32, 1) ^ 0x18f63bf0) + 0x10a645f0) & mask
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def push16_dispatch(key, encoded, word, target):
    value = ((encoded ^ (key & 0xffff)) - 0x7089) & 0xffff
    value = (~(rotate(value, 16, 15) + 1)) & 0xffff
    intermediate = key ^ value
    mask = (1 << 32) - 1
    n = ((word ^ (intermediate & mask)) - 0x3d541da0) & mask
    n = (~n) & mask
    n = (n - 1) & mask
    n = (~n + 0x21c42a5a) & mask
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_value_u16": value, "key_after_operand_hex": hex(intermediate), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(intermediate ^ n)}


def shr64_dispatch(key, word, target):
    mask = (1 << 32) - 1
    n = ((word ^ (key & mask)) - 1) & mask
    n = (-n - 0x14af7199) & mask
    n = rotate(n, 32, 1)
    signed = n if n < 1 << 31 else n - (1 << 32)
    return {"decoded_offset_u32": n, "signed_offset": signed, "next_target_rva": hex(target + signed), "rolling_key_hex": hex(key ^ n)}


def known_bits(t):
    mask = (1 << 64) - 1
    op = t["op"]
    if op == "const":
        n = int(t["hex"], 16)
        return n, (~n) & mask
    if op == "not":
        one, zero = known_bits(t["arg"])
        return zero, one
    if op in ("and", "or"):
        a, b = [known_bits(n) for n in t["args"]]
        return (a[0] & b[0], a[1] | b[1]) if op == "and" else (a[0] | b[0], a[1] & b[1])
    if op == "extract":
        a, b = known_bits(t["arg"])
        small = (1 << t["bits"]) - 1
        return (a >> t["lsb"]) & small, (((b >> t["lsb"]) & small) | (mask ^ small))
    return 0, 0


def normalize(t):
    op = t["op"]
    if op in ("const", "opaque", "address"):
        return t
    if op == "not":
        a = normalize(t["arg"])
        if a["op"] in ("or", "and"):
            x, y = [normalize(not64(n)) for n in a["args"]]
            return normalize(and64(x, y) if a["op"] == "or" else or64(x, y))
        result = not64(a)
        return normalize(result) if result["op"] != "not" else result
    if op in ("or", "and", "add"):
        a, b = [normalize(n) for n in t["args"]]
        if op == "or":
            result = or64(a, b)
            one, zero = known_bits(result)
            return constant(one) if one | zero == (1 << 64) - 1 else result
        if op == "add":
            possible_a, possible_b = ((~known_bits(n)[1]) & ((1 << 64) - 1) for n in (a, b))
            return or64(a, b) if possible_a & possible_b == 0 else add64(a, b)
        # Fold masks and distribute a fixed mask over an OR. This proves the
        # disjoint status-mask merge without assigning any unknown flag bits.
        for fixed, other in ((a, b), (b, a)):
            if fixed["op"] == "const" and (((~known_bits(other)[1]) & ((1 << 64) - 1)) & ~int(fixed["hex"], 16)) == 0:
                return other
            if fixed["op"] == "const" and other["op"] == "and":
                x, y = other["args"]
                if x["op"] == "const":
                    return normalize(and64(constant(int(x["hex"], 16) & int(fixed["hex"], 16)), y))
                if y["op"] == "const":
                    return normalize(and64(constant(int(y["hex"], 16) & int(fixed["hex"], 16)), x))
            if fixed["op"] == "const" and other["op"] == "or":
                x, y = other["args"]
                return or64(normalize(and64(fixed, x)), normalize(and64(fixed, y)))
        return and64(a, b)
    if op == "extract":
        arg = normalize(t["arg"])
        if arg["op"] in ("or", "and"):
            x, y = [normalize(extract(n, t["lsb"], t["bits"])) for n in arg["args"]]
            return normalize(or64(x, y) if arg["op"] == "or" else and64(x, y))
        return extract(arg, t["lsb"], t["bits"])
    if op == "concat_le":
        return {"op": op, "parts": [{"term": normalize(p["term"]), "bits": p["bits"]} for p in t["parts"]]}
    return t


def symbolic_shr64(value, count, step):
    effective = count & 63
    if effective == 0:
        raise ValueError("LAHF/flags projection requires known nonzero shift count")
    source = normalize(term(value))
    if source["op"] == "const":
        t = constant(int(source["hex"], 16) >> effective)
    else:
        t = {"op": "shr", "arg": source, "count": effective}
        if source["op"] == "and":
            for fixed, other in (source["args"], list(reversed(source["args"]))):
                if fixed["op"] == "const":
                    n = int(fixed["hex"], 16)
                    shifted = n >> effective
                    if shifted and (shifted & (shifted + 1)) == 0 and n == shifted << effective:
                        t = normalize(extract(other, effective, shifted.bit_length()))
                        break
    result = from_term(t, f"shr64_result(phase19_step{step})", "symbolic_shr64")
    one, zero = known_bits(source)
    known = {}
    bit = 1 << (effective - 1)
    if one & bit or zero & bit:
        known["CF"] = int(bool(one & bit))
    known["SF"] = 0
    if "value_u64_hex" in result:
        n = int(result["value_u64_hex"], 16)
        known.update(ZF=int(n == 0), PF=int((n & 255).bit_count() % 2 == 0))
    flags = {"symbol": f"pushfq_after_shr64(phase19_step{step})", "source": "pushfq_after_shr64", "result_term": t,
             "known_arithmetic_bits": known, "undefined_arithmetic_bits": ["AF"] + (["OF"] if effective > 1 else []),
             "limits": "Known nonzero count only; undefined status bits and complete RFLAGS remain unknown."}
    return result, flags, {"raw_count_byte": count, "effective_count": effective, "count_mask": 63, "known_nonzero": True,
                           "normalized_source": source, "result_term": t}


def symbolic_nand64(left, right, step):
    t = not64(and64(term(left), term(right)))
    value = from_term(t, f"nand64_result(phase19_step{step})", "symbolic_nand64")
    known = {"CF": 0, "OF": 0}
    if "value_u64_hex" in value:
        n = int(value["value_u64_hex"], 16)
        known.update(ZF=int(n == 0), SF=n >> 63, PF=int((n & 255).bit_count() % 2 == 0))
    flags = {"symbol": f"pushfq_after_nand64(phase19_step{step})", "source": "pushfq_after_nand64", "operands": [left["symbol"], right["symbol"]],
             "result_term": t, "known_arithmetic_bits": known, "undefined_arithmetic_bits": ["AF"], "limits": "OR status bits only; complete RFLAGS remains unknown."}
    return value, flags


def scoped_binary(kind, left, right, step):
    if kind == "stack_nand64_flags_v1":
        value, flags = symbolic_nand64(left, right, step)
    else:
        fn = {"stack_nor64_flags_v1": symbolic_nor64, "stack_add64_flags_v1": symbolic_add,
              "stack_nand32_flags_v1": symbolic_nand32, "stack_add32_flags_v1": symbolic_add32}[kind]
        marker = f"phase19_{step}"
        value, flags = fn(left, right, marker)
        for output in (value, flags):
            output["symbol"] = output["symbol"].replace(f"phase18_step{marker}", f"phase19_step{step}")
    # Rename only freshly generated identifiers. Input/embedded older symbols
    # must keep their identities across immutable stage snapshots.
    value = from_term(normalize(term(value)), value["symbol"], value["source"])
    if "result_term" in flags:
        flags["result_term"] = normalize(flags["result_term"])
    return value, flags


def recognize_load_lahf(graph):
    rows = [r for b in graph["blocks"] for r in b["instructions"]]
    omitted = [r for r in rows if r["mnemonic"] == "lahf"]
    if len(omitted) != 1 or omitted[0]["bytes"] != "9f" or omitted[0]["operands"]:
        return {"supported": False, "reason": "no_single_reviewed_lahf"}
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    at = rows.index(omitted[0])
    kill = next((j for j in range(at + 1, len(rows)) if (rows[j]["mnemonic"], rows[j]["operands"]) == ("mov", "eax, dword ptr [r10]")), None)
    if kill is None:
        return {"supported": False, "reason": "lahf_value_not_killed"}
    instruction = next(decoder.disasm(bytes.fromhex(omitted[0]["bytes"]), int(omitted[0]["rva"], 16)))
    read, write = [{register_family(decoder.reg_name(n)) for n in regs} for regs in instruction.regs_access()]
    if read != {"rflags"} or write != {"rax"}:
        return {"supported": False, "reason": "different_lahf_effect"}
    pre_kill_reads = []
    for row in rows[at + 1:kill + 1]:
        i = next(decoder.disasm(bytes.fromhex(row["bytes"]), int(row["rva"], 16)))
        if "rax" in {register_family(decoder.reg_name(n)) for n in i.regs_access()[0]}:
            pre_kill_reads.append(row["rva"])
    projected = deepcopy(graph)
    for b in projected["blocks"]:
        b["instructions"] = [r for r in b["instructions"] if r["rva"] != omitted[0]["rva"]]
    proof = recognize_load(projected)
    if not proof["supported"]:
        return {"supported": False, "reason": "load_projection_not_proven", "projection": proof}
    proof.update(recipe="stack_indirect_qword_load_lahf_v1", projection_omissions=omitted,
                 omitted_effect_proof={"written_family": "rax", "written_register": "ah", "read_flags_only": True,
                                       "pre_kill_rax_reads": pre_kill_reads, "full_eax_kill": rows[kill]["rva"], "native_flags_written": False,
                                       "data_address_key_sinks_guarded": True, "word_transform_uses_no_input_flags": True},
                 limits="One actual LAHF AH write and any dead RAX arithmetic are isolated from all guarded data/address/key sinks before complete EAX overwrite. Word decode uses no incoming flags; actual normal completion/x64 feature remains conditional. No execution/emulation.")
    return proof
