"""Find one already referenced CAB in shared bundle directories, then export its exact texture."""
import json
from pathlib import Path
import re
import struct
import skin_probe as sp
import lz4.block
import shared_textures as st
import UnityPy
from UnityPy.export.Texture2DConverter import parse_image_data

TARGET_CAB='CAB-9b19aaab47b044427b948ab46df5762f'
TARGET_ID=1045274947501177865
OUT=sp.OUT/'render-research/matcap'
OUT.mkdir(parents=True,exist_ok=True)
data=sp.index();seen=[];found=[]
for m in re.finditer(rb'\x20[0-9a-f]{32}\x20[0-9a-f]{32}',data):
    name,end,start=sp.action_probe.read_index_string(data,m.end()+4)
    if not name.startswith('c/o/common_'):continue
    p=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/name
    with p.open('rb') as f:
        h=f.read(4096)
        if h[:12]!=bytes.fromhex('151e1c0d0d23210000000007'):continue
        pos=h.index(0,12)+1;end=h.index(0,pos)
        total,comp,dec,flags=struct.unpack_from('>QIII',h,end+1);comp-=150;dec-=130
        if flags!=0x246 or not 0<comp<4*1024**2 or not 0<dec<4*1024**2:raise ValueError('Directory bounds')
        f.seek(4096);info=lz4.block.decompress(f.read(comp),uncompressed_size=dec)
    n=struct.unpack_from('>I',info,16)[0];pos=20+10*n
    count=struct.unpack_from('>I',info,pos)[0];pos+=4;nodes=[]
    for i in range(count):
        offset,size,nodeflags=struct.unpack_from('>QQI',info,pos);pos+=20
        end=info.index(0,pos);cab=info[pos:end].decode('ascii');pos=end+1
        nodes.append({'name':cab,'offset':offset,'bytes':size})
    seen.append({'bundle':name,'nodes':nodes,'scope':'directory discovery only; not fingerprint-verified until selected'})
    if any(x['name'].lower()==TARGET_CAB.lower() for x in nodes):found.append(name)
(OUT/'discovery.json').write_text(json.dumps(seen,indent=2),encoding='utf-8')
if len(found)!=1:raise ValueError(f'Expected one matching shared CAB, got {found}')
st.OUT=OUT;st.BUNDLE=found[0];st.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/found[0];st.TARGETS=[]
audit=st.directory();cab=next(n for n in audit['nodes'] if n['name']==TARGET_CAB)
metadata=st.ranges_to_bytes(audit,[(cab['offset'],cab['bytes'])],'metadata')[0]
env=UnityPy.load(bytes(metadata));obj=env.file.objects[TARGET_ID]
assert obj.type.name=='Texture2D'
tex=obj.read();stream=tex.m_StreamData;node=next(n for n in audit['nodes'] if n['name']==Path(stream.path).name)
payload=st.ranges_to_bytes(audit,[(node['offset']+stream.offset,stream.size)],'texture')[0]
image=parse_image_data(payload,tex.m_Width,tex.m_Height,tex.m_TextureFormat,obj.assets_file.version,obj.assets_file.target_platform,getattr(tex,'m_PlatformBlob',None))
dest=OUT/(tex.m_Name+'.png');image.save(dest)
raw=OUT/(tex.m_Name+'.texture.bin');raw.write_bytes(payload)
result={'source':audit['source'],'source_sha256':audit['source_sha256'],'cab':TARGET_CAB,'path_id':str(TARGET_ID),
        'object_offset':obj.byte_start,'object_bytes':obj.byte_size,'name':tex.m_Name,
        'stream_offset':stream.offset,'stream_bytes':stream.size,'raw_sha256':st.sha(payload),
        'width':tex.m_Width,'height':tex.m_Height,'format':int(tex.m_TextureFormat),'png':str(dest),
        'png_sha256':st.sha(dest.read_bytes()),'logical_paths':[k for k,v in env.file.container.items() if v.path_id==TARGET_ID]}
st.write('texture-audit.json',result);print(json.dumps(result))
