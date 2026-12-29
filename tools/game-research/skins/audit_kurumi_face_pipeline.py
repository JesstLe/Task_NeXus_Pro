"""Investigate exact face schema and source facial-animation dependencies."""
import json,struct,sqlite3,sys
from pathlib import Path
from decode_star_face_presets import parse
from kurumi_sources import context,typed
import export_star_feature_prefabs as ef
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s/face-calibration'
FACE=ROOT/'artifacts/game-research/test-stars-20261103/blender/source/features/face'
OUT.mkdir(exist_ok=True)
base=json.loads((FACE/'face-base-ss2.json').read_text('utf8'))
presets=[]
for f,w,b in parse((FACE/'avatar_face_custom_data_archive.bytes').read_bytes()):
    fs=parse(b);name=next((v.decode() for f,w,v in fs if f==2 and w==2),'')
    if not name.startswith('female_asian_onmyoji'):continue
    ids=[v for f,w,v in fs if f==6 and w==0]
    assert ids==sorted(map(int,base)),name
    vals=[v for f,w,v in fs if f==7 and w==2]
    parameters={str(i):{str(f):struct.unpack('<f',v)[0] for f,w,v in parse(bb) if w==5} for i,bb in zip(ids,vals)}
    presets.append({'name':name,'ids':ids,'parameters':parameters})
(OUT/'hutao-source-presets.json').write_text(json.dumps(presets,ensure_ascii=False),'utf8')
if '--export-clips' in sys.argv:
    con=sqlite3.connect('file:'+(ROOT/'artifacts/game-research/animation-resource-catalog/resources.sqlite').as_posix()+'?mode=ro',uri=True)
    stems=['female_onmyoji_emote_face_idle_01_facial','female_hero_onmyoji_switch_hero_idle_01_facial','female_hero_onmyoji_use_hero_idle_01_facial']
    rows=con.execute('SELECT path,bundle FROM assets WHERE stem IN ('+','.join('?' for _ in stems)+')',stems).fetchall()
    assets=ef.FeatureAssets(context());clips=[]
    try:
        for path,bundle in rows:
            f=assets.open(bundle);ptr=f.container[path]
            rb,obj=assets.resolve(bundle,{'m_FileID':ptr.m_FileID,'m_PathID':ptr.m_PathID})
            tree=typed(obj)
            dest=OUT/(Path(path).stem+'.json');dest.write_text(json.dumps(tree,ensure_ascii=False),'utf8')
            clips.append({'path':path,'bundle':bundle,'type':obj.type.name,'file':str(dest),'keys':list(tree)})
            print('CLIP',path,obj.type.name,list(tree),flush=True)
        (OUT/'facial-clips.json').write_text(json.dumps(clips,ensure_ascii=False,indent=2),'utf8')
    finally:
        assets.close()
print('HUTAO_PRESET_ORDER_CHECK',len(presets),flush=True)
