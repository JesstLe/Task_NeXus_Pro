"""Bounded reverse references over actual Material objects, including FBX embeds."""
import argparse
import bisect
import collections
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace

import skin_probe as sp
import shared_textures as st
import star_assets as sa
import export_assets as ea
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment
from UnityPy.files.ObjectReader import ObjectReader

OUT = sp.OUT / 'material-scan'
SHADERS = '5/b/5b3ef4d003274edb'


def blocked(*args, **kwargs):
    raise ValueError('Automatic dependency lookup disabled')


def directory(bundle, cache, context=None):
    source = sp.ROOT / 'NarakaBladepoint_Data/StreamingAssets' / bundle
    stat = source.stat()
    cached = cache.get(bundle)
    if cached and cached['source_bytes'] == stat.st_size and cached['source_mtime_ns'] == stat.st_mtime_ns:
        return cached
    st.BUNDLE = bundle
    st.TARGETS = []
    st.SOURCE = source
    st.OUT = OUT / 'directories' / bundle.split('/')[-1]
    audit = st.directory(index_context=context)
    cache[bundle] = audit
    return audit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', choices=['taotie', 'characters-weapons', 'all-indexed'], required=True)
    parser.add_argument('--limit', type=int, default=20000)
    parser.add_argument('--retry-failures', action='store_true')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    SerializedFile.load_dependencies = blocked
    Environment.find_file = blocked
    # A few shared bundles have a giant preload directory. Materials can be
    # checked from the validated object table without reading that directory.
    original_parse = ObjectReader.parse_as_object
    def parse_bounded(obj, *a, **kw):
        if obj.type.name == 'AssetBundle' and obj.byte_size > 16*1024*1024:
            obj.assets_file.research_container_skipped = {'path_id': str(obj.path_id), 'bytes': obj.byte_size}
            return SimpleNamespace(m_PreloadTable=[], m_Container=[])
        return original_parse(obj, *a, **kw)
    ObjectReader.parse_as_object = parse_bounded
    index = sp.index()  # Verify installed and derived indexes before cache reuse.
    appres_stat = (sp.ROOT / 'NarakaBladepoint_Data/StreamingAssets/AppRes.info').stat()
    context = (index, json.loads((sp.COMBAT/'index-audit.json').read_text('utf-8')),
               (appres_stat.st_size, appres_stat.st_mtime_ns))
    cache = {}
    for p in sp.OUT.rglob('directory-audit.json'):
        try:
            a = json.loads(p.read_text('utf-8'))
            cache[a['bundle']] = a
        except (KeyError, ValueError):
            pass
    audit = directory(SHADERS, cache, context)
    node = next(n for n in audit['nodes'] if n['flags'] == 4)
    reader = sa.LazyCab(audit, node)
    try:
        env = UnityPy.load(reader)
        targets = {}
        for path, ref in env.file.container.items():
            if '/mutatable/' not in path and not path.endswith('lx22standardcharacterclothtaotiess0.shader'):
                continue
            assert ref.m_FileID == 0
            obj = env.file.objects[ref.m_PathID]
            assert obj.type.name == 'Shader'
            targets[str(ref.m_PathID)] = {'logical_path': path, 'cab': node['name'],
                                          'path_id': str(ref.m_PathID)}
            if 'taotiess0' in path:
                tree = obj.read_typetree(check_read=True)
                targets[str(ref.m_PathID)]['internal_name'] = tree.get('m_ParsedForm', {}).get('m_Name', tree.get('m_Name'))
        ea.save_json(OUT / 'shader-targets.json', {'source_sha256': audit['source_sha256'], 'targets': targets})
    finally:
        reader.close()

    boundaries = []
    for m in re.finditer(rb'\x20[0-9a-f]{32}\x20[0-9a-f]{32}', index):
        value, end, start = sp.action_probe.read_index_string(index, m.end()+4)
        if re.fullmatch(r'[a-z0-9]/[a-z0-9]/[a-z0-9_]+', value):
            boundaries.append((start, value))
    starts = [x[0] for x in boundaries]
    paths = json.loads((sp.COMBAT / 'asset-paths.json').read_text('utf-8'))
    pattern = re.compile(r'taotie|taotei|toatie' if args.scope == 'taotie' else r'/character/(male|female)/|/item/actor_|/item/weapon_total/')
    selected = collections.defaultdict(list)
    if args.scope == 'all-indexed':
        selected.update({b: [] for _, b in boundaries})
    else:
        for row in paths:
            if pattern.search(row['path']) and row['path'].endswith(('.mat', '.fbx', '.prefab')):
                bundle = boundaries[bisect.bisect_right(starts, int(row['offset'], 16))-1][1]
                selected[bundle].append(row['path'])
    report = {'scope': args.scope, 'selected_bundles': len(selected), 'completed': [], 'failures': [],
              'limits': ['Scope covers all Material objects in the selected bundles, including non-indexed embedded materials. Other bundles are not inferred absent.']}
    if args.retry_failures:
        old_report = json.loads((OUT / (args.scope+'-audit.json')).read_text('utf-8'))
        assert old_report['scope'] == args.scope and old_report['selected_bundles'] == len(selected)
        failed = {r['bundle'] for r in old_report['failures']}
        selected = {b: p for b, p in selected.items() if b in failed}
        report = {**old_report, 'previous_failures': old_report['failures'], 'failures': []}
    done_dir = OUT / 'bundles'
    done_dir.mkdir(exist_ok=True)
    done = 0
    for bundle, logical_paths in sorted(selected.items()):
        if done >= args.limit:
            break
        result_path = done_dir / (bundle.split('/')[-1]+'.json')
        reader = None
        try:
            audit = directory(bundle, cache, context)
            if result_path.exists():
                old = json.loads(result_path.read_text('utf-8'))
                if old['source_sha256'] == audit['source_sha256'] and old.get('target_ids') == sorted(targets):
                    report['completed'].append(bundle)
                    continue
            node = next(n for n in audit['nodes'] if n['flags'] == 4)
            reader = sa.LazyCab(audit, node)
            env = UnityPy.load(reader)
            reverse = collections.defaultdict(list)
            for path, ref in env.file.container.items():
                if ref.m_FileID == 0:
                    reverse[ref.m_PathID].append(path)
            materials = []
            matches = []
            for obj in sorted((o for o in env.file.objects.values() if o.type.name == 'Material'), key=lambda o: o.byte_start):
                tree = obj.read_typetree(check_read=True)
                shader = tree['m_Shader']
                cab = env.file.externals[shader['m_FileID']-1].path.split('/')[-1] if shader['m_FileID'] else node['name']
                row = {'path_id': str(obj.path_id), 'name': tree['m_Name'], 'paths': reverse[obj.path_id],
                       'offset': obj.byte_start, 'bytes': obj.byte_size,
                       'shader_path_id': str(shader['m_PathID']), 'shader_cab': cab}
                materials.append(row)
                target = targets.get(str(shader['m_PathID']))
                if target and target['cab'].lower() == cab.lower():
                    matches.append({**row, 'shader_path': target['logical_path']})
                    if 'taotiess0' in target['logical_path'] or 'zhexingweiba' in target['logical_path']:
                        ea.save_json(OUT / 'exact-materials' / (str(obj.path_id)+'.json'), tree)
            ea.save_json(result_path, {'bundle': bundle, 'source_sha256': audit['source_sha256'],
                'cab': node['name'], 'target_ids': sorted(targets), 'materials': materials, 'matches': matches,
                'large_preload_directory_skipped': getattr(env.file, 'research_container_skipped', None),
                'decoded_work_bytes': reader.total_decoded, 'blocks': list(reader.used.values())})
            report['completed'].append(bundle)
            done += 1
            priority = [r for r in matches if 'taotiess0' in r['shader_path'] or 'zhexingweiba' in r['shader_path']]
            if done % 50 == 0 or priority:
                print(json.dumps({'done': len(report['completed']), 'total': len(selected), 'bundle': bundle,
                                  'materials': len(materials), 'matches': len(matches), 'priority': priority}), flush=True)
        except Exception as e:
            report['failures'].append({'bundle': bundle, 'error': f'{type(e).__name__}: {e}'})
            print(json.dumps(report['failures'][-1]), flush=True)
        finally:
            if reader:
                reader.close()
            if (len(report['completed'])+len(report['failures'])) % 100 == 0:
                ea.save_json(OUT / (args.scope+'-audit.json'), report)
    ea.save_json(OUT / (args.scope+'-audit.json'), report)
    all_matches = []
    total_materials = 0
    for bundle in report['completed']:
        b = json.loads((done_dir / (bundle.split('/')[-1]+'.json')).read_text('utf-8'))
        total_materials += len(b['materials'])
        all_matches.extend({'bundle': bundle, **m} for m in b['matches'])
    ea.save_json(OUT / (args.scope+'-matches.json'), all_matches)
    print(json.dumps({'completed': len(report['completed']), 'selected': report['selected_bundles'], 'materials': total_materials,
                      'matches': len(all_matches), 'failures': report['failures'],
                      'priority_hits': [r for r in all_matches if 'taotiess0' in r['shader_path'] or 'zhexingweiba' in r['shader_path']]}), flush=True)


if __name__ == '__main__':
    main()
