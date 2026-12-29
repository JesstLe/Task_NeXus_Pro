import bpy,json,time,sys
from pathlib import Path
import tn_star_viewer as ui
ex=ui.extra
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';DEST=OUT/'交付';window=next(iter(bpy.context.window_manager.windows));before=window.scene;values={k:[int(bpy.data.objects['星格数值 | '+k][l]) for l in ui.LABELS[k]] for k in ui.SCENES};reports=[]
only=sys.argv[sys.argv.index('--only')+1] if '--only' in sys.argv else None
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
for kind,setting,name in [('hero','100114','妖刀姬-谪星.png'),('weapon','100120','阔刀-谪星.png'),('yunqing','STATE1','云庆-形态一.png'),('yunqing','STATE2','云庆-形态二.png'),('chain','STATIC','链剑-冰刃.png'),('chain','WATER','链剑-水生花.png')]:
    if only and kind!=only:continue
    scene=bpy.data.scenes[ui.SCENES[kind] if kind in ui.SCENES else ex.SCENES[kind]];window.scene=scene
    if kind in ui.SCENES:
        scene.tnstar_preset=setting
        if kind=='hero':scene.tnstar_carrier_pose='DEFAULT'
    else:scene.tnextra_mode=setting
    scene.frame_set(46);scene.render.resolution_x=1000;scene.render.resolution_y=1250;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.cycles.samples=48;scene.render.filepath=str(DEST/name)
    for n in scene.node_tree.nodes:
        if n.type=='R_LAYERS':n.scene=scene
    start=time.perf_counter()
    with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=scene.name)
    reports.append({'file':name,'seconds':round(time.perf_counter()-start,2)})
if not only:
    scene=bpy.data.scenes[ui.SCENES['hero']];window.scene=scene;camera=scene.camera;scene.camera=next(o for o in bpy.data.collections['TN | 樱花庭院'].objects if o.type=='CAMERA');scene.render.resolution_x=1800;scene.render.resolution_y=1125;scene.cycles.samples=64;scene.render.filepath=str(DEST/'樱花庭院-全景.png')
    with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=scene.name)
    scene.camera=camera
for kind,v in values.items():
    for label,value in zip(ui.LABELS[kind],v):bpy.data.objects['星格数值 | '+kind][label]=value
    ui.apply_values(bpy.data.scenes[ui.SCENES[kind]])
for kind,name in ex.SCENES.items():bpy.data.scenes[name].tnextra_mode='STATE1' if kind=='yunqing' else 'STATIC'
for scene in bpy.data.scenes:
    if scene.name in list(ui.SCENES.values())+list(ex.SCENES.values()):scene.render.resolution_x=1200;scene.render.resolution_y=1600;scene.cycles.samples=64
window.scene=before
if not bpy.app.background:
    with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
if only and (OUT/'final-still-audit.json').exists():reports=[r for r in json.loads((OUT/'final-still-audit.json').read_text('utf8')) if r['file'] not in [x['file'] for x in reports]]+reports
(OUT/'final-still-audit.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),'utf8');print(json.dumps(reports,ensure_ascii=False))
