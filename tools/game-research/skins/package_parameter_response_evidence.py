"""Compare decoded render pixels and make a labeled source-value comparison."""
from pathlib import Path
import json,sys,hashlib
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools/game-research/python'))
from PIL import Image,ImageChops,ImageStat,ImageDraw,ImageFont
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
base=OUT/'parameter-response'
names=['color_648','color_649','color_000']
images=[Image.open(base/(n+'.png')).convert('RGB') for n in names]
same_diff=ImageStat.Stat(ImageChops.difference(images[0],images[1]))
different_diff=ImageStat.Stat(ImageChops.difference(images[0],images[2]))
same_mean=sum(same_diff.mean)/3;different_mean=sum(different_diff.mean)/3
assert same_mean<.1 and different_mean>same_mean+1
report={'color_648_to_649_mean_pixel_difference':same_mean,'color_648_to_0_mean_pixel_difference':different_mean,'rgb_hashes':{n:hashlib.sha256(i.tobytes()).hexdigest() for n,i in zip(names,images)},'other_dimensions':[650,912,0],'mapping_remains_partial':True}
(base/'pixel-comparison.json').write_text(json.dumps(report,indent=2),'utf-8')
canvas=Image.new('RGB',(1620,835),'#111923');draw=ImageDraw.Draw(canvas)
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',25)
small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',21)
for index,(picture,label) in enumerate(zip(images,['颜色 648','颜色 649 · 同一区间','颜色 0 · 跨区间'])):
    canvas.paste(picture.resize((540,720),Image.Resampling.LANCZOS),(index*540,60))
    draw.text((index*540+20,15),label,font=font,fill='#edf3f6')
draw.text((20,795),'其余数值固定为 650 / 912 / 0；当前仅部分材质与显隐已还原',font=small,fill='#bac8d0')
canvas.save(OUT/'星格参数响应对照.png')
sys.stdout.reconfigure(encoding='utf-8');print(json.dumps(report))
