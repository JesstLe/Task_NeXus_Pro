"""One module-level validation of exported geometry, images and provenance."""
import collections
import hashlib
import json
from pathlib import Path
import zipfile
import skin_probe as sp
from PIL import Image

base=sp.OUT;ex=base/'export'
records=json.loads((ex/'manifest.json').read_text('utf-8'))
checks={'source_files':[],'geometry':[],'images':[],'partial_objects':[]}
sources={r['source']:r['source_sha256'] for r in records}
for path,expected in sources.items():
    f=Path(path);actual=hashlib.sha256(f.read_bytes()).hexdigest()
    assert actual==expected,(path,'source fingerprint mismatch')
    checks['source_files'].append({'path':path,'sha256':actual,'unchanged':True})
for row in records:
    for kind,filename in row['exports'].items():
        path=(ex/filename).resolve()
        assert ex.resolve() in path.parents and path.is_file() and path.stat().st_size>0
        if kind=='obj':
            counts=collections.Counter();triangles=0;maxref=[0,0,0]
            for line in path.read_text('utf-8').splitlines():
                fields=line.split()
                if not fields:continue
                counts[fields[0]]+=1
                if fields[0]=='f':
                    assert len(fields)==4
                    triangles+=1
                    for vertex in fields[1:]:
                        for i,value in enumerate(vertex.split('/')):
                            if value:maxref[i]=max(maxref[i],int(value))
            assert counts['v']==row['mesh']['vertices'] and triangles==row['mesh']['triangles']
            assert all(maxref[i]<=counts[k] for i,k in enumerate(('v','vt','vn')))
            checks['geometry'].append({'path_id':row['path_id'],'file':filename,'vertices':counts['v'],'triangles':triangles})
        elif kind=='png':
            with Image.open(path) as im:
                assert list(im.size)==[row['image']['width'],row['image']['height']]
                im.verify()
            checks['images'].append(filename)
    if row.get('error'):
        assert 'raw' in row['exports']
        checks['partial_objects'].append({'path_id':row['path_id'],'cab':row['cab'],'type':row['type'],'error':row['error']})
for path in (base/'shared-textures').glob('*.png'):
    with Image.open(path) as im:im.verify()
    checks['images'].append(str(path.relative_to(base)))
archive=base/'deliverables/chain-sword-bingjian.zip'
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
checks['zip_crc_verified']=True
checks['summary']={'objects':len(records),'verified_meshes':len(checks['geometry']),
                   'verified_images':len(checks['images']),'partial_objects':len(checks['partial_objects'])}
(base/'validation.json').write_text(json.dumps(checks,ensure_ascii=True,indent=2),encoding='utf-8')
print(json.dumps(checks['summary']))
