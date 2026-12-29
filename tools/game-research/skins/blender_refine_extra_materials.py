"""Connect source UV1 skin emission and recovered crystal channel semantics."""
import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';src=json.loads((OUT/'source/extra-skins/assets.json').read_text('utf8'))
def mathn(nodes,op,a,b=0):
    n=nodes.new('ShaderNodeMath');n.operation=op
    for s,v in zip(n.inputs,[a,b]):
        if hasattr(v,'node'):nodes.id_data.links.new(v,s)
        else:s.default_value=v
    return n.outputs[0]
def mul(nodes,a,b):
    n=nodes.new('ShaderNodeMixRGB');n.blend_type='MULTIPLY';n.inputs[0].default_value=1
    for s,v in zip(n.inputs[1:],[a,b]):
        if hasattr(v,'node'):nodes.id_data.links.new(v,s)
        elif isinstance(v,(int,float)):s.default_value=(v,v,v,1)
        else:s.default_value=tuple(v)
    return n.outputs[0]
def add(nodes,a,b):
    n=nodes.new('ShaderNodeMixRGB');n.blend_type='ADD';n.inputs[0].default_value=1;nodes.id_data.links.new(a,n.inputs[1]);nodes.id_data.links.new(b,n.inputs[2]);return n.outputs[0]
for m in bpy.data.materials:
    key=m.get('tnextra_source_material')
    if key not in src['materials'] or not m.use_nodes:continue
    d=src['materials'][key];name=d['name'];n=m.node_tree.nodes;l=m.node_tree.links;bs=next((x for x in n if x.type=='BSDF_PRINCIPLED'),None)
    if bs is None:continue
    if name=='ch_m_taotie_body_lv_ss0_ui':
        em=n.get('ExtraTex::_EmissionMap');uv=n.new('ShaderNodeUVMap');uv.uv_map='SourceUV1'
        if em:l.new(uv.outputs[0],em.inputs[0]);bs.inputs['Emission Strength'].default_value=.02
        blend=n.new('ShaderNodeTexImage');blend.image=bpy.data.images.load(src['textures'][d['textures']['_BlendColorTex']]['file'],check_existing=True);blend.image.colorspace_settings.name='sRGB';l.new(uv.outputs[0],blend.inputs[0]);bs.inputs['Subsurface Weight'].default_value=.08;bs.inputs['Subsurface Radius'].default_value=(.06,.03,.02)
    if name!='wp_chainsword_bingjian_01_ui':continue
    for link in list(bs.inputs['Emission Color'].links):l.remove(link)
    def tex(role,color=False):
        x=n.new('ShaderNodeTexImage');x.image=bpy.data.images.load(src['textures'][d['textures'][role]]['file'],check_existing=False);x.image.colorspace_settings.name='sRGB' if color else 'Non-Color';return x
    normal=n.get('ExtraTex::_NormalSpecMap');ns=n.new('ShaderNodeSeparateColor');l.new(normal.outputs['Color'],ns.inputs[0]);l.new(ns.outputs[2],bs.inputs['Metallic']);rough=mathn(n,'SUBTRACT',1,mathn(n,'MULTIPLY',mathn(n,'SUBTRACT',1,normal.outputs['Alpha']),d['floats']['_GlossMapScale']));l.new(rough,bs.inputs['Roughness']);bs.inputs['Transmission Weight'].default_value=.18;bs.inputs['Coat Weight'].default_value=.35
    gem=tex('_GemParamMap');gs=n.new('ShaderNodeSeparateColor');l.new(gem.outputs['Color'],gs.inputs[0]);geo=n.new('ShaderNodeNewGeometry');dot=n.new('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT';l.new(geo.outputs['Normal'],dot.inputs[0]);l.new(geo.outputs['Incoming'],dot.inputs[1]);ndv=mathn(n,'ABSOLUTE',dot.outputs['Value'])
    matcap=tex('_SpecMatcap',True);transform=n.new('ShaderNodeVectorTransform');transform.vector_type='NORMAL';transform.convert_from='WORLD';transform.convert_to='CAMERA';l.new(geo.outputs['Normal'],transform.inputs[0]);scale=n.new('ShaderNodeVectorMath');scale.operation='MULTIPLY_ADD';scale.inputs[1].default_value=(.5,.5,.5);scale.inputs[2].default_value=(.5,.5,.5);l.new(transform.outputs[0],scale.inputs[0]);l.new(scale.outputs[0],matcap.inputs[0]);shine=mul(n,matcap.outputs['Color'],mathn(n,'MULTIPLY',gs.outputs[2],d['floats']['_SpecMatcapStr']))
    volume=tex('_VolumeTexture',True);vcolor=mul(n,volume.outputs['Color'],d['colors']['_VolumeColor']);weight=mathn(n,'MULTIPLY',volume.outputs['Alpha'],mathn(n,'MULTIPLY',gem.outputs['Alpha'],mathn(n,'MAXIMUM',0,mathn(n,'SUBTRACT',ndv,d['floats']['_VolumeShrinkStrength']))));vcolor=mul(n,vcolor,weight)
    absorption=mathn(n,'EXPONENT',mathn(n,'MULTIPLY',gs.outputs[0],-d['floats']['_ScatterAbsorbtion']));rim=mathn(n,'MULTIPLY',absorption,mathn(n,'POWER',mathn(n,'SUBTRACT',1,ndv),d['floats']['_DirectScatterPower']));scatter=mul(n,d['colors']['_ScatterColor'],mathn(n,'MULTIPLY',rim,d['floats']['_ScatterRim']));l.new(add(n,shine,add(n,vcolor,scatter)),bs.inputs['Emission Color']);bs.inputs['Emission Strength'].default_value=.1
bpy.ops.file.pack_all();window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'skin_emission_uv':'SourceUV1','chain_material':'NormalSpec RG/B/A, Gem RGBA, source matcap, volume and scattering'}))
