"""Two fixed source handoffs after the frozen Phase33 loader frontiers.

Only graph recognition and bounded integer formulas are implemented here.
The caller must prove the saved pointer, its loaded-image provenance and the
raw-zero DIR64 field before reading one original file DWORD. No native code,
arbitrary register evaluator, process read or process write is performed.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout

M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
IMAGE_BASE = 0x180000000
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'

PROFILES = {
    '0x197eab94': {
        'recipe': 'resume_reverse_source_v1', 'input_mode': 'reverse',
        'mode': 'reverse', 'instructions': 42, 'native_bytes': 146,
        'signature': '969717f369e41278606d64c8548e13c60c5b4dd43873e61c9e45e723775c2fa1',
        'original_bytes_sha256': 'e53fe7aa523045530c7ffee9f6e65e6a01b8e9b1f9a30f4603bd80b2873ed79f',
        'locations_sha256': '79569b5cc4283534344a5a7d7a7e5d37553eed0bd99cc5e336314368adfe994d',
        'blocks': ['0x197eab94', '0x197d6017', '0x1982086e', '0x197f6056'],
        'delta_field_rva': '0x197d6024', 'delta_field_file_offset': '0x73e5424',
        'anchor_rva': '0x197d6033', 'source_register': 'r11',
        'saved_cursor_register': 'r8', 'key_register': 'rdi',
        'target_register': 'rbx', 'dispatch_form': 'push_rbx_ret',
        'input_saved_cursor_register': 'r8', 'native_residual_kind': 'target_pointer',
    },
    '0x197f732b': {
        'recipe': 'resume_rdi_to_r10_reverse_v1', 'input_mode': 'rdi_reverse',
        'mode': 'r10_reverse', 'instructions': 38, 'native_bytes': 132,
        'signature': '983464d2f435ad3161851132ea439b56113b34c14c93980d99c50297868f520e',
        'original_bytes_sha256': 'aceecf4c8d7c11d813863007077cbd826c0c3b29fa4ce7ed73b729d9995f5b22',
        'locations_sha256': '2f4d68412c45b2639ada9547b94930b0f2a250a631c2f0c0f84c3572dcaf673e',
        'blocks': ['0x197f732b', '0x197c557d', '0x19842b89', '0x197c7c5b'],
        'delta_field_rva': '0x197c5582', 'delta_field_file_offset': '0x73d4982',
        'anchor_rva': '0x197c5591', 'source_register': 'r10',
        'saved_cursor_register': 'r9', 'key_register': 'rdi',
        'target_register': 'rsi', 'dispatch_form': 'jmp_rsi',
        'input_saved_cursor_register': 'r8', 'native_residual_kind': 'updated_key',
    },
}


def _contract(profile):
    """Source coordinates are relative to the newly loaded preferred pointer."""
    keys = ('recipe', 'input_mode', 'mode', 'source_register',
            'saved_cursor_register', 'input_saved_cursor_register', 'key_register',
            'target_register', 'dispatch_form', 'native_residual_kind', 'anchor_rva',
            'delta_field_rva', 'delta_field_file_offset')
    return {**{k: profile[k] for k in keys},
            'source_direction': 'reverse', 'source_read_bias': -4,
            'source_advance_after_read': 0, 'saved_advance_bytes': 8,
            'dispatch_stack_net_bytes': 0, 'native_residual_offset_from_F': -8,
            'relocation_type': 10, 'relocation_raw_hex': '00' * 8}


def _review_reverse(graph, profile):
    roles = [
        ('pointer_load', 'mov', 'r10, qword ptr [r8]'),
        ('saved_advance', 'add', 'r8, 8'), ('source_assign', 'mov', 'r11, r10'),
        ('key_assign', 'mov', 'rdi, r11'), ('delta_load', 'movabs', 'rcx, 0'),
        ('key_normalize', 'sub', 'rdi, rcx'), ('anchor', 'lea', 'rbx, [rip - 7]'),
        ('word_pointer', 'sub', 'r11, 4'), ('word_load', 'mov', 'ebp, dword ptr [r11]'),
        ('word_xor', 'xor', 'ebp, edi'), ('word_rol', 'rol', 'ebp, 2'),
        ('word_add', 'add', 'ebp, 0x1fed2e37'), ('word_swap', 'bswap', 'ebp'),
        ('word_xor2', 'xor', 'ebp, 0x545d6720'), ('key_save', 'push', 'rdi'),
        ('key_word_update', 'xor', 'dword ptr [rsp], ebp'), ('key_restore', 'pop', 'rdi'),
        ('word_sign', 'movsxd', 'rbp, ebp'), ('target_add', 'add', 'rbx, rbp'),
        ('dispatch_push', 'push', 'rbx'), ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r8', None, None, ['saved_advance']), ('r10', None, None, ['pointer_load']),
        ('r11', None, None, ['source_assign', 'word_pointer']),
        ('rdi', 'key_assign', 'key_save', ['key_assign', 'key_normalize']),
        ('rdi', 'key_restore', None, ['key_restore']),
        ('rcx', 'delta_load', 'key_normalize', ['delta_load']),
        ('rbx', None, None, ['anchor', 'target_add']),
        ('rbp', 'word_load', None, ['word_load', 'word_xor', 'word_rol', 'word_add',
                                  'word_swap', 'word_xor2', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, 'reverse', profile['recipe'], roles, guards,
                          ['pointer_load', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        proof['scratch_kills'] = [
            {'family': 'rbp', 'last_scratch_rva': '0x197d604e',
             'full_kill_rva': '0x197d6051',
             'basis': 'All BPL/BP scratch precedes MOV EBP,[R11], which also clears high32.'},
            {'family': 'rdi', 'scratch_rva': '0x1982088d', 'full_kill_rva': '0x19820895',
             'basis': 'CMOVNO DI lies after PUSH RDI; POP RDI reloads the saved key with only its low DWORD XORed.'},
        ]
    return proof


def _review_r10_reverse(graph, profile):
    roles = [
        ('pointer_load', 'mov', 'rcx, qword ptr [r8]'), ('saved_advance', 'add', 'r8, 8'),
        ('source_assign', 'mov', 'r10, rcx'), ('saved_assign', 'mov', 'r9, r8'),
        ('key_assign', 'mov', 'rdi, r10'), ('delta_load', 'movabs', 'r11, 0'),
        ('key_normalize', 'sub', 'rdi, r11'), ('anchor', 'lea', 'rsi, [rip - 7]'),
        ('word_pointer', 'sub', 'r10, 4'), ('word_load', 'mov', 'ebx, dword ptr [r10]'),
        ('word_xor', 'xor', 'ebx, edi'), ('word_add', 'add', 'ebx, 0x2bfd132e'),
        ('word_neg1', 'neg', 'ebx'), ('word_not', 'not', 'ebx'), ('word_neg2', 'neg', 'ebx'),
        ('key_save', 'push', 'rdi'), ('key_word_update', 'xor', 'dword ptr [rsp], ebx'),
        ('key_restore', 'pop', 'rdi'), ('word_sign', 'movsxd', 'rbx, ebx'),
        ('target_add', 'add', 'rsi, rbx'), ('dispatch', 'jmp', 'rsi'),
    ]
    stack = ['key_save', 'key_restore']
    guards = [
        ('rcx', 'pointer_load', 'source_assign', ['pointer_load']),
        ('r8', None, None, ['saved_advance']), ('r9', 'saved_assign', None, ['saved_assign']),
        ('r10', 'source_assign', None, ['source_assign', 'word_pointer']),
        ('rdi', 'key_assign', 'key_save', ['key_assign', 'key_normalize']),
        ('rdi', 'key_restore', None, ['key_restore']),
        ('r11', 'delta_load', 'key_normalize', ['delta_load']),
        ('rsi', 'anchor', None, ['anchor', 'target_add']),
        ('rbx', 'word_load', None, ['word_load', 'word_xor', 'word_add', 'word_neg1',
                                  'word_not', 'word_neg2', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, 'r10_reverse', profile['recipe'], roles, guards,
                          ['pointer_load', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        proof['scratch_kills'] = [
            {'family': 'r10', 'last_scratch_rva': '0x197f7335', 'full_kill_rva': '0x197f7343',
             'basis': 'Prefix XCHG/MOVSX results are replaced by the full saved pointer from RCX.'},
            {'family': 'r9', 'last_scratch_rva': '0x197f734d', 'full_kill_rva': '0x197f7352',
             'basis': 'Prefix partial and conditional writes are replaced by the advanced R8 saved cursor.'},
            {'family': 'rsi', 'last_scratch_rva': '0x197c558a', 'full_kill_rva': '0x197c5591',
             'basis': 'ADC SIL uses unknown incoming CF, but LEA RSI fully replaces the scratch value.'},
            {'family': 'rbx', 'last_scratch_rva': '0x197c55a2', 'full_kill_rva': '0x197c55a5',
             'basis': 'BH scratch is killed by MOV EBX,[R10], which also clears high32.'},
        ]
    return proof


def recognize_switch(graph):
    """Recognize exactly the two reviewed complete graphs, including locations."""
    if graph.get('truncated') or graph.get('pending_frontier') or len(graph.get('root_rvas', [])) != 1:
        return {'supported': False, 'reason': 'resume_switch_bound_or_roots'}
    profile = PROFILES.get(graph['root_rvas'][0])
    if profile is None:
        return {'supported': False, 'reason': 'different_resume_switch_root'}
    blocks = graph.get('blocks', [])
    rows = [r for b in blocks for r in b['instructions']]
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    if (len(rows) != profile['instructions'] or [b['rva'] for b in blocks] != profile['blocks'] or
            hashlib.sha256(text.encode()).hexdigest() != profile['signature'] or
            hashlib.sha256(locations.encode()).hexdigest() != profile['locations_sha256']):
        return {'supported': False, 'reason': 'resume_switch_profile_or_location_mismatch'}
    if len(graph.get('edges', [])) != len(blocks) - 1:
        return {'supported': False, 'reason': 'resume_switch_edge_count_mismatch'}
    for block in blocks:
        if block['instructions'][0]['rva'] != block['rva']:
            return {'supported': False, 'reason': 'resume_switch_block_start_mismatch'}
        for left, right in zip(block['instructions'], block['instructions'][1:]):
            if int(left['rva'], 16) + len(bytes.fromhex(left['bytes'])) != int(right['rva'], 16):
                return {'supported': False, 'reason': 'resume_switch_block_not_contiguous'}
            if left['mnemonic'] in ('jmp', 'ret', 'call') or left['mnemonic'].startswith('j'):
                return {'supported': False, 'reason': 'internal_block_control_transfer'}
    terminal = 'return_target_unresolved' if profile['dispatch_form'].endswith('_ret') else 'indirect_jump_unresolved'
    if blocks[-1]['stop'] != terminal:
        return {'supported': False, 'reason': 'resume_switch_terminal_mismatch'}
    proof = (_review_reverse if profile['mode'] == 'reverse' else _review_r10_reverse)(graph, profile)
    if not proof['supported']:
        return proof
    proof.update(deepcopy(profile))
    proof.update(_contract(profile))
    proof.update(
        profile_kind='whole_fixed_native_instruction_signature', original_sha256=ORIGINAL_SHA256,
        required_source_pointer='One proved saved QWORD equals preferred_pointer + DIR64_load_delta modulo2^64.',
        key_update='XOR only the low32 of the pushed 64bit preferred key; POP preserves its high32.',
        flags_semantics='No PUSHFQ/POPFQ image is produced or consumed. Scratch flags and final ADD flags remain outside the projected state.',
        limits='Fixed original instructions and edges only. Requires separately verified raw-zero DIR64, saved-pointer provenance, flat64/no-wrap and normal completion. No native execution or general register-layout inference.')
    return proof


def switch_dispatch(recipe, preferred, word):
    """Independent formulas for one proved pointer and one original DWORD.

    No previous saved offset or runtime relocation delta is supplied, so the
    returned saved update is +8 and source coordinates use the preferred image.
    The caller applies that delta to its saved coordinate and carries frame F.
    """
    if type(preferred) is not int or not 0 <= preferred <= M64 or type(word) is not int or not 0 <= word <= M32:
        raise ValueError('Expected a preferred u64 pointer and one u32 source word')
    profile = next((p for p in PROFILES.values() if p['recipe'] == recipe), None)
    if profile is None:
        raise ValueError('Unknown reviewed resume switch')
    n = word ^ (preferred & M32)
    if recipe == 'resume_reverse_source_v1':
        n = ((n << 2) | (n >> 30)) & M32
        n = (n + 0x1fed2e37) & M32
        n = int.from_bytes(n.to_bytes(4, 'little'), 'big') ^ 0x545d6720
    else:
        n = (n + 0x2bfd132e) & M32
        n = (-n) & M32
        n = (~n) & M32
        n = (-n) & M32
    signed = n if n < 1 << 31 else n - (1 << 32)
    source = (preferred - 4) & M64
    return {**_contract(profile), 'normalized_key_hex': hex(preferred),
            'decoded_offset_u32': n, 'signed_offset': signed,
            'next_target_rva': hex(int(profile['anchor_rva'], 16) + signed),
            'rolling_key_hex': hex(preferred ^ n),
            'source_read_preferred_va_hex': hex(source),
            'source_cursor_preferred_va_hex': hex(source),
            'source_cursor_rva': hex(source - IMAGE_BASE)}
