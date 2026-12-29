import bpy,json,time
from pathlib import Path
import tn_extra_runtime as ext
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';folder=OUT/'delivery-renders';folder.mkdir(exist_ok=True);window=next(iter(bpy.context.window_manager.windows));before=window.scene;report=[]
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
for kind,mode,frame in [('yunqing','STATE1',61),('yunqing','STATE2',61),('chain','STATIC',61),('chain','WATER',41),('chain','MOTION',21),('chain','BATTLE0',12)]:
    scene=bpy.data.scenes[ext.SCENES[kind]];window.scene=scene
    for node in scene.node_tree.nodes:
        if node.type=='R_LAYERS':node.scene=scene
    scene.tnextra_mode=mode;scene.frame_set(frame);scene.render.resolution_x=900;scene.render.resolution_y=1100;scene.cycles.samples=32;scene.render.filepath=str(folder/(kind+'-'+mode+'.png'));start=time.perf_counter()
    with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=scene.name)
    report.append({'kind':kind,'mode':mode,'render_seconds':round(time.perf_counter()-start,2),'visible_particles':sum(o.get('active_particles',0) for o in scene.objects if not o.hide_render),'visible_models':[o.name for o in scene.objects if o.get('tnextra_part') and not o.hide_render]})
for kind,name in ext.SCENES.items():
    scene=bpy.data.scenes[name];scene.tnextra_mode='STATE1' if kind=='yunqing' else 'STATIC';scene.render.resolution_x=1200;scene.render.resolution_y=1600;scene.cycles.samples=64
window.scene=before
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
(OUT/'extra-preview-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps(report,ensure_ascii=False))
