"""Evaluate serialized star rule intervals for exact client preview group values."""
from pathlib import Path
import csv
import json
import math
import struct
import sys

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'artifacts/game-research/test-stars-20261103'
OUT=BASE/'blender'
RULE_FILES={'hero':'ch_f_japan_yaodaoji_lv_ss2_rule','hair':'ch_f_japan_yaodaoji_hair_lv_s16_rule','weapon':'wp_blade_saiboss_rule'}


def srgb_linear(v):return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4


def color32(value,gamma):
    rgba=[((value>>(i*8))&255)/255 for i in range(4)]
    return [srgb_linear(v) if gamma and i<3 else v for i,v in enumerate(rgba)]


def evaluate(rule,values,dimensions):
    packed=sum(int(value)*10**dimension['digitRange']['x'] for value,dimension in zip(values,dimensions))
    interval=rule['ruleIndexRange'];number=(packed//10**interval['x'])%10**(interval['y']-interval['x']+1)
    found=[s for s in rule['subRules'] if s['subRuleStartNumber']<=number<=s['subRuleEndNumber']]
    if len(found)!=1:return {'status':'unresolved_interval','input':number,'matches':len(found)}
    s=found[0];ptype=s['paramType'];mode=s['interpolation'];start,end=s['subRuleStartNumber'],s['subRuleEndNumber']
    if mode not in [0,1]:return {'status':'unresolved_interpolation','input':number,'mode':mode}
    factor=(number-start)/(end-start) if mode==1 and end>start else 0
    if ptype==0:value=bool(s['booleanValue'])
    elif ptype==5:
        a=color32(s['color32StartValue']['rgba'],s['gamma']);b=color32(s['color32EndValue']['rgba'],s['gamma']);value=[x+(y-x)*factor for x,y in zip(a,b)]
    else:
        widths={1:1,2:2,3:3,4:4,6:4}
        if ptype not in widths:return {'status':'unresolved_parameter_type','input':number,'type':ptype}
        a=[s['vectorStartValue'][k] for k in 'xyzw'][:widths[ptype]];b=[s['vectorEndValue'][k] for k in 'xyzw'][:widths[ptype]]
        value=[x+(y-x)*factor for x,y in zip(a,b)]
        if ptype==1:value=value[0]
    numbers=value if isinstance(value,list) else [value]
    assert all(math.isfinite(float(v)) for v in numbers)
    return {'status':'evaluated','input':number,'subrule_range':[start,end],'param_type':ptype,'interpolation':mode,'value':value}


def main():
    sys.stdout.reconfigure(encoding='utf-8');OUT.mkdir(exist_ok=True)
    rows=json.loads((BASE/'configs/all-rows.json').read_text('utf-8'));data=(BASE/'configs/decoded/RareSkinPreview.ddbl').read_bytes()
    presets=[]
    for r in rows:
        if r['table']!='RareSkinPreview_RareSkinPreview' or r['id']<100113:continue
        raw=data[r['offset']:r['offset']+r['bytes']];ident,rare=struct.unpack_from('<II',raw);assert raw[8]==1
        count=struct.unpack_from('<I',raw,9)[0];assert len(raw)==13+count*4
        values=list(struct.unpack_from('<'+'I'*count,raw,13));kind='hero' if rare==1033 else 'weapon';assert count==(4 if kind=='hero' else 3)
        presets.append({'preview_id':ident,'rare_id':rare,'kind':kind,'values':values,'display':' / '.join(map(str,values)),'source_row_sha256':r['sha256']})
    result={'presets':presets,'rules':{},'evaluated':{},'limits':['Rule digits use the observed low-position decimal slice convention; group arrays are displayed explicitly rather than inventing a final UI serial number.','Subrule interpolation 1 is interpreted as endpoint-linear; numeric decal IDs are retained but their shader atlas implementation is not yet ported.','Reference combination and game-specific shader slot semantics remain separate from these raw rule values.']}
    csvrows=[]
    for kind,stem in RULE_FILES.items():
        rules=json.loads((BASE/'assets'/(stem+'.json')).read_text('utf-8'));result['rules'][kind]=rules
        for p in presets:
            if (kind=='weapon')!=(p['kind']=='weapon'):continue
            key=f'{kind}_{p["preview_id"]}';groups=[]
            for gi,g in enumerate(rules['ruleGroups']):
                group={'name':g['groupName'],'index':gi,'rules':[]}
                for ri,rule in enumerate(g['ruleDatas']):
                    value=evaluate(rule,p['values'],rules['dimensionIdConfigs']);entry={'name':rule['ruleName'],'index':ri,**value};group['rules'].append(entry)
                    csvrows.append({'对象':kind,'预览ID':p['preview_id'],'星格数值':p['display'],'规则组':g['groupName'],'规则':rule['ruleName'],'输入分段数值':value['input'],'状态':value['status'],'数值':json.dumps(value.get('value'),ensure_ascii=False),'来源区间':str(value.get('subrule_range'))})
                groups.append(group)
            result['evaluated'][key]={'preset':p,'groups':groups}
    (OUT/'star-parameters.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),'utf-8')
    with (OUT/'谪星数值与材质参数.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(csvrows[0]));writer.writeheader();writer.writerows(csvrows)
    summary={'presets':presets,'rules':{k:sum(len(g['ruleDatas']) for g in v['ruleGroups']) for k,v in result['rules'].items()},'evaluated_parameter_rows':len(csvrows),'unresolved':sum(r['状态']!='evaluated' for r in csvrows)}
    (OUT/'parameter-audit.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
