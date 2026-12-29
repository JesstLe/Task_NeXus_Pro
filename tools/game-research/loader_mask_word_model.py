"""Reverse WORD constant, byte-count SHR, and exact key-saving frame repair.

The reviewed roots are RVAs 0x197edae2 and 0x198830f0 in the frozen image.
Only fixed named value/decoder effects and a literal repair profile are
recognized. No native execution or arbitrary instruction evaluation is used.
"""
import hashlib

from conditional_follow_model import select_follow_path
from layout_transport_model import review_layout

M16 = (1 << 16) - 1
M32 = (1 << 32) - 1
REPAIR_SIGNATURE = 'bbe94bbd25cc6e97cde628a5df61c68f7cc1e61a9dec5ccc11214ed8cbebef28'

REVERSE_WORD = [
    ('value_pointer', 'sub', 'r11, 2'),
    ('value_load', 'movzx', 'esi, word ptr [r11]'),
    ('value_xor', 'xor', 'si, di'),
    ('value_add1', 'add', 'si, 0x29aa'),
    ('value_not', 'not', 'si'),
    ('value_add2', 'add', 'si, 0x111c'),
    ('value_ror', 'ror', 'si, 1'),
    ('key_half_update', 'xor', 'di, si'),
    ('stack_allocate', 'sub', 'r8, 2'),
    ('stack_store', 'mov', 'word ptr [r8], si'),
    ('word_pointer', 'sub', 'r11, 4'),
    ('word_load', 'mov', 'r10d, dword ptr [r11]'),
    ('word_xor', 'xor', 'r10d, edi'),
    ('word_sub', 'sub', 'r10d, 0x451500fc'),
    ('word_rol', 'rol', 'r10d, 2'),
    ('word_neg', 'neg', 'r10d'),
    ('word_inc', 'inc', 'r10d'),
    ('word_xor2', 'xor', 'r10d, 0x3c0a0aa9'),
    ('word_dec', 'dec', 'r10d'),
    ('key_save', 'push', 'rdi'),
    ('key_word_update', 'xor', 'dword ptr [rsp], r10d'),
    ('key_restore', 'pop', 'rdi'),
    ('word_sign', 'movsxd', 'r10, r10d'),
    ('target_add', 'add', 'rbx, r10'),
]


def reverse_word_dispatch(key, operand, word, target):
    """WORD uses key low16; the subsequent DWORD uses the updated low32."""
    value = ((operand & M16) ^ (key & M16)) & M16
    value = (value + 0x29aa) & M16
    value = (~value) & M16
    value = (value + 0x111c) & M16
    value = ((value >> 1) | (value << 15)) & M16
    intermediate = key ^ value
    decoded = (((word & M32) ^ (intermediate & M32)) - 0x451500fc) & M32
    decoded = ((decoded << 2) | (decoded >> 30)) & M32
    decoded = (-decoded) & M32
    decoded = (decoded + 1) & M32
    decoded ^= 0x3c0a0aa9
    decoded = (decoded - 1) & M32
    signed = decoded if decoded < (1 << 31) else decoded - (1 << 32)
    return {
        'decoded_value_u16': value,
        'key_after_operand_hex': hex(intermediate),
        'decoded_offset_u32': decoded,
        'signed_offset': signed,
        'next_target_rva': hex(target + signed),
        'rolling_key_hex': hex(intermediate ^ decoded),
    }


def review_reverse_key_repair(graph, selected):
    """Review the literal 34 instructions, including the shared PUSH/RET tail.

Unlike the RDI-source layout's older repair, this path saves the rolling key
in RDI. The encoded source cursor R11 is retained without a saved stack slot.
"""
    if len(selected['branches']) != 1:
        return {'supported': False, 'reason': 'reverse_key_repair_branch_count'}
    blocks = {block['rva']: block for block in graph['blocks']}
    current = selected['branches'][0]['unselected']
    rows, path, seen = [], [], set()
    while current not in seen:
        seen.add(current)
        block = blocks.get(current)
        if not block or not block['instructions']:
            return {'supported': False, 'reason': 'missing_reverse_key_repair_block'}
        path.append(current)
        rows.extend(block['instructions'])
        last = block['instructions'][-1]
        if (last['mnemonic'], last['operands']) == ('ret', ''):
            if block['stop'] != 'return_target_unresolved':
                return {'supported': False, 'reason': 'reverse_key_repair_terminal_boundary'}
            break
        edges = [edge for edge in graph['edges'] if edge['from'] == last['rva']]
        if (block['stop'] != 'direct_jump' or last['mnemonic'] != 'jmp'
                or not last['operands'].startswith('0x') or len(edges) != 1
                or edges[0]['to'] != last['operands'] or edges[0]['kind'] != 'direct_jump'):
            return {'supported': False, 'reason': 'reverse_key_repair_not_direct_chain'}
        current = last['operands']
    else:
        return {'supported': False, 'reason': 'reverse_key_repair_cycle'}
    text = '\n'.join('|'.join((row['rva'], row['bytes'], row['mnemonic'], row['operands']))
                     for row in rows)
    if len(rows) != 34 or hashlib.sha256(text.encode()).hexdigest() != REPAIR_SIGNATURE:
        return {'supported': False, 'reason': 'reverse_key_repair_profile_mismatch'}
    return {
        'supported': True,
        'kind': 'literal_reverse_key_frame_repair_v1',
        'instructions': 34,
        'signature': REPAIR_SIGNATURE,
        'block_rvas': path,
        'copy_bytes': 256,
        'source_frame_register': 'rbp',
        'destination_register': 'rdx',
        'restored_key_register': 'rdi',
        'retained_source_register': 'r11',
        'retained_saved_cursor_register': 'r8',
        'retained_target_register': 'rbx',
        'saved_role': 'rolling_key',
        'flags_arithmetic_instruction_rva': '0x197e25a0',
        'flags_operation': 'sub64_aligned_destination_minus_256',
        'key_save_instruction_rva': '0x197e25af',
        'flags_save_instruction_rva': '0x197e25b4',
        'copy_instruction_rva': '0x197dcf38',
        'flags_restore_instruction_rva': '0x197dcf47',
        'key_restore_instruction_rva': '0x197dcf48',
        'dispatch_push_instruction_rva': '0x1982212b',
        'dispatch_ret_instruction_rva': '0x1982212c',
        'dispatch_form': 'push_rbx_ret',
        'destination_formula': 'align_down(saved_after_adjustment - 128, 16) - 256',
        'old_frame_residual': 'updated rolling key at old frame-8; no old-frame target PUSH on the false arm',
        'new_frame_residual': 'key at new frame-8 and SUB flags at new frame-16 before copying; final PUSH RBX/RET replaces new frame-8 with target VA',
        'limits': 'Only this original-address/byte profile under normal completion and flat64/no-wrap conditions; not a general REP or native interpreter.',
    }


def _recognize_reverse_word(graph, mode):
    if mode != 'reverse':
        return {'supported': False, 'reason': 'different_reverse_word_layout'}
    for block in graph.get('blocks', []):
        for row in block.get('instructions', [])[:-1]:
            mnemonic = row.get('mnemonic', '')
            if mnemonic.startswith(('j', 'loop')) or mnemonic in (
                    'ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer',
                        'rva': row.get('rva')}
    selected, reason = select_follow_path(graph, 'rbx', 1)
    if reason:
        return {'supported': False, 'reason': reason}
    roles = REVERSE_WORD + [
        ('frame_limit', 'lea', 'r9, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'r8, r9'),
        ('guard_ja', 'ja', selected['branches'][0]['taken']),
        ('dispatch_push', 'push', 'rbx'),
        ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r8', None, None, ['stack_allocate']),
        ('r11', None, None, ['value_pointer', 'word_pointer']),
        ('rbx', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('rdi', None, 'key_save', ['key_half_update']),
        ('rdi', 'key_restore', None, ['key_restore']),
        ('rsi', 'value_load', 'stack_store',
         [label for label, _, _ in roles
          if label.startswith('value_') and label != 'value_pointer']),
        ('r10', 'word_load', 'target_add',
         [label for label, _, _ in roles
          if label.startswith('word_') and label != 'word_pointer']),
        ('r9', 'frame_limit', 'stack_compare', ['frame_limit']),
    ]
    proof = review_layout(
        graph, mode, 'reverse_constant_word_v1', roles, guards,
        ['value_load', 'stack_store', 'word_load', 'key_word_update'], stack, selected)
    if not proof['supported']:
        return proof
    repair = review_reverse_key_repair(graph, selected)
    if not repair['supported']:
        return {'supported': False, 'reason': 'reverse_word_literal_repair_not_reviewed',
                'repair_review': repair}
    proof.update(
        dispatch_form='push_rbx_ret', operand_bytes=2, value_bytes=2,
        saved_adjust_bytes=-2, repair_profile=repair,
        value_effect='Read exactly WORD at old source-2; push exactly WORD at old saved-2; neighbouring bytes remain untouched.',
        key_effect='DI XOR SI changes key low16 only; later stack DWORD XOR changes low32 only. Higher key bits survive.',
        flags_effect='No flags from the WORD calculation are saved. JA uses the reviewed CMP; false-arm saved flags follow the literal SUB/repair contract.',
    )
    return proof


REVERSE_SHIFT = [
    ('value_load', 'mov', 'rsi, qword ptr [r8]'),
    ('count_load', 'mov', 'cl, byte ptr [r8 + 8]'),
    ('stack_allocate', 'sub', 'r8, 6'),
    ('value_shift', 'shr', 'rsi, cl'),
    ('result_store', 'mov', 'qword ptr [r8 + 8], rsi'),
    ('flags_save', 'pushfq', ''),
    ('flags_store', 'pop', 'qword ptr [r8]'),
    ('word_pointer', 'sub', 'r11, 4'),
    ('word_load', 'mov', 'r10d, dword ptr [r11]'),
    ('word_xor', 'xor', 'r10d, edi'),
    ('word_ror', 'ror', 'r10d, 2'),
    ('word_add', 'add', 'r10d, 0x52e9024b'),
    ('word_not', 'not', 'r10d'),
    ('word_inc', 'inc', 'r10d'),
    ('key_save', 'push', 'rdi'),
    ('key_word_update', 'xor', 'dword ptr [rsp], r10d'),
    ('key_restore', 'pop', 'rdi'),
    ('word_sign', 'movsxd', 'r10, r10d'),
    ('target_add', 'add', 'rbx, r10'),
]


def reverse_shift_dispatch(key, word, target):
    """Decode one source DWORD; the shift count is saved data, not a source operand."""
    decoded = ((word & M32) ^ (key & M32)) & M32
    decoded = ((decoded >> 2) | (decoded << 30)) & M32
    decoded = (decoded + 0x52e9024b) & M32
    decoded = (~decoded) & M32
    decoded = (decoded + 1) & M32
    signed = decoded if decoded < (1 << 31) else decoded - (1 << 32)
    return {
        'decoded_offset_u32': decoded,
        'signed_offset': signed,
        'next_target_rva': hex(target + signed),
        'rolling_key_hex': hex(key ^ decoded),
    }


def _review_shift_scratch(selected, proof):
    """Keep the literal 16-bit BSWAP undefined and prove its sink is overwritten."""
    rows = [row for block in selected['blocks'] for row in block['instructions']]
    undefined = [(index, row) for index, row in enumerate(rows)
                 if row['mnemonic'] == 'bswap' and row['operands'] in
                 ('ax', 'bx', 'cx', 'dx', 'si', 'di', 'bp', 'sp',
                  'r8w', 'r9w', 'r10w', 'r11w', 'r12w', 'r13w', 'r14w', 'r15w')]
    if len(undefined) != 1:
        return {'supported': False, 'reason': 'different_shift_undefined_scratch_count'}
    index, row = undefined[0]
    points = proof['checkpoints']
    expected = [
        ('66410fca', 'bswap', 'r10w'),
        ('41d2ea', 'shr', 'r10b, cl'),
        ('4981e806000000', 'sub', 'r8, 6'),
        ('48d3ee', 'shr', 'rsi, cl'),
        ('4c63d6', 'movsxd', 'r10, esi'),
    ]
    actual = [(r['bytes'], r['mnemonic'], r['operands']) for r in rows[index:index + 5]]
    if (actual != expected or not points['count_load']['index'] < index
            or points['stack_allocate']['index'] != index + 2
            or points['value_shift']['index'] != index + 3
            or not index + 4 < points['word_load']['index']):
        return {'supported': False, 'reason': 'unreviewed_shift_undefined_bswap_destination'}
    return {
        'supported': True,
        'records': [{
            'instruction': row,
            'written_register': 'r10w',
            'destination_result': 'undefined',
            'flags_affected': 'None per Intel BSWAP reference',
            'partial_scratch_use': rows[index + 1],
            'independent_stack_adjustment': rows[index + 2],
            'independent_value_shift': rows[index + 3],
            'full_r10_kill': rows[index + 4],
            'final_decoder_r10d_load': points['word_load']['instruction'],
            'data_count_address_key_sinks_guarded': True,
            'limits': 'No concrete BSWAP result or native reachability is inferred. Scratch flags are replaced before the value flags are saved; zero effective value-shift counts remain unsupported.',
        }],
    }


def _recognize_reverse_shift(graph, mode):
    if mode != 'reverse':
        return {'supported': False, 'reason': 'different_reverse_shift_layout'}
    selected, reason = select_follow_path(graph, 'rbx', 1)
    if reason:
        return {'supported': False, 'reason': reason}
    roles = REVERSE_SHIFT + [
        ('frame_limit', 'lea', 'r9, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'r8, r9'),
        ('guard_ja', 'ja', selected['branches'][0]['taken']),
        ('dispatch_push', 'push', 'rbx'),
        ('dispatch', 'ret', ''),
    ]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore',
             'dispatch_push', 'dispatch']
    guards = [
        ('r8', None, None, ['stack_allocate']),
        ('r11', None, None, ['word_pointer']),
        ('rbx', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('rdi', None, 'key_save', []),
        ('rdi', 'key_restore', None, ['key_restore']),
        ('rsi', 'value_load', 'result_store', ['value_load', 'value_shift']),
        ('rcx', 'count_load', 'value_shift', ['count_load']),
        ('r10', 'word_load', 'target_add',
         [label for label, _, _ in roles
          if label.startswith('word_') and label != 'word_pointer']),
        ('r9', 'frame_limit', 'stack_compare', ['frame_limit']),
    ]
    proof = review_layout(
        graph, mode, 'reverse_shr64_bytecount_v1', roles, guards,
        ['value_load', 'count_load', 'result_store', 'flags_store',
         'word_load', 'key_word_update'], stack, selected,
        flags_pairs=[('value_shift', 'flags_save')])
    if not proof['supported']:
        return proof
    scratch = _review_shift_scratch(selected, proof)
    if not scratch['supported']:
        return scratch
    repair = review_reverse_key_repair(graph, selected)
    if not repair['supported']:
        return {'supported': False, 'reason': 'reverse_shift_literal_repair_not_reviewed',
                'repair_review': repair}
    proof.update(
        dispatch_form='push_rbx_ret', operand_bytes=0, value_bytes=8,
        saved_adjust_bytes=-6, repair_profile=repair,
        undefined_scratch_results=scratch['records'],
        value_effect='Load QWORD at old saved and BYTE at old saved+8; saved-=6; store shifted QWORD at new saved+8 and saved RFLAGS at new saved.',
        count_effect='SHR64 masks CL to six bits. The byte is a bit count, not a duration. Zero effective counts remain an engine frontier.',
        key_effect='The decoded DWORD updates key low32 through its saved QWORD; high32 survives. The saved byte count does not update the key.',
        flags_effect='No flag writes intervene between SHR RSI,CL and PUSHFQ. AF and count-dependent OF remain undefined; JA later uses its separate reviewed CMP.',
    )
    return proof


def recognize_word(graph, mode):
    for block in graph.get('blocks', []):
        for row in block.get('instructions', [])[:-1]:
            mnemonic = row.get('mnemonic', '')
            if mnemonic.startswith(('j', 'loop')) or mnemonic in (
                    'ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer',
                        'rva': row.get('rva')}
    attempts = {'word': _recognize_reverse_word(graph, mode),
                'shift': _recognize_reverse_shift(graph, mode)}
    accepted = [proof for proof in attempts.values() if proof['supported']]
    return accepted[0] if len(accepted) == 1 else {
        'supported': False,
        'reason': 'ambiguous_reverse_word_rule' if accepted else 'no_reviewed_reverse_word_rule',
        'attempts': attempts,
    }


def word_specs():
    return {
        'reverse_constant_word_v1': {
            'operation': 'constant', 'operand_bytes': 2, 'value_bytes': 2,
            'allows_literal_repair': True, 'decode': reverse_word_dispatch,
        },
        'reverse_shr64_bytecount_v1': {
            'operation': 'shr64_bytecount', 'operand_bytes': 0, 'value_bytes': 8,
            'saved_adjust_bytes': -6, 'allows_literal_repair': True,
            'decode': reverse_shift_dispatch,
        },
    }
