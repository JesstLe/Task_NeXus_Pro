import json,sys,struct
from pathlib import Path
from decode_star_face_presets import parse,OUT
import test_server_stars as t
import render_test_stars as r
sys.stdout.reconfigure(encoding='utf-8');r.OUT=OUT/'cosmetics';r.OUT.mkdir(exist_ok=True)
items=json.loads((OUT/'makeup-item-rows.json').read_text('utf-8'));fields=parse((OUT/'avatar_face_cosmetic_archive.bytes').read_bytes());keys=[v.decode() for f,w,v in fields if f==2];blobs=[v for f,w,v in fields if f==1];assert len(keys)==len(blobs)
archive=dict(zip(keys,blobs));selected=[];paths=set()
for item in items:
    key=next((v['value'] for v in item['strings'] if v['value'].startswith(('female_asian/','male_asian/'))),None)
    if key not in archive:continue
    sub=parse(archive[key]);record=parse(next(v for f,w,v in sub if f==1 and w==2));props={}
    for f,w,v in record:
        if w==0:props[str(f)]=v
        elif w==5:props[str(f)]=struct.unpack('<f',v)[0]
        elif w==2:
            try:text=v.decode('utf-8')
            except UnicodeDecodeError:text=None
            if text is not None and all(c.isprintable() for c in text):
                props[str(f)]=text
                if text.lower().startswith('assets/') and text.lower().endswith('.png'):paths.add(text.lower())
            else:
                try:props[str(f)]={str(k):struct.unpack('<f',b)[0] if wire==5 else b for k,wire,b in parse(v)}
                except ValueError:props[str(f)]={'raw':v.hex()}
    selected.append({'id':item['id'],'key':key,'properties':props})
records,context=t.index();locations={p['path']:rec['bundle'] for rec in records for p in rec['assets'] if p['path'] in paths};assert set(locations)==paths
t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;assets=r.Assets(context);images={}
try:
    for path,bundle in locations.items():
        file=assets.open(bundle);ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True);entry=next(v for p,v in ab['m_Container'] if p==path);b,obj=assets.resolve(bundle,entry['asset']);key=assets.texture(b,obj);images[path]={**assets.textures[key],'file':str((r.OUT/assets.textures[key]['file']).resolve())}
    payload={'items':selected,'images':images}
    (OUT/'cosmetic-assets.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps({'items':[(i['id'],i['key']) for i in selected],'images':len(images)},ensure_ascii=False))
finally:
    for reader,file in assets.files.values():reader.close()
