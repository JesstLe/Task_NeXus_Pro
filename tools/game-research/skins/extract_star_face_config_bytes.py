import json,struct,sys,re
from pathlib import Path
import render_test_stars as r
import test_server_stars as t
sys.stdout.reconfigure(encoding='utf-8');out=t.OUT/'blender/source/features/face';r.OUT=out
records,context=t.index()
t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;assets=r.Assets(context)
try:
    f=assets.open('e/5/e50ef81ba77ae51a');ab=next(o for o in f.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
    for path,entry in ab['m_Container']:
        if not any(path.endswith('/'+s) for s in ['avatar_face_cosmetic_archive.bytes','avatar_face_custom_config_data_archive.bytes','avatar_face_custom_data_archive.bytes','avatar_face_custom_default_data_archive.bytes']):continue
        obj=f.objects[entry['asset']['m_PathID']];raw=obj.get_raw_data();n=struct.unpack_from('<I',raw)[0];pos=(4+n+3)//4*4;size=struct.unpack_from('<I',raw,pos)[0];payload=raw[pos+4:pos+4+size];assert len(payload)==size
        target=out/Path(path).name;target.write_bytes(payload)
        print(json.dumps({'file':target.name,'bytes':size,'head':payload[:32].hex(),'yaodaoji_hits':[m.start() for m in re.finditer(b'yaodaoji',payload)][:30],'strings':[x.decode('ascii') for x in re.findall(rb'[A-Za-z_][A-Za-z0-9_/.]{20,}',payload)[:30]]}))
finally:
    for reader,file in assets.files.values():reader.close()
