from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender/top-star-analysis'
canvas=Image.new('RGB',(1200,520),(27,32,36));draw=ImageDraw.Draw(canvas);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
for i,stem in enumerate(['975-975-975-1','975-987-975-1','999-999-999-1']):
    with Image.open(OUT/(stem+'.png')) as source:
        tile=source.convert('RGB').crop((40,170,710,940));tile.thumbnail((400,550));canvas.paste(tile,(i*400+(400-tile.width)//2,58))
    draw.text((i*400+35,16),stem.replace('-',' / '),font=font,fill=(242,239,234))
canvas.save(OUT/'顶档候选对照.png')
