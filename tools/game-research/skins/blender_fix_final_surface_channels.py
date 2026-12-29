import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';sources=[json.loads((OUT/'source/features/compiled-features.json').read_text('utf8')),json.loads((OUT/'source/extra-skins/assets.json').read_text('utf8'))]
def mathn(n,op,a,b):
    q=n.new('ShaderNodeMath');q.operation=op
    for s,v in zip(q.inputs,[a,b]):
        if hasattr(v,'node'):n.id_data.links.new(v,s)
        else:s.default_value=v
    return q.outputs[0]
def mul(n,a,color):
    q=n.new('ShaderNodeMixRGB');q.blend_type='MULTIPLY';q.inputs[0].default_value=1;n.id_data.links.new(a,q.inputs[1]);q.inputs[2].default_value=tuple(color);return q.outputs[0]
fixed=[]
for m in bpy.data.materials:
    key=m.get('tnextra_source_material') or m.get('tnstar_source_material');d=next((s['materials'][key] for s in sources if key in s['materials']),None)
    if not d or not m.use_nodes:continue
    n=m.node_tree.nodes;l=m.node_tree.links;bs=next((x for x in n if x.type=='BSDF_PRINCIPLED'),None)
    if d['name']=='ch_m_taotie_body_lv_ss0_ui' and bs:
        em=n.get('ExtraTex::_EmissionMap');sep=n.new('ShaderNodeSeparateColor');l.new(em.outputs['Color'],sep.inputs[0]);l.new(mul(n,sep.outputs[0],d['colors']['_EmissionColor']),bs.inputs['Emission Color']);bs.inputs['Emission Strength'].default_value=.025
        fixed.append('yunqing skin packed red emission mask')
    if d['name']=='wp_chainsword_bingjian_01_ui' and bs:bs.inputs['Emission Strength'].default_value=.45
    mix=next((x for x in n if x.type=='MIX_SHADER'),None);emission=next((x for x in n if x.type=='EMISSION'),None);transparent=next((x for x in n if x.type=='BSDF_TRANSPARENT'),None)
    if not mix or not emission or not transparent:continue
    props=d['colors'];alpha=props.get('_MainTexColor',props.get('_MainColor',[1,1,1,1]))[3]*props.get('_GeneralTintColor',[1,1,1,1])[3]
    opacity=mix.inputs[0].links[0].from_socket if mix.inputs[0].is_linked else mix.inputs[0].default_value
    if alpha!=1:opacity=mathn(n,'MULTIPLY',opacity,alpha);l.new(opacity,mix.inputs[0]);fixed.append(d['name']+' source alpha')
    if d['floats'].get('_DstBlend')==1 and d['floats'].get('_SrcBlend')==1:
        strength=emission.inputs['Strength'].links[0].from_socket if emission.inputs['Strength'].is_linked else emission.inputs['Strength'].default_value;l.new(mathn(n,'MULTIPLY',opacity,strength),emission.inputs['Strength']);add=n.new('ShaderNodeAddShader');l.new(transparent.outputs[0],add.inputs[0]);l.new(emission.outputs[0],add.inputs[1]);output=next(x for x in n if x.type=='OUTPUT_MATERIAL');l.new(add.outputs[0],output.inputs['Surface']);m['source_additive_restored']=True;fixed.append(d['name']+' additive')
bpy.ops.file.pack_all();window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'material_corrections':len(fixed)}))
