"""Fetch a bounded GSI elevation area and build a real terrain height grid."""
import json,math,urllib.request,hashlib,concurrent.futures,io
from pathlib import Path
import numpy as np
from PIL import Image
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender/garden-assets/fuji-dem';OUT.mkdir(parents=True,exist_ok=True)
lat,lon=35.3606,138.7274;zoom=12;n=2**zoom
px=(lon+180)/360*n*256;py=(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n*256
tx0=int(px/256)-1;ty0=int(py/256)-1
def tile(xy):
    x,y=xy;path=OUT/f'{zoom}-{x}-{y}.png';url=f'https://cyberjapandata.gsi.go.jp/xyz/dem_png/{zoom}/{x}/{y}.png'
    if not path.exists():
        req=urllib.request.Request(url,headers={'User-Agent':'TN Blender local terrain study'})
        with urllib.request.urlopen(req,timeout=40) as r:path.write_bytes(r.read())
    a=np.array(Image.open(path).convert('RGB'),dtype=np.int64);value=a[:,:,0]*65536+a[:,:,1]*256+a[:,:,2];valid=value!=8388608;h=np.where(value<8388608,value,value-16777216)*.01
    return x,y,h,valid,{'url':url,'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
xy=[(x,y) for y in range(ty0,ty0+4) for x in range(tx0,tx0+4)]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(tile,xy))
height=np.zeros((1024,1024));valid=np.zeros((1024,1024),dtype=bool)
for x,y,h,v,meta in rows:
    height[(y-ty0)*256:(y-ty0+1)*256,(x-tx0)*256:(x-tx0+1)*256]=h;valid[(y-ty0)*256:(y-ty0+1)*256,(x-tx0)*256:(x-tx0+1)*256]=v
assert valid.all(),int((~valid).sum())
spacing=40075016.686*math.cos(math.radians(lat))/(256*n)
np.savez_compressed(OUT/'terrain.npz',height=height[::2,::2].astype(np.float32),x=((np.arange(0,1024,2)+tx0*256+.5)-px)*spacing,y=((np.arange(0,1024,2)+ty0*256+.5)-py)*spacing)
report={'source':'国土地理院 標高タイル','spec':'https://maps.gsi.go.jp/development/demtile.html','terms':'https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html','credit':'出典：国土地理院 標高タイル。加工して作成（縮尺・回転・雪材質を追加）。','zoom':zoom,'center':[lat,lon],'sample_spacing_m':spacing*2,'height_range_m':[float(height.min()),float(height.max())],'tiles':[r[-1] for r in rows]}
(OUT/'source.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps({k:v for k,v in report.items() if k!='tiles'}))
