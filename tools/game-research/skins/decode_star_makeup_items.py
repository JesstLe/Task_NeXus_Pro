import json,sys,struct
from pathlib import Path
import test_server_stars as t
import render_test_stars as r
from xls_probe import recover_candidate,decode
from battle_catalog_probe import parse_indexed
import name_evidence_rows as nr
sys.stdout.reconfigure(encoding='utf-8');out=t.OUT/'blender/source/features/face';r.OUT=out
rawdir=t.OUT/'configs/raw';weapon=next(p for p in rawdir.iterdir() if p.stem.lower()=='weaponskin');seed,_=recover_candidate(weapon.read_bytes(),weapon.stem)
t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;assets=r.Assets(None)
result=[]
base=json.loads((out/'face-base-ss2.json').read_text('utf-8'))
targetids={int(v['1']) for v in base.values() if v.get('1',0)>=1400000}
try:
    f=assets.open('f/a/fab72152d7112058');ab=next(o for o in f.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
    for path,entry in ab['m_Container']:
        if not path.endswith(('/avatarface.bytes','/heroface.bytes')):continue
        obj=f.objects[entry['asset']['m_PathID']];raw=obj.get_raw_data();n=struct.unpack_from('<I',raw)[0];name=raw[4:4+n].decode();pos=(4+n+3)//4*4;size=struct.unpack_from('<I',raw,pos)[0];plain,_=decode(raw[pos+4:pos+4+size],name,seed)
        (out/(name+'.ddbl')).write_bytes(plain);parsed=parse_indexed(plain,name)
        for table in parsed['tables']:
            for row in table['rows']:
                blob=plain[row['offset']:row['offset']+row['bytes']];ident=struct.unpack_from('<I',blob)[0]
                if ident in targetids or b'yaodaoji' in blob:
                    result.append({'table':table['name'],'id':ident,'bytes':len(blob),'offset':row['offset'],'strings':nr.strings(blob,0),'hex':blob.hex()})
    (out/'makeup-item-rows.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(result,ensure_ascii=False))
finally:
    for reader,af in assets.files.values():reader.close()
