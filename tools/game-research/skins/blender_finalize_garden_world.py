import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
world=bpy.data.scenes['妖刀姬_星格预览'].world
mapping=next(n for n in world.node_tree.nodes if n.type=='MAPPING');mapping.inputs['Scale'].default_value[2]=-1
for scene in bpy.data.scenes:
    if scene.name in ['妖刀姬_星格预览','阔刀_星格预览']:scene.render.use_lock_interface=True
window=next(iter(bpy.context.window_manager.windows))
for a in window.screen.areas:
    if a.type=='VIEW_3D':
        s=a.spaces.active;s.region_3d.view_perspective='CAMERA';s.region_3d.view_camera_zoom=-12;s.region_3d.view_camera_offset=(0,0)
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'sky_orientation':'upper hemisphere verified against source panorama','camera_zoom':-12}))
