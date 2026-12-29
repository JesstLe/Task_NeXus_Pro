"""Fixed-camera face-only views, independent of the film pose and environment."""
import bpy,json,sys,math
from pathlib import Path
from mathutils import Vector,Quaternion
from mathutils.geometry import barycentric_transform
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s'
DEST=OUT/'face-calibration';DEST.mkdir(exist_ok=True)
calibrated='--calibrated' in sys.argv
native_eye='--native-eye' in sys.argv
native_bindings='--native-bindings' in sys.argv
if native_bindings and (calibrated or native_eye):raise ValueError('source integration must run independently of other studies')
if native_eye and calibrated:raise ValueError('native diagnostic cannot use manual calibration')
if native_eye:DEST=OUT/'native-face'
if native_bindings:DEST=OUT/'native-face/model-integration'
bpy.ops.wm.open_mainfile(filepath=str(OUT/('胡桃-面部校准.blend' if calibrated else '胡桃-灯海回眸-5秒.blend')),load_ui=False)
if native_bindings:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from bind_kurumi_native_model import apply
    apply()
if native_eye:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from blender_native_eye_nodes import apply
    customer=json.loads((OUT/'customer-face.json').read_text('utf8'))
    cosmetics=json.loads((OUT/'source/cosmetics/assets.json').read_text('utf8'))
    face_source=json.loads((ROOT/'artifacts/game-research/test-stars-20261103/blender/source/features/face/face-runtime.json').read_text('utf8'))
    record=next(v for v in cosmetics['items'] if v['id']==int(customer['parameters']['230200']['1']))
    iris=cosmetics['images'][record['properties']['3'].lower()]['file']
    eye=next(p for p in face_source['parts'] if p['name']=='eyes_lm1')
    source_floats=face_source['materials'][eye['materials'][0]]['floats']
    m=bpy.data.materials['客户妆容 | eyes_lm1']
    audit=apply(m,iris,customer['parameters'],source_floats)
    (DEST/'eye-node-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
s=bpy.context.scene
prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
for d in prefs.devices:d.use=d.type=='OPTIX'
s.cycles.device='GPU';s.cycles.samples=32
s.render.resolution_x=s.render.resolution_y=1000;s.render.resolution_percentage=100
s.render.use_compositing=False;s.render.use_border=False
s.world.node_tree.nodes.clear();n=s.world.node_tree.nodes;l=s.world.node_tree.links
bg=n.new('ShaderNodeBackground');bg.inputs[0].default_value=(.12,.12,.12,1);bg.inputs[1].default_value=.3
o=n.new('ShaderNodeOutputWorld');l.new(bg.outputs[0],o.inputs[0])
rig=bpy.data.objects['胡桃 | 人物动作骨架'];rig.animation_data_clear()
for bone in rig.pose.bones:
    bone.rotation_mode='QUATERNION';bone.rotation_quaternion=Quaternion((1,0,0,0))
for ob in list(s.objects):
    if ob.type=='LIGHT':bpy.data.objects.remove(ob,do_unlink=True)
    elif ob.type=='MESH' and ob.parent is None:ob.hide_render=True
def area(name,loc,energy,size):
    data=bpy.data.lights.new(name,'AREA');data.energy=energy;data.shape='DISK';data.size=size
    ob=bpy.data.objects.new(name,data);s.collection.objects.link(ob);ob.location=loc
    ob.rotation_euler=(Vector((0,-.04,1.68))-ob.location).to_track_quat('-Z','Y').to_euler()
area('key',(-.7,-1.3,2.1),65,.85);area('fill',(.7,-1.2,1.8),35,.7)
cam=s.camera;cam.animation_data_clear();cam.data.animation_data_clear();cam.data.dof.use_dof=False
cam.data.type='ORTHO';cam.data.ortho_scale=.42 if '--hair' in sys.argv else .30
center=1.72 if '--hair' in sys.argv else 1.684
cam.location=(0,-3,center);cam.rotation_euler=(Vector((0,0,center))-cam.location).to_track_quat('-Z','Y').to_euler()
for ob in s.objects:
    if ob.name.startswith('hair_ss1') and '--hair' not in sys.argv:ob.hide_render=True
if '--albedo' in sys.argv:
    m=next(m for m in bpy.data.materials if m.name=='客户妆容 | face_lm1')
    n=m.node_tree.nodes;l=m.node_tree.links
    p=next(n for n in n if n.type=='BSDF_PRINCIPLED');o=next(n for n in n if n.type=='OUTPUT_MATERIAL')
    e=n.new('ShaderNodeEmission');l.new(p.inputs['Base Color'].links[0].from_socket,e.inputs[0]);l.new(e.outputs[0],o.inputs['Surface'])
    s.render.filepath=str(DEST/'face-basecolor-debug.png');bpy.ops.render.render(write_still=True)
    for node in n:
        if node.type=='MIX_RGB':print('FACE_MIX',node.name,node.blend_type,[i.links[0].from_node.name if i.is_linked else list(i.default_value) if i.type=='RGBA' else i.default_value for i in node.inputs],flush=True)
    raise SystemExit
s.render.filepath=str(DEST/('face-native-bindings.png' if native_bindings else 'face-native-eye-diagnostic.png' if native_eye else 'face-portrait-calibrated.png' if '--hair' in sys.argv else 'face-front-calibrated.png' if calibrated else 'face-front-textured.png'));bpy.ops.render.render(write_still=True)
if native_bindings:
    for im in bpy.data.images:
        if im.source=='FILE' and not im.packed_file:im.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(DEST/'胡桃-原生材质接线检查.blend'))
    print('NATIVE_MODEL_BINDING_STUDY_READY',flush=True)
    raise SystemExit
if native_eye:
    for im in bpy.data.images:
        if im.source=='FILE' and not im.packed_file:im.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(DEST/'原生眼部采样诊断.blend'))
    print('NATIVE_EYE_DIAGNOSTIC_READY',flush=True)
    raise SystemExit
if '--views' in sys.argv:
    for angle in [-20,20]:
        a=math.radians(angle);cam.location=(math.sin(a)*3,-math.cos(a)*3,center)
        cam.rotation_euler=(Vector((0,0,center))-cam.location).to_track_quat('-Z','Y').to_euler()
        s.render.filepath=str(DEST/f'face-angle-{angle:+d}.png');bpy.ops.render.render(write_still=True)
    print('KURUMI_FACE_ANGLES_READY',flush=True)
    raise SystemExit
deps=bpy.context.evaluated_depsgraph_get()
for px,py in [(500,660),(500,600),(600,520)]:
    origin=Vector(((px/1000-.5)*.30,-3,1.684+(.5-py/1000)*.30))
    hit=s.ray_cast(deps,origin,Vector((0,1,0)))
    if not hit[0]:continue
    ob=hit[4].evaluated_get(deps);me=ob.to_mesh();poly=me.polygons[hit[3]];loops=poly.loop_indices[:3]
    pts=[ob.matrix_world@me.vertices[me.loops[i].vertex_index].co for i in loops]
    uvs=[Vector((*me.uv_layers.active.data[i].uv,0)) for i in loops]
    uv=barycentric_transform(hit[1],*pts,*uvs);mat=ob.material_slots[poly.material_index].material
    print('FACE_RAY',px,py,ob.name,poly.material_index,mat.name,list(uv),flush=True)
    for node in mat.node_tree.nodes:
        if node.type!='TEX_IMAGE':continue
        im=node.image;xx=max(0,min(im.size[0]-1,int(uv.x*im.size[0])));yy=max(0,min(im.size[1]-1,int(uv.y*im.size[1])));at=(yy*im.size[0]+xx)*4
        print('FACE_TEX',im.name,list(im.pixels[at:at+4]),flush=True)
    ob.to_mesh_clear()
if '--clay' in sys.argv:
    for name in ['胡桃 | 连续头颈与躯体','face | eyelash_lm1']:
        ob=bpy.data.objects[name]
        for slot in ob.material_slots:
            m=slot.material
            for node in m.node_tree.nodes:
                if node.type!='BSDF_PRINCIPLED':continue
                for socket in ['Base Color','Normal']:
                    for link in list(node.inputs[socket].links):m.node_tree.links.remove(link)
                node.inputs['Base Color'].default_value=(.5,.5,.5,1)
    s.render.filepath=str(DEST/('face-clay-calibrated.png' if calibrated else 'face-front-clay.png'));bpy.ops.render.render(write_still=True)
print('KURUMI_FACE_STUDY_READY',flush=True)
