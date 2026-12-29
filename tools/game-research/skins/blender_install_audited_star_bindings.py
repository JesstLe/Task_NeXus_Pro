"""Annotate every actual material input with its exact source application entry."""
import bpy,json,base64,zlib,textwrap,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
import tn_star_viewer as ui
parameters=ui.parameters()
report={'nodes':[],'unmatched':[]}
for material in bpy.data.materials:
    kind=material.get('rule_kind')
    if kind not in parameters['rules']:continue
    rules=parameters['rules'][kind]
    group=next((a for a in rules['shaderApplyGroups'] if a['materialGroupName']==material.get('source_apply_group')),None)
    if group is None:continue
    for node in material.node_tree.nodes:
        if not node.name.startswith('Star::'):continue
        matches=[]
        for p in group['propertyConfigs']:
            gi,ri=p['logicRuleIndex']['x'],p['logicRuleIndex']['y']
            if rules['ruleGroups'][gi]['ruleDatas'][ri]['ruleName']==node.name[6:]:matches.append((gi,ri,p))
        if len(matches)!=1:
            report['unmatched'].append({'material':material.name,'node':node.name,'matches':len(matches)})
            continue
        gi,ri,p=matches[0]
        node['tnstar_rule_kind']=kind
        node['tnstar_rule_group']=gi
        node['tnstar_rule_index']=ri
        node['tnstar_property_name']=p['propertyName']
        node['tnstar_array_index']=p['arrayIndex']
        node['tnstar_property_target']=p['propertyTarget']
        node['tnstar_use_reference']=bool(p['useReference'])
        node['tnstar_source_reference_json']=json.dumps(p['actualRefValue'])
        report['nodes'].append({'material':material.name,'node':node.name,'kind':kind,'group':gi,'rule':ri,'source_reference_used_by_game':bool(p['useReference'])})
assert not report['unmatched']
# Keep the newly located source hair presets as evidence, without pretending that
# merely packaging them implements the game's hair shader and region masks.
hair_configs=[json.loads((OUT/'source/hair-configs'/('hair_custom_data_%02d.json'%i)).read_text('utf-8')) for i in range(1,17)]
payload='\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(hair_configs,ensure_ascii=False).encode('utf-8'))).decode(),100))
text=bpy.data.texts.get('HairPresets.source.json.zlib.b64') or bpy.data.texts.new('HairPresets.source.json.zlib.b64')
text.clear();text.write(payload)
readme=bpy.data.texts.get('使用说明.txt')
if readme:
    readme.clear();readme.write((OUT/'街区漫游使用说明.txt').read_text('utf-8-sig'))
for scene in bpy.data.scenes:
    if ui.project(scene):
        scene.tnstar_auto_apply=True
        ui.apply_values(scene)
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星街区漫游.blend'),compress=True)
report['nodes_count']=len(report['nodes'])
report['unique_rules']=len({(n['kind'],n['group'],n['rule']) for n in report['nodes']})+1
report['hair_source_presets_found']=16
(OUT/'audited-node-bindings.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='nodes'},ensure_ascii=False))
