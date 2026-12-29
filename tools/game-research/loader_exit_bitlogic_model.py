"""One fixed NAND64 profile with a dead BSF R11W,SP scratch interval.

The frozen NAND rule's other BSF shape remains untouched. This recognizer
accepts only all 53 original instruction/location records at 0x1982294f.
BSF's destination and scratch flags are never evaluated. A separate modular
stack fact can show the current SP is nonzero without assuming that in general.
"""
from copy import deepcopy
import hashlib

import capstone as cs
from capstone.x86 import X86_OP_MEM
from context_transport_model import register_family
from layout_transport_model import review_layout
from loader_mask_boundary_model import r10_mask_nand64_dispatch

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'exit_r10_nand64_sp_v1'
ROOT_RVA = '0x1982294f'
PROFILE = {
    'instructions': 53, 'native_bytes': 158,
    'signature': '3e793e37781d7bd401cba9a718c443bb2d6f0592a59b2185351666edd7a9730d',
    'original_bytes_sha256': '7d92136fb24a23bf5c4a3a175411efb99c0237385f136053f4acb918b796d9bf',
    'locations_sha256': 'c6036608e46bb3a659b58478f40746443e4435a0eff899b787cf3914adb3056f',
    'blocks': ['0x1982294f', '0x19846fa6', '0x198b580a'],
    'edges': [('0x198229a8', '0x19846fa6', 'direct_jump'),
              ('0x19846fdf', '0x198b580a', 'direct_jump')],
}


def source_stack_fact(S_mod16, frame_offset_from_S):
    """A congruence fact, not a native stack read or a concrete SP value."""
    if type(S_mod16) is not int or not 0 <= S_mod16 < 16 or type(frame_offset_from_S) is not int:
        raise ValueError('Expected saved-stack residue and a signed frame byte offset')
    residue = (S_mod16 + frame_offset_from_S - 8) % 16
    return {
        'S_mod16': S_mod16, 'frame_offset_from_S': frame_offset_from_S,
        'source_stack_offset_from_frame_bytes': -8, 'source_width_bits': 16,
        'source_SP_mod16': residue, 'source_nonzero_proved': residue != 0,
        'zero_source_excluded_by_low4': residue != 0,
        'limits': 'SP is the low16 of RSP after the fixed PUSH R11. A nonzero low4 excludes SP==0; zero residue does not prove SP==0. No full address or scratch BSF result is supplied.',
    }


def _profile_guard(graph):
    if graph.get('truncated') or graph.get('pending_frontier') or graph.get('root_rvas') != [ROOT_RVA]:
        return {'supported': False, 'reason': 'exit_bitlogic_bound_or_root'}
    blocks = graph.get('blocks', [])
    rows = [r for b in blocks for r in b.get('instructions', [])]
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    raw = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    if (len(rows) != PROFILE['instructions'] or len(raw) != PROFILE['native_bytes'] or
            [b['rva'] for b in blocks] != PROFILE['blocks'] or
            hashlib.sha256(text.encode()).hexdigest() != PROFILE['signature'] or
            hashlib.sha256(raw).hexdigest() != PROFILE['original_bytes_sha256'] or
            hashlib.sha256(locations.encode()).hexdigest() != PROFILE['locations_sha256']):
        return {'supported': False, 'reason': 'exit_bitlogic_profile_or_location_mismatch'}
    if [(e['from'], e['to'], e['kind']) for e in graph.get('edges', [])] != PROFILE['edges']:
        return {'supported': False, 'reason': 'exit_bitlogic_edges_mismatch'}
    if [b['stop'] for b in blocks] != ['direct_jump', 'direct_jump', 'return_target_unresolved']:
        return {'supported': False, 'reason': 'exit_bitlogic_terminal_mismatch'}
    for b in blocks:
        if not b['instructions'] or b['instructions'][0]['rva'] != b['rva']:
            return {'supported': False, 'reason': 'exit_bitlogic_block_entry_mismatch'}
        for r in b['instructions']:
            if int(r['va'], 16) != 0x180000000 + int(r['rva'], 16):
                return {'supported': False, 'reason': 'exit_bitlogic_preferred_va_mismatch'}
        for left, right in zip(b['instructions'], b['instructions'][1:]):
            if int(left['rva'], 16) + len(bytes.fromhex(left['bytes'])) != int(right['rva'], 16):
                return {'supported': False, 'reason': 'exit_bitlogic_block_not_contiguous'}
            if left['mnemonic'].startswith(('j', 'loop', 'call')) or left['mnemonic'] in ('ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer'}
    return None


def recognize_bitlogic(graph, mode):
    """Fixed original NAND/flags effects, protected key and dead SP scan."""
    if mode != 'r10_forward':
        return {'supported': False, 'reason': 'different_exit_bitlogic_layout'}
    invalid = _profile_guard(graph)
    if invalid:
        return invalid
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
        ('key_save', 'push', 'r11'), ('scratch_scan', 'bsf', 'r11w, sp'),
        ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rcx, ecx'),
        ('target_add', 'add', 'rdi, rcx'),
        ('dispatch_push', 'push', 'rdi'), ('dispatch', 'ret', ''),
    ]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r9', None, None, []), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('rsp', None, None, stack),
        ('r11', None, 'key_save', []), ('r11', 'key_restore', None, ['key_restore']),
        ('rsi', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rbx', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('rcx', 'word_load', 'target_add',
         [label for label, _, _ in roles if label.startswith('word_') and label != 'word_pointer']),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
                          stack, flags_pairs=[('value_logic', 'flags_save')])
    if not proof['supported']:
        return proof
    rows = [r for b in graph['blocks'] for r in b['instructions']]
    p = proof['checkpoints']
    save, scan, update, restore = [p[k]['index'] for k in ('key_save', 'scratch_scan', 'key_word_update', 'key_restore')]
    if not (save < scan and scan + 1 == update < restore):
        return {'supported': False, 'reason': 'exit_bitlogic_scratch_span_mismatch'}
    if (p['scratch_scan']['instruction']['bytes'], p['key_save']['instruction']['bytes'],
            p['key_restore']['instruction']['bytes']) != ('66440fbcdc', '4153', '415b'):
        return {'supported': False, 'reason': 'exit_bitlogic_scan_or_stack_encoding'}
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    native = [next(decoder.disasm(bytes.fromhex(r['bytes']), int(r['rva'], 16))) for r in rows]
    # The whole profile and the ordinary guards already protect RSP/source/
    # saved/target/decoded ECX. Explicitly bound every remaining scratch write.
    scratch_writes = []
    for i in range(save + 1, restore):
        ins = native[i]
        reads = {register_family(ins.reg_name(n)) for n in ins.regs_access()[0]}
        writes = {register_family(ins.reg_name(n)) for n in ins.regs_access()[1]}
        if i == update:
            if writes - {'rflags', 'eflags'} or reads - {'rsp', 'rcx'}:
                return {'supported': False, 'reason': 'exit_bitlogic_saved_key_sink_mismatch'}
            continue
        if writes - {'r11', 'rflags', 'eflags'} or any(o.type == X86_OP_MEM for o in ins.operands):
            return {'supported': False, 'reason': 'exit_bitlogic_scratch_escapes'}
        if ins.group(cs.CS_GRP_JUMP) or ins.group(cs.CS_GRP_CALL) or ins.group(cs.CS_GRP_RET):
            return {'supported': False, 'reason': 'exit_bitlogic_scratch_control_sink'}
        scratch_writes.append({'instruction': rows[i], 'capstone_read_families': sorted(reads), 'capstone_write_families': sorted(writes)})
    scan_reads = {register_family(native[scan].reg_name(n)) for n in native[scan].regs_access()[0]}
    if scan_reads != {'rsp'}:
        return {'supported': False, 'reason': 'exit_bitlogic_scan_source_mismatch'}
    # BSF flags have no reader before the immediately following independent
    # DWORD XOR. The latter defines the CF used by scratch-only SBB R11,RBX.
    if rows[update]['bytes'] != '310c24':
        return {'supported': False, 'reason': 'exit_bitlogic_flags_kill_encoding'}
    proof.update(
        mode=mode, dispatch_form='push_rdi_ret', operand_bytes=0, value_bytes=8,
        saved_adjust_bytes=0, source_advance_bytes=4, boolean_operation='nand64',
        source_register='r10', saved_cursor_register='r9', key_register='r11', target_register='rdi',
        profile_kind='whole_fixed_native_instruction_and_location_signature',
        original_sha256=ORIGINAL_SHA256, profile=deepcopy(PROFILE),
        conditional_undefined_scratch_results=[{
            'instruction': p['scratch_scan']['instruction'],
            'undefined_when': '(RSP & 0xffff) == 0', 'destination_register': 'r11w',
            'destination_result': 'not evaluated',
            'source_value': 'low16 of RSP after PUSH R11; no concrete SP value supplied',
            'source_stack_position': {'base': 'current_frame', 'offset_bytes': -8, 'source_bits': 16},
            'source_nonzero_required_for_named_effect': False,
            'source_nonzero_conditional_theorem': 'If S mod16=0 and F mod16=0, SP mod16=8, hence SP!=0. Other residues remain unspecified; zero residue does not prove zero SP.',
            'full_overwrite': p['key_restore']['instruction'],
            'scratch_interval': scratch_writes,
            'scratch_metadata_limits': 'Family sets are Capstone regs_access metadata, not a complete architectural flag-use specification. In particular RCR reads CF even when absent there; that RCR precedes the BSF. The BSF is immediately followed by independent XOR, so its flags have no reader before replacement.',
            'scratch_flags_overwrite': p['key_word_update']['instruction'],
            'saved_value_flags_precede_scan': p['flags_save']['instruction'],
            'protected_sinks': ['r9 saved cursor', 'r10 source cursor', 'rdi target', 'rsp', 'decoded ECX', 'saved key word except independent DWORD XOR'],
            'limits': 'R11 scratch is discarded by POP R11; BSF flags are replaced by the next DWORD XOR before any flag read. No general SP nonzero assumption or scratch result evaluation is needed.',
        }],
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'runtime target address',
                               'basis': 'PUSH/XOR DWORD/POP updates only key low32; terminal PUSH RDI/RET then leaves target at frame-8.'},
        repair_review={'required': False, 'reason': 'Fixed direct chain and exact PUSH RDI/RET; no geometry branch.'},
        flags_effect='The OR following two NOTs supplies NAND64 logical flags to PUSHFQ before the scratch interval. Full flags remain symbolic. Later scratch flags do not affect saved flags or decoder/key/target values.',
        limits='Exact original NAND64 profile and a discarded SP bit-scan scratch interval. No native execution, arbitrary CPU emulation, live SP sampling or gameplay interpretation.',
    )
    return proof


def bitlogic_specs():
    return {RECIPE: {'operation': 'nand', 'operand_bytes': 0, 'value_bytes': 8,
                     'saved_adjust_bytes': 0, 'decode': r10_mask_nand64_dispatch}}
