"""Targeted Kurumi source export using the verified cached test-server index."""
from pathlib import Path
import argparse
import collections
import json
import sqlite3
import struct
import sys

import numpy as np
import test_server_stars as t
import render_test_stars as r
import export_star_feature_prefabs as ef
from UnityPy.helpers import TypeTreeHelper

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'artifacts/game-research/test-stars-20261103'
OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s/source'


def context():
    data = (BASE / 'index/appres-index.dat').read_bytes()
    audit = json.loads((BASE / 'index/index-audit.json').read_text('utf8'))
    source = Path(audit['source'])
    assert t.sha(source.read_bytes()) == audit['sha256']
    assert t.sha(data) == audit['entry_sha256']
    bundles = {row['bundle']: row for row in json.loads((BASE / 'index/bundles.json').read_text('utf8'))}
    def record(raw, bundle):
        assert raw is data
        row = bundles[bundle]
        pos = row['index_start'] + len(bundle.encode())
        sentinel, flags, count = struct.unpack_from('<iiH', raw, pos)
        assert sentinel == -1 and flags == row['record_flags']
        pos += 10
        paths = []
        for _ in range(count):
            path, pos, offset = t.ap.read_index_string(raw, pos)
            paths.append({'path': path, 'index_data_offset': hex(offset)})
        assert pos == row['index_end']
        return {'bundle': bundle, 'index_data_bundle_offset': hex(row['index_start']), 'index_record_end': hex(pos),
                'asset_count': count, 'assets': paths, 'declared_size': row['bytes'],
                'index_hash_first_unknown_semantics': row['hash_first'], 'index_hash_second_md5': row['md5']}
    t.sp.bundle_record = record
    t.sp.ROOT = t.GAME
    t.sp.COMBAT = BASE / 'index'
    t.ap.bundle_record = record
    t.SerializedFile.load_dependencies = t.block
    t.Environment.find_file = t.block
    stat = source.stat()
    return data, audit, (stat.st_size, stat.st_mtime_ns)


def typed(obj):
    try:
        return obj.read_typetree(check_read=True)
    except ValueError as error:
        if 'ref type node' not in str(error):
            raise
        boost, resolver = TypeTreeHelper.read_typetree_boost, TypeTreeHelper.get_ref_type_node
        TypeTreeHelper.read_typetree_boost = None
        TypeTreeHelper.get_ref_type_node = lambda v, f: None if v['type'] == {'class': 'Terminus', 'ns': 'UnityEngine.DMAT', 'asm': 'FAKE_ASM'} else resolver(v, f)
        try:
            return obj.read_typetree(check_read=True)
        finally:
            TypeTreeHelper.read_typetree_boost, TypeTreeHelper.get_ref_type_node = boost, resolver


def targets(stems):
    db = ROOT / 'artifacts/game-research/animation-resource-catalog/resources.sqlite'
    con = sqlite3.connect('file:' + db.as_posix() + '?mode=ro', uri=True)
    values = con.execute('SELECT path,bundle FROM assets WHERE stem IN (' + ','.join('?' for _ in stems) + ')', list(stems)).fetchall()
    con.close()
    return values


def configs(assets):
    from xls_probe import recover_candidate, decode
    from battle_catalog_probe import parse_indexed
    from name_evidence_rows import strings
    directory = OUT / 'configs'
    directory.mkdir(exist_ok=True)
    seed, _ = recover_candidate((BASE / 'configs/raw/WeaponSkin.bytes').read_bytes(), 'WeaponSkin')
    summary = []
    for path, bundle in targets({'hairitem', 'hairconfig', 'haireffect', 'hairhighlightdyeing', 'heroface', 'avatarface'}):
        if not path.endswith('.bytes'):
            continue
        file = assets.open(bundle)
        obj = file.container[path].read()
        payload = obj.m_Script.encode('utf8', 'surrogateescape') if isinstance(obj.m_Script, str) else bytes(obj.m_Script)
        name = obj.m_Name
        plain, _ = decode(payload, name, seed)
        info = parse_indexed(plain, name)
        (directory / (name + '.ddbl')).write_bytes(plain)
        rows = []
        for table in info['tables']:
            for row in table['rows']:
                raw = plain[row['offset']:row['offset']+row['bytes']]
                rows.append({'table': table['name'], 'id': row['key'], 'offset': row['offset'], 'bytes': row['bytes'], 'strings': strings(raw, row['offset']), 'sha256': row['sha256']})
        (directory / (name + '.json')).write_text(json.dumps(rows, ensure_ascii=False, indent=2), 'utf8')
        summary.append({'name': name, 'rows': len(rows), 'source': path, 'bundle': bundle, 'sha256': t.sha(plain)})
        print('CONFIG', name, len(rows), flush=True)
    (directory / 'audit.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), 'utf8')


def prefabs(assets):
    names = {'ch_f_japan_onmyoji_lv_s24', 'ch_f_japan_onmyoji_hair_lv_ss0', 'ch_f_japan_onmyoji_hair_lv_ss1'}
    result = []
    for path, bundle in targets(names):
        if not path.endswith('.prefab'):
            continue
        file = assets.open(bundle)
        ab = next(o for o in file.objects.values() if o.type.name == 'AssetBundle').read_typetree(check_read=True)
        entry = next(v for p, v in ab['m_Container'] if p == path)
        refs = ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
        objects = {p['m_PathID']: file.objects[p['m_PathID']] for p in refs if p['m_FileID'] == 0 and p['m_PathID'] in file.objects}
        chosen = {}
        for pid, obj in objects.items():
            if obj.type.name not in ['GameObject', 'Transform', 'MonoBehaviour', 'SkinnedMeshRenderer', 'MeshRenderer', 'MeshFilter', 'Animator', 'Animation', 'AnimationClip']:
                continue
            tree = typed(obj)
            chosen[str(pid)] = {'type': obj.type.name, 'tree': tree}
            if obj.type.name in ['SkinnedMeshRenderer', 'MeshRenderer']:
                for ptr in tree.get('m_Materials', []):
                    resolved = assets.resolve(bundle, ptr)
                    if resolved:
                        b, o = resolved
                        r.ROLES.update(k for k, v in typed(o)['m_SavedProperties']['m_TexEnvs'])
                        assets.material(b, o)
            if obj.type.name in ['SkinnedMeshRenderer', 'MeshFilter'] and tree.get('m_Mesh', {}).get('m_PathID'):
                assets.mesh(*assets.resolve(bundle, tree['m_Mesh']))
        name = Path(path).stem
        dest = OUT / 'prefabs' / (name + '.json')
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps({'bundle': bundle, 'path': path, 'objects': chosen}, ensure_ascii=False), 'utf8')
        result.append({'name': name, 'path': path, 'bundle': bundle, 'file': str(dest), 'counts': dict(collections.Counter(v['type'] for v in chosen.values()))})
        print('PREFAB', name, result[-1]['counts'], flush=True)
    file = assets.open('6/6/660019f01e306713')
    for path, ref in file.container.items():
        if Path(path).name == 'ch_f_japan_onmyoji_lv_s24_rule.asset':
            (OUT / 'star-rule.json').write_text(json.dumps(typed(file.objects[ref.m_PathID]), ensure_ascii=False, indent=2), 'utf8')
    for key, material in assets.materials.items():
        bundle, pid = key.split('#')
        mt = typed(assets.open(bundle).objects[int(pid)])
        material['textureST'] = {role: [v['m_Scale']['x'], v['m_Scale']['y'], v['m_Offset']['x'], v['m_Offset']['y']] for role, v in mt['m_SavedProperties']['m_TexEnvs']}
    for key, value in assets.meshes.items():
        bundle, pid = key.split('#')
        mesh_tree = typed(assets.open(bundle).objects[int(pid)])
        value['data']['bone_name_hashes'] = mesh_tree.get('m_BoneNameHashes', [])
        value['data']['root_bone_hash'] = mesh_tree.get('m_RootBoneNameHash', 0)
    payload = {'prefabs': result, 'meshes': {k: v['data'] for k, v in assets.meshes.items()}, 'materials': assets.materials,
               'textures': {k: {**v, 'file': str(OUT / v['file'])} for k, v in assets.textures.items()}, 'failures': assets.failures}
    (OUT / 'assets.json').write_text(json.dumps(payload, ensure_ascii=False), 'utf8')
    print('ASSETS', len(payload['meshes']), len(payload['materials']), len(payload['textures']), 'failures', assets.failures, flush=True)


def skeleton(assets):
    for path, bundle in targets({'l22female_mesh_skelonavatar', 'base_model_female_165cm_skeleton'}):
        if not path.endswith('.fbx'):
            continue
        file = assets.open(bundle)
        ab = next(o for o in file.objects.values() if o.type.name == 'AssetBundle').read_typetree(check_read=True)
        entry = next(v for p, v in ab['m_Container'] if p == path)
        refs = ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
        objects = {}
        for ptr in refs:
            if ptr['m_FileID'] or ptr['m_PathID'] not in file.objects:
                continue
            obj = file.objects[ptr['m_PathID']]
            if obj.type.name in ['Avatar', 'Transform', 'GameObject', 'Animator']:
                objects[str(obj.path_id)] = {'type': obj.type.name, 'tree': typed(obj)}
        (OUT / (Path(path).stem + '.json')).write_text(json.dumps({'path': path, 'bundle': bundle, 'objects': objects}, ensure_ascii=False), 'utf8')
        print('SKELETON', path, collections.Counter(o['type'] for o in objects.values()), flush=True)


def cosmetics(assets):
    from decode_star_face_presets import parse
    face = BASE / 'blender/source/features/face'
    customer = json.loads((OUT.parent / 'customer-face.json').read_text('utf8'))
    fields = parse((face / 'avatar_face_cosmetic_archive.bytes').read_bytes())
    archive = dict(zip([v.decode() for f, w, v in fields if f == 2], [v for f, w, v in fields if f == 1]))
    rows = json.loads((OUT / 'configs/AvatarFace.json').read_text('utf8'))
    paths, selected = set(), []
    for ident in customer['cosmetic_ids']:
        row = next(r for r in rows if r['id'] == ident)
        key = next(s['value'] for s in row['strings'] if s['value'].startswith(('female_asian/', 'male_asian/')))
        record = parse(next(v for f, w, v in parse(archive[key]) if f == 1 and w == 2))
        props = {}
        for f, w, v in record:
            if w == 0:
                props[str(f)] = v
            elif w == 5:
                props[str(f)] = struct.unpack('<f', v)[0]
            elif w == 2:
                try:
                    text = v.decode('utf8')
                except UnicodeDecodeError:
                    text = ''
                if text and all(c.isprintable() for c in text):
                    props[str(f)] = text
                    if text.lower().startswith('assets/') and text.lower().endswith('.png'):
                        paths.add(text.lower())
                else:
                    props[str(f)] = {str(k): struct.unpack('<f', b)[0] if wire == 5 else b for k, wire, b in parse(v)}
        selected.append({'id': ident, 'key': key, 'properties': props})
    con = sqlite3.connect('file:' + (ROOT / 'artifacts/game-research/animation-resource-catalog/resources.sqlite').as_posix() + '?mode=ro', uri=True)
    images = {}
    for path in sorted(paths):
        found = con.execute('SELECT bundle FROM assets WHERE path=?', (path,)).fetchall()
        assert len(found) == 1, path
        bundle = found[0][0]
        file = assets.open(bundle)
        ref = file.container[path]
        rb, obj = assets.resolve(bundle, {'m_FileID': ref.m_FileID, 'm_PathID': ref.m_PathID})
        key = assets.texture(rb, obj)
        images[path] = {**assets.textures[key], 'file': str(r.OUT / assets.textures[key]['file'])}
    con.close()
    (r.OUT / 'assets.json').write_text(json.dumps({'items': selected, 'images': images}, ensure_ascii=False, indent=2), 'utf8')
    print('CUSTOMER_COSMETICS', len(selected), 'TEXTURES', len(images), flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    parser = argparse.ArgumentParser()
    parser.add_argument('--configs', action='store_true')
    parser.add_argument('--prefabs', action='store_true')
    parser.add_argument('--skeleton', action='store_true')
    parser.add_argument('--cosmetics', action='store_true')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    r.OUT = ef.OUT = OUT
    if args.cosmetics:
        r.OUT = OUT / 'cosmetics'
        r.OUT.mkdir(exist_ok=True)
    assets = ef.FeatureAssets(context())
    try:
        if args.configs:
            configs(assets)
        if args.prefabs:
            prefabs(assets)
        if args.skeleton:
            skeleton(assets)
        if args.cosmetics:
            cosmetics(assets)
    finally:
        assets.close()
