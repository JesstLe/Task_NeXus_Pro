import bpy,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/kurumi-custom-5s';DEST=OUT/'交付-面部校准';DEST.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-面部校准.blend'),load_ui=False)
s=bpy.context.scene;rig=bpy.data.objects['胡桃 | 人物动作骨架']
states={}
for value in [0.,1.]:
    rig['几何校准']=value;rig.update_tag()
    for name in ['胡桃 | 连续头颈与躯体','face | eyelash_lm1']:bpy.data.objects[name].data.shape_keys.update_tag()
    bpy.context.view_layer.update();deps=bpy.context.evaluated_depsgraph_get();states[value]={}
    for name in ['胡桃 | 连续头颈与躯体','face | eyelash_lm1']:
        ob=bpy.data.objects[name].evaluated_get(deps);me=ob.to_mesh();states[value][name]=np.array([v.co for v in me.vertices]);ob.to_mesh_clear()
deltas={name:float(np.linalg.norm(states[1.][name]-states[0.][name],axis=1).max()) for name in states[0.]}
assert all(v>.001 for v in deltas.values()),deltas
rig['几何校准']=1.;rig.update_tag();bpy.context.view_layer.update()
s.render.filepath='//frames/frame_';s.frame_set(150)
for im in bpy.data.images:
    if im.source=='FILE':assert im.packed_file
for text in bpy.data.texts:assert 'shareId=' not in text.as_string() and 'https://' not in text.as_string()
s['交付说明']='原始捏脸参数基底 + 可关闭的参考图几何校准；材质为修复版；非游戏原生导入等价性声明'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(DEST/'胡桃-面部校准.blend'),compress=True,relative_remap=False)
bpy.ops.wm.open_mainfile(filepath=str(DEST/'胡桃-面部校准.blend'),load_ui=False)
assert bpy.context.scene.render.filepath.replace('\\','/')=='//frames/frame_'
assert all(im.packed_file for im in bpy.data.images if im.source=='FILE')
(DEST/'使用说明.txt').write_text((OUT/'face-calibration/使用说明.txt').read_text('utf8'),'utf8')
report={'cold_reopen':True,'packed_images':sum(im.source=='FILE' for im in bpy.data.images),'geometry_switch_max_delta_m':deltas,
        'reference_geometry_layer':True,'raw_parameter_geometry_retained':True,'exact_game_import_equivalence':'unverified'}
(OUT/'face-calibration/portable-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print('KURUMI_CALIBRATED_PORTABLE_PASS',json.dumps(report,ensure_ascii=False),flush=True)
