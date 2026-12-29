"""Cold-reopen the packed scene, audit key motion states, and render the short."""
import bpy, json, sys
from pathlib import Path
import numpy as np
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/kurumi-custom-5s'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-灯海回眸-5秒.blend'),load_ui=False)
s=bpy.context.scene
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='OPTIX'
prefs.get_devices()
for device in prefs.devices:device.use=device.type=='OPTIX'
s.cycles.device='GPU'
body=bpy.data.objects['胡桃 | 连续头颈与躯体']
group=body.vertex_groups['脸颈接缝'].index
seam={v.index for v in body.data.vertices if any(g.group==group and g.weight>.5 for g in v.groups)}
incident={i:set() for i in seam}
for p in body.data.polygons:
    for i in p.vertices:
        if i in incident:incident[i].add(p.material_index)
assert len(seam)==66,len(seam)
assert all(len(ids)==2 for ids in incident.values()),incident
images=[i for i in bpy.data.images if i.source=='FILE']
assert all(i.packed_file for i in images)
assert len({i.filepath for i in images})==len(images)
assert s.frame_end-s.frame_start+1==150 and s.render.fps==30
checks=[]
for frame in [1,38,72,100,112,126,139,150]:
    s.frame_set(frame)
    deps=bpy.context.evaluated_depsgraph_get()
    foot_min=10.
    for ob in s.objects:
        if ob.type!='MESH' or ob.hide_render or ob.parent is None:continue
        ev=ob.evaluated_get(deps);me=ev.to_mesh()
        vertices=np.array([ev.matrix_world@v.co for v in me.vertices])
        assert np.isfinite(vertices).all(),(frame,ob.name)
        foot_min=min(foot_min,float(vertices[:,2].min()))
        ev.to_mesh_clear()
    assert foot_min>=.005,(frame,foot_min)
    checks.append({'frame':frame,'lowest_character_vertex_m':foot_min,'continuous_skin_seam_vertices':len(seam)})
report={'cold_reopen':True,'native_motion_frames':150,'fps':30,'packed_images':len(images),
        'seam_vertices_shared_by_face_and_body_materials':len(seam),'motion_checks':checks,
        'visual_status':'Corrected keyframe drafts inspected; full sequence pending render/decode review.'}
(OUT/'delivery-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print('KURUMI_COLD_AUDIT_PASS',json.dumps(report,ensure_ascii=False),flush=True)
if '--render' in sys.argv:
    s.render.filepath=str(OUT/'frames/frame_')
    s.render.resolution_percentage=100
    s.cycles.samples=32
    bpy.ops.render.render(animation=True)
    print('KURUMI_ALL_FRAMES_RENDERED',flush=True)
else:
    s.frame_set(150)
    s.render.filepath=str(OUT/'修正后近景.png')
    bpy.ops.render.render(write_still=True)
    print('KURUMI_CLOSEUP_READY',flush=True)
