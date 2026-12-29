"""Import current Yunqing and chain-sword source geometry into shared garden scenes."""
import bpy,json,numpy as np,math,zlib,base64,textwrap
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender';src=json.loads((OUT/'source/extra-skins/compiled.json').read_text('utf8'))
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
for area in window.screen.areas:
    if area.type=='VIEW_3D':area.spaces.active.shading.type='SOLID'
names={'yunqing':'云庆_神品预览','chain':'链剑_神品预览'};scenes={};colls={};offsets={}
for kind,name in names.items():
    scene=bpy.data.scenes.get(name) or bpy.data.scenes.new(name);scenes[kind]=scene;scene['tnextra_kind']=kind;scene['tnstar_environment']='sakura';scene.world=bpy.data.scenes['妖刀姬_星格预览'].world
    scene.render.engine='CYCLES';scene.cycles.device='GPU';scene.cycles.samples=64;scene.cycles.use_denoising=True;scene.render.use_lock_interface=True;scene.render.fps=30;scene.frame_start=1;scene.frame_end=600;scene.render.resolution_x=1200;scene.render.resolution_y=1600;scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast'
    for cn in ['TN | 樱花庭院','TN | 庭院自然细节']:
        if cn not in scene.collection.children:scene.collection.children.link(bpy.data.collections[cn])
    old=bpy.data.collections.get('TN | 新增皮肤 | '+kind)
    if old:
        for obj in list(old.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.collections.remove(old)
    colls[kind]=bpy.data.collections.new('TN | 新增皮肤 | '+kind);scene.collection.children.link(colls[kind])
    pieces=[p for p in src['models'] if p['kind']==kind and p['family']==('body' if kind=='yunqing' else 'chain_model') and not p['part'].startswith('fx_')]
    points=np.concatenate([np.array(p['vertices']) for p in pieces]);offsets[kind]=np.array([0.,0.,.012-points[:,2].min()]);scene['tnextra_offset']=offsets[kind].tolist()
    data=bpy.data.cameras.new(kind+' camera');camera=bpy.data.objects.new(kind+' camera',data);colls[kind].objects.link(camera);scene.camera=camera;center=Vector((0,0,(points[:,2].max()-points[:,2].min())*.52));camera.location=center+Vector((2.5,-6.8,.5));camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler();camera.data.lens=74 if kind=='yunqing' else 82;camera.data.clip_end=4000
    for source in bpy.data.scenes['妖刀姬_星格预览'].objects:
        if source.type=='LIGHT' and source.name.startswith('hero '):
            lamp=source.copy();lamp.data=source.data.copy();lamp.name=kind+' '+source.name[5:];colls[kind].objects.link(lamp);lamp.location.x-=.38
    scene.use_nodes=True;n=scene.node_tree.nodes;n.clear();rl=n.new('CompositorNodeRLayers');rl.scene=scene;glare=n.new('CompositorNodeGlare');glare.glare_type='FOG_GLOW';glare.threshold=3;glare.size=7;out=n.new('CompositorNodeComposite');scene.node_tree.links.new(rl.outputs['Image'],glare.inputs[0]);scene.node_tree.links.new(glare.outputs[0],out.inputs[0])

images={};mats={}
def texture(nodes,key,color=False):
    cache=(key,color)
    if cache not in images:
        im=bpy.data.images.load(src['textures'][key]['file'],check_existing=False);im.name='ExtraSkin image | '+key+(' color' if color else ' data');im.colorspace_settings.name='sRGB' if color else 'Non-Color';images[cache]=im
    n=nodes.new('ShaderNodeTexImage');n.image=images[cache];return n
def mathn(n,op,a,b=0):
    x=n.new('ShaderNodeMath');x.operation=op
    for s,v in zip(x.inputs,[a,b]):
        if hasattr(v,'node'):n.id_data.links.new(v,s)
        else:s.default_value=v
    return x.outputs[0]
def colorop(nodes,a,b,op='MULTIPLY',factor=1):
    n=nodes.new('ShaderNodeMixRGB');n.blend_type=op;n.inputs[0].default_value=factor
    for s,v in zip(n.inputs[1:],[a,b]):
        if hasattr(v,'node'):nodes.id_data.links.new(v,s)
        else:s.default_value=tuple(v)
    return n.outputs[0]
def channel(nodes,tex,weights):
    sep=nodes.new('ShaderNodeSeparateColor');nodes.id_data.links.new(tex.outputs['Color'],sep.inputs[0]);outs=[sep.outputs[0],sep.outputs[1],sep.outputs[2],tex.outputs['Alpha']];result=0.
    for w,x in zip(weights,outs):
        if w:result=mathn(nodes,'ADD',result,mathn(nodes,'MULTIPLY',x,w))
    return result
def material(key,particle=False):
    cache=(key,particle)
    if cache in mats:return mats[cache]
    d=src['materials'][key];m=bpy.data.materials.get('ExtraSkin | '+d['name']+(' | particle' if particle else '')) or bpy.data.materials.new('ExtraSkin | '+d['name']+(' | particle' if particle else ''));m.use_nodes=True;n=m.node_tree.nodes;n.clear();l=m.node_tree.links;out=n.new('ShaderNodeOutputMaterial');tx=d['textures'];props=d['colors'];fl=d['floats'];effect=particle or d['name'].startswith('fx_');m['tnextra_source_material']=key
    def tex(role,color=False):
        if role not in tx:return None
        t=texture(n,tx[role],color);t.name='ExtraTex::'+role;uv=n.new('ShaderNodeTexCoord');st=props.get(role+'ScaleOffset',d.get('textureST',{}).get(role,[1,1,0,0]));mult=n.new('ShaderNodeVectorMath');mult.operation='MULTIPLY';mult.inputs[1].default_value=(st[0],st[1],1);l.new(uv.outputs['UV'],mult.inputs[0]);add=n.new('ShaderNodeVectorMath');add.operation='ADD';add.inputs[1].default_value=(st[2],st[3],0);l.new(mult.outputs[0],add.inputs[0]);l.new(add.outputs[0],t.inputs[0]);scroll=props.get(role+'ScrollRotate') or props.get(role+'ScrollAnchor')
        if scroll and (scroll[0] or scroll[1]):add['tnstar_uv_scroll']=[scroll[0],scroll[1],st[2],st[3]]
        if fl.get(role+'ForceClamp'):t.extension='EXTEND'
        return t
    mainrole=next((x for x in ['_MainTexture','_MainTex','_BaseMap','_Layer0MainTex'] if x in tx),None);main=tex(mainrole,not effect) if mainrole else None
    color=main.outputs['Color'] if main else (1,1,1,1)
    if effect:
        color=colorop(n,color,props.get('_MainTextureTint',props.get('_TintColor',props.get('_Color',[1,1,1,1]))));color=colorop(n,color,props.get('_GeneralTintColor',[1,1,1,1]));opacity=main.outputs['Alpha'] if main else 1.
        if main:
            weights=props.get(mainrole+'ChannelMask');bw=n.new('ShaderNodeRGBToBW');l.new(main.outputs['Color'],bw.inputs[0]);shape=channel(n,main,weights) if weights and any(weights) else bw.outputs[0];opacity=mathn(n,'MULTIPLY',opacity,shape)
        if '_SecondTexture' in tx and fl.get('_SECOND_LAYER',1):
            second=tex('_SecondTexture');color=colorop(n,color,second.outputs['Color']);opacity=mathn(n,'MULTIPLY',opacity,second.outputs['Alpha'])
        maskrole=next((k for k in ['_MaskTexture','_MaskTex'] if k in tx),None)
        if maskrole and fl.get('_MASK_LAYER',1):
            mask=tex(maskrole);weights=props.get(maskrole+'ChannelMask')
            if weights and any(weights):value=channel(n,mask,weights)
            else:value=mask.outputs['Alpha']
            opacity=mathn(n,'MULTIPLY',opacity,value)
        if particle:
            attr=n.new('ShaderNodeVertexColor');attr.layer_name='FXColor';color=colorop(n,color,attr.outputs['Color']);opacity=mathn(n,'MULTIPLY',opacity,attr.outputs['Alpha'])
        transparent=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');l.new(transparent.outputs[0],mix.inputs[1]);l.new(opacity,mix.inputs[0]) if hasattr(opacity,'node') else setattr(mix.inputs[0],'default_value',opacity)
        if any(s in d['name'].lower() for s in ['distort','refraction']):
            shader=n.new('ShaderNodeBsdfPrincipled');shader.inputs['Transmission Weight'].default_value=1;shader.inputs['IOR'].default_value=1.08;shader.inputs['Roughness'].default_value=.12;shader.inputs['Base Color'].default_value=(.65,.8,.9,1)
        else:
            shader=n.new('ShaderNodeEmission');l.new(color,shader.inputs[0]);shader.inputs[1].default_value=.12
        l.new(shader.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],out.inputs[0])
    else:
        shader=n.new('ShaderNodeBsdfPrincipled');l.new(shader.outputs[0],out.inputs[0]);tint=props.get('_Color',[1,1,1,1]);base=colorop(n,color,tint);l.new(base,shader.inputs['Base Color']);shader.inputs['Roughness'].default_value=.45;shader.inputs['Metallic'].default_value=.15
        if '_SpecGlossMap' in tx:
            spec=tex('_SpecGlossMap');sep=n.new('ShaderNodeSeparateColor');l.new(spec.outputs['Color'],sep.inputs[0]);l.new(sep.outputs[0],shader.inputs['Metallic']);rough=mathn(n,'ADD',.22,mathn(n,'MULTIPLY',mathn(n,'SUBTRACT',1,sep.outputs[1]),.55));l.new(rough,shader.inputs['Roughness'])
        normalrole=next((k for k in ['_BumpMap','_NormalBentMap','_NormalIridMap','_NormalSpecMap'] if k in tx),None)
        if normalrole:
            texnormal=tex(normalrole);sep=n.new('ShaderNodeSeparateColor');l.new(texnormal.outputs['Color'],sep.inputs[0]);x=mathn(n,'SUBTRACT',mathn(n,'MULTIPLY',sep.outputs[0],2),1);y=mathn(n,'SUBTRACT',mathn(n,'MULTIPLY',sep.outputs[1],2),1);z=mathn(n,'ADD',.5,mathn(n,'MULTIPLY',.5,mathn(n,'SQRT',mathn(n,'MAXIMUM',0,mathn(n,'SUBTRACT',1,mathn(n,'ADD',mathn(n,'MULTIPLY',x,x),mathn(n,'MULTIPLY',y,y)))))));combine=n.new('ShaderNodeCombineColor');l.new(sep.outputs[0],combine.inputs[0]);l.new(sep.outputs[1],combine.inputs[1]);l.new(z,combine.inputs[2]);normal=n.new('ShaderNodeNormalMap');normal.inputs[0].default_value=.5;l.new(combine.outputs[0],normal.inputs['Color']);l.new(normal.outputs[0],shader.inputs['Normal'])
        if '_EmissionMap' in tx:
            em=tex('_EmissionMap');tint=props.get('_EmissionColor',[0,0,0,1]);l.new(colorop(n,em.outputs['Color'],tint),shader.inputs['Emission Color']);shader.inputs['Emission Strength'].default_value=.015
        if 'chainsword_bingjian' in d['name']:
            shader.inputs['Transmission Weight'].default_value=.25;shader.inputs['IOR'].default_value=fl.get('_RefractionIndex',1.31);shader.inputs['Coat Weight'].default_value=.5;shader.inputs['Roughness'].default_value=.2
        if 'outline' in d['name']:
            shader.inputs['Alpha'].default_value=0
        if '_Cutoff' in fl and fl.get('_Mode') in (1,2):
            if main:l.new(main.outputs['Alpha'],shader.inputs['Alpha'])
    if hasattr(m,'surface_render_method'):m.surface_render_method='DITHERED'
    mats[cache]=m;return m

def geometry(name,vertices,faces,uvs,materials,kind,face_materials=None):
    me=bpy.data.meshes.new(name);me.from_pydata(vertices,[],[[c[0] for c in f] for f in faces]);me.update()
    for mat in materials:me.materials.append(mat)
    uv=me.uv_layers.new(name='SourceUV');uv.data.foreach_set('uv',np.array([uvs[c[1]] if c[1]>=0 and c[1]<len(uvs) else [0,0] for f in faces for c in f]).ravel())
    for i,p in enumerate(me.polygons):p.use_smooth=True;p.material_index=face_materials[i] if face_materials else 0
    ob=bpy.data.objects.new(name,me);colls[kind].objects.link(ob);return ob
runtime={'graphs':src['graphs'],'clips':src['clips'],'yunqing_controller':src['yunqing_controller'],'offsets':{k:v.tolist() for k,v in offsets.items()},'models':[],'emitters':[]}
for part in src['models']:
    kind=part['kind'];ob=geometry('ExtraSkin | '+part['part'],(np.array(part['vertices'])+offsets[kind]).tolist(),part['faces'],part['uvs'],[material(k) for k in part['materials']],kind,part['face_materials']);ob['tnextra_family']=part['family'];ob['tnextra_part']=part['part'];ob['tnextra_kind']=kind
    if part.get('uv1') and len(part['uv1'])==len(ob.data.vertices):
        uv=ob.data.uv_layers.new(name='SourceUV1');uv.data.foreach_set('uv',np.array([part['uv1'][c[0]][:2] for f in part['faces'] for c in f]).ravel())
    runtime['models'].append({k:v for k,v in part.items() if k not in ['vertices','faces','uvs','uv1','uv2','materials','face_materials']}|{'object':ob.name})
for row in src['emitters']:
    n=row['capacity'];nv=len(row['base_vertices']);faces=[];uvs=[];base_uv=[row['uvs'][c[1]] if c[1]>=0 and c[1]<len(row['uvs']) else [0,0] for f in row['faces'] for c in f]
    for i in range(n):faces.extend([[[c[0]+i*nv,c[1]+i*len(row['uvs']) if c[1]>=0 else -1,-1] for c in f] for f in row['faces']]);uvs.extend(row['uvs'])
    ob=geometry('ExtraParticle | '+row['name'],np.zeros((n*nv,3)).tolist(),faces,uvs,[material(row['material'],True)],row['kind']);ob.data.color_attributes.new(name='FXColor',type='FLOAT_COLOR',domain='POINT');ob['tnextra_family']=row['family'];ob['tnextra_kind']=row['kind'];ob['tnstar_particle']=True
    matrix=np.array(row['matrices']['DEFAULT']);matrix[:3,3]+=offsets[row['kind']]
    runtime['emitters'].append({k:v for k,v in row.items() if k not in ['name','material','faces','uvs']}|{'object':ob.name,'matrices':{'DEFAULT':matrix.tolist()},'base_uvs':base_uv,'base_loop_count':len(base_uv)})
payload='\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(runtime,ensure_ascii=False,separators=(',',':')).encode())).decode(),100));block=bpy.data.texts.get('ExtraSkins.json.zlib.b64') or bpy.data.texts.new('ExtraSkins.json.zlib.b64');block.clear();block.write(payload)
for kind,scene in scenes.items():scene['tnextra_mode']='STATE1' if kind=='yunqing' else 'STATIC';scene['tnextra_title']='云庆 · 狩猎都市·频域契主' if kind=='yunqing' else '链剑 · 寂雪寒'
bpy.ops.file.pack_all()
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'scenes':names,'models':len(runtime['models']),'emitters':len(runtime['emitters']),'images':len(images),'offsets':runtime['offsets']},ensure_ascii=False))
