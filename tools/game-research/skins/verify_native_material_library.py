"""Cold-open the appendable native material node library; no customer mesh."""
from pathlib import Path
import hashlib
import json
import bpy

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s/native-face/offline-20261110'
path=OUT/'原生材质运算节点.blend'
bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
groups=[bpy.data.node_groups[name] for name in ['GameNativeMakeup | DXBC16','GameNativeEyeUV | DXBC8']]
assert all(g.use_fake_user for g in groups)
assert all(im.source=='VIEWER' and im.name=='Render Result' for im in bpy.data.images)
assert not bpy.data.texts
assert all(not g.animation_data for g in groups)
assert not any(m.shape_keys for m in bpy.data.meshes)
assert all('source' in g and 'scope' in g for g in groups)
assert {s.name for s in groups[0].interface.items_tree if s.item_type=='SOCKET' and s.in_out=='OUTPUT'}=={'Surface color','Roughness','Metallic'}
assert {s.name for s in groups[1].interface.items_tree if s.item_type=='SOCKET' and s.in_out=='OUTPUT'}=={'Iris UV','Edge diameter'}
scene=bpy.context.scene;scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB'
scene.render.filepath=str(OUT/'node-library-validation.png');bpy.ops.render.render(write_still=True)
report={'cold_open':True,'external_images':0,'embedded_python':0,'drivers':0,'customer_face_mesh':False,
        'groups':[{'name':g.name,'nodes':len(g.nodes),'links':len(g.links),'preserved_as_library':g.use_fake_user} for g in groups],
        'blend_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'claim':'portable checked math components, not a completed native face reconstruction'}
(OUT/'node-library-cold-audit.json').write_text(json.dumps(report,indent=2),'utf8')
print('NATIVE_NODE_LIBRARY_COLD_CHECK_PASS',report,flush=True)
