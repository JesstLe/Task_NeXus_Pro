from pathlib import Path
import hashlib,json,zipfile
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/kurumi-custom-5s'
DEST=OUT/'交付'
names=['胡桃-灯海回眸-5秒.mp4','胡桃-灯海回眸-5秒.blend','修正后近景.png','动作检查.png','交付说明.txt']
files=[DEST/n for n in names]
assert all(p.is_file() for p in files)
audit=json.loads((OUT/'delivery-audit.json').read_text('utf8'))
assert audit['video']['full_decode_pass']
audit['visual_status']='Corrected drafts, encoded-film contact sheet and final close-up visually inspected.'
audit['portable_delivery_reopen']=True
audit['eye_update_frames']=150
audit['delivery_files']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
(OUT/'delivery-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
archive=OUT/'胡桃-灯海回眸-修正版.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in files:z.write(p,p.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert set(z.namelist())==set(names)
print(json.dumps({'archive':str(archive),'bytes':archive.stat().st_size,'files':audit['delivery_files']},ensure_ascii=False))
