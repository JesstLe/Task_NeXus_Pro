import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';src=json.loads((OUT/'source/extra-skins/assets.json').read_text('utf8'));done=[]
for m in bpy.data.materials:
    key=m.get('tnextra_source_material');record=src['materials'].get(key)
    if not record or '_MainTextureNormal' not in record['textures'] or '_GeneralLiquidColor' not in record['colors']:continue
    m.use_nodes=True;n=m.node_tree.nodes;n.clear();l=m.node_tree.links;out=n.new('ShaderNodeOutputMaterial');transparent=n.new('ShaderNodeBsdfTransparent');glass=n.new('ShaderNodeBsdfGlass');glass.inputs['Color'].default_value=tuple(record['colors']['_GeneralLiquidColor']);glass.inputs['IOR'].default_value=1.333;glass.inputs['Roughness'].default_value=record['floats'].get('_GeneralRoughness',.15)
    tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(src['textures'][record['textures']['_MainTextureNormal']]['file'],check_existing=True);tex.image.colorspace_settings.name='Non-Color';normal=n.new('ShaderNodeNormalMap');l.new(tex.outputs['Color'],normal.inputs['Color']);l.new(normal.outputs[0],glass.inputs['Normal']);attr=n.new('ShaderNodeVertexColor');attr.layer_name='FXColor';alpha=n.new('ShaderNodeMath');alpha.operation='MULTIPLY';l.new(tex.outputs['Alpha'],alpha.inputs[0]);l.new(attr.outputs['Alpha'],alpha.inputs[1]);mix=n.new('ShaderNodeMixShader');l.new(alpha.outputs[0],mix.inputs[0]);l.new(transparent.outputs[0],mix.inputs[1]);l.new(glass.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],out.inputs[0]);m.surface_render_method='BLENDED';done.append(record['name'])
source=json.loads((OUT/'source/features/compiled-features.json').read_text('utf8'))
for m in bpy.data.materials:
    record=source['materials'].get(m.get('tnstar_source_material'))
    if not record or record['name'] not in ['fx_ch_f_japan_yaodaoji_lv_ss2_02','fx_ch_f_japan_yaodaoji_lv_ss2_03'] or m.get('tncarrier_exposure_calibrated'):continue
    n=m.node_tree.nodes;l=m.node_tree.links
    for e in list(n):
        if e.type=='EMISSION':
            old=e.inputs['Strength'].links[0].from_socket if e.inputs['Strength'].is_linked else e.inputs['Strength'].default_value;q=n.new('ShaderNodeMath');q.operation='MULTIPLY';q.inputs[1].default_value=.1
            if hasattr(old,'node'):l.new(old,q.inputs[0])
            else:q.inputs[0].default_value=old
            l.new(q.outputs[0],e.inputs['Strength'])
    m['tncarrier_exposure_calibrated']=True
bpy.ops.file.pack_all();window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'liquid_normal_alpha_restored':done,'carrier_emission_exposure':.1}))
