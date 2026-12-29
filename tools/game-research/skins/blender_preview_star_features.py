import bpy,json,time
from pathlib import Path
from mathutils import Vector
import tn_star_viewer as ui
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender';folder=OUT/'feature-renders';folder.mkdir(exist_ok=True)
window=next(iter(bpy.context.window_manager.windows));snapshots={k:[int(bpy.data.objects['星格数值 | '+k][v]) for v in ui.LABELS[k]] for k in ui.SCENES};report=[]
for kind,preset,view in [('hero','100115','back'),('hero','100115','hair'),('weapon','100120','front')]:
    scene=bpy.data.scenes[ui.SCENES[kind]];window.scene=scene;scene.tnstar_preset=preset;scene.frame_set(61)
    cam=scene.camera;old=(cam.location.copy(),cam.rotation_euler.copy(),cam.data.lens,scene.render.resolution_x,scene.render.resolution_y,scene.render.filepath,scene.cycles.samples)
    center=Vector((.38,0,1.15)) if kind=='hero' else Vector((0,0,1.35))
    if view=='back':cam.location=center+Vector((-2.8,5.0,1.0));cam.data.lens=60
    elif view=='hair':center=Vector((.38,0,1.69));cam.location=center+Vector((.35,-1.8,.16));cam.data.lens=85
    else:cam.location=center+Vector((1.3,-5.8,.5));cam.data.lens=62
    cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();scene.render.resolution_x=900;scene.render.resolution_y=1100;scene.cycles.samples=32;scene.render.filepath=str(folder/(kind+'_'+view+'.png'));t=time.perf_counter()
    with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=scene.name)
    report.append({'kind':kind,'view':view,'seconds':round(time.perf_counter()-t,2),'visible_particles':sum(o.get('active_particles',0) for o in scene.objects if not o.hide_render),'visible_feature_meshes':sum(bool(o.get('tnstar_family')) for o in scene.objects if not o.hide_render)})
    cam.location,cam.rotation_euler,cam.data.lens,scene.render.resolution_x,scene.render.resolution_y,scene.render.filepath,scene.cycles.samples=old
for kind,values in snapshots.items():
    c=bpy.data.objects['星格数值 | '+kind]
    for i,(label,v) in enumerate(zip(ui.LABELS[kind],values)):c[label]=bool(v) if i==len(values)-1 else v
    ui.apply_values(bpy.data.scenes[ui.SCENES[kind]])
window.scene=bpy.data.scenes['妖刀姬_星格预览']
print(json.dumps(report,ensure_ascii=False))
