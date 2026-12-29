"""View-dependent native iris UV node group, with direct DXBC numeric checks."""
from pathlib import Path
import json
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from blender_native_makeup_group import build_group as build_makeup,layout_group

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s/native-face/offline-20261110'


def build_group():
    g=bpy.data.node_groups.new('GameNativeEyeUV | DXBC8','ShaderNodeTree')
    g['source']='lx22standardcharactereye ForwardLit pixel program 8'
    g['scope']='nonzero iris diameter, nonzero radial coordinate; native BRDF and host vertex binding excluded'
    for name,kind in [('Iris UV','NodeSocketVector'),('Edge diameter','NodeSocketFloat')]:
        g.interface.new_socket(name=name,in_out='OUTPUT',socket_type=kind)
    for name,kind in [('UV','NodeSocketVector'),('View','NodeSocketVector'),('Normal','NodeSocketVector'),
                      ('Tangent','NodeSocketVector'),('Bent normal','NodeSocketVector')]:
        g.interface.new_socket(name=name,in_out='INPUT',socket_type=kind)
    for name in ['Diameter L','Diameter R','Pupil L','Pupil R','Side','Depth offset','Parallax depth','IOR']:
        g.interface.new_socket(name=name,in_out='INPUT',socket_type='NodeSocketFloat')
    ns,ls=g.nodes,g.links;ni=ns.new('NodeGroupInput');no=ns.new('NodeGroupOutput');inputs=ni.outputs
    def link(v,s):
        if hasattr(v,'node'):ls.new(v,s)
        else:s.default_value=v
    def m(op,a,b=0):
        n=ns.new('ShaderNodeMath');n.operation=op;link(a,n.inputs[0]);link(b,n.inputs[1]);return n.outputs[0]
    def v(op,a,b=None,scale=None):
        n=ns.new('ShaderNodeVectorMath');n.operation=op;link(a,n.inputs[0])
        if b is not None:link(b,n.inputs[1])
        if scale is not None:link(scale,n.inputs[3])
        return n.outputs['Value'] if op in ['DOT_PRODUCT','LENGTH','DISTANCE'] else n.outputs[0]
    def lerp(a,b,t):return m('ADD',b,m('MULTIPLY',m('SUBTRACT',a,b),t))
    d=lerp(inputs['Diameter L'],inputs['Diameter R'],inputs['Side'])
    p=lerp(inputs['Pupil L'],inputs['Pupil R'],inputs['Side'])
    depth=m('SUBTRACT',1,inputs['Depth offset'])
    layer=m('MULTIPLY',m('ADD',m('MULTIPLY',m('SUBTRACT',1,m('POWER',m('ABSOLUTE',m('MULTIPLY',depth,d)),.3)),.95),.05),inputs['Parallax depth'])
    radius=v('LENGTH',v('SUBTRACT',inputs['UV'],(.5,.5,0)))
    thickness=m('MULTIPLY',m('MAXIMUM',m('SUBTRACT',m('MULTIPLY',m('SUBTRACT',.5,radius),2),m('SUBTRACT',1,m('MULTIPLY',d,depth))),0),layer)
    ndv=v('DOT_PRODUCT',inputs['Normal'],inputs['View'])
    eta=inputs['IOR']
    factor=m('SUBTRACT',m('MULTIPLY',eta,ndv),m('SQRT',m('ADD',1,m('MULTIPLY',m('MULTIPLY',eta,eta),m('SUBTRACT',m('MULTIPLY',ndv,ndv),1)))))
    refracted=v('SUBTRACT',v('SCALE',inputs['Normal'],scale=factor),v('SCALE',inputs['View'],scale=eta))
    vb=v('DOT_PRODUCT',inputs['View'],inputs['Bent normal'])
    displacement=v('SCALE',refracted,scale=m('DIVIDE',thickness,m('ADD',m('MULTIPLY',m('MULTIPLY',vb,vb),.675),.325)))
    tx=v('NORMALIZE',v('SUBTRACT',inputs['Tangent'],v('SCALE',inputs['Bent normal'],scale=v('DOT_PRODUCT',inputs['Tangent'],inputs['Bent normal']))))
    ty=v('CROSS_PRODUCT',inputs['Tangent'],inputs['Bent normal'])
    offset=ns.new('ShaderNodeCombineXYZ');ls.new(v('DOT_PRODUCT',tx,displacement),offset.inputs[0])
    ls.new(m('MULTIPLY',m('SIGN',m('SUBTRACT',inputs['Side'],.5)),v('DOT_PRODUCT',ty,displacement)),offset.inputs[1])
    local=v('SCALE',v('SUBTRACT',v('ADD',inputs['UV'],v('SCALE',offset.outputs[0],scale=d)),(.5,.5,0)),scale=m('DIVIDE',1,d))
    amount=m('MULTIPLY',.5,m('POWER',m('MULTIPLY',2,v('LENGTH',local)),m('ADD',.2,m('MULTIPLY',4.8,p))))
    result=v('ADD',(.5,.5,0),v('SCALE',v('NORMALIZE',local),scale=amount))
    ls.new(result,no.inputs['Iris UV']);ls.new(m('MULTIPLY',d,.95),no.inputs['Edge diameter'])
    layout_group(g)
    return g


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True);makeup=build_makeup();group=build_group()
    scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=1;scene.cycles.use_denoising=False
    scene.world=bpy.data.worlds.new('Black');scene.world.color=(0,0,0)
    names=['angle0-side0-pupil0.03','angle15-side1-pupil0.5','angle40-side0-pupil0.03','angle65-side1-pupil0.03']
    total=len(names);scene.render.resolution_x=8;scene.render.resolution_y=8*total;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_depth='32';scene.render.use_compositing=False
    camera=bpy.data.cameras.new('Numeric test');ob=bpy.data.objects.new('Numeric test',camera);scene.collection.objects.link(ob)
    ob.location=(0,0,3);camera.type='ORTHO';camera.ortho_scale=total;scene.camera=ob
    for i,name in enumerate(names):
        folder=OUT/'eye-gpu-inputs'/name;test=np.frombuffer((folder/'test-view.bin').read_bytes(),dtype='<f4')
        c=np.frombuffer((folder/'cb4.bin').read_bytes(),dtype='<f4').reshape(-1,4)
        mat=bpy.data.materials.new(name);mat.use_nodes=True;ns=mat.node_tree.nodes;ls=mat.node_tree.links;ns.clear()
        g=ns.new('ShaderNodeGroup');g.node_tree=group
        values={'UV':(16.5/32,16.5/32,0),'View':tuple(test[:3]),'Normal':(0,0,1),'Tangent':(1,0,0),'Bent normal':(0,0,1),
                'Diameter L':float(c[4,1]),'Diameter R':float(c[4,2]),'Pupil L':float(c[5,2]),'Pupil R':float(c[6,1]),
                'Side':float(test[3]),'Depth offset':float(c[5,0]),'Parallax depth':float(c[4,0]),'IOR':float(c[4,3])}
        for name2,value in values.items():g.inputs[name2].default_value=value
        sep=ns.new('ShaderNodeSeparateXYZ');ls.new(g.outputs[0],sep.inputs[0]);combined=ns.new('ShaderNodeCombineColor')
        ls.new(sep.outputs[0],combined.inputs[0]);ls.new(sep.outputs[1],combined.inputs[1]);ls.new(g.outputs[1],combined.inputs[2])
        emit=ns.new('ShaderNodeEmission');ls.new(combined.outputs[0],emit.inputs[0]);output=ns.new('ShaderNodeOutputMaterial');ls.new(emit.outputs[0],output.inputs[0])
        bpy.ops.mesh.primitive_plane_add(size=1,location=(0,-total/2+i+.5,0));bpy.context.object.data.materials.append(mat)
    scene.render.filepath=str(OUT/'blender-native-eye-numeric.exr');bpy.ops.render.render(write_still=True)
    im=bpy.data.images.load(scene.render.filepath,check_existing=False);pixels=np.array(im.pixels[:]).reshape(total*8,8,4)
    rows=[]
    for i,name in enumerate(names):
        native=np.frombuffer((OUT/'eye-gpu-inputs'/name/'result.rgba32f').read_bytes(),dtype='<f4').reshape(32,32,4)[16,16,:3]
        actual=pixels[i*8+4,4,:3];error=float(np.max(np.abs(native-actual)))
        assert error<2e-6,(name,error,native,actual)
        rows.append({'case':name,'max_abs_error':error})
    (OUT/'blender-native-eye-audit.json').write_text(json.dumps({'cases':rows,'max_abs_error':max(r['max_abs_error'] for r in rows),
        'original_dxbc_vs_blender_nodes':True,'host_vertex_binding_verified':False},indent=2),'utf8')
    # Keep an appendable library, not only test-scene node groups.
    makeup.use_fake_user=True;group.use_fake_user=True
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'原生材质运算节点.blend'))
    print('BLENDER_NATIVE_EYE_CHECK_PASS',rows,flush=True)


if __name__=='__main__':main()
