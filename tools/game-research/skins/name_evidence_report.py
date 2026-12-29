"""Build compact, reproducible identity evidence from validated row directories.

Field names below describe observed positions, not recovered game source types.
"""
from pathlib import Path
import collections
import hashlib
import json
import struct

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/chain-sword-star/names'

def main():
    rows=json.loads((OUT/'all-rows.json').read_text('utf-8'))
    bykey={(r['table'],r['id']):r for r in rows}
    files={r['file']:(OUT/(r['file']+'.decoded.bin')).read_bytes() for r in rows}
    exports=json.loads((OUT/'xls-evidence.json').read_text('utf-8'))
    exp={x['name']:x for x in exports['exports']}
    source=json.loads((ROOT/'artifacts/game-research/combat/fab72152d7112058/block-audit.json').read_text('utf-8'))

    def bytes_for(r):
        a=int(r['offset'],16);return files[r['file']][a:a+r['length']]

    def evidence(r):
        result=dict(r)
        result['cab_raw_row_offset']=hex(int(exp[r['file']]['payload_cab_offset'],16)+int(r['offset'],16))
        result['cab_offset_note']='XOR preserves byte positions; bytes at this CAB offset remain masked.'
        return result

    def first_name(r):
        d=bytes_for(r);n,=struct.unpack_from('<I',d,4)
        return d[8:8+2*n].decode('utf-16-le'),8+2*n

    quality={r['id']:first_name(r)[0] for r in rows if r['table']=='ItemQualityResource_QualityRef'}
    weapon_types={r['id']:first_name(r)[0] for r in rows if r['table']=='WeaponItem_WeaponItemType'}
    qcounts=collections.Counter();tcounts=collections.Counter()
    for r in rows:
        if r['table']=='WeaponSkin_WeaponSkin':
            name,pos=first_name(r);q,=struct.unpack_from('<I',bytes_for(r),pos)
            assert q==0 or q in quality;qcounts[q]+=1
        if r['table']=='WeaponSkin_WeaponBattleSkin':
            typ,=struct.unpack_from('<I',bytes_for(r),r['length']-4)
            assert typ==0 or typ in weapon_types;tcounts[typ]+=1

    chain=[]
    for ident in [2312127,2312113]:
        mainrow=bykey['WeaponSkin_WeaponSkin',ident]
        name,pos=first_name(mainrow);q,=struct.unpack_from('<I',bytes_for(mainrow),pos)
        battle=bykey['WeaponSkin_WeaponBattleSkin',ident]
        typ,=struct.unpack_from('<I',bytes_for(battle),battle['length']-4)
        record={'id':ident,'name':name,'quality_code':q,'quality_label':quality[q],
                'quality_decoded_offset':hex(int(mainrow['offset'],16)+pos),
                'weapon_type_code':typ,'weapon_type_name':weapon_types[typ],
                'weapon_type_decoded_offset':hex(int(battle['offset'],16)+battle['length']-4),
                'skin_row':evidence(mainrow),'battle_row':evidence(battle)}
        replace=bykey.get(('WeaponSkin_WeaponSkinReplace',ident))
        if replace:record['replace_row']=evidence(replace)
        chain.append(record)

    rare=[]
    for r in rows:
        if r['table']!='RareSkin_RareSkin':continue
        ident,kind,skin=struct.unpack_from('<III',bytes_for(r))
        target=bykey.get(('WeaponSkin_WeaponSkin' if kind==20 else 'FashionConfig_FashionBody',skin))
        rare.append({'rare_id':ident,'kind_at_4':kind,'skin_id_at_8':skin,'offset':r['offset'],
                     'name':first_name(target)[0] if target else None,'target_table':target['table'] if target else None,
                     'target_offset':target['offset'] if target else None})

    fashion=[]
    for ident in [3402712,3402733,3402734,3402735]:
        r=bykey['FashionConfig_FashionBody',ident]
        name,pos=first_name(r);raw=bytes_for(r)
        q,=struct.unpack_from('<H',raw,pos)
        actorid,=struct.unpack_from('<I',raw,pos+16)
        actor=bykey['CharacterConfig_ActorTemp',actorid]
        _,ap=first_name(actor);araw=bytes_for(actor)
        count,=struct.unpack_from('<I',araw,ap+5)
        assert count<20
        parts=list(struct.unpack_from('<'+'I'*count,araw,ap+9))
        resolved=[bykey['CharacterConfig_ActorVisualPart',p] for p in parts]
        fashion.append({'id':ident,'name':name,'quality_code_u16':q,'quality_label':quality[q],
                        'quality_offset':hex(int(r['offset'],16)+pos),'actor_id_at_name_end_plus16':actorid,
                        'actor_id_offset':hex(int(r['offset'],16)+pos+16),'part_ids':parts,
                        'skin_row':evidence(r),'actor_row':evidence(actor),
                        'visual_parts':[evidence(p) for p in resolved]})
    punch=[]
    for r in rows:
        if r['table']=='WeaponSkin_WeaponSkin' and 2313000<=r['id']<2313100:
            name,pos=first_name(r);q,=struct.unpack_from('<I',bytes_for(r),pos)
            punch.append({'id':r['id'],'name':name,'quality_code':q,'quality_label':quality[q],
                          'offset':r['offset'],'presentation':[s['value'] for s in r['strings'] if s['value'].startswith('wp_presentation_')]})

    result={'source_bundle':source['source'],'source_sha256':source['source_sha256'],
            'source_bytes':source['source_bytes'],'source_index_record':source['index_record'],
            'cab':exports['source_cab'],'cab_sha256':exports['cab_sha256'],
            'payload_sources':exports['exports'],'quality_reference_rows':[evidence(bykey['ItemQualityResource_QualityRef',q]) for q in sorted(quality)],
            'quality_position_validation_all_weapon_skin_rows':dict(qcounts),
            'weapon_type_position_validation_all_battle_skin_rows':dict(tcounts),
            'chain_candidates':chain,'rare_skin_prefix_links':rare,
            'lanmeng_candidates_and_control':fashion,'punch_skin_inventory':punch,
            'limits':['Quality/type semantics are position-based cross-table evidence, not recovered generated field declarations.',
                      'Main RareSkin table has no blue-dream/lanmeng 34027xx or punch 23130xx link in this source snapshot.',
                      'New candidate lanmeng 3402734 still resolves to placeholder b0; no official display name or new model family confirmed.',
                      'No server configuration, release date or live-game verification was obtained.']}
    (OUT/'identity-evidence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'source_sha256':result['source_sha256'],'chain':[{'id':c['id'],'name':c['name'],'quality':c['quality_label'],'type':c['weapon_type_name']} for c in chain],
                      'rare_rows':len(rare),'lanmeng_rows':[{'id':x['id'],'name':x['name'],'parts':x['part_ids']} for x in fashion]},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
