import bpy,json
from pathlib import Path
import tn_star_viewer as ui
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';m=bpy.data.materials['ExtraSkin | ch_m_taotie_body_lv_ss0_ui'];n=m.node_tree.nodes;l=m.node_tree.links;bs=next(n for n in n if n.type=='BSDF_PRINCIPLED')
for key,value in [('Metallic',0),('Roughness',.48),('Coat Weight',.04),('Specular IOR Level',.28)]:
    for link in list(bs.inputs[key].links):l.remove(link)
    bs.inputs[key].default_value=value
scene=bpy.data.scenes[ui.SCENES['hero']];scene.tnstar_carrier_pose='DEFAULT';ui.apply_values(scene)
print(json.dumps({'hero_values':[int(bpy.data.objects['星格数值 | hero'][x]) for x in ui.LABELS['hero']],'pose':scene.tnstar_carrier_pose,'visible_carrier_particles':[(o.name,o.get('tnstar_source_name')) for o in scene.objects if o.get('tnstar_family')=='carrier' and o.get('tnstar_particle') and not o.hide_render]},ensure_ascii=False))
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
