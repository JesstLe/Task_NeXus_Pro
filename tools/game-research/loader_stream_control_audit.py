"""Independent controls for the five fixed Phase38 source preparations.

No audit runs at import time. The main validator supplies original raw bytes,
PE layout and relocations, then calls audit_registry_controls once. Minimal
S-relative dictionaries below are explicitly synthetic; only the source
DWORDs and profile evidence originate in the frozen game-file observations.
Producer rejections and independent-oracle rejections are reported separately.
No helper is monkeypatched, and no native/DLL/process execution occurs.
"""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
sys.path[:0] = [str(TOOLS), str(TOOLS / 'python')]

from loader_stream_engine import project_source_handoff
from loader_stream_switch_model import recognize_switch, switch_dispatch, switch_specs
from word_trace_memory import WordTraceMemory

IMAGE_BASE = 0x180000000
M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'

# These constants come from the original instructions and frozen actual
# source-prefix records. They are not obtained from the producer's registry.
ROUTES = (
    dict(recipe='resume_reverse_source_v1', input_mode='reverse', mode='reverse',
         root='0x197eab94', preferred=0x198e58bfe, anchor=0x197d6033,
         field=0x197d6024, field_at=0x73e5424, bias=-4, advance=0,
         source='r11', saved='r8', input_saved='r8', key='rdi', target='rbx', tail='push_rbx_ret',
         folder='core-loader-resume', case_id='dll-0-unonzero-veq1'),
    dict(recipe='resume_rdi_to_r10_reverse_v1', input_mode='rdi_reverse', mode='r10_reverse',
         root='0x197f732b', preferred=0x19545c606, anchor=0x197c5591,
         field=0x197c5582, field_at=0x73d4982, bias=-4, advance=0,
         source='r10', saved='r9', input_saved='r8', key='rdi', target='rsi', tail='jmp_rsi',
         folder='core-loader-resume', case_id='dll-0-uzero'),
    dict(recipe='handoff_reverse_to_r10_forward_v1', input_mode='reverse', mode='r10_forward',
         root='0x1979a9f8', preferred=0x198e7df26, anchor=0x198af5a0,
         field=0x198af591, field_at=0x74be991, bias=0, advance=4,
         source='r10', saved='r9', input_saved='r8', key='r11', target='rdi', tail='push_rdi_ret',
         folder='core-loader-handoff', case_id='dll-0-unonzero-veq1'),
    dict(recipe='handoff_reverse_to_rdi_reverse_v1', input_mode='reverse', mode='rdi_reverse',
         root='0x1989245f', preferred=0x198e7c4de, anchor=0x198dbc10,
         field=0x198dbbf3, field_at=0x74eaff3, bias=-4, advance=0,
         source='rdi', saved='r8', input_saved='r8', key='r11', target='r9', tail='jmp_r9',
         folder='core-loader-handoff', case_id='dll-0-unonzero-vne1'),
    dict(recipe='exit_r10_reverse_to_rsi_reverse_v1', input_mode='r10_reverse', mode='rsi_reverse',
         root='0x19868617', preferred=0x198e5955f, anchor=0x19831d10,
         field=0x19831cfc, field_at=0x74410fc, bias=-4, advance=0,
         source='rsi', saved='rdi', input_saved='r9', key='r8', target='r11', tail='jmp_r11',
         folder='core-loader-exit', case_id='dll-0-uzero'),
)


def _sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _manual_pe(raw):
    pe_at = struct.unpack_from('<I', raw, 0x3c)[0]
    assert raw[:2] == b'MZ' and raw[pe_at:pe_at + 4] == b'PE\0\0'
    machine, count = struct.unpack_from('<HH', raw, pe_at + 4)
    optional_size = struct.unpack_from('<H', raw, pe_at + 20)[0]
    opt = pe_at + 24
    assert machine == 0x8664 and struct.unpack_from('<H', raw, opt)[0] == 0x20b
    sections = []
    for i in range(count):
        at = opt + optional_size + 40 * i
        name = raw[at:at + 8].rstrip(b'\0').decode('ascii', 'replace')
        virtual_size, rva, raw_size, raw_offset = struct.unpack_from('<4I', raw, at + 8)
        sections.append(dict(name=name, rva=rva, virtual_size=virtual_size, raw_offset=raw_offset,
                             raw_size=raw_size, characteristics=struct.unpack_from('<I', raw, at + 36)[0]))
    layout = dict(file_size=len(raw), image_size=struct.unpack_from('<I', raw, opt + 56)[0],
                  header_size=struct.unpack_from('<I', raw, opt + 60)[0],
                  image_base=hex(struct.unpack_from('<Q', raw, opt + 24)[0]),
                  entry_rva=struct.unpack_from('<I', raw, opt + 16)[0], sections=sections)
    return layout, struct.unpack_from('<II', raw, opt + 112 + 5 * 8)


def _offset(layout, rva, size):
    if rva < 0 or size < 1 or rva + size > layout['image_size']:
        return None
    if rva < layout['header_size']:
        return rva if rva + size <= min(layout['header_size'], layout['file_size']) else None
    matches = [s for s in layout['sections'] if s['rva'] <= rva < s['rva'] + max(s['virtual_size'], s['raw_size'])]
    if len(matches) != 1:
        return None
    section = matches[0]
    distance = rva - section['rva']
    at = section['raw_offset'] + distance
    return at if distance + size <= section['raw_size'] and at + size <= layout['file_size'] else None


def _manual_relocations(raw, layout, directory):
    rva, size = directory
    cursor = _offset(layout, rva, size)
    assert cursor is not None
    end = cursor + size
    result = {}
    while cursor < end:
        page, block_size = struct.unpack_from('<II', raw, cursor)
        assert block_size >= 8 and block_size % 2 == 0 and cursor + block_size <= end
        for (item,) in struct.iter_unpack('<H', raw[cursor + 8:cursor + block_size]):
            result[page + (item & 4095)] = item >> 12
        cursor += block_size
    assert cursor == end
    return result


def _rol32(value, count):
    bits = f'{value & M32:032b}'
    count %= 32
    return int(bits[count:] + bits[:count], 2)


def _swap32(value):
    return struct.unpack('>I', struct.pack('<I', value & M32))[0]


def _formula(route, preferred, word):
    n = word ^ (preferred & M32)
    recipe = route['recipe']
    if recipe == 'resume_reverse_source_v1':
        n = _swap32(_rol32(n, 2) + 0x1fed2e37) ^ 0x545d6720
    elif recipe == 'resume_rdi_to_r10_reverse_v1':
        n = 1 - (n + 0x2bfd132e)
    elif recipe == 'handoff_reverse_to_r10_forward_v1':
        n = _rol32(((0x7b12712e - _swap32(n)) & M32) ^ 0x4ff36434, 29)
    elif recipe == 'handoff_reverse_to_rdi_reverse_v1':
        n = ~_rol32(_swap32(n) - 0x64d001b3, 31) - 1
    elif recipe == 'exit_r10_reverse_to_rsi_reverse_v1':
        n = -_rol32(0x6493121c - n, 1)
    else:
        raise AssertionError('No independent formula for unregistered recipe')
    n &= M32
    signed = struct.unpack('<i', struct.pack('<I', n))[0]
    return dict(normalized_key_hex=hex(preferred), decoded_offset_u32=n, signed_offset=signed,
                next_target_rva=hex(route['anchor'] + signed), rolling_key_hex=hex(preferred ^ n))


def _contract(route):
    ret = route['tail'].endswith('_ret')
    return dict(recipe=route['recipe'], input_mode=route['input_mode'], mode=route['mode'],
                source_register=route['source'], saved_cursor_register=route['saved'],
                input_saved_cursor_register=route['input_saved'], key_register=route['key'],
                target_register=route['target'], dispatch_form=route['tail'],
                native_residual_kind='target_pointer' if ret else 'updated_key',
                anchor_rva=hex(route['anchor']), delta_field_rva=hex(route['field']),
                delta_field_file_offset=hex(route['field_at']),
                source_direction='forward' if route['advance'] else 'reverse',
                source_read_bias=route['bias'], source_advance_after_read=route['advance'],
                saved_advance_bytes=8, dispatch_stack_net_bytes=0, native_residual_offset_from_F=-8,
                relocation_type=10, relocation_raw_hex='00' * 8)


def _pointer(preferred):
    return {'symbol': 'synthetic_loaded_pointer', 'source': 'synthetic_control_only',
            'term': {'op': 'add', 'args': [{'op': 'const', 'hex': hex(preferred)},
                                          {'op': 'opaque', 'symbol': 'DIR64_load_delta'}]}}


def _affine_value(value):
    if 'value_u64_hex' in value:
        return int(value['value_u64_hex'], 16), 0
    def visit(t):
        if t['op'] == 'const':
            return int(t['hex'], 16), 0
        if t == {'op': 'opaque', 'symbol': 'DIR64_load_delta'}:
            return 0, 1
        if t == {'op': 'opaque', 'symbol': 'runtime_image_base'}:
            return IMAGE_BASE, 1
        assert t['op'] == 'add' and len(t['args']) == 2, 'unreviewed affine tail term'
        a, b = [visit(x) for x in t['args']]
        return (a[0] + b[0]) & M64, a[1] + b[1]
    return visit(value['term'])


def _check_record(record, route, state, memory, source, expected):
    contract = _contract(route)
    assert record['recipe'] == route['recipe'], 'recipe'
    assert (record['input_mode'], record['output_mode']) == (route['input_mode'], route['mode']), 'mode'
    assert record['input_state'] == state and record['pointer_offset_from_S'] == 80, 'input state'
    assert record['pointer_value'] == memory['80']['value'], 'pointer source'
    assert record['preferred_pointer_hex'] == hex(route['preferred']), 'preferred pointer'
    assert record['source_read'] == source, 'source bytes or independent offset'
    assert record['relocation'] == {'field_rva': hex(route['field']), 'type': 10,
                                    'raw_hex': '00' * 8, 'file_offset': hex(route['field_at'])}, 'DIR64 record'
    result = record['result']
    assert all(result.get(k) == v for k, v in contract.items()), 'result profile contract'
    assert all(result.get(k) == v for k, v in expected.items()), 'independent integer formula'
    cursor = route['preferred'] + route['bias'] + route['advance'] - IMAGE_BASE
    assert result['source_cursor_rva'] == hex(cursor), 'result cursor'
    assert result['source_read_preferred_va_hex'] == hex(route['preferred'] + route['bias']), 'preferred read'
    assert result['source_cursor_preferred_va_hex'] == hex(cursor + IMAGE_BASE), 'preferred cursor'
    assert record['output_state'] == dict(handler_rva=expected['next_target_rva'], source_cursor_rva=hex(cursor),
                                        rolling_key_hex=expected['rolling_key_hex'],
                                        saved_cursor_offset_from_S=88, frame_offset_from_S=-512), 'output state'
    assert record['next_contract'] == {k: contract[k] for k in (
        'mode', 'source_register', 'saved_cursor_register', 'key_register', 'target_register', 'dispatch_form')}, 'next contract'
    assert len(record['effects']) == 1, 'single committed store'
    effect = record['effects'][0]
    assert (effect['offset_from_S'], effect['bytes']) == (-520, 8), 'frame-8 extent'
    assert effect['overwritten'] == memory['-520']['value'], 'old sentinel'
    if route['tail'].endswith('_ret'):
        assert effect['purpose'] == 'native_dispatch_residual', 'RET residual purpose'
        assert _affine_value(effect['value']) == ((IMAGE_BASE + int(expected['next_target_rva'], 16)) & M64, 1), 'RET target residual'
    else:
        assert effect['purpose'] == 'native_key_residual', 'JMP residual purpose'
        assert _affine_value(effect['value']) == (int(expected['rolling_key_hex'], 16), 0), 'JMP key residual'


def _json_safe(value):
    if isinstance(value, dict):
        for item in value.values():
            _json_safe(item)
    elif isinstance(value, list):
        for item in value:
            _json_safe(item)
    elif isinstance(value, int):
        assert abs(value) <= 2 ** 53 - 1
    else:
        assert value is None or isinstance(value, (str, bool, float))


def audit_registry_controls(raw, pe, relocations):
    """Return synthetic preparation controls and independent source evidence.

    This function does not write outputs or commit a source handoff. Raising
    AssertionError means the main validator must fail, not publish a pass.
    """
    assert _sha_bytes(raw) == ORIGINAL_SHA256
    independent_pe, relocation_directory = _manual_pe(raw)
    assert independent_pe == pe and int(independent_pe['image_base'], 16) == IMAGE_BASE
    independent_relocations = _manual_relocations(raw, independent_pe, relocation_directory)
    specs = switch_specs()
    assert set(specs) == {route['recipe'] for route in ROUTES}
    evidence, formula_controls, negatives, oracle_negatives = {}, [], [], []
    counts = dict(positive_preparations=0, same_mode_positive_preparations=0,
                  producer_rejections=0, registry_rejections=0, dispatcher_rejections=0,
                  immutable_input_checks=0, original_instruction_records=0)
    def remember(path, role):
        relative = str(path.relative_to(ROOT)).replace('\\', '/')
        digest = _sha_bytes(path.read_bytes())
        evidence[relative] = {'path': relative, 'sha256': digest, 'role': role}
        return digest
    def check_prepare(route, proof, state, dump, *, label, expected_reason=None,
                      input_mode=None, image=None, layout=None, relocation_map=None, version=ORIGINAL_SHA256):
        local_state, local_proof = deepcopy(state), deepcopy(proof)
        memory = WordTraceMemory.from_dump('saved_stack_base', deepcopy(dump))
        old_state, old_proof, old_memory = deepcopy(local_state), deepcopy(local_proof), deepcopy(memory.dump())
        output = project_source_handoff(raw if image is None else image, pe if layout is None else layout,
                                        relocations if relocation_map is None else relocation_map,
                                        local_proof, route['input_mode'] if input_mode is None else input_mode,
                                        local_state, memory, 1, version)
        assert local_state == old_state and local_proof == old_proof and memory.dump() == old_memory, label + ': input mutation'
        counts['immutable_input_checks'] += 3
        if expected_reason is None:
            assert output['supported'], (label, output)
            return output['record']
        assert not output['supported'] and output['reason'] == expected_reason, (label, output)
        counts['producer_rejections'] += 1
        negatives.append({'recipe': route['recipe'], 'label': label, 'reason': output['reason'],
                          'checked_by': 'producer_source_preparation', 'state_memory_proof_unchanged': True,
                          'scope': 'Synthetic direct preparation input; not a natural game-file path or event commit.'})
        return None
    for route in ROUTES:
        folder = ROOT / 'artifacts/game-research' / route['folder']
        graph_path = folder / 'switches' / f'rva-{int(route["root"], 16):x}.json'
        case_path = folder / 'cases' / f'{route["case_id"]}.json'
        summary_path, validation_path = folder / 'summary.json', folder / 'validation.json'
        graph_digest = remember(graph_path, 'frozen original fixed-profile graph')
        case_digest = remember(case_path, 'frozen actual source-pointer record; not the synthetic S geometry')
        remember(summary_path, 'frozen case/hash index')
        remember(validation_path, 'frozen validation/hash index')
        original = _read(graph_path)
        graph = original['graph']
        case, summary, validation = _read(case_path), _read(summary_path), _read(validation_path)
        assert validation['passed'] and summary['source']['sha256'] == original['source']['sha256'] == ORIGINAL_SHA256
        old_hashes = {str(Path(k)): v for k, v in validation['outputs_sha256'].items()}
        assert old_hashes[str(case_path.relative_to(ROOT))] == case_digest
        assert old_hashes[str(graph_path.relative_to(ROOT))] == graph_digest
        metas = [m for m in summary['cases'] if m['id'] == route['case_id']]
        assert len(metas) == 1 and metas[0]['sha256'] == case_digest
        prior_prefix = case['initial']['source_switch']
        assert prior_prefix['preferred_pointer_hex'] == hex(route['preferred'])
        assert prior_prefix['parent_mode'] == route['input_mode']
        assert ROOT / prior_prefix['handler_file'] == graph_path and prior_prefix['handler_sha256'] == graph_digest
        for block in graph['blocks']:
            for row in block['instructions']:
                encoded = bytes.fromhex(row['bytes'])
                at = _offset(independent_pe, int(row['rva'], 16), len(encoded))
                assert at == int(row['file_offset'], 16) and raw[at:at + len(encoded)] == encoded
                assert int(row['va'], 16) == IMAGE_BASE + int(row['rva'], 16)
                counts['original_instruction_records'] += 1
        graph_before = deepcopy(graph)
        proof = recognize_switch(graph, route['input_mode'])
        assert graph == graph_before and proof['supported'] and proof == original['recognition']
        contract = _contract(route)
        assert all(proof.get(k) == v for k, v in contract.items())
        assert specs[route['recipe']]['profile_contract'] == contract and 'operation' not in specs[route['recipe']]
        helper_path = ROOT / specs[route['recipe']]['recognizer_helper_path']
        assert _sha_bytes(helper_path.read_bytes()) == specs[route['recipe']]['recognizer_helper_sha256']
        assert _offset(independent_pe, route['field'], 8) == route['field_at']
        assert independent_relocations[route['field']] == relocations[route['field']] == 10
        assert raw[route['field_at']:route['field_at'] + 8] == bytes(8)
        source_rva = route['preferred'] - IMAGE_BASE + route['bias']
        source_at = _offset(independent_pe, source_rva, 4)
        assert source_at is not None
        source = {'rva': hex(source_rva), 'file_offset': hex(source_at), 'bytes': 4,
                  'raw_hex': raw[source_at:source_at + 4].hex()}
        assert prior_prefix['source_read'] == source
        expected = _formula(route, route['preferred'], struct.unpack_from('<I', raw, source_at)[0])
        state = dict(handler_rva=route['root'], source_cursor_rva='0x123f1000',
                     rolling_key_hex='0xaabbccdd01234567', saved_cursor_offset_from_S=80, frame_offset_from_S=-512)
        dump = {'80': {'bytes': 8, 'value': _pointer(route['preferred'])},
                '-520': {'bytes': 8, 'value': {'symbol': 'synthetic_sentinel',
                                               'value_u64_hex': '0x1122334455667788', 'source': 'synthetic_control_only'}}}
        record = check_prepare(route, proof, state, dump, label='minimal-synthetic-positive')
        _check_record(record, route, state, dump, source, expected)
        counts['positive_preparations'] += 1
        counts['same_mode_positive_preparations'] += int(route['input_mode'] == route['mode'])
        formula_controls.append({'recipe': route['recipe'], 'input_mode': route['input_mode'], 'output_mode': route['mode'],
                                 'root_rva': route['root'], 'preferred_pointer_hex': hex(route['preferred']),
                                 'source': source, 'expected_formula': expected, 'expected_profile_contract': contract,
                                 'synthetic_input_state': state, 'synthetic_memory': dump,
                                 'actual_prepared_record': record, 'graph_file': str(graph_path.relative_to(ROOT)).replace('\\', '/'),
                                 'graph_sha256': graph_digest, 'actual_pointer_case_file': str(case_path.relative_to(ROOT)).replace('\\', '/'),
                                 'actual_pointer_case_sha256': case_digest,
                                 'scope': 'One pure preparation on an artificial two-cell S dictionary. Its P/source DWORD is from frozen evidence; no natural ancestry, commit or execution is claimed.'})
        def bad(label, reason, *, changed_proof=None, changed_state=None, changed_dump=None, **kwargs):
            return check_prepare(route, proof if changed_proof is None else changed_proof,
                                 state if changed_state is None else changed_state,
                                 dump if changed_dump is None else changed_dump,
                                 label=label, expected_reason=reason, **kwargs)
        bad('wrong-input-mode', 'handoff_input_contract_not_proved', input_mode='unregistered_mode')
        wrong_state = deepcopy(state); wrong_state['handler_rva'] = hex(int(route['root'], 16) + 1)
        bad('wrong-handler-root', 'handoff_input_contract_not_proved', changed_state=wrong_state)
        wrong_proof = deepcopy(proof); wrong_proof['supported'] = False
        bad('unsupported-profile', 'handoff_input_contract_not_proved', changed_proof=wrong_proof)
        wrong_proof = deepcopy(proof); wrong_proof['recipe'] = 'unregistered_source_recipe'
        bad('unknown-profile-recipe', 'handoff_input_contract_not_proved', changed_proof=wrong_proof)
        wrong_proof = deepcopy(proof); wrong_proof['source_read_bias'] += 1
        bad('profile-contract-bias', 'handoff_profile_contract_changed', changed_proof=wrong_proof)
        wrong_proof = deepcopy(proof); wrong_proof['delta_field_file_offset'] = hex(route['field_at'] + 1)
        bad('profile-contract-field-offset', 'handoff_profile_contract_changed', changed_proof=wrong_proof)
        bad('wrong-declared-source-version', 'handoff_original_version_not_proved', version='00' * 32)
        wrong_proof = deepcopy(proof); wrong_proof['original_sha256'] = '00' * 32
        bad('wrong-profile-source-version', 'handoff_original_version_not_proved', changed_proof=wrong_proof)
        wrong_pe = deepcopy(pe); wrong_pe['image_base'] = '0x190000000'
        bad('wrong-preferred-image-base', 'handoff_preferred_base_changed', layout=wrong_pe)
        wrong_pe = deepcopy(pe)
        section = [s for s in wrong_pe['sections'] if s['rva'] <= route['field'] < s['rva'] + max(s['virtual_size'], s['raw_size'])]
        assert len(section) == 1
        section[0]['raw_offset'] += 1
        bad('fake-PE-DIR64-file-location', 'handoff_DIR64_location_not_proved', layout=wrong_pe)
        wrong_relocs = dict(relocations); wrong_relocs.pop(route['field'])
        bad('missing-DIR64-entry', 'handoff_DIR64_not_proved', relocation_map=wrong_relocs)
        wrong_relocs = dict(relocations); wrong_relocs[route['field']] = 3
        bad('wrong-relocation-type', 'handoff_DIR64_not_proved', relocation_map=wrong_relocs)
        wrong_image = bytearray(raw); wrong_image[route['field_at']] = 1
        bad('nonzero-original-field', 'handoff_raw_zero_field_not_proved', image=wrong_image)
        del wrong_image
        wrong_dump = deepcopy(dump); wrong_dump['80']['value'] = {'symbol': 'synthetic_unknown_pointer', 'source': 'synthetic_control_only'}
        bad('unknown-pointer', 'handoff_source_pointer_not_proved', changed_dump=wrong_dump)
        wrong_dump = deepcopy(dump); del wrong_dump['80']
        bad('missing-pointer-bytes', 'handoff_source_pointer_not_proved', changed_dump=wrong_dump)
        wrong_dump = deepcopy(dump); wrong_dump['80']['bytes'] = 7
        bad('partial-seven-byte-pointer', 'handoff_source_pointer_not_proved', changed_dump=wrong_dump)
        wrong_dump = deepcopy(dump); wrong_dump['80']['value'] = _pointer(IMAGE_BASE + 0x96a854 - route['bias'])
        assert _offset(independent_pe, 0x96a854, 4) is None
        bad('source-virtual-only-without-raw', 'handoff_encoded_source_unavailable', changed_dump=wrong_dump)
        wrong_dump = deepcopy(dump); wrong_dump['80']['value'] = _pointer(IMAGE_BASE + pe['image_size'] + 4096)
        bad('source-outside-image', 'handoff_encoded_source_unavailable', changed_dump=wrong_dump)
        # Keep the real field in the shortened in-memory image, but arrange
        # a synthetic source at its very last declared four-byte raw range.
        last = max((s for s in independent_pe['sections'] if s['raw_size'] >= 4 and
                    s['raw_offset'] + s['raw_size'] <= len(raw)), key=lambda s: s['raw_offset'] + s['raw_size'])
        last_rva = last['rva'] + last['raw_size'] - 4
        last_at = _offset(independent_pe, last_rva, 4)
        assert last_at is not None and last_at > route['field_at'] + 8
        wrong_dump = deepcopy(dump); wrong_dump['80']['value'] = _pointer(IMAGE_BASE + last_rva - route['bias'])
        bad('truncated-encoded-word', 'handoff_encoded_source_truncated', changed_dump=wrong_dump, image=raw[:last_at + 3])
        for label in ('wrong-mode', 'unknown-root', 'changed-original-byte', 'changed-file-location', 'changed-edge'):
            changed = deepcopy(graph); mode = route['input_mode']
            if label == 'wrong-mode':
                mode = 'unregistered_mode'
            elif label == 'unknown-root':
                changed['root_rvas'] = [hex(int(route['root'], 16) + 1)]
            elif label == 'changed-original-byte':
                row = changed['blocks'][0]['instructions'][0]
                encoded = bytearray.fromhex(row['bytes']); encoded[-1] ^= 1; row['bytes'] = encoded.hex()
            elif label == 'changed-file-location':
                row = changed['blocks'][0]['instructions'][0]; row['file_offset'] = hex(int(row['file_offset'], 16) + 1)
            else:
                changed['edges'][0]['to'] = hex(int(changed['edges'][0]['to'], 16) + 1)
            unchanged = deepcopy(changed)
            rejected = recognize_switch(changed, mode)
            assert changed == unchanged and not rejected['supported'], (route['recipe'], label, rejected)
            counts['registry_rejections'] += 1
            negatives.append({'recipe': route['recipe'], 'label': label, 'reason': rejected['reason'],
                              'checked_by': 'registry_recognition', 'graph_unchanged': True,
                              'scope': 'Synthetic graph/mode mutation of a frozen original profile.'})
        # These deliberately bad records are never returned by a patched
        # producer. Only this independent oracle rejects them; counts stay
        # separate from all real producer/registry rejection controls above.
        for label in ('decoded-key-high32', 'frame-residual-offset', 'cursor-advance', 'output-mode', 'saved-advance', 'dispatch-residual-kind'):
            changed = deepcopy(record)
            if label == 'decoded-key-high32':
                key = int(expected['rolling_key_hex'], 16) ^ (1 << 32)
                changed['result']['rolling_key_hex'] = changed['output_state']['rolling_key_hex'] = hex(key)
                if not route['tail'].endswith('_ret'):
                    changed['effects'][0]['value'] = {'symbol': hex(key), 'value_u64_hex': hex(key), 'source': 'key_save_residual'}
            elif label == 'frame-residual-offset':
                changed['effects'][0]['offset_from_S'] += 8
            elif label == 'cursor-advance':
                cursor = int(changed['output_state']['source_cursor_rva'], 16) + 4
                changed['output_state']['source_cursor_rva'] = changed['result']['source_cursor_rva'] = hex(cursor)
                changed['result']['source_cursor_preferred_va_hex'] = hex(cursor + IMAGE_BASE)
            elif label == 'output-mode':
                changed['output_mode'] = changed['result']['mode'] = changed['next_contract']['mode'] = 'unregistered_mode'
            elif label == 'saved-advance':
                changed['output_state']['saved_cursor_offset_from_S'] += 8
            else:
                if route['tail'].endswith('_ret'):
                    changed['effects'][0]['value'] = {'value_u64_hex': expected['rolling_key_hex']}
                else:
                    changed['effects'][0]['value'] = {'term': {'op': 'add', 'args': [
                        {'op': 'opaque', 'symbol': 'runtime_image_base'},
                        {'op': 'const', 'hex': expected['next_target_rva']}]}}
            rejected = False
            try:
                _check_record(changed, route, state, dump, source, expected)
            except AssertionError as error:
                rejected = True
                oracle_negatives.append({'recipe': route['recipe'], 'label': label, 'reason': str(error),
                                         'checked_by': 'independent_projection_oracle_only', 'producer_rejection_claimed': False})
            assert rejected, (route['recipe'], label, 'independent oracle accepted corrupted output')
    rejected = False
    try:
        switch_dispatch('unregistered_source_recipe', ROUTES[0]['preferred'], 0)
    except ValueError as error:
        rejected = True
        counts['dispatcher_rejections'] += 1
        negatives.append({'label': 'unknown-dispatcher-recipe', 'reason': str(error),
                          'checked_by': 'registry_dispatcher', 'scope': 'No source effect or mutable state is supplied.'})
    assert rejected
    assert counts['positive_preparations'] == 5 and counts['same_mode_positive_preparations'] == 1
    assert counts['producer_rejections'] == 95 and counts['registry_rejections'] == 25 and len(oracle_negatives) == 30
    result = {'passed': True, 'scope': 'Synthetic pure-preparation controls only; no natural steps, event commits, native execution or extra game-memory acquisitions.',
              'whole_original_sha256': ORIGINAL_SHA256, 'registered_profiles': 5, **counts,
              'formula_controls': formula_controls, 'negative_fixtures': negatives,
              'oracle_negative_fixtures': oracle_negatives, 'monkeypatch_used': False,
              'independent_helpers': [{'path': str(Path(__file__).relative_to(ROOT)).replace('\\', '/'),
                                       'sha256': _sha_bytes(Path(__file__).read_bytes())}],
              'evidence_files': list(evidence.values()),
              'limits': ['The main validator separately proves real natural/replay event ordering, commits, mode transitions, event bounds and failure0commit behavior.',
                         'Producer source preparation assumes a previously recognized proof and caller-verified whole image; synthetic malformed image copies here exercise its internal guards only.',
                         'Output-record corruption controls are independent-oracle rejections, never producer rejection or observed game behavior.']}
    _json_safe(result)
    return result
