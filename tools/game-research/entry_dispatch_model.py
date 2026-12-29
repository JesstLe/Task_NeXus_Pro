"""Version-specific algebra projected from GameAssembly entry instructions.

Project reconstruction of one bootstrap dispatch, not a generic devirtualizer,
not game execution, and not recovered gameplay source.
"""
MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1


def swap32(value):
    return int.from_bytes((value & MASK32).to_bytes(4, "little"), "big")


def preferred_stream_pointer(entry_seed):
    value = swap32(entry_seed)
    value = (~value) & MASK32
    value = (value - 0x78c27115) & MASK32
    return swap32(value) + (1 << 32)


def first_dispatch(entry_seed, cipher_word, image_base, anchor_rva, relocation_delta=0):
    preferred_pointer = preferred_stream_pointer(entry_seed)
    # Two DIR64 relocations patch zero immediates by the same load delta.
    loaded_pointer = (preferred_pointer + relocation_delta) & MASK64
    normalized_key = (loaded_pointer - (relocation_delta & MASK64)) & MASK64
    decoded32 = (1 - (((cipher_word ^ (normalized_key & MASK32)) + 0x2bfd132e) & MASK32)) & MASK32
    signed_offset = decoded32 if decoded32 < (1 << 31) else decoded32 - (1 << 32)
    loaded_anchor = (image_base + relocation_delta + anchor_rva) & MASK64
    loaded_target = (loaded_anchor + signed_offset) & MASK64
    return {"preferred_pointer_va": hex(preferred_pointer), "loaded_pointer_va": hex(loaded_pointer),
            "stream_read_rva": hex(preferred_pointer - image_base - 4), "normalized_key_u32": normalized_key & MASK32,
            "cipher_word_u32": cipher_word, "decoded_u32": decoded32, "signed_offset": signed_offset,
            "target_rva": hex((loaded_target - image_base - relocation_delta) & MASK64), "loaded_target_va": hex(loaded_target),
            "rolling_key_hex": hex(normalized_key ^ decoded32)}


def first_context_transfer(first_result, operand_byte, next_cipher_word):
    key = int(first_result["rolling_key_hex"], 16)
    slot = (operand_byte ^ (key & 0xff)) & 0xff
    slot = ((slot >> 1) | (slot << 7)) & 0xff
    slot ^= 0x0e
    slot = ((slot << 1) | (slot >> 7)) & 0xff
    slot = (slot + 0xef) & 0xff
    key = (key & ~0xff) | ((key & 0xff) ^ slot)
    value = (~(next_cipher_word ^ (key & MASK32))) & MASK32
    value = (value + 0x0bcb4cf8) & MASK32
    value = (~swap32(value)) & MASK32
    signed = value if value < (1 << 31) else value - (1 << 32)
    return {"context_frame_offset": slot, "store_bytes": 8, "stored_symbol": "saved_DIR64_relocation_delta",
            "key_after_operand": hex(key), "decoded_u32": value, "signed_offset": signed,
            "target_rva": hex(int(first_result["target_rva"], 16) + signed), "rolling_key_hex": hex(key ^ value)}
