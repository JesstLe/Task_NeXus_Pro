"""Fixed Phase35 native handoff tail, separate from named-effect steps.

This pure audit consumes a frozen case and its exact original graph. It does
not execute RET, acquire U/V, load a DLL, or recover bytes at the destination.
The caller must independently verify the full source DLL hash, every original
instruction/file offset, the frozen parent and the PE mapping of the target.
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / 'python'))
import capstone as cs

from layout_transport_model import reviewed_write_families
from stack_logic_model import term
from word_trace_memory import WordTraceMemory

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
SIGNATURE = '9c64526493445655b6fa1b5d36b8ac37e5851d6a4dcb7e0da94df1d3aeb255cb'
ORIGINAL_BYTES_SHA256 = 'b2cfc65910dd4d86be8b912f2cf7ecdc624448c0e704f69238791466bf279422'
LOCATIONS_SHA256 = 'eebc6b82bfc91ea28cbdf5753613e303c98fe6eb50c8f54c5d7e910cbc6fe751'
BLOCKS = ['0x197c679a', '0x19865c3a', '0x197a174d']
EDGES = [('0x197c67ea', '0x19865c3a', 'direct_jump'),
         ('0x19865c44', '0x197a174d', 'direct_jump')]
POP_ORDER = ['r10', 'rsi', 'rbx', 'rflags', 'rdi', 'r14', 'r12', 'r15',
             'r13', 'rdx', 'rcx', 'r11', 'r9', 'r8', 'rbp', 'rax']
EXPECTED_FRONTIER = {
    'handler_rva': '0x197c679a', 'source_cursor_rva': '0x18e7e095',
    'rolling_key_hex': '0x17f75284a',
    'saved_cursor_offset_from_S': -64, 'frame_offset_from_S': -448,
}
IMAGE_BASE = 0x180000000
TARGET_RVA = 0x96a854
PREFERRED_TARGET = IMAGE_BASE + TARGET_RVA
TARGET_TERM = {'op': 'add', 'args': [
    {'op': 'const', 'hex': hex(PREFERRED_TARGET)},
    {'op': 'opaque', 'symbol': 'DIR64_load_delta'},
]}
TARGET_MAPPING = {'section': '.text', 'file_backed': False,
                  'reason': 'virtual_only_no_raw_bytes'}
TARGET_SECTION = {'name': '.text', 'rva': 4096, 'virtual_size': 10246112,
                  'raw_offset': 0, 'raw_size': 0, 'characteristics': 1744830496}


def _reject(reason, **details):
    return {'supported': False, 'reason': reason, **details}


def _context(case):
    reason = case.get('constraints', {}).get('reason')
    condition = case.get('condition', {})
    split = condition.get('v_split', {})
    predicate = condition.get('predicate', {})
    if (reason not in (0, 2, 3) or case.get('id') != f'dll-{reason}-unonzero-veq1' or
            case.get('mode') != 'r10_forward' or case.get('S_mod16') != 0 or
            condition.get('U_condition') != 'U!=0' or condition.get('predicate_bit') != 0 or
            predicate.get('kind') != 'zero_test_u64' or
            split.get('operator') != 'eq' or split.get('value_u32') != 1 or
            split.get('required_predicate_bit') != 0 or
            case.get('frontier', {}).get('state') != EXPECTED_FRONTIER):
        return _reject('exit_return_context_not_reviewed')
    steps = case.get('steps', [])
    if len(steps) != 66 or [row.get('step') for row in steps] != list(range(66)):
        return _reject('exit_return_parent_step_sequence_not_reviewed')
    if (case.get('initial', {}).get('state') != steps[0]['input_state'] or
            any(a['output_state'] != b['input_state'] for a, b in zip(steps, steps[1:])) or
            steps[-1]['output_state'] != EXPECTED_FRONTIER):
        return _reject('exit_return_parent_state_chain_mismatch')
    definition = case.get('symbol_definitions', {}).get(split.get('symbol'))
    if (not definition or definition.get('kind') != 'conditional_dword_read' or
            definition.get('record', {}).get('bytes') != 4 or
            definition['record'].get('actual_data_read') is not False or
            'known_stack_before_read' not in definition['record']):
        return _reject('exit_return_V_definition_not_preserved')
    return None


def _profile(graph):
    if (graph.get('root_rvas') != ['0x197c679a'] or graph.get('truncated') or
            graph.get('pending_frontier')):
        return None, _reject('different_exit_return_root_or_bound')
    blocks = graph.get('blocks', [])
    rows = [r for block in blocks for r in block.get('instructions', [])]
    native = b''.join(bytes.fromhex(row['bytes']) for row in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    if (len(rows) != 40 or len(native) != 101 or
            hashlib.sha256(text.encode()).hexdigest() != SIGNATURE or
            hashlib.sha256(native).hexdigest() != ORIGINAL_BYTES_SHA256 or
            hashlib.sha256(locations.encode()).hexdigest() != LOCATIONS_SHA256):
        return None, _reject('exit_return_profile_or_location_mismatch')
    if ([b['rva'] for b in blocks] != BLOCKS or
            [b['stop'] for b in blocks] != ['direct_jump', 'direct_jump', 'return_target_unresolved'] or
            [(e['from'], e['to'], e['kind']) for e in graph.get('edges', [])] != EDGES):
        return None, _reject('exit_return_edge_mismatch')
    for block in blocks:
        if not block['instructions'] or block['instructions'][0]['rva'] != block['rva']:
            return None, _reject('exit_return_block_entry_mismatch')
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return None, _reject('exit_return_block_not_contiguous')
            if a['mnemonic'].startswith(('j', 'loop', 'call')) or a['mnemonic'] in ('ret', 'retf', 'iret', 'iretd', 'iretq'):
                return None, _reject('internal_block_control_transfer')
    return rows, None


def _flags_sources(case, value):
    add_symbol = 'pushfq_after_add32(phase28_b1-a00-uz0_step0)'
    nand_symbol = 'pushfq_after_nand32(phase28_b1-a00-uz0_step4)'
    expected = {'op': 'or', 'args': [
        {'op': 'and', 'args': [{'op': 'const', 'hex': '0x815'}, {'op': 'opaque', 'symbol': add_symbol}]},
        {'op': 'and', 'args': [{'op': 'const', 'hex': '0xfffffffffffff7ea'}, {'op': 'opaque', 'symbol': nand_symbol}]},
    ]}
    definitions = case['symbol_definitions']
    add, nand = definitions.get(add_symbol), definitions.get(nand_symbol)
    if (term(value) != expected or not add or not nand or
            add.get('kind') != 'addition_flags32' or add.get('bits') != 32 or
            add.get('record', {}).get('arithmetic_width_bits') != 32 or
            add['record'].get('source') != 'pushfq_after_add32' or
            nand.get('kind') != 'logical_flags32' or nand.get('bits') != 32 or
            nand.get('record', {}).get('arithmetic_width_bits') not in (None, 32) or
            nand['record'].get('result_term', {}).get('op') != 'extract' or
            nand['record']['result_term'].get('bits') != 32 or
            nand['record'].get('source') != 'pushfq_after_nand32' or
            case['condition']['v_split'].get('flags_symbol') != nand_symbol):
        return None
    return {'composite_term': deepcopy(expected), 'source_operation_bits': 32,
            'source_definitions': {add_symbol: deepcopy(add), nand_symbol: deepcopy(nand)},
            'select_add32_mask_hex': '0x815',
            'select_nand32_mask_hex': '0xfffffffffffff7ea',
            'arithmetic_bit_sources': {'CF': add_symbol, 'PF': add_symbol, 'AF': add_symbol,
                                       'OF': add_symbol, 'ZF': nand_symbol, 'SF': nand_symbol},
            'whole_flags_assigned': False,
            'limits': 'A stored composite of two earlier 32-bit flags snapshots; this is not the original DLL-entry RFLAGS word. Its unproved bits remain symbolic.'}


def _target_provenance(case, value):
    if value is None:
        return None
    steps = case['steps']
    constant, delta, writer = steps[46:49]
    def find_effect(row, offset, purpose):
        found = [e for e in row['effects'] if e['offset_from_S'] == offset and e['bytes'] == 8 and e.get('purpose') == purpose]
        return found[0] if len(found) == 1 else None
    literal = find_effect(constant, 64, 'constant_push')
    loaded_delta = find_effect(delta, 56, 'frame_value_push')
    target = find_effect(writer, 64, 'add64_result')
    if (constant['recipe'] != 'r10_constant_qword_v1' or not literal or
            term(literal['value']) != {'op': 'const', 'hex': hex(PREFERRED_TARGET)} or
            delta['recipe'] != 'r10_frame_qword_v1' or not loaded_delta or
            term(loaded_delta['value']) != {'op': 'opaque', 'symbol': 'DIR64_load_delta'} or
            writer['recipe'] != 'r10_add64_flags_v1' or writer['named_operation'] != 'add' or
            not target or term(target['value']) != TARGET_TERM or term(value) != TARGET_TERM):
        return None
    reads = writer['value_reads']
    if (len(reads) != 2 or
            [(row['offset_from_S'], row['bytes'], row['purpose']) for row in reads] !=
            [(56, 8, 'binary_left'), (64, 8, 'binary_right')] or
            term(reads[0]['value']) != term(loaded_delta['value']) or
            term(reads[1]['value']) != term(literal['value'])):
        return None
    checked = []
    for row in steps[49:]:
        if row.get('memory_copy') or row.get('frame_repair'):
            return None
        effects = row['effects'] + row.get('post_copy_effects', [])
        if any(e['offset_from_S'] < 72 and e['offset_from_S'] + e['bytes'] > 64 for e in effects):
            return None
        checked.append({'step': row['step'], 'recipe': row['recipe'], 'effects_checked': len(effects)})
    return {'constant_step': 46, 'delta_load_step': 47, 'writer_step': 48,
            'constant_effect': deepcopy(literal), 'delta_effect': deepcopy(loaded_delta),
            'writer_recipe': writer['recipe'], 'writer_handler_file': writer['handler_file'],
            'writer_handler_sha256': writer['handler_sha256'], 'writer_reads': deepcopy(reads),
            'writer_effect': deepcopy(target), 'later_no_overlap_checks': checked,
            'covered_byte_range_from_S': [64, 72], 'range_end_exclusive': True,
            'basis': 'The fixed parent trace records a literal preferred address plus one DIR64 delta; steps49..65 have no overlapping explicit write or copy.'}


def review_return(graph, case):
    """Audit the native boundary for each individual V==1 conditional case."""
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
            return _reject('exit_return_text_bytes_mismatch')
        families, adjustment = reviewed_write_families(decoded[0], decoder)
        writes.append(families)
        if adjustment:
            adjustments.append(adjustment)
    pops = [(i, 'rflags' if row['mnemonic'] == 'popfq' else row['operands'])
            for i, row in enumerate(rows) if row['mnemonic'] in ('pop', 'popfq')]
    if ([reg for _, reg in pops] != POP_ORDER or
            (rows[0]['mnemonic'], rows[0]['operands']) != ('mov', 'rsp, r9') or
            (rows[-1]['rva'], rows[-1]['mnemonic'], rows[-1]['operands']) != ('0x197a174d', 'ret', '')):
        return _reject('exit_return_pop_sequence_mismatch')
    expected_rsp_writes = [0] + [i for i, _ in pops] + [len(rows) - 1]
    if [i for i, families in enumerate(writes) if 'rsp' in families] != expected_rsp_writes:
        return _reject('exit_return_rsp_write_mismatch')
    memory = WordTraceMemory.from_dump('saved_stack_base', case['final_memory'])
    reads = []
    for ordinal, (index, register) in enumerate(pops):
        offset = -64 + ordinal * 8
        value = memory.get(offset, 8)
        if value is None:
            return _reject('exit_return_saved_bytes_unknown', offset_from_S=offset)
        families = {'rflags', 'eflags'} if register == 'rflags' else {register}
        later = [rows[i]['rva'] for i in range(index + 1, len(rows)) if families & writes[i]]
        if later:
            return _reject('exit_return_restored_value_clobbered', register=register, later_writes=later)
        reads.append({'register': register, 'instruction': deepcopy(rows[index]),
                      'offset_from_S': offset, 'bytes': 8, 'value': deepcopy(value),
                      'is_last_write_to_family': True, 'later_family_write_rvas': []})
    by_reg = {row['register']: row for row in reads}
    if term(by_reg['rax']['value']) != case['condition']['predicate']['input_term']:
        return _reject('exit_return_rax_U_source_not_proved')
    if term(by_reg['rbp']['value']) != {'op': 'address', 'base': 'saved_stack_base', 'offset_bytes': 112}:
        return _reject('exit_return_rbp_saved_address_not_proved')
    expected_rcx = {'op': 'add', 'args': [
        {'op': 'const', 'hex': hex(IMAGE_BASE)},
        {'op': 'opaque', 'symbol': 'DIR64_load_delta'}]}
    expected_rdx = {'op': 'and', 'args': [
        {'op': 'const', 'hex': '0xffffffff00000000'},
        {'op': 'opaque', 'symbol': 'upper32(snapshot(rdx@0x197c549a))'}]}
    if case['constraints']['reason']:
        expected_rdx = {'op': 'or', 'args': [expected_rdx,
                        {'op': 'const', 'hex': hex(case['constraints']['reason'])}]}
    if (term(by_reg['rcx']['value']) != expected_rcx or
            term(by_reg['rdx']['value']) != expected_rdx or
            term(by_reg['r8']['value']) != {'op': 'opaque', 'symbol': 'entry_lpvReserved'}):
        return _reject('exit_return_loader_bindings_not_proved')
    flag_sources = _flags_sources(case, by_reg['rflags']['value'])
    if flag_sources is None:
        return _reject('exit_return_composite_flags_source_not_reviewed')
    address_value = memory.get(64, 8)
    provenance = _target_provenance(case, address_value)
    if provenance is None:
        return _reject('exit_return_target_provenance_not_proved')
    # Each source slot and loader binding is checked in this case's own
    # memory; no case0 restoration matrix is copied to reason2 or reason3.
    restored = {name: deepcopy(by_reg[name]['value']) for name in ('rcx', 'rdx', 'r8')}
    return {
        'supported': True, 'kind': 'conditional_native_image_handoff_v1',
        'case_id': case['id'], 'reason': case['constraints']['reason'],
        'condition': deepcopy(case['condition']),
        'instructions': 40, 'native_bytes': 101, 'signature': SIGNATURE,
        'original_bytes_sha256': ORIGINAL_BYTES_SHA256, 'locations_sha256': LOCATIONS_SHA256,
        'original_sha256': ORIGINAL_SHA256,
        'caller_verification_requirements': [
            'Hash the complete original DLL and require original_sha256.',
            'Independently map every instruction RVA and compare file offset/raw bytes with the unchanged original DLL.',
            'Verify the frozen parent/hash closure and all parent named-effect steps, saved bytes and symbol definitions.',
            'Independently map target RVA0x96a854 in the original PE and confirm .text has no raw data.',
        ],
        'source_register': 'r9', 'saved_start_offset_from_S': -64,
        'stack_assignment': deepcopy(rows[0]), 'pop_count': 16, 'gpr_pop_count': 15,
        'pop_reads': reads, 'implicit_definition_adjustments': adjustments,
        'rsp_write_rvas': [rows[i]['rva'] for i in expected_rsp_writes],
        'saved_cursor_scratch': {
            'instructions': [deepcopy(row) for row in rows if row['rva'] in ('0x197c679d', '0x197c67a3')],
            'basis': 'MOV RSP,R9 snapshots the saved cursor before R9 rotates; later R9 writes do not change RSP. POP R9 replaces them.'},
        'restored_loader_values': restored,
        'restored_rax': {'term': deepcopy(term(by_reg['rax']['value'])),
                         'condition_nonzero': True, 'actual_value_acquired': False,
                         'basis': 'The original U snapshot is popped from S+56 under inherited U!=0; no concrete U is supplied.'},
        'restored_rbp': {'term': deepcopy(term(by_reg['rbp']['value'])),
                         'offset_from_S': 112, 'is_original_entry_rbp_claimed': False},
        'flags_restore': {
            'instruction': deepcopy(by_reg['rflags']['instruction']),
            'source_offset_from_S': -40, 'source_value': deepcopy(by_reg['rflags']['value']),
            **flag_sources,
            'arithmetic_bits_restored': ['CF', 'PF', 'AF', 'ZF', 'SF', 'OF'],
            'later_arithmetic_flags_writes': [],
            'limits': 'No arithmetic-flags writer follows POPFQ. Privileged/reserved/IF/IOPL/RF/VM behavior is not equated to unrestricted assignment of all64 bits; normal completion and the relevant execution privilege remain conditions.'},
        'return_instruction': deepcopy(rows[-1]),
        'return_slot_offset_from_S': 64, 'return_address_value': deepcopy(address_value),
        'return_target_provenance': provenance,
        'return_target_preferred_va_hex': hex(PREFERRED_TARGET), 'return_target_rva': hex(TARGET_RVA),
        'return_target_mapping': deepcopy(TARGET_MAPPING),
        'expected_original_target_section': deepcopy(TARGET_SECTION),
        'target_instructions_acquired': False, 'post_ret_rsp_offset_from_S': 72,
        'entry_rsp_offset_from_S': 152, 'returns_to_original_entry_caller_claimed': False,
        'entry_caller_target_observed': False, 'native_tail_executed': False,
        'additional_named_steps': 0,
        'limits': 'This is a conditional static image handoff through a constructed RET slot, not a return to entry_RSP or proof of a successful live transfer. Target .text has no original file bytes; gameplay code/window semantics remain unproved.',
    }
