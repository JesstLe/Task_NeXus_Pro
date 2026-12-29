"""Reusable Blender node group for the native DXBC surface-color block.

No face geometry or customer-photo fitting. The shader takes explicit linear
GPU-ready uniforms; host-side binding/color conversion remains a separate task.
"""
from pathlib import Path
import json

import bpy
import numpy as np

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s/native-face/offline-20261110'
COLOR_ROWS={1:'_Color',6:'_SkinColor',10:'_LipDecalTargetColor',11:'_LipDecalTargetColor1',
            14:'_EyeShadowColorL',15:'_EyeShadowColorR',16:'_EyeShadowColor1L',17:'_EyeShadowColor1R',
            18:'_EyeShadowColor2L',19:'_EyeShadowColor2R',25:'_EyebrowTargetColorL',26:'_EyebrowTargetColorR',
            27:'_EyebrowTargetColor1L',28:'_EyebrowTargetColor1R',34:'_BlushDecalColor1',
            35:'_BlushDecalColor2',36:'_BlushDecalColor3'}
VECTOR_ROWS={12:'_LipDecalMetalRough',20:'_EyeShadowMetallicL',21:'_EyeShadowMetallicR',
             22:'_EyeShadowRoughnessL',23:'_EyeShadowRoughnessR',29:'_EyebrowMetalRoughL',
             30:'_EyebrowMetalRoughR',32:'_BlushDecalMetallic',33:'_BlushDecalRoughness'}
MASK_NAMES={8:'Main',9:'SpecGloss',14:'Lip mask',15:'Eyeshadow mask',16:'Blush mask',17:'Eyebrow mask'}


def layout_group(group):
    incoming={n:[] for n in group.nodes}
    for edge in group.links:incoming[edge.to_node].append(edge.from_node)
    ranks={}
    def rank(n):
        if n not in ranks:ranks[n]=max((rank(p)+1 for p in incoming[n]),default=0)
        return ranks[n]
    columns={}
    for n in group.nodes:columns.setdefault(rank(n),[]).append(n)
    for x,nodes in columns.items():
        for y,n in enumerate(nodes):
            n.location=(x*290,-y*300);n.width=230
            if n.type in ['MATH','VECT_MATH']:n.label=n.operation.replace('_',' ').title()
    group.nodes.get('Group Input').width=320


def build_group():
    group=bpy.data.node_groups.new('GameNativeMakeup | DXBC16','ShaderNodeTree')
    group['source']='lx22standardcharactercustomface ForwardLit pixel program 16'
    group['scope']='pre-lighting color/roughness/metallic; explicit GPU-ready uniforms, no host binding assumptions'
    group.interface.new_socket(name='Surface color',in_out='OUTPUT',socket_type='NodeSocketColor')
    for name in ['Roughness','Metallic']:group.interface.new_socket(name=name,in_out='OUTPUT',socket_type='NodeSocketFloat')
    def interface(name,kind):
        return group.interface.new_socket(name=name,in_out='INPUT',socket_type=kind)
    interface('UV X','NodeSocketFloat')
    for name in MASK_NAMES.values():interface(name,'NodeSocketColor')
    for row,name in COLOR_ROWS.items():
        interface(name,'NodeSocketColor')
        if row not in (1,6):interface(name+' alpha','NodeSocketFloat')
    for row,name in VECTOR_ROWS.items():
        interface(name,'NodeSocketColor')
        if row in (12,29,30):interface(name+' w','NodeSocketFloat')
    for name in ['_GlossMapScale','_SkinMetallic']:interface(name,'NodeSocketFloat')
    nodes,links=group.nodes,group.links
    inputs=nodes.new('NodeGroupInput');output=nodes.new('NodeGroupOutput')
    def link(value,socket):
        if hasattr(value,'node'):links.new(value,socket)
        else:socket.default_value=value
    def math(op,a,b=0):
        n=nodes.new('ShaderNodeMath');n.operation=op;link(a,n.inputs[0]);link(b,n.inputs[1]);return n.outputs[0]
    def mix(a,b,weight=1,op='MIX'):
        n=nodes.new('ShaderNodeMixRGB');n.blend_type=op
        for v,s in zip([weight,a,b],n.inputs):link(v,s)
        return n.outputs[0]
    channels={}
    for slot,name in MASK_NAMES.items():
        n=nodes.new('ShaderNodeSeparateColor');links.new(inputs.outputs[name],n.inputs[0]);channels[slot]=n.outputs
    side=math('LESS_THAN',inputs.outputs['UV X'],.5)
    def color(row):return inputs.outputs[COLOR_ROWS[row]]
    def alpha(row):return inputs.outputs[COLOR_ROWS[row]+' alpha']
    def sided(left,right):
        return mix(color(left),color(right),side),math('ADD',alpha(left),math('MULTIPLY',side,math('SUBTRACT',alpha(right),alpha(left))))
    vectors={}
    for row,name in VECTOR_ROWS.items():
        n=nodes.new('ShaderNodeSeparateColor');links.new(inputs.outputs[name],n.inputs[0]);vectors[row]=n.outputs
    def component(row,index):return inputs.outputs[VECTOR_ROWS[row]+' w'] if index==3 else vectors[row][index]
    def lerp(a,b,w):return math('ADD',a,math('MULTIPLY',w,math('SUBTRACT',b,a)))
    def sided_component(left,right,index):return lerp(component(left,index),component(right,index),side)
    spec=math('MINIMUM',math('MAXIMUM',channels[9][0],0),1)
    rough=math('SUBTRACT',1,math('POWER',spec,inputs.outputs['_GlossMapScale']))
    metallic=inputs.outputs['_SkinMetallic']
    def properties(weight,r,m):
        nonlocal rough,metallic
        rough=lerp(rough,r,weight);metallic=lerp(metallic,m,weight)
    base=mix(inputs.outputs['Main'],color(1),op='MULTIPLY')
    base=mix(base,color(6),op='MULTIPLY')
    base=mix(base,(4.651867,4.651867,4.651867,1),op='MULTIPLY')
    for channel,row in [(0,10),(1,11)]:
        w=math('MULTIPLY',channels[14][channel],alpha(row));base=mix(base,color(row),w)
        properties(w,component(12,channel+2),component(12,channel))
    for channel,left,right in [(1,16,17),(2,18,19),(0,14,15)]:
        rgb,a=sided(left,right);w=math('MULTIPLY',channels[15][channel],a);base=mix(base,rgb,w)
        properties(w,sided_component(22,23,channel),sided_component(20,21,channel))
    for channel,row in enumerate((34,35,36)):
        w=math('MULTIPLY',channels[16][channel],alpha(row));base=mix(base,color(row),w)
        properties(w,component(33,channel),component(32,channel))
    for channel,left,right in [(0,25,26),(1,27,28)]:
        rgb,a=sided(left,right)
        w=math('MINIMUM',math('SQRT',math('MULTIPLY',channels[17][channel],math('MULTIPLY',2,math('MINIMUM',a,.99)))),1)
        base=mix(base,rgb,w)
        properties(w,sided_component(29,30,channel+2),sided_component(29,30,channel))
    links.new(base,output.inputs['Surface color'])
    links.new(rough,output.inputs['Roughness']);links.new(metallic,output.inputs['Metallic'])
    layout_group(group)
    return group


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    group=build_group()
    scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=1;scene.cycles.use_denoising=False
    scene.world=bpy.data.worlds.new('Black');scene.world.color=(0,0,0)
    names=[(name,mode) for name in ['constant-0','constant-1','constant-7','density-boundaries'] for mode in ['albedo','surface']]
    total=len(names);scene.render.resolution_x=32;scene.render.resolution_y=32*total;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_depth='32'
    scene.render.use_compositing=False;scene.render.film_transparent=True
    camera=bpy.data.cameras.new('Numeric test');ob=bpy.data.objects.new('Numeric test',camera);scene.collection.objects.link(ob)
    ob.location=(0,0,3);camera.type='ORTHO';camera.ortho_scale=total;scene.camera=ob
    for i,(name,mode) in enumerate(names):
        folder=OUT/'gpu-inputs'/name
        constants=np.frombuffer((folder/'cb4.bin').read_bytes(),dtype='<f4').reshape(-1,4)
        mat=bpy.data.materials.new(name);mat.use_nodes=True;n=mat.node_tree.nodes;l=mat.node_tree.links;n.clear()
        g=n.new('ShaderNodeGroup');g.node_tree=group
        uv=n.new('ShaderNodeTexCoord');sep=n.new('ShaderNodeSeparateXYZ');l.new(uv.outputs['UV'],sep.inputs[0]);l.new(sep.outputs[0],g.inputs['UV X'])
        for slot,label in MASK_NAMES.items():
            t=np.frombuffer((folder/f't{slot}.rgba32').read_bytes()[8:],dtype='<f4')
            assert len(t)==4
            g.inputs[label].default_value=tuple(t)
        for row,label in COLOR_ROWS.items():
            g.inputs[label].default_value=tuple(constants[row])
            if row not in (1,6):g.inputs[label+' alpha'].default_value=float(constants[row,3])
        for row,label in VECTOR_ROWS.items():
            g.inputs[label].default_value=tuple(constants[row])
            if row in (12,29,30):g.inputs[label+' w'].default_value=float(constants[row,3])
        g.inputs['_GlossMapScale'].default_value=float(constants[3,2]);g.inputs['_SkinMetallic'].default_value=float(constants[7,0])
        source=g.outputs[0]
        if mode=='surface':
            combine=n.new('ShaderNodeCombineColor');l.new(g.outputs['Roughness'],combine.inputs[0]);l.new(g.outputs['Metallic'],combine.inputs[1]);source=combine.outputs[0]
        emit=n.new('ShaderNodeEmission');emit.inputs[1].default_value=1;l.new(source,emit.inputs[0])
        output=n.new('ShaderNodeOutputMaterial');l.new(emit.outputs[0],output.inputs[0])
        bpy.ops.mesh.primitive_plane_add(size=1,location=(0,-total/2+i+.5,0));plane=bpy.context.object;plane.name=name;plane.data.materials.append(mat)
    scene.render.filepath=str(OUT/'blender-native-makeup-numeric.exr');bpy.ops.render.render(write_still=True)
    image=bpy.data.images.load(scene.render.filepath,check_existing=False)
    pixels=np.array(image.pixels[:],np.float32).reshape(total*32,32,4)
    rows=[]
    for i,(name,mode) in enumerate(names):
        gpu=np.frombuffer((OUT/'gpu-inputs'/name/('result.rgba32f' if mode=='albedo' else 'surface.rgba32f')).read_bytes(),dtype='<f4').reshape(32,32,4)
        actual=pixels[i*32+16,[8,24],:3];expected=gpu[16,[8,24],:3]
        error=float(np.max(np.abs(actual-expected)))
        rows.append({'case':name,'mode':mode,'max_abs_error':error})
        assert error<2e-6,(name,actual.tolist(),expected.tolist(),error)
    (OUT/'blender-native-makeup-audit.json').write_text(json.dumps({'cases':rows,
        'native_dxbc_vs_blender_nodes':True,'max_abs_error':max(r['max_abs_error'] for r in rows),
        'customer_face_geometry_used':False,'full_game_appearance_verified':False},indent=2),'utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'原生妆容运算节点.blend'))
    print('BLENDER_NATIVE_MAKEUP_CHECK_PASS',rows,flush=True)


if __name__=='__main__':main()
