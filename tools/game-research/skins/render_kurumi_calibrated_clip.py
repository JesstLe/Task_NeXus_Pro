"""Render the updated character region using the unchanged film camera/set."""
import bpy,json,sys
from pathlib import Path
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/kurumi-custom-5s'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-面部校准.blend'),load_ui=False)
s=bpy.context.scene
prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
for d in prefs.devices:d.use=d.type=='OPTIX'
s.cycles.device='GPU';s.cycles.samples=24
s.render.resolution_percentage=100;s.render.use_border=True;s.render.use_crop_to_border=False
rig=bpy.data.objects['胡桃 | 人物动作骨架'];body=bpy.data.objects['胡桃 | 连续头颈与躯体']
assert all(im.packed_file for im in bpy.data.images if im.source=='FILE')
states={}
for value in [0.,1.]:
    rig['几何校准']=value;rig.update_tag();bpy.context.view_layer.update()
    for ob in [body,bpy.data.objects['face | eyelash_lm1']]:ob.data.shape_keys.update_tag()
    bpy.context.view_layer.update();deps=bpy.context.evaluated_depsgraph_get()
    states[value]={}
    for ob in [body,bpy.data.objects['face | eyelash_lm1']]:
        ev=ob.evaluated_get(deps);me=ev.to_mesh()
        states[value][ob.name]=np.array([v.co for v in me.vertices]);ev.to_mesh_clear()
for name in states[0.]:
    assert np.max(np.linalg.norm(states[1.][name]-states[0.][name],axis=1))>.001,name
rig['几何校准']=1.;rig.update_tag();bpy.context.view_layer.update()
objects=[o for o in s.objects if o.type=='MESH' and o.parent==rig and not o.hide_render]
W,H=s.render.resolution_x,s.render.resolution_y
dest=OUT/'calibrated-patches';dest.mkdir(exist_ok=True)
records=[]
frames=[1,72,112,150] if '--draft' in sys.argv else range(1,151)
for frame in frames:
    s.frame_set(frame);deps=bpy.context.evaluated_depsgraph_get();points=[];lowest=10
    for ob in objects:
        ev=ob.evaluated_get(deps);me=ev.to_mesh()
        world=[ev.matrix_world@v.co for v in me.vertices]
        assert np.isfinite(np.array(world)).all()
        lowest=min(lowest,min(v.z for v in world))
        points.extend(world_to_camera_view(s,s.camera,v)[:2] for v in world)
        ev.to_mesh_clear()
    assert lowest>.005,(frame,lowest)
    p=np.array(points)
    left=max(0,int(np.floor(p[:,0].min()*W))-40);right=min(W,int(np.ceil(p[:,0].max()*W))+40)
    bottom=max(0,int(np.floor(p[:,1].min()*H))-40);top=min(H,int(np.ceil(p[:,1].max()*H))+40)
    s.render.border_min_x=max(0,left-48)/W;s.render.border_max_x=min(W,right+48)/W
    s.render.border_min_y=max(0,bottom-48)/H;s.render.border_max_y=min(H,top+48)/H
    s.render.filepath=str(dest/f'character_{frame:04d}.png');bpy.ops.render.render(write_still=True)
    records.append({'frame':frame,'head_update_box':[left,H-top,right,H-bottom],'lowest_character_vertex_m':lowest})
    print('CALIBRATED_FILM_FRAME',frame,flush=True)
(OUT/'face-calibration'/('clip-draft-audit.json' if '--draft' in sys.argv else 'clip-region-audit.json')).write_text(json.dumps(records),'utf8')
print('KURUMI_CALIBRATED_CLIP_READY',len(records),flush=True)
