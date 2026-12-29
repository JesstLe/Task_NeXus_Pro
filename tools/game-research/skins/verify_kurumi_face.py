"""Regression check for untouched (-1) avatar weights and welded skin inputs."""
import json
import numpy as np
from compile_kurumi import OUT, face_geometry

customer=json.loads((OUT/'customer-face.json').read_text('utf8'))
neutral,runtime,_=face_geometry({})
lip,_,_=face_geometry({'130404':customer['parameters']['130404']})
checks=[]
for base,changed,source in zip(neutral,lip,runtime['parts']):
    mesh=source['mesh'];only_base=[]
    for i in range(len(base['vertices'])):
        offset,count=mesh['m_AvatarBoneOffsetCount'][2*i:2*i+2]
        weights=mesh['m_AvatarBoneWeights'][offset:offset+count]
        if all(w['m_BoneIndex']==-1 for w in weights):only_base.append(i)
    if only_base:
        a,b=np.array(base['vertices']),np.array(changed['vertices'])
        error=float(np.max(np.linalg.norm(a[only_base]-b[only_base],axis=1)))
        assert error<1e-10,(base['name'],error)
        checks.append({'part':base['name'],'untouched_vertices':len(only_base),'lower_lip_parameter_error_m':error})
compiled=json.loads((OUT/'compiled.json').read_text('utf8'))
assert compiled['face_body_join']['matched_boundary_vertices']==66
assert compiled['face_body_join']['rest_seam_max_error_m']<1e-10
assert checks
report={'sentinel_regression_checks':checks,'face_body_join':compiled['face_body_join']}
(OUT/'face-regression-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print(json.dumps(report,ensure_ascii=False))
