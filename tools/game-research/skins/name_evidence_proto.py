"""Bounded read-only probe of game_rare_skin_config from an audited CAB."""
from pathlib import Path
import collections
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools/game-research'))
sys.path.insert(0,str(ROOT/'tools/game-research/python'))
import UnityPy
from network_probe import wire_fields

OUT=ROOT/'artifacts/game-research/chain-sword-star/names'
FOLDER=ROOT/'artifacts/game-research/combat/878e0777f8c80044'

def parse(data,base=0,depth=0):
    result=[]
    for f in wire_fields(data,base):
        item={k:v for k,v in f.items() if k!='data'}
        if 'data' in f:
            b=f['data']
            try:
                text=b.decode('utf-8')
                if text and all(c.isprintable() or c in '\n\r\t' for c in text):item['utf8']=text
            except UnicodeDecodeError:pass
            if b and depth<8:
                try:item['children']=parse(b,f['value_offset'],depth+1)
                except ValueError:
                    if 'utf8' not in item:item['unparsed_bytes_hex']=b.hex()
        result.append(item)
    return result

def main():
    audit=json.loads((FOLDER/'block-audit.json').read_text('utf-8'))
    node=next(n for n in audit['nodes'] if not n['name'].endswith('.resS'))
    cab=FOLDER/node['name'];cabraw=cab.read_bytes()
    assert hashlib.sha256(cabraw).hexdigest()==node['sha256']
    env=UnityPy.load(cabraw)
    path='assets/raw_resources/proto_bytes/proto_game_config_archive/game_rare_skin_config.bytes'
    obj=env.container[path].deref();assert obj.type.name=='TextAsset'
    raw=obj.get_raw_data();n,=struct.unpack_from('<I',raw)
    name=raw[4:4+n].decode('utf-8');pos=(4+n+3)//4*4
    size,=struct.unpack_from('<I',raw,pos);start=pos+4;end=start+size
    assert end<=len(raw) and len(raw)-end<=3 and not any(raw[end:])
    payload=raw[start:end];(OUT/(name+'.bytes')).write_bytes(payload)
    tree=parse(payload)
    texts=[];numbers=[]
    def walk(fields,path=''):
        for i,f in enumerate(fields):
            here=path+f"/{f['field']}[{i}]"
            if 'utf8' in f and 'children' not in f:texts.append({'field_path':here,'offset':f['value_offset'],'value':f['utf8']})
            if 'unsigned_varint' in f:numbers.append({'field_path':here,'offset':f['offset'],'value':f['unsigned_varint']})
            if 'children' in f:walk(f['children'],here)
    walk(tree)
    report={'source':audit['source'],'source_sha256':audit['source_sha256'],'cab':str(cab),
            'cab_sha256':node['sha256'],'asset_path':path,'path_id':str(obj.path_id),
            'object_offset':hex(obj.byte_start),'payload_cab_offset':hex(obj.byte_start+start),
            'payload_bytes':len(payload),'payload_sha256':hashlib.sha256(payload).hexdigest(),
            'top_level_wire_fully_consumed':True,'field_tree':tree,'utf8_fields':texts,
            'candidate_ids':[x for x in numbers if 2312000<=x['value']<2313100 or 3402700<=x['value']<3402800 or 1000<=x['value']<=1100],
            'limitation':'Nested wire structures are candidates without schema; numeric fields retain numbers rather than invented business names.'}
    (OUT/'proto-rare-evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='field_tree'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
