"""Fixed callback-return tail for the two frozen U!=0/V!=1 states.

Only the old immutable instruction signature and POP order are reused. The
old U==0 result is not invoked: each new case supplies its own saved bytes,
notification, U/V conditions and ADD64 flags provenance. No native execution,
process memory access, DLL loading or original caller-address recovery occurs.
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / 'python'))
import capstone as cs

from layout_transport_model import reviewed_write_families
from loader_masks_return_model import SIGNATURE, POP_ORDER
from stack_logic_model import term
from word_trace_memory import WordTraceMemory

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
ORIGINAL_BYTES_SHA256 = 'b31e94be1a36537460f61d20ed0ca136921d0179c08c2d7308b54c7eb6c1bd0f'
LOCATIONS_SHA256 = '8f3d87687b9638314c000301faf661149544c858322a8f14fd9cefcc58db7201'
BLOCKS = ['0x198be7f7', '0x1980622b']
EDGES = [('0x198be857', '0x1980622b', 'direct_jump')]
EXPECTED_FRONTIER = {
    'handler_rva': '0x198be7f7', 'source_cursor_rva': '0x18e32c39',
    'rolling_key_hex': '0x1670e88bb',
    'saved_cursor_offset_from_S': 24, 'frame_offset_from_S': -448,
}


def _reject(reason, **detail):
    return {'supported': False, 'reason': reason, **detail}


def _context(case):
    reason = case.get('constraints', {}).get('reason')
    condition = case.get('condition', {})
    split = condition.get('v_split', {})
    if (reason not in (2, 3) or case.get('id') != f'dll-{reason}-unonzero-vne1' or
            case.get('mode') != 'rdi_reverse' or case.get('S_mod16') != 0 or
            condition.get('U_condition') != 'U!=0' or condition.get('predicate_bit') != 0 or
            condition.get('predicate', {}).get('kind') != 'zero_test_u64' or
            split.get('operator') != 'ne' or split.get('value_u32') != 1 or
            split.get('required_predicate_bit') != 1 or
            case.get('frontier', {}).get('state') != EXPECTED_FRONTIER):
        return _reject('callbacks_return_context_not_reviewed')
    steps = case.get('steps', [])
    if len(steps) != 54 or [s.get('step') for s in steps] != list(range(54)):
        return _reject('callbacks_return_parent_steps_not_reviewed')
    if (case.get('initial', {}).get('state') != steps[0]['input_state'] or
            any(a['output_state'] != b['input_state'] for a, b in zip(steps, steps[1:])) or
            steps[-1]['output_state'] != EXPECTED_FRONTIER):
        return _reject('callbacks_return_parent_state_chain_mismatch')
    definition = case.get('symbol_definitions', {}).get(split.get('symbol'))
    if (not definition or definition.get('kind') != 'conditional_dword_read' or
            definition.get('record', {}).get('bytes') != 4 or
            definition['record'].get('actual_data_read') is not False or
            'known_stack_before_read' not in definition['record']):
        return _reject('callbacks_return_V_alias_definition_not_preserved')
    return None


def _profile(graph):
    if (graph.get('root_rvas') != ['0x198be7f7'] or graph.get('truncated') or
            graph.get('pending_frontier')):
        return None, _reject('different_callbacks_return_root_or_bound')
    blocks = graph.get('blocks', [])
    rows = [row for b in blocks for row in b.get('instructions', [])]
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    native = b''.join(bytes.fromhex(row['bytes']) for row in rows)
    if (len(rows) != 38 or len(native) != 102 or
            hashlib.sha256(text.encode()).hexdigest() != SIGNATURE or
            hashlib.sha256(native).hexdigest() != ORIGINAL_BYTES_SHA256 or
            hashlib.sha256(locations.encode()).hexdigest() != LOCATIONS_SHA256):
        return None, _reject('callbacks_return_profile_or_location_mismatch')
    if ([b['rva'] for b in blocks] != BLOCKS or
            [b['stop'] for b in blocks] != ['direct_jump', 'return_target_unresolved'] or
            [(e['from'], e['to'], e['kind']) for e in graph.get('edges', [])] != EDGES):
        return None, _reject('callbacks_return_edges_mismatch')
    for block in blocks:
        rows_here = block['instructions']
        if not rows_here or rows_here[0]['rva'] != block['rva']:
            return None, _reject('callbacks_return_block_entry_mismatch')
        for row in rows_here:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return None, _reject('callbacks_return_preferred_va_mismatch')
        for a, b in zip(rows_here, rows_here[1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return None, _reject('callbacks_return_block_not_contiguous')
            if a['mnemonic'].startswith(('j', 'loop', 'call')) or a['mnemonic'] in ('ret', 'retf', 'iret', 'iretd', 'iretq'):
                return None, _reject('internal_block_control_transfer')
    return rows, None


def _effect(row, offset, purpose):
    found = [e for e in row['effects'] if (e['offset_from_S'], e['bytes'], e.get('purpose')) == (offset, 8, purpose)]
    return found[0] if len(found) == 1 else None


def _no_overwrite(steps, start, end):
    checked = []
    for row in steps:
        if row.get('memory_copy') or row.get('frame_repair'):
            return None
        effects = row['effects'] + row.get('post_copy_effects', [])
        if any(e['offset_from_S'] < end and e['offset_from_S'] + e['bytes'] > start for e in effects):
            return None
        checked.append({'step': row['step'], 'recipe': row['recipe'], 'effects_checked': len(effects)})
    return checked


def _flags_provenance(case, value):
    symbol = f'pushfq_after_add64(phase36_{case["id"]}_step30)'
    definition = case['symbol_definitions'].get(symbol)
    operands = [{'op': 'address', 'base': 'saved_stack_base', 'offset_bytes': 80},
                {'op': 'const', 'hex': '0x40'}]
    address_result = {'op': 'address', 'base': 'saved_stack_base', 'offset_bytes': 144}
    if (not definition or definition.get('kind') != 'addition_flags' or definition.get('bits') != 64 or
            definition.get('operand_terms') != operands or definition.get('record') != value or
            value.get('symbol') != symbol or value.get('source') != 'pushfq_after_add64' or
            value.get('arithmetic_width_bits') != 64 or value.get('result_term') != address_result):
        return None
    writer, transport, restore = [case['steps'][i] for i in (30, 31, 48)]
    generated = _effect(writer, 64, 'add64_flags')
    frame_copy = _effect(transport, -336, 'frame_transport_8B')
    slot_copy = _effect(restore, 64, 'frame_value_push')
    if (writer['recipe'] != 'rdi_add64_flags_v1' or writer['named_operation'] != 'add' or
            not generated or generated['value'] != value or
            [(v['offset_from_S'], v['bytes'], v['purpose']) for v in writer['value_reads']] !=
            [(64, 8, 'binary_left'), (72, 8, 'binary_right')] or
            [term(v['value']) for v in writer['value_reads']] != operands or
            transport['recipe'] != 'rdi_context_qword_v1' or not frame_copy or frame_copy['value'] != value or
            [(v['offset_from_S'], v['bytes'], v['purpose'], v['value']) for v in transport['value_reads']] !=
            [(64, 8, 'saved_value', value)] or
            restore['recipe'] != 'rdi_frame_qword_v1' or not slot_copy or slot_copy['value'] != value or
            [(v['offset_from_S'], v['bytes'], v['purpose'], v['value']) for v in restore['value_reads']] !=
            [(-336, 8, 'frame_value', value)]):
        return None
    frame_checks = _no_overwrite(case['steps'][32:48], -336, -328)
    final_checks = _no_overwrite(case['steps'][49:], 64, 72)
    if frame_checks is None or final_checks is None:
        return None
    return {'flags_symbol': symbol, 'source_definition': deepcopy(definition),
            'writer_step': 30, 'writer_handler_file': writer['handler_file'],
            'writer_handler_sha256': writer['handler_sha256'], 'writer_reads': deepcopy(writer['value_reads']),
            'writer_effect': deepcopy(generated), 'transport_step': 31, 'transport_effect': deepcopy(frame_copy),
            'restore_step': 48, 'restore_reads': deepcopy(restore['value_reads']), 'restore_effect': deepcopy(slot_copy),
            'frame_copy_no_overlap_checks': frame_checks, 'restored_slot_no_overlap_checks': final_checks,
            'operand_units': 'S-relative addresses and byte offsets; 0x40 is64 bytes, not a time or gameplay-frame value.',
            'limits': 'PUSHFQ belongs to the new ADD64(S+80,0x40) operation, then an exact QWORD copy through F+112=S-336. It is not the original entry RFLAGS snapshot.'}


def review_return(graph, case):
    """Audit the two individual callback contexts without the old U==0 claim."""
    invalid = _context(case)
    if invalid:
        return invalid
    rows, invalid = _profile(graph)
    if invalid:
        return invalid
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    writes, adjustments = [], []
    for row in rows:
        decoded = list(decoder.disasm(bytes.fromhex(row['bytes']), int(row['rva'], 16)))
        if len(decoded) != 1 or (decoded[0].size, decoded[0].mnemonic, decoded[0].op_str) != (
                len(bytes.fromhex(row['bytes'])), row['mnemonic'], row['operands']):
            return _reject('callbacks_return_text_bytes_mismatch')
        families, adjustment = reviewed_write_families(decoded[0], decoder)
        writes.append(families)
        if adjustment:
            adjustments.append(adjustment)
    pops = [(i, 'rflags' if row['mnemonic'] == 'popfq' else row['operands'])
            for i, row in enumerate(rows) if row['mnemonic'] in ('pop', 'popfq')]
    if ([reg for _, reg in pops] != POP_ORDER or
            (rows[0]['mnemonic'], rows[0]['operands']) != ('mov', 'rsp, r8') or
            (rows[-1]['rva'], rows[-1]['mnemonic'], rows[-1]['operands']) != ('0x1980622b', 'ret', '')):
        return _reject('callbacks_return_pop_sequence_mismatch')
    rsp_writes = [0] + [i for i, _ in pops] + [len(rows) - 1]
    if [i for i, families in enumerate(writes) if 'rsp' in families] != rsp_writes:
        return _reject('callbacks_return_rsp_write_mismatch')
    memory = WordTraceMemory.from_dump('saved_stack_base', case['final_memory'])
    reads = []
    for ordinal, (index, register) in enumerate(pops):
        offset = 24 + ordinal * 8
        value = memory.get(offset, 8)
        if value is None:
            return _reject('callbacks_return_saved_bytes_unknown', offset_from_S=offset)
        families = {'rflags', 'eflags'} if register == 'rflags' else {register}
        later = [rows[i]['rva'] for i in range(index + 1, len(rows)) if families & writes[i]]
        if later:
            return _reject('callbacks_return_restored_family_clobbered', register=register, later_writes=later)
        reads.append({'register': register, 'instruction': deepcopy(rows[index]),
                      'offset_from_S': offset, 'bytes': 8, 'value': deepcopy(value),
                      'is_last_write_to_family': True, 'later_family_write_rvas': []})
    by_reg = {r['register']: r for r in reads}
    expected_rcx = {'op': 'add', 'args': [{'op': 'const', 'hex': '0x180000000'},
                                        {'op': 'opaque', 'symbol': 'DIR64_load_delta'}]}
    expected_rdx = {'op': 'or', 'args': [
        {'op': 'and', 'args': [{'op': 'const', 'hex': '0xffffffff00000000'},
                              {'op': 'opaque', 'symbol': 'upper32(snapshot(rdx@0x197c549a))'}]},
        {'op': 'const', 'hex': hex(case['constraints']['reason'])}]}
    if (term(by_reg['rax']['value']) != case['condition']['predicate']['input_term'] or
            term(by_reg['rcx']['value']) != expected_rcx or term(by_reg['rdx']['value']) != expected_rdx or
            term(by_reg['r8']['value']) != {'op': 'opaque', 'symbol': 'entry_lpvReserved'}):
        return _reject('callbacks_return_case_loader_bindings_not_proved')
    flags = _flags_provenance(case, by_reg['rflags']['value'])
    if flags is None:
        return _reject('callbacks_return_new_flags_provenance_not_proved')
    return_value = memory.get(152, 8)
    if return_value is not None:
        return _reject('callbacks_return_unknown_target_scope_changed')
    unknown_result = next(row for row in rows if row['rva'] == '0x198be853')
    if unknown_result['bytes'] != '660fcd':
        return _reject('callbacks_return_undefined_scratch_encoding_changed')
    return {
        'supported': True, 'kind': 'conditional_native_callback_return_v1',
        'case_id': case['id'], 'reason': case['constraints']['reason'], 'condition': deepcopy(case['condition']),
        'instructions': 38, 'native_bytes': 102, 'signature': SIGNATURE,
        'original_bytes_sha256': ORIGINAL_BYTES_SHA256, 'locations_sha256': LOCATIONS_SHA256,
        'original_sha256': ORIGINAL_SHA256,
        'legacy_profile_reuse': {'helper': 'loader_masks_return_model.py',
                                 'reused': ['SIGNATURE', 'POP_ORDER'],
                                 'legacy_U_zero_conclusion_reused': False},
        'caller_verification_requirements': [
            'Verify original whole-DLL SHA256 and map every original instruction RVA/file offset/raw byte independently.',
            'Verify the frozen per-case parent/hash closure, all54 named-effect steps and its final saved bytes/definitions.',
            'Keep U!=0/V!=1 and read-before V aliases; do not assign a concrete U or copy reason2 bindings into reason3.',
        ],
        'source_register': 'r8', 'stack_assignment': deepcopy(rows[0]),
        'saved_start_offset_from_S': 24, 'pop_count': 16, 'gpr_pop_count': 15,
        'pop_reads': reads, 'rsp_write_rvas': [rows[i]['rva'] for i in rsp_writes],
        'implicit_definition_adjustments': adjustments,
        'restored_loader_values': {name: deepcopy(by_reg[name]['value']) for name in ('rcx', 'rdx', 'r8')},
        'restored_rax': {'term': deepcopy(term(by_reg['rax']['value'])),
                         'conditional_nonzero_u64': True, 'actual_value_acquired': False,
                         'low32_value_known': False, 'low32_nonzero_proved': False,
                         'BOOL32_success_observed': False,
                         'basis': 'U!=0 constrains the complete64bit snapshot only. It does not imply low32(U)!=0; interpreting a standard BOOL32 result cannot establish success from this condition.'},
        'flags_restore': {'instruction': deepcopy(by_reg['rflags']['instruction']),
                          'source_offset_from_S': 64, **flags,
                          'arithmetic_bits_restored': ['CF', 'PF', 'AF', 'ZF', 'SF', 'OF'],
                          'later_arithmetic_flags_writes': [],
                          'whole_flags_assigned': False,
                          'popfq_limits': 'POPFQ has no later arithmetic-flags writer in this fixed tail. Privileged/reserved/IF/IOPL/RF/VM behavior is not unrestricted whole-word assignment; normal completion and privilege remain conditions.'},
        'undefined_scratch': {'instruction': deepcopy(unknown_result),
                              'destination_result': 'undefined; not evaluated',
                              'full_kill': deepcopy(by_reg['rbp']['instruction']),
                              'limits': 'BSWAP BP does not produce a modeled value; the subsequent POP RBP overwrites the entire family before RET.'},
        'return_instruction': deepcopy(rows[-1]),
        'return_slot_offset_from_S': 152, 'return_address_value': None,
        'entry_rsp_offset_from_S': 152, 'post_ret_rsp_offset_from_S': 160,
        'original_entry_caller_target_preservation_proved': False,
        'entry_caller_target_observed': False, 'native_tail_executed': False,
        'additional_named_steps': 0,
        'limits': 'A new conditional audit of the immutable tail in two different U!=0 contexts. The RET slot coincides with inherited entry_RSP but is unknown, with no ancestor no-overwrite proof of its original contents. No live return, BOOL success, gameplay method/window or performance claim follows.',
    }
