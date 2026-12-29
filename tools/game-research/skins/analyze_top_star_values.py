"""Compare decoded appearance outputs within top-quality star bands; no price model."""
from pathlib import Path
import json,sys,hashlib
from blender_star_parameters import evaluate
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103';OUT=BASE/'blender/top-star-analysis';OUT.mkdir(exist_ok=True)
rules={kind:json.loads((BASE/'assets'/name).read_text('utf8')) for kind,name in [('hero','ch_f_japan_yaodaoji_lv_ss2_rule.json'),('hair','ch_f_japan_yaodaoji_hair_lv_s16_rule.json')]}
def values(seed):
    return {kind:{g['groupName']+'/'+r['ruleName']:evaluate(r,seed,data['dimensionIdConfigs'])['value'] for g in data['ruleGroups'] for r in g['ruleDatas']} for kind,data in rules.items()}
def signature(data):return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
report={'source':'current extracted test-server rules','bands':rules['hero']['dimensionIdConfigs'],'dimensions':[],'candidates':[],'limits':['Output grouping includes decoded rule values, not a proof of equal in-game pixels.','No per-number probability or completed-sale price data has been established.']}
for dim,start in [(0,950),(1,950),(2,900)]:
    groups={}
    for number in range(start,1000):
        seed=[975,975,975,1];seed[dim]=number;digest=signature(values(seed));groups.setdefault(digest,[]).append(number)
    report['dimensions'].append({'dimension':dim,'distinct_rule_outputs':len(groups),'equal_output_groups':list(groups.values())})
for seed in [[950,950,900,1],[975,975,975,1],[984,984,900,1],[985,985,950,1],[998,998,998,1],[999,999,999,1]]:
    output=values(seed);selected={k:{n:v for n,v in d.items() if any(w in n for w in ['索引','显隐','是否','颜色类型'])} for k,d in output.items()};report['candidates'].append({'values':seed,'signature':signature(output),'selected':selected})
(OUT/'top-value-comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8');print(json.dumps({k:v for k,v in report.items() if k not in ['bands']},ensure_ascii=False,indent=2))
