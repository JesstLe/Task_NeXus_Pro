"""One fixed SS-addressed saved-DWORD read after the Phase39 R10 frontier.

The caller requires a full saved QWORD pointer into represented S-relative
bytes, then reads/stores exactly4B and advances saved4B. RCX address scratch
after the read is dead before the full encoded-word load; it is not evaluated.
"""
from copy import deepcopy
import hashlib
import struct

from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard

M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'init_r10_saved_read32_v1'
PROFILE = {
    'root_rva': '0x198a6116', 'instructions': 40, 'native_bytes': 133,
    'signature': '8c21d418267ecfad9a8b484383bcd52df582a481367d90a13fedd92a52cb98d4',
    'locations_sha256': '5a6f649ba9fe13ff4ee55eb1eeb0cef17351cd17178abf06adb8cfe3f169249a',
    'raw_sha256': '34d34cd0e6b47a405639b25edb9b32bf61585cfac86e72cc99cad2de64753e2a',
    'blocks': ['0x198a6116', '0x197d4557', '0x197e4cf3', '0x198d46fa'],
    'edges': [['0x198a614e', '0x197d4557', 'direct_jump'],
              ['0x197d4590', '0x197e4cf3', 'direct_jump'],
              ['0x197e4cf6', '0x198d46fa', 'direct_jump']],
}


def read_dispatch(key, word, target):
    if (type(key) is not int or not 0 <= key <= M64 or
            type(word) is not int or not 0 <= word <= M32 or type(target) is not int):
        raise ValueError('Expected u64 key, encoded u32 and integer target RVA')
    n = ((word ^ (key & M32)) + 1) & M32
    n = ((n >> 1) | (n << 31)) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = (n + 0x392c0d61) & M32
    signed = struct.unpack('<i', struct.pack('<I', n))[0]
    return {'decoded_offset_u32': n, 'signed_offset': signed,
            'next_target_rva': hex(target + signed), 'rolling_key_hex': hex(key ^ n)}


def _profile_guard(graph):
    if (graph.get('truncated') or graph.get('pending_frontier') or
            graph.get('root_rvas') != [PROFILE['root_rva']]):
        return {'supported': False, 'reason': 'init_read_bound_or_root'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    blocks = graph['blocks']
    rows = [r for b in blocks for r in b['instructions']]
    raw = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    if (len(rows) != PROFILE['instructions'] or len(raw) != PROFILE['native_bytes'] or
            hashlib.sha256(text.encode()).hexdigest() != PROFILE['signature'] or
            hashlib.sha256(raw).hexdigest() != PROFILE['raw_sha256'] or
            hashlib.sha256(locations.encode()).hexdigest() != PROFILE['locations_sha256'] or
            [b['rva'] for b in blocks] != PROFILE['blocks']):
        return {'supported': False, 'reason': 'init_read_profile_or_location_mismatch'}
    if ([[e['from'], e['to'], e['kind']] for e in graph.get('edges', [])] != PROFILE['edges'] or
            [b['stop'] for b in blocks] != ['direct_jump'] * 3 + ['indirect_jump_unresolved']):
        return {'supported': False, 'reason': 'init_read_edges_or_terminal_mismatch'}
    for block in blocks:
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'init_read_preferred_va_mismatch'}
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return {'supported': False, 'reason': 'init_read_noncontiguous'}
    return None


def recognize_read(graph, mode):
    if mode != 'r10_forward':
        return {'supported': False, 'reason': 'different_init_read_layout'}
    invalid = _profile_guard(graph)
    if invalid:
        return invalid
    roles = [
        ('address_load', 'mov', 'rcx, qword ptr [r9]'),
        ('indirect_load', 'mov', 'ebp, dword ptr ss:[rcx]'),
        ('address_scratch_xadd', 'xadd', 'rcx, rcx'),
        ('address_scratch_adc', 'adc', 'ecx, r10d'),
        ('saved_advance', 'add', 'r9, 4'), ('result_store', 'mov', 'dword ptr [r9], ebp'),
        ('address_scratch_sal', 'sal', 'ecx, 0x22'),
        ('word_load', 'mov', 'ecx, dword ptr [r10]'), ('word_pointer', 'add', 'r10, 4'),
        ('word_xor', 'xor', 'ecx, r11d'), ('word_inc', 'inc', 'ecx'),
        ('word_ror', 'ror', 'ecx, 1'), ('word_swap', 'bswap', 'ecx'),
        ('word_add', 'add', 'ecx, 0x392c0d61'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rcx, ecx'),
        ('target_add', 'add', 'rdi, rcx'), ('dispatch', 'jmp', 'rdi'),
    ]
    stack = ['key_save', 'key_restore']
    guards = [
        ('r9', None, None, ['saved_advance']), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('r11', None, 'key_save', []),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rcx', 'address_load', 'indirect_load', ['address_load']),
        ('rbp', 'indirect_load', 'result_store', ['indirect_load']),
        ('rcx', 'word_load', 'target_add', ['word_load', 'word_xor', 'word_inc', 'word_ror',
                                         'word_swap', 'word_add', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['address_load', 'indirect_load', 'result_store', 'word_load', 'key_word_update'], stack)
    if not proof['supported']:
        return proof
    points = proof['checkpoints']
    if ((points['indirect_load']['instruction']['bytes'], points['result_store']['instruction']['bytes'],
         points['word_load']['instruction']['bytes']) != ('368b29', '418929', '418b0a') or
            points['indirect_load']['index'] + 1 != points['address_scratch_xadd']['index'] or
            points['address_scratch_sal']['index'] + 1 != points['word_load']['index']):
        return {'supported': False, 'reason': 'init_read_SS_width_or_scratch_span_mismatch'}
    proof.update(
        mode=mode, dispatch_form='jmp_rdi', source_register='r10', saved_cursor_register='r9',
        key_register='r11', target_register='rdi', operand_bytes=0, value_bytes=4,
        indirect_read_bytes=4, saved_advance_bytes=4, saved_adjust_bytes=4, source_advance_bytes=4,
        original_sha256=ORIGINAL_SHA256, profile=deepcopy(PROFILE),
        profile_kind='whole_fixed_native_instruction_and_location_signature',
        source_memory_requirement='The complete saved8B pointer must resolve to a strict saved_stack_base address, with all4 pointed-to read bytes already represented. Otherwise stop; no arbitrary external read or missing-byte zero fill.',
        value_effect='Read8B pointer and exactly4B value before saved+4; store exactly4B at the advanced cursor. EBP zero extension affects a CPU register, not adjacent memory bytes.',
        segment_review={'instruction': points['indirect_load']['instruction'], 'literal_segment_prefix_hex': '36',
                        'segment': 'SS', 'address_register': 'rcx', 'address_bits': 64, 'operand_bits': 32,
                        'REX_W': 0, 'address_size_override_67': False, 'FS_GS_override': False,
                        'assumption': '64-bit long mode, flat SS addressing and normal completion. SS does not introduce an independently modeled base; no host segment state was acquired.'},
        address_scratch_review={'read_completed': points['indirect_load']['instruction'],
                                'instructions': [points[name]['instruction'] for name in (
                                    'address_scratch_xadd', 'address_scratch_adc', 'address_scratch_sal')],
                                'result_evaluated': False, 'full_kill': points['word_load']['instruction'],
                                'basis': 'The sole RCX indirect memory access precedes XADD/ADC/SAL. Their RCX/ECX results and flags have no pointer/value/key/target/control sink; MOV ECX,[R10] defines all64 bits by zero extension before decoding.'},
        flags_effect='No value PUSHFQ/POPFQ or conditional branch. Scratch carry effects do not supply a projected flags snapshot or alter a decoder operation that reads carry.',
        key_effect='PUSH R11/XOR DWORD[RSP]/POP updates only low32 and preserves high32. R11W/R11D scratch between save and restore is discarded.',
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'updated rolling key',
                               'basis': 'Terminal JMP RDI leaves the saved updated key at frame-8, rather than a target pointer.'},
        requires_taken_branch_proof=False,
        repair_profile={'supported': False, 'reason': 'No geometry branch or frame repair in this direct profile.'},
        limits='One original40-row SS DWORD-read profile. Strict S-pointer/read-byte proof and unchanged source/hash closure are required. No arbitrary pointer, CPU scratch result, process read, native execution or gameplay-field identity is inferred.')
    return proof


def read_specs():
    return {RECIPE: {'operation': 'saved_read32', 'operand_bytes': 0, 'value_bytes': 4,
                     'saved_adjust_bytes': 4, 'allows_literal_repair': False, 'decode': read_dispatch}}
