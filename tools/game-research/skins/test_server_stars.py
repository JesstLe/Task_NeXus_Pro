"""Read-only current Steam test-server rare-skin evidence, isolated from old scans."""
from pathlib import Path
import argparse
import collections
import datetime
import hashlib
import json
import re
import struct
import sys

BASE = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(BASE/'tools/game-research/python'),str(Path(__file__).parent),str(BASE/'tools/game-research')]
import skin_probe as sp
import action_probe as ap
import shared_textures as st
import star_assets as sa
import name_evidence_rows as nr
from name_evidence_decode import read_str
from xls_probe import recover_candidate, decode
from battle_catalog_probe import parse_indexed
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment

GAME = Path(r'D:\Games\Steam\steamapps\common\NARAKA BLADEPOINT - Test Server')
OUT = BASE/'artifacts/game-research/test-stars-20261103'
CONFIGS = {'weaponskin','rareskin','rareskinpreview','rareskinvariation','rareskincaptureconfig','colorfulskin','colorfulskinconfig','herofashion','fashionconfig','heroconfig','herocustom','itemqualityresource','weaponconfig','weaponitem','characterconfig','actorvisualpart','actortemp','rareitem','redtiprareitem'}


def save(name, obj):
    target=OUT/name;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(obj,ensure_ascii=False,indent=2), 'utf-8')


def sha(b):return hashlib.sha256(b).hexdigest()


def block(*args,**kwargs):raise ValueError('Automatic dependency lookup disabled')


def index():
    (OUT/'index').mkdir(parents=True,exist_ok=True)
    ap.OUTPUT=OUT/'index'
    data=ap.extract_index(GAME)
    audit=json.loads((OUT/'index/index-audit.json').read_text('utf-8'))
    records=[]
    for m in re.finditer(rb'\x20[0-9a-f]{32}\x20[0-9a-f]{32}',data):
        value,pos,start=ap.read_index_string(data,m.end()+4)
        if not re.fullmatch(r'[a-z0-9]/[a-z0-9]/[a-z0-9_]+',value):continue
        first=data[m.start()+1:m.start()+33].decode('ascii');second=data[m.start()+34:m.end()].decode('ascii')
        size=struct.unpack_from('<I',data,m.end())[0]
        sentinel,flags,count=struct.unpack_from('<iiH',data,pos);pos+=10
        if (sentinel,flags)!=(-1,1):raise ValueError('Current test-server index grammar changed')
        paths=[]
        for _ in range(count):
            path,pos,offset=ap.read_index_string(data,pos)
            if not path.startswith(('assets/','packages/')):raise ValueError('Asset prefix changed')
            paths.append({'path':path,'offset':hex(offset)})
        records.append({'bundle':value,'bytes':size,'md5':second,'hash_first':first,'index_start':start,'index_end':pos,'record_flags':flags,'assets':paths})
    assert len({r['bundle'] for r in records})==len(records)
    baseline=BASE/'artifacts/game-research/combat/asset-paths.json'
    oldpaths={r['path'] for r in json.loads(baseline.read_text('utf-8'))} if baseline.exists() else set()
    oldbundles={}
    oldindex=BASE/'artifacts/game-research/combat/appres-index.dat'
    if oldindex.exists():
        old=oldindex.read_bytes()
        for m in re.finditer(rb'\x20[0-9a-f]{32}\x20[0-9a-f]{32}',old):
            b,_,_=ap.read_index_string(old,m.end()+4)
            oldbundles[b]=old[m.start()+34:m.end()].decode('ascii')
    clue=re.compile(r'zhexing|rareskin|rare_skin|mutatable|rarequali|rareitem',re.I)
    rows=[];configpaths=[];newpaths=[]
    for r in records:
        for p in r['assets']:
            row={**p,'bundle':r['bundle'],'source_bytes':r['bytes'],'new_path_vs_20261020':p['path'] not in oldpaths,'bundle_changed':oldbundles.get(r['bundle'])!=r['md5']}
            if clue.search(p['path']):rows.append(row)
            if Path(p['path']).suffix=='.bytes' and (Path(p['path']).stem.lower() in CONFIGS or ('rare' in Path(p['path']).stem.lower())):configpaths.append(row)
            if row['new_path_vs_20261020'] and re.search(r'/actor_|/weapon_total/|/character/|/mutatable/|/ui/',p['path']):newpaths.append(row)
    manifest=(Path(r'D:\Games\Steam\steamapps\appmanifest_1402480.acf')).read_text('utf-8')
    build=re.search(r'"buildid"\s+"(\d+)"',manifest)[1]
    last=int(re.search(r'"LastUpdated"\s+"(\d+)"',manifest)[1])
    snapshot={'game':str(GAME),'appid':1402480,'buildid':build,'steam_last_updated':datetime.datetime.fromtimestamp(last,datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'index':audit,'bundles':len(records),'paths':sum(len(r['assets']) for r in records),'keyword_paths':len(rows),'config_paths':len(configpaths),'new_selected_paths':len(newpaths),'baseline_note':'2026-10-20 commercial snapshot; a difference is not an unreleased identity proof.'}
    save('snapshot.json',snapshot)
    save('index/bundles.json',[{k:v for k,v in r.items() if k!='assets'} for r in records])
    save('keyword-paths.json',rows);save('config-paths.json',configpaths);save('new-selected-paths.json',newpaths)
    sp.ROOT=GAME;sp.COMBAT=OUT/'index';sp.OUT=OUT;ap.OUTPUT=OUT
    record_map={r['bundle']:r for r in records}
    def current_bundle_record(raw,bundle):
        if raw is not data:raise ValueError('Unexpected index bytes')
        r=record_map[bundle]
        return {'bundle':bundle,'index_data_bundle_offset':hex(r['index_start']),'index_record_end':hex(r['index_end']),'asset_count':len(r['assets']),'assets':[{'path':p['path'],'index_data_offset':p['offset']} for p in r['assets']],'declared_size':r['bytes'],'index_hash_first_unknown_semantics':r['hash_first'],'index_hash_second_md5':r['md5']}
    sp.bundle_record=current_bundle_record
    stat=(GAME/'NarakaBladepoint_Data/StreamingAssets/AppRes.info').stat()
    context=(data,audit,(stat.st_size,stat.st_mtime_ns))
    print(json.dumps({k:v for k,v in snapshot.items() if k not in ['index','game']},ensure_ascii=False),flush=True)
    return records,context


def directory(bundle,context):
    st.BUNDLE=bundle;st.TARGETS=[];st.SOURCE=GAME/'NarakaBladepoint_Data/StreamingAssets'/bundle;st.OUT=OUT/'directories'/bundle.split('/')[-1]
    return st.directory(index_context=context)


def config_scan(records,context):
    selected=collections.defaultdict(list)
    for r in records:
        for p in r['assets']:
            stem=Path(p['path']).stem.lower()
            if p['path'].endswith('.bytes') and (stem in CONFIGS or stem in {'game_rare_skin_config','game_colorful_skin_config'}):selected[r['bundle']].append(p['path'])
    exports=[];payloads={};failures=[]
    SerializedFile.load_dependencies=block;Environment.find_file=block
    for bundle,paths in selected.items():
        reader=None
        try:
            audit=directory(bundle,context);node=next(n for n in audit['nodes'] if n['flags']==4);reader=sa.LazyCab(audit,node);env=UnityPy.load(reader)
            for logical in paths:
                ref=env.file.container[logical];assert ref.m_FileID==0
                obj=env.file.objects[ref.m_PathID];assert obj.type.name=='TextAsset' and obj.byte_size<16*1024*1024
                raw=obj.get_raw_data();n=struct.unpack_from('<I',raw)[0];assert n<256
                name=raw[4:4+n].decode();pos=(4+n+3)//4*4;size=struct.unpack_from('<I',raw,pos)[0];payload=raw[pos+4:pos+4+size]
                assert len(payload)==size and not any(raw[pos+4+size:])
                target=OUT/'configs/raw'/(name+'.bytes');target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(payload)
                payloads[name]=payload
                exports.append({'path':logical,'name':name,'bundle':bundle,'bundle_sha256':audit['source_sha256'],'cab':node['name'],'path_id':str(obj.path_id),'offset':obj.byte_start,'bytes':size,'payload_sha256':sha(payload)})
            stat=Path(audit['source']).stat()
            assert (stat.st_size,stat.st_mtime_ns)==(audit['source_bytes'],audit['source_mtime_ns'])
            print(json.dumps({'config_bundle':bundle,'objects':len(paths),'decoded_bytes':reader.total_decoded}),flush=True)
        except Exception as e:failures.append({'bundle':bundle,'paths':paths,'error':str(e)});print(str(e),flush=True)
        finally:
            if reader:reader.close()
    save('configs/source-evidence.json',{'exports':exports,'failures':failures})
    weapon_name=next((n for n in payloads if n.lower()=='weaponskin'),None)
    if not weapon_name:raise ValueError('WeaponSkin not found for independent seed recovery')
    seed,period=recover_candidate(payloads[weapon_name],weapon_name)
    tables=[];allrows=[];decodedfiles=[]
    for name,payload in payloads.items():
        if name.startswith('game_'):continue
        plain,key=decode(payload,name,seed)
        if plain[:8]!=b'DDBL\1\0\0\0':failures.append({'name':name,'error':'DDBL header invalid'});continue
        dest=OUT/'configs/decoded'/(name+'.ddbl');dest.parent.mkdir(exist_ok=True);dest.write_bytes(plain)
        try:
            info=parse_indexed(plain,name)
            for t in info['tables']:
                tables.append({'file':name,'name':t['name'],'row_count':t['row_count'],'key_encoding':t.get('key_encoding'),'exact_end':t.get('exact_end')})
                if not t['rows']:continue
                if t['key_encoding'] not in ['u32','uint32','int32','empty_no_key_evidence']:
                    # The parser's exact key label is retained; numeric ID must also match row head below.
                    pass
                for ri,r in enumerate(t['rows']):
                    raw=plain[r['offset']:r['offset']+r['bytes']]
                    if len(raw)<4:continue
                    ident=struct.unpack_from('<I',raw)[0]
                    if t['key_encoding']!='word32' or r['key']!=ident:continue
                    strings=nr.strings(raw,r['offset'])
                    allrows.append({'file':name,'table':t['name'],'id':ident,'row_index':ri,'offset':r['offset'],'bytes':r['bytes'],'sha256':sha(raw),'strings':strings,'head96':raw[:96].hex()})
            decodedfiles.append({'name':name,'sha256':sha(plain),'tables':len(info['tables']),'rows':info['total_rows'],'exact_file_consumption':info['exact_file_consumption']})
        except Exception as e:failures.append({'name':name,'error':'row parse: '+str(e)})
    save('configs/decode-audit.json',{'seed_sha256':sha(seed),'seed_recovery_period':period,'decoded':decodedfiles,'tables':tables,'failures':failures})
    save('configs/all-rows.json',allrows)
    clues=[r for r in allrows if 'rareskin' in r['file'].lower() or any('谪星' in s['value'] or re.search(r'zhexing',s['value'],re.I) for s in r['strings'])]
    save('configs/rare-rows.json',clues)
    print(json.dumps({'decoded_configs':len(decodedfiles),'rows':len(allrows),'clue_rows':len(clues),'failures':failures,'tables':tables},ensure_ascii=False),flush=True)


def identity(records):
    rows=json.loads((OUT/'configs/all-rows.json').read_text('utf-8'));by={(r['table'],r['id']):r for r in rows};files={}
    def raw(r):
        if r['file'] not in files:files[r['file']]=(OUT/'configs/decoded'/(r['file']+'.ddbl')).read_bytes()
        value=files[r['file']][r['offset']:r['offset']+r['bytes']];assert sha(value)==r['sha256'];return value
    def name(r):
        value=raw(r);text,pos=read_str(value,4);return text,pos
    quality={r['id']:name(r)[0] for r in rows if r['table']=='ItemQualityResource_QualityRef'}
    types={r['id']:name(r)[0] for r in rows if r['table']=='WeaponItem_WeaponItemType'}
    old=json.loads((BASE/'artifacts/game-research/chain-sword-star/names/all-rows.json').read_text('utf-8'))
    oldrare={r['id'] for r in old if r['table']=='RareSkin_RareSkin'}
    linked=[]
    for r in rows:
        if r['table']!='RareSkin_RareSkin':continue
        rid,kind,skin=struct.unpack_from('<III',raw(r));target=by[('WeaponSkin_WeaponSkin' if kind==20 else 'FashionConfig_FashionBody',skin)]
        n,pos=name(target);data=raw(target);q=struct.unpack_from('<I' if kind==20 else '<H',data,pos)[0]
        assert q in quality
        row={'rare_id':rid,'kind':kind,'skin_id':skin,'name':n,'quality_code':q,'quality_label':quality[q],'new_rare_id_vs_baseline':rid not in oldrare,'rare_row':r,'skin_row':target,'variations':[],'preview_rows':[]}
        if kind==20:
            battle=by['WeaponSkin_WeaponBattleSkin',skin];typ=struct.unpack_from('<I',raw(battle),battle['bytes']-4)[0];assert typ in types
            row.update(weapon_type_code=typ,weapon_type=types[typ],battle_skin_row=battle)
        else:
            aid=struct.unpack_from('<I',data,pos+16)[0];row['actor_id']=aid
            if ('CharacterConfig_ActorTemp',aid) in by:
                actor=by['CharacterConfig_ActorTemp',aid];_,a=name(actor);ab=raw(actor);count=struct.unpack_from('<I',ab,a+5)[0];assert count<30
                parts=struct.unpack_from('<'+'I'*count,ab,a+9)
                row['actor_row']=actor;row['visual_parts']=[by['CharacterConfig_ActorVisualPart',v] for v in parts]
        rdata=raw(r)
        variations={v['id']:v for v in rows if v['table']=='RareSkin_Variation'}
        named_ids={v['id'] for v in variations.values() if any(n in s['value'] for s in v['strings'])}
        vectors=[]
        if named_ids:
            for at in range(len(rdata)-5):
                if rdata[at]!=1:continue
                count=struct.unpack_from('<I',rdata,at+1)[0]
                if not 1<=count<=10 or at+5+count*4>len(rdata):continue
                values=list(struct.unpack_from('<'+'I'*count,rdata,at+5))
                if named_ids.issubset(values) and len(set(values))==count and all(v in variations for v in values):vectors.append((at,values))
        if vectors:
            assert len(vectors)==1, (rid,vectors)
            row['variation_vector']={'offset_in_row':vectors[0][0],'nullable_marker':1,'count':len(vectors[0][1]),'ids':vectors[0][1]}
            row['variations']=[variations[v] for v in vectors[0][1]]
        else:row['variations']=[variations[v] for v in sorted(named_ids)]
        for other in rows:
            if other['table']=='RareSkinPreview_RareSkinPreview' and struct.unpack_from('<I',raw(other),4)[0]==rid:row['preview_rows'].append(other)
        linked.append(row)
    new=[r for r in linked if r['new_rare_id_vs_baseline']]
    summary={'all_count':len(linked),'baseline_count':len(oldrare),'quality_reference':quality,'new':new,'all_identities':[{k:r[k] for k in ['rare_id','kind','skin_id','name','quality_label','new_rare_id_vs_baseline']} for r in linked],'limits':['Configuration names and identities are confirmed in this local snapshot, but release dates and server activation are not.','Need_replace and old model paths must not be presented as final new models.']}
    save('identity-evidence.json',summary)
    for r in new:print(json.dumps({'identity':{k:r[k] for k in ['rare_id','skin_id','name','quality_label']},'weapon':r.get('weapon_type'),'actor':r.get('actor_id'),'parts':[[s['value'] for s in v['strings']] for v in r.get('visual_parts',[])],'variations':[v['id'] for v in r['variations']],'preview_rows':len(r['preview_rows'])},ensure_ascii=False),flush=True)
    return summary


def assets(records,context):
    patterns=['yaodaoji_lv_ss2','yaodaoji_hair_lv_s16','blade_saiboss','lanmeng_s_zhexingweiba']
    candidates=[]
    for r in records:
        for p in r['assets']:
            if any(term in p['path'] for term in patterns):candidates.append({**p,'bundle':r['bundle'],'bytes':r['bytes']})
    save('asset-candidates.json',candidates)
    selected=collections.defaultdict(list)
    for r in candidates:
        if r['path'].endswith(('.fbx','.prefab','.asset')) and not '/hair_custom_data/' in r['path'] and not 'processed.asset' in r['path']:selected[r['bundle']].append(r['path'])
    summaries=[];failures=[];SerializedFile.load_dependencies=block;Environment.find_file=block
    for bundle,paths in selected.items():
        reader=None
        try:
            audit=directory(bundle,context);node=next(n for n in audit['nodes'] if n['flags']==4);reader=sa.LazyCab(audit,node);env=UnityPy.load(reader)
            ab=next(o for o in env.file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
            for logical in paths:
                ref=env.file.container[logical];assert ref.m_FileID==0;obj=env.file.objects[ref.m_PathID]
                tree=obj.read_typetree(check_read=True)
                if obj.type.name=='MonoBehaviour':save('assets/'+Path(logical).stem+'.json',tree)
                entry=next(v for p,v in ab['m_Container'] if p==logical)
                preload=ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
                kinds=collections.Counter();meshes=[];renderers=[];monos=[]
                for pointer in preload:
                    if pointer['m_FileID'] or pointer['m_PathID'] not in env.file.objects:continue
                    dep=env.file.objects[pointer['m_PathID']];kinds[dep.type.name]+=1
                    if dep.type.name=='Mesh':
                        t=dep.read_typetree(check_read=True);meshes.append({'path_id':str(dep.path_id),'name':t.get('m_Name'),'vertices':t.get('m_VertexData',{}).get('m_VertexCount'),'submeshes':len(t.get('m_SubMeshes',[]))})
                    if dep.type.name=='SkinnedMeshRenderer':
                        t=dep.read_typetree(check_read=True);renderers.append({'path_id':str(dep.path_id),'mesh':t['m_Mesh'],'materials':t['m_Materials']})
                    if dep.type.name=='MonoBehaviour':
                        try:
                            t=dep.read_typetree(check_read=True)
                            monos.append({'path_id':str(dep.path_id),'fields':list(t),'name':t.get('m_Name')})
                        except Exception as e:monos.append({'path_id':str(dep.path_id),'error':str(e)})
                summaries.append({'path':logical,'bundle':bundle,'source_sha256':audit['source_sha256'],'cab':node['name'],'path_id':str(obj.path_id),'type':obj.type.name,'name':tree.get('m_Name'),'object_sha256':sha(obj.get_raw_data()),'object_bytes':obj.byte_size,'preload_local_types':kinds,'meshes':meshes,'renderers':renderers,'monobehaviours':monos})
            stat=Path(audit['source']).stat();assert (stat.st_size,stat.st_mtime_ns)==(audit['source_bytes'],audit['source_mtime_ns'])
            print(json.dumps({'asset_bundle':bundle,'selected':len(paths),'decoded_bytes':reader.total_decoded}),flush=True)
        except Exception as e:failures.append({'bundle':bundle,'paths':paths,'error':str(e)});print('ASSET ERROR '+str(e),flush=True)
        finally:
            if reader:reader.close()
    save('assets/evidence.json',{'selected_paths':sum(map(len,selected.values())),'objects':summaries,'failures':failures})
    print(json.dumps({'asset_objects':len(summaries),'failures':failures,'mesh_paths':[(r['path'],len(r['meshes'])) for r in summaries if r['meshes']]},ensure_ascii=False),flush=True)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--configs',action='store_true');p.add_argument('--assets',action='store_true');args=p.parse_args()
    records,context=index()
    if args.configs:config_scan(records,context)
    if args.configs or args.assets:identity(records)
    if args.assets:assets(records,context)


if __name__=='__main__':main()
