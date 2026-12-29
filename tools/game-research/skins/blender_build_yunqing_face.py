import bpy,json,numpy as np
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';src=json.loads((OUT/'source/extra-skins/face/face.json').read_text('utf8'));scene=bpy.data.scenes['云庆_神品预览'];collection=bpy.data.collections['TN | 新增皮肤 | yunqing'];offset=np.array(scene['tnextra_offset']);params=src['parameters']
for ob in list(collection.objects):
    if ob.get('tnextra_face'):bpy.data.objects.remove(ob,do_unlink=True)
def image(key,color=False):
    im=bpy.data.images.load(src['textures'][key]['file'],check_existing=False);im.name='YunqingFace | '+src['textures'][key]['name'];im.colorspace_settings.name='sRGB' if color else 'Non-Color';return im
def mathn(n,op,a,b=0):
    q=n.new('ShaderNodeMath');q.operation=op
    for s,v in zip(q.inputs,[a,b]):
        if hasattr(v,'node'):n.id_data.links.new(v,s)
        else:s.default_value=v
    return q.outputs[0]
for part in src['parts']:
    original=src['materials'][part['materials'][0]];m=bpy.data.materials.new('YunqingFace | '+part['name']);m.use_nodes=True;n=m.node_tree.nodes;n.clear();l=m.node_tree.links;bs=n.new('ShaderNodeBsdfPrincipled');out=n.new('ShaderNodeOutputMaterial');l.new(bs.outputs[0],out.inputs[0]);uv=n.new('ShaderNodeTexCoord')
    def tex(key,color=False,vector=None):
        t=n.new('ShaderNodeTexImage');t.image=image(key,color);l.new(vector or uv.outputs['UV'],t.inputs[0]);return t
    main=tex(original['textures']['_MainTex'],True);l.new(main.outputs['Color'],bs.inputs['Base Color']);bs.inputs['Roughness'].default_value=.48
    if part['name'].startswith('eyelash'):l.new(main.outputs['Alpha'],bs.inputs['Alpha']);bs.inputs['Base Color'].default_value=(.035,.02,.018,1)
    elif part['name'].startswith('eyes'):
        radius=original['floats']['_IrisDail'];separate=n.new('ShaderNodeSeparateXYZ');l.new(uv.outputs['UV'],separate.inputs[0]);dx=mathn(n,'SUBTRACT',separate.outputs[0],.5);dy=mathn(n,'SUBTRACT',separate.outputs[1],.5);dist=mathn(n,'ADD',mathn(n,'MULTIPLY',dx,dx),mathn(n,'MULTIPLY',dy,dy));mask=mathn(n,'LESS_THAN',dist,radius**2);vec=n.new('ShaderNodeCombineXYZ');l.new(mathn(n,'ADD',mathn(n,'DIVIDE',dx,2*radius),.5),vec.inputs[0]);l.new(mathn(n,'ADD',mathn(n,'DIVIDE',dy,2*radius),.5),vec.inputs[1]);iris=tex(original['textures']['_IrisDiffuseTex'],True,vec.outputs[0]);mult=n.new('ShaderNodeMixRGB');mult.blend_type='MULTIPLY';mult.inputs[0].default_value=1;mult.inputs[2].default_value=tuple(params.get(str(i),{'1':.3})['1'] for i in [230204,230205,230206])+(1,);l.new(iris.outputs[0],mult.inputs[1]);mix=n.new('ShaderNodeMixRGB');l.new(mask,mix.inputs[0]);l.new(main.outputs[0],mix.inputs[1]);l.new(mult.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],bs.inputs['Base Color']);bs.inputs['Roughness'].default_value=.14;bs.inputs['Coat Weight'].default_value=.6
    else:bs.inputs['Subsurface Weight'].default_value=.1;bs.inputs['Subsurface Radius'].default_value=(.06,.03,.02)
    if hasattr(m,'surface_render_method'):m.surface_render_method='DITHERED'
    me=bpy.data.meshes.new('YunqingFace | '+part['name']);me.from_pydata((np.array(part['vertices'])+offset).tolist(),[],part['faces']);me.update();me.materials.append(m);layer=me.uv_layers.new(name='SourceUV');layer.data.foreach_set('uv',np.array([part['uvs'][v] for f in part['faces'] for v in f]).ravel())
    for p in me.polygons:p.use_smooth=True
    ob=bpy.data.objects.new('YunqingFace | '+part['name'],me);collection.objects.link(ob);ob['tnextra_face']=True
bpy.ops.file.pack_all();window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'preset':src['preset'],'face_parts':len(src['parts'])}))
