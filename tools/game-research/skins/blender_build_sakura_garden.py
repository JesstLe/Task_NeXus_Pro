"""Build the reference-inspired, physically scaled garden through Blender MCP."""
import bpy,math,random,json
from pathlib import Path
from mathutils import Vector
from mathutils.noise import noise_vector
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
ASSETS=OUT/'garden-assets'
scenes=[bpy.data.scenes[n] for n in ['妖刀姬_星格预览','阔刀_星格预览']]
old=bpy.data.collections.get('TN | 自由漫游街区')
if old:
    for scene in scenes:
        if old.name in scene.collection.children:scene.collection.children.unlink(old)
oldgarden=bpy.data.collections.get('TN | 樱花庭院')
if oldgarden:
    for obj in list(oldgarden.objects):bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.collections.remove(oldgarden)
garden=bpy.data.collections.new('TN | 樱花庭院')
for scene in scenes:scene.collection.children.link(garden)
rng=random.Random(12063)

def mat(name,color,rough=.5,metal=0):
    name='庭院 | '+name;m=bpy.data.materials.get(name) or bpy.data.materials.new(name);m.use_nodes=True
    n=m.node_tree.nodes.get('Principled BSDF');n.inputs['Base Color'].default_value=(*color,1);n.inputs['Roughness'].default_value=rough;n.inputs['Metallic'].default_value=metal
    return m

manifest=json.loads((ASSETS/'manifest.json').read_text('utf-8'))
def photo_mat(name,asset,scale,rough=.65,tint=None):
    m=mat(name,(.25,.25,.25),rough);n=m.node_tree.nodes;l=m.node_tree.links;bs=n.get('Principled BSDF')
    coord=n.new('ShaderNodeTexCoord');mapping=n.new('ShaderNodeVectorMath');mapping.operation='SCALE';mapping.inputs[3].default_value=scale;l.new(coord.outputs['Object'],mapping.inputs[0])
    record=next(a for a in manifest['assets'] if a['name']==asset)
    for channel in record['maps']:
        tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(ASSETS/channel['file']),check_existing=True);tex.image.colorspace_settings.name='sRGB' if channel['role']=='albedo' else 'Non-Color';tex.projection='BOX';tex.projection_blend=.25;l.new(mapping.outputs[0],tex.inputs['Vector'])
        if channel['role']=='albedo':
            if tint:
                mix=n.new('ShaderNodeMixRGB');mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1;mix.inputs[2].default_value=(*tint,1);l.new(tex.outputs['Color'],mix.inputs[1]);l.new(mix.outputs[0],bs.inputs['Base Color'])
            else:l.new(tex.outputs['Color'],bs.inputs['Base Color'])
        elif channel['role']=='roughness':l.new(tex.outputs['Color'],bs.inputs['Roughness'])
        elif channel['role']=='normal':
            normal=n.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.55;l.new(tex.outputs['Color'],normal.inputs['Color']);l.new(normal.outputs[0],bs.inputs['Normal'])
    return m

stone=photo_mat('石板','cobblestone_floor_08',.45)
bark=photo_mat('樱树树皮','bark_willow',1.6)
roof=photo_mat('灰瓦','grey_roof_tiles',.7,tint=(.65,.68,.65))
rock=photo_mat('山岩','rock_face',.045)
wood=mat('朱漆木材',(.38,.025,.012),.42)
wn=wood.node_tree.nodes;wl=wood.node_tree.links;tex=wn.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=24;tex.inputs['Detail'].default_value=3;bump=wn.new('ShaderNodeBump');bump.inputs['Distance'].default_value=.018;bump.inputs['Strength'].default_value=.2;wl.new(tex.outputs['Fac'],bump.inputs['Height']);wl.new(bump.outputs[0],wn.get('Principled BSDF').inputs['Normal'])
ivory=mat('暖白灰泥',(.68,.58,.43),.85);black=mat('深色檐木',(.022,.017,.012),.7);gold=mat('旧铜饰件',(.25,.135,.037),.35,.78)
soil=mat('林地',(.055,.043,.033),.95)
petals=[]
for i,c in enumerate([(.72,.32,.39),(.86,.49,.55),(.96,.69,.72),(.8,.4,.48),(.9,.77,.75)]):
    m=mat('樱花瓣'+str(i),c,.6);p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Subsurface Weight'].default_value=.12;p.inputs['Subsurface Radius'].default_value=(.02,.012,.01);p.inputs['Sheen Weight'].default_value=.2;petals.append(m)

def mesh_obj(name,verts,faces,material,loc=(0,0,0),smooth=False):
    me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.materials.append(material);me.update();obj=bpy.data.objects.new('庭院 | '+name,me);garden.objects.link(obj);obj.location=loc
    if smooth:
        for p in me.polygons:p.use_smooth=True
    return obj

def box(name,loc,dims,material,bevel=0):
    x,y,z=[d/2 for d in dims];v=[(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)];f=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    ob=mesh_obj(name,v,f,material,loc)
    if bevel:
        mod=ob.modifiers.new('边缘磨损','BEVEL');mod.width=bevel;mod.segments=3
    return ob

def tube_geometry(verts,faces,start,end,r0,r1,sides=9):
    start,end=Vector(start),Vector(end);direction=(end-start).normalized();a=direction.cross(Vector((0,0,1)))
    if a.length<.1:a=direction.cross(Vector((0,1,0)))
    a.normalize();b=direction.cross(a);offset=len(verts)
    for center,r in [(start,r0),(end,r1)]:
        for j in range(sides):verts.append(tuple(center+r*(a*math.cos(j*math.tau/sides)+b*math.sin(j*math.tau/sides))))
    for j in range(sides):faces.append((offset+j,offset+(j+1)%sides,offset+sides+(j+1)%sides,offset+sides+j))
    faces.append(tuple(offset+sides+j for j in range(sides)))

def beam(name,start,end,r,material):
    v=[];f=[];tube_geometry(v,f,start,end,r,r,10);return mesh_obj(name,v,f,material,smooth=True)

# Flat central walking surface: its exact top is z=0, no pedestal or raised seam.
box('平整人物地面',(0,0,-.15),(10,10,.3),stone,.025)
box('庭院步道',(0,6,-.16),(8,35,.3),stone,.025)
box('外庭横道',(0,13,-.16),(35,5,.3),stone,.03)
box('林地地形',(0,45,-.5),(220,220,.7),soil)
for y in range(-9,28,3):
    for x in (-4.4,4.4):
        box('步道侧石',(x,y,-.04),(.4,2.9,.22),stone,.05)

# Five-storey wooden pagoda; curved roof meshes with ridges, eaves and brackets.
px,py=12.,17.
box('楼阁台基',(px,py,.48),(12,12,.96),stone,.12)
for i in range(6):box('楼阁台阶',(px,py-7.4+i*.38,.075*(i+1)),(5.7,1,.15*(i+1)),stone,.025)
def pagoda_roof(level,half,basez):
    rings=21;sides=96;verts=[]
    for j in range(rings):
        t=j/(rings-1);rad=.3+(half-.3)*t
        z=basez+2.1*(1-t)**1.65+.42*t**8
        for k in range(sides):
            ang=math.tau*k/sides;dx,dy=math.cos(ang),math.sin(ang);norm=max(abs(dx),abs(dy));x=rad*dx/norm;y=rad*dy/norm
            corner=(min(abs(dx),abs(dy))/max(abs(dx),abs(dy)))**6
            verts.append((px+x,py+y,z+.30*corner*t**4))
    faces=[(j*sides+k,j*sides+(k+1)%sides,(j+1)*sides+(k+1)%sides,(j+1)*sides+k) for j in range(rings-1) for k in range(sides)]
    roofob=mesh_obj('曲面瓦顶'+str(level),verts,faces,roof,smooth=True)
    sol=roofob.modifiers.new('瓦顶厚度','SOLIDIFY');sol.thickness=.10
    for sign in (-1,1):
        for axis in (0,1):
            for k in range(-int(half*2.1),int(half*2.1)+1):
                delta=k*.43
                if axis==0:start=(px+delta,py+sign*(half-.7),basez+.08);end=(px+delta,py+sign*(half+.06),basez+.34)
                else:start=(px+sign*(half-.7),py+delta,basez+.08);end=(px+sign*(half+.06),py+delta,basez+.34)
                beam('檐椽',start,end,.055,black)
    # Four diagonal hip ridges follow the curve and silhouette.
    for sx,sy in [(-1,-1),(-1,1),(1,-1),(1,1)]:
        points=[]
        for j in range(rings):
            t=j/(rings-1);rad=.3+(half-.3)*t;points.append((px+sx*rad,py+sy*rad,basez+2.1*(1-t)**1.65+.42*t**8+.30*t**4+.07))
        for a,b in zip(points,points[1:]):beam('屋脊',a,b,.10,roof)
for level in range(5):
    z=.96+level*4.;w=8.-level*.9;half=w/2
    box('楼层墙体',(px,py,z+1.65),(w,w,3.2),ivory,.04)
    box('楼层地板',(px,py,z+.1),(w+1.5,w+1.5,.25),black,.03)
    for x in [-half,-half/2,0,half/2,half]:
        for sign in (-1,1):box('朱漆立柱',(px+x,py+sign*(half+.05),z+1.7),(.21,.21,3.4),wood,.025)
    for y in [-half,-half/2,0,half/2,half]:
        for sign in (-1,1):box('朱漆侧柱',(px+sign*(half+.05),py+y,z+1.7),(.21,.21,3.4),wood,.025)
    for sign in (-1,1):
        for h in (.8,1.05,2.7,3.2):
            box('横梁',(px,py+sign*(half+.12),z+h),(w+.5,.2,.17),wood,.018)
            box('侧横梁',(px+sign*(half+.12),py,z+h),(.2,w+.5,.17),wood,.018)
        box('纸窗',(px,py+sign*(half+.15),z+1.86),(w*.55,.03,1.3),black)
        for k in range(-6,7):box('窗格',(px+k*w*.04,py+sign*(half+.18),z+1.86),(.035,.04,1.25),wood)
        for axis in (0,1):
            for k in range(-5,6):
                along=k*(w+1.2)/10
                loc=(px+along,py+sign*(half+.65),z+.65) if axis==0 else (px+sign*(half+.65),py+along,z+.65)
                box('回廊栏杆柱',loc,(.10,.10,1.1),wood,.015)
            for rh in (.4,1.12):
                loc=(px,py+sign*(half+.65),z+rh) if axis==0 else (px+sign*(half+.65),py,z+rh)
                dims=(w+1.5,.12,.13) if axis==0 else (.12,w+1.5,.13)
                box('回廊扶手',loc,dims,wood,.02)
    pagoda_roof(level,half+1.6,z+3.2)
beam('刹柱',(px,py,22),(px,py,27),.12,gold)
for j in range(8):
    z=23+j*.37;r=.5*(1-j*.08);verts=[];faces=[]
    for i in range(48):
        a=math.tau*i/48;verts.append((px+r*math.cos(a),py+r*math.sin(a),z))
    curve=bpy.data.curves.new('刹轮','CURVE');curve.dimensions='3D';curve.bevel_depth=.045;curve.bevel_resolution=2;s=curve.splines.new('POLY');s.points.add(47)
    for p,v in zip(s.points,verts):p.co=(*v,1)
    s.use_cyclic_u=True;ob=bpy.data.objects.new('庭院 | 刹轮',curve);garden.objects.link(ob);curve.materials.append(gold)

# Detailed individual blossoms on branching trees, shared across instances.
def make_tree(seed):
    rand=random.Random(seed);verts=[];faces=[];tips=[]
    def branch(start,direction,length,radius,depth):
        end=start+direction*length
        bend=Vector((rand.uniform(-.14,.14),rand.uniform(-.14,.14),rand.uniform(-.05,.05)))*length
        previous=start
        for segment in range(1,5):
            t=segment/4;point=start+direction*length*t+bend*math.sin(t*math.pi)
            tube_geometry(verts,faces,previous,point,radius*(1-.37*(segment-1)/4),radius*(1-.37*t),9 if depth else 6);previous=point
        if depth==0:tips.append((end,direction));return
        for j in range(3 if depth>1 else 2):
            angle=rand.uniform(0,math.tau);axis=Vector((math.cos(angle),math.sin(angle),rand.uniform(-.15,.65)))
            child=(direction*(1.1 if j==0 else .38)+axis*(.38 if j==0 else .82)).normalized();branch(end,child,length*rand.uniform(.52,.73),radius*.55,depth-1)
    branch(Vector((0,0,0)),Vector((.08,-.02,1)).normalized(),1.7,.24,5)
    trunk=mesh_obj('樱树干'+str(seed),verts,faces,bark,smooth=True)
    pv=[];pf=[];mi=[]
    for tip,direction in tips:
        for j in range(70):
            center=tip+Vector((rand.gauss(0,.17),rand.gauss(0,.17),rand.gauss(0,.14)))
            normal=Vector((rand.uniform(-1,1),rand.uniform(-1,1),rand.uniform(-.3,1))).normalized()
            u=normal.cross(Vector((0,0,1)))
            if u.length<.1:u=Vector((1,0,0))
            u.normalize();v=normal.cross(u);size=rand.uniform(.022,.038)
            for petal in range(5):
                a=petal*math.tau/5;d=u*math.cos(a)+v*math.sin(a);side=normal.cross(d);base=len(pv)
                pv.extend([tuple(center),tuple(center+d*size*.6+side*size*.45),tuple(center+d*size+side*size*.28+normal*size*.12),tuple(center+d*size*.96-side*size*.28+normal*size*.12),tuple(center+d*size*.6-side*size*.45)])
                pf.append(tuple(base+k for k in range(5)));mi.append(rand.choices(range(5),[1,2,5,1,3])[0])
    blossoms=mesh_obj('樱花簇'+str(seed),pv,pf,petals[0],smooth=True)
    for m in petals[1:]:blossoms.data.materials.append(m)
    for polygon,index in zip(blossoms.data.polygons,mi):polygon.material_index=index
    return trunk,blossoms
variants=[make_tree(101+i) for i in range(4)]
placements=[(-7,-1),(-8,7),(-7,17),(-12,23),(7,-1),(7,7),(22,7),(23,24),(-17,10),(-18,32),(1,27),(-6,35)]
placements += [(x+rng.uniform(-1.5,1.5),y+rng.uniform(-1.5,1.5)) for x in range(-65,66,6) for y in range(33,100,7)]
for i,(x,y) in enumerate(placements):
    s=rng.uniform(.85,1.25);angle=rng.uniform(-math.pi,math.pi)
    for template in variants[i%len(variants)]:
        obj=bpy.data.objects.new('庭院 | 樱树',template.data);garden.objects.link(obj);obj.location=(x,y,-.03 if y<30 else -.1);obj.scale=(s,s,s);obj.rotation_euler.z=angle
for pair in variants:
    for obj in pair:bpy.data.objects.remove(obj,do_unlink=True)

# Lanterns and a restrained boundary keep the central model footprint open.
lampmat=mat('灯笼纸',(.9,.52,.18),.65);p=lampmat.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Color'].default_value=(1,.25,.05,1);p.inputs['Emission Strength'].default_value=2
for x in (-5.1,5.1):
    for y in (-6,3,12,23):
        box('灯笼底座',(x,y,.15),(.6,.6,.3),stone,.06)
        box('灯笼立杆',(x,y,.75),(.16,.16,1.2),black,.02)
        box('灯笼光面',(x,y,1.45),(.43,.43,.55),lampmat,.03)
        box('灯笼顶',(x,y,1.78),(.65,.65,.12),black,.04)
        for sx,sy in [(-1,-1),(-1,1),(1,-1),(1,1)]:box('灯笼框',(x+sx*.23,y+sy*.23,1.45),(.04,.04,.65),black)

# Distant volcanic mountain: ridged rock, a natural snow line and a shallow crater.
verts=[];faces=[];radial,angular=100,256
for j in range(radial):
    rad=3+j/(radial-1)*650
    for k in range(angular):
        a=k*math.tau/angular;ripple=(math.sin(a*19+.6)+.4*math.sin(a*43+rad*.01)+.2*math.sin(a*73))*min(rad/70,1)
        z=340*max(0,1-rad/530)**1.7+ripple*8*(rad/530)**.4
        z+=noise_vector(Vector((rad*math.cos(a)*.018,rad*math.sin(a)*.018,3.1))).z*3.0
        verts.append((120+rad*math.cos(a),840+rad*math.sin(a),z-20))
for j in range(radial-1):
    for k in range(angular):faces.append((j*angular+k,j*angular+(k+1)%angular,(j+1)*angular+(k+1)%angular,(j+1)*angular+k))
mountain=mesh_obj('远山',verts,faces,rock,smooth=True)
mn=rock.node_tree.nodes;ml=rock.node_tree.links;bs=mn.get('Principled BSDF');original_color=bs.inputs['Base Color'].links[0].from_socket
geo=mn.new('ShaderNodeNewGeometry');sep=mn.new('ShaderNodeSeparateXYZ');ml.new(geo.outputs['Position'],sep.inputs[0]);noise=mn.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.055;noise.inputs['Detail'].default_value=5;ml.new(geo.outputs['Position'],noise.inputs[0]);mul=mn.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=65;ml.new(noise.outputs['Fac'],mul.inputs[0]);sub=mn.new('ShaderNodeMath');sub.operation='SUBTRACT';ml.new(sep.outputs['Z'],sub.inputs[0]);ml.new(mul.outputs[0],sub.inputs[1]);rngnode=mn.new('ShaderNodeMapRange');rngnode.inputs['From Min'].default_value=165;rngnode.inputs['From Max'].default_value=205;ml.new(sub.outputs[0],rngnode.inputs['Value']);mix=mn.new('ShaderNodeMixRGB');mix.inputs[2].default_value=(.83,.85,.91,1);ml.new(rngnode.outputs[0],mix.inputs[0]);ml.new(original_color,mix.inputs[1]);ml.new(mix.outputs[0],bs.inputs['Base Color'])

# A photographic 4k dusk environment supplies natural cloud detail and colour.
world=bpy.data.worlds.new('庭院 | 写实晚霞');world.use_nodes=True;nodes=world.node_tree.nodes;nodes.clear();links=world.node_tree.links
environment=nodes.new('ShaderNodeTexEnvironment');envpath=next(m['file'] for a in manifest['assets'] if a['name']=='qwantani_dusk_2_puresky' for m in a['maps']);environment.image=bpy.data.images.load(str(ASSETS/envpath),check_existing=True)
coords=nodes.new('ShaderNodeTexCoord');mapping=nodes.new('ShaderNodeMapping');mapping.inputs['Rotation'].default_value[2]=math.radians(135);links.new(coords.outputs['Normal'],mapping.inputs[0]);links.new(mapping.outputs[0],environment.inputs[0]);bg=nodes.new('ShaderNodeBackground');bg.inputs['Strength'].default_value=.55;output=nodes.new('ShaderNodeOutputWorld');links.new(environment.outputs[0],bg.inputs[0]);links.new(bg.outputs[0],output.inputs['Surface'])
sun_data=bpy.data.lights.new('庭院夕照','SUN');sun_data.energy=1.4;sun_data.angle=math.radians(3);sun_data.color=(1,.55,.34);sun=bpy.data.objects.new('庭院 | 夕照',sun_data);garden.objects.link(sun);sun.rotation_euler=(math.radians(74),math.radians(-14),math.radians(-50))
# Depth haze in the distant region, away from the close-up character.
fogmat=bpy.data.materials.new('庭院 | 远山薄雾');fogmat.use_nodes=True;fn=fogmat.node_tree.nodes;fn.clear();volume=fn.new('ShaderNodeVolumePrincipled');volume.inputs['Color'].default_value=(.66,.54,.6,1);volume.inputs['Density'].default_value=.0008;volume.inputs['Anisotropy'].default_value=.25;out=fn.new('ShaderNodeOutputMaterial');fogmat.node_tree.links.new(volume.outputs[0],out.inputs['Volume']);box('远景薄雾',(0,560,100),(1800,900,220),fogmat)
overview_data=bpy.data.cameras.new('庭院全景相机');overview=bpy.data.objects.new('庭院全景相机',overview_data);garden.objects.link(overview);overview.location=(-22,-28,11);overview.rotation_euler=(Vector((6,30,13))-overview.location).to_track_quat('-Z','Y').to_euler();overview.data.lens=28;overview.data.clip_end=3000
foot_report={}
window=next(iter(bpy.context.window_manager.windows))
for scene,kind in zip(scenes,['hero','weapon']):
    window.scene=scene;scene.world=world;scene['tnstar_environment']='sakura';scene.render.fps=30;scene.frame_start=1;scene.frame_end=600
    scene.cycles.samples=64;scene.cycles.use_denoising=True
    for obj in scene.objects:
        if obj.name.endswith(' ground'):obj.hide_render=True;obj.hide_viewport=True
    original=[o for o in scene.objects if o.type=='MESH' and o.name.startswith(('hero | ','hair | ') if kind=='hero' else ('weapon | ',))]
    window.view_layer.update();points=[o.matrix_world@v.co for o in original if not o.hide_render for v in o.data.vertices];low=min(p.z for p in points);delta=.012-low
    for obj in original:obj.location.z+=delta
    window.view_layer.update();feet=min((o.matrix_world@v.co).z for o in original if not o.hide_render for v in o.data.vertices);assert abs(feet-.012)<.0001
    foot_report[kind]={'foot_z':feet,'floor_z':0.,'clearance_m':feet,'offset_added':delta}
    center=Vector(((min(p.x for p in points)+max(p.x for p in points))/2,(min(p.y for p in points)+max(p.y for p in points))/2,(min(p.z for p in points)+max(p.z for p in points))/2+delta))
    scene.camera.location=center+Vector((2.4,-8.5,1.0));scene.camera.rotation_euler=(center-scene.camera.location).to_track_quat('-Z','Y').to_euler();scene.camera.data.type='PERSP';scene.camera.data.lens=65 if kind=='hero' else 53;scene.camera.data.clip_end=3000
    for area in window.screen.areas:
        if area.type=='VIEW_3D':area.spaces.active.clip_end=3000
window.scene=scenes[0]
bpy.ops.file.pack_all()
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星动态参数预览.blend'),compress=True)
(OUT/'garden-build-audit.json').write_text(json.dumps({'objects':len(garden.objects),'foot_alignment':foot_report,'materials':'Photographic CC0 PBR textures and 4k HDR environment','reference_style':'pagoda, cherry blossoms, distant snowy volcano, dusk'},ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({'objects':len(garden.objects),'foot_alignment':foot_report},ensure_ascii=False))
