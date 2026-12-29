import bpy,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
import tn_star_viewer as ui
report={'file':bpy.data.filepath,'scenes':{},'materials':[]}
for kind,name in ui.SCENES.items():
    scene=bpy.data.scenes[name]
    report['scenes'][kind]={'entered':[int(bpy.data.objects['星格数值 | '+kind][k]) for k in ui.LABELS[kind]],'last_applied':scene.get('星格数值'),'preview_id':scene.get('客户端预览ID')}
for mat in bpy.data.materials:
    if not mat.get('rule_kind'):continue
    nodes=[]
    for n in mat.node_tree.nodes:
        if n.name.startswith('Star::'):
            v=n.outputs[0].default_value
            nodes.append({'name':n.name,'value':list(v) if hasattr(v,'__iter__') else v,'links':[{'node':l.to_node.name,'input':l.to_socket.name} for l in n.outputs[0].links]})
    report['materials'].append({'name':mat.name,'kind':mat.get('rule_kind'),'renderer':mat.get('source_renderer'),'application_group':mat.get('source_apply_group'),'selected_group':mat.get('source_rule_group_index'),'nodes':nodes,'image_nodes':[{'name':n.name,'image':n.image.name if n.image else None} for n in mat.node_tree.nodes if n.type=='TEX_IMAGE']})
(OUT/'live-parameter-audit-before.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({'file':report['file'],'scenes':report['scenes'],'materials':[{k:v for k,v in m.items() if k not in ['nodes','image_nodes']}|{'parameter_nodes':len(m['nodes']),'node_names':[n['name'] for n in m['nodes']]} for m in report['materials']]},ensure_ascii=False))
