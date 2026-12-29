"""Resolve only declared external particle meshes against declared bundle deps."""
import json
from pathlib import Path
import skin_probe as sp
import shared_textures as st
import star_assets as sa
import export_assets as ea
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment

B=sp.OUT/'battle';EX=B/'export';rows=json.loads((EX/'manifest.json').read_text('utf-8'));deps=json.loads((EX/'4d1215d4c7ef117a-dependencies.json').read_text('utf-8'))
targets={d['external'].split('/')[-1].lower():set() for r in rows if r['type']=='ParticleSystemRenderer' for d in r['dependencies'] if 'Mesh' in d['field'] and d['m_FileID']}
for r in rows:
 if r['type']=='ParticleSystemRenderer':
  for d in r['dependencies']:
   if 'Mesh' in d['field'] and d['m_FileID']:targets[d['external'].split('/')[-1].lower()].add(int(d['m_PathID']))
def blocked(*a,**k):raise ValueError('Dependency auto-load disabled')
SerializedFile.load_dependencies=blocked;Environment.find_file=blocked
result=[]
for bundle in deps['bundle_dependencies']:
 if not targets:break
 if bundle.startswith('c/o/') or bundle=='5/b/5b3ef4d003274edb':continue
 st.BUNDLE=bundle;st.TARGETS=[];st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle;st.OUT=B/'mesh-directories'/bundle.split('/')[-1]
 audit=st.directory();node=next(n for n in audit['nodes'] if n['flags']==4);key=node['name'].lower()
 if key not in targets:continue
 reader=sa.LazyCab(audit,node)
 try:
  env=UnityPy.load(reader)
  for pid in targets[key]:
   obj=env.file.objects[pid];tree=obj.read_typetree(check_read=True);dest=EX/'shared-meshes'/(str(pid)+'.obj');dest.parent.mkdir(exist_ok=True)
   geometry=ea.mesh_export(obj,tree,dest)
   row={'path_id':str(pid),'bundle':bundle,'cab':node['name'],'type':'Mesh','name':tree['m_Name'],'exports':{'obj':dest.relative_to(EX).as_posix()},'source_paths':[],'geometry':geometry,'source_sha256':audit['source_sha256'],'object_offset':obj.byte_start,'object_bytes':obj.byte_size}
   rows.append(row);result.append(row)
  del targets[key]
 finally:reader.close()
ea.save_json(EX/'manifest.json',rows);ea.save_json(B/'shared-meshes-audit.json',{'exports':result,'missing':{k:list(v) for k,v in targets.items()}})
print(json.dumps({'exported':len(result),'missing':list(targets)}))
