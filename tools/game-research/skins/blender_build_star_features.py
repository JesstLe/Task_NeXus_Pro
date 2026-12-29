"""Import the source-backed missing feature set into the current Blender project."""
import bpy,json,math,base64,zlib,textwrap,shutil,sys,importlib
import numpy as np
from pathlib import Path
from mathutils import Vector,Matrix
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
SOURCE=OUT/'source/features';src=json.loads((SOURCE/'compiled-features.json').read_text('utf-8'))
import tn_star_viewer as ui
parameters=ui.parameters();scenes={'hero':bpy.data.scenes[ui.SCENES['hero']],'weapon':bpy.data.scenes[ui.SCENES['weapon']]}
offsets={'hero':np.array(bpy.data.objects['hero | body02'].location),'weapon':np.array(bpy.data.objects['weapon | wp_blade_saiboss'].location)+np.array([0,0,.7051])}
for kind,scene in scenes.items():
    old=bpy.data.collections.get('TN | 动态星格 | '+kind)
    if old:
        for obj in list(old.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.collections.remove(old)
collections={}
for kind,scene in scenes.items():
    coll=bpy.data.collections.new('TN | 动态星格 | '+kind);scene.collection.children.link(coll);collections[kind]=coll

image_cache={};material_cache={};runtime={'version':1,'hair_configs':src['hair_configs'],'hair_targets':[],'hair_accessories':[],'emitters':[]}

def image(key,color=False):
    cache=(key,color)
    if cache not in image_cache:
        record=src['textures'][key];name='StarFX image | '+key+(' | sRGB' if color else ' | data')
        im=bpy.data.images.get(name) or bpy.data.images.load(record['file'],check_existing=False);im.name=name;im.colorspace_settings.name='sRGB' if color else 'Non-Color';image_cache[cache]=im
    return image_cache[cache]

def node_value(nodes,name,value):
    node=nodes.new('ShaderNodeRGB' if isinstance(value,(list,tuple)) else 'ShaderNodeValue');node.name=name;node.label=name
    node.outputs[0].default_value=tuple(list(value[:3])+[1.]) if isinstance(value,(list,tuple)) else float(value)
    return node.outputs[0]

def math_node(nodes,op,a,b=0):
    n=nodes.new('ShaderNodeMath');n.operation=op
    for slot,v in zip(n.inputs,[a,b]):
        if hasattr(v,'node'):nodes.id_data.links.new(v,slot)
        else:slot.default_value=v
    return n.outputs[0]

def multiply(nodes,a,b):
    n=nodes.new('ShaderNodeMixRGB');n.blend_type='MULTIPLY';n.inputs[0].default_value=1
    for slot,val in zip([n.inputs[1],n.inputs[2]],[a,b]):
        if hasattr(val,'node'):nodes.id_data.links.new(val,slot)
        else:slot.default_value=tuple(val)
    return n.outputs[0]

def mix(nodes,weight,a,b):
    n=nodes.new('ShaderNodeMixRGB');links=nodes.id_data.links
    for socket,value in zip(n.inputs,[weight,a,b]):
        if hasattr(value,'node'):links.new(value,socket)
        elif isinstance(value,(tuple,list)):socket.default_value=value
        else:socket.default_value=value
    return n.outputs[0]

def make_material(key,rulekind=None,application=None,particle=False,hair_custom=False):
    cache=(key,rulekind,application,particle,hair_custom)
    if cache in material_cache:return material_cache[cache]
    source=src['materials'][key];name='StarFX | '+source['name']+' | '+str(rulekind)+'-'+str(application)+(' | particles' if particle else '')
    material=bpy.data.materials.get(name) or bpy.data.materials.new(name);material.use_nodes=True;nodes=material.node_tree.nodes;nodes.clear();links=material.node_tree.links
    material['tnstar_source_material']=key
    output=nodes.new('ShaderNodeOutputMaterial');props=source['colors'];floats=source['floats'];textures=source['textures'];lookup={};rulecache={}
    group=None
    if rulekind is not None and application is not None:
        rules=parameters['rules'][rulekind];group=rules['shaderApplyGroups'][application]
        material['rule_kind']=rulekind;material['source_apply_group']=group['materialGroupName'];material['source_rule_group_index']=group['propertyConfigs'][0]['logicRuleIndex']['x']
        for p in group['propertyConfigs']:
            gi,ri=p['logicRuleIndex']['x'],p['logicRuleIndex']['y'];r=rules['ruleGroups'][gi]['ruleDatas'][ri];lookup[r['ruleName']]=(gi,ri,p)
    def rule(name,default):
        if name not in lookup:return node_value(nodes,'Source::'+name,default)
        gi,ri,p=lookup[name];cache=(gi,ri)
        if cache not in rulecache:
            socket=node_value(nodes,'Star::'+str(gi)+'_'+str(ri),default);n=socket.node;n.label=name;n['tnstar_rule_kind']=rulekind;n['tnstar_rule_group']=gi;n['tnstar_rule_index']=ri;n['tnstar_source_property']=p['propertyName'];n['tnstar_source_array']=p['arrayIndex'];rulecache[cache]=socket
        return rulecache[cache]
    def prop_rule(property_name,target,default):
        if group:
            for p in group['propertyConfigs']:
                if p['propertyName']==property_name and p['propertyTarget']==target:
                    gi,ri=p['logicRuleIndex']['x'],p['logicRuleIndex']['y'];return rule(parameters['rules'][rulekind]['ruleGroups'][gi]['ruleDatas'][ri]['ruleName'],default)
        return node_value(nodes,'Source::'+property_name+str(target),default)
    def array_rule(index,target,default):
        if group:
            for p in group['propertyConfigs']:
                if p['propertyName']=='_MutatableProp' and p['propertyTarget']==target and p['arrayIndex']==index:
                    gi,ri=p['logicRuleIndex']['x'],p['logicRuleIndex']['y'];return rule(parameters['rules'][rulekind]['ruleGroups'][gi]['ruleDatas'][ri]['ruleName'],default)
        return node_value(nodes,'SourceLayer::'+str(index)+'::'+str(target),default)
    def tex(role,color=False):
        if role not in textures:return None
        node=nodes.new('ShaderNodeTexImage');node.name='SourceTex::'+role;node.image=image(textures[role],color);node.interpolation='Linear'
        uv=nodes.new('ShaderNodeTexCoord');st=props.get(role+'ScaleOffset',source.get('textureST',{}).get(role,[1,1,0,0]));mul=nodes.new('ShaderNodeVectorMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=(st[0],st[1],1);links.new(uv.outputs['UV'],mul.inputs[0]);add=nodes.new('ShaderNodeVectorMath');add.operation='ADD';add.inputs[1].default_value=(st[2],st[3],0);links.new(mul.outputs[0],add.inputs[0]);links.new(add.outputs[0],node.inputs['Vector'])
        scroll=props.get(role+'ScrollRotate') or props.get(role+'ScrollAnchor')
        if scroll and (scroll[0] or scroll[1]):add['tnstar_uv_scroll']=[scroll[0],scroll[1],st[2],st[3]]
        return node
    is_effect=particle or source['name'].startswith('fx_') or (group and group['materialGroupName'] in ['基层特效','上层特效','头发特效','特效'])
    if is_effect:
        emission=nodes.new('ShaderNodeEmission');transparent=nodes.new('ShaderNodeBsdfTransparent');blend=nodes.new('ShaderNodeMixShader');links.new(transparent.outputs[0],blend.inputs[1]);links.new(emission.outputs[0],blend.inputs[2]);links.new(blend.outputs[0],output.inputs['Surface'])
        main_role=next((r for r in ['_Layer0MainTex','_MainTexture','_MainTex','_EffectLightMap','_EmissionMap'] if r in textures),None)
        main=tex(main_role) if main_role else None
        tint=prop_rule('_MainTextureTint',7,props.get('_MainTextureTint',props.get('_TintColor',[1,1,1,1])))
        main_alpha=prop_rule('_MainTextureTint',3,props.get('_MainTextureTint',[1,1,1,1])[3])
        rgb=multiply(nodes,main.outputs['Color'],tint) if main else tint
        opacity=main.outputs['Alpha'] if main else node_value(nodes,'SourceOpacity',1)
        if '_SecondTexture' in textures:
            second=tex('_SecondTexture');tint2=prop_rule('_SecondTextureTintColor',7,props.get('_SecondTextureTintColor',[1,1,1,1]));rgb2=multiply(nodes,second.outputs['Color'],tint2)
            add=nodes.new('ShaderNodeMixRGB');add.blend_type='ADD';add.inputs[0].default_value=.5;links.new(rgb,add.inputs[1]);links.new(rgb2,add.inputs[2]);rgb=add.outputs[0]
        rgb=multiply(nodes,rgb,props.get('_GeneralTintColor',[1,1,1,1]))
        # Source additive shaders make black texels invisible; reproduce that with
        # transparent/emission blending, while retaining real texture alpha.
        if main:
            bw=nodes.new('ShaderNodeRGBToBW');links.new(main.outputs['Color'],bw.inputs[0]);opacity=math_node(nodes,'MULTIPLY',opacity,bw.outputs[0])
        opacity=math_node(nodes,'MULTIPLY',opacity,main_alpha)
        if '_Layer0MainTex' in textures:
            layer_colors=[];layer_alphas=[]
            for layer in range(2):
                parts=[];alphas=[]
                distort=tex('_Layer'+str(layer)+'DistortTex')
                distortion=props.get('_Layer'+str(layer)+'DistortParam',[0,0,0,0])
                if distort:
                    mapping_node=distort.inputs['Vector'].links[0].from_node
                    off=list(mapping_node.inputs[1].default_value);mapping_node['tnstar_uv_scroll']=[distortion[0],distortion[1],off[0],off[1]]
                    subtract=nodes.new('ShaderNodeVectorMath');subtract.operation='SUBTRACT';subtract.inputs[1].default_value=(.5,.5,.5);links.new(distort.outputs['Color'],subtract.inputs[0]);scale=nodes.new('ShaderNodeVectorMath');scale.operation='MULTIPLY';scale.inputs[1].default_value=(distortion[2],distortion[3],0);links.new(subtract.outputs[0],scale.inputs[0])
                for sub,label in enumerate(['Main','Second']):
                    role='_Layer'+str(layer)+label+'Tex'
                    texture=tex(role)
                    if not texture:continue
                    if distort:
                        previous=texture.inputs['Vector'].links[0].from_socket;addvec=nodes.new('ShaderNodeVectorMath');addvec.operation='ADD';links.new(previous,addvec.inputs[0]);links.new(scale.outputs[0],addvec.inputs[1]);links.new(addvec.outputs[0],texture.inputs['Vector'])
                    basecolor=props.get('_Layer'+str(layer)+label+'Color',[1,1,1,1]);tint=array_rule(layer*2+sub,7,basecolor);alpha=array_rule(layer*2+sub,3,basecolor[3])
                    falloff=props.get('_Layer'+str(layer)+label+'Falloff',[1,1,0,0]);bw=nodes.new('ShaderNodeRGBToBW');links.new(texture.outputs['Color'],bw.inputs[0]);a=math_node(nodes,'POWER',bw.outputs[0],max(.01,falloff[1]));a=math_node(nodes,'MULTIPLY',a,alpha);a=math_node(nodes,'MULTIPLY',a,texture.outputs['Alpha']);alphas.append(a)
                    parts.append(multiply(nodes,texture.outputs['Color'],tint))
                if parts:
                    # Source primary/secondary layers are modulated together;
                    # black texture regions must remain transparent.
                    combined=parts[0];alpha=alphas[0]
                    if len(parts)>1:combined=multiply(nodes,combined,parts[1]);alpha=math_node(nodes,'MULTIPLY',alpha,alphas[1])
                    layer_colors.append(combined);layer_alphas.append(alpha)
            if layer_colors:
                rgb=layer_colors[0];opacity=layer_alphas[0]
                if len(layer_colors)>1:
                    add=nodes.new('ShaderNodeMixRGB');add.blend_type='ADD';add.inputs[0].default_value=1;links.new(rgb,add.inputs[1]);links.new(layer_colors[1],add.inputs[2]);rgb=add.outputs[0];opacity=math_node(nodes,'MAXIMUM',opacity,layer_alphas[1])
        if particle:
            colorattr=nodes.new('ShaderNodeVertexColor');colorattr.layer_name='FXColor';rgb=multiply(nodes,rgb,colorattr.outputs['Color']);opacity=math_node(nodes,'MULTIPLY',opacity,colorattr.outputs['Alpha'])
        maskrole=next((r for r in ['_MaskTexture','_MaskTex'] if r in textures),None)
        if maskrole:
            mask=tex(maskrole);selector=props.get(maskrole+'ChannelMask')
            if selector and any(selector):
                sep=nodes.new('ShaderNodeSeparateColor');links.new(mask.outputs['Color'],sep.inputs[0]);channels=[sep.outputs[0],sep.outputs[1],sep.outputs[2],mask.outputs['Alpha']];selected=node_value(nodes,'Mask channel sum',0.)
                for weight,channel in zip(selector,channels):
                    if weight:selected=math_node(nodes,'ADD',selected,math_node(nodes,'MULTIPLY',channel,weight))
            else:
                bw=nodes.new('ShaderNodeRGBToBW');links.new(mask.outputs['Color'],bw.inputs[0]);selected=bw.outputs[0]
            opacity=math_node(nodes,'MULTIPLY',opacity,selected)
        links.new(rgb,emission.inputs['Color']);emission.inputs['Strength'].default_value=.08 if '_Layer0MainTex' in textures else .18
        links.new(opacity,blend.inputs[0]);material['preview_emission_scale']=emission.inputs['Strength'].default_value
    else:
        shader=nodes.new('ShaderNodeBsdfPrincipled');links.new(shader.outputs[0],output.inputs['Surface']);shader.inputs['Roughness'].default_value=.42;shader.inputs['Metallic'].default_value=.25
        diffuse=tex('_MainTex',True);base=diffuse.outputs['Color'] if diffuse else node_value(nodes,'Source Base',props.get('_Color',[.4,.4,.4,1]))
        if group and '_MutateMaskTex' in textures:
            mask=tex('_MutateMaskTex');sep=nodes.new('ShaderNodeSeparateColor');links.new(mask.outputs['Color'],sep.inputs['Color']);indexed=group['materialGroupName']=='内构';channels=8 if indexed else 4
            identifier=math_node(nodes,'ROUND',math_node(nodes,'MULTIPLY',sep.outputs['Red'],8)) if indexed else None
            outputs={k:node_value(nodes,'Initial '+k,d) for k,d in [('Color',[.3,.3,.3,1]),('Roughness',.4),('Metallic',.25),('Alpha',1.),('Coat Weight',.2),('Coat Roughness',.2)]}
            source_names={'Color':'颜色','Roughness':'粗糙度','Metallic':'金属度','Alpha':'透明度','Coat Weight':'涂层强度','Coat Roughness':'涂层粗糙度'}
            for i in range(channels):
                region=str(i) if indexed else 'RGBA'[i]
                if indexed:weight=math_node(nodes,'COMPARE',identifier,i);weight.node.inputs[2].default_value=.1
                else:weight=mask.outputs['Alpha'] if i==3 else sep.outputs[i]
                for label,old in list(outputs.items()):
                    name='区域'+region+'_'+source_names[label]+region
                    if name in lookup:outputs[label]=mix(nodes,weight,old,rule(name,[1,1,1,1] if label=='Color' else 1.))
            base=multiply(nodes,base,outputs.pop('Color'))
            for label,value in outputs.items():links.new(value,shader.inputs[label])
        elif hair_custom:
            color=node_value(nodes,'HairConfig::0::Color',[1,1,1,1]);base=multiply(nodes,base,color)
            for label,default in [('Roughness',.4),('Metallic',.1)]:links.new(node_value(nodes,'HairConfig::0::'+label,default),shader.inputs[label])
        links.new(base,shader.inputs['Base Color'])
        normal=tex('_BumpMap')
        if normal:
            n=nodes.new('ShaderNodeNormalMap');n.inputs['Strength'].default_value=.45;links.new(normal.outputs['Color'],n.inputs['Color']);links.new(n.outputs[0],shader.inputs['Normal'])
        emissive=tex('_EmissionLightTex')
        if emissive and '特效变色_主动发光第一层' in lookup:
            tint=rule('特效变色_主动发光第一层',[1,1,1,1]);links.new(multiply(nodes,emissive.outputs['Color'],tint),shader.inputs['Emission Color']);shader.inputs['Emission Strength'].default_value=.25
    for i,node in enumerate(nodes):node.location=((i%8)*220,-(i//8)*160)
    if hasattr(material,'surface_render_method'):material.surface_render_method='DITHERED'
    material_cache[cache]=material;return material

def geometry(name,points,faces,uvs,material,collection):
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(points,[],[[corner[0] for corner in face] for face in faces]);mesh.update();mesh.materials.append(material)
    uv=mesh.uv_layers.new(name='SourceUV');values=[]
    for p,face in zip(mesh.polygons,faces):
        p.use_smooth=True
        for corner in face:values.extend(uvs[corner[1]] if corner[1]>=0 and corner[1]<len(uvs) else (0,0))
    uv.data.foreach_set('uv',values);obj=bpy.data.objects.new(name,mesh);collection.objects.link(obj);return obj

# Original carrier model variants, using the full bind-pose skin weights and
# source Default / Thrust / InAir pose quaternions compiled offline.
for i,part in enumerate(src['models']):
    kind=part['kind'];material=make_material(part['material'],part['rule_kind'],part['application_group'])
    base=np.array(part['shapes']['DEFAULT'])+offsets[kind]
    obj=geometry('StarFeature | '+part['name'],base.tolist(),part['faces'],part['uvs'],material,collections[kind]);obj['tnstar_family']=part['family'];obj['tnstar_variant']=part['variant'];obj['tnstar_source']=json.dumps(part['source']);obj['tnstar_source_name']=part['name']
    if len(part['shapes'])>1:
        obj.shape_key_add(name='Basis')
        for pose in ['THRUST','INAIR']:
            key=obj.shape_key_add(name=pose);key.data.foreach_set('co',(np.array(part['shapes'][pose])+offsets[kind]).ravel())

# Source particle emitters; one batched mesh each avoids hundreds of separate
# particle objects and supports deterministic frame scrubbing.
for row in src['emitters']:
    material=make_material(row['material'],row['rule_kind'],row['application_group'],True);n=row['capacity'];base=np.array(row['base_vertices']);nv=len(base);faces=[];uvs=[];baseuv=[]
    for face in row['faces']:
        for corner in face:baseuv.append(row['uvs'][corner[1]] if corner[1]>=0 and corner[1]<len(row['uvs']) else [0,0])
    for i in range(n):
        faces.extend([[[corner[0]+i*nv,corner[1]+i*len(row['uvs']) if corner[1]>=0 else -1,-1] for corner in face] for face in row['faces']]);uvs.extend(row['uvs'])
    obj=geometry('StarParticle | '+row['name'],np.zeros((n*nv,3)).tolist(),faces,uvs,material,collections[row['kind']]);obj.data.color_attributes.new(name='FXColor',type='FLOAT_COLOR',domain='POINT');obj['tnstar_family']=row['family'];obj['tnstar_variant']=row['variant'];obj['tnstar_particle']=True;obj['tnstar_source_name']=row['source_name'];obj['tnstar_source']=json.dumps(row['source'])
    matrices={}
    for pose,m in row['matrices'].items():
        value=np.array(m);value[:3,3]+=offsets[row['kind']];matrices[pose]=value.tolist()
    runtime['emitters'].append({k:v for k,v in row.items() if k not in ['faces','uvs','name','material','source'] }|{'object':obj.name,'matrices':matrices,'base_uvs':baseuv,'base_loop_count':len(baseuv)})

# Restore the vertex masks dropped by the old OBJ-only import. These are actual
# asset channels, not a random tint chosen to make every numeric value different.
for part_name,mesh_source in src['hair_meshes'].items():
    obj=bpy.data.objects.get('hair | '+part_name)
    if obj is None:continue
    if mesh_source.get('colors'):
        assert len(mesh_source['colors'])==len(obj.data.vertices)
        source=obj.data.color_attributes.get('SourceHairRegion') or obj.data.color_attributes.new(name='SourceHairRegion',type='FLOAT_COLOR',domain='POINT');source.data.foreach_set('color',(np.array(mesh_source['colors'],dtype=np.float32)/255).ravel())
        target=obj.data.color_attributes.get('StarHairColor') or obj.data.color_attributes.new(name='StarHairColor',type='FLOAT_COLOR',domain='POINT')
        material=obj.active_material;nodes=material.node_tree.nodes;links=material.node_tree.links;shader=next(n for n in nodes if n.type=='BSDF_PRINCIPLED');attribute=nodes.get('Star hair regions') or nodes.new('ShaderNodeVertexColor');attribute.name='Star hair regions';attribute.layer_name='StarHairColor';links.new(attribute.outputs['Color'],shader.inputs['Base Color']);shader.inputs['Metallic'].default_value=0;shader.inputs['Roughness'].default_value=.43
        if 'Anisotropic IOR Level' in shader.inputs:shader.inputs['Anisotropic IOR Level'].default_value=.65
        runtime['hair_targets'].append({'mesh':obj.data.name,'material':material.name.split(' | ',1)[1]})
    if part_name=='hair02':
        sourcekey=next(k for k,m in src['materials'].items() if m['name']=='ch_f_japan_yaodaoji_hair02_lv_s16');material=make_material(sourcekey,hair_custom=True);obj.data.materials.clear();obj.data.materials.append(material);runtime['hair_accessories'].append({'material':material.name,'source_material':'ch_f_japan_yaodaoji_hair02_lv_s16'})
    if part_name=='fx_hair02':
        sourcekey=next(k for k,m in src['materials'].items() if m['name']=='fx_ch_f_japan_yaodaoji_hair02_02_lv_s16');material=make_material(sourcekey,'hair',0);obj.data.materials.clear();obj.data.materials.append(material);obj['tnstar_family']='hair_high'
weaponfx=bpy.data.objects.get('weapon | fx_wp_blade_saiboss_01')
if weaponfx:
    sourcekey=next(k for k,m in src['materials'].items() if m['name']=='fx_wp_blade_saiboss_01');material=make_material(sourcekey,'weapon',2);weaponfx.data.materials.clear();weaponfx.data.materials.append(material);weaponfx.hide_render=False;weaponfx.hide_viewport=False
cloth=bpy.data.objects.get('hero | body04')
if cloth:
    sourcekey=next(k for k,m in src['materials'].items() if m['name']=='ch_f_japan_yaodaoji_body04_lv_ss2');material=make_material(sourcekey,'hero',2);cloth.data.materials.clear();cloth.data.materials.append(material);cloth.hide_render=False;cloth.hide_viewport=False

payload='\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(runtime,ensure_ascii=False,separators=(',',':')).encode('utf-8'))).decode(),100))
block=bpy.data.texts.get('StarFeatures.json.zlib.b64') or bpy.data.texts.new('StarFeatures.json.zlib.b64');block.clear();block.write(payload)
addon_dir=Path(bpy.utils.user_resource('SCRIPTS',path='addons',create=True));shutil.copy2(ROOT/'tools/game-research/skins/tn_star_runtime.py',addon_dir/'tn_star_runtime.py');shutil.copy2(ROOT/'tools/game-research/skins/tn_star_runtime.py',OUT/'tn_star_runtime.py')
if 'tn_star_runtime' in sys.modules:
    sys.modules['tn_star_runtime'].unregister_handlers();del sys.modules['tn_star_runtime']
importlib.invalidate_caches();import tn_star_runtime as feature
feature.register_handlers()
for kind,scene in scenes.items():
    ui.apply_values(scene);feature.apply_features(scene,kind,[int(bpy.data.objects['星格数值 | '+kind][l]) for l in ui.LABELS[kind]]);scene.frame_set(61);scene.render.use_lock_interface=True
window=next(iter(bpy.context.window_manager.windows));window.scene=scenes['hero']
bpy.ops.file.pack_all()
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星动态参数预览.blend'),compress=True)
report={'carrier_parts':sum(p['family']=='carrier' for p in src['models']),'carrier_variants':9,'source_mesh_layers':len(src['models']),'source_emitters':len(runtime['emitters']),'hair_configurations':len(runtime['hair_configs']),'hair_targets':runtime['hair_targets'],'materials':len(material_cache),'images':len(image_cache),'feature_payload_bytes':len(payload)}
(OUT/'feature-build-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(report,ensure_ascii=False))
