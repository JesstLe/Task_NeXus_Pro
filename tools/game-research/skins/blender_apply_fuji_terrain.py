import bpy,numpy as np,json,math
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';ASSETS=OUT/'garden-assets';dem=np.load(ASSETS/'fuji-dem/terrain.npz')
garden=bpy.data.collections['TN | 樱花庭院'];mountain=next(o for o in garden.objects if o.name.startswith('庭院 | 远山') and o.type=='MESH');height=dem['height'];x,y=np.meshgrid(dem['x'],dem['y']);ny,nx=height.shape
verts=np.stack([220+x*.1,1650+y*.1,(height-400)*.1],axis=-1).reshape(-1,3);faces=[(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i) for j in range(ny-1) for i in range(nx-1)]
mesh=bpy.data.meshes.new('Fuji | GSI elevation 1 to 10');mesh.from_pydata(verts,[],faces);mesh.materials.append(mountain.active_material);mesh.update();mountain.data=mesh;mountain['terrain_source']='https://maps.gsi.go.jp/development/demtile.html';mountain['attribution']='出典：国土地理院 標高タイル。加工して作成（縮尺・回転・雪材質を追加）。'
for p in mesh.polygons:p.use_smooth=True
for scene in bpy.data.scenes:
    if scene.name not in ['妖刀姬_星格预览','阔刀_星格预览']:continue
    env=next(n for n in scene.world.node_tree.nodes if n.type=='TEX_ENVIRONMENT');env.image=bpy.data.images.load(str(ASSETS/'belfast_sunset_puresky_environment.hdr'),check_existing=True)
    mapping=next(n for n in scene.world.node_tree.nodes if n.type=='MAPPING');mapping.inputs['Rotation'].default_value[2]=math.radians(95)
    next(n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND').inputs['Strength'].default_value=.65
# Inspect the photographic map's orientation without a second scene render.
im=env.image;p=np.empty(len(im.pixels),dtype=np.float32);im.pixels.foreach_get(p);p=p.reshape((im.size[1],im.size[0],4))[::4,::4].copy();rgb=np.maximum(p[:,:,:3],0);p[:,:,:3]=(rgb/(1+rgb))**(1/2.2);p[:,:,3]=1
preview=bpy.data.images.new('HDR finish inspection',width=p.shape[1],height=p.shape[0],alpha=False);preview.pixels.foreach_set(p.ravel());preview.filepath_raw=str(ASSETS/'belfast-inspection.png');preview.file_format='PNG';preview.save();bpy.data.images.remove(preview)
bpy.ops.file.pack_all();window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'terrain_vertices':len(verts),'source_height_m':[float(height.min()),float(height.max())],'render_scale':.1,'hdr':env.image.name}))
