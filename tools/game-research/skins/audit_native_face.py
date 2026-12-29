"""Source-oracle checks for face import. No image fitting or game execution."""
import base64
from collections import Counter
import hashlib
import json
import lzma
from pathlib import Path
import struct

import numpy as np

from native_face_schema import (FACE, ROOT, archives, schema, presets, hero_layout,
                               component_schema, decode_component, migration_operations,
                               geometry_bindings, source_fingerprints)
from compile_kurumi import face_geometry

OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s/native-face'


def customer_numbers():
    response = json.loads((OUT.parent / 'face-share-response.json').read_text('utf8'))
    content = json.loads(response['result']['shareBody'])['faceContent']
    assert content.startswith('NARAKA-')
    packed = base64.b64decode(content[7:], validate=True)
    length, duplicate = struct.unpack_from('<II', packed, 5)
    assert length == duplicate and length < 1_000_000
    prop = packed[0]
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[{
        'id': lzma.FILTER_LZMA1, 'dict_size': struct.unpack_from('<I', packed, 1)[0],
        'lc': prop % 9, 'lp': prop // 9 % 5, 'pb': prop // 45}])
    plain = decoder.decompress(packed[13:], max_length=length + 1)
    assert len(plain) == length
    values = json.loads(plain)
    assert len(values) % 2 == 0 and all(type(v) is int for v in values)
    return values


def audit_presets():
    groups = {}
    collisions, failures = [], []
    for preset in presets():
        if not preset['name'].startswith('female_asian_'):
            continue
        assert preset['version'] == 4
        for index, ident in enumerate(preset['ids']):
            entry, channel = component_schema(ident)
            kind = 'geometry' if entry['source_field'] == 100 else (
                'item' if entry['type'] == 2 else 'color' if entry['type'] == 4 else 'scalar')
            tally = groups.setdefault(kind, {'checked': 0, 'passed': 0, 'max_error': 0., 'collisions': 0})
            for side in (1, 2):
                actual = preset['floats'][ident][side]
                integer = preset['quantized'][2 * index + side - 1]
                decoded = decode_component(ident, integer)
                error = abs(decoded - actual)
                tolerance = 0 if kind == 'item' else .010001 if kind == 'geometry' else .005001
                if kind == 'scalar':
                    lo, hi = entry['ranges']['4']
                    tolerance = abs(hi - lo) * .005 + .000001
                row = {'preset': preset['name'], 'id': ident, 'side': side,
                       'integer': integer, 'shipped_float': actual, 'decoded': decoded, 'error': error}
                tally['checked'] += 1
                limits = entry['ranges'][str(channel + 5)] if kind == 'color' else (
                    entry['ranges'].get('4') if kind == 'scalar' else None)
                clipped = limits and ((integer == 0 and actual < limits[0] - .000001) or
                                      (integer == 100 and actual > limits[1] + .000001))
                if clipped:
                    row['reason'] = 'float outside schema bounds collapsed to boundary integer; not reversible'
                    tally['collisions'] += 1
                    collisions.append(row)
                else:
                    tally['max_error'] = max(tally['max_error'], error)
                    if error <= tolerance:
                        tally['passed'] += 1
                    else:
                        failures.append(row)
    return groups, collisions, failures


def main():
    OUT.mkdir(exist_ok=True)
    avatar = next(iter(json.loads((FACE / 'ch_f_avatar_data.json').read_text('utf8')).values()))['tree']
    bindings = geometry_bindings(avatar)
    layout = hero_layout()
    specs = []
    for ident in layout:
        entry, channel = component_schema(ident)
        row = {'id': ident, **entry, 'component': channel}
        row['id'] = ident
        if ident in bindings:
            cid, axis = bindings[ident]
            control = next(v for v in avatar['m_FaceControls'] if v['controlID'] == cid)
            curve = control['xyz'[axis] + 'Axis']
            row['negative_endpoint'] = curve['minPoint']['bonePoses']
            row['positive_endpoint'] = curve['maxPoint']['bonePoses']
            row['bones'] = {p['boneIndex']: avatar['m_AvatarBones'][p['boneIndex']]['m_Name']
                            for point in ('minPoint', 'maxPoint') for p in curve[point]['bonePoses']}
        specs.append(row)
    (OUT / 'parameter-map.json').write_text(json.dumps({'version': 4, 'hero': 1000001,
        'ids': layout, 'parameters': specs, 'source_sha256': source_fingerprints()}, ensure_ascii=False, indent=2), 'utf8')
    native_preset = next(p for p in presets() if p['name'] == 'female_asian_onmyoji')
    neutral = list(native_preset['quantized'])
    for index, ident in enumerate(layout):
        if ident in bindings:
            neutral[index * 2:index * 2 + 2] = [50, 50]
    cases = []
    for name, overrides in [('neutral', {}), ('eye-rotation-A-min', {110003: 0}),
                             ('eye-rotation-A-max', {110003: 100}),
                             ('eye-rotation-B-max', {110004: 100}),
                             ('eye-rotation-A-B-combined', {110003: 100, 110004: 100}),
                             ('lower-lip-rotation-max', {130404: 100})]:
        q = list(neutral)
        for ident, integer in overrides.items():
            offset = 2 * layout.index(ident)
            q[offset:offset+2] = [integer, integer]
        cases.append({'name': name, 'version': 4, 'hero': 1000001,
                      'overrides': overrides, 'ids': layout, 'quantized': q})
    (OUT / 'native-oracle-cases.json').write_text(json.dumps({
        'status': 'data fixtures only; not game-importable image files',
        'source': 'shipped Kurumi preset, neutral geometric values, source-bound slider extrema',
        'purpose': 'native single-axis and combined-axis comparison, never reference-image fitting',
        'cases': cases}, ensure_ascii=False, indent=2), 'utf8')
    groups, collisions, failures = audit_presets()
    nums = customer_numbers()
    assert nums[:2] == [1000001, 2] and len(nums) == 658
    operations = migration_operations(nums[1], nums[0])
    additions = {op['id']: op for op in operations if op['opcode'] == 1}
    source_ids = [i for i in layout if i not in additions]
    assert len(source_ids) * 2 + 2 == len(nums)
    raw_parameters = {str(i): {str(side): decode_component(i, nums[2 + index * 2 + side - 1], nums[1])
                               for side in (1, 2)} for index, i in enumerate(source_ids)}
    for op in operations:
        assert layout[op['index']] == op['id']
    pending = [op for op in operations if op['opcode'] != 1]
    customer = {'hero': nums[0], 'source_version': nums[1], 'source_ids': source_ids,
                'source_version_parameters': raw_parameters,
                'migration_operations': operations, 'unverified_migrations': pending,
                'native_import_verified': False,
                'explanation': 'Version 2 decoding only. Opcode 3 semantics require a native oracle; not silently skipped.'}
    (OUT / 'customer-source-decode.json').write_text(json.dumps(customer, ensure_ascii=False, indent=2), 'utf8')
    prior = json.loads((OUT.parent / 'customer-face.json').read_text('utf8'))['parameters']
    parts, runtime, _ = face_geometry(prior)
    new_hashes = {p['name']: hashlib.sha256(np.asarray(p['vertices'], dtype='<f8').tobytes()).hexdigest() for p in parts}
    old_hashes = json.loads((OUT / 'before-refactor-geometry-hashes.json').read_text('utf8'))
    assert new_hashes == old_hashes, 'binding refactor changed geometry'
    mesh_checks = []
    for part in runtime['parts']:
        m = part['mesh']
        oc = np.asarray(m['m_AvatarBoneOffsetCount'])
        starts, counts = oc[::2], oc[1::2]
        assert np.array_equal(starts, np.r_[0, counts.cumsum()[:-1]])
        weights = np.array([w['m_Weight'] for w in m['m_AvatarBoneWeights']])
        sums = [float(weights[s:s+n].sum()) for s, n in zip(starts, counts)]
        assert np.max(np.abs(np.array(sums) - 1)) < 1e-6
        mesh_checks.append({'part': part['name'], 'vertices': len(counts),
                            'zero_influence_vertices': int(sum(counts == 0)),
                            'weight_sum_min': min(sums), 'weight_sum_max': max(sums)})
    report = {'source_oracle': 'shipped independent float and quantized fields',
              'source_sha256': source_fingerprints(), 'preset_groups': groups,
              'quantization_collisions': collisions, 'failures': failures,
              'geometry_binding_count': len(bindings), 'mesh_checks': mesh_checks,
              'refactor_geometry_unchanged': True, 'geometry_sha256': new_hashes,
              'customer_migrations_pending': pending,
              'native_runtime_equivalence': 'NOT VERIFIED',
              'remaining': ['native rotation accumulation and control order',
                            'version 2 opcode 3 migration behavior',
                            'native eye/lip/decal shader and runtime expression baseline'],
              'manual_reference_calibration_used': False}
    (OUT / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
    print(json.dumps({k: v for k, v in report.items() if k in ['preset_groups', 'geometry_binding_count',
        'customer_migrations_pending', 'native_runtime_equivalence', 'refactor_geometry_unchanged']}))
    if failures:
        raise AssertionError(f'{len(failures)} source checks failed; see audit.json')


if __name__ == '__main__':
    main()
