from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/kurumi-custom-5s'
cal=OUT/'face-calibration';dest=OUT/'交付-面部校准';dest.mkdir(exist_ok=True)
panels=[('参考图',cal/'reference-face.png',(309.5,159),201),
        ('修正前',cal/'face-front-textured.png',(500,475),218),
        ('本次校准',cal/'face-front-calibrated.png',(500,475),218)]
sheet=Image.new('RGB',(1500,590),(24,28,37));draw=ImageDraw.Draw(sheet)
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',23);small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',17)
for i,(label,path,(cx,cy),distance) in enumerate(panels):
    im=Image.open(path).convert('RGB');scale=184/distance
    panel=im.transform((500,500),Image.Transform.AFFINE,(1/scale,0,cx-250/scale,0,1/scale,cy-170/scale),Image.Resampling.BICUBIC,fillcolor=(35,35,35))
    sheet.paste(panel,(i*500,45));draw.text((i*500+18,9),label,(235,238,245),font=font)
draw.text((18,558),'按眼距等比对齐，仅用于外观对照；光照与发型不同。原始参数几何保留，参考校准可关闭。',(205,212,225),font=small)
sheet.save(dest/'面部对照.png')
print('FACE_COMPARISON_READY')
