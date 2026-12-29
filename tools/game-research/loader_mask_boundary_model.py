"""Reviewed NAND64 mask and saved-QWORD boundary shapes for Phase33.

Original roots 0x19850c93 and 0x197d5eb8 come from GameAssembly.dll SHA256
09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0.
Only guarded static effects are represented; no native code or process memory
is executed/read. Unknown scratch destinations and complete RFLAGS stay unknown.
"""
from layout_transport_model import review_layout

M32 = (1 << 32) - 1


def _result(key, value, target):
    value &= M32
    signed = value if value < (1 << 31) else value - (1 << 32)
    return {'decoded_offset_u32': value, 'signed_offset': signed,
            'next_target_rva': hex(target + signed), 'rolling_key_hex': hex(key ^ value)}


def r10_mask_nand64_dispatch(key, word, target):
    n = ((word ^ (key & M32)) + 0x78ec7d2e) & M32
    n = ((n << 2) | (n >> 30)) & M32
    n = (n - 1) & M32
    n = ((n >> 1) | (n << 31)) & M32
    n = (n - 0x790f10f9) & M32
    n = ((n << 1) | (n >> 31)) & M32
    return _result(key, n, target)


def rdi_saved_qword_pushret_dispatch(key, word, target):
    n = ((word ^ (key & M32) ^ 0x2960529c) - 1) & M32
    n = (~n) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    return _result(key, n, target)


def r10_saved_qword_write_dispatch(key, word, target):
    n = (word ^ (key & M32)) & M32
    n = ((n >> 2) | (n << 30)) & M32
    n = (~n) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = (n + 0x259f1263) & M32
    return _result(key, n, target)


def _tail(graph, roles, target, stack):
    rows = [r for b in graph.get('blocks', []) for r in b.get('instructions', [])]
    endings = [(r['mnemonic'], r['operands']) for r in rows[-2:]]
    if endings and endings[-1] == ('jmp', target):
        return roles + [('dispatch', 'jmp', target)], list(stack), 'jmp_' + target
    if endings == [('push', target), ('ret', '')]:
        return (roles + [('dispatch_push', 'push', target), ('dispatch', 'ret', '')],
                list(stack) + ['dispatch_push', 'dispatch'], 'push_' + target + '_ret')
    return None, None, None


def _finish(proof, dispatch, saved_adjust_bytes=0):
    if proof['supported']:
        proof.update(
            dispatch_form=dispatch, value_bytes=8, saved_adjust_bytes=saved_adjust_bytes,
            dispatch_stack_effect={
                'net_rsp_adjust_bytes': 0,
                'final_frame_minus_8': 'runtime target address' if dispatch.endswith('_ret') else 'updated rolling key',
                'basis': 'Exact PUSH target/RET overwrites the saved-key residual; register JMP leaves that updated key word.',
            },
            repair_review={'required': False, 'reason': 'Only direct jumps and the exact terminal register-dispatch tail; no geometry branch.'})
    return proof


def recognize_r10_mask_nand64(graph):
    roles = [
        ('left_load', 'mov', 'rsi, qword ptr [r9]'),
        ('right_load', 'mov', 'rbx, qword ptr [r9 + 8]'),
        ('left_not', 'not', 'rsi'), ('right_not', 'not', 'rbx'),
        ('value_logic', 'or', 'rsi, rbx'),
        ('result_store', 'mov', 'qword ptr [r9 + 8], rsi'),
        ('flags_save', 'pushfq', ''), ('flags_store', 'pop', 'qword ptr [r9]'),
        ('word_load', 'mov', 'ecx, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'ecx, r11d'),
        ('word_add', 'add', 'ecx, 0x78ec7d2e'), ('word_rol1', 'rol', 'ecx, 2'),
        ('word_dec', 'dec', 'ecx'), ('word_ror', 'ror', 'ecx, 1'),
        ('word_sub', 'sub', 'ecx, 0x790f10f9'), ('word_rol2', 'rol', 'ecx, 1'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rcx, ecx'),
        ('target_add', 'add', 'rdi, rcx'),
    ]
    roles, stack, dispatch = _tail(graph, roles, 'rdi', ['flags_save', 'flags_store', 'key_save', 'key_restore'])
    if roles is None:
        return {'supported': False, 'reason': 'different_r10_mask_nand64_dispatch'}
    guards = [
        ('r9', None, None, []), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('rsi', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rbx', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('rcx', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'r10_forward', 'r10_mask_nand64_flags_v1', roles, guards,
        ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
        stack, flags_pairs=[('value_logic', 'flags_save')])
    if proof['supported']:
        rows = [r for b in graph['blocks'] for r in b['instructions']]
        points = proof['checkpoints']
        undefined = []
        for index, row in enumerate(rows):
            if row['mnemonic'] not in ('bsf', 'bsr'):
                continue
            if ((row['bytes'], row['mnemonic'], row['operands']) != ('4d0fbcdd', 'bsf', 'r11, r13') or
                not points['key_save']['index'] < index < points['key_restore']['index']):
                return {'supported': False, 'reason': 'unreviewed_conditional_undefined_bit_scan'}
            undefined.append({
                'instruction': row, 'undefined_when': 'r13 == 0',
                'destination_register': 'r11', 'destination_result': 'not evaluated',
                'full_overwrite': points['key_restore']['instruction'],
                'source_value': 'unknown; no R13 nonzero assumption introduced',
                'protected_sinks': ['r9', 'r10', 'rdi', 'rsp', 'ecx decoded word', 'saved key word'],
                'limits': 'Scratch between PUSH R11 and POP R11 does not write the saved key word except the reviewed DWORD XOR; preexisting OR flags were saved earlier.',
            })
        proof['conditional_undefined_scratch_results'] = undefined
        proof['boolean_operation'] = 'nand64'
    return _finish(proof, dispatch)


def recognize_rdi_saved_qword_pushret(graph):
    roles = [
        ('address_load', 'mov', 'rbp, qword ptr [r8]'),
        ('indirect_load', 'mov', 'rbx, qword ptr [rbp + riz]'),
        ('indirect_store', 'mov', 'qword ptr [r8], rbx'),
        ('word_pointer', 'sub', 'rdi, 4'), ('word_load', 'mov', 'ebx, dword ptr [rdi]'),
        ('word_xor', 'xor', 'ebx, r11d'), ('word_xor2', 'xor', 'ebx, 0x2960529c'),
        ('word_dec', 'dec', 'ebx'), ('word_not', 'not', 'ebx'), ('word_swap', 'bswap', 'ebx'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ebx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rbx, ebx'),
        ('target_add', 'add', 'r9, rbx'),
    ]
    roles, stack, dispatch = _tail(graph, roles, 'r9', ['key_save', 'key_restore'])
    # Frozen Phase24 owns JMP R9. Only the new exact PUSH R9/RET tail belongs
    # here, so the combined dispatcher cannot accept the old graph twice.
    if roles is None or dispatch != 'push_r9_ret':
        return {'supported': False, 'reason': 'different_rdi_saved_qword_pushret_dispatch'}
    guards = [
        ('r8', None, None, []), ('rdi', None, None, ['word_pointer']),
        ('r9', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('rbp', 'address_load', 'indirect_load', ['address_load']),
        ('rbx', 'indirect_load', 'indirect_store', ['indirect_load']),
        ('rbx', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'rdi_reverse', 'rdi_saved_qword_pushret_v1', roles, guards,
        ['address_load', 'indirect_load', 'indirect_store', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        row = proof['checkpoints']['indirect_load']['instruction']
        if row['bytes'] != '488b5c2500':
            return {'supported': False, 'reason': 'unreviewed_saved_sib_address_encoding'}
        proof.update(
            indirect_read_bytes=8,
            source_memory_requirement='Exactly 8 previously represented saved-stack bytes; unknown address or bytes must stop.',
            literal_address_encoding={
                'instruction': row, 'REX_W': 1, 'REX_X': 0, 'mod': 1,
                'sib_scale': 0, 'sib_index': 4, 'sib_base': 5, 'disp8': 0,
                'address_bits': 64, 'operand_bits': 64,
                'meaning': 'RBP+0; SIB index 4 with REX.X=0 denotes no index, not a runtime RIZ value.',
                'assumption': '64-bit long mode and flat addressing, normal completion and no asynchronous memory changes.',
            })
    return _finish(proof, dispatch)


def recognize_r10_saved_qword_write(graph):
    roles = [
        ('address_load', 'mov', 'rsi, qword ptr [r9]'),
        ('value_load', 'mov', 'rbp, qword ptr [r9 + 8]'),
        ('saved_advance', 'add', 'r9, 0x10'),
        ('indirect_store', 'mov', 'qword ptr ss:[rsi], rbp'),
        ('word_load', 'mov', 'ecx, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'ecx, r11d'),
        ('word_ror', 'ror', 'ecx, 2'), ('word_not', 'not', 'ecx'),
        ('word_swap', 'bswap', 'ecx'), ('word_add', 'add', 'ecx, 0x259f1263'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rcx, ecx'),
        ('target_add', 'add', 'rdi, rcx'),
    ]
    roles, stack, dispatch = _tail(graph, roles, 'rdi', ['key_save', 'key_restore'])
    if roles is None:
        return {'supported': False, 'reason': 'different_r10_saved_qword_write_dispatch'}
    guards = [
        ('r9', None, None, ['saved_advance']), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('rsi', 'address_load', 'indirect_store', ['address_load']),
        ('rbp', 'value_load', 'indirect_store', ['value_load']),
        ('rcx', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'r10_forward', 'r10_saved_qword_write_ss_v1', roles, guards,
        ['address_load', 'value_load', 'indirect_store', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        row = proof['checkpoints']['indirect_store']['instruction']
        if row['bytes'] != '3648892e':
            return {'supported': False, 'reason': 'unreviewed_saved_qword_write_ss_encoding'}
        proof.update(
            indirect_write_bytes=8,
            source_memory_requirement='Read 8 pointer bytes and 8 value bytes before advancing saved by 16; destination must be a proved saved_stack_base address, otherwise stop.',
            segment_review={
                'instruction': row, 'literal_segment_prefix_hex': '36',
                'segment': 'SS', 'address_register': 'rsi', 'value_register': 'rbp',
                'address_bits': 64, 'operand_bits': 64,
                'assumption': '64-bit long mode and flat addressing, normal completion and no asynchronous changes; no external memory write is represented.',
            },
            value_effect='QWORD at the saved-stack address in old [saved] receives the already loaded QWORD old [saved+8]; saved advances by 16. Destination aliases are represented by the same byte dictionary.',
        )
    return _finish(proof, dispatch, 16)


def recognize_boundary(graph, mode):
    functions = {'r10_forward': [recognize_r10_mask_nand64, recognize_r10_saved_qword_write],
                 'rdi_reverse': [recognize_rdi_saved_qword_pushret]}.get(mode, [])
    attempts = {fn.__name__: fn(graph) for fn in functions}
    accepted = [proof for proof in attempts.values() if proof['supported']]
    return accepted[0] if len(accepted) == 1 else {
        'supported': False,
        'reason': 'ambiguous_loader_mask_boundary_rule' if accepted else 'no_reviewed_loader_mask_boundary_rule',
        'attempts': attempts,
    }


def boundary_specs():
    return {
        'r10_mask_nand64_flags_v1': {'operation': 'nand', 'operand_bytes': 0, 'value_bytes': 8,
                                  'saved_adjust_bytes': 0, 'decode': r10_mask_nand64_dispatch},
        'rdi_saved_qword_pushret_v1': {'operation': 'saved_read', 'operand_bytes': 0, 'value_bytes': 8,
                                    'saved_adjust_bytes': 0, 'decode': rdi_saved_qword_pushret_dispatch},
        'r10_saved_qword_write_ss_v1': {'operation': 'saved_write64', 'operand_bytes': 0, 'value_bytes': 8,
                                      'saved_adjust_bytes': 16, 'decode': r10_saved_qword_write_dispatch},
    }
