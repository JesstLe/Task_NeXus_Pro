"""Trace god-tier cutscene's declared mesh/material deps; no game execution."""
import json,collections
import skin_probe as sp
import shared_textures as st
import star_assets as sa
import export_assets as ea
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment

OUT=sp.OUT/'yunqing';TARGET='assets/res/cutscene/reward_show/cutscene_fashion_ss_taotie/cutscene_fashion_ss_taotie.prefab'
def blocked(*a,**k):raise ValueError('Automatic dependency lookup disabled')
def load(bundle):
 st.BUNDLE=bundle;st.TARGETS=[];st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle;st.OUT=OUT/'body-directories'/bundle.split('/')[-1]
 audit=st.directory();node=next(n for n in audit['nodes'] if n['flags']==4);return audit,node
def main():
 SerializedFile.load_dependencies=blocked;Environment.find_file=blocked
 a,n=load('8/b/8b85161a4bc2dc45');reader=sa.LazyCab(a,n);env=UnityPy.load(reader);objects=env.file.objects
 ab=next(o for o in objects.values() if o.type.name=='AssetBundle').read_typetree();entry=next(e for p,e in ab['m_Container'] if p==TARGET)
 seeds={ref['m_PathID'] for ref in ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']] if not ref['m_FileID']}
 rows=[];actor_configs=[];wanted=collections.defaultdict(set)
 for pid in seeds:
  if pid not in objects:continue
  obj=objects[pid]
  if obj.type.name=='MonoBehaviour':
   try:t=obj.read_typetree(check_read=True)
   except Exception:continue
   if 'ActorConfigs' in t:actor_configs.append({'path_id':str(pid),'object_offset':obj.byte_start,'object_bytes':obj.byte_size,'tree':t})
  if obj.type.name=='SkinnedMeshRenderer':
   t=obj.read_typetree();row={'path_id':str(pid),'name':objects[t['m_GameObject']['m_PathID']].read_typetree()['m_Name'],'mesh':t['m_Mesh'],'materials':t['m_Materials']};rows.append(row)
   for ptr in [t['m_Mesh']]+t['m_Materials']:
    if ptr['m_FileID']:wanted[env.file.externals[ptr['m_FileID']-1].path.split('/')[-1].lower()].add(ptr['m_PathID'])
 result={'cutscene':TARGET,'source_sha256':a['source_sha256'],'cab':n['name'],'actor_configs':actor_configs,'renderers':rows,'resolved':[],'directories':[]}
 deps=ab['m_Dependencies'];reader.close()
 for bundle in deps:
  if not wanted:break
  a,n=load(bundle);result['directories'].append({'bundle':bundle,'source_sha256':a['source_sha256'],'cab':n['name']})
  if n['name'].lower() not in wanted:continue
  reader=sa.LazyCab(a,n)
  try:
   env=UnityPy.load(reader)
   for pid in wanted[n['name'].lower()]:
    obj=env.file.objects[pid];t=obj.read_typetree(check_read=True);dest=OUT/'body-trace-objects'/(str(pid)+'.json');ea.save_json(dest,t)
    result['resolved'].append({'bundle':bundle,'cab':n['name'],'source_sha256':a['source_sha256'],'path_id':str(pid),'type':obj.type.name,'name':t.get('m_Name'),'object_offset':obj.byte_start,'object_bytes':obj.byte_size,'json':str(dest.relative_to(OUT))})
   del wanted[n['name'].lower()]
  finally:reader.close()
 result['unresolved']={k:list(v) for k,v in wanted.items()};ea.save_json(OUT/'body-trace.json',result)
 print(json.dumps({'actors':[(c['path_id'],c['tree']['ActorConfigs'][0]) for c in actor_configs],'resolved':[(r['type'],r['name']) for r in result['resolved']],'unresolved':result['unresolved']}))
if __name__=='__main__':main()
