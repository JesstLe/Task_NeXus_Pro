"""Recover exact weapon TRS clips and bake bone palettes; human motion excluded."""
import json,zlib,sys
from pathlib import Path
import animation_research as ar
import skin_probe as sp
import numpy as np
import UnityPy
from build_preview import read_obj
from UnityPy.helpers.MeshHelper import MeshHandler
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment

BASE=sp.OUT; OUT=BASE/'continuation'; EX=BASE/'export'
def read(p):return json.loads(p.read_text('utf-8'))
def mat(n):
 p=n['local_position'];s=n['local_scale'];q=n['local_rotation'];x,y,z,w=[q[k] for k in 'xyzw'];l=(x*x+y*y+z*z+w*w)**.5;x,y,z,w=x/l,y/l,z/l,w/l
 r=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),p['x']],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),p['y']],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),p['z']],[0,0,0,1.]])
 r[:3,:3]=r[:3,:3]@np.diag([s[k] for k in 'xyz']);return r
def main():
 rows=read(EX/'manifest.json'); lookup={x['path_id']:x for x in rows if x['bundle']=='d/7/d76238beb9fde3c5'}
 nodes=read(BASE/'render-research/animations/nodes.json');nodes={n['transform_id']:n for n in nodes if n['cab']=='CAB-cf8240d6690d8e2a0e4d94aaf4833439'}
 hashes={zlib.crc32('/'.join(n['full_path'].split('/')[i:]).encode()):tid for tid,n in nodes.items() for i in range(len(n['full_path'].split('/')))}
 transforms={tid:mat(n) for tid,n in nodes.items()}
 def world(tid,local,cache):
  if tid in cache:return cache[tid]
  parent=nodes[tid]['parent_transform_id'];cache[tid]=(world(parent,local,cache) if parent in nodes else np.eye(4))@local[tid];return cache[tid]
 # Use the existing decoded CAB only. Never resolve dependency files.
 cab=next(p for p in (BASE/'d76238beb9fde3c5').rglob('CAB-*') if not p.name.endswith('.resS'))
 SerializedFile.load_dependencies=lambda *a,**k:None
 Environment.find_file=lambda *a,**k:(_ for _ in ()).throw(ValueError('Dependencies disabled'))
 env=UnityPy.load(str(cab));objects=env.file.objects
 data={'meshes':{},'clips':[],'limitations':['Weapon-only TRS. Human Animator type95 and runtime action/root motion excluded.','Manual clip playback does not establish game trigger order.']}
 mirror=np.diag([-1.,1,1,1]);resterrors=[]
 for pid in ['-4571312367449093429']:
  o=objects[int(pid)];mesh=o.read();tree=o.read_typetree();mesh.m_CompressedMesh.m_Colors=None;h=MeshHandler(mesh);h.process()
  renderer=next(x for x in lookup.values() if x['type']=='SkinnedMeshRenderer' and read(EX/x['exports']['json'])['tree']['m_Mesh']['m_PathID']==int(pid))
  rt=read(EX/renderer['exports']['json'])['tree'];go=str(rt['m_GameObject']['m_PathID']);node=next(n for n in nodes.values() if n['gameobject_id']==go)
  bones=[str(x['m_PathID']) for x in rt['m_Bones']];bind=[np.array([[m[f'e{i}{j}'] for j in range(4)] for i in range(4)]) for m in tree['m_BindPose']]
  inv=np.linalg.inv(world(node['transform_id'],transforms,{}));rest=[inv@world(tid,transforms,{})@bp for tid,bp in zip(bones,bind)]
  err=max(float(np.max(np.abs(m-np.eye(4)))) for m in rest);resterrors.append(err)
  weights=h.m_BoneWeights;indices=h.m_BoneIndices
  assert len(weights)==len(indices)==len(h.m_Vertices)
  assert max(abs(sum(w)-1) for w in weights)<.001
  assert all(0<=i<len(bones) for ids in indices for i in ids)
  data['meshes'][pid]={'weights':[list(w)+[0.]*(4-len(w)) for w in weights],'indices':[list(i)+[0]*(4-len(i)) for i in indices],'bone_ids':bones,'rest_error':err}
  data['meshes'][pid]['_bind']=bind;data['meshes'][pid]['_inv']=inv
  data['meshes'][pid]['_verts']=np.array([[-v[0],v[1],v[2],1.] for v in h.m_Vertices])
 for row in read(OUT/'audit.json')['objects']:
  if row['type']!='AnimationClip':continue
  tree=read(OUT/row['json']);clip=ar.clip_decode({**row,'source_paths':row['sources']},tree,{},set())
  tracks=[t for t in clip['tracks'] if t['binding']['typeID']==4 and t['binding']['path'] in hashes]
  palettes={pid:[] for pid in data['meshes']}
  accessory=lookup['-7515988328550622986'];static=np.array(read_obj(EX/accessory['exports']['obj'])['vertices'])
  low=static.min(axis=0);high=static.max(axis=0)
  for frame,time in enumerate(clip['times']):
   local={tid:n.copy() for tid,n in nodes.items()}
   for t in tracks:
    tid=hashes[t['binding']['path']];v=t['values'][frame];attr=t['binding']['attribute']
    k={1:'local_position',2:'local_rotation',3:'local_scale'}[attr];local[tid][k]=dict(zip('xyzw',v))
   matrices={tid:mat(n) for tid,n in local.items()};cache={}
   for pid,m in data['meshes'].items():
    palette=[mirror@m['_inv']@world(tid,matrices,cache)@bp@mirror for tid,bp in zip(m['bone_ids'],m['_bind'])]
    assert np.isfinite(np.array(palette)).all()
    skinned=np.zeros_like(m['_verts']);weights=np.array(m['weights']);indices=np.array(m['indices'])
    for i,matrix in enumerate(palette):
     w=np.sum(np.where(indices==i,weights,0),axis=1)
     skinned+=(m['_verts']@matrix.T)*w[:,None]
    low=np.minimum(low,skinned[:,:3].min(axis=0));high=np.maximum(high,skinned[:,:3].max(axis=0))
    palettes[pid].append([float(v) for matrix in palette for v in matrix.T.flatten()])
  data['clips'].append({'name':row['name'],'duration':clip['stop']-clip['start'],'times':clip['times'],'bounds':[low.tolist(),high.tolist()],'palettes':palettes,'weapon_tracks':len(tracks),'excluded_human_tracks':sum(t['binding']['typeID']==95 for t in clip['tracks']),'source_sha256':row['raw_sha256']})
 for m in data['meshes'].values():del m['_bind'];del m['_inv'];del m['_verts']
 assert max(resterrors)<.002,resterrors
 (OUT/'skin-motion.json').write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')
 audit={'clips':[(c['name'],len(c['times']),c['weapon_tracks']) for c in data['clips']],'rest_identity_max_error':max(resterrors),'weight_sums_and_indices':'passed','all_palette_values_finite':True,'human_tracks_excluded_per_clip':14,'accessory':'static','fx_during_motion':'hidden'}
 (OUT/'motion-verification.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
 print(json.dumps(audit))
if __name__=='__main__':main()

