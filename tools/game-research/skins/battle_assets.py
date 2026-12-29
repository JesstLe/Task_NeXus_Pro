"""Export only bingjian battle-prefab local preloads and exact shared textures."""
import json,re
from pathlib import Path
import export_assets as ea
import skin_probe as sp
import shared_textures as st
import UnityPy
from UnityPy.export.Texture2DConverter import parse_image_data

OUT=sp.OUT/'battle';OUT.mkdir(exist_ok=True)
ea.OUT=OUT/'export';ea.OUT.mkdir(exist_ok=True)
rows=ea.export_bundle(sp.OUT/'4d1215d4c7ef117a',re.compile(r'bingjian'))
ea.save_json(ea.OUT/'manifest.json',rows)
st.OUT=OUT/'textures';st.OUT.mkdir(exist_ok=True);st.BUNDLE='c/o/common_effect_res';st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/st.BUNDLE;st.TARGETS=[]
audit=st.directory();cab=next(x for x in audit['nodes'] if x['flags']==4)
metadata=st.ranges_to_bytes(audit,[(cab['offset'],cab['bytes'])],'metadata')[0]
env=UnityPy.load(bytes(metadata));objects=env.file.objects
ids={int(d['m_PathID']) for r in rows if r['type']=='Material' for d in r['dependencies'] if cab['name'].lower() in d.get('external','').lower()}
selected=[];ranges=[]
for pid in ids:
 o=objects[pid]
 if o.type.name!='Texture2D':continue
 t=o.read();s=t.m_StreamData;node=next(n for n in audit['nodes'] if n['name']==Path(s.path).name)
 selected.append((o,t));ranges.append((node['offset']+s.offset,s.size))
payloads=st.ranges_to_bytes(audit,ranges,'textures')
textures=[]
for (o,t),raw in zip(selected,payloads):
 im=parse_image_data(raw,t.m_Width,t.m_Height,t.m_TextureFormat,o.assets_file.version,o.assets_file.target_platform,getattr(t,'m_PlatformBlob',None))
 dest=st.OUT/(str(o.path_id)+'.png');im.save(dest)
 textures.append({'path_id':str(o.path_id),'png':str(dest.relative_to(OUT)),'name':t.m_Name,'source_sha256':audit['source_sha256'],'stream_offset':t.m_StreamData.offset,'png_sha256':st.sha(dest.read_bytes())})
ea.save_json(OUT/'shared-textures.json',textures)
print(json.dumps({'objects':len(rows),'textures':len(textures),'meshes':sum('obj' in x['exports'] for x in rows),'errors':[x.get('error') for x in rows if x.get('error')]}))
