"""Lay out the neutral closeups and a face-only enlargement without recoloring."""
from pathlib import Path
import json,zipfile,sys,re,hashlib
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender/top-star-analysis/presets-16';SRC=BASE/'近景';audit=json.loads((SRC/'audit.json').read_text('utf8'));assert len(audit['presets'])==16
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',23)
for filename,box,tile_size in [('16套妆发正脸总览.png',(0,105,640,745),(384,384)),('16套眉眼唇色细节.png',(195,395,445,605),(360,302))]:
    width,height=tile_size;canvas=Image.new('RGB',(width*4,(height+48)*4),(27,32,36));draw=ImageDraw.Draw(canvas)
    for i,row in enumerate(audit['presets']):
        x=(i%4)*width;y=(i//4)*(height+48)
        with Image.open(SRC/row['file']) as image:canvas.paste(image.convert('RGB').crop(box).resize(tile_size,Image.Resampling.LANCZOS),(x,y+48))
        draw.text((x+14,y+11),f'{row["index"]:02d}   妆发 {row["value"]:03d}',font=font,fill=(239,237,231))
    canvas.save(BASE/filename)
archive=BASE/'妖刀姬16套妆发近景.zip'
(BASE/'近景说明.txt').write_text('16套妆发同机位对照：使用现有模型和源预设，快速Eevee预览。\n关闭超频炽光，移除庭院和载机干扰，使用固定中性灯光；未使用AI生图、重画五官或人为加强色差。\n每格标注预设顺序与二孔妆发示例值。固定其他孔为颜色975、载机975、炽光0。\n正脸总览和眉眼唇色图由同一批单张裁切；此为Blender还原效果，不是正式服截图。\n16套主要是配色/妆容预设，不能据此认定游戏开放自由捏脸。\n','utf-8-sig')
hashes=[]
for row in audit['presets']:
    with Image.open(SRC/row['file']) as im:
        assert not any(re.search(r'[A-Za-z]:[\\/]',str(v)) for v in im.info.values());hashes.append(hashlib.sha256(im.convert('RGB').tobytes()).hexdigest())
assert len(set(hashes))==16
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for file in sorted(SRC.glob('*.png')):z.write(file,'单张/'+file.name)
    for name in ['16套妆发正脸总览.png','16套眉眼唇色细节.png','16套妆发数值表.csv','16套妆发参数.json','近景说明.txt']:z.write(BASE/name,name)
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
sys.stdout.reconfigure(encoding='utf8');print(json.dumps({'portraits':16,'archive_bytes':archive.stat().st_size,'seconds_total':round(sum(r['seconds'] for r in audit['presets']),2)},ensure_ascii=False))
