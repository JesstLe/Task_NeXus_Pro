"""Read only the shared texture IDs explicitly referenced by seven bingjian UI materials."""
import json
from pathlib import Path
import shared_textures as st
import skin_probe as sp
import UnityPy
from UnityPy.export.Texture2DConverter import parse_image_data

BASE=sp.OUT
st.OUT=BASE/'preview-textures'
st.BUNDLE='c/o/common_effect_res'
st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/st.BUNDLE
st.TARGETS=[]
st.OUT.mkdir(parents=True,exist_ok=True)
audit=st.directory()
cab=next(x for x in audit['nodes'] if x['flags']==4)
data=st.ranges_to_bytes(audit,[(cab['offset'],cab['bytes'])],'metadata')[0]
env=UnityPy.load(bytes(data))
objects={str(o.path_id):o for o in env.objects}
manifest=json.loads((BASE/'export/manifest.json').read_text('utf-8'))
ids={d['m_PathID'] for r in manifest if r['bundle']=='d/7/d76238beb9fde3c5' and r['type']=='Material'
     for d in r['dependencies'] if d['external'].split('/')[-1].lower()==cab['name'].lower()}
textures=[];ranges=[]
for pid in ids:
    obj=objects[pid]
    if obj.type.name!='Texture2D':continue
    tex=obj.read();stream=tex.m_StreamData
    node=next(x for x in audit['nodes'] if x['name']==Path(stream.path).name)
    ranges.append((node['offset']+stream.offset,stream.size));textures.append((obj,tex))
payloads=st.ranges_to_bytes(audit,ranges,'textures') if ranges else []
result=[]
for (obj,tex),payload in zip(textures,payloads):
    image=parse_image_data(payload,tex.m_Width,tex.m_Height,tex.m_TextureFormat,obj.assets_file.version,obj.assets_file.target_platform,getattr(tex,'m_PlatformBlob',None))
    name=f'{tex.m_Name}__{obj.path_id}.png';dest=st.OUT/name;image.save(dest)
    result.append({'source':audit['source'],'source_sha256':audit['source_sha256'],'cab':cab['name'],
        'path_id':str(obj.path_id),'object_offset':obj.byte_start,'name':tex.m_Name,'png':name,
        'width':tex.m_Width,'height':tex.m_Height,'png_sha256':st.sha(dest.read_bytes()),
        'stream_offset':tex.m_StreamData.offset,'stream_size':tex.m_StreamData.size})
st.write('textures.json',result)
print(json.dumps({'cab':cab['name'],'metadata_bytes':cab['bytes'],'requested':len(ids),'exported':len(result),'textures':[x['name'] for x in result]}))
