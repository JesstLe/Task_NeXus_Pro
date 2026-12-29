"""Independent, read-only origin audit for one process-attach DWORD value.

audit_origin(raw, pe) returns (JSON-safe report, absolute evidence Paths). Fixed
Phase36--39 validation anchors are checked before consuming historical records.
No old producer/probe or native instruction is executed. The arithmetic oracle
comes from frozen independent validators, never from a producer decoder.
"""
from pathlib import Path
import hashlib
import json

from validate_core_static import independent_offset
from validate_loader_logic import formula as independent_formula

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
ANCHORS = (
    ('phase36', 'core-loader-exit', 'validate_loader_exit.py',
     '0812c79067b19735fa76a42c6bed9d8414ce23362f893d2a4c95e9107914ecd1',
     '2ec394ecb0127261d341dc131c15da528627f39ce387aa60ba90695a92168e00'),
    ('phase37', 'core-loader-callbacks', 'validate_loader_callbacks.py',
     '9665c6072f9e9f24303cf9657709e078e1050d850286d4c7b8389cf2430c8dcb',
     '8fa357f137f862a88116addfc247b2657a9f0ec59a141968803efaec6f962891'),
    ('phase38', 'core-loader-streams', 'validate_loader_stream.py',
     '0b952da64a032497c4332b9853e849a34ab0e47701927e218b82a5061a62b2a7',
     '2886a89118ab431f7981c34aa7becafc21cc3f723c2ec457ce4ef235c6e01cfe'),
    ('phase39', 'core-loader-logic', 'validate_loader_logic.py',
     'e441d5324bad5518b05eebb90af2a2d5eda53c827f8bea66a0de79981dae446e',
     '12b84a1ca700b23f40235e5904368b89624a5a2d7f28424573b4f3f9e9b9d4fc'),
)


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel(path):
    return str(path.relative_to(ROOT)).replace('\\', '/')


def _constant(value):
    if 'value_u64_hex' in value:
        return int(value['value_u64_hex'], 16)
    if value.get('term', {}).get('op') == 'const':
        return int(value['term']['hex'], 16)
    if value.get('symbol', '').startswith('0x'):
        return int(value['symbol'], 16)
    return None


def _address(value):
    record = value.get('term', value)
    assert record.get('op', 'address') == 'address'
    assert record.get('base') == 'saved_stack_base'
    return record['offset_bytes']


def _encoded(value, size):
    number = _constant(value)
    if number is not None:
        assert 0 <= number < 1 << (size * 8)
        return list(number.to_bytes(size, 'little'))
    token = json.dumps(value, sort_keys=True, separators=(',', ':'))
    return [(token, index) for index in range(size)]


def _snapshot(snapshot):
    result = {}
    for pos, cell in snapshot.items():
        start = int(pos)
        assert not any(start + index in result for index in range(cell['bytes']))
        _store(result, start, cell['bytes'], cell['value'])
    return result


def _store(memory, at, size, value):
    for index, byte in enumerate(_encoded(value, size)):
        memory[at + index] = byte


def _read_matches(memory, record, at, size, expected_value=None):
    assert (record['offset_from_S'], record['bytes']) == (at, size)
    assert [memory.get(at + index) for index in range(size)] == _encoded(record['value'], size)
    if expected_value is not None:
        assert _constant(record['value']) == expected_value
    return record['value']


def _numeric_range(memory, at, size):
    values = [memory.get(at + index) for index in range(size)]
    assert all(type(byte) is int for byte in values)
    return int.from_bytes(bytes(values), 'little')


def _effect(row, index, at, size, purpose, number=None):
    effect = row['effects'][index]
    assert (effect['offset_from_S'], effect['bytes'], effect['purpose']) == (at, size, purpose)
    if number is not None:
        assert _constant(effect['value']) == number
    return effect['value']


def audit_origin(raw, pe):
    """Audit the fixed v=0x0f7038d0 chain through Phase39, without extrapolation."""
    assert hashlib.sha256(raw).hexdigest() == ORIGINAL_SHA256
    assert int(pe['image_base'], 16) == 0x180000000
    evidence = set()
    checked_hashes = {}
    validation_records, cases, case_paths = {}, {}, {}

    def verify(path, digest):
        if path in checked_hashes:
            assert checked_hashes[path] == digest
        else:
            assert _sha(path) == digest, _rel(path)
            checked_hashes[path] = digest
        evidence.add(path)

    for stage, folder, validator_name, validator_sha, validation_sha in ANCHORS:
        directory = ROOT / 'artifacts/game-research' / folder
        validation_path = directory / 'validation.json'
        verify(validation_path, validation_sha)
        validation = _read(validation_path)
        assert validation['passed'] and validation['validator_sha256'] == validator_sha
        verify(TOOLS / validator_name, validator_sha)
        outputs = {str(Path(name)).replace('\\', '/'): digest
                   for name, digest in validation['outputs_sha256'].items()}
        for name, digest in outputs.items():
            verify(ROOT / name, digest)
        summary_path = directory / 'summary.json'
        assert _rel(summary_path) in outputs
        summary = _read(summary_path)
        assert summary['source']['sha256'] == ORIGINAL_SHA256
        for item in summary['helper_hashes'] + summary['dependencies'] + validation['independent_helpers']:
            verify(ROOT / item['path'], item['sha256'])
        case_path = directory / 'cases/dll-1.json'
        assert _rel(case_path) in outputs
        case = _read(case_path)
        meta = next(item for item in summary['cases'] if item['id'] == 'dll-1')
        assert ROOT / meta['path'] == case_path and meta['sha256'] == outputs[_rel(case_path)]
        assert case['id'] == 'dll-1' and case['mode'] == 'r10_forward' and case['S_mod16'] == 0
        assert case['constraints']['reason'] == 1
        validation_records[stage], cases[stage], case_paths[stage] = validation, case, case_path
    for stage, prior_stage in (('phase37', 'phase36'), ('phase38', 'phase37'), ('phase39', 'phase38')):
        case, parent = cases[stage], cases[prior_stage]
        assert ROOT / case['initial']['parent_file'] == case_paths[prior_stage]
        assert case['initial']['parent_sha256'] == _sha(case_paths[prior_stage])
        assert case['initial']['state'] == parent['frontier']['state']
        assert case['initial']['memory'] == parent['final_memory']
        assert case['initial']['symbol_definitions'] == parent['symbol_definitions']

    handlers, instruction_count, source_read_count = {}, 0, 0

    def handler_for(row, stage):
        nonlocal instruction_count
        path = ROOT / row['handler_file']
        outputs = validation_records[stage]['outputs_sha256']
        normalized = {str(Path(name)).replace('\\', '/'): digest for name, digest in outputs.items()}
        assert normalized[_rel(path)] == row['handler_sha256']
        verify(path, row['handler_sha256'])
        if path not in handlers:
            handler = _read(path)
            assert handler['source']['sha256'] == ORIGINAL_SHA256
            assert handler['recognition']['supported'] and handler['recognition']['recipe'] == row['recipe']
            assert handler['root_rva'] == row['input_state']['handler_rva']
            for native_block in handler['graph']['blocks']:
                for instruction in native_block['instructions']:
                    code = bytes.fromhex(instruction['bytes'])
                    rva = int(instruction['rva'], 16)
                    at = independent_offset(pe, rva, len(code))
                    assert at is not None and at == int(instruction['file_offset'], 16)
                    assert raw[at:at + len(code)] == code
                    assert int(instruction['va'], 16) == 0x180000000 + rva
                    instruction_count += 1
            handlers[path] = handler
        return handlers[path]

    def decode(row, stage):
        nonlocal source_read_count
        handler = handler_for(row, stage)
        state = row['input_state']
        assert row['operand_bytes'] in (0, 1, 4)
        assert state['frame_offset_from_S'] == -2112
        width = row['operand_bytes']
        cursor = int(state['source_cursor_rva'], 16)
        expected = ([(cursor, width)] if width else []) + [(cursor + width, 4)]
        assert len(expected) == len(row['source_reads'])
        for record, (rva, size) in zip(row['source_reads'], expected):
            at = independent_offset(pe, rva, size)
            assert at is not None
            assert (record['rva'], int(record['file_offset'], 16), record['bytes'], record['raw_hex']) == (
                hex(rva), at, size, raw[at:at + size].hex())
            source_read_count += 1
        operand = int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']), 'little') if width else None
        word = int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']), 'little')
        answer = independent_formula(row['recipe'], int(state['rolling_key_hex'], 16), operand, word,
                                     int(state['handler_rva'], 16))
        assert row['result'] == answer
        assert row['output_state']['handler_rva'] == answer['next_target_rva']
        assert row['output_state']['rolling_key_hex'] == answer['rolling_key_hex']
        assert row['output_state']['source_cursor_rva'] == hex(cursor + width + 4)
        assert int(answer['rolling_key_hex'], 16) >> 32 == int(state['rolling_key_hex'], 16) >> 32
        assert row['conditional_external_read'] is None
        return handler

    selected = {'phase36': {84, 85, 86, 87}, 'phase37': {0}, 'phase38': {0}, 'phase39': set(range(5))}
    chain, nand_flags, add_flags = [], None, None
    v, complement = 0x0f7038d0, 0xf08fc72f
    assert (~v) & M32 == complement
    for stage, _folder, _validator_name, _validator_sha, _validation_sha in ANCHORS:
        case = cases[stage]
        memory = _snapshot(case['initial']['memory'])
        for index, row in enumerate(case['steps']):
            if index in selected[stage]:
                handler = decode(row, stage)
                proof = handler['recognition']
                saved = row['input_state']['saved_cursor_offset_from_S']
                if stage == 'phase36' and index in (84, 86):
                    assert row['recipe'] == 'r10_constant_dword_v1' and row['value_bytes'] == 4
                    value = v if index == 84 else 0
                    assert row['result']['decoded_value_u32'] == value
                    _effect(row, 0, -1612, 4, 'constant_push', value)
                    assert row['effects'][0]['value']['stored_width_bits'] == 32
                    assert row['output_state']['saved_cursor_offset_from_S'] == saved - 4 == -1612
                    key = int(row['input_state']['rolling_key_hex'], 16)
                    assert int(row['result']['key_after_operand_hex'], 16) == key ^ value
                    assert int(row['result']['key_after_operand_hex'], 16) >> 32 == key >> 32
                    if index == 84:
                        assert row['source_reads'][0] == {'rva': '0x123fcb3e', 'file_offset': '0xbf3e', 'bytes': 4, 'raw_hex': 'ec92d511'}
                        assert key == 0x1923c6a24 and row['result']['key_after_operand_hex'] == '0x19d4c52f4'
                        assert proof['checkpoints']['value_load']['instruction']['bytes'] == '418b1a'
                        assert proof['checkpoints']['key1_update']['instruction']['bytes'] == '311c24'
                        assert proof['checkpoints']['stack_store']['instruction']['bytes'] == '418919'
                        assert row['value_reads'] == []
                elif stage == 'phase36':
                    assert row['recipe'] == 'r10_dword_transport_v1' and row['value_bytes'] == 4
                    value, offset = (v, 0) if index == 85 else (0, 4)
                    assert saved == -1612 and row['result']['frame_offset_bytes'] == offset
                    assert len(row['value_reads']) == 1
                    _read_matches(memory, row['value_reads'][0], -1612, 4, value)
                    _effect(row, 0, -2112 + offset, 4, 'frame_transport_4B', value)
                    assert row['output_state']['saved_cursor_offset_from_S'] == -1608
                elif stage in ('phase37', 'phase38'):
                    assert row['recipe'] == ('callbacks_r10_frame_dword_v1' if stage == 'phase37' else 'stream_r10_frame_dword_v1')
                    assert row['value_bytes'] == 4 and row['result']['frame_offset_bytes'] == 0
                    assert len(row['value_reads']) == 1
                    _read_matches(memory, row['value_reads'][0], -2112, 4, v)
                    destination = -1616 if stage == 'phase37' else -1620
                    _effect(row, 0, destination, 4, 'frame_value_push', v)
                    assert row['output_state']['saved_cursor_offset_from_S'] == destination == saved - 4
                    assert _numeric_range(memory, -2112, 8) == v
                elif index == 0:
                    assert row['recipe'] == 'logic_r10_nand32_v1' and row['value_bytes'] == 4
                    assert len(row['value_reads']) == 2 and saved == -1620
                    for record, at in zip(row['value_reads'], (-1620, -1616)):
                        _read_matches(memory, record, at, 4, v)
                    _effect(row, 0, -1616, 4, 'nand32_result', complement)
                    nand_flags = _effect(row, 1, -1624, 8, 'nand32_flags')
                    assert nand_flags['source'] == 'pushfq_after_nand32'
                    assert nand_flags['operands'] == ['0xf7038d0', '0xf7038d0']
                    assert nand_flags['result_term'] == {'op': 'const', 'hex': hex(complement)}
                    assert nand_flags['known_arithmetic_bits'] == {'CF': 0, 'OF': 0, 'ZF': 0, 'SF': 1, 'PF': 0}
                    assert nand_flags['undefined_arithmetic_bits'] == ['AF']
                    assert case['symbol_definitions'][nand_flags['symbol']] == {'kind': 'logical_flags32', 'record': nand_flags, 'bits': 32}
                    assert row['output_state']['saved_cursor_offset_from_S'] == -1624
                    assert row['branch_condition']['difference_bytes'] == 168 and row['branch_condition']['JA_taken'] is True
                elif index in (1, 3):
                    assert row['recipe'] == 'r10_context_qword_v1' and row['value_bytes'] == 8
                    expected_flags = nand_flags if index == 1 else add_flags
                    source_at, offset = (-1624, 128) if index == 1 else (-1620, 64)
                    assert row['result']['frame_offset_bytes'] == offset
                    assert len(row['value_reads']) == 1
                    read_value = _read_matches(memory, row['value_reads'][0], source_at, 8)
                    assert read_value == expected_flags
                    assert _effect(row, 0, -2112 + offset, 8, 'frame_transport_8B') == expected_flags
                elif index == 2:
                    assert row['recipe'] == 'logic_r10_add32_v1' and row['value_bytes'] == 4
                    assert len(row['value_reads']) == 2 and saved == -1616
                    _read_matches(memory, row['value_reads'][0], -1616, 4, complement)
                    _read_matches(memory, row['value_reads'][1], -1612, 4, 0)
                    assert (complement + 0) & M32 == complement
                    _effect(row, 0, -1612, 4, 'add32_result', complement)
                    add_flags = _effect(row, 1, -1620, 8, 'add32_flags')
                    assert add_flags['source'] == 'pushfq_after_add32' and add_flags['arithmetic_width_bits'] == 32
                    assert add_flags['operands'] == ['0xf08fc72f', '0x0']
                    assert add_flags['result_term'] == {'op': 'const', 'hex': hex(complement)}
                    definition = case['symbol_definitions'][add_flags['symbol']]
                    assert definition['kind'] == 'addition_flags32' and definition['bits'] == 32 and definition['record'] == add_flags
                    assert definition['operand_terms'] == [
                        {'op': 'const', 'hex': hex(complement)}, {'op': 'const', 'hex': '0x0'}]
                    assert row['output_state']['saved_cursor_offset_from_S'] == -1620
                    assert row['branch_condition']['difference_bytes'] == 172 and row['branch_condition']['JA_taken'] is True
                else:
                    assert index == 4 and row['recipe'] == 'r10_cursor_push_v1' and row['value_reads'] == []
                    pointer = _effect(row, 0, -1620, 8, 'saved_cursor_push')
                    assert saved == _address(pointer) == -1612
                    assert row['output_state']['saved_cursor_offset_from_S'] == -1620
                    assert _numeric_range(memory, -1612, 4) == complement
                assert all({'offset_from_S', 'bytes', 'value', 'purpose'} <= set(effect) for effect in row['effects'])
                assert row['frame_repair'] is None and row['memory_copy'] is None and row['post_copy_effects'] == []
                chain.append({'stage': stage, 'case_file': _rel(case_paths[stage]), 'case_sha256': _sha(case_paths[stage]),
                              'step': index, 'recipe': row['recipe'], 'handler_file': row['handler_file'].replace('\\', '/'),
                              'handler_sha256': row['handler_sha256'], 'input_state': row['input_state'],
                              'source_reads': row['source_reads'], 'value_reads': row['value_reads'],
                              'result': row['result'], 'effects': row['effects'], 'output_state': row['output_state']})
            for effect in row['effects']:
                _store(memory, effect['offset_from_S'], effect['bytes'], effect['value'])
        assert _numeric_range(memory, -2112, 8) == v
        if stage == 'phase39':
            assert _numeric_range(memory, -1612, 4) == complement
    assert len(chain) == 11
    section = [item for item in pe['sections'] if item['rva'] <= v < item['rva'] + max(item['virtual_size'], item['raw_size'])]
    assert len(section) == 1 and section[0]['name'] == '.vmp0' and section[0]['raw_size'] == 0
    assert independent_offset(pe, v, 4) is None
    for name in ('validate_core_static.py', 'validate_loader_logic.py'):
        evidence.add(TOOLS / name)
    report = {
        'tracked_value_u32_hex': hex(v), 'after_NAND32_and_ADD32_hex': hex(complement),
        'origin': {'case_file': _rel(case_paths['phase36']), 'step': 84, 'handler_rva': '0x197c60be',
                   'source_rva': '0x123fcb3e', 'source_file_offset': '0xbf3e', 'source_raw_hex': 'ec92d511',
                   'source_input_word_u32_hex': '0x11d592ec', 'key_before_hex': '0x1923c6a24',
                   'key_after_value_low32_XOR_hex': '0x19d4c52f4', 'initial_store_offset_from_S': -1612,
                   'initial_store_bytes': 4, 'source_is_file_literal_not_image_content': True},
        'zero_extension_storage': {'low_DWORD': {'offset_from_S': -2112, 'value_hex': hex(v)},
                                   'high_DWORD': {'offset_from_S': -2108, 'value_hex': '0x0'},
                                   'combined_8B_value_hex': hex(v), 'both_DWORD_stores_verified': True},
        'source_instruction_records_checked': instruction_count, 'file_backed_source_read_records_checked': source_read_count,
        'direct_origin_and_consumer_records': chain,
        'latest_frozen_state': cases['phase39']['frontier']['state'],
        'all_tracked_value_stores_are_S_relative': True,
        'tracked_value_added_to_B_through_phase39': False,
        'tracked_value_indirect_image_read_or_write_through_phase39': False,
        'dispatch_residual_is_separate_provenance': 'F-8 may hold B+handler target, derived from dispatch source/key. It is not a v+B data consumer.',
        'mapping_only': {'literal_if_interpreted_as_RVA': hex(v), 'section': '.vmp0', 'raw_size': 0,
                         'file_backed': False, 'does_not_prove_actual_pointer_or_access': True},
        'independent_oracle': {'interface': 'validate_loader_logic.formula', 'producer_decoder_called': False,
                               'basis': 'Frozen independent formulas simplify original DWORD decode chains; byte/file-offset/source/saved-flow checks above are separate.'},
        'validation_anchors': [{'stage': stage, 'validation_file': f'artifacts/game-research/{folder}/validation.json',
                               'validation_sha256': vsha, 'validator_file': 'tools/game-research/' + validator,
                               'validator_sha256': validator_sha}
                              for stage, folder, validator, validator_sha, vsha in ANCHORS],
        'evidence_files': [{'path': _rel(path), 'sha256': _sha(path)} for path in sorted(evidence)],
        'limits': 'Read-only frozen Phase36-39 process-attach provenance. No new game sample, native/DLL execution, arbitrary memory access, .vmp0 content or gameplay timing claim. Rolling key effects are distinguished from image-base data pointers.',
    }
    return report, sorted(evidence)
