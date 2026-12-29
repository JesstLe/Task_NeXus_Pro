"""One reviewed source-cursor switch and its two fixed symbolic alternatives."""
from stack_logic_model import review_plain, term


SWITCH = [
    ("source_load", "mov", "r8, qword ptr [r9]"), ("stack_advance", "add", "r9, 8"),
    ("source_assign", "mov", "r10, r8"), ("key_assign", "mov", "rdi, r10"),
    ("delta_load", "movabs", "r11, 0"), ("key_normalize", "sub", "rdi, r11"),
    ("anchor", "lea", "rsi, [rip - 7]"), ("word_pointer", "sub", "r10, 4"),
    ("word_load", "mov", "ebx, dword ptr [r10]"), ("word_xor", "xor", "ebx, edi"),
    ("word_add", "add", "ebx, 0x2bfd132e"), ("word_neg1", "neg", "ebx"),
    ("word_not", "not", "ebx"), ("word_neg2", "neg", "ebx"),
    ("key_save", "push", "rdi"), ("key_update", "xor", "dword ptr [rsp], ebx"),
    ("key_restore", "pop", "rdi"), ("word_sign", "movsxd", "rbx, ebx"),
    ("target_add", "add", "rsi, rbx")]


def recognize_switch(graph):
    common = [("r9", None, None, ["stack_advance"]),
              ("r10", "source_assign", None, ["source_assign", "word_pointer"]),
              ("rdi", "key_assign", "key_save", ["key_assign", "key_normalize"]),
              ("rdi", "key_restore", None, ["key_restore"]),
              ("rsi", "anchor", None, ["anchor", "target_add"])]
    guards = [("r8", "source_load", "source_assign", ["source_load"]),
              ("r11", "delta_load", "key_normalize", ["delta_load"]),
              ("rbx", "word_load", "target_add", ["word_load", "word_xor", "word_add", "word_neg1", "word_not", "word_neg2", "word_sign"])]
    proof = review_plain(graph, "source_cursor_switch_v1", SWITCH, guards,
                         ["source_load", "word_load", "key_update"], common_specs=common)
    if proof["supported"]:
        proof.update(requires_dir64_field="0x197c5582", anchor_rva="0x197c5591",
                     limits="Raw zero R11 immediate is usable only after separately proving its DIR64 relocation. Dead R10/RSI prefix writes are killed before live source/anchor. No native execution.")
    return proof


def pointer_cases(value, boolean_term):
    mask = {"op": "add", "args": [boolean_term, {"op": "const", "hex": "0xffffffffffffffff"}]}
    expected = {"op": "add", "args": [{"op": "add", "args": [
        {"op": "and", "args": [{"op": "not", "arg": mask}, {"op": "const", "hex": "0x19545148e"}]},
        {"op": "and", "args": [mask, {"op": "const", "hex": "0x195451574"}]}]},
        {"op": "opaque", "symbol": "DIR64_load_delta"}]}
    if term(value) != expected:
        raise ValueError("Source pointer lacks the exact audited Boolean-mask and DIR64 provenance")
    return [{"boolean_value": b, "X_condition": "X==1" if b == 0 else "X!=1",
             "preferred_pointer_va": hex(0x195451574 if b == 0 else 0x19545148e),
             "loaded_pointer": "preferred_pointer + DIR64_load_delta modulo2^64"} for b in (0, 1)]


def switch_dispatch(preferred_pointer, word):
    n = (1 - ((word ^ (preferred_pointer & 0xffffffff)) + 0x2bfd132e)) & 0xffffffff
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"normalized_key_hex": hex(preferred_pointer), "decoded_offset_u32": n,
            "signed_offset": signed, "next_target_rva": hex(0x197c5591+signed),
            "rolling_key_hex": hex(preferred_pointer ^ n)}
