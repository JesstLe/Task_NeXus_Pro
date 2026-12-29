"""Finish physically based materials and the reference garden without altering star values."""
import bpy,math,random,json
from pathlib import Path
from mathutils import Vector,Matrix
from mathutils.noise import noise_vector
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender';ASSETS=OUT/'garden-assets'
scenes=[bpy.data.scenes[n] for n in ['妖刀姬_星格预览','阔刀_星格预览']];garden=bpy.data.collections['TN | 樱花庭院'];rng=random.Random(7708)
old=bpy.data.collections.get('TN | 庭院自然细节')
if old:
    for ob in list(old.objects):bpy.data.objects.remove(ob,do_unlink=True)
    bpy.data.collections.remove(old)
detail=bpy.data.collections.new('TN | 庭院自然细节')
for scene in scenes:scene.collection.children.link(detail)

def mathnode(nodes,op,a,b=0):
    n=nodes.new('ShaderNodeMath');n.operation=op
    for socket,v in zip(n.inputs,[a,b]):
        if hasattr(v,'node'):nodes.id_data.links.new(v,socket)
        else:socket.default_value=v
    return n.outputs[0]

# Game BC5 normals carry XY in RG. NormalBentMap carries a separate bent
# direction in BA. Recover positive Z rather than interpreting B as normal Z.
normals=0
for material in bpy.data.materials:
    if not material.use_nodes or not material.name.startswith(('hero | ','hair | ','weapon | ','StarFX | ','StarFace | ')):continue
    nodes=material.node_tree.nodes;links=material.node_tree.links
    for normal in list(nodes):
        if normal.type!='NORMAL_MAP' or not normal.inputs['Color'].is_linked or normal.get('tnstar_decoded_rg'):continue
        source=normal.inputs['Color'].links[0].from_socket
        if source.node.type!='TEX_IMAGE':continue
        separate=nodes.new('ShaderNodeSeparateColor');links.new(source,separate.inputs[0]);x=mathnode(nodes,'SUBTRACT',mathnode(nodes,'MULTIPLY',separate.outputs[0],2),1);y=mathnode(nodes,'SUBTRACT',mathnode(nodes,'MULTIPLY',separate.outputs[1],2),1)
        z=mathnode(nodes,'ADD',mathnode(nodes,'MULTIPLY',mathnode(nodes,'SQRT',mathnode(nodes,'MAXIMUM',mathnode(nodes,'SUBTRACT',1,mathnode(nodes,'ADD',mathnode(nodes,'MULTIPLY',x,x),mathnode(nodes,'MULTIPLY',y,y))),0)),.5),.5)
        combine=nodes.new('ShaderNodeCombineColor');combine.name='Decoded BC5 RG normal';links.new(separate.outputs[0],combine.inputs[0]);links.new(separate.outputs[1],combine.inputs[1]);links.new(z,combine.inputs[2]);links.new(combine.outputs[0],normal.inputs['Color']);normal['tnstar_decoded_rg']=True;normals+=1
    for shader in nodes:
        if shader.type=='BSDF_PRINCIPLED' and material.name.startswith('hair | '):
            shader.inputs['Roughness'].default_value=.49;shader.inputs['Coat Weight'].default_value=0;shader.inputs['Specular IOR Level'].default_value=.28
        if shader.type=='EMISSION':shader.inputs['Strength'].default_value=.35

manifest=json.loads((ASSETS/'manifest.json').read_text('utf8'))
def photomat(name,asset,scale=1):
    m=bpy.data.materials.get('庭院 | '+name) or bpy.data.materials.new('庭院 | '+name);m.use_nodes=True;n=m.node_tree.nodes;n.clear();l=m.node_tree.links;bs=n.new('ShaderNodeBsdfPrincipled');out=n.new('ShaderNodeOutputMaterial');l.new(bs.outputs[0],out.inputs[0]);bs.inputs['Roughness'].default_value=.8
    geo=n.new('ShaderNodeNewGeometry');mapping=n.new('ShaderNodeVectorMath');mapping.operation='SCALE';mapping.inputs[3].default_value=scale;l.new(geo.outputs['Position'],mapping.inputs[0])
    maps=next(a['maps'] for a in manifest['assets'] if a['name']==asset)
    for record in maps:
        image=bpy.data.images.load(str(ASSETS/record['file']),check_existing=True);image.colorspace_settings.name='sRGB' if record['role']=='albedo' else 'Non-Color';tex=n.new('ShaderNodeTexImage');tex.image=image;tex.projection='BOX';tex.projection_blend=.25;l.new(mapping.outputs[0],tex.inputs[0])
        if record['role']=='albedo':l.new(tex.outputs[0],bs.inputs['Base Color']);color=tex.outputs[0]
        elif record['role']=='roughness':l.new(tex.outputs[0],bs.inputs['Roughness'])
    bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.45;bump.inputs['Distance'].default_value=.025;l.new(color,bump.inputs['Height']);l.new(bump.outputs[0],bs.inputs['Normal']);return m

forest=photomat('落叶林地','forest_ground_04',.46);grass=photomat('青草泥地','grass_ground',.52)
soil=next(o for o in garden.objects if o.name.startswith('庭院 | 林地地形'));soil.data.materials.clear();soil.data.materials.append(forest)
soil.location.z=-.41
# Noise changes the ground between the botanical patches, rather than flat brown.
n=forest.node_tree.nodes;l=forest.node_tree.links;bs=next(x for x in n if x.type=='BSDF_PRINCIPLED');base=bs.inputs['Base Color'].links[0].from_socket;noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.18;noise.inputs['Detail'].default_value=4;geo=next(x for x in n if x.type=='NEW_GEOMETRY');l.new(geo.outputs['Position'],noise.inputs[0]);mix=n.new('ShaderNodeMixRGB');mix.blend_type='MULTIPLY';mix.inputs[2].default_value=(.34,.46,.23,1);l.new(noise.outputs[0],mix.inputs[0]);l.new(base,mix.inputs[1]);l.new(mix.outputs[0],bs.inputs['Base Color'])

def meshob(name,verts,faces,mats,indices=None):
    me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.update()
    for m in mats:me.materials.append(m)
    for i,p in enumerate(me.polygons):p.use_smooth=True;p.material_index=indices[i] if indices else 0
    ob=bpy.data.objects.new('庭院细节 | '+name,me);detail.objects.link(ob);return ob

def plainmat(name,color,rough=.8):
    m=bpy.data.materials.get(name) or bpy.data.materials.new(name);m.use_nodes=True;bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(*color,1);bs.inputs['Roughness'].default_value=rough;return m

greens=[plainmat('庭院 | 草叶'+str(i),c) for i,c in enumerate([(.055,.09,.018),(.11,.15,.035),(.18,.19,.06),(.045,.065,.022)])]
for m in greens:m.node_tree.nodes.get('Principled BSDF').inputs['Subsurface Weight'].default_value=.1
verts=[];faces=[];indices=[]
for patch in range(900):
    x=rng.uniform(-30,34);y=rng.uniform(-22,55)
    if abs(x)<5 and -13<y<25 or abs(y-13)<3.1 and abs(x)<18 or abs(x-12)<7 and abs(y-17)<8:continue
    for blade in range(rng.randint(15,32)):
        center=Vector((x+rng.gauss(0,.24),y+rng.gauss(0,.24),-.008));ang=rng.random()*math.tau;w=rng.uniform(.006,.018);h=rng.uniform(.08,.25);side=Vector((math.cos(ang)*w,math.sin(ang)*w,0));lean=Vector((rng.uniform(-.06,.06),rng.uniform(-.06,.06),h));i=len(verts)
        verts.extend([center-side,center+side,center+lean*.65+side*.5,center+lean*.65-side*.5,center+lean]);faces.extend([(i,i+1,i+2,i+3),(i+3,i+2,i+4)]);indices.extend([rng.randrange(4)]*2)
meshob('细草与林缘',verts,faces,greens,indices)

petals=[m for m in bpy.data.materials if m.name.startswith('庭院 | 樱花瓣')][:5];verts=[];faces=[];indices=[]
for i in range(16000):
    x=rng.uniform(-24,27);y=rng.uniform(-18,48)
    # Keep a two-metre clear area around both models and their feet.
    if x*x+y*y<4:continue
    if abs(x-12)<6 and abs(y-17)<6:continue
    paved=(abs(x)<3.9 and -11.5<y<23.5) or (abs(y-13)<2.4 and abs(x)<17) or (abs(x)<4.9 and abs(y)<4.9)
    if paved and rng.random()>.25:continue
    z=.004 if abs(x)<4.9 and abs(y)<4.9 else -.006 if paved else .004
    size=rng.uniform(.009,.023);a=rng.random()*math.tau;u=Vector((math.cos(a),math.sin(a),0))*size;v=Vector((-math.sin(a),math.cos(a),0))*size*.6;c=Vector((x,y,z));start=len(verts);verts.extend([c-u*.8,c-u*.4+v,c+u+v*.25,c+u-v*.25,c-u*.4-v]);faces.append(tuple(start+k for k in range(5)));indices.append(rng.randrange(len(petals)))
meshob('散落花瓣',verts,faces,petals,indices)

# Add a deep, irregular grove. Trunk and blossom instances always share TRS.
templates={}
for ob in garden.objects:
    if ob.type=='MESH' and ob.name.startswith('庭院 | 樱树'):
        for prefix in ['樱树干','樱花簇']:
            if ob.data.name.startswith(prefix):templates.setdefault(ob.data.name,ob.data)
trunks=sorted([m for k,m in templates.items() if k.startswith('樱树干')],key=lambda m:m.name)[:4];flowers=sorted([m for k,m in templates.items() if k.startswith('樱花簇')],key=lambda m:m.name)[:4]
placements=[(rng.uniform(-85,85),rng.uniform(30,145)) for _ in range(400)]
placements.extend([(-13,-14),(-17,-5),(-13,4),(-17,14),(-11,28),(20,-9),(24,-2),(28,6),(28,17),(21,33),(-30,-13),(-28,6)])
for i,(x,y) in enumerate(placements):
    if abs(x-12)<9 and abs(y-17)<11:continue
    index=i%min(len(trunks),len(flowers));s=rng.uniform(1.12,1.8);angle=rng.uniform(-math.pi,math.pi)
    for me in [trunks[index],flowers[index]]:
        ob=bpy.data.objects.new('庭院细节 | 樱树林',me);detail.objects.link(ob);ob.location=(x,y,-.01);ob.scale=(s*1.18,s*1.18,s);ob.rotation_euler.z=angle

# A broad volcanic silhouette, crater rim, radial erosion and irregular snow.
mountain=next(o for o in garden.objects if o.name.startswith('庭院 | 远山') and o.type=='MESH');verts=[];faces=[];radial=160;angular=360
for j in range(radial):
    r=12+j/(radial-1)*1200
    for k in range(angular):
        a=math.tau*k/angular
        z=360*max(0,1-max(0,r-22)/1150)**2.1
        if r<25:z-=10*(1-r/25)
        erosion=(math.sin(19*a+r*.0018)*.55+math.sin(37*a-r*.002)*.3+math.sin(71*a+r*.004)*.15)*min(r/120,1)*max(0,1-r/1200)*12
        n=noise_vector(Vector((math.cos(a)*r*.018,math.sin(a)*r*.018,4.4))).z*min(r/30,1)*3.5
        verts.append((220+r*math.cos(a),1650+r*math.sin(a),z+erosion+n-10))
for j in range(radial-1):
    for k in range(angular):faces.append((j*angular+k,j*angular+(k+1)%angular,(j+1)*angular+(k+1)%angular,(j+1)*angular+k))
oldme=mountain.data;me=bpy.data.meshes.new('庭院 | 侵蚀雪山');me.from_pydata(verts,[],faces);me.update();mountain.data=me
rock=photomat('远山岩体','rock_face',.017);me.materials.append(rock)
for p in me.polygons:p.use_smooth=True
n=rock.node_tree.nodes;l=rock.node_tree.links;bs=next(n for n in n if n.type=='BSDF_PRINCIPLED');base=bs.inputs['Base Color'].links[0].from_socket;des=n.new('ShaderNodeHueSaturation');des.inputs['Saturation'].default_value=.25;des.inputs['Value'].default_value=.7;l.new(base,des.inputs['Color']);geo=next(n for n in n if n.type=='NEW_GEOMETRY');sep=n.new('ShaderNodeSeparateXYZ');l.new(geo.outputs['Position'],sep.inputs[0]);noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.018;noise.inputs['Detail'].default_value=5;noise.inputs['Roughness'].default_value=.8;l.new(geo.outputs['Position'],noise.inputs[0]);mask=mathnode(n,'SUBTRACT',sep.outputs['Z'],mathnode(n,'MULTIPLY',noise.outputs[0],78));ramp=n.new('ShaderNodeMapRange');ramp.inputs['From Min'].default_value=135;ramp.inputs['From Max'].default_value=190;l.new(mask,ramp.inputs['Value']);mix=n.new('ShaderNodeMixRGB');l.new(ramp.outputs[0],mix.inputs[0]);l.new(des.outputs[0],mix.inputs[1]);mix.inputs[2].default_value=(.76,.79,.84,1);l.new(mix.outputs[0],bs.inputs['Base Color'])

# The original test HDR was a clear grey dusk. Use the photographic sunset
# panorama selected for this reference, with its real cloud pattern.
world=scenes[0].world;nodes=world.node_tree.nodes;env=next(n for n in nodes if n.type=='TEX_ENVIRONMENT');env.image=bpy.data.images.load(str(ASSETS/'qwantani_sunset_puresky_environment.hdr'),check_existing=True)
mapping=next(n for n in nodes if n.type=='MAPPING');mapping.inputs['Rotation'].default_value[2]=math.radians(105)
next(n for n in nodes if n.type=='BACKGROUND').inputs['Strength'].default_value=.7
fog=next(o for o in garden.objects if o.name.startswith('庭院 | 远景薄雾'));fog.location=(0,1050,200);fog.dimensions=(3600,1700,500)
vol=next(n for n in fog.active_material.node_tree.nodes if n.type=='PRINCIPLED_VOLUME');vol.inputs['Density'].default_value=.00011;vol.inputs['Color'].default_value=(.67,.72,.81,1)
for scene in scenes:
    for ob in scene.objects:
        if ob.type=='LIGHT' and ob.name.startswith(('hero ','weapon ')):
            ob.data.energy={'key':120,'fill':85,'rim':155}.get(ob.name.split()[-1],100)
    scene.view_settings.look='AgX - Medium High Contrast';scene.cycles.samples=80;scene.cycles.use_denoising=True;scene.render.resolution_x=1200;scene.render.resolution_y=1600
sun=next(o for o in garden.objects if o.type=='LIGHT');sun.data.energy=1.8;sun.data.color=(1,.67,.42);sun.data.angle=math.radians(1.8)
camera=next(o for o in garden.objects if o.type=='CAMERA');camera.location=(-26,-40,13);camera.rotation_euler=(Vector((4,20,10))-camera.location).to_track_quat('-Z','Y').to_euler();camera.data.lens=36;camera.data.clip_end=4000
for scene,kind in zip(scenes,['hero','weapon']):
    center=Vector((.38,0,1.15)) if kind=='hero' else Vector((0,0,1.4));scene.camera.location=center+Vector((2.9,-6.6,.55));scene.camera.rotation_euler=(center-scene.camera.location).to_track_quat('-Z','Y').to_euler();scene.camera.data.lens=64 if kind=='hero' else 57;scene.camera.data.clip_end=4000
window=next(iter(bpy.context.window_manager.windows));window.scene=scenes[0]
bpy.ops.file.pack_all()
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
report={'decoded_normal_nodes':normals,'natural_detail_objects':len(detail.objects),'scattered_petals':len(faces),'clear_model_radius_m':2,'hdr':'qwantani_sunset_puresky'}
(OUT/'garden-polish-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps(report))
