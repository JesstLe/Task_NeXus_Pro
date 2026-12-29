"""Re-render the corrected eye region with the original camera and lighting."""
import bpy,json,sys
import numpy as np
from pathlib import Path
from bpy_extras.object_utils import world_to_camera_view
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/kurumi-custom-5s'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-灯海回眸-5秒.blend'),load_ui=False)
s=bpy.context.scene
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='OPTIX';prefs.get_devices()
for device in prefs.devices:device.use=device.type=='OPTIX'
s.cycles.device='GPU';s.cycles.samples=32
s.render.resolution_percentage=100
s.render.use_border=True;s.render.use_crop_to_border=False
w,h=s.render.resolution_x,s.render.resolution_y
body=bpy.data.objects['胡桃 | 连续头颈与躯体']
head=[v.index for v in body.data.vertices if v.co.z>1.56]
tmp=OUT/'eye-patches';tmp.mkdir(exist_ok=True)
records=[]
selected=[90] if '--test' in sys.argv else range(1,151)
for frame in selected:
    assert (OUT/f'frames/frame_{frame:04d}.png').is_file()
    s.frame_set(frame);deps=bpy.context.evaluated_depsgraph_get()
    ev=body.evaluated_get(deps);me=ev.to_mesh()
    projected=np.array([world_to_camera_view(s,s.camera,ev.matrix_world@me.vertices[i].co)[:2] for i in head])
    ev.to_mesh_clear()
    left=max(0,int(np.floor(projected[:,0].min()*w))-24)
    right=min(w,int(np.ceil(projected[:,0].max()*w))+24)
    bottom=max(0,int(np.floor(projected[:,1].min()*h))-24)
    top=min(h,int(np.ceil(projected[:,1].max()*h))+24)
    s.render.border_min_x=max(0,left-48)/w;s.render.border_max_x=min(w,right+48)/w
    s.render.border_min_y=max(0,bottom-48)/h;s.render.border_max_y=min(h,top+48)/h
    patch=tmp/f'eye_{frame:04d}.png';s.render.filepath=str(patch)
    bpy.ops.render.render(write_still=True)
    box=(left,h-top,right,h-bottom)
    records.append({'frame':frame,'head_update_box':box,'render_context_pixels':48})
    print('EYE_UPDATE_FRAME',frame,flush=True)
(OUT/('eye-update-test.json' if '--test' in sys.argv else 'eye-update-audit.json')).write_text(json.dumps(records),'utf8')
print('KURUMI_EYE_UPDATE_READY',len(records),flush=True)
