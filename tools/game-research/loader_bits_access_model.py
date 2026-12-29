"""Reviewed saved-stack QWORD dereferences after the Phase32 bit logic.

Original roots: r10_forward 0x198a083d and reverse 0x197fd76a, in the
GameAssembly.dll with SHA256
09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0.
Each recipe requires a pointer into previously represented saved-stack bytes;
an unknown target is a frontier, never permission to invent an external read.
"""
from layout_transport_model import review_layout

M32 = (1 << 32) - 1


def _result(key, n, target):
    n &= M32
    signed = n if n < (1 << 31) else n - (1 << 32)
    return {'decoded_offset_u32': n, 'signed_offset': signed,
            'next_target_rva': hex(target + signed), 'rolling_key_hex': hex(key ^ n)}


def r10_saved_qword_dispatch(key, word, target):
    n = (word ^ (key & M32)) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = (-n) & M32
    n = ((n ^ 0x60fb35f1) + 0x7bf11c24) & M32
    n = ((n >> 3) | (n << 29)) & M32
    return _result(key, n, target)


def reverse_saved_qword_dispatch(key, word, target):
    n = (-(word ^ (key & M32))) & M32
    n = ((n << 2) | (n >> 30)) & M32
    n = ((n ^ 0x7a567e02) + 1) & M32
    n = int.from_bytes(n.to_bytes(4, 'little'), 'big')
    n = (n + 0x071e674a) & M32
    n = ((n >> 3) | (n << 29)) & M32
    n = ((~n) + 0x3f142793) & M32
    return _result(key, n, target)


def _tail(graph, roles, target):
    rows = [r for b in graph.get('blocks', []) for r in b.get('instructions', [])]
    endings = [(r['mnemonic'], r['operands']) for r in rows[-2:]]
    stack = ['key_save', 'key_restore']
    if endings and endings[-1] == ('jmp', target):
        return roles + [('dispatch', 'jmp', target)], stack, 'jmp_' + target
    if endings == [('push', target), ('ret', '')]:
        return (roles + [('dispatch_push', 'push', target), ('dispatch', 'ret', '')],
                stack + ['dispatch_push', 'dispatch'], 'push_' + target + '_ret')
    return None, None, None


def _finish(proof, dispatch, expected_bytes, pointer_register):
    if not proof['supported']:
        return proof
    load = proof['checkpoints']['indirect_load']['instruction']
    if load['bytes'] != expected_bytes:
        return {'supported': False, 'reason': 'unreviewed_ss_qword_address_encoding'}
    proof.update(
        dispatch_form=dispatch, indirect_read_bytes=8, value_bytes=8,
        saved_adjust_bytes=0, source_memory_requirement='Exactly 8 previously represented saved-stack bytes at the loaded pointer; unknown address or bytes must stop.',
        segment_review={
            'instruction': load, 'literal_segment_prefix_hex': '36',
            'segment': 'SS', 'address_register': pointer_register,
            'address_bits': 64, 'operand_bits': 64,
            'assumption': '64-bit long mode, flat addressing and normal completion; SS base does not add a separate displacement. No FS/GS base or 32-bit address-size override is assumed.',
        },
        dispatch_stack_effect={
            'net_rsp_adjust_bytes': 0,
            'final_frame_minus_8': 'runtime target address' if dispatch.endswith('_ret') else 'updated rolling key',
            'basis': 'Exact PUSH/RET overwrites the preceding saved-key residual with target; JMP leaves the updated key word.',
        },
        repair_review={'required': False, 'reason': 'Only direct jumps and an exact terminal register-dispatch tail; no geometry branch.'})
    return proof


def recognize_r10_saved_qword(graph):
    roles = [
        ('address_load', 'mov', 'r8, qword ptr [r9]'),
        ('indirect_load', 'mov', 'rdx, qword ptr ss:[r8]'),
        ('indirect_store', 'mov', 'qword ptr [r9], rdx'),
        ('word_load', 'mov', 'edx, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'edx, r11d'),
        ('word_swap', 'bswap', 'edx'), ('word_neg', 'neg', 'edx'),
        ('word_xor2', 'xor', 'edx, 0x60fb35f1'),
        ('word_add', 'add', 'edx, 0x7bf11c24'), ('word_ror', 'ror', 'edx, 3'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], edx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rdx, edx'),
        ('target_add', 'add', 'rdi, rdx'),
    ]
    roles, stack, dispatch = _tail(graph, roles, 'rdi')
    if roles is None:
        return {'supported': False, 'reason': 'different_r10_saved_qword_dispatch'}
    guards = [
        ('r9', None, None, []), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('r8', 'address_load', 'indirect_load', ['address_load']),
        ('rdx', 'indirect_load', 'indirect_store', ['indirect_load']),
        ('rdx', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'r10_forward', 'r10_saved_qword_ss_v1', roles, guards,
        ['address_load', 'indirect_load', 'indirect_store', 'word_load', 'key_word_update'], stack)
    if proof['supported']:
        rows = [r for b in graph['blocks'] for r in b['instructions']]
        undefined = [(i, r) for i, r in enumerate(rows)
                     if r['mnemonic'] == 'bswap' and r['operands'] in
                     ('ax', 'bx', 'cx', 'dx', 'si', 'di', 'bp', 'sp',
                      'r8w', 'r9w', 'r10w', 'r11w', 'r12w', 'r13w', 'r14w', 'r15w')]
        points = proof['checkpoints']
        records = []
        for index, row in undefined:
            if ((row['bytes'], row['operands']) != ('660fca', 'dx') or
                not points['indirect_store']['index'] < index < points['word_load']['index'] or
                index + 1 != points['word_load']['index'] or
                points['word_load']['instruction']['bytes'] != '418b12'):
                return {'supported': False, 'reason': 'unreviewed_undefined_bswap_destination'}
            records.append({
                'instruction': row, 'written_register': 'dx', 'destination_result': 'undefined',
                'immediate_full_rdx_kill': points['word_load']['instruction'],
                'stored_qword_precedes_undefined_result': points['indirect_store']['instruction'],
                'flags_consumed_from_this_instruction': False,
                'data_address_key_sinks_guarded': True,
                'limits': 'No concrete DX value is inferred; the following EDX load defines all RDX bits by zero extension.',
            })
        proof['undefined_scratch_results'] = records
    return _finish(proof, dispatch, '36498b10', 'r8')


def recognize_reverse_saved_qword(graph):
    roles = [
        ('address_load', 'mov', 'rsi, qword ptr [r8]'),
        ('indirect_load', 'mov', 'rbp, qword ptr ss:[rsi]'),
        ('indirect_store', 'mov', 'qword ptr [r8], rbp'),
        ('word_pointer', 'sub', 'r11, 4'), ('word_load', 'mov', 'ebp, dword ptr [r11]'),
        ('word_xor', 'xor', 'ebp, edi'), ('word_neg', 'neg', 'ebp'),
        ('word_rol', 'rol', 'ebp, 2'), ('word_xor2', 'xor', 'ebp, 0x7a567e02'),
        ('word_inc', 'inc', 'ebp'), ('word_swap', 'bswap', 'ebp'),
        ('word_add', 'add', 'ebp, 0x71e674a'), ('word_ror', 'ror', 'ebp, 3'),
        ('word_not', 'not', 'ebp'), ('word_add2', 'add', 'ebp, 0x3f142793'),
        ('key_save', 'push', 'rdi'), ('key_word_update', 'xor', 'dword ptr [rsp], ebp'),
        ('key_restore', 'pop', 'rdi'), ('word_sign', 'movsxd', 'rbp, ebp'),
        ('target_add', 'add', 'rbx, rbp'),
    ]
    roles, stack, dispatch = _tail(graph, roles, 'rbx')
    if roles is None:
        return {'supported': False, 'reason': 'different_reverse_saved_qword_dispatch'}
    guards = [
        ('r8', None, None, []), ('r11', None, None, ['word_pointer']),
        ('rbx', None, None, ['target_add']), ('rsp', None, None, stack),
        ('rdi', None, 'key_save', []), ('rdi', 'key_restore', None, ['key_restore']),
        ('rsi', 'address_load', 'indirect_load', ['address_load']),
        ('rbp', 'indirect_load', 'indirect_store', ['indirect_load']),
        ('rbp', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, 'reverse', 'reverse_saved_qword_ss_v1', roles, guards,
        ['address_load', 'indirect_load', 'indirect_store', 'word_load', 'key_word_update'], stack)
    return _finish(proof, dispatch, '36488b2e', 'rsi')


def recognize_access(graph, mode):
    fn = {'r10_forward': recognize_r10_saved_qword, 'reverse': recognize_reverse_saved_qword}.get(mode)
    return fn(graph) if fn else {'supported': False, 'reason': 'no_reviewed_loader_bits_access_rule'}


def access_specs():
    return {
        'r10_saved_qword_ss_v1': {'operation': 'saved_read', 'operand_bytes': 0, 'value_bytes': 8,
                                'saved_adjust_bytes': 0, 'decode': r10_saved_qword_dispatch},
        'reverse_saved_qword_ss_v1': {'operation': 'saved_read', 'operand_bytes': 0, 'value_bytes': 8,
                                    'saved_adjust_bytes': 0, 'decode': reverse_saved_qword_dispatch},
    }
