from pathlib import Path
import json,hashlib,zipfile
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/kurumi-custom-5s';DEST=OUT/'交付-面部校准'
names=['胡桃-面部校准.blend','胡桃-面部校准-5秒.mp4','面部对照.png','正面近景.png','侧面-20.png','侧面+20.png','影片近景.png','动作检查.png','使用说明.txt']
files=[DEST/n for n in names];assert all(f.is_file() for f in files)
video=json.loads((OUT/'face-calibration/video-audit.json').read_text('utf8'));assert video['full_decode_pass']
native=json.loads((OUT/'face-calibration/portable-audit.json').read_text('utf8'));assert native['cold_reopen']
manifest={'files':[{'name':f.name,'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in files],
          'video':video,'native':native,'visual_review':['frontal','left and right 20 degrees','encoded contact sheet','final video closeup'],
          'exact_game_import_equivalence':'unverified; this delivery explicitly includes a reference sculpt layer'}
archive=OUT/'胡桃-面部校准-交付.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in files:z.write(f,f.name)
with zipfile.ZipFile(archive) as z:assert z.testzip() is None and set(z.namelist())==set(names)
manifest['archive']={'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
(OUT/'face-calibration/delivery-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),'utf8')
print('KURUMI_CALIBRATION_ARCHIVE_PASS',archive.stat().st_size)
