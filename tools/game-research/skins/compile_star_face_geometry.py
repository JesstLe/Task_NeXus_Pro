"""Reconstruct the shipped face rig and apply its bound cosmetic/eye presets."""
import json,sys,math
from pathlib import Path
import numpy as np
from decode_star_face_presets import parse,walk,OUT
from prepare_star_feature_runtime import Graph
import render_test_stars as r

def matrix(value):return np.array([[value['c'+str(c)][v] for c in range(4)] for v in 'xyzw'])
def quat_mul(a,b):
    x,y,z,w=a;X,Y,Z,W=b
    return np.array([w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z])
def qfraction(q,t):
    q=np.array(q,dtype=float);q/=np.linalg.norm(q)
    if q[3]<0:q=-q
    angle=math.acos(max(-1,min(1,q[3])))
    if angle<1e-8:return np.array([0,0,0,1.])
    v=q[:3]/math.sin(angle)*math.sin(angle*t)
    return np.r_[v,math.cos(angle*t)]

def main():
    sys.stdout.reconfigure(encoding='utf-8');avatar=next(iter(json.loads((OUT/'ch_f_avatar_data.json').read_text('utf-8')).values()))['tree'];runtime=json.loads((OUT/'face-runtime.json').read_text('utf-8'));base=json.loads((OUT/'face-base-ss2.json').read_text('utf-8'));presets=json.loads((OUT/'makeup-presets.json').read_text('utf-8'))
    bones=avatar['m_AvatarBones'];parents={child:i for i,b in enumerate(bones) for child in b['m_Children']};head=matrix(avatar['m_HeadBoneMatrix']);bind=np.array([matrix(m) for m in avatar['m_AvatarBoneBindPoses']]);controls={c['controlID']:c for c in avatar['m_FaceControls']};bindings={}
    for _,fields in walk((OUT/'avatar_face_custom_config_data_archive.bytes').read_bytes()):
        ident=next((v for f,w,v in fields if f==3 and w==0),None);blob=next((v for f,w,v in fields if f==100 and w==2),None)
        if ident is None or blob is None:continue
        inner=parse(blob);cid=next((v for f,w,v in inner if f==2 and w==0),None);axis=next((v for f,w,v in inner if f==3 and w==0),None);name=next((v.decode() for f,w,v in inner if f==1 and w==2),'')
        if cid in controls and controls[cid]['name']==name and axis in (0,1,2):bindings[ident]=(cid,axis)
    def transforms(values):
        positions=np.array([list(b['m_BindLocalPosition'].values()) for b in bones]);scales=np.array([list(b['m_BindLocalScale'].values()) for b in bones]);rotations=np.array([[b['m_BindLocalRotation']['value'][k] for k in 'xyzw'] for b in bones])
        for ident,(cid,axis) in sorted(bindings.items()):
            pair=values.get(str(ident))
            if pair is None:continue
            ctl=controls[cid]['xyz'[axis]+'Axis']
            if not ctl['enabled']:continue
            for point,label in [(ctl['minPoint'],-1),(ctl['maxPoint'],1)]:
                for pose in point['bonePoses']:
                    i=pose['boneIndex'];side='2' if bones[i]['m_BoneSide']==2 else '1';value=max(-1,min(1,pair.get(side,pair['1'])))
                    if value*label<=0:continue
                    weight=abs(value);positions[i]+=np.array(list(pose['localPosition'].values()))*weight;scales[i]+=np.array(list(pose['localScale'].values()))*weight
                    rotations[i]=quat_mul(rotations[i],qfraction([pose['localRotation'][k] for k in 'xyzw'],weight))
        matrices={}
        def bone(i):
            if i not in matrices:
                tree={'m_LocalPosition':dict(zip('xyz',positions[i])),'m_LocalScale':dict(zip('xyz',scales[i])),'m_LocalRotation':dict(zip('xyzw',rotations[i]))}
                matrices[i]=(bone(parents[i]) if i in parents else head)@r.trs(tree)
            return matrices[i]
        skin=np.array([bone(i) for i in range(len(bones))])@bind
        # Avatar weights use -1 for the unmodified base vertex. Keep an
        # identity sentinel there instead of indexing the last lower-lip bone.
        return np.concatenate([skin,np.eye(4)[None]],axis=0)
    neutral=transforms({});neutral_error=float(np.max(np.abs(neutral-np.eye(4))))
    assert neutral_error<.002,neutral_error
    g=Graph({'objects':json.loads((OUT/'ch_f_face_ui.json').read_text('utf-8'))});C=np.array([[-1,0,0,0],[0,0,-1,0],[0,1,0,0],[0,0,0,1.]])
    result={'parts':[],'makeup':presets,'base':base,'avatar_controls':len(bindings),'neutral_bind_error':neutral_error}
    all_matrices=[]
    for preset in presets:all_matrices.append(transforms(base|preset['selected_parameters']))
    for part in runtime['parts']:
        mesh=part['mesh'];vertices=np.array([list(v['position'].values()) for v in mesh['m_VertexData']]);homo=np.c_[vertices,np.ones(len(vertices))];weight_data=mesh['m_AvatarBoneWeights'];offsets=mesh['m_AvatarBoneOffsetCount'];owners=np.repeat(np.arange(len(vertices)),offsets[1::2]);indices=np.array([v['m_BoneIndex'] for v in weight_data]);weights=np.array([v['m_Weight'] for v in weight_data]);assert len(owners)==len(weights)
        convert=C@g.matrix(g.transform_of(part['render']));shapes=[]
        for matrices in all_matrices:
            changed=np.einsum('vij,vj->vi',matrices[indices],homo[owners])*weights[:,None];posed=np.zeros((len(vertices),4));np.add.at(posed,owners,changed)
            shapes.append((posed@convert.T)[:,:3].tolist())
        if mesh['m_UVData']:uvs=[[abs(v['x']),v['y']] for v in mesh['m_UVData']]
        else:uvs=[[v['uv0']['x'],v['uv0']['y']] for v in mesh['m_HairUVSetData']]
        indices=mesh['m_Indices'];assert len(indices)%3==0
        faces=[indices[i:i+3][::-1] for i in range(0,len(indices),3)]
        result['parts'].append({'name':part['name'],'shapes':shapes,'uvs':uvs,'faces':faces,'materials':part['materials']})
    (OUT/'compiled-face.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),'utf-8')
    print(json.dumps({'neutral_bind_error':neutral_error,'face_control_bindings':len(bindings),'parts':[(p['name'],len(p['shapes'][0])) for p in result['parts']],'variants':len(all_matrices)}))

if __name__=='__main__':main()
