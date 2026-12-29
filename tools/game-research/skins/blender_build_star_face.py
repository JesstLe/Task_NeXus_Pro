"""Import the actual runtime face, source cosmetic textures and 16 bound presets."""
import bpy,json,base64,zlib,textwrap
import numpy as np
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender';BASE=OUT/'source/features/face'
geometry=json.loads((BASE/'compiled-face.json').read_text('utf-8'));source=json.loads((BASE/'face-runtime.json').read_text('utf-8'));cosmetics=json.loads((BASE/'cosmetic-assets.json').read_text('utf-8'));avatar=next(iter(json.loads((BASE/'ch_f_avatar_data.json').read_text('utf-8')).values()))['tree']
scene=bpy.data.scenes['妖刀姬_星格预览'];offset=np.array(bpy.data.objects['hero | body02'].location);base=geometry['base'];items={x['id']:x for x in cosmetics['items']};image_cache={}
collection=bpy.data.collections.get('TN | 妆容与面部')
if collection:
    for o in list(collection.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.data.collections.remove(collection)
collection=bpy.data.collections.new('TN | 妆容与面部');scene.collection.children.link(collection)

def image(path,color=True):
    key=(path,color)
    if key not in image_cache:
        im=bpy.data.images.load(path,check_existing=False);im.name='StarFace | '+Path(path).name+(' color' if color else ' data');im.colorspace_settings.name='sRGB' if color else 'Non-Color';image_cache[key]=im
    return image_cache[key]

def cosmetic_image(ident,field='3',color=False):
    path=items.get(ident,{}).get('properties',{}).get(field,'').lower()
    if path not in cosmetics['images']:return None
    return image(cosmetics['images'][path]['file'],color)

def make_material(sourcekey,partname):
    original=source['materials'][sourcekey];material=bpy.data.materials.get('StarFace | '+partname) or bpy.data.materials.new('StarFace | '+partname);material.use_nodes=True;nodes=material.node_tree.nodes;nodes.clear();links=material.node_tree.links
    output=nodes.new('ShaderNodeOutputMaterial');shader=nodes.new('ShaderNodeBsdfPrincipled');shader.inputs['Roughness'].default_value=.48;shader.inputs['Metallic'].default_value=0;links.new(shader.outputs[0],output.inputs['Surface']);uv=nodes.new('ShaderNodeTexCoord')
    def parameter(name,ids,default=None,reference=None):
        values=[base.get(str(i),{}).get('1',0) for i in ids]
        node=nodes.new('ShaderNodeRGB' if len(ids)>1 else 'ShaderNodeValue');node.name='Makeup::'+name;node['tnstar_face_ids']=ids
        if reference:node['tnstar_face_reference']=reference
        if len(ids)>1:node.outputs[0].default_value=tuple(values[:3]+[1])
        else:node.outputs[0].default_value=values[0]
        return node.outputs[0]
    def texture(im,vector=None,clip=False):
        node=nodes.new('ShaderNodeTexImage');node.image=im;node.extension='CLIP' if clip else 'REPEAT';links.new(vector or uv.outputs['UV'],node.inputs['Vector']);return node
    def math(op,a,b):
        n=nodes.new('ShaderNodeMath');n.operation=op
        for socket,v in zip(n.inputs,[a,b]):
            if hasattr(v,'node'):links.new(v,socket)
            else:socket.default_value=v
        return n.outputs[0]
    def mix(weight,a,b):
        n=nodes.new('ShaderNodeMixRGB')
        for socket,v in zip(n.inputs,[weight,a,b]):
            if hasattr(v,'node'):links.new(v,socket)
            else:socket.default_value=v
        return n.outputs[0]
    def multiply(a,b):
        n=nodes.new('ShaderNodeMixRGB');n.blend_type='MULTIPLY';n.inputs[0].default_value=1;links.new(a,n.inputs[1]);links.new(b,n.inputs[2]);return n.outputs[0]
    main=image(source['textures'][original['textures']['_MainTex']]['file']);maintex=texture(main);basecolor=maintex.outputs['Color']
    if partname=='face_lm1':
        skintex=cosmetic_image(1400812,color=True)
        if skintex:basecolor=texture(skintex).outputs['Color']
        skin=parameter('肤色',[200000,200001,200002],reference=[base[str(i)]['1'] for i in [200000,200001,200002]])
        basecolor=multiply(basecolor,skin);shader.inputs['Subsurface Weight'].default_value=.12;shader.inputs['Subsurface Radius'].default_value=(.06,.025,.015)
        separate=nodes.new('ShaderNodeSeparateXYZ');links.new(uv.outputs['UV'],separate.inputs[0]);u=math('MINIMUM',separate.outputs['X'],math('SUBTRACT',1,separate.outputs['X']))
        def region_uv(name,mirror=True):
            r=avatar[name];vector=nodes.new('ShaderNodeCombineXYZ');x=u if mirror else separate.outputs['X'];links.new(math('DIVIDE',math('SUBTRACT',x,r['x']/2048),r['z']/2048),vector.inputs['X']);links.new(math('DIVIDE',math('SUBTRACT',separate.outputs['Y'],1-(r['y']+r['w'])/2048),r['w']/2048),vector.inputs['Y']);return vector.outputs[0]
        for name,ident,region,colors,alpha_id,mirror in [('眉毛',1400811,'m_EyebrowDecalRegion',[[220003,220004,220005]],220001,True),('眼影',1400809,'m_EyeshadowDecalRegion',[[230002,230003,230004],[230005,230006,230007],[230008,230009,230010]],230001,True),('唇色',1400687,'m_LipDecalRegion',[[240002,240003,240004]],240001,False)]:
            im=cosmetic_image(ident)
            if not im:continue
            tex=texture(im,region_uv(region,mirror),True);channels=nodes.new('ShaderNodeSeparateColor');links.new(tex.outputs['Color'],channels.inputs['Color']);density=parameter(name+'浓度',[alpha_id])
            if name=='眉毛':density=1.0
            for index,ids in enumerate(colors):
                mask=channels.outputs[index];mask=math('MULTIPLY',mask,density);basecolor=mix(mask,basecolor,parameter(name+str(index),ids))
        blush=cosmetic_image(1400574)
        if blush:
            tex=texture(blush);red=nodes.new('ShaderNodeSeparateColor');links.new(tex.outputs['Color'],red.inputs[0]);mask=math('MULTIPLY',red.outputs[0],parameter('腮红浓度',[210003]));basecolor=mix(mask,basecolor,parameter('腮红',[210004,210005,210006]))
    elif partname=='eyelash_lm1':
        lash=cosmetic_image(1400808,color=True)
        if lash:maintex=texture(lash)
        basecolor=multiply(maintex.outputs['Color'],parameter('睫毛',[230102,230103,230104]));links.new(maintex.outputs['Alpha'],shader.inputs['Alpha']);shader.inputs['Roughness'].default_value=.42
    else:
        iris=cosmetic_image(1400813,color=True)
        if iris:
            separate=nodes.new('ShaderNodeSeparateXYZ');links.new(uv.outputs['UV'],separate.inputs[0]);dx=math('SUBTRACT',separate.outputs['X'],.5);dy=math('SUBTRACT',separate.outputs['Y'],.5);dist=math('ADD',math('MULTIPLY',dx,dx),math('MULTIPLY',dy,dy));radius=original['floats']['_IrisDail'];mask=math('LESS_THAN',dist,radius**2)
            irisuv=nodes.new('ShaderNodeCombineXYZ');links.new(math('ADD',math('DIVIDE',dx,radius*2),.5),irisuv.inputs['X']);links.new(math('ADD',math('DIVIDE',dy,radius*2),.5),irisuv.inputs['Y']);texture_iris=texture(iris,irisuv.outputs[0]);basecolor=mix(mask,basecolor,multiply(texture_iris.outputs['Color'],parameter('瞳色',[230204,230205,230206])))
        shader.inputs['Roughness'].default_value=.12;shader.inputs['Coat Weight'].default_value=.8;shader.inputs['Coat Roughness'].default_value=.08
    links.new(basecolor,shader.inputs['Base Color'])
    normal_key=original['textures'].get('_NormalBentMap') or original['textures'].get('_BumpMap')
    if normal_key and partname=='face_lm1':
        texture_n=texture(image(source['textures'][normal_key]['file'],False));normal=nodes.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.25;links.new(texture_n.outputs['Color'],normal.inputs['Color']);links.new(normal.outputs[0],shader.inputs['Normal'])
    if hasattr(material,'surface_render_method'):material.surface_render_method='DITHERED'
    for i,node in enumerate(nodes):node.location=(i%8*220,-i//8*150)
    return material

objects=[]
for part in geometry['parts']:
    material=make_material(part['materials'][0],part['name']);mesh=bpy.data.meshes.new('StarFace | '+part['name']);mesh.from_pydata((np.array(part['shapes'][0])+offset).tolist(),[],part['faces']);mesh.update();mesh.materials.append(material);uv=mesh.uv_layers.new(name='FaceUV');uv.data.foreach_set('uv',np.array([part['uvs'][v] for face in part['faces'] for v in face]).ravel())
    for polygon in mesh.polygons:polygon.use_smooth=True
    obj=bpy.data.objects.new('StarFace | '+part['name'],mesh);collection.objects.link(obj);obj['tnstar_face']=True;obj.shape_key_add(name='Basis')
    for i,points in enumerate(part['shapes']):obj.shape_key_add(name='Makeup%02d'%i).data.foreach_set('co',(np.array(points)+offset).ravel())
    objects.append(obj.name)
block=bpy.data.texts['StarFeatures.json.zlib.b64'];payload=json.loads(zlib.decompress(base64.b64decode(block.as_string())));payload['makeup_presets']=geometry['makeup'];payload['face_parameters_base']=base;payload['face_objects']=objects
block.clear();block.write('\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode())).decode(),100)))
scene['tnstar_hair_config']=-1
bpy.ops.file.pack_all()
window=next(iter(bpy.context.window_manager.windows));window.scene=scene
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星动态参数预览.blend'),compress=True)
print(json.dumps({'face_objects':objects,'makeup_presets':16,'neutral_bind_error':geometry['neutral_bind_error'],'images':len(image_cache)},ensure_ascii=False))
