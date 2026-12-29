"""Two guarded QWORD Boolean handlers following the Phase31 boundary.

The original reviewed roots are R10-forward 0x1984f460 and reverse
0x1984fcc5 in GameAssembly.dll SHA256
09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0.
Only named static effects and width-limited decoder formulas are projected.
No native execution, process-memory reads, or gameplay semantics are implied.
"""
from layout_transport_model import review_layout

M32 = (1 << 32) - 1


def _dispatch_result(key, decoded, target):
    decoded &= M32
    signed = decoded if decoded < (1 << 31) else decoded - (1 << 32)
    return {'decoded_offset_u32': decoded, 'signed_offset': signed,
            'next_target_rva': hex(target + signed), 'rolling_key_hex': hex(key ^ decoded)}


def r10_nor64_dispatch(key, word, target):
    n = (-(word ^ (key & M32))) & M32
    n = ((n >> 3) | (n << 29)) & M32
    n = (n + 0x64373a6c) & M32
    n = ((n ^ 0x5d2d2539) + 1) & M32
    return _dispatch_result(key, n, target)


def reverse_nand64_dispatch(key, word, target):
    n = ((word ^ (key & M32)) - 1) & M32
    n = ((n ^ 0x33265a66) + 0x53bd3d79) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = ((~n) + 0x22a5084e) & M32
    return _dispatch_result(key, n, target)


def _dispatch_tail(graph, roles, target):
    rows = [r for b in graph.get('blocks', []) for r in b.get('instructions', [])]
    endings = [(r['mnemonic'], r['operands']) for r in rows[-2:]]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore']
    if endings and endings[-1] == ('jmp', target):
        return roles + [('dispatch', 'jmp', target)], stack, 'jmp_' + target
    if endings == [('push', target), ('ret', '')]:
        return (roles + [('dispatch_push', 'push', target), ('dispatch', 'ret', '')],
                stack + ['dispatch_push', 'dispatch'], 'push_' + target + '_ret')
    return None, None, None


def _finish(proof, dispatch, operation):
    if proof['supported']:
        proof.update(
            dispatch_form=dispatch, value_bytes=8, saved_adjust_bytes=0,
            boolean_operation=operation,
            repair_review={'required': False, 'reason': 'Only direct jumps and the exact reviewed terminal register-dispatch tail; no geometry branch.'},
            dispatch_stack_effect={
                'net_rsp_adjust_bytes': 0,
                'final_frame_minus_8': 'runtime target address' if dispatch.endswith('_ret') else 'updated rolling key',
                'basis': 'PUSH/RET leaves the target word at frame-8; direct JMP leaves the preceding key-save/update/restore word there.',
            })
    return proof


def recognize_r10_nor64(graph):
    roles = [
        ('left_load', 'mov', 'rbx, qword ptr [r9]'),
        ('right_load', 'mov', 'rsi, qword ptr [r9 + 8]'),
        ('left_not', 'not', 'rbx'), ('right_not', 'not', 'rsi'),
        ('value_logic', 'and', 'rbx, rsi'),
        ('result_store', 'mov', 'qword ptr [r9 + 8], rbx'),
        ('flags_save', 'pushfq', ''), ('flags_store', 'pop', 'qword ptr [r9]'),
        ('word_load', 'mov', 'ebp, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'ebp, r11d'),
        ('word_neg', 'neg', 'ebp'), ('word_ror', 'ror', 'ebp, 3'),
        ('word_add', 'add', 'ebp, 0x64373a6c'),
        ('word_xor2', 'xor', 'ebp, 0x5d2d2539'), ('word_inc', 'inc', 'ebp'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ebp'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rbp, ebp'),
        ('target_add', 'add', 'rdi, rbp'),
    ]
    roles, stack, dispatch = _dispatch_tail(graph, roles, 'rdi')
    if roles is None:
        return {'supported': False, 'reason': 'different_r10_nor64_dispatch'}
    guards = [
        ('r9', None, None, []), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('rbx', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rsi', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('rbp', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'r10_forward', 'r10_nor64_flags_v1', roles, guards,
        ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
        stack, flags_pairs=[('value_logic', 'flags_save')])
    if proof['supported']:
        # The literal 16-bit BSWAP destination is architecturally undefined.
        # Keep its raw instruction, prove the result is dead, and never give it
        # a concrete value. Intel's BSWAP flags definition is "None"; this is
        # the same bounded assumption used in the frozen Phase19 review.
        rows = [r for b in graph['blocks'] for r in b['instructions']]
        undefined = [(i, r) for i, r in enumerate(rows)
                     if r['mnemonic'] == 'bswap' and r['operands'] in
                     ('ax', 'bx', 'cx', 'dx', 'si', 'di', 'bp', 'sp',
                      'r8w', 'r9w', 'r10w', 'r11w', 'r12w', 'r13w', 'r14w', 'r15w')]
        records = []
        for index, row in undefined:
            points = proof['checkpoints']
            if ((row['bytes'], row['operands']) != ('660fcd', 'bp') or
                not points['value_logic']['index'] < index < points['flags_save']['index'] or
                index + 1 >= len(rows) or
                (rows[index + 1]['bytes'], rows[index + 1]['mnemonic'], rows[index + 1]['operands']) !=
                    ('4863eb', 'movsxd', 'rbp, ebx')):
                return {'supported': False, 'reason': 'unreviewed_undefined_bswap_destination'}
            records.append({
                'instruction': row, 'written_register': 'bp', 'destination_result': 'undefined',
                'flags_affected': 'None per Intel BSWAP reference',
                'immediate_full_rbp_kill': rows[index + 1],
                'final_decoder_ebp_load': points['word_load']['instruction'],
                'data_address_key_sinks_guarded': True,
                'limits': 'No concrete BP value or actual native reachability is inferred.',
            })
        proof['undefined_scratch_results'] = records
    return _finish(proof, dispatch, 'nor64')


def recognize_reverse_nand64(graph):
    roles = [
        ('left_load', 'mov', 'r9, qword ptr [r8]'),
        ('right_load', 'mov', 'rax, qword ptr [r8 + 8]'),
        ('left_not', 'not', 'r9'), ('right_not', 'not', 'rax'),
        ('value_logic', 'or', 'r9, rax'),
        ('result_store', 'mov', 'qword ptr [r8 + 8], r9'),
        ('flags_save', 'pushfq', ''), ('flags_store', 'pop', 'qword ptr [r8]'),
        ('word_pointer', 'sub', 'r11, 4'), ('word_load', 'mov', 'r10d, dword ptr [r11]'),
        ('word_xor', 'xor', 'r10d, edi'), ('word_dec', 'dec', 'r10d'),
        ('word_xor2', 'xor', 'r10d, 0x33265a66'), ('word_add', 'add', 'r10d, 0x53bd3d79'),
        ('word_swap', 'bswap', 'r10d'), ('word_not', 'not', 'r10d'),
        ('word_add2', 'add', 'r10d, 0x22a5084e'),
        ('key_save', 'push', 'rdi'), ('key_word_update', 'xor', 'dword ptr [rsp], r10d'),
        ('key_restore', 'pop', 'rdi'), ('word_sign', 'movsxd', 'r10, r10d'),
        ('target_add', 'add', 'rbx, r10'),
    ]
    roles, stack, dispatch = _dispatch_tail(graph, roles, 'rbx')
    if roles is None:
        return {'supported': False, 'reason': 'different_reverse_nand64_dispatch'}
    guards = [
        ('r8', None, None, []), ('r11', None, None, ['word_pointer']),
        ('rbx', None, None, ['target_add']), ('rsp', None, None, stack),
        ('rdi', None, 'key_save', []), ('rdi', 'key_restore', None, ['key_restore']),
        ('r9', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rax', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('r10', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'reverse', 'reverse_nand64_flags_v1', roles, guards,
        ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
        stack, flags_pairs=[('value_logic', 'flags_save')])
    return _finish(proof, dispatch, 'nand64')


def recognize_bitlogic(graph, mode):
    fn = {'r10_forward': recognize_r10_nor64, 'reverse': recognize_reverse_nand64}.get(mode)
    return fn(graph) if fn else {'supported': False, 'reason': 'no_reviewed_loader_bitlogic_rule'}


def bitlogic_specs():
    return {
        'r10_nor64_flags_v1': {'operation': 'nor', 'operand_bytes': 0, 'value_bytes': 8,
                             'saved_adjust_bytes': 0, 'decode': r10_nor64_dispatch},
        'reverse_nand64_flags_v1': {'operation': 'nand', 'operand_bytes': 0, 'value_bytes': 8,
                                  'saved_adjust_bytes': 0, 'decode': reverse_nand64_dispatch},
    }
