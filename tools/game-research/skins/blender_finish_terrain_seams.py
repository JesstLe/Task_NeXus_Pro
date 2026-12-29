import bpy,numpy as np,json
from pathlib import Path
from mathutils import Vector
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';g=bpy.data.collections['TN | 樱花庭院'];m=next(o for o in g.objects if o.name.startswith('庭院 | 远山') and o.type=='MESH');dem=np.load(OUT/'garden-assets/fuji-dem/terrain.npz');h=dem['height'];ny,nx=h.shape;x,y=np.meshgrid(dem['x'],dem['y']);v=np.stack([220+x*.1,1650+y*.1,(h-800)*.1],axis=-1).reshape(-1,3).tolist();f=[(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i) for j in range(ny-1) for i in range(nx-1)]
# Join the north edge into the garden hinterland, so no sky is visible below DEM.
for side in ['N','S','W','E']:
    ids=list(range(nx)) if side=='N' else list(range((ny-1)*nx,ny*nx)) if side=='S' else [j*nx for j in range(ny)] if side=='W' else [j*nx+nx-1 for j in range(ny)]
    previous=ids
    for ring in range(1,5):
        current=[]
        for ident in ids:
            px,py,pz=v[ident];t=ring/4
            if side=='N':py=py*(1-t)+100*t
            elif side=='S':py+=t*1500
            elif side=='W':px-=t*1500
            else:px+=t*1500
            current.append(len(v));v.append((px,py,pz*(1-t)-.15*t))
        for a,b,c,d in zip(previous,previous[1:],current,current[1:]):f.append((a,b,d,c) if side in ['S','W'] else (b,a,c,d))
        previous=current
me=bpy.data.meshes.new('Fuji | continuous terrain');me.from_pydata(v,[],f);me.materials.append(m.active_material);me.update();m.data=me
for face in me.polygons:face.use_smooth=True
window=next(iter(bpy.context.window_manager.windows));before=window.scene;src=next(o for o in g.objects if o.type=='CAMERA');probe=bpy.data.scenes.new('TN sky probe');probe.render.engine='CYCLES';probe.cycles.device='GPU';probe.cycles.samples=4;probe.render.resolution_x=512;probe.render.resolution_y=320;probe.view_settings.view_transform='AgX';probe.world=before.world.copy();camera=src.copy();camera.data=src.data.copy();probe.collection.objects.link(camera);probe.camera=camera;window.scene=probe
env=next(n for n in probe.world.node_tree.nodes if n.type=='TEX_ENVIRONMENT');mapping=next(n for n in probe.world.node_tree.nodes if n.type=='MAPPING');links=probe.world.node_tree.links
for index in range(3):
    if index==0:
        for link in list(env.inputs[0].links):links.remove(link)
    else:
        links.new(mapping.outputs[0],env.inputs[0]);mapping.inputs['Scale'].default_value[2]=1 if index==1 else -1
    probe.render.filepath=str(OUT/('sky-probe-'+str(index)+'.png'))
    with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=probe.name)
window.scene=before;bpy.data.scenes.remove(probe)
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'terrain_vertices':len(v),'terrain_faces':len(f),'sky_probes':3}))
