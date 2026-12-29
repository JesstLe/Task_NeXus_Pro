"""One fixed RSI saved-stack QWORD write after the Phase39 frontier.

Two saved QWORDs supply a proved S-relative destination and an unchanged
eight-byte value before the saved cursor advances by16. The caller rejects
unknown/external destinations. No process write or native execution occurs.
"""
from copy import deepcopy
import hashlib
import struct

from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard

M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'logic_rsi_saved_write64_v1'
PROFILE = {
    'root_rva': '0x19799a7d', 'instructions': 39, 'native_bytes': 125,
    'signature': '69003edfd220810559c1bac8a97a04b541457cb3d9df8dc60c956eb5044f6d37',
    'locations_sha256': 'c4abf6e7e70a6149ab1b8154fd1f493ddf11d2fe3fda3cfad895cc67be469260',
    'raw_sha256': '804c94af917413e4971842ec05dc3a7433f1500e07c9bff0478514784e599e3a',
    'blocks': ['0x19799a7d', '0x197f8e5a', '0x198d0656', '0x198498a6'],
    'edges': [['0x19799ac0', '0x197f8e5a', 'direct_jump'],
              ['0x197f8e62', '0x198d0656', 'direct_jump'],
              ['0x198d0676', '0x198498a6', 'direct_jump']],
}


def store_dispatch(key, word, target):
    if (type(key) is not int or not 0 <= key <= M64 or
            type(word) is not int or not 0 <= word <= M32 or type(target) is not int):
        raise ValueError('Expected u64 key, encoded u32 and integer target RVA')
    n = (word ^ (key & M32)) & M32
    n = (~n) & M32
    n = (-n) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = (n - 1) & M32
    n = (~n) & M32
    n = ((n >> 1) | (n << 31)) & M32
    signed = struct.unpack('<i', struct.pack('<I', n))[0]
    return {'decoded_offset_u32': n, 'signed_offset': signed,
            'next_target_rva': hex(target + signed), 'rolling_key_hex': hex(key ^ n)}


def _profile_guard(graph):
    if (graph.get('truncated') or graph.get('pending_frontier') or
            graph.get('root_rvas') != [PROFILE['root_rva']]):
        return {'supported': False, 'reason': 'logic_store_bound_or_root'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    blocks = graph['blocks']
    rows = [row for b in blocks for row in b['instructions']]
    raw = b''.join(bytes.fromhex(row['bytes']) for row in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    if (len(rows) != PROFILE['instructions'] or len(raw) != PROFILE['native_bytes'] or
            hashlib.sha256(raw).hexdigest() != PROFILE['raw_sha256'] or
            hashlib.sha256(text.encode()).hexdigest() != PROFILE['signature'] or
            hashlib.sha256(locations.encode()).hexdigest() != PROFILE['locations_sha256'] or
            [b['rva'] for b in blocks] != PROFILE['blocks']):
        return {'supported': False, 'reason': 'logic_store_profile_or_location_mismatch'}
    if ([[e['from'], e['to'], e['kind']] for e in graph.get('edges', [])] != PROFILE['edges'] or
            [b['stop'] for b in blocks] != ['direct_jump'] * 3 + ['return_target_unresolved']):
        return {'supported': False, 'reason': 'logic_store_edges_or_terminal_mismatch'}
    for block in blocks:
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'logic_store_preferred_va_mismatch'}
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return {'supported': False, 'reason': 'logic_store_noncontiguous'}
    return None


def recognize_store(graph, mode):
    if mode != 'rsi_reverse':
        return {'supported': False, 'reason': 'different_logic_store_layout'}
    invalid = _profile_guard(graph)
    if invalid:
        return invalid
    roles = [
        ('address_load', 'mov', 'rbp, qword ptr [rdi]'),
        ('value_load', 'mov', 'rcx, qword ptr [rdi + 8]'),
        ('saved_advance', 'add', 'rdi, 0x10'),
        ('indirect_store', 'mov', 'qword ptr [rbp + riz], rcx'),
        ('word_pointer', 'sub', 'rsi, 4'), ('undefined_scan', 'bsr', 'ebx, r13d'),
        ('word_load', 'mov', 'ebx, dword ptr [rsi]'), ('word_xor', 'xor', 'ebx, r8d'),
        ('word_not1', 'not', 'ebx'), ('word_neg', 'neg', 'ebx'),
        ('word_swap', 'bswap', 'ebx'), ('word_dec', 'dec', 'ebx'),
        ('word_not2', 'not', 'ebx'), ('word_ror', 'ror', 'ebx, 1'),
        ('key_save', 'push', 'r8'), ('key_word_update', 'xor', 'dword ptr [rsp], ebx'),
        ('key_restore', 'pop', 'r8'), ('word_sign', 'movsxd', 'rbx, ebx'),
        ('target_add', 'add', 'r11, rbx'), ('dispatch_push', 'push', 'r11'), ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('rdi', None, None, ['saved_advance']), ('rsi', None, None, ['word_pointer']),
        ('r11', None, None, ['target_add']), ('r8', None, 'key_save', []),
        ('r8', 'key_restore', None, ['key_restore']),
        ('rbp', 'address_load', 'indirect_store', ['address_load']),
        ('rcx', 'value_load', 'indirect_store', ['value_load']),
        ('rbx', 'word_load', 'target_add', ['word_load', 'word_xor', 'word_not1', 'word_neg',
                                         'word_swap', 'word_dec', 'word_not2', 'word_ror', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['address_load', 'value_load', 'indirect_store', 'word_load', 'key_word_update'], stack)
    if not proof['supported']:
        return proof
    points = proof['checkpoints']
    if (points['indirect_store']['instruction']['bytes'] != '48894c2500' or
            points['undefined_scan']['instruction']['bytes'] != '410fbddd' or
            points['word_load']['instruction']['bytes'] != '8b1e' or
            points['undefined_scan']['index'] + 1 != points['word_load']['index'] or
            points['word_load']['index'] + 1 != points['word_xor']['index']):
        return {'supported': False, 'reason': 'logic_store_SIB_or_dead_scan_encoding_mismatch'}
    proof.update(
        mode=mode, dispatch_form='push_r11_ret', source_register='rsi', saved_cursor_register='rdi',
        key_register='r8', target_register='r11', operand_bytes=0, value_bytes=8,
        saved_adjust_bytes=16, source_advance_bytes=-4,
        original_sha256=ORIGINAL_SHA256, profile=deepcopy(PROFILE),
        profile_kind='whole_fixed_native_instruction_and_location_signature',
        indirect_write_bytes=8,
        source_memory_requirement='Load one8B pointer and one8B value before advancing saved16B. The destination must be a proved saved_stack_base address; otherwise the effect stops without an external write.',
        literal_address_encoding={'instruction': points['indirect_store']['instruction'],
            'REX_W': 1, 'REX_X': 0, 'mod': 1, 'sib_scale': 0, 'sib_index': 4, 'sib_base': 5, 'disp8': 0,
            'address_bits': 64, 'operand_bits': 64,
            'meaning': 'RBP+0; SIB index4 with REX.X=0 has no index. RIZ is not an unknown runtime register.',
            'assumption': '64-bit long mode, flat saved-stack addressing and normal completion; no address-size or FS/GS override.'},
        conditional_undefined_scratch_results=[{
            'instruction': points['undefined_scan']['instruction'], 'undefined_when': 'r13d == 0',
            'destination_result': 'not evaluated', 'full_overwrite': points['word_load']['instruction'],
            'scratch_flags_overwrite': points['word_xor']['instruction'],
            'basis': 'BSR EBX,R13D has no assumed nonzero source. The immediately following MOV EBX,[RSI] defines the full family by zero extension; independent XOR follows before any flags reader. No saved value/address/key/target or memory sink consumes the BSR result.'}],
        value_effect='The already loaded full QWORD value is stored at the proved S destination. Partial bytes at any alias are handled by the existing saved-byte dictionary; the value is never widened from DWORD or replaced by zero.',
        flags_effect='No value PUSHFQ/POPFQ snapshot is produced or consumed. Decoder/scratch flags do not become an additional projected memory value.',
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'runtime target address',
                               'basis': 'PUSH R8/XOR DWORD/POP changes only saved key low32; terminal PUSH R11/RET leaves the target at frame-8.'},
        requires_taken_branch_proof=False,
        repair_profile={'supported': False, 'reason': 'This exact direct chain has no geometry branch or frame repair.'},
        limits='One fixed RSI QWORD-write profile and pure decoder. Caller verifies the original whole-DLL/hash closure and a strict S-relative destination. No game/host memory write, arbitrary addressing or native execution.')
    return proof


def store_specs():
    return {RECIPE: {'operation': 'saved_write64', 'operand_bytes': 0, 'value_bytes': 8,
                     'saved_adjust_bytes': 16, 'allows_literal_repair': False, 'decode': store_dispatch}}
