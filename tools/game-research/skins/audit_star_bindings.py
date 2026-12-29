"""Inventory real rule-to-shader bindings without assuming a single group per material."""
import json
import sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
data=json.loads((OUT/'star-parameters.json').read_text('utf-8'))
source=json.loads((OUT/'source/scene-data.json').read_text('utf-8'))
report={}
for kind,rules in data['rules'].items():
    groups=[]
    for gi,g in enumerate(rules['ruleGroups']):
        groups.append({'index':gi,'name':g['groupName'],'count':len(g['ruleDatas']),'digit_ranges':dict(Counter(str(r['ruleIndexRange']) for r in g['ruleDatas'])),'examples':[r['ruleName'] for r in g['ruleDatas'][:8]]})
    applications=[]
    for ai,group in enumerate(rules['shaderApplyGroups']):
        application={'index':ai,'name':group['materialGroupName'],'groups':dict(Counter(str(p['logicRuleIndex']['x']) for p in group['propertyConfigs'])),'properties':group['propertyConfigs']}
        applications.append(application)
    report[kind]={'groups':groups,'application_groups':applications,'other_keys':{k:(len(v) if isinstance(v,list) else v) for k,v in rules.items() if k not in ['ruleGroups','shaderApplyGroups']}}
(OUT/'rule-binding-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
sys.stdout.reconfigure(encoding='utf-8')
for k,v in report.items():
    print(k,json.dumps({'groups':v['groups'],'applications':[{x:y for x,y in a.items() if x!='properties'} for a in v['application_groups']],'other_keys':v['other_keys']},ensure_ascii=False))
