"""Compare all raw rules to the actual pre-fix material consumers, dimension by dimension."""
import json,sys
from pathlib import Path
from blender_star_parameters import evaluate
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
data=json.loads((OUT/'star-parameters.json').read_text('utf-8'))
live=json.loads((OUT/'live-parameter-audit-before.json').read_text('utf-8'))
labels={'hero':['颜色','妆发','载机','超频炽光'],'weapon':['颜色','刃光','超载锋芒']}
mapped=set()
unmatched=[]
for m in live['materials']:
    kind=m['kind'];rules=data['rules'][kind]
    group=next((a for a in rules['shaderApplyGroups'] if a['materialGroupName']==m['application_group']),None)
    for node in m['nodes']:
        if not node['links']:continue
        candidates=[]
        if group:
            for p in group['propertyConfigs']:
                gi,ri=p['logicRuleIndex']['x'],p['logicRuleIndex']['y']
                if rules['ruleGroups'][gi]['ruleDatas'][ri]['ruleName']==node['name'][6:]:candidates.append((kind,gi,ri))
        if len(set(candidates))==1:mapped.add(candidates[0])
        else:unmatched.append({'material':m['name'],'node':node['name'],'matches':candidates})
mapped.add(('hero',1,1)) # Existing source-bound waist visibility rule.

def rule_values(kind,values):
    return {(k,gi,ri):evaluate(r,values,d['dimensionIdConfigs'])['value'] for k,d in data['rules'].items() if (k=='weapon')==(kind=='weapon') for gi,g in enumerate(d['ruleGroups']) for ri,r in enumerate(g['ruleDatas'])}

report={'mapped_unique_rules_before':len(mapped),'total_rules':685,'unmatched_nodes':unmatched,'dimensions':{}}
for kind,names in labels.items():
    current=live['scenes'][kind]['entered'];raw=rule_values(kind,current);dimensions=[]
    for di,label in enumerate(names):
        dr=data['rules'][kind]['dimensionIdConfigs'][di]['digitRange']
        ids=[key for key in raw if not (data['rules'][key[0]]['ruleGroups'][key[1]]['ruleDatas'][key[2]]['ruleIndexRange']['y']<dr['x'] or data['rules'][key[0]]['ruleGroups'][key[1]]['ruleDatas'][key[2]]['ruleIndexRange']['x']>dr['y'])]
        # Constants formally read a digit but their results need not vary; disclose that distinction.
        adjacent=current.copy();adjacent[di]=1-current[di] if di==len(names)-1 else min(current[di]+1,10**(dr['y']-dr['x']+1)-1)
        other=rule_values(kind,adjacent);changed=[key for key in raw if raw[key]!=other[key]]
        probe=current.copy();probe[di]=0 if current[di] else (1 if di==len(names)-1 else 999)
        far=rule_values(kind,probe);far_changed=[key for key in raw if raw[key]!=far[key]]
        dimensions.append({'dimension':label,'current':current[di],'raw_rule_dependencies':len(ids),'mapped_dependencies':len(set(ids)&mapped),'adjacent':adjacent[di],'raw_changes_to_adjacent':len(changed),'mapped_changes_to_adjacent':len(set(changed)&mapped),'probe':probe[di],'raw_changes_to_probe':len(far_changed),'mapped_changes_to_probe':len(set(far_changed)&mapped)})
    report['dimensions'][kind]=dimensions
(OUT/'parameter-coverage-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
sys.stdout.reconfigure(encoding='utf-8');print(json.dumps(report,ensure_ascii=False))
