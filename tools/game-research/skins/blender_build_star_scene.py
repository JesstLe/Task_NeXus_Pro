"""Run through Blender MCP: real source geometry + parameter-driven Cycles nodes."""
import bpy
import json
import math
from pathlib import Path
from mathutils import Matrix,Vector
import time
import base64
import textwrap
import zlib

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
def stage(label):
    (OUT/'build-progress.json').write_text(json.dumps({'stage':label,'time':time.time()}),'utf-8')
stage('read source')
source=json.loads((OUT/'source/scene-data.json').read_text('utf-8'))
parameters=json.loads((OUT/'star-parameters.json').read_text('utf-8'))
bindings={}
for row in source['bindings']:
    if 'file' in row:
        tree=json.loads((OUT/row['file']).read_text('utf-8'));bindings[row['path_id']]=tree

# This is the new factory-startup process owned by this task. Existing user
# Blender work was not opened or selected for modification.
for scene in list(bpy.data.scenes):
    if scene.name!='Scene':bpy.data.scenes.remove(scene)
scene=bpy.context.scene
for obj in list(scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
scene.name='妖刀姬_星格预览'
hero_scene=scene;weapon_scene=bpy.data.scenes.new('阔刀_星格预览')
scenes={'hero':hero_scene,'weapon':weapon_scene}
controllers={};objects={};materials={};images={};mapping=[]


def load_image(key,color=False):
    cache=key+str(color)
    if cache not in images:
        image=bpy.data.images.load(source['textures'][key]['file'],check_existing=False)
        image.name=source['textures'][key]['name']+(' | sRGB' if color else ' | data')
        image.colorspace_settings.name='sRGB' if color else 'Non-Color';images[cache]=image
    return images[cache]


def texture(nodes,key,name,color=False):
    node=nodes.new('ShaderNodeTexImage');node.name=name;node.label=name;node.image=load_image(key,color);node.interpolation='Linear';return node


def value_node(nodes,name,value):
    if isinstance(value,(tuple,list)):
        node=nodes.new('ShaderNodeRGB');node.outputs[0].default_value=tuple(list(value[:3])+[1.])
    else:
        node=nodes.new('ShaderNodeValue');node.outputs[0].default_value=float(value)
    node.name=name;node.label=name;return node


def add_math(nodes,operation,a,b=0):
    node=nodes.new('ShaderNodeMath');node.operation=operation
    if hasattr(a,'node'):node.id_data.links.new(a,node.inputs[0])
    else:node.inputs[0].default_value=a
    if hasattr(b,'node'):node.id_data.links.new(b,node.inputs[1])
    else:node.inputs[1].default_value=b
    return node.outputs[0]


def source_group(kind,name):
    rule=parameters['rules'][kind]
    for row in source['bindings']:
        if row['kind']!=kind or 'file' not in row:continue
        tree=bindings[row['path_id']]
        if 'materialGroupConfigs' not in tree:continue
        for group in tree['materialGroupConfigs']:
            for ptr in group['rendererAssistants']:
                assistant=bindings.get(str(ptr['m_PathID']))
                if assistant and assistant.get('gameObjectName')==name and assistant.get('lodLvl')==0:
                    apply=rule['shaderApplyGroups'][group['groupIndex']]
                    ids={p['logicRuleIndex']['x'] for p in apply['propertyConfigs']}
                    # Real application group identifies the actual target renderer.
                    preferred=next((i for i in ids if rule['ruleGroups'][i]['groupName'] in ['内构异变','外壳异变','衣服特效异变','皮肤异变','基层特效异变','上层特效异变','头发特效异变','特效异变']),next(iter(ids),0))
                    return preferred,apply['materialGroupName']
    return None,None


def build_material(kind,part):
    original=source['materials'][part['material']];name=kind+' | '+original['name']
    if name in materials:return materials[name]
    material=bpy.data.materials.new(name);material.use_nodes=True
    material['source_material_key']=part['material'];material['source_renderer']=part['name'];material['rule_kind']=kind
    nodes=material.node_tree.nodes;nodes.clear();links=material.node_tree.links
    output=nodes.new('ShaderNodeOutputMaterial');output.location=(1000,0)
    shader=nodes.new('ShaderNodeBsdfPrincipled');shader.location=(710,0);links.new(shader.outputs['BSDF'],output.inputs['Surface'])
    tex=original['textures'];colors=original['colors'];floats=original['floats']
    shader.inputs['Roughness'].default_value=.4;shader.inputs['Metallic'].default_value=.1
    shader.inputs['Coat Weight'].default_value=.2;shader.inputs['Coat Roughness'].default_value=.16
    base=None
    if '_HighLightingColorA' in colors:
        base=value_node(nodes,'Source hair tint',colors['_HighLightingColorA']).outputs[0]
    elif '_MainTex' in tex:base=texture(nodes,tex['_MainTex'],'Source diffuse',True).outputs['Color']
    else:base=value_node(nodes,'Source neutral',colors.get('_Color',[.1,.12,.16,1])).outputs[0]
    group_index,group_name=source_group(kind,part['name'])
    material['source_apply_group']=group_name or 'unassigned'
    if group_index is not None:material['source_rule_group_index']=group_index
    if group_name in ['内构','外壳'] and '_MutateMaskTex' in tex:
        mask=texture(nodes,tex['_MutateMaskTex'],'Source region ID mask');mask.location=(-1500,300)
        separate=nodes.new('ShaderNodeSeparateColor');links.new(mask.outputs['Color'],separate.inputs['Color'])
        indexed=group_name=='内构';layers=8 if indexed else 4
        identifier=add_math(nodes,'ROUND',add_math(nodes,'MULTIPLY',separate.outputs['Red'],8)) if indexed else None
        color_out=value_node(nodes,'Palette base',[.3,.3,.3,1]).outputs[0]
        rough_out=value_node(nodes,'Roughness base',.4).outputs[0];metal_out=value_node(nodes,'Metallic base',.3).outputs[0]
        for index in range(layers):
            region=str(index) if indexed else 'RGBA'[index]
            tint=value_node(nodes,'Star::区域'+region+'_颜色'+region,[.4,.4,.4,1])
            rough=value_node(nodes,'Star::区域'+region+'_粗糙度'+region,.4)
            metal=value_node(nodes,'Star::区域'+region+'_金属度'+region,.3)
            if indexed:weight=add_math(nodes,'COMPARE',identifier,index);weight.node.inputs[2].default_value=.1
            else:weight=mask.outputs['Alpha'] if index==3 else separate.outputs[index]
            mix=nodes.new('ShaderNodeMixRGB');mix.blend_type='MIX';links.new(weight,mix.inputs[0]);links.new(color_out,mix.inputs[1]);links.new(tint.outputs[0],mix.inputs[2]);color_out=mix.outputs[0]
            for current,variant,label in [(rough_out,rough,'rough'),(metal_out,metal,'metal')]:
                node=nodes.new('ShaderNodeMixRGB');node.blend_type='MIX';links.new(weight,node.inputs[0]);links.new(current,node.inputs[1]);links.new(variant.outputs[0],node.inputs[2])
                if label=='rough':rough_out=node.outputs[0]
                else:metal_out=node.outputs[0]
        multiply=nodes.new('ShaderNodeMixRGB');multiply.blend_type='MULTIPLY';multiply.inputs[0].default_value=1;links.new(base,multiply.inputs[1]);links.new(color_out,multiply.inputs[2]);base=multiply.outputs[0]
        links.new(rough_out,shader.inputs['Roughness']);links.new(metal_out,shader.inputs['Metallic'])
        mapping.append({'material':name,'source_apply_group':group_name,'source_rule_group_index':group_index,'regions':layers,'blender_mapping':'source mask classified into ID8 or RGBA; property semantics mapped to Principled'})
    links.new(base,shader.inputs['Base Color'])
    normal_key=tex.get('_BumpMap') or tex.get('_NormalBentMap')
    if normal_key:
        normal=texture(nodes,normal_key,'Source normal');node=nodes.new('ShaderNodeNormalMap');node.inputs['Strength'].default_value=.5;links.new(normal.outputs['Color'],node.inputs['Color']);links.new(node.outputs['Normal'],shader.inputs['Normal'])
    if '_HighLightingColorA' in colors and '_MainTex' in tex:
        image=texture(nodes,tex['_MainTex'],'Source hair ID / alpha');alpha=add_math(nodes,'GREATER_THAN',image.outputs['Alpha'],floats.get('_Cutoff',.55));links.new(alpha,shader.inputs['Alpha'])
    emission_key=tex.get('_EmissionLightTex') or tex.get('_EmissionMap')
    if emission_key:
        light=texture(nodes,emission_key,'Source emissive mask');star=value_node(nodes,'Star::特效变色_主动发光第一层',[.4,.6,1,1]);mul=nodes.new('ShaderNodeMixRGB');mul.blend_type='MULTIPLY';mul.inputs[0].default_value=1;links.new(light.outputs['Color'],mul.inputs[1]);links.new(star.outputs[0],mul.inputs[2]);links.new(mul.outputs[0],shader.inputs['Emission Color']);shader.inputs['Emission Strength'].default_value=.08
    if part['name'].startswith('fx_') or (group_name and '特效' in group_name):
        material['is_static_effect_layer']=True;shader.inputs['Emission Color'].default_value=(.1,.3,.8,1);shader.inputs['Emission Strength'].default_value=.8;shader.inputs['Alpha'].default_value=.15
    for i,node in enumerate(nodes):
        if node.type not in ['OUTPUT_MATERIAL','BSDF_PRINCIPLED'] and node.location==Vector((0,0)):node.location=(-1200+(i%6)*270,-200-(i//6)*160)
    materials[name]=material;return material


def mesh_object(kind,part):
    stage('mesh '+kind+' '+part['name'])
    mesh=source['meshes'][part['mesh']];sm=Matrix([part['matrix'][i:i+4] for i in range(0,16,4)]).transposed()
    axis=Matrix(((0,1,0,0),(-1,0,0,0),(0,0,1,0),(0,0,0,1))) if kind=='weapon' else Matrix(((1,0,0,0),(0,0,-1,0),(0,1,0,0),(0,0,0,1)))
    mat=axis@sm;vertices=[tuple(mat@Vector(v)) for v in mesh['vertices']]
    if kind=='weapon':vertices=[(x,y,z+.7051) for x,y,z in vertices]
    faces=[[corner[0] for corner in face] for face in mesh['faces']]
    data=bpy.data.meshes.new(kind+' '+part['name']);data.from_pydata(vertices,[],faces);data.update()
    uv=data.uv_layers.new(name='SourceUV');normals=[];uv_values=[];normal_matrix=mat.to_3x3().inverted().transposed()
    for polygon,face in zip(data.polygons,mesh['faces']):
        polygon.use_smooth=True
        for loop,corner in zip(polygon.loop_indices,face):
            uv_values.extend(mesh['uvs'][corner[1]] if corner[1]>=0 else (0,0))
            if corner[2]>=0:normals.append(tuple((normal_matrix@Vector(mesh['normals'][corner[2]])).normalized()))
            else:normals.append(tuple(polygon.normal))
    uv.data.foreach_set('uv',uv_values)
    data.normals_split_custom_set(normals)
    stage('material '+kind+' '+part['name'])
    obj=bpy.data.objects.new(kind+' | '+part['name'],data);scenes['weapon' if kind=='weapon' else 'hero'].collection.objects.link(obj)
    obj['source_mesh_key']=part['mesh'];obj['source_part_name']=part['name'];obj['source_kind']=kind
    obj.data.materials.append(build_material(kind,part));objects[obj.name]=obj
    # A particle renderer's mesh alone is not a reconstructed particle system.
    if part['name'].startswith('fx_') or part['name'] in ['body04','body06','body07']:obj.hide_render=True
    return obj


def lamp(scene,name,loc,energy,size,color):
    data=bpy.data.lights.new(name,'AREA');data.energy=energy;data.shape='DISK';data.size=size;data.color=color
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=loc;obj.rotation_euler=(Vector((0,0,1.15))-obj.location).to_track_quat('-Z','Y').to_euler()


def studio(scene,kind):
    scene.render.engine='CYCLES';scene.cycles.samples=64;scene.cycles.use_denoising=True;scene.cycles.device='GPU'
    prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
    for device in prefs.devices:device.use=device.type=='OPTIX'
    scene.render.resolution_x=1080;scene.render.resolution_y=1440;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA';scene.view_settings.view_transform='AgX'
    world=bpy.data.worlds.new(kind+' studio world');world.use_nodes=True;world.node_tree.nodes['Background'].inputs[0].default_value=(.09,.12,.17,1);world.node_tree.nodes['Background'].inputs[1].default_value=.45;scene.world=world
    lamp(scene,kind+' key',(3,-4,4.8),650,4,(1,.87,.76));lamp(scene,kind+' fill',(-3,-1,2.5),400,3,(.65,.78,1));lamp(scene,kind+' rim',(1,3,3.5),850,3,(.75,.85,1))
    plane=bpy.data.meshes.new(kind+' ground');plane.from_pydata([(-200,-200,-.012),(200,-200,-.012),(200,200,-.012),(-200,200,-.012)],[],[(0,1,2,3)]);ground=bpy.data.objects.new(kind+' ground',plane);scene.collection.objects.link(ground)
    mat=bpy.data.materials.new(kind+' ground');mat.diffuse_color=(.025,.033,.045,1);mat.use_nodes=True;mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.025,.033,.045,1);mat.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.65;ground.data.materials.append(mat)
    data=bpy.data.cameras.new(kind+' camera');camera=bpy.data.objects.new(kind+' camera',data);scene.collection.objects.link(camera);camera.location=(2.35,-7.7,2.65) if kind=='hero' else (2.2,-8,2.9);target=Vector((0,0,1.02 if kind=='hero' else 1.34));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler();data.type='ORTHO';data.ortho_scale=2.25 if kind=='hero' else 3.05;scene.camera=camera
    scene.use_nodes=True;nodes=scene.node_tree.nodes;nodes.clear();rl=nodes.new('CompositorNodeRLayers');glare=nodes.new('CompositorNodeGlare');glare.glare_type='FOG_GLOW';glare.quality='HIGH';glare.threshold=2.;glare.size=7;composite=nodes.new('CompositorNodeComposite');scene.node_tree.links.new(rl.outputs['Image'],glare.inputs['Image']);scene.node_tree.links.new(glare.outputs['Image'],composite.inputs['Image'])


for model in source['models']:
    for part in model['parts']:mesh_object(model['kind'],part)
for kind,scene in scenes.items():
    stage('studio '+kind)
    studio(scene,kind);controller=bpy.data.objects.new('星格数值 | '+kind,None);scene.collection.objects.link(controller);controllers[kind]=controller
    for label,maximum in ([('颜色',999),('妆发',999),('载机',999),('超频炽光',1)] if kind=='hero' else [('颜色',9999),('刃光',999),('超载锋芒',1)]):
        controller[label]=0;controller.id_properties_ui(label).update(min=0,max=maximum,description='Client star dimension value; apply with packed Apply_Star_Values text.')


def apply_preset(kind,preset_id):
    preset=next(p for p in parameters['presets'] if p['preview_id']==preset_id);scene=scenes[kind]
    scene['客户端预览ID']=preset_id;scene['星格数值']=' / '.join(map(str,preset['values']))
    labels=['颜色','妆发','载机','超频炽光'] if kind=='hero' else ['颜色','刃光','超载锋芒']
    for label,value in zip(labels,preset['values']):controllers[kind][label]=value
    for material in materials.values():
        rule_kind=material['rule_kind']
        if (rule_kind=='weapon')!=(kind=='weapon'):continue
        evaluated=parameters['evaluated'][f'{rule_kind}_{preset_id}'];gi=material.get('source_rule_group_index')
        if gi is None:continue
        rule_values={r['name']:r['value'] for r in evaluated['groups'][gi]['rules'] if r['status']=='evaluated'}
        for node in material.node_tree.nodes:
            if not node.name.startswith('Star::'):continue
            value=rule_values.get(node.name.removeprefix('Star::'))
            if value is None:continue
            node.outputs[0].default_value=tuple(list(value[:3])+[1.]) if isinstance(value,list) else float(value)
        material['当前参数JSON']=json.dumps(rule_values,ensure_ascii=False)
    bpy.context.view_layer.update()


for kind,preset_id in [('hero',100113),('weapon',100117)]:apply_preset(kind,preset_id)
bpy.app.driver_namespace['star_apply_preset']=apply_preset
bpy.app.driver_namespace['star_scenes']=scenes
packed_parameters='\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(parameters,ensure_ascii=False).encode('utf-8'))).decode(),100))
for name,text in [('StarRules.json.zlib.b64',packed_parameters),('还原范围.txt','Source meshes and rule-derived regional material nodes. Face runtime synthesis, drone geometry, exact shader references, hair configuration deformation, numeric decals and animated particle layers remain unresolved. Materials are Cycles approximations; not official game screenshots.')]:
    block=bpy.data.texts.new(name);block.write(text)
scene=bpy.context.scene
stage('pack images')
bpy.ops.file.pack_all()
stage('save blend')
blend=OUT/'谪星参数化预览.blend';bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
report={'blender':bpy.app.version_string,'renderer':'Cycles / OptiX','scenes':{k:v.name for k,v in scenes.items()},'objects':len(objects),'meshes':len(bpy.data.meshes),'materials':len(materials),'packed_images':len(images),'mapped_materials':mapping,'blend':str(blend),'limitations':['Regional ID8 / RGBA shader interpretation is an approximation; raw rule numbers and source bindings are preserved.','Runtime face synthesis, drone, full hair deformation, decal/font atlas logic, transmission and particle animation are not complete.']}
(OUT/'blender-scene-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8');print(json.dumps({k:v for k,v in report.items() if k not in ['mapped_materials','limitations']},ensure_ascii=False))
