"""Read-only targeted skin research; writes only isolated derived artifacts.

Reuses the already validated bounded container decoder. No game code is loaded.
"""
from __future__ import annotations
import argparse
import bisect
import collections
import gc
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

BASE = Path(__file__).resolve().parents[3]
TOOLS = BASE / 'tools/game-research'
OUT = BASE / 'artifacts/game-research/chain-sword-star'
COMBAT = BASE / 'artifacts/game-research/combat'
ROOT = Path(r'D:\Games\yjwj\Naraka\program')
sys.path[:0] = [str(TOOLS), str(TOOLS / 'python')]
import action_probe
action_probe.OUTPUT = OUT


def bundle_record(data, bundle):
    """Same observed index structure; allow the uint16 range of path counts.

    Some texture bundles contain 10,205 paths, exceeding the combat probe's
    selected-sample limit of 10,000. All individual strings retain its checks.
    """
    needle = bytes([len(bundle)]) + bundle.encode('ascii')
    prefix = data.index(needle)
    if data.find(needle, prefix+1) != -1:
        raise ValueError('Bundle name is not unique')
    position = prefix+1
    first = data[position-70:position-38].decode('ascii')
    second = data[position-37:position-5].decode('ascii')
    if not all(re.fullmatch('[0-9a-f]{32}', x) for x in (first,second)):
        raise ValueError('Invalid index hash fields')
    size = struct.unpack_from('<I', data, position-5)[0]
    cursor = position+len(bundle)
    sentinel,flags,count = struct.unpack_from('<iiH', data, cursor)
    cursor += 10
    if sentinel != -1 or flags != 2:
        raise ValueError('Unsupported index flags')
    assets=[]
    for _ in range(count):
        value,cursor,offset=action_probe.read_index_string(data,cursor)
        if not value.startswith(('assets/', 'packages/')):
            raise ValueError('Invalid asset prefix')
        assets.append({'path':value,'index_data_offset':hex(offset)})
    return {'bundle':bundle, 'index_data_bundle_offset':hex(position),
            'index_record_end':hex(cursor),'asset_count':count,'assets':assets,
            'declared_size':size,'index_hash_first_unknown_semantics':first,
            'index_hash_second_md5':second}


action_probe.bundle_record = bundle_record


def write(name, obj):
    dest = OUT / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(obj, ensure_ascii=True, indent=2), encoding='utf-8')


def index():
    data = (COMBAT / 'appres-index.dat').read_bytes()
    audit = json.loads((COMBAT / 'index-audit.json').read_text('utf-8'))
    if hashlib.sha256(data).hexdigest() != audit['entry_sha256']:
        raise ValueError('Existing derived index fingerprint changed')
    source = ROOT / 'NarakaBladepoint_Data/StreamingAssets/AppRes.info'
    if hashlib.sha256(source.read_bytes()).hexdigest() != audit['sha256']:
        raise ValueError('Installed AppRes differs from the reused index')
    write('index-audit.json', audit)
    return data


def discover():
    data = index()
    boundaries = []
    for match in re.finditer(rb'\x20[0-9a-f]{32}\x20[0-9a-f]{32}', data):
        value, end, start = action_probe.read_index_string(data, match.end()+4)
        if re.fullmatch(r'[a-z0-9]/[a-z0-9]/[a-z0-9_]+', value):
            boundaries.append((start, value))
    starts = [x[0] for x in boundaries]
    paths = json.loads((COMBAT / 'asset-paths.json').read_text('utf-8'))
    selected = [x for x in paths if any(t in x['path'] for t in ('chainsword', 'zhexing'))]
    cache = {}
    result = []
    for item in selected:
        offset = int(item['offset'], 16)
        bundle = boundaries[bisect.bisect_right(starts, offset)-1][1]
        if bundle not in cache:
            cache[bundle] = action_probe.bundle_record(data, bundle)
        record = cache[bundle]
        found = [x for x in record['assets'] if x['path'] == item['path'] and int(x['index_data_offset'], 16) == offset]
        if len(found) != 1:
            raise ValueError(f'Index path not in inferred record: {item}')
        result.append({**item, 'bundle': bundle, 'source_bytes': record['declared_size']})
    write('candidate-paths.json', result)
    write('candidate-bundles.json', list(cache.values()))
    families = collections.Counter()
    for x in result:
        if '/item/weapon_total/chainsword/' in x['path']:
            families[x['path'].split('/')[5]] += 1
    print(json.dumps({'selected_paths': len(result), 'bundles':len(cache), 'families':families}, ensure_ascii=True, indent=2))


def decode(bundles, directory_only):
    data = index()
    for bundle in bundles:
        result = action_probe.decode_resource_bundle(ROOT, data, bundle, 256, directory_only)
        print(json.dumps({'bundle':bundle, 'decoded_bytes':result['total_decoded'], 'nodes':result['nodes']}, ensure_ascii=True), flush=True)
        gc.collect()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--discover', action='store_true')
    p.add_argument('--bundle', action='append', default=[])
    p.add_argument('--directory-only', action='store_true')
    a=p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.discover: discover()
    if a.bundle: decode(a.bundle, a.directory_only)


if __name__=='__main__': main()
