"""Guarded native shapes following the frozen Phase30 loader boundary.

Reviewed roots are reverse 0x1979f6c2 and rdi_reverse 0x198c561d in the
09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0 DLL.
This module recognizes static byte-backed graphs and computes only the named
decoder bitvectors. It neither executes native code nor reads process memory.
The recognizer is deliberately independent of the earlier recipe dispatcher.
"""
from layout_transport_model import review_layout
from mixed_width_model import RDI_NOR, rdi_nor_dispatch

M8 = (1 << 8) - 1
M32 = (1 << 32) - 1
REUSED_DECODER_DEPENDENCIES = [{
    'path': 'tools/game-research/mixed_width_model.py',
    'sha256': 'c44bf1e13bd97ff7649467677155ff783db7959cc1b25b00a687ab8e12d0ddf0',
    'symbols': ['RDI_NOR', 'rdi_nor_dispatch'],
}]


def _dispatch_tail(graph, root_roles, target, root_stack):
    """Admit exactly a target-register JMP or an adjacent PUSH target/RET."""
    rows = [r for b in graph['blocks'] for r in b['instructions']]
    endings = [(r['mnemonic'], r['operands']) for r in rows[-2:]]
    if endings and endings[-1] == ('jmp', target):
        return root_roles + [('dispatch', 'jmp', target)], list(root_stack), 'jmp_' + target
    if endings == [('push', target), ('ret', '')]:
        return (root_roles + [('dispatch_push', 'push', target), ('dispatch', 'ret', '')],
                list(root_stack) + ['dispatch_push', 'dispatch'], 'push_' + target + '_ret')
    return None, None, None


def _result(key, decoded, target):
    decoded &= M32
    signed = decoded if decoded < (1 << 31) else decoded - (1 << 32)
    return {
        'decoded_offset_u32': decoded,
        'signed_offset': signed,
        'next_target_rva': hex(target + signed),
        'rolling_key_hex': hex(key ^ decoded),
    }


def reverse_nor64_dispatch(key, word, target):
    """INC32, NEG32, ROL32(3), DEC32, ROR32(1); key high32 survives."""
    n = ((word ^ (key & M32)) + 1) & M32
    n = (-n) & M32
    n = ((n << 3) | (n >> 29)) & M32
    n = (n - 1) & M32
    n = ((n >> 1) | (n << 31)) & M32
    return _result(key, n, target)


def rdi_transport32_dispatch(key, operand, word, target):
    """Byte frame selector then DWORD relative dispatch, both width-limited."""
    slot = (operand ^ (key & M8)) & M8
    slot = ((slot >> 1) | (slot << 7)) & M8
    slot ^= 0x55
    slot = (slot + 0x80) & M8
    slot ^= 0x6c
    slot = (slot - 1) & M8
    slot = (~slot) & M8
    intermediate = key ^ slot
    n = ((word ^ (intermediate & M32)) + 0x340e226c) & M32
    n ^= 0x20fe62fd
    n = ((n >> 1) | (n << 31)) & M32
    n = (-n) & M32
    n ^= 0x4a66503f
    return {
        **_result(intermediate, n, target),
        'frame_offset_bytes': slot,
        'key_after_operand_hex': hex(intermediate),
    }


def r10_transport32_dispatch(key, operand, word, target):
    slot = ((operand ^ (key & M8)) - 1) & M8
    slot = ((slot << 1) | (slot >> 7)) & M8
    slot = (-slot) & M8
    slot ^= 0xf9
    intermediate = key ^ slot
    n = (word ^ (intermediate & M32)) & M32
    n = ((n >> 1) | (n << 31)) & M32
    n = (n - 1) & M32
    n = ((n << 1) | (n >> 31)) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = (-n) & M32
    return {**_result(intermediate, n, target), 'frame_offset_bytes': slot,
            'key_after_operand_hex': hex(intermediate)}


def recognize_reverse_nor64(graph):
    roles = [
        ('left_load', 'mov', 'rdx, qword ptr [r8]'),
        ('right_load', 'mov', 'rsi, qword ptr [r8 + 8]'),
        ('left_not', 'not', 'rdx'),
        ('right_not', 'not', 'rsi'),
        ('value_logic', 'and', 'rdx, rsi'),
        ('result_store', 'mov', 'qword ptr [r8 + 8], rdx'),
        ('flags_save', 'pushfq', ''),
        ('flags_store', 'pop', 'qword ptr [r8]'),
        ('word_pointer', 'sub', 'r11, 4'),
        ('word_load', 'mov', 'eax, dword ptr [r11]'),
        ('word_xor', 'xor', 'eax, edi'),
        ('word_inc', 'inc', 'eax'),
        ('word_neg', 'neg', 'eax'),
        ('word_rol', 'rol', 'eax, 3'),
        ('word_dec', 'dec', 'eax'),
        ('word_ror', 'ror', 'eax, 1'),
        ('key_save', 'push', 'rdi'),
        ('key_word_update', 'xor', 'dword ptr [rsp], eax'),
        ('key_restore', 'pop', 'rdi'),
        ('word_sign', 'movsxd', 'rax, eax'),
        ('target_add', 'add', 'rbx, rax'),
    ]
    roles, stack, dispatch = _dispatch_tail(
        graph, roles, 'rbx', ['flags_save', 'flags_store', 'key_save', 'key_restore'])
    if roles is None:
        return {'supported': False, 'reason': 'different_reverse_nor_dispatch'}
    guards = [
        ('r8', None, None, []),
        ('r11', None, None, ['word_pointer']),
        ('rbx', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('rdi', None, 'key_save', []),
        ('rdi', 'key_restore', None, ['key_restore']),
        ('rdx', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rsi', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('rax', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'reverse', 'reverse_nor64_flags_v1', roles, guards,
        ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
        stack, flags_pairs=[('value_logic', 'flags_save')])
    if proof['supported']:
        proof.update(
            dispatch_form=dispatch, value_bytes=8, saved_adjust_bytes=0,
            value_effect='QWORD [saved+8] = ~(QWORD [saved] | QWORD [saved+8])',
            flags_effect='QWORD [saved] receives PUSHFQ after AND64: CF=OF=0, ZF/SF/PF from the 64-bit result, AF undefined; remaining RFLAGS not fixed.',
            repair_review={'required': False, 'reason': 'Only direct jumps and the exact reviewed register-dispatch tail; no conditional geometry edge or repair arm.'})
    return proof


def recognize_rdi_transport32(graph):
    roles = [
        ('source_load', 'mov', 'ebx, dword ptr [r8]'),
        ('saved_advance', 'add', 'r8, 4'),
        ('operand_pointer', 'sub', 'rdi, 1'),
        ('operand_load', 'movzx', 'eax, byte ptr [rdi]'),
        ('operand_xor', 'xor', 'al, r11b'),
        ('operand_ror', 'ror', 'al, 1'),
        ('operand_xor2', 'xor', 'al, 0x55'),
        ('operand_add', 'add', 'al, 0x80'),
        ('operand_xor3', 'xor', 'al, 0x6c'),
        ('operand_dec', 'dec', 'al'),
        ('operand_not', 'not', 'al'),
        ('key_byte_update', 'xor', 'r11b, al'),
        ('frame_store', 'mov', 'dword ptr [rsp + rax], ebx'),
        ('word_pointer', 'sub', 'rdi, 4'),
        ('word_load', 'mov', 'eax, dword ptr [rdi]'),
        ('word_xor', 'xor', 'eax, r11d'),
        ('word_add', 'add', 'eax, 0x340e226c'),
        ('word_xor2', 'xor', 'eax, 0x20fe62fd'),
        ('word_ror', 'ror', 'eax, 1'),
        ('word_neg', 'neg', 'eax'),
        ('word_xor3', 'xor', 'eax, 0x4a66503f'),
        ('key_save', 'push', 'r11'),
        ('key_word_update', 'xor', 'dword ptr [rsp], eax'),
        ('key_restore', 'pop', 'r11'),
        ('word_sign', 'movsxd', 'rax, eax'),
        ('target_add', 'add', 'r9, rax'),
        ('dispatch_push', 'push', 'r9'),
        ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r8', None, None, ['saved_advance']),
        ('rdi', None, None, ['operand_pointer', 'word_pointer']),
        ('r9', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('r11', None, 'key_save', ['key_byte_update']),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rbx', 'source_load', 'frame_store', ['source_load']),
        ('rax', 'operand_load', 'frame_store',
         [label for label, _, _ in roles if label.startswith('operand_') and label != 'operand_pointer']),
        ('rax', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'rdi_reverse', 'rdi_dword_transport_v1', roles, guards,
        ['source_load', 'operand_load', 'frame_store', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        proof.update(
            dispatch_form='push_r9_ret', value_bytes=4, saved_advance_bytes=4,
            value_effect='Copy exactly 4 bytes from old saved to frame+decoded byte selector, then saved=old saved+4; no write to frame+selector+4..7.',
            repair_review={'required': False, 'reason': 'Only direct jumps and a final PUSH R9/RET; no conditional geometry edge or repair arm.'})
    return proof


def recognize_rdi_nor64_pushret(graph):
    # The old JMP-R9 form remains the frozen parent's responsibility. Restrict
    # this extension to PUSH R9/RET so parent and boundary cannot both accept it.
    roles, stack, dispatch = _dispatch_tail(
        graph, RDI_NOR[:-1], 'r9', ['flags_save', 'flags_store', 'key_save', 'key_restore'])
    if roles is None or dispatch != 'push_r9_ret':
        return {'supported': False, 'reason': 'different_rdi_nor_pushret_dispatch'}
    guards = [
        ('r8', None, None, []), ('rdi', None, None, ['word_pointer']),
        ('r9', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('rsi', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rdx', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('r10', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'rdi_reverse', 'rdi_nor64_pushret_v1', roles, guards,
        ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
        stack, flags_pairs=[('value_logic', 'flags_save')])
    if proof['supported']:
        proof.update(
            dispatch_form=dispatch, value_bytes=8, saved_adjust_bytes=0,
            reused_decoder_dependencies=REUSED_DECODER_DEPENDENCIES,
            repair_review={'required': False, 'reason': 'Only direct jumps and exact PUSH R9/RET; no conditional geometry edge or repair arm.'})
    return proof


def recognize_r10_transport32(graph):
    roles = [
        ('source_load', 'mov', 'ebx, dword ptr [r9]'),
        ('saved_advance', 'add', 'r9, 4'),
        ('operand_load', 'movzx', 'edx, byte ptr [r10]'),
        ('operand_pointer', 'add', 'r10, 1'),
        ('operand_xor', 'xor', 'dl, r11b'), ('operand_dec', 'dec', 'dl'),
        ('operand_rol', 'rol', 'dl, 1'), ('operand_neg', 'neg', 'dl'),
        ('operand_xor2', 'xor', 'dl, 0xf9'),
        ('key_byte_update', 'xor', 'r11b, dl'),
        ('frame_store', 'mov', 'dword ptr [rsp + rdx], ebx'),
        ('word_load', 'mov', 'r8d, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'r8d, r11d'),
        ('word_ror', 'ror', 'r8d, 1'), ('word_dec', 'dec', 'r8d'),
        ('word_rol', 'rol', 'r8d, 1'), ('word_swap', 'bswap', 'r8d'),
        ('word_neg', 'neg', 'r8d'), ('key_save', 'push', 'r11'),
        ('key_word_update', 'xor', 'dword ptr [rsp], r8d'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'r8, r8d'),
        ('target_add', 'add', 'rdi, r8'),
    ]
    roles, stack, dispatch = _dispatch_tail(graph, roles, 'rdi', ['key_save', 'key_restore'])
    if roles is None:
        return {'supported': False, 'reason': 'different_r10_transport32_dispatch'}
    guards = [
        ('r9', None, None, ['saved_advance']),
        ('r10', None, None, ['operand_pointer', 'word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', ['key_byte_update']),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rbx', 'source_load', 'frame_store', ['source_load']),
        ('rdx', 'operand_load', 'frame_store',
         [label for label, _, _ in roles if label.startswith('operand_') and label != 'operand_pointer']),
        ('r8', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'r10_forward', 'r10_dword_transport_v1', roles, guards,
        ['source_load', 'operand_load', 'frame_store', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        proof.update(
            dispatch_form=dispatch, value_bytes=4, saved_advance_bytes=4,
            repair_review={'required': False, 'reason': 'Only direct jumps and the exact reviewed register-dispatch tail; no conditional geometry edge or repair arm.'})
    return proof


def recognize_boundary(graph, mode):
    recognizers = {
        'reverse': [recognize_reverse_nor64],
        'rdi_reverse': [recognize_rdi_transport32, recognize_rdi_nor64_pushret],
        'r10_forward': [recognize_r10_transport32],
    }.get(mode, [])
    attempts = {fn.__name__: fn(graph) for fn in recognizers}
    supported = [proof for proof in attempts.values() if proof['supported']]
    return supported[0] if len(supported) == 1 else {
        'supported': False,
        'reason': 'ambiguous_loader_boundary_rule' if supported else 'no_reviewed_loader_boundary_rule',
        'attempts': attempts,
    }


def boundary_specs():
    return {
        'reverse_nor64_flags_v1': {
            'operation': 'nor', 'operand_bytes': 0, 'value_bytes': 8,
            'saved_adjust_bytes': 0, 'decode': reverse_nor64_dispatch,
        },
        'rdi_dword_transport_v1': {
            'operation': 'transport', 'operand_bytes': 1, 'value_bytes': 4,
            'saved_advance_bytes': 4, 'decode': rdi_transport32_dispatch,
        },
        'rdi_nor64_pushret_v1': {
            'operation': 'nor', 'operand_bytes': 0, 'value_bytes': 8,
            'saved_adjust_bytes': 0, 'decode': rdi_nor_dispatch,
        },
        'r10_dword_transport_v1': {
            'operation': 'transport', 'operand_bytes': 1, 'value_bytes': 4,
            'saved_advance_bytes': 4, 'decode': r10_transport32_dispatch,
        },
    }
