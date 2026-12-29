import bpy,json
from mathutils import Vector
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
removed=[]
for name in ['模型圆形展台','展台上表面','展台青色环','展台外围刻线']:
    obj=bpy.data.objects.get(name)
    if obj and obj.name in bpy.data.collections['TN | 自由漫游街区'].objects:
        removed.append(obj.name)
        bpy.data.objects.remove(obj,do_unlink=True)
report={'removed':removed,'models':{}}
window=next(iter(bpy.context.window_manager.windows))
for kind,name in [('hero','妖刀姬_星格预览'),('weapon','阔刀_星格预览')]:
    scene=bpy.data.scenes[name]
    window.scene=scene
    old_floor=bpy.data.objects.get(kind+' ground')
    if old_floor:
        old_floor.hide_render=True
        old_floor.hide_viewport=True
    parts=[o for o in scene.objects if o.type=='MESH' and o.name.startswith(('hero | ','hair | ') if kind=='hero' else ('weapon | ',))]
    for obj in parts:
        if obj.get('tnstar_plinth_lift'):
            obj.location.z-=obj['tnstar_plinth_lift']
            del obj['tnstar_plinth_lift']
    window.view_layer.update()
    points=[o.matrix_world@v.co for o in parts if not o.hide_render for v in o.data.vertices]
    lo=Vector([min(p[i] for p in points) for i in range(3)])
    hi=Vector([max(p[i] for p in points) for i in range(3)])
    delta=.008-lo.z
    for obj in parts:
        obj.location.z+=delta
        obj['tnstar_ground_alignment']=obj.get('tnstar_ground_alignment',0.)+delta
    window.view_layer.update()
    actual_min=min((o.matrix_world@v.co).z for o in parts if not o.hide_render for v in o.data.vertices)
    assert abs(actual_min-.008)<.0001
    center=(lo+hi)*.5+Vector((0,0,delta))
    camera=scene.camera
    camera.location=center+Vector((2.45,-8.8,1.1))
    camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.ortho_scale=max(hi.z-lo.z,(hi.x-lo.x)*4/3)*1.23
    report['models'][kind]={'before_min':list(lo),'before_max':list(hi),'ground_delta':delta,'foot_z':actual_min,'camera_scale':camera.data.ortho_scale}
window.scene=bpy.data.scenes['妖刀姬_星格预览']
area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
import tn_star_viewer as ui
ui.on_load(None)
with bpy.context.temp_override(window=window,area=area,region=region):
    ui.set_view(bpy.context,'MODEL')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星街区漫游.blend'),compress=True)
(OUT/'plinth-removal.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False))
