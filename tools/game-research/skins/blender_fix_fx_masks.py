"""Honor source RGBA mask selectors; no opaque billboard backgrounds."""
import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
source=json.loads((OUT/'source/features/compiled-features.json').read_text('utf8'))
fixed=[]
for material in bpy.data.materials:
    key=material.get('tnstar_source_material')
    if key not in source['materials'] or not material.use_nodes:continue
    data=source['materials'][key];nodes=material.node_tree.nodes;links=material.node_tree.links
    for node in list(nodes):
        if node.type!='TEX_IMAGE' or not node.name.startswith('SourceTex::'):continue
        role=node.name.split('::',1)[1];weights=data['colors'].get(role+'ChannelMask')
        if weights is None:continue
        weights=[float(v) for v in weights]
        if not any(weights):continue
        targets=[link.to_node for link in list(node.outputs['Color'].links) if link.to_node.type=='RGBTOBW']
        for target in targets:
            destinations=[link.to_socket for link in list(target.outputs[0].links)]
            separate=nodes.new('ShaderNodeSeparateColor');links.new(node.outputs['Color'],separate.inputs[0]);channels=[separate.outputs[0],separate.outputs[1],separate.outputs[2],node.outputs['Alpha']];out=None
            for weight,channel in zip(weights,channels):
                if weight==0:continue
                if weight==1:part=channel
                else:
                    multiply=nodes.new('ShaderNodeMath');multiply.operation='MULTIPLY';multiply.inputs[1].default_value=weight;links.new(channel,multiply.inputs[0]);part=multiply.outputs[0]
                if out is None:out=part
                else:
                    add=nodes.new('ShaderNodeMath');add.operation='ADD';links.new(out,add.inputs[0]);links.new(part,add.inputs[1]);out=add.outputs[0]
            for socket in destinations:links.new(out,socket)
            nodes.remove(target);fixed.append((material.name,role,weights))
    # Mesh-bound hair emission has HDR tint values in its source star rules.
    # A photographic exposure conversion must not wash out the entire hairstyle.
    for node in nodes:
        if node.type=='EMISSION':node.inputs['Strength'].default_value=.08 if 'Layer0MainTex' in data['textures'] or '_Layer0MainTex' in data['textures'] else .18
import tn_star_viewer as ui
for scene in bpy.data.scenes:
    if ui.project(scene):ui.apply_values(scene)
bpy.ops.file.pack_all();window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
(OUT/'fx-mask-fix-audit.json').write_text(json.dumps(fixed,ensure_ascii=False,indent=2),'utf8')
print(json.dumps({'mask_selectors_fixed':len(fixed),'materials':sorted({x[0] for x in fixed})},ensure_ascii=False))
