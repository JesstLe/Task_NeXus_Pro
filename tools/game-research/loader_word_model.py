"""Reviewed RDI WORD constant and its following byte-count SHR consumer.

Only named 16-bit/64-bit values and 32-bit relative decoders are projected. The
JA-false path must match the already reviewed 29-instruction source-cursor
repair. No native execution, process memory access, or generic interpreter.
"""
from conditional_follow_model import select_follow_path
from layout_transport_model import review_layout
from mixed_width_model import review_reset_repair

M16 = (1 << 16) - 1
M32 = (1 << 32) - 1

RDI_WORD = [
    ('value_pointer', 'sub', 'rdi, 2'),
    ('value_load', 'movzx', 'edx, word ptr [rdi]'),
    ('value_xor', 'xor', 'dx, r11w'),
    ('value_xor2', 'xor', 'dx, 0x7122'),
    ('value_ror', 'ror', 'dx, 1'),
    ('value_dec', 'dec', 'dx'),
    ('value_neg', 'neg', 'dx'),
    ('value_not', 'not', 'dx'),
    ('value_add', 'add', 'dx, 0x3e1b'),
    ('key_half_update', 'xor', 'r11w, dx'),
    ('stack_allocate', 'sub', 'r8, 2'),
    ('stack_store', 'mov', 'word ptr [r8], dx'),
    ('word_pointer', 'sub', 'rdi, 4'),
    ('word_load', 'mov', 'edx, dword ptr [rdi]'),
    ('word_xor', 'xor', 'edx, r11d'),
    ('word_dec', 'dec', 'edx'),
    ('word_swap', 'bswap', 'edx'),
    ('word_inc', 'inc', 'edx'),
    ('word_not', 'not', 'edx'),
    ('key_save', 'push', 'r11'),
    ('key_word_update', 'xor', 'dword ptr [rsp], edx'),
    ('key_restore', 'pop', 'r11'),
    ('word_sign', 'movsxd', 'rdx, edx'),
    ('target_add', 'add', 'r9, rdx'),
]


def rdi_word_dispatch(key, operand, word, target):
    """Decode WORD value, update only low16 key, then decode DWORD delta."""
    value = ((operand & M16) ^ (key & M16) ^ 0x7122) & M16
    value = ((value >> 1) | (value << 15)) & M16
    value = (value - 1) & M16
    value = (-value) & M16
    value = (~value) & M16
    value = (value + 0x3e1b) & M16
    intermediate = key ^ value
    decoded = ((word & M32) ^ (intermediate & M32)) & M32
    decoded = (decoded - 1) & M32
    decoded = int.from_bytes(decoded.to_bytes(4, 'little'), 'big')
    decoded = (decoded + 1) & M32
    decoded = (~decoded) & M32
    signed = decoded if decoded < (1 << 31) else decoded - (1 << 32)
    return {
        'decoded_value_u16': value,
        'key_after_operand_hex': hex(intermediate),
        'decoded_offset_u32': decoded,
        'signed_offset': signed,
        'next_target_rva': hex(target + signed),
        'rolling_key_hex': hex(intermediate ^ decoded),
    }


def _recognize_rdi_word(graph, mode):
    """Review one RDI WORD push, exact JA edge, and literal repair arm."""
    if mode != 'rdi_reverse':
        return {'supported': False, 'reason': 'different_word_register_layout'}
    # A native block ends at its first transfer; do not accept synthetic graphs
    # hiding an earlier jump/return before the displayed block terminator.
    for block in graph.get('blocks', []):
        for row in block.get('instructions', [])[:-1]:
            mnemonic = row.get('mnemonic', '')
            if mnemonic.startswith(('j', 'loop')) or mnemonic in (
                    'ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer',
                        'rva': row.get('rva')}
    selected, reason = select_follow_path(graph, 'r9', 1)
    if reason:
        return {'supported': False, 'reason': reason}
    roles = RDI_WORD + [
        ('frame_limit', 'lea', 'rbx, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'r8, rbx'),
        ('guard_ja', 'ja', selected['branches'][0]['taken']),
        ('dispatch', 'jmp', 'r9'),
    ]
    stack = ['key_save', 'key_restore']
    guards = [
        ('r8', None, None, ['stack_allocate']),
        ('rdi', None, None, ['value_pointer', 'word_pointer']),
        ('r9', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('r11', None, 'key_save', ['key_half_update']),
        ('r11', 'key_restore', None, ['key_restore']),
        # DX may be scratch after the WORD store. The DWORD source load then
        # redefines EDX; only these two independent live intervals are guarded.
        ('rdx', 'value_load', 'stack_store',
         [label for label, _, _ in roles
          if label.startswith('value_') and label != 'value_pointer']),
        ('rdx', 'word_load', 'target_add',
         [label for label, _, _ in roles
          if label.startswith('word_') and label != 'word_pointer']),
        ('rbx', 'frame_limit', 'stack_compare', ['frame_limit']),
    ]
    proof = review_layout(
        graph, mode, 'rdi_constant_word_v1', roles, guards,
        ['value_load', 'stack_store', 'word_load', 'key_word_update'],
        stack, selected)
    if not proof['supported']:
        return proof
    repair = review_reset_repair(graph, selected)
    if not repair['supported']:
        return {'supported': False, 'reason': 'word_literal_repair_not_reviewed',
                'repair_review': repair}
    proof.update(
        dispatch_form='jmp_r9', operand_bytes=2, value_bytes=2,
        saved_adjust_bytes=-2, repair_profile=repair,
        value_effect='Store exactly the decoded low16 value at saved-2; adjacent bytes remain unchanged.',
        key_effect='XOR low16 with decoded WORD, then XOR low32 with decoded DWORD; higher key bits survive each update.',
        value_liveness='DX is guarded from MOVZX to WORD store only; after-store scratch is dead before the independent DWORD load.',
        flags_effect='No value PUSHFQ. JA uses reviewed CMP saved versus frame+0x140; false-arm saved flags follow the fixed repair profile.',
    )
    return proof


RDI_SHIFT = [
    ('value_load', 'mov', 'rbp, qword ptr [r8]'),
    ('count_load', 'mov', 'cl, byte ptr [r8 + 8]'),
    ('stack_allocate', 'sub', 'r8, 6'),
    ('value_shift', 'shr', 'rbp, cl'),
    ('result_store', 'mov', 'qword ptr [r8 + 8], rbp'),
    ('flags_save', 'pushfq', ''),
    ('flags_store', 'pop', 'qword ptr [r8]'),
    ('word_pointer', 'sub', 'rdi, 4'),
    ('word_load', 'mov', 'ebx, dword ptr [rdi]'),
    ('word_xor', 'xor', 'ebx, r11d'),
    ('word_sub', 'sub', 'ebx, 0x2798195e'),
    ('word_xor2', 'xor', 'ebx, 0x286d61d4'),
    ('word_ror', 'ror', 'ebx, 3'),
    ('word_add', 'add', 'ebx, 0x3bd760ce'),
    ('key_save', 'push', 'r11'),
    ('key_word_update', 'xor', 'dword ptr [rsp], ebx'),
    ('key_restore', 'pop', 'r11'),
    ('word_sign', 'movsxd', 'rbx, ebx'),
    ('target_add', 'add', 'r9, rbx'),
]


def rdi_shift_dispatch(key, word, target):
    """The count is saved data; this decoder consumes only one source DWORD."""
    decoded = (((word & M32) ^ (key & M32)) - 0x2798195e) & M32
    decoded ^= 0x286d61d4
    decoded = ((decoded >> 3) | (decoded << 29)) & M32
    decoded = (decoded + 0x3bd760ce) & M32
    signed = decoded if decoded < (1 << 31) else decoded - (1 << 32)
    return {
        'decoded_offset_u32': decoded,
        'signed_offset': signed,
        'next_target_rva': hex(target + signed),
        'rolling_key_hex': hex(key ^ decoded),
    }


def _recognize_rdi_shift(graph, mode):
    if mode != 'rdi_reverse':
        return {'supported': False, 'reason': 'different_shift_register_layout'}
    selected, reason = select_follow_path(graph, 'r9', 1)
    if reason:
        return {'supported': False, 'reason': reason}
    roles = RDI_SHIFT + [
        ('frame_limit', 'lea', 'rbx, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'r8, rbx'),
        ('guard_ja', 'ja', selected['branches'][0]['taken']),
        ('dispatch', 'jmp', 'r9'),
    ]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore']
    guards = [
        ('r8', None, None, ['stack_allocate']),
        ('rdi', None, None, ['word_pointer']),
        ('r9', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('r11', None, 'key_save', []),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rbp', 'value_load', 'result_store', ['value_load', 'value_shift']),
        # The preceding SHL CL,CL is dead. Once the byte has been loaded,
        # no part of the RCX family may change before SHR consumes CL.
        ('rcx', 'count_load', 'value_shift', ['count_load']),
        ('rbx', 'word_load', 'target_add',
         [label for label, _, _ in roles
          if label.startswith('word_') and label != 'word_pointer']),
        ('rbx', 'frame_limit', 'stack_compare', ['frame_limit']),
    ]
    proof = review_layout(
        graph, mode, 'rdi_shr64_bytecount_v1', roles, guards,
        ['value_load', 'count_load', 'result_store', 'flags_store',
         'word_load', 'key_word_update'],
        stack, selected, flags_pairs=[('value_shift', 'flags_save')])
    if not proof['supported']:
        return proof
    repair = review_reset_repair(graph, selected)
    if not repair['supported']:
        return {'supported': False, 'reason': 'shift_literal_repair_not_reviewed',
                'repair_review': repair}
    proof.update(
        dispatch_form='jmp_r9', operand_bytes=0, value_bytes=8,
        saved_adjust_bytes=-6, repair_profile=repair,
        value_effect='Load QWORD at old saved and BYTE at old saved+8; saved-=6; store shifted QWORD at new saved+8 and saved RFLAGS at new saved.',
        count_effect='SHR64 consumes CL masked to six bits; the count is a bit count, not a duration. Zero effective counts remain an engine frontier.',
        flags_effect='CMOVNO between SHR and PUSHFQ reads OF but does not modify RFLAGS; count-specific SHR flags remain governed by the saved symbolic shift definition.',
    )
    return proof


def recognize_word_boundary(graph, mode):
    for block in graph.get('blocks', []):
        for row in block.get('instructions', [])[:-1]:
            mnemonic = row.get('mnemonic', '')
            if mnemonic.startswith(('j', 'loop')) or mnemonic in (
                    'ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer',
                        'rva': row.get('rva')}
    attempts = {'word': _recognize_rdi_word(graph, mode),
                'shift': _recognize_rdi_shift(graph, mode)}
    accepted = [proof for proof in attempts.values() if proof['supported']]
    return accepted[0] if len(accepted) == 1 else {
        'supported': False,
        'reason': 'ambiguous_word_boundary_rule' if accepted else 'no_reviewed_word_boundary_rule',
        'attempts': attempts,
    }


def word_specs():
    return {
        'rdi_constant_word_v1': {
            'operation': 'constant', 'operand_bytes': 2, 'value_bytes': 2,
            'allows_literal_repair': True, 'decode': rdi_word_dispatch,
        },
        'rdi_shr64_bytecount_v1': {
            'operation': 'shr64_bytecount', 'operand_bytes': 0, 'value_bytes': 8,
            'saved_adjust_bytes': -6, 'allows_literal_repair': True,
            'decode': rdi_shift_dispatch,
        },
    }
