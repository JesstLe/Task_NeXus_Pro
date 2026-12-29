"""Compile source skinning and decoded customer face into a Blender-ready scene."""
import json
from pathlib import Path
import re
import sys
import zlib
from collections import Counter

import numpy as np

from prepare_star_feature_runtime import Graph
from compile_star_face_geometry import matrix, quat_mul, qfraction
from decode_star_face_presets import parse, walk
from native_face_schema import geometry_bindings
import render_test_stars as render

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s'
SOURCE = OUT / 'source'
FACE = ROOT / 'artifacts/game-research/test-stars-20261103/blender/source/features/face'
C = np.array([[-1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])
MIRROR = np.diag([-1., 1, 1, 1])


def face_geometry(parameters, rotation_order='post', control_order='parameter'):
    if rotation_order not in ('pre', 'post') or control_order not in ('parameter', 'control'):
        raise ValueError('unsupported face solver diagnostic option')
    avatar = next(iter(json.loads((FACE / 'ch_f_avatar_data.json').read_text('utf8')).values()))['tree']
    runtime = json.loads((FACE / 'face-runtime.json').read_text('utf8'))
    bones = avatar['m_AvatarBones']
    parents = {child: i for i, b in enumerate(bones) for child in b['m_Children']}
    head = matrix(avatar['m_HeadBoneMatrix'])
    bind = np.array([matrix(m) for m in avatar['m_AvatarBoneBindPoses']])
    controls = {v['controlID']: v for v in avatar['m_FaceControls']}
    bindings = geometry_bindings(avatar)
    positions = np.array([list(b['m_BindLocalPosition'].values()) for b in bones])
    scales = np.array([list(b['m_BindLocalScale'].values()) for b in bones])
    rotations = np.array([[b['m_BindLocalRotation']['value'][k] for k in 'xyzw'] for b in bones])
    ordered = sorted(bindings.items(), key=(lambda item: item[0]) if control_order == 'parameter'
                     else (lambda item: item[1]))
    for ident, (cid, axis) in ordered:
        pair = parameters.get(str(ident))
        if pair is None:
            continue
        ctl = controls[cid]['xyz'[axis] + 'Axis']
        if not ctl['enabled']:
            continue
        for point, label in [(ctl['minPoint'], -1), (ctl['maxPoint'], 1)]:
            for pose in point['bonePoses']:
                i = pose['boneIndex']
                side = '2' if bones[i]['m_BoneSide'] == 2 else '1'
                value = max(-1, min(1, pair.get(side, pair['1'])))
                if value * label <= 0:
                    continue
                weight = abs(value)
                positions[i] += np.array(list(pose['localPosition'].values())) * weight
                scales[i] += np.array(list(pose['localScale'].values())) * weight
                delta = qfraction([pose['localRotation'][k] for k in 'xyzw'], weight)
                rotations[i] = quat_mul(rotations[i], delta) if rotation_order == 'post' else quat_mul(delta, rotations[i])
    matrices = {}
    def bone(i):
        if i not in matrices:
            tr = {'m_LocalPosition': dict(zip('xyz', positions[i])), 'm_LocalScale': dict(zip('xyz', scales[i])), 'm_LocalRotation': dict(zip('xyzw', rotations[i]))}
            matrices[i] = (bone(parents[i]) if i in parents else head) @ render.trs(tr)
        return matrices[i]
    skin = np.array([bone(i) for i in range(len(bones))]) @ bind
    # -1 is the untouched base vertex, not Python's last array element.
    # Mapping it to the last lip bone pulled the skull with lower-lip controls.
    skin = np.concatenate([skin, np.eye(4)[None]], axis=0)
    graph = Graph({'objects': json.loads((FACE / 'ch_f_face_ui.json').read_text('utf8'))})
    result = []
    for part in runtime['parts']:
        mesh = part['mesh']
        vertices = np.array([list(v['position'].values()) for v in mesh['m_VertexData']])
        homo = np.c_[vertices, np.ones(len(vertices))]
        weights = mesh['m_AvatarBoneWeights']
        owners = np.repeat(np.arange(len(vertices)), mesh['m_AvatarBoneOffsetCount'][1::2])
        ids = np.array([v['m_BoneIndex'] for v in weights])
        assert ids.min() >= -1 and ids.max() < len(bones)
        ids = np.where(ids == -1, len(bones), ids)
        w = np.array([v['m_Weight'] for v in weights])
        changed = np.einsum('vij,vj->vi', skin[ids], homo[owners]) * w[:, None]
        posed = np.zeros((len(vertices), 4))
        np.add.at(posed, owners, changed)
        vertices = (posed @ (C @ graph.matrix(graph.transform_of(part['render']))).T)[:, :3]
        uvs = [[abs(v['x']), v['y']] for v in mesh['m_UVData']] if mesh['m_UVData'] else [[v['uv0']['x'], v['uv0']['y']] for v in mesh['m_HairUVSetData']]
        faces = [mesh['m_Indices'][i:i+3][::-1] for i in range(0, len(mesh['m_Indices']), 3)]
        normals = None
        if all('normal' in v for v in mesh['m_VertexData']):
            original_normals = np.array([list(v['normal'].values()) for v in mesh['m_VertexData']])
            normal_skin = np.linalg.inv(skin[:, :3, :3]).transpose(0, 2, 1)
            changed_n = np.einsum('vij,vj->vi', normal_skin[ids], original_normals[owners]) * w[:, None]
            posed_n = np.zeros((len(vertices), 3))
            np.add.at(posed_n, owners, changed_n)
            convert_n = np.linalg.inv((C @ graph.matrix(graph.transform_of(part['render'])))[:3, :3]).T
            posed_n = posed_n @ convert_n.T
            posed_n /= np.maximum(np.linalg.norm(posed_n, axis=1)[:, None], 1e-9)
            normals = posed_n.tolist()
        result.append({'name': part['name'], 'vertices': vertices.tolist(), 'faces': faces, 'uvs': uvs, 'normals': normals,
                       'material': part['materials'][0], 'family': 'face', 'rigid_bone': 'gMan Head'})
        if all('tangent' in v for v in mesh['m_VertexData']):
            original_t=np.array([[v['tangent'][k] for k in 'xyz'] for v in mesh['m_VertexData']])
            changed_t=np.einsum('vij,vj->vi',skin[ids,:3,:3],original_t[owners])*w[:,None]
            posed_t=np.zeros_like(original_t);np.add.at(posed_t,owners,changed_t)
            posed_t=posed_t@(C@graph.matrix(graph.transform_of(part['render'])))[:3,:3].T
            posed_t/=np.maximum(np.linalg.norm(posed_t,axis=1)[:,None],1e-9)
            result[-1]['source_tangents']=posed_t.tolist()
            result[-1]['source_tangent_w']=[v['tangent']['w'] for v in mesh['m_VertexData']]
        if mesh['m_VertexColorData']:
            result[-1]['source_vertex_colors']=[[(v['rgba']>>shift&255)/255 for shift in (0,8,16,24)] for v in mesh['m_VertexColorData']]
    return result, runtime, len(bindings)


def main():
    sys.stdout.reconfigure(encoding='utf8')
    source = json.loads((SOURCE / 'assets.json').read_text('utf8'))
    skeleton = Graph(json.loads((SOURCE / 'l22female_mesh_skelonavatar.json').read_text('utf8')))
    avatar = next(v['tree'] for v in skeleton.objects.values() if v['type'] == 'Avatar')
    paths = dict(avatar['m_TOS'])
    canonical = {skeleton.name(tr): pid for pid, tr in skeleton.transforms.items()}
    graphs = {row['name']: Graph(json.loads(Path(row['file']).read_text('utf8'))) for row in source['prefabs']}
    body_graph = graphs['ch_f_japan_onmyoji_lv_s24']
    # Confirm runtime-added cloth/ribbon bones by matching their exact CRC path.
    suffixes = set()
    for pid in body_graph.transforms:
        p = body_graph.path(pid).split('/')
        suffixes.update('/'.join(p[i:]) for i in range(1, len(p)))
    for prefix in list(paths.values()):
        for suffix in suffixes:
            p = prefix + '/' + suffix
            h = zlib.crc32(p.encode())
            if any(h in mesh['bone_name_hashes'] for mesh in source['meshes'].values()):
                paths[h] = p
    bone_data = {}
    for h, p in list(dict(avatar['m_TOS']).items()):
        name = p.split('/')[-1]
        if name in canonical:
            bone_data[p] = {'name': name, 'path': p, 'parent_path': p.rsplit('/', 1)[0] if '/' in p else '',
                            'matrix': (C @ skeleton.matrix(canonical[name]) @ MIRROR).tolist()}
    parts = []
    unmatched = set()
    shader_groups = {}
    for v in body_graph.objects.values():
        tr = v['tree']
        if 'materialGroupConfigs' not in tr:
            continue
        for group in tr['materialGroupConfigs']:
            for ptr in group['rendererAssistants']:
                assistant = body_graph.objects[str(ptr['m_PathID'])]['tree']
                shader_groups[assistant['gameObjectName']] = group['groupIndex']
    for prefab in source['prefabs']:
        graph = graphs[prefab['name']]
        family = 'body' if prefab['name'] == 'ch_f_japan_onmyoji_lv_s24' else 'hair_ss1' if prefab['name'].endswith('ss1') else 'hair_ss0'
        if family == 'body':
            for pid, v in graph.objects.items():
                tr = v['tree']
                if v['type'] != 'SkinnedMeshRenderer':
                    continue
                name = graph.name(tr)
                if re.search(r'_L[123]$', name) or '_sim' in name or name == 'body07_hair01':
                    continue
                key = prefab['bundle'] + '#' + str(tr['m_Mesh']['m_PathID'])
                mesh = source['meshes'].get(key)
                if mesh is None:
                    continue
                M = graph.matrix(graph.transform_of(tr))
                raw = np.array(mesh['vertices'])
                raw[:, 0] *= -1
                vertices = (np.c_[raw, np.ones(len(raw))] @ (C @ M).T)[:, :3]
                bind = np.array([[[m['e'+str(i)+str(j)] for j in range(4)] for i in range(4)] for m in mesh['bindposes']])
                rests = C @ M @ np.linalg.inv(bind) @ MIRROR
                bone_paths = []
                for i, h in enumerate(mesh['bone_name_hashes']):
                    if h not in paths:
                        unmatched.add(h)
                        p = 'MotionRoot/' + f'Unresolved_{h}'
                    else:
                        p = paths[h]
                    bone_paths.append(p)
                    bone_data[p] = {'name': p.split('/')[-1], 'path': p, 'parent_path': p.rsplit('/', 1)[0] if '/' in p else '', 'matrix': rests[i].tolist()}
                part = {'name': name, 'vertices': vertices.tolist(), 'faces': [[v[0] for v in f] for f in mesh['faces']], 'uvs': mesh['uvs'],
                        'material': prefab['bundle'] + '#' + str(tr['m_Materials'][0]['m_PathID']),
                        'family': family, 'bone_paths': bone_paths, 'bone_indices': mesh['bone_indices'], 'bone_weights': mesh['bone_weights'],
                        'shader_apply_group': shader_groups.get(name), 'source_mesh': key}
                # Material pointers may resolve to an external CAB.
                if part['material'] not in source['materials']:
                    matches = [k for k in source['materials'] if k.endswith('#' + str(tr['m_Materials'][0]['m_PathID']))]
                    assert len(matches) == 1
                    part['material'] = matches[0]
                parts.append(part)
        else:
            for v in graph.objects.values():
                tr = v['tree']
                if v['type'] != 'MonoBehaviour' or not tr.get('avatarMeshAsset', {}).get('m_PathID') or tr.get('lodLvl') != 0 or tr.get('isFxRenderer'):
                    continue
                name = tr['gameObjectName']
                if name.startswith('fx_'):
                    continue
                mesh = graph.objects[str(tr['avatarMeshAsset']['m_PathID'])]['tree']
                renderer = graph.objects[str(tr['_renderer']['m_PathID'])]['tree']
                raw = np.array([list(v['position'].values()) for v in mesh['m_VertexData']])
                vertices = (np.c_[raw, np.ones(len(raw))] @ (C @ graph.matrix(graph.transform_of(renderer))).T)[:, :3]
                material = next(k for k in source['materials'] if k.endswith('#' + str(renderer['m_Materials'][0]['m_PathID'])))
                uvs = [[v['x'], v['y']] for v in mesh['m_UVData']] if mesh['m_UVData'] else [[v['uv0']['x'], v['uv0']['y']] for v in mesh['m_HairUVSetData']]
                parts.append({'name': name, 'family': family, 'vertices': vertices.tolist(), 'faces': [mesh['m_Indices'][i:i+3][::-1] for i in range(0, len(mesh['m_Indices']), 3)],
                              'uvs': uvs, 'material': material, 'rigid_bone': 'gMan Head'})
    assert not unmatched, sorted(unmatched)
    customer = json.loads((OUT / 'customer-face.json').read_text('utf8'))
    if not customer.get('native_import_verified') and '--allow-unverified-source-study' not in sys.argv:
        raise ValueError('Native import is unresolved. Use --allow-unverified-source-study only for explicitly labelled offline diagnostics; no final export was written.')
    faces, face_source, control_count = face_geometry(customer['parameters'])
    neutral_parts, _, _ = face_geometry({})
    neutral_face = next(p for p in neutral_parts if p['name'] == 'face_lm1')
    custom_face = next(p for p in faces if p['name'] == 'face_lm1')
    body = next(p for p in parts if p['family'] == 'body' and p['name'] == 'body')
    nv, fv, bv = np.array(neutral_face['vertices']), np.array(custom_face['vertices']), np.array(body['vertices'])
    edges = Counter(tuple(sorted(e)) for f in neutral_face['faces'] for e in [(f[0], f[1]), (f[1], f[2]), (f[2], f[0])])
    boundary = sorted({v for edge, count in edges.items() if count == 1 for v in edge})
    distances = np.linalg.norm(nv[boundary, None, :] - bv[None, :, :], axis=2)
    join_face = np.array(boundary)[distances.min(axis=1) < .0002]
    join_body = distances.argmin(axis=1)[distances.min(axis=1) < .0002]
    assert len(join_face) > 40
    control_positions = nv[join_face]
    deltas = fv[join_face] - control_positions
    def transfer(vertices):
        v = np.array(vertices)
        dist = np.linalg.norm(v[:, None, :] - control_positions[None, :, :], axis=2)
        ids = np.argsort(dist, axis=1)[:, :4]
        selected = np.take_along_axis(dist, ids, axis=1)
        weights = 1 / np.maximum(selected, .00001)**2
        weights /= weights.sum(axis=1)[:, None]
        delta = np.einsum('nk,nkj->nj', weights, deltas[ids])
        blend = np.clip((v[:, 2] - 1.43) / .15, 0, 1)
        blend = blend*blend*(3-2*blend)
        v += delta * blend[:, None]
        return v
    # The source body contains the back of the skull and the face opening.
    # Move its shared boundary with the customer face, keeping the full skull.
    bv = transfer(bv)
    bv[join_body] = fv[join_face]
    body['vertices'] = bv.tolist()
    body['join_vertices'] = sorted(set(map(int, join_body)))
    custom_face['join_vertices'] = list(map(int, join_face))
    custom_face.pop('rigid_bone')
    custom_face['bone_paths'] = body['bone_paths']
    head_id = next(i for i, p in enumerate(body['bone_paths']) if p.endswith('/gMan Head'))
    nearest = np.linalg.norm(nv[:, None, :] - control_positions[None, :, :], axis=2).argmin(axis=1)
    face_ids, face_weights = [], []
    body_indices, body_weights = np.array(body['bone_indices']), np.array(body['bone_weights'])
    for vi, ci in enumerate(nearest):
        index = join_body[ci]
        distance = np.linalg.norm(nv[vi] - control_positions[ci])
        amount = max(0, 1-distance/.02)
        weights = {int(i): float(w)*amount for i, w in zip(body_indices[index], body_weights[index]) if w > 1e-8}
        weights[head_id] = weights.get(head_id, 0) + 1-amount
        top = sorted(weights.items(), key=lambda x: -x[1])[:4]
        total = sum(w for i, w in top)
        face_ids.append([i for i, w in top]+[0]*(4-len(top)))
        face_weights.append([w/total for i, w in top]+[0.]*(4-len(top)))
    custom_face.update(bone_indices=face_ids, bone_weights=face_weights)
    # Hair is a separate authored volume. Boundary deltas are appropriate for
    # the adjacent skull, but would pull the fringe away from the forehead.
    source['materials'].update(face_source['materials'])
    source['textures'].update(face_source['textures'])
    parts.extend(faces)
    for part in parts:
        assert np.isfinite(part['vertices']).all()
        assert len(part['uvs']) == len(part['vertices'])
    result = {'parts': parts, 'bones': list(bone_data.values()), 'materials': source['materials'], 'textures': source['textures'],
              'customer': customer, 'source_face_controls': control_count, 'star_values': [9832, 999, 0],
              'face_body_join': {'matched_boundary_vertices': len(join_face), 'source_match_tolerance_m': .0002,
                                 'rest_seam_max_error_m': float(np.max(np.linalg.norm(bv[join_body]-fv[join_face], axis=1))),
                                 'shared_boundary_skin_weights': True, 'surrounding_head_adaptation': 'boundary deformation field'},
              'limits': ['New body motion is authored for this short.', 'Hair follows the head rig with a secondary tip shape; not the game hair solver.',
                         'Screenshot cannot recover forgotten star values exactly; palette/stocking/skirt parameters are matched visually.']}
    (OUT / 'compiled.json').write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')), 'utf8')
    print(json.dumps({'parts': [(p['family'], p['name'], len(p['vertices'])) for p in parts], 'bones': len(bone_data), 'face_controls': control_count, 'unmatched_bone_paths': len(unmatched)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
