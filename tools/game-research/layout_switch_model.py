"""Two whole-byte-profile contracts for new source/stack register layouts."""
import hashlib

PROFILES = {
    "0x198b9184": {"recipe": "layout_switch_reverse_v1", "instructions": 49,
        "signature": "4a3b8874a20cd3f77aee15f2109bd657d1bcd5ce361d9a9805f9d523fb1dcc8c",
        "blocks": ["0x198b9184", "0x197d6017", "0x1982086e", "0x197f6056"],
        "delta_field_rva": "0x197d6024", "anchor_rva": "0x197d6033", "source_register": "r11",
        "saved_cursor_register": "r8", "target_register": "rbx", "source_read_bias": -4, "source_advance_after_read": 0,
        "dispatch_form": "push_rbx_ret"},
    "0x198cfb21": {"recipe": "layout_switch_forward_v1", "instructions": 54,
        "signature": "44a6c3da93f2c72f8d8e97ea2776ae0bbf54b669b359f2148af6673f7158ac04",
        "blocks": ["0x198cfb21", "0x197b8690", "0x19871716", "0x197e0181", "0x197af187", "0x197ac584", "0x1985d54a"],
        "delta_field_rva": "0x19871722", "anchor_rva": "0x1987173f", "source_register": "r8",
        "saved_cursor_register": "r11", "target_register": "rbp", "source_read_bias": 0, "source_advance_after_read": 4,
        "dispatch_form": "jmp_rbp"},
}


def recognize_layout_switch(graph):
    if graph.get("truncated"):
        return {"supported": False, "reason": "truncated_graph"}
    blocks = graph["blocks"]
    root = blocks[0]["rva"] if blocks else None
    p = PROFILES.get(root)
    if p is None:
        return {"supported": False, "reason": "not_one_of_two_reviewed_layout_roots"}
    rows = [r for b in blocks for r in b["instructions"]]
    encoded = "\n".join("|".join((r["rva"], r["bytes"], r["mnemonic"], r["operands"])) for r in rows)
    if len(rows) != p["instructions"] or [b["rva"] for b in blocks] != p["blocks"] or hashlib.sha256(encoded.encode()).hexdigest() != p["signature"]:
        return {"supported": False, "reason": "full_native_profile_mismatch"}
    return {"supported": True, **p, "profile_kind": "whole_fixed_native_instruction_signature",
            "selected_candidate_block_rvas": p["blocks"],
            "checkpoints": {"dispatch": {"index": len(rows)-1, "instruction": rows[-1]}},
            "live_register_guards": [], "retained_flags_spans": [],
            "limits": "Every one of49/54 original instruction records pinned; data/address/key formula and dead scratch kills separately reviewed, not a general register-renaming interpreter. Requires proved DIR64 field and normal completion."}


def layout_dispatch(recipe, preferred, word):
    mask = 0xffffffff
    n = word ^ (preferred & mask)
    if recipe == "layout_switch_reverse_v1":
        n = ((n << 2) | (n >> 30)) & mask
        n = (n+0x1fed2e37) & mask
        n = int.from_bytes(n.to_bytes(4, "little"), "big") ^ 0x545d6720
        anchor = 0x197d6033
    elif recipe == "layout_switch_forward_v1":
        n = (-((n-0x0f2f0079) & mask)+1) & mask
        n = ((n << 1) | (n >> 31)) & mask
        anchor = 0x1987173f
    else:
        raise ValueError("Unknown reviewed layout formula")
    signed = n if n < 1 << 31 else n-(1 << 32)
    return {"normalized_key_hex": hex(preferred), "decoded_offset_u32": n, "signed_offset": signed,
            "next_target_rva": hex(anchor+signed), "rolling_key_hex": hex(preferred ^ n)}
