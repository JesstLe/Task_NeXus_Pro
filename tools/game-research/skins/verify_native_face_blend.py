"""Cold-open the native eye diagnostic and compare unchanged mesh data."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s'


def mesh_hashes():
    result = {}
    for ob in bpy.data.objects:
        if ob.type != 'MESH':
            continue
        coords = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
        ob.data.vertices.foreach_get('co', coords)
        assert np.isfinite(coords).all(), ob.name
        result[ob.name] = hashlib.sha256(coords.tobytes()).hexdigest()
    return result


bpy.ops.wm.open_mainfile(filepath=str(OUT / '胡桃-灯海回眸-5秒.blend'), load_ui=False)
original = mesh_hashes()
bpy.ops.wm.open_mainfile(filepath=str(OUT / 'native-face/原生眼部采样诊断.blend'), load_ui=False)
current = mesh_hashes()
assert current == original, 'eye shader diagnostic changed geometry'
assert all(not m.shape_keys or all('参考图校准' != k.name for k in m.shape_keys.key_blocks)
           for m in bpy.data.meshes)
images = [im for im in bpy.data.images if im.source == 'FILE']
assert images and all(im.packed_file for im in images)
m = bpy.data.materials['客户妆容 | eyes_lm1']
assert abs(m['原生瞳孔采样指数'] - .344) < 1e-7
assert m.node_tree.nodes.get('原生虹膜径向采样')
assert m.node_tree.nodes.get('原生虹膜与巩膜边界')
report = {'cold_reopen': True, 'mesh_geometry_unchanged': True, 'mesh_count': len(current),
          'manual_reference_shape_keys': False, 'packed_file_images': len(images),
          'iris_diameter': m['原生虹膜直径'], 'pupil_radial_exponent': m['原生瞳孔采样指数'],
          'native_game_equivalence_verified': False,
          'remaining': m['尚未包含']}
(OUT / 'native-face/blender-cold-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
print('NATIVE_FACE_COLD_AUDIT_PASS', json.dumps(report, ensure_ascii=False), flush=True)
