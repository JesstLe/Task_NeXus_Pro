"""Read-only Yunqing god-tier placeholder and exact taotie_ss0 FX provenance."""
import collections,hashlib,json,re,struct
from pathlib import Path
import skin_probe as sp
import star_assets as sa
import shared_textures as st
import export_assets as ea
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment
from UnityPy.export.Texture2DConverter import parse_image_data

OUT=sp.OUT/'yunqing';NAMES=sp.OUT/'names'
def blocked(*a,**k):raise ValueError('Automatic dependency lookup disabled')
def identity():
 rows=json.loads((NAMES/'all-rows.json').read_text('utf-8'));by={(r['table'],r['id']):r for r in rows};files={}
 def raw(r):
  if r['file'] not in files:files[r['file']]=(NAMES/(r['file']+'.decoded.bin')).read_bytes()
  p=int(r['offset'],16);d=files[r['file']][p:p+r['length']];assert hashlib.sha256(d).hexdigest()==r['sha256'];return d
 def name(r):
  d=raw(r);n=struct.unpack_from('<I',d,4)[0];return d[8:8+n*2].decode('utf-16-le'),8+n*2
 records=[]
 for r in rows:
  if r['table']!='FashionConfig_FashionBody' or not 3403500<=r['id']<3403600:continue
  n,p=name(r);d=raw(r);q=struct.unpack_from('<H',d,p)[0];aid=struct.unpack_from('<I',d,p+16)[0];a=by['CharacterConfig_ActorTemp',aid];_,ap=name(a);ar=raw(a);count=struct.unpack_from('<I',ar,ap+5)[0];assert count<20
  ids=struct.unpack_from('<'+'I'*count,ar,ap+9);parts=[by['CharacterConfig_ActorVisualPart',v] for v in ids]
  records.append({'id':r['id'],'name':n,'quality_u16':q,'quality_offset':hex(int(r['offset'],16)+p),'actor_id':aid,'row':r,'actor_row':a,'parts':parts})
 proof={'status':'god-tier placeholder identified; resource-to-skin binding incomplete','hero_name_evidence':by['FashionConfig_FashionBody',3403512],
        'god_tier_records':[r for r in records if r['quality_u16']==5],'fashion_family_records':records,
        'quality_reference':by['ItemQualityResource_QualityRef',5],
        'limits':['3403513 still points at generic hunni_caoyuan / ming_haoxia body placeholders; complete god-tier body binding is unresolved.','ss0 paths and shaders are actual resource candidates, not formal display name or release-state proof.']}
 cutscene_path=OUT/'cutscene-link.json'
 if cutscene_path.exists():
  cutscene=json.loads(cutscene_path.read_text('utf-8'));matches=[]
  def visit(value):
   if isinstance(value,dict):
    for cfg in value.get('ActorConfigs',[]):
     if str(cfg.get('ExtraParam'))=='1210949':matches.append(cfg)
    for child in value.values():visit(child)
   elif isinstance(value,list):
    for child in value:visit(child)
  visit(cutscene)
  if matches:
   proof['cutscene_binding_evidence']={'evidence_file':'cutscene-link.json','source_sha256':cutscene['source_sha256'],'matching_actor_configs':matches}
   proof['status']='god-tier config directly linked to ss cutscene; complete body binding unresolved'
 ea.save_json(OUT/'identity-evidence.json',proof)
 return proof
def export():
 SerializedFile.load_dependencies=blocked;Environment.find_file=blocked
 bundle='5/c/5c851bafca6c83f7';st.BUNDLE=bundle;st.TARGETS=[];st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle;st.OUT=OUT/'directories/5c851bafca6c83f7'
 audit=st.directory();node=next(n for n in audit['nodes'] if n['flags']==4);reader=sa.LazyCab(audit,node);records=[];errors=[]
 try:
  env=UnityPy.load(reader);objects=env.file.objects;ab=next(o for o in objects.values() if o.type.name=='AssetBundle').read_typetree();seeds=collections.defaultdict(set)
  exact=['/ch_m_taotie_lv_ss0_ghost_remesh.asset','/ch_m_taotie_body02_distort_lv_ss0.mat','/fx_ch_m_taotie_lv_ss0.prefab','/fx_ch_m_taotie_lv_ss0_ui.prefab']
  entries=[]
  for path,e in ab['m_Container']:
   if not any(path.endswith(s) for s in exact):continue
   entries.append({'path':path,'asset':e['asset'],'preload_index':e['preloadIndex'],'preload_size':e['preloadSize']})
   for ref in [e['asset']]+ab['m_PreloadTable'][e['preloadIndex']:e['preloadIndex']+e['preloadSize']]:
    if ref['m_FileID']==0 and ref['m_PathID']:seeds[ref['m_PathID']].add(path)
  assert len(seeds)<1000
  for pid,sources in seeds.items():
   obj=objects[pid];kind=obj.type.name
   if kind in ['MonoScript']:continue
   row={'bundle':bundle,'source_sha256':audit['source_sha256'],'cab':node['name'],'path_id':str(pid),'type':kind,'source_paths':sorted(sources),'object_offset':obj.byte_start,'object_bytes':obj.byte_size,'exports':{}}
   base=OUT/'export'/kind/str(pid);base.parent.mkdir(parents=True,exist_ok=True)
   try:
    tree=obj.read_typetree(check_read=True);row['name']=tree.get('m_Name');ea.save_json(base.with_suffix('.json'),tree);row['exports']['json']=str(base.with_suffix('.json').relative_to(OUT));row['references']=list(ea.pointers(tree))
    if kind=='Mesh':
     row['geometry']=ea.mesh_export(obj,tree,base.with_suffix('.obj'));row['exports']['obj']=str(base.with_suffix('.obj').relative_to(OUT))
    if kind=='Texture2D':
     t=obj.read();s=t.m_StreamData
     if s.path:
      n=next(n for n in audit['nodes'] if n['name']==Path(s.path).name);data=st.ranges_to_bytes(audit,[(n['offset']+s.offset,s.size)],str(pid))[0]
      im=parse_image_data(data,t.m_Width,t.m_Height,t.m_TextureFormat,obj.assets_file.version,obj.assets_file.target_platform,getattr(t,'m_PlatformBlob',None))
     else:im=t.image
     im.save(base.with_suffix('.png'));row['exports']['png']=str(base.with_suffix('.png').relative_to(OUT))
   except Exception as e:
    row['error']=str(e);errors.append({'path_id':str(pid),'type':kind,'error':str(e)})
    data=obj.get_raw_data();base.with_suffix('.bin').write_bytes(data);row['exports']['raw']=str(base.with_suffix('.bin').relative_to(OUT))
   records.append(row)
  ea.save_json(OUT/'export/manifest.json',records)
  ea.save_json(OUT/'export/audit.json',{'source':audit['source'],'source_sha256':audit['source_sha256'],'cab':node,'entries':entries,'externals':[e.path for e in env.file.externals],'decoded_work_bytes':reader.total_decoded,'blocks':list(reader.used.values()),'errors':errors})
 finally:reader.close()
 print(json.dumps({'objects':len(records),'types':dict(collections.Counter(x['type'] for x in records)),'meshes':[(x['path_id'],x.get('name'),x.get('geometry',{}).get('vertices')) for x in records if 'obj' in x['exports']],'textures':sum('png' in x['exports'] for x in records),'errors':errors}))
def main():
 OUT.mkdir(exist_ok=True);proof=identity();print(json.dumps({'god_tier':[(r['id'],r['name'],r['actor_id']) for r in proof['god_tier_records']]}));export();inspect_core_materials()
def inspect_core_materials():
 bundle='a/c/ac415d1ddc0a1ff2';st.BUNDLE=bundle;st.TARGETS=[];st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle;st.OUT=OUT/'directories/ac415d1ddc0a1ff2'
 audit=st.directory();node=next(n for n in audit['nodes'] if n['flags']==4);reader=sa.LazyCab(audit,node)
 try:
  env=UnityPy.load(reader);materials=[]
  for obj in env.file.objects.values():
   if obj.type.name!='Material':continue
   tree=obj.read_typetree(check_read=True)
   materials.append({'path_id':str(obj.path_id),'name':tree['m_Name'],'object_offset':obj.byte_start,'object_bytes':obj.byte_size,'shader':tree['m_Shader'],'raw_sha256':hashlib.sha256(obj.get_raw_data()).hexdigest()})
  ea.save_json(OUT/'all-core-materials.json',{'bundle':bundle,'source_sha256':audit['source_sha256'],'cab':node,'materials':materials,'blocks':list(reader.used.values()),'externals':[e.path for e in env.file.externals]})
 finally:reader.close()
if __name__=='__main__':main()
