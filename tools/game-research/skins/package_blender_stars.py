"""Create reviewed render contact sheets and an allowlisted Blender handoff."""
import json
from pathlib import Path
import hashlib
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools/game-research/python'))
from PIL import Image,ImageDraw,ImageFont,ImageStat
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    audit=json.loads((OUT/'parameter-audit.json').read_text('utf-8'))
    presets=audit['presets'];report=[]
    for kind,title,labels in [('hero','妖刀姬 · 客户端星格预设','颜色 / 妆发 / 载机 / 超频炽光'),('weapon','阔刀 · 客户端星格预设','颜色 / 刃光 / 超载锋芒')]:
        canvas=Image.new('RGB',(2160,970),'#111923');draw=ImageDraw.Draw(canvas)
        heading=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',36);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',25);small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
        draw.text((30,20),title,font=heading,fill='#e6edf2');draw.text((30,70),'Blender Cycles · '+labels,font=small,fill='#a7bac8')
        selected=[p for p in presets if p['kind']==kind]
        fingerprints=[]
        for i,p in enumerate(selected):
            imagepath=OUT/'renders'/(kind+'_'+str(p['preview_id'])+'.png');image=Image.open(imagepath).convert('RGB');assert image.size==(1080,1440)
            assert max(ImageStat.Stat(image).stddev)>10
            fingerprint=hashlib.sha256(imagepath.read_bytes()).hexdigest();pixel_fingerprint=hashlib.sha256(image.tobytes()).hexdigest();fingerprints.append(pixel_fingerprint)
            image=image.resize((540,720),Image.Resampling.LANCZOS);canvas.paste(image,(i*540,130));draw.text((i*540+24,875),p['display'],font=font,fill='#f0f4f7')
            meta=json.loads(imagepath.with_suffix('.json').read_text('utf-8'));assert meta['values']==p['values'] and meta['engine']=='CYCLES'
            report.append({'preview_id':p['preview_id'],'values':p['values'],'file':imagepath.name,'sha256':fingerprint,'rgb_pixels_sha256':pixel_fingerprint,'render_seconds':meta['seconds']})
        assert len(set(fingerprints))==4
        draw.text((30,932),'区域材质近似还原；面部、载机、完整星格特效仍未复现',font=small,fill='#a7bac8')
        canvas.save(OUT/(('妖刀姬' if kind=='hero' else '阔刀')+'-Blender星格对照.png'))
    assert len({r['rgb_pixels_sha256'] for r in report})==8
    guide=OUT/'Blender预览使用说明.txt'
    guide.write_text('使用Blender4.5或更新兼容版本打开“谪星参数化预览.blend”，贴图已经打包，不需要原游戏目录。\n两个场景分别为妖刀姬、阔刀，可在顶部Scene选择。\n在Scripting选择并运行Register_Star_Panel.py一次，3D视图按N，选择“谪星”侧栏。可选择4组客户端预设，也可修改各星格数值后点“应用星格数值”。使用材质预览或F12渲染查看变化。无需打开全局自动执行脚本。\nJSON规则、求值脚本和控制面板均在.blend内，CSV为8组客户端预设的2740条参数记录。\n当前是以真实Mesh、贴图、规则为来源的Cycles近似：区域颜色、金属度、粗糙度和部分发光已连接；面部、载机、完整发型变形、透明外壳、数字贴花和动态粒子仍未完成。图中的效果不能当作游戏内最终效果。\n',encoding='utf-8-sig')
    files=[OUT/'谪星参数化预览.blend',OUT/'谪星数值与材质参数.csv',guide,OUT/'妖刀姬-Blender星格对照.png',OUT/'阔刀-Blender星格对照.png']+[OUT/'renders'/r['file'] for r in report]
    target=OUT/'谪星-Blender工程与数值预览.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in files:z.write(f,f.relative_to(OUT).as_posix())
    with zipfile.ZipFile(target) as z:assert z.testzip() is None and len(z.namelist())==13
    result={'status':'passed','rendered_presets':report,'render_hashes_distinct':True,'archive':target.name,'archive_bytes':target.stat().st_size,'archive_entries':13,'archive_crc_passed':True,'project_verification':json.loads((OUT/'project-verification.json').read_text('utf-8'))}
    (OUT/'handoff-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps({'status':'passed','rendered_presets':len(report),'archive_bytes':target.stat().st_size,'project_bytes':files[0].stat().st_size}))


if __name__=='__main__':main()
