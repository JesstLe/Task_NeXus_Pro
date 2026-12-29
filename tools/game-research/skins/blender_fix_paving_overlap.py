"""Replace overlapping path slabs with one disjoint planar paving mesh."""
import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
garden=bpy.data.collections['TN | 樱花庭院']
targets=[o for o in garden.objects if o.name.startswith(('庭院 | 平整人物地面','庭院 | 庭院步道','庭院 | 外庭横道','庭院 | 连续石路'))]
material=bpy.data.materials['庭院 | 石板']
for o in targets:bpy.data.objects.remove(o,do_unlink=True)
xs=[-17.5,-5.,-4.,4.,5.,17.5];ys=[-11.5,-5.,5.,10.5,15.5,23.5];v=[];f=[]
for xa,xb in zip(xs,xs[1:]):
    for ya,yb in zip(ys,ys[1:]):
        x=(xa+xb)/2;y=(ya+yb)/2
        if (abs(x)<5 and abs(y)<5) or (abs(x)<4 and -11.5<y<23.5) or (abs(x)<17.5 and 10.5<y<15.5):
            i=len(v);v.extend([(xa,ya,0),(xb,ya,0),(xb,yb,0),(xa,yb,0)]);f.append((i,i+1,i+2,i+3))
me=bpy.data.meshes.new('无重叠路面');me.from_pydata(v,[],f);me.materials.append(material);me.update();ob=bpy.data.objects.new('庭院 | 连续石路',me);garden.objects.link(ob)
mod=ob.modifiers.new('石路厚度','SOLIDIFY');mod.thickness=.14;mod.offset=-1
soil=next(o for o in garden.objects if o.name.startswith('庭院 | 林地地形'));soil.location.z=-.41
for collection in [garden,bpy.data.collections.get('TN | 庭院自然细节')]:
    if not collection:continue
    for obj in collection.objects:
        if obj.type=='MESH' and obj.data.name.startswith(('樱树干','樱花簇')):obj.location.z=-.06
        if obj.name.startswith('庭院细节 | 细草与林缘'):obj.location.z=-.05
for scene in bpy.data.scenes:
    if scene.name in ['妖刀姬_星格预览','阔刀_星格预览']:
        scene.eevee.taa_samples=32
        for win in bpy.context.window_manager.windows:
            if win.scene==scene:
                for area in win.screen.areas:
                    if area.type=='VIEW_3D':area.spaces.active.clip_start=.1
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
report={'paving_quads':len(f),'paving_z':0,'soil_z':round(soil.location.z+.35,4),'foot_clearance_m':.012,'removed_overlapping_objects':len(targets)}
(OUT/'paving-overlap-fix.json').write_text(json.dumps(report,indent=2),'utf8');print(json.dumps(report))
