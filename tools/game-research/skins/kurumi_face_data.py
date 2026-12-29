"""Decode the customer's shared face data and its shipped version/parameter schema."""
import base64
import hashlib
import json
import lzma
from pathlib import Path
import struct
import sys

from decode_star_face_presets import parse, walk
from native_face_schema import hero_layout, decode_component, migration_operations
from native_face_versions import decode_source,migrate_strict,UnverifiedMigration

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s'
FACE = ROOT / 'artifacts/game-research/test-stars-20261103/blender/source/features/face'


def main():
    response = json.loads((OUT / 'face-share-response.json').read_text('utf8'))
    assert response['code'] == 200 and response['result']['shareType'] == 'FACE'
    share = json.loads(response['result']['shareBody'])
    assert share['faceContent'].startswith('NARAKA-')
    packed = base64.b64decode(share['faceContent'][7:], validate=True)
    size1, size2 = struct.unpack_from('<II', packed, 5)
    assert size1 == size2 and size1 < 1000000
    prop = packed[0]
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1,
        'dict_size': struct.unpack_from('<I', packed, 1)[0], 'lc': prop % 9, 'lp': prop // 9 % 5, 'pb': prop // 45}])
    plain = decoder.decompress(packed[13:], max_length=size1 + 1)
    assert len(plain) == size1
    numbers = json.loads(plain)
    assert numbers[:2] == [1000001, 2] and len(numbers) == 658
    directory=OUT/'native-face';directory.mkdir(exist_ok=True)
    (directory/'customer-source-version.json').write_text(json.dumps(decode_source(numbers),ensure_ascii=False,indent=2),'utf8')
    if '--allow-latest-schema-candidate' not in sys.argv:
        try:migrate_strict(numbers)
        except UnverifiedMigration as error:
            print('SOURCE_VERSION_DECODED; STRICT_MIGRATION_REJECTED:',error)
            print('No candidate or legacy study input was overwritten.')
            raise SystemExit(2)
    versions = [parse(blob) for f, w, blob in parse((FACE / 'avatar_face_custom_config_data_archive.bytes').read_bytes()) if f == 1]
    latest = next(entry for entry in versions if (1, 0, 4) in entry)
    latest_blob = next(blob for f, w, blob in parse((FACE / 'avatar_face_custom_config_data_archive.bytes').read_bytes()) if f == 1 and (1, 0, 4) in parse(blob))
    schemas = {}
    for _, fields in walk(latest_blob):
        ident = next((v for f, w, v in fields if f == 3 and w == 0), None)
        title = next((v.decode() for f, w, v in fields if f == 1 and w == 2), None)
        inner = next((v for f, w, v in fields if f in (100, 101) and w == 2), None)
        if ident is not None and title and inner:
            sub = parse(inner)
            ranges = {}
            for field, wire, value in sub:
                if field in [4, 5, 6, 7] and wire == 2:
                    limits = dict((f, struct.unpack('<f', v)[0]) for f, w, v in parse(value) if w == 5)
                    ranges[str(field)] = [limits[1], limits[2]]
            schemas[ident] = {'name': title, 'type': next(v for f, w, v in fields if f == 2 and w == 0),
                             'inverse': any(f == 8 and w == 0 and v == 1 for f, w, v in sub),
                             'ranges': ranges,
                             'property': next((v.decode() for f, w, v in sub if f == 1 and w == 2), '')}
    ids = hero_layout(numbers[0])
    assert len(ids) == 329 and ids[-1] == 240006
    # Shipped v3 migration inserts lip metallic at position 328; v2 has 328 pairs.
    migration = next(entry for entry in versions if (1, 0, 3) in entry)
    operations = parse(next(v for f, w, v in migration if f == 3 and w == 2))
    operation = parse(operations[0][2])
    assert (1, 0, 328) in operation and (2, 0, 240006) in operation and (3, 0, 1) in operation
    assert ids[:-1][-1] == 240005
    values = {}
    for ident, a, b in zip(ids[:-1], numbers[2::2], numbers[3::2]):
        pair = [decode_component(ident, a), decode_component(ident, b)]
        values[str(ident)] = dict(zip(['1', '2'], pair))
    values['240006'] = {'1': 0., '2': 0.}
    payload = {'hero_id': numbers[0], 'source_version': numbers[1], 'source_parameter_pairs': 328,
               'candidate_parameter_pairs': 329, 'parameters': values, 'schemas': schemas,
               'scalar_ranges_applied': True,
               'native_import_verified': False,
               'unverified_migrations': [op for op in migration_operations(numbers[1], numbers[0]) if op['opcode'] != 1],
               'decode_scope': 'latest-schema candidate; source-version values and pending migration in native-face/customer-source-decode.json',
               'color_quantizer': 'minimum + q/100; inverse flag is UI presentation only',
               'cosmetic_ids': sorted({int(v['1']) for v in values.values() if v['1'] >= 1400000}),
               'source_image_sha256': hashlib.sha256(Path('C:/Users/Administrator/Pictures/63899901551777.png').read_bytes()).hexdigest(),
               'decompressed_bytes': len(plain),
               'migration': 'metallic insertion applied; version 2 roughness opcode 3 remains unverified'}
    (directory / 'customer-latest-schema-candidate.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), 'utf8')
    print(json.dumps({k: v for k, v in payload.items() if k not in ['parameters', 'schemas']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
