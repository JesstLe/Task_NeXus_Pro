"""One fixed SS QWORD read with a dead BSWAP-DX/XADD scratch interval.

This is deliberately separate from the frozen immediate-kill recognizer.
Only the complete original 39-instruction profile at RVA 0x19821a82 is
accepted. It does not evaluate the undefined DX value or any native state.
The caller still has to prove an S-relative pointer and eight known bytes.
"""
import hashlib
from copy import deepcopy

import capstone as cs
from capstone.x86 import (X86_OP_MEM, X86_EFLAGS_MODIFY_CF, X86_EFLAGS_MODIFY_PF,
                          X86_EFLAGS_MODIFY_AF, X86_EFLAGS_MODIFY_ZF,
                          X86_EFLAGS_MODIFY_SF, X86_EFLAGS_MODIFY_OF)
from context_transport_model import register_family
from layout_transport_model import review_layout
from loader_bits_access_model import r10_saved_qword_dispatch

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'handoff_r10_saved_qword_ss_v1'
ROOT_RVA = '0x19821a82'
PROFILE = {
    'instructions': 39, 'native_bytes': 126,
    'signature': '15fefa58788db5f1cc2cbc7b192766f3e2833caa9a3ed0e6fc14d1c9e7449fe9',
    'original_bytes_sha256': '77e65eaeb76a07d25f8bc02713138945a97fe5a400e7c69a4d79fff0b953b450',
    'locations_sha256': '50cb5b1c554bdae4d1a96e8481869c7d7ca3e57cc1eaa08dd63b0f4f853a37ce',
    'blocks': ['0x19821a82', '0x197a9888', '0x198512d0'],
    'edges': [('0x19821a8f', '0x197a9888', 'direct_jump'),
              ('0x197a98aa', '0x198512d0', 'direct_jump')],
}
ARITHMETIC_FLAGS_MODIFIED = (X86_EFLAGS_MODIFY_CF | X86_EFLAGS_MODIFY_PF |
                             X86_EFLAGS_MODIFY_AF | X86_EFLAGS_MODIFY_ZF |
                             X86_EFLAGS_MODIFY_SF | X86_EFLAGS_MODIFY_OF)


def _profile_guard(graph):
    if graph.get('truncated') or graph.get('pending_frontier') or graph.get('root_rvas') != [ROOT_RVA]:
        return {'supported': False, 'reason': 'handoff_access_bound_or_root'}
    blocks = graph.get('blocks', [])
    rows = [row for block in blocks for row in block.get('instructions', [])]
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    code = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    if (len(rows) != PROFILE['instructions'] or len(code) != PROFILE['native_bytes'] or
            [b['rva'] for b in blocks] != PROFILE['blocks'] or
            hashlib.sha256(text.encode()).hexdigest() != PROFILE['signature'] or
            hashlib.sha256(code).hexdigest() != PROFILE['original_bytes_sha256'] or
            hashlib.sha256(locations.encode()).hexdigest() != PROFILE['locations_sha256']):
        return {'supported': False, 'reason': 'handoff_access_profile_or_location_mismatch'}
    if [(e['from'], e['to'], e['kind']) for e in graph.get('edges', [])] != PROFILE['edges']:
        return {'supported': False, 'reason': 'handoff_access_edges_mismatch'}
    if [b['stop'] for b in blocks] != ['direct_jump', 'direct_jump', 'return_target_unresolved']:
        return {'supported': False, 'reason': 'handoff_access_terminal_mismatch'}
    for block in blocks:
        if not block['instructions'] or block['instructions'][0]['rva'] != block['rva']:
            return {'supported': False, 'reason': 'handoff_access_block_entry_mismatch'}
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'handoff_access_preferred_va_mismatch'}
        for left, right in zip(block['instructions'], block['instructions'][1:]):
            if int(left['rva'], 16) + len(bytes.fromhex(left['bytes'])) != int(right['rva'], 16):
                return {'supported': False, 'reason': 'handoff_access_block_not_contiguous'}
            if left['mnemonic'].startswith(('j', 'loop', 'call')) or left['mnemonic'] in ('ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer'}
    return None


def recognize_access(graph, mode):
    """Recognize the fixed profile, then prove data and flags leave no sink."""
    if mode != 'r10_forward':
        return {'supported': False, 'reason': 'different_handoff_access_layout'}
    invalid = _profile_guard(graph)
    if invalid:
        return invalid
    roles = [
        ('address_load', 'mov', 'r8, qword ptr [r9]'),
        ('indirect_load', 'mov', 'rdx, qword ptr ss:[r8]'),
        ('indirect_store', 'mov', 'qword ptr [r9], rdx'),
        ('undefined_bswap', 'bswap', 'dx'), ('undefined_xadd', 'xadd', 'dh, dl'),
        ('word_load', 'mov', 'edx, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'edx, r11d'),
        ('word_swap', 'bswap', 'edx'), ('word_neg', 'neg', 'edx'),
        ('word_xor2', 'xor', 'edx, 0x60fb35f1'),
        ('word_add', 'add', 'edx, 0x7bf11c24'), ('word_ror', 'ror', 'edx, 3'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], edx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rdx, edx'),
        ('target_add', 'add', 'rdi, rdx'),
        ('dispatch_push', 'push', 'rdi'), ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r9', None, None, []), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('r8', 'address_load', 'indirect_load', ['address_load']),
        ('rdx', 'indirect_load', 'indirect_store', ['indirect_load']),
        ('rdx', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['address_load', 'indirect_load', 'indirect_store', 'word_load', 'key_word_update'], stack)
    if not proof['supported']:
        return proof
    rows = [r for b in graph['blocks'] for r in b['instructions']]
    points = proof['checkpoints']
    indexes = [points[k]['index'] for k in ('indirect_store', 'undefined_bswap', 'undefined_xadd', 'word_load', 'word_pointer')]
    if indexes != list(range(indexes[0], indexes[0] + 5)):
        return {'supported': False, 'reason': 'handoff_access_dead_span_not_exact'}
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    decoded = {r['rva']: next(decoder.disasm(bytes.fromhex(r['bytes']), int(r['rva'], 16))) for r in rows}
    xadd = decoded[points['undefined_xadd']['instruction']['rva']]
    reads, writes = xadd.regs_access()
    read_families = {register_family(xadd.reg_name(n)) for n in reads}
    write_families = {register_family(xadd.reg_name(n)) for n in writes}
    # Capstone 5.0.7 omits RFLAGS from XADD.regs_access(), but its eflags
    # metadata independently records all six arithmetic-flag modifications.
    if (read_families != {'rdx'} or write_families != {'rdx'} or
            xadd.eflags != ARITHMETIC_FLAGS_MODIFIED or
            any(o.type == X86_OP_MEM for o in xadd.operands)):
        return {'supported': False, 'reason': 'handoff_access_xadd_effect_mismatch'}
    # After XADD only the EDX load occurs before ADD R10,4 replaces arithmetic
    # flags. Neither instruction reads flags; the load address is R10, not DX.
    for label in ('word_load', 'word_pointer'):
        ins = decoded[points[label]['instruction']['rva']]
        read_names = {register_family(ins.reg_name(n)) for n in ins.regs_access()[0]}
        if read_names != {'r10'}:
            return {'supported': False, 'reason': 'handoff_access_scratch_flag_or_data_sink'}
    if decoded[points['word_pointer']['instruction']['rva']].eflags != ARITHMETIC_FLAGS_MODIFIED:
        return {'supported': False, 'reason': 'handoff_access_arithmetic_flags_kill_mismatch'}
    indirect = points['indirect_load']['instruction']
    if indirect['bytes'] != '36498b10' or points['word_load']['instruction']['bytes'] != '418b12':
        return {'supported': False, 'reason': 'handoff_access_address_or_kill_encoding'}
    dead = {
        'instruction': points['undefined_bswap']['instruction'],
        'written_register': 'dx', 'destination_result': 'undefined; never evaluated',
        'partial_scratch_use': points['undefined_xadd']['instruction'],
        'partial_scratch_read_families': sorted(read_families),
        'partial_scratch_write_families': ['rdx', 'rflags'],
        'capstone_partial_scratch_regs_access_writes': sorted(write_families),
        'capstone_partial_scratch_eflags_mask': hex(xadd.eflags),
        'capstone_metadata_boundary': 'BSWAP DX has empty regs_access; XADD DH,DL omits RFLAGS from regs_access but eflags=0x3f records all six arithmetic writes. The exact interval is reviewed separately; frozen family-write helpers are unchanged.',
        'full_rdx_kill': points['word_load']['instruction'],
        'full_kill_semantics': 'MOV EDX,[R10] defines low32 from the encoded DWORD and zeroes high32.',
        'stored_qword_precedes_undefined_result': points['indirect_store']['instruction'],
        'arithmetic_flags_first_full_overwrite': points['word_pointer']['instruction'],
        'decoder_flags_independent_write': points['word_xor']['instruction'],
        'no_memory_or_control_sink_before_full_data_kill': True,
        'no_flags_read_before_arithmetic_flags_kill': True,
        'limits': 'Only this fixed register-only XADD interval is reviewed. No concrete DX/DH/DL or scratch flags are inferred.',
    }
    proof.update(
        mode=mode, dispatch_form='push_rdi_ret', operand_bytes=0, value_bytes=8,
        indirect_read_bytes=8, saved_adjust_bytes=0, source_advance_bytes=4,
        source_register='r10', saved_cursor_register='r9', key_register='r11', target_register='rdi',
        profile_kind='whole_fixed_native_instruction_and_location_signature',
        original_sha256=ORIGINAL_SHA256, profile=deepcopy(PROFILE),
        undefined_scratch_results=[dead],
        source_memory_requirement='Exactly eight previously represented S-relative bytes at the full saved QWORD pointer; otherwise stop.',
        segment_review={'instruction': indirect, 'literal_segment_prefix_hex': '36', 'segment': 'SS',
                        'address_register': 'r8', 'address_bits': 64, 'operand_bits': 64,
                        'assumption': 'Long mode, flat addressing, separate image/stack domains and normal completion; no FS/GS base or address-size override.'},
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'runtime target address',
                               'basis': 'PUSH/XOR DWORD/POP updates only key low32; terminal PUSH RDI/RET overwrites that residual with the target.'},
        flags_effect='No PUSHFQ/POPFQ or conditional branch consumes the scratch flags. XADD arithmetic flags are overwritten before any flag read; later decoder XOR writes its own flags.',
        repair_review={'required': False, 'reason': 'Fixed direct chain and exact PUSH RDI/RET; no geometry branch.'},
        limits='One fixed original profile, guarded value/key/source effects and a dead scratch interval. No general undefined-value propagation, native execution, arbitrary memory read or gameplay interpretation.',
    )
    return proof


def access_specs():
    return {RECIPE: {'operation': 'saved_read', 'operand_bytes': 0, 'value_bytes': 8,
                     'saved_adjust_bytes': 0, 'decode': r10_saved_qword_dispatch}}
