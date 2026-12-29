"""Current-test-server inventory for the additional Yunqing/chain-sword delivery."""
import sys,json,struct,re,hashlib
from pathlib import Path
import test_server_stars as t
from name_evidence_decode import read_str
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins';OUT.mkdir(parents=True,exist_ok=True)
records,context=t.index();paths=[{'bundle':r['bundle'],'path':a['path']} for r in records for a in r['assets']]
selected=[p for p in paths if re.search(r'taotie.*(?:ss0|saibodoumao)|(?:chainsword|chainsword).*bingjian|(?:bingjian).*chainsword',p['path'])]
rows=json.loads((t.OUT/'configs/all-rows.json').read_text('utf8'));by={(r['table'],r['id']):r for r in rows};files={}
def raw(r):
    if r['file'] not in files:files[r['file']]=(t.OUT/'configs/decoded'/(r['file']+'.ddbl')).read_bytes()
    b=files[r['file']][r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(b).hexdigest()==r['sha256'];return b
fashion=[]
for row in rows:
    if row['table']!='FashionConfig_FashionBody' or not 3403500<=row['id']<3403600:continue
    b=raw(row);name,pos=read_str(b,4);quality=struct.unpack_from('<H',b,pos)[0]
    if quality!=5:continue
    aid=struct.unpack_from('<I',b,pos+16)[0];ar=by.get(('CharacterConfig_ActorTemp',aid));parts=[]
    if ar:
        ab=raw(ar);_,a=read_str(ab,4);count=struct.unpack_from('<I',ab,a+5)[0];assert count<30
        for part in struct.unpack_from('<'+'I'*count,ab,a+9):
            pr=by['CharacterConfig_ActorVisualPart',part];parts.append(pr)
    fashion.append({'id':row['id'],'name':name,'quality':quality,'actor':aid,'parts':parts,'source_row':row})
weapons=[r for r in rows if r['file'].lower()=='weaponskin' and any(re.search(r'bingjian',s['value'],re.I) for s in r['strings'])]
out={'index_sha256':context[1]['sha256'],'paths':selected,'yunqing_fashion':fashion,'chain_rows':weapons,'exact_body_paths':[p for p in selected if p['path'].endswith('/ch_m_taotie_lv_ss0.prefab')]}
(OUT/'current-test-evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),'utf8')
print(json.dumps({'selected_paths':len(selected),'body':out['exact_body_paths'],'fashion':[(f['id'],f['name'],f['actor'],[(p['id'],[s['value'] for s in p['strings']]) for p in f['parts']]) for f in fashion],'prefabs':[p for p in selected if p['path'].endswith('.prefab') and ('/actor_visual_part/' in p['path'] or '/weapon_total/' in p['path'])],'chain_rows':[(w['table'],w['id'],[s['value'] for s in w['strings']]) for w in weapons]},ensure_ascii=False))
