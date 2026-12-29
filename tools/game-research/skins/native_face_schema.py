"""Read the shipped face schema; never infer a face from an image.

The archive is the authority for bindings and version changes. Saved preset
floats independently check integer conversion. Neither proves native runtime
quaternion composition or final rendered equivalence.
"""
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import struct

from decode_star_face_presets import parse, walk

ROOT = Path(__file__).resolve().parents[3]
FACE = ROOT / 'artifacts/game-research/test-stars-20261103/blender/source/features/face'


def scalar(fields, number, default=None):
    return next((v for f, w, v in fields if f == number and w == 0), default)


def text_field(fields, number):
    return next((v.decode('utf8') for f, w, v in fields if f == number and w == 2), '')


@lru_cache(maxsize=1)
def archives():
    raw = (FACE / 'avatar_face_custom_config_data_archive.bytes').read_bytes()
    versions, hero_types = {}, {}
    for field, wire, blob in parse(raw):
        if wire != 2:
            continue
        fields = parse(blob)
        if field == 1:
            versions[scalar(fields, 1)] = (blob, fields)
        elif field == 2:
            hero_types[scalar(fields, 1)] = scalar(fields, 2)
    assert sorted(versions) == [0, 1, 2, 3, 4]
    return versions, hero_types


@lru_cache(maxsize=5)
def schema(version=4):
    blob, _ = archives()[0][version]
    result = {}
    for path, fields in walk(blob):
        ident = scalar(fields, 3)
        inner_fields = [(f, v) for f, w, v in fields if f in (100, 101) and w == 2]
        if ident is None or not text_field(fields, 1) or len(inner_fields) != 1:
            continue
        field, inner = inner_fields[0]
        values = parse(inner)
        entry = {'id': ident, 'name': text_field(fields, 1),
                 'type': scalar(fields, 2), 'schema_path': list(path),
                 'property': text_field(values, 1), 'right_property': text_field(values, 2),
                 'source_field': field, 'inverse': bool(scalar(values, 8, 0)),
                 'ranges': {}}
        if field == 100:
            entry.update(control_id=scalar(values, 2), axis=scalar(values, 3))
        else:
            for n, w, value in values:
                if w == 2 and n in (4, 5, 6, 7):
                    limits = {f: struct.unpack('<f', v)[0] for f, w, v in parse(value) if w == 5}
                    entry['ranges'][str(n)] = [limits[1], limits[2]]
        if ident in result:
            raise ValueError(f'duplicate schema ID {ident}')
        result[ident] = entry
    return result


@lru_cache(maxsize=1)
def presets():
    result = []
    for field, wire, blob in parse((FACE / 'avatar_face_custom_data_archive.bytes').read_bytes()):
        fields = parse(blob)
        ids = [v for f, w, v in fields if f == 6 and w == 0]
        q = [v for f, w, v in fields if f == 8 and w == 0]
        floats = [v for f, w, v in fields if f == 7 and w == 2]
        assert len(q) == 2 * len(ids) and len(floats) == len(ids)
        values = {ident: {f: struct.unpack('<f', v)[0] for f, w, v in parse(b) if w == 5}
                  for ident, b in zip(ids, floats)}
        result.append({'name': text_field(fields, 2), 'version': scalar(fields, 4),
                       'heroes': [v for f, w, v in fields if f == 5 and w == 0],
                       'ids': ids, 'quantized': q, 'floats': values})
    return result


def hero_layout(hero=1000001):
    # Derive ordering from this hero's shipped preset, not another hero's JSON.
    matches = [p for p in presets() if p['name'].startswith('female_asian_onmyoji') and hero in p['heroes']]
    if hero != 1000001 or not matches:
        raise ValueError('only the audited Kurumi layout is supported')
    ids = matches[0]['ids']
    assert len(ids) == 329 and ids == sorted(ids)
    assert all(p['ids'] == ids and p['version'] == 4 for p in matches)
    assert archives()[1][hero] == 2
    return list(ids)


def component_schema(ident, version=4):
    data = schema(version)
    if ident in data:
        return data[ident], 0
    for channel in (1, 2):
        entry = data.get(ident - channel)
        if entry and entry['type'] == 4:
            return entry, channel
    raise ValueError(f'unmapped parameter {ident} in version {version}')


def decode_component(ident, integer, version=4):
    entry, channel = component_schema(ident, version)
    if not isinstance(integer, int):
        raise ValueError('integer face payload required')
    if entry['source_field'] == 100:
        if not 0 <= integer <= 100:
            raise ValueError(f'geometry value out of range: {ident}')
        return integer / 50 - 1
    if entry['type'] == 2:
        if integer < 0:
            raise ValueError('negative cosmetic resource ID')
        return integer
    if not 0 <= integer <= 100:
        raise ValueError(f'cosmetic value out of range: {ident}')
    if entry['type'] == 4:
        # Stored preset pairs demonstrate an offset, NOT interval interpolation.
        # Below-minimum legacy float values can collapse to the same integer;
        # these collisions are reported by the audit, not silently "validated".
        lo, hi = entry['ranges'][str(5 + channel)]
        return lo + integer / 100
    lo, hi = entry['ranges']['4']
    # The inverse flag controls slider presentation. The serialized integers
    # follow the underlying property; e.g. preset q=46 stores roughness=.465.
    fraction = integer / 100
    return lo + (hi - lo) * fraction


def migration_operations(source_version, hero=1000001):
    fields = archives()[0][source_version][1]
    packed = next(v for f, w, v in fields if f == 3 and w == 2)
    result = []
    for f, w, blob in parse(packed):
        row = parse(blob)
        heroes = [v for f, w, v in row if f == 4 and w == 0]
        defaults = [v for f, w, v in row if f == 5 and w == 0]
        assert len(heroes) == len(defaults)
        if hero in heroes:
            result.append({'index': scalar(row, 1), 'id': scalar(row, 2),
                           'opcode': scalar(row, 3), 'hero_default': defaults[heroes.index(hero)]})
    return result


def geometry_bindings(avatar, version=4):
    controls = {c['controlID']: c for c in avatar['m_FaceControls']}
    result = {}
    for ident, entry in schema(version).items():
        if entry['source_field'] != 100:
            continue
        cid, axis = entry['control_id'], entry['axis']
        control = controls[cid]
        assert control['name'] == entry['property'] and axis in (0, 1, 2)
        axis_data = control['xyz'[axis] + 'Axis']
        assert axis_data['enabled']
        # Current data has no nonzero symmetry modes; reject future new modes.
        assert axis_data['controlSymmetryMode'] == 0 and axis_data['forceSymmetryValue'] == 0
        result[ident] = (cid, axis)
    assert len(result) == 252
    return result


def source_fingerprints():
    names = ['avatar_face_custom_config_data_archive.bytes', 'avatar_face_custom_data_archive.bytes',
             'ch_f_avatar_data.json', 'face-runtime.json']
    return {n: hashlib.sha256((FACE / n).read_bytes()).hexdigest() for n in names}
