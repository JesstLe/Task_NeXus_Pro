"""Inspect additional rare-item tables without replacing earlier name evidence."""
import json,hashlib,struct
import name_evidence as ne
from name_evidence_decode import read_str
import name_evidence_rows as nr
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment
import UnityPy
OUT=ne.OUT.parent/'new-stars/extra-configs';OUT.mkdir(parents=True,exist_ok=True)
def blocked(*a,**k):raise ValueError('Dependency loading disabled')
SerializedFile.load_dependencies=blocked;Environment.find_file=blocked
seed=json.loads((ne.OUT/'decoded-evidence.json').read_text('utf-8'))['mask_seed_ascii'].encode()
env=UnityPy.load(str(ne.CAB));report=[]
for path,ref in env.file.container.items():
 if path.split('/')[-1].lower() not in ['rareitem.bytes','redtiprareitem.bytes']:continue
 obj=env.file.objects[ref.m_PathID];raw=obj.get_raw_data();n=struct.unpack_from('<I',raw)[0];name=raw[4:4+n].decode();pos=(4+n+3)//4*4;size=struct.unpack_from('<I',raw,pos)[0];payload=raw[pos+4:pos+4+size]
 mask=name.encode()+seed+str(len(payload)).encode();decoded=bytes(v^mask[i%len(mask)] for i,v in enumerate(payload));assert decoded[:8]==b'DDBL\1\0\0\0';label,pos=read_str(decoded,8);assert label==name;count=struct.unpack_from('<I',decoded,pos)[0];pos+=4;tables=[]
 for i in range(count):
  offset=struct.unpack_from('<I',decoded,pos)[0];pos+=4;table,pos=read_str(decoded,pos);tables.append({'name':table,'offset':hex(offset)})
 dest=OUT/(name+'.decoded.bin');dest.write_bytes(decoded);report.append({'name':name,'decoded':str(dest),'tables':tables,'source_object_path_id':str(obj.path_id),'payload_sha256':hashlib.sha256(payload).hexdigest(),'decoded_sha256':hashlib.sha256(decoded).hexdigest()})
(OUT/'decoded-evidence.json').write_text(json.dumps({'files':report},indent=2),encoding='utf-8');nr.OUT=OUT;nr.main()
