"""Two fixed source/layout handoffs after the frozen Phase34 frontiers.

The graph recognizer is pure: it verifies the exact reviewed instruction,
location and edge records. The caller separately verifies ORIGINAL_SHA256,
the raw-zero DIR64 field and the saved pointer's loaded-image provenance.
Only the frozen pure integer decoders are reused; no native interpreter,
register-renaming inference, process access or DLL execution is introduced.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout
from layout_terminal_model import recognize_terminal, terminal_dispatch
from source_fork_model import switch_dispatch as source_dispatch

M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
IMAGE_BASE = 0x180000000
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'

PROFILES = {
    '0x1979a9f8': {
        'recipe': 'handoff_reverse_to_r10_forward_v1',
        'input_mode': 'reverse', 'mode': 'r10_forward',
        'instructions': 48, 'native_bytes': 178,
        'signature': 'b2c27609b51fe9eadb91e90b74e85946c26ba8a75d9c45a69835ad6af92e43a9',
        'original_bytes_sha256': 'd760019e6e4e1ae69863408442e3aa3b61f4aa403a2a95d859b9ebb3bce2d3fc',
        'locations_sha256': '90969317501e867677d2881e18647495edbdcc5b718aabf2db7bd8c2a092e451',
        'blocks': ['0x1979a9f8', '0x197a7f50', '0x198af587', '0x198a732a',
                   '0x197d424c', '0x1982537f', '0x198906ad', '0x198b2851'],
        'delta_field_rva': '0x198af591', 'delta_field_file_offset': '0x74be991',
        'anchor_rva': '0x198af5a0', 'source_register': 'r10',
        'saved_cursor_register': 'r9', 'input_saved_cursor_register': 'r8',
        'key_register': 'r11', 'target_register': 'rdi',
        'dispatch_form': 'push_rdi_ret', 'native_residual_kind': 'target_pointer',
        'source_direction': 'forward', 'source_read_bias': 0,
        'source_advance_after_read': 4,
        'legacy_recipe': 'rdi_to_r10_source_switch_v1',
    },
    '0x1989245f': {
        'recipe': 'handoff_reverse_to_rdi_reverse_v1',
        'input_mode': 'reverse', 'mode': 'rdi_reverse',
        'instructions': 47, 'native_bytes': 175,
        'signature': 'c38b6a629d662b1825676a09e24e8d2410095fa913d6ee5baf4cb362381660ce',
        'original_bytes_sha256': '89e8641d50473c74e13bed033f58a65f8fba8d1db92d4b9729e808a23b875cf1',
        'locations_sha256': '3dbcb1b254b36c63d74aa7ef569a98e6bd6730d0c54c953a7bb8d9d78f5a70ed',
        'blocks': ['0x1989245f', '0x19890a3b', '0x198dbbe8', '0x197e363b', '0x198cca4f'],
        'delta_field_rva': '0x198dbbf3', 'delta_field_file_offset': '0x74eaff3',
        'anchor_rva': '0x198dbc10', 'source_register': 'rdi',
        'saved_cursor_register': 'r8', 'input_saved_cursor_register': 'r8',
        'key_register': 'r11', 'target_register': 'r9',
        'dispatch_form': 'jmp_r9', 'native_residual_kind': 'updated_key',
        'source_direction': 'reverse', 'source_read_bias': -4,
        'source_advance_after_read': 0,
        'legacy_recipe': 'terminal_reverse_source_switch_v1',
    },
}


def _contract(profile):
    keys = ('recipe', 'input_mode', 'mode', 'source_register',
            'saved_cursor_register', 'input_saved_cursor_register', 'key_register',
            'target_register', 'dispatch_form', 'native_residual_kind', 'anchor_rva',
            'delta_field_rva', 'delta_field_file_offset', 'source_direction',
            'source_read_bias', 'source_advance_after_read')
    return {**{k: profile[k] for k in keys}, 'saved_advance_bytes': 8,
            'dispatch_stack_net_bytes': 0, 'native_residual_offset_from_F': -8,
            'relocation_type': 10, 'relocation_raw_hex': '00' * 8}


def _review_forward(graph, profile):
    roles = [
        ('pointer_load', 'mov', 'rcx, qword ptr [r8]'),
        ('saved_advance', 'add', 'r8, 8'),
        ('source_assign', 'mov', 'r10, rcx'), ('saved_assign', 'mov', 'r9, r8'),
        ('key_assign', 'mov', 'r11, r10'), ('delta_load', 'movabs', 'rax, 0'),
        ('key_normalize', 'sub', 'r11, rax'), ('anchor', 'lea', 'rdi, [rip - 7]'),
        ('word_load', 'mov', 'ebp, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'ebp, r11d'),
        ('word_swap', 'bswap', 'ebp'), ('word_neg', 'neg', 'ebp'),
        ('word_add', 'add', 'ebp, 0x7b12712e'),
        ('word_xor2', 'xor', 'ebp, 0x4ff36434'), ('word_ror', 'ror', 'ebp, 3'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ebp'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rbp, ebp'),
        ('target_add', 'add', 'rdi, rbp'), ('dispatch_push', 'push', 'rdi'),
        ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('rcx', 'pointer_load', 'source_assign', ['pointer_load']),
        ('r8', None, None, ['saved_advance']),
        ('r9', 'saved_assign', None, ['saved_assign']),
        ('r10', 'source_assign', None, ['source_assign', 'word_pointer']),
        ('r11', 'key_assign', 'key_save', ['key_assign', 'key_normalize']),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rax', 'delta_load', 'key_normalize', ['delta_load']),
        ('rdi', 'anchor', None, ['anchor', 'target_add']),
        ('rbp', 'word_load', None, ['word_load', 'word_xor', 'word_swap', 'word_neg',
                                  'word_add', 'word_xor2', 'word_ror', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, profile['mode'], profile['recipe'], roles, guards,
                          ['pointer_load', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        proof['scratch_kills'] = [
            {'family': 'r10', 'last_scratch_rva': '0x1979aa02',
             'full_kill_rva': '0x1979aa05',
             'basis': 'Prefix XCHG R9B,R10B precedes full R10 assignment from the loaded saved pointer.'},
            {'family': 'r9', 'last_scratch_rva': '0x1979aa0d',
             'full_kill_rva': '0x1979aa11',
             'basis': 'All partial prefix writes are replaced by the advanced R8 saved cursor.'},
            {'family': 'rax', 'scratch_rva': '0x198af58a',
             'destination_if_zero_source': 'undefined', 'full_kill_rva': '0x198af58f',
             'basis': 'BSF RAX,RAX is not evaluated; MOVABS RAX,0 fully replaces its destination before SUB R11,RAX.'},
            {'family': 'rbp', 'last_scratch_rva': '0x198af5aa',
             'full_kill_rva': '0x198af5af',
             'basis': 'All BPL/BP/RBP scratch is replaced by MOV EBP,[R10], including zero extension.'},
            {'family': 'r11', 'scratch_rva': '0x19825381',
             'full_kill_rva': '0x19825388',
             'basis': 'AND R11B occurs after PUSH R11; POP R11 reloads the saved key with only its low DWORD XORed.'},
        ]
        proof['decoder_reuse'] = {
            'helper': 'source_fork_model.switch_dispatch',
            'legacy_recipe': profile['legacy_recipe'],
            'basis': 'The 39 exact original rows from 0x198af587 match the frozen old switch tail; the new 9-row prefix is independently profiled and guarded.'}
    return proof


def _review_reverse(graph, profile):
    legacy = recognize_terminal(graph)
    if not legacy['supported']:
        return {'supported': False, 'reason': 'handoff_terminal_legacy_rejected', 'legacy_proof': legacy}
    roles = [
        ('pointer_load', 'mov', 'rax, qword ptr [r8]'),
        ('saved_advance', 'add', 'r8, 8'), ('source_assign', 'mov', 'rdi, rax'),
        ('key_assign', 'mov', 'r11, rdi'), ('delta_load', 'movabs', 'rdx, 0'),
        ('key_normalize', 'sub', 'r11, rdx'), ('anchor', 'lea', 'r9, [rip - 7]'),
        ('word_pointer', 'sub', 'rdi, 4'), ('word_load', 'mov', 'ecx, dword ptr [rdi]'),
        ('word_xor', 'xor', 'ecx, r11d'), ('word_swap', 'bswap', 'ecx'),
        ('word_sub', 'sub', 'ecx, 0x64d001b3'), ('word_ror', 'ror', 'ecx, 1'),
        ('word_not', 'not', 'ecx'), ('word_dec', 'dec', 'ecx'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rcx, ecx'),
        ('target_add', 'add', 'r9, rcx'), ('dispatch', 'jmp', 'r9'),
    ]
    stack = ['key_save', 'key_restore']
    guards = [
        ('rax', 'pointer_load', 'source_assign', ['pointer_load']),
        ('r8', None, None, ['saved_advance']),
        ('rdi', 'source_assign', None, ['source_assign', 'word_pointer']),
        ('r11', 'key_assign', 'key_save', ['key_assign', 'key_normalize']),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rdx', 'delta_load', 'key_normalize', ['delta_load']),
        ('r9', 'anchor', None, ['anchor', 'target_add']),
        ('rcx', 'word_load', None, ['word_load', 'word_xor', 'word_swap', 'word_sub',
                                  'word_ror', 'word_not', 'word_dec', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, profile['mode'], profile['recipe'], roles, guards,
                          ['pointer_load', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        proof['legacy_proof'] = deepcopy(legacy)
        proof['scratch_kills'] = [
            {'family': 'rdi', 'last_scratch_rva': '0x19892473',
             'full_kill_rva': '0x19892476',
             'basis': 'Prefix SBB/CMOV/BSWAP/partial writes are replaced by the full saved pointer in RAX.'},
            {'family': 'rdx', 'last_scratch_rva': '0x198dbbef',
             'full_kill_rva': '0x198dbbf1',
             'basis': 'CWD writes only DX; MOVABS RDX,0 fully replaces it before key normalization.'},
            {'family': 'r9', 'last_scratch_rva': '0x198dbc0d',
             'full_kill_rva': '0x198dbc10',
             'basis': 'Scratch R9 writes precede the full RIP-relative anchor assignment.'},
            {'family': 'rcx', 'last_scratch_rva': '0x198dbc25',
             'full_kill_rva': '0x198dbc28',
             'basis': 'All scratch RCX/CX/CH writes precede MOV ECX,[RDI], including zero extension.'},
            {'family': 'r11', 'last_scratch_rva': '0x197e365e',
             'full_kill_rva': '0x197e3663',
             'basis': 'BTC/BTR/SHRD after PUSH R11 cannot change the saved key; POP R11 restores the low-DWORD-updated word.'},
        ]
        proof['decoder_reuse'] = {'helper': 'layout_terminal_model.terminal_dispatch',
                                  'legacy_recipe': profile['legacy_recipe']}
    return proof


def recognize_switch(graph, input_mode):
    """Recognize only the two complete immutable graphs in reverse input mode."""
    if (graph.get('truncated') or graph.get('pending_frontier') or
            len(graph.get('root_rvas', [])) != 1):
        return {'supported': False, 'reason': 'handoff_switch_bound_or_roots'}
    profile = PROFILES.get(graph['root_rvas'][0])
    if profile is None:
        return {'supported': False, 'reason': 'different_handoff_switch_root'}
    if input_mode != profile['input_mode']:
        return {'supported': False, 'reason': 'handoff_switch_input_mode_mismatch'}
    blocks = graph.get('blocks', [])
    rows = [row for block in blocks for row in block.get('instructions', [])]
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    encoded = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    if (len(rows) != profile['instructions'] or len(encoded) != profile['native_bytes'] or
            [b['rva'] for b in blocks] != profile['blocks'] or
            hashlib.sha256(text.encode()).hexdigest() != profile['signature'] or
            hashlib.sha256(encoded).hexdigest() != profile['original_bytes_sha256'] or
            hashlib.sha256(locations.encode()).hexdigest() != profile['locations_sha256']):
        return {'supported': False, 'reason': 'handoff_switch_profile_or_location_mismatch'}
    if len(graph.get('edges', [])) != len(blocks) - 1:
        return {'supported': False, 'reason': 'handoff_switch_edge_count_mismatch'}
    for block in blocks:
        block_rows = block['instructions']
        if not block_rows or block_rows[0]['rva'] != block['rva']:
            return {'supported': False, 'reason': 'handoff_switch_block_start_mismatch'}
        for left, right in zip(block_rows, block_rows[1:]):
            if int(left['rva'], 16) + len(bytes.fromhex(left['bytes'])) != int(right['rva'], 16):
                return {'supported': False, 'reason': 'handoff_switch_block_not_contiguous'}
            mnemonic = left['mnemonic']
            if mnemonic.startswith(('j', 'loop', 'call')) or mnemonic in ('ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer'}
    terminal = 'return_target_unresolved' if profile['dispatch_form'].endswith('_ret') else 'indirect_jump_unresolved'
    if blocks[-1]['stop'] != terminal:
        return {'supported': False, 'reason': 'handoff_switch_terminal_mismatch'}
    proof = (_review_forward if profile['mode'] == 'r10_forward' else _review_reverse)(graph, profile)
    if not proof['supported']:
        return proof
    proof.update(deepcopy(profile))
    proof.update(_contract(profile))
    proof.update(
        profile_kind='whole_fixed_native_instruction_signature', original_sha256=ORIGINAL_SHA256,
        original_source_hash_verification='Required separately from the caller; graph equality alone does not hash the full DLL.',
        required_source_pointer='One proved saved QWORD equals preferred_pointer + DIR64_load_delta modulo2^64.',
        key_update='XOR only the low32 of the pushed 64bit preferred key; POP preserves its high32.',
        flags_semantics='No PUSHFQ/POPFQ snapshot is produced or consumed. Scratch/final arithmetic flags are outside the projected state.',
        limits='Fixed reviewed instructions, locations and edges only. Requires original whole-DLL hash, raw-zero DIR64, saved-pointer provenance, flat64/no-wrap and normal completion. No native execution or general register-layout inference.')
    return proof


def switch_dispatch(recipe, preferred, word):
    """Decode one original DWORD after the caller proves the fixed handoff."""
    if type(preferred) is not int or not 0 <= preferred <= M64 or type(word) is not int or not 0 <= word <= M32:
        raise ValueError('Expected a preferred u64 pointer and one u32 source word')
    profile = next((p for p in PROFILES.values() if p['recipe'] == recipe), None)
    if profile is None:
        raise ValueError('Unknown reviewed handoff switch')
    decoded = (source_dispatch(profile['legacy_recipe'], preferred, word)
               if profile['mode'] == 'r10_forward' else terminal_dispatch(preferred, word))
    source = (preferred + profile['source_read_bias']) & M64
    cursor = (source + profile['source_advance_after_read']) & M64
    return {**_contract(profile), **decoded,
            'source_read_preferred_va_hex': hex(source),
            'source_cursor_preferred_va_hex': hex(cursor),
            'source_cursor_rva': hex(cursor - IMAGE_BASE)}
