"""Offline hypothesis helpers, NOT recovered game hash functions.

FNV/Murmur forward forms and inverse arithmetic operate modulo 2**64.
MurmurHash64A reference: Austin Appleby's public-domain MurmurHash2.cpp.
XXH64 inverse follows the published XXH64 operations for inputs <32 bytes;
the inverse is this project's own derivation, not copied game code.
"""
MASK = (1 << 64) - 1
MOD = 1 << 64
FNV_PRIME = 1099511628211
MUR_PRIME = 0xc6a4a7935bd1e995
P1, P2, P3, P4, P5 = (0x9e3779b185ebca87, 0xc2b2ae3d27d4eb4f, 0x165667b19e3779f9, 0x85ebca77c2b2ae63, 0x27d4eb2f165667c5)
FNV_INV = pow(FNV_PRIME, -1, MOD)
MUR_INV = pow(MUR_PRIME, -1, MOD)
P1_INV, P2_INV, P3_INV = (pow(p, -1, MOD) for p in (P1, P2, P3))


def rotate_left(value, shift):
    return ((value << shift) | (value >> (64 - shift))) & MASK


def undo_xor_right(value, shift):
    if not 1 <= shift < 64 or not 0 <= value <= MASK:
        raise ValueError("Expected uint64 and shift 1..63")
    result = 0
    for n in range(0, 64, shift):
        result ^= value >> n
    return result


def fnv64(data, seed, xor_first=True):
    value = seed
    for byte in data:
        value = ((value ^ byte) * FNV_PRIME) & MASK if xor_first else ((value * FNV_PRIME) ^ byte) & MASK
    return value


def infer_fnv_seed(data, result, xor_first=True):
    value = result
    for byte in reversed(data):
        value = ((value * FNV_INV) & MASK) ^ byte if xor_first else ((value ^ byte) * FNV_INV) & MASK
    return value


def murmur64a(data, seed):
    value = (seed ^ (len(data) * MUR_PRIME)) & MASK
    end = len(data) // 8 * 8
    for at in range(0, end, 8):
        word = int.from_bytes(data[at:at + 8], "little") * MUR_PRIME & MASK
        word = (word ^ (word >> 47)) * MUR_PRIME & MASK
        value = ((value ^ word) * MUR_PRIME) & MASK
    if len(data) > end:
        value = ((value ^ int.from_bytes(data[end:], "little")) * MUR_PRIME) & MASK
    value ^= value >> 47
    value = value * MUR_PRIME & MASK
    return value ^ (value >> 47)


def infer_murmur64a_seed(data, result):
    value = undo_xor_right(undo_xor_right(result, 47) * MUR_INV & MASK, 47)
    end = len(data) // 8 * 8
    if len(data) > end:
        value = ((value * MUR_INV) & MASK) ^ int.from_bytes(data[end:], "little")
    for at in range(end - 8, -1, -8):
        word = int.from_bytes(data[at:at + 8], "little") * MUR_PRIME & MASK
        word = (word ^ (word >> 47)) * MUR_PRIME & MASK
        value = ((value * MUR_INV) & MASK) ^ word
    return value ^ ((len(data) * MUR_PRIME) & MASK)


def infer_xxh64_short_seed(data, result):
    if len(data) >= 32:
        raise ValueError("XXH64 inverse only covers byte lengths <32")
    value = undo_xor_right(result, 32) * P3_INV & MASK
    value = undo_xor_right(value, 29) * P2_INV & MASK
    value = undo_xor_right(value, 33)
    end = len(data) // 8 * 8
    has_word32 = len(data) - end >= 4
    tail_start = end + 4 if has_word32 else end
    for at in range(len(data) - 1, tail_start - 1, -1):
        value = rotate_left(value * P1_INV & MASK, 53) ^ (data[at] * P5 & MASK)
    if has_word32:
        value = rotate_left((value - P3) * P2_INV & MASK, 41) ^ (int.from_bytes(data[end:end + 4], "little") * P1 & MASK)
    for at in range(end - 8, -1, -8):
        word = rotate_left(int.from_bytes(data[at:at + 8], "little") * P2 & MASK, 31) * P1 & MASK
        value = rotate_left((value - P4) * P1_INV & MASK, 37) ^ word
    return (value - len(data) - P5) & MASK
