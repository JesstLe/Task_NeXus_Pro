"""Fetch a small explicit set of CC0 photographic PBR assets for the requested garden."""
import json,urllib.request,hashlib,concurrent.futures
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender/garden-assets';OUT.mkdir(exist_ok=True)
HEADERS={'User-Agent':'TN-Local-Blender-Preview/1.0 (personal project)'}
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers=HEADERS),timeout=60) as response:return response.read()
def asset(name):
    meta=json.loads(get('https://api.polyhaven.com/files/'+name));selected=[]
    roles={'albedo':['diff','Diffuse'],'normal':['nor_gl'],'roughness':['rough','Rough']}
    if 'puresky' in name:roles={'environment':['hdri']}
    for role,keys in roles.items():
        key=next((k for k in keys if k in meta),None)
        if key is None:continue
        res='4k' if role=='environment' else '2k';formats=meta[key][res]
        fmt=next(f for f in (['hdr','exr'] if role=='environment' else ['jpg','png','exr']) if f in formats)
        record=formats[fmt];target=OUT/(name+'_'+role+'.'+fmt)
        if not target.exists() or target.stat().st_size!=record['size']:target.write_bytes(get(record['url']))
        assert target.stat().st_size==record['size']
        selected.append({'role':role,'file':target.name,'url':record['url'],'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
    return {'name':name,'source':'https://polyhaven.com/a/'+name,'license':'CC0','maps':selected}

if __name__=='__main__':
    names=['grey_roof_tiles','bark_willow','cobblestone_floor_08','rock_face','qwantani_dusk_2_puresky']
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:assets=list(pool.map(asset,names))
    (OUT/'manifest.json').write_text(json.dumps({'license_source':'https://polyhaven.com/license','assets':assets},indent=2),'utf-8')
    print(json.dumps({'assets':len(assets),'maps':sum(len(a['maps']) for a in assets),'bytes':sum(m['bytes'] for a in assets for m in a['maps'])}))
