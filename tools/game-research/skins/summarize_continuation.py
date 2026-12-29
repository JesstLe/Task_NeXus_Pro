"""Summarize object-level battle and star evidence, without skin identity guesses."""
import json,collections
import continuation_probe as cp
import shared_textures as st
import star_assets as sa
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment

def main():
    audit=json.loads((cp.OUT/'audit.json').read_text('utf-8'))
    SerializedFile.load_dependencies=cp.blocked;Environment.find_file=cp.blocked
    materials=[x for x in audit['objects'] if x['type']=='Material']
    ids={x['shader']['m_PathID'] for x in materials}
    st.BUNDLE='5/b/5b3ef4d003274edb';st.TARGETS=[];st.SOURCE=cp.sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/st.BUNDLE;st.OUT=cp.OUT/'shader-directory'
    directory=st.directory();node=next(x for x in directory['nodes'] if x['flags']==4)
    reader=sa.LazyCab(directory,node)
    try:
        env=UnityPy.load(reader)
        paths=collections.defaultdict(list)
        for path,ref in env.file.container.items():
            if ref.m_FileID==0 and ref.m_PathID in ids:paths[str(ref.m_PathID)].append(path)
    finally:reader.close()
    battles={}
    for path in audit['scope']:
        if '/battle/male_chainsword/' in path:
            objects=[x for x in audit['objects'] if path in x['sources']]
            battles[path]={'types':dict(collections.Counter(x['type'] for x in objects)),
                'particle_ids':[x['path_id'] for x in objects if x['type']=='ParticleSystem'],
                'root_objects':[x for x in objects if x['type']=='GameObject' and x['name']==path.split('/')[-1].removesuffix('.prefab')]}
    punch=[x for x in materials if any('/weapon_total/punch/' in p for p in x['sources'])]
    tails=[x for x in materials if any('lanmeng' in p for p in x['sources'])]
    summary={'battle_prefabs':battles,'punch_material_count':len(punch),'tail_material_count':len(tails),
        'shader_paths':dict(paths),'punch_materials':[{'name':x['name'],'shader':x['shader'],'paths':paths[str(x['shader']['m_PathID'])]} for x in punch],
        'tail_materials':[{'name':x['name'],'shader':x['shader'],'paths':paths[str(x['shader']['m_PathID'])]} for x in tails],
        'target_tail_shader_reference_hits':sum(x['shader']['m_PathID']==8556679408887837704 for x in tails),
        'parse_errors':[x for x in audit['objects'] if 'parse_error' in x],
        'limits':['Material keyword/property support is not proof of a new star skin.','Battle names establish exact asset provenance, not runtime move timings.']}
    (cp.OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'battles':{p:v['types'] for p,v in battles.items()},'punch_materials':len(punch),'tail_materials':len(tails),'shader_paths':dict(paths),'parse_errors':len(summary['parse_errors'])},ensure_ascii=False))
if __name__=='__main__':main()
