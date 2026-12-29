"""Locate noncommuting source rotations; never choose an order from a photo."""
import itertools
import json
from pathlib import Path

import numpy as np

from native_face_schema import FACE,geometry_bindings,presets,hero_layout
from compile_star_face_geometry import quat_mul
from native_shader_probe import OUT


def angle(q):
    q=np.asarray(q,dtype=float);q/=np.linalg.norm(q)
    return float(np.degrees(2*np.arccos(np.clip(abs(q[3]),0,1))))


def main():
    a=next(iter(json.loads((FACE/'ch_f_avatar_data.json').read_text('utf8')).values()))['tree']
    bindings=geometry_bindings(a);controls={c['controlID']:c for c in a['m_FaceControls']}
    influence={}
    for ident,(cid,axis) in bindings.items():
        for polarity,point in [(-1,'minPoint'),(1,'maxPoint')]:
            for pose in controls[cid]['xyz'[axis]+'Axis'][point]['bonePoses']:
                q=[pose['localRotation'][k] for k in 'xyzw']
                if angle(q)<.001:continue  # source serialization noise, not a control rotation
                influence.setdefault(pose['boneIndex'],[]).append({'id':ident,'control':cid,'axis':axis,'polarity':polarity,'q':q})
    pairs=[]
    for bone,terms in influence.items():
        for left,right in itertools.combinations(terms,2):
            if left['id']==right['id']:continue
            q1=quat_mul(left['q'],right['q']);q2=quat_mul(right['q'],left['q'])
            delta=quat_mul(q1,[-q2[0],-q2[1],-q2[2],q2[3]])
            difference=angle(delta)
            if difference<.001:continue
            pairs.append({'bone':a['m_AvatarBones'][bone]['m_Name'],'left':left,'right':right,
                          'order_difference_degrees':difference,
                          'same_control_different_axes':left['control']==right['control']})
    pairs.sort(key=lambda x:x['order_difference_degrees'],reverse=True)
    ids=hero_layout();base=next(p for p in presets() if p['name']=='female_asian_onmyoji')
    neutral=list(base['quantized'])
    for ident in bindings:
        i=ids.index(ident);neutral[2*i:2*i+2]=[50,50]
    choices=[]
    for same in [True,False]:
        focused=[p for p in pairs if any(name in p['bone'] for name in ['Yan','Zui','Jaw'])]
        match=next((p for p in focused if p['same_control_different_axes']==same),None)
        if match is None:match=next((p for p in pairs if p['same_control_different_axes']==same),None)
        if match:choices.append(match)
    cases=[]
    for i,pair in enumerate(choices):
        for which in [('left',),('right',),('left','right')]:
            q=list(neutral);overrides={}
            for label in which:
                term=pair[label];value=0 if term['polarity']<0 else 100;index=ids.index(term['id']);q[2*index:2*index+2]=[value,value];overrides[term['id']]=value
            cases.append({'name':f'order-pair-{i}-'+ '-'.join(which),'overrides':overrides,'packet':[1000001,4]+q,
                          'distinguishes':pair})
    report={'noncommuting_source_endpoint_pairs':len(pairs),'bones_with_rotation_controls':len(influence),
            'most_discriminating_cases':cases,'top_pairs':pairs[:30],
            'native_order_selected':False,'manually_adjusted_vertices':False,
            'scope':'noncommutation under additive local TRS solver; native solver algorithm/order remains unverified',
            'fixtures_are_importable_game_images':False}
    (OUT/'bone-order-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    print('BONE_ORDER_DIAGNOSTICS_READY',len(pairs),'NONCOMMUTING_ENDPOINT_PAIRS',len(cases),'MINIMAL_CASES')


if __name__=='__main__':main()
