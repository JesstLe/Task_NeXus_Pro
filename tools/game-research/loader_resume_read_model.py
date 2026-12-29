"""Reviewed R10 saved-DWORD read ending in JMP RDI.

The original reviewed root is RVA 0x197f7647. Its relative decoder is the
same as Phase31's r10_saved_dword_read_v2; its terminal dispatch and frame-8
residual differ. Only four addressed bytes are read and stored. A zero DWORD
does not establish that an adjacent DWORD or the containing QWORD is zero.
No native execution, process-memory access, or general interpreter is used.
"""
from layout_transport_model import review_layout
from loader_consumers_model import r10_read32_dispatch


READ_ROLES = [
    ('address_load', 'mov', 'rdx, qword ptr [r9]'),
    ('indirect_load', 'mov', 'ebx, dword ptr [rdx]'),
    ('saved_advance', 'add', 'r9, 4'),
    ('result_store', 'mov', 'dword ptr [r9], ebx'),
    ('word_load', 'mov', 'ecx, dword ptr [r10]'),
    ('word_pointer', 'add', 'r10, 4'),
    ('word_xor', 'xor', 'ecx, r11d'),
    ('word_xor2', 'xor', 'ecx, 0x4c4c515b'),
    ('word_not', 'not', 'ecx'),
    ('word_swap1', 'bswap', 'ecx'),
    ('word_ror', 'ror', 'ecx, 1'),
    ('word_add', 'add', 'ecx, 0x588c464f'),
    ('word_swap2', 'bswap', 'ecx'),
    ('key_save', 'push', 'r11'),
    ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
    ('key_restore', 'pop', 'r11'),
    ('word_sign', 'movsxd', 'rcx, ecx'),
    ('target_add', 'add', 'rdi, rcx'),
    ('dispatch', 'jmp', 'rdi'),
]


def recognize_read(graph, mode):
    """Recognize this JMP-only effect shape with guarded value live ranges."""
    if mode != 'r10_forward':
        return {'supported': False, 'reason': 'different_resume_read_layout'}
    for block in graph.get('blocks', []):
        for row in block.get('instructions', [])[:-1]:
            mnemonic = row.get('mnemonic', '')
            if mnemonic.startswith(('j', 'loop')) or mnemonic in (
                    'ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer',
                        'rva': row.get('rva')}
    stack = ['key_save', 'key_restore']
    guards = [
        ('r9', None, None, ['saved_advance']),
        ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']),
        ('rsp', None, None, stack),
        ('r11', None, 'key_save', []),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rdx', 'address_load', 'indirect_load', ['address_load']),
        ('rbx', 'indirect_load', 'result_store', ['indirect_load']),
        ('rcx', 'word_load', 'target_add',
         [label for label, _, _ in READ_ROLES
          if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(
        graph, mode, 'r10_saved_dword_read_jmp_v1', READ_ROLES, guards,
        ['address_load', 'indirect_load', 'result_store', 'word_load',
         'key_word_update'], stack)
    if proof['supported']:
        proof.update(
            dispatch_form='jmp_rdi', indirect_read_bytes=4,
            operand_bytes=0, value_bytes=4, saved_advance_bytes=4,
            source_advance_bytes=4,
            value_effect='Read a full QWORD pointer at old saved; read exactly DWORD at that pointer; advance saved by four and store exactly DWORD. Adjacent bytes retain their previous values.',
            key_effect='PUSH R11 saves the full key; XOR DWORD [RSP],ECX changes only low32; POP R11 restores high32 unchanged. Intervening R11 scratch writes do not affect the saved key.',
            decoder_effect='Reuse the frozen Phase31 r10_read32_dispatch pure decoder; arithmetic is modulo 2^32 and the target delta is sign-extended.',
            flags_effect='No value flags are saved and no conditional branch is selected by this rule.',
            dispatch_stack_effect={
                'net_rsp_adjust_bytes': 0,
                'final_frame_minus_8': 'updated rolling key',
                'basis': 'PUSH/XOR DWORD/POP leaves the updated key at frame-8; terminal JMP RDI does not overwrite it with a target address.',
            },
        )
    return proof


def read_specs():
    return {
        'r10_saved_dword_read_jmp_v1': {
            'operation': 'saved_read32', 'operand_bytes': 0, 'value_bytes': 4,
            'decode': r10_read32_dispatch,
        },
    }
