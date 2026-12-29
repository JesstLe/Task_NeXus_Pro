import bpy,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
garden=bpy.data.collections['TN | 樱花庭院']
trees=[o for o in garden.objects if o.type=='MESH' and o.name.startswith('庭院 | 樱树')]
for trunk in trees:
    if not trunk.data.name.startswith('樱树干'):continue
    flowers=next(o for o in trees if o.data.name.startswith('樱花簇') and (o.location-trunk.location).length<.001)
    flowers.scale=trunk.scale;flowers.rotation_euler=trunk.rotation_euler
window=next(iter(bpy.context.window_manager.windows));scene=bpy.data.scenes['妖刀姬_星格预览'];window.scene=scene
camera=scene.camera;size=(scene.render.resolution_x,scene.render.resolution_y);path=scene.render.filepath
scene.camera=next(o for o in garden.objects if o.type=='CAMERA');scene.render.resolution_x=1600;scene.render.resolution_y=1000;scene.render.filepath=str(OUT/'樱花庭院-全景.png');t=time.perf_counter()
with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=scene.name)
scene.camera=camera;scene.render.resolution_x,scene.render.resolution_y=size;scene.render.filepath=path
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'render_seconds':round(time.perf_counter()-t,2),'file':'樱花庭院-全景.png'}))
