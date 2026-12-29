import bpy,json
from pathlib import Path
from mathutils import Vector
from mathutils.geometry import barycentric_transform
from bpy_extras import view3d_utils
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/kurumi-custom-5s'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-灯海回眸-5秒.blend'),load_ui=False)
s=bpy.context.scene;s.frame_set(150);deps=bpy.context.evaluated_depsgraph_get();cam=s.camera
for x,y in [(482,326),(475,237),(499,240),(492,268),(475,279),(471,288)]:
    frame=cam.data.view_frame(scene=s);p=frame[0]*(x/960)*(1-y/540)+frame[1]*(x/960)*(y/540)+frame[2]*(1-x/960)*(y/540)+frame[3]*(1-x/960)*(1-y/540)
    direction=(cam.matrix_world.to_3x3()@p).normalized()
    result=s.ray_cast(deps,cam.matrix_world.translation,direction)
    print('RAY',x,y,result[0],result[4].name if result[0] else '',list(result[1]),flush=True)
    if (x,y)==(482,326) and result[0]:
        ob=result[4].evaluated_get(deps);me=ob.to_mesh();poly=me.polygons[result[3]];loops=poly.loop_indices[:3]
        points=[ob.matrix_world@me.vertices[me.loops[i].vertex_index].co for i in loops]
        uvs=[Vector((me.uv_layers.active.data[i].uv.x,me.uv_layers.active.data[i].uv.y,0)) for i in loops]
        uv=barycentric_transform(result[1],*points,*uvs);print('HIT_UV',list(uv),flush=True)
        for node in ob.material_slots[0].material.node_tree.nodes:
            if node.type=='TEX_IMAGE':
                im=node.image;xx=min(im.size[0]-1,max(0,int(uv.x*im.size[0])));yy=min(im.size[1]-1,max(0,int(uv.y*im.size[1])));at=(yy*im.size[0]+xx)*4;print('HIT_IMAGE',im.name,im.filepath,list(im.pixels[at:at+4]),flush=True)
        ob.to_mesh_clear()
src=json.loads((OUT/'source/prefabs/ch_f_japan_onmyoji_lv_s24.json').read_text('utf8'))['objects']
print('PART_FLAGS',[(v['tree']['gameObjectName'],v['tree']['groupTagVal'],v['tree']['extraBodyVal']) for v in src.values() if 'gameObjectName' in v['tree'] and v['tree'].get('lodLvl')==0],flush=True)
