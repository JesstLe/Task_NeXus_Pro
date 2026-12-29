"""One final evidence check of the current test-server snapshot and new identities."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import collections
import test_server_stars as t


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    # Re-parse current index with all its boundaries; no old index is substituted.
    records,context=t.index()
    identity=t.identity(records)
    assert [(r['rare_id'],r['skin_id'],r['quality_code']) for r in identity['new']]==[(1033,3400718,5),(1034,2310486,4)]
    assert [[v['id'] for v in r['variations']] for r in identity['new']]==[[1111,1112,1113,1114],[1115,1116,1117]]
    rows=json.loads((t.OUT/'configs/all-rows.json').read_text('utf-8'))
    files={}
    for row in rows:
        if row['file'] not in files:files[row['file']]=(t.OUT/'configs/decoded'/(row['file']+'.ddbl')).read_bytes()
        raw=files[row['file']][row['offset']:row['offset']+row['bytes']]
        assert t.sha(raw)==row['sha256'] and struct.unpack_from('<I',raw)[0]==row['id']
    decode=json.loads((t.OUT/'configs/decode-audit.json').read_text('utf-8'))
    assert not decode['failures'] and all(r['exact_file_consumption'] for r in decode['decoded'])
    sources=json.loads((t.OUT/'configs/source-evidence.json').read_text('utf-8'))
    for row in sources['exports']:
        assert t.sha((t.OUT/'configs/raw'/(row['name']+'.bytes')).read_bytes())==row['payload_sha256']
    rule_summary=[]
    for filename in ['ch_f_japan_yaodaoji_lv_ss2_rule.json','ch_f_japan_yaodaoji_hair_lv_s16_rule.json','wp_blade_saiboss_rule.json']:
        rule=json.loads((t.OUT/'assets'/filename).read_text('utf-8'))
        rule_summary.append({'name':rule['m_Name'],'used_digits':rule['usedDigitCount'],'dimension_ranges':[r['digitRange'] for r in rule['dimensionIdConfigs']],'groups':[r['groupName'] for r in rule['ruleGroups']]})
    assert [r['used_digits'] for r in rule_summary]==[10,10,8]
    t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    selected=collections.defaultdict(list)
    for bundle in records:
        for asset in bundle['assets']:
            if 'blade_saiboss' in asset['path'] and asset['path'].endswith('.mesh'):selected[bundle['bundle']].append(asset['path'])
    meshes=[]
    for bundle,paths in selected.items():
        audit=t.directory(bundle,context);node=next(n for n in audit['nodes'] if n['flags']==4)
        reader=t.sa.LazyCab(audit,node)
        try:
            env=t.UnityPy.load(reader)
            for logical in paths:
                ptr=env.file.container[logical];assert ptr.m_FileID==0
                obj=env.file.objects[ptr.m_PathID];assert obj.type.name=='Mesh'
                tree=obj.read_typetree(check_read=True)
                meshes.append({'path':logical,'bundle':bundle,'cab':node['name'],'source_sha256':audit['source_sha256'],'path_id':str(obj.path_id),'name':tree['m_Name'],'vertices':tree['m_VertexData']['m_VertexCount'],'submeshes':len(tree['m_SubMeshes']),'raw_sha256':t.sha(obj.get_raw_data())})
        finally:reader.close()
    assert len(meshes)==12 and all(m['vertices']>0 for m in meshes)
    t.save('assets/weapon-mesh-evidence.json',meshes)
    evidence=json.loads((t.OUT/'assets/evidence.json').read_text('utf-8'));assert len(evidence['objects'])==45 and not evidence['failures']
    guard=[]
    for directory in (t.OUT/'directories').glob('*/directory-audit.json'):
        item=json.loads(directory.read_text('utf-8'));stat=Path(item['source']).stat()
        assert (stat.st_size,stat.st_mtime_ns)==(item['source_bytes'],item['source_mtime_ns'])
        guard.append(item['bundle'])
    appres=t.GAME/'NarakaBladepoint_Data/StreamingAssets/AppRes.info'
    assert t.sha(appres.read_bytes())==context[1]['sha256']
    result={'status':'passed','config_objects':len(sources['exports']),'decoded_configs':len(decode['decoded']),'numeric_rows_verified':len(rows),'rare_main_rows':identity['all_count'],'new_rare_main_rows':2,'hero_variations':4,'weapon_variations':3,'core_asset_objects':len(evidence['objects']),'weapon_mesh_objects':len(meshes),'rule_summaries':rule_summary,'source_stat_guards_passed':len(guard),'appres_fingerprint_unchanged':True,'limits':['Package paths and matching refinement dimensions are not a complete skin-ID to final-model binding.','No server activation, official release schedule or rendered game effect was checked.']}
    t.save('verification.json',result)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
