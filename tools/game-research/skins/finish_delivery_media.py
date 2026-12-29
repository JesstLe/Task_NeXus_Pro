"""Encode only completed rendered frames and build a compact preview sheet."""
from pathlib import Path
import json,subprocess,shutil,sys,struct,hashlib,re
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';OUT=BASE/'交付'
def contact():
    names=['妖刀姬-谪星','阔刀-谪星','云庆-形态一','链剑-冰刃'];canvas=Image.new('RGB',(1200,425),(24,29,32));draw=ImageDraw.Draw(canvas);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',23)
    for i,name in enumerate(names):
        with Image.open(OUT/(name+'.png')) as image:image.thumbnail((300,760));canvas.paste(image,(i*300+(300-image.width)//2,50))
        draw.text((i*300+22,14),name,fill=(240,239,235),font=font)
    canvas.save(OUT/'四模型预览.png');print('Saved contact sheet')
def clean_metadata():
    audit=[]
    for file in OUT.glob('*.png'):
        raw=file.read_bytes();assert raw[:8]==b'\x89PNG\r\n\x1a\n';chunks=[];offset=8;removed=[];before=hashlib.sha256();after=hashlib.sha256()
        while offset<len(raw):
            length=struct.unpack('>I',raw[offset:offset+4])[0];tag=raw[offset+4:offset+8];chunk=raw[offset:offset+12+length];offset+=length+12
            if tag==b'IDAT':before.update(chunk)
            if tag in [b'tEXt',b'iTXt',b'zTXt',b'eXIf']:removed.append(tag.decode())
            else:
                chunks.append(chunk)
                if tag==b'IDAT':after.update(chunk)
        assert before.digest()==after.digest()
        if removed:file.write_bytes(raw[:8]+b''.join(chunks))
        with Image.open(file) as image:assert not any(re.search(r'[A-Za-z]:[\\/]',str(v)) for v in image.info.values())
        audit.append({'file':file.name,'private_metadata_removed':bool(removed),'pixel_data_unchanged':True})
    (BASE/'media-metadata-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8');print('PNG metadata cleaned; compressed pixel data unchanged')
def encode():
    individual=[BASE/('video-render-'+k+'.json') for k in ['hero','weapon','yunqing','chain']]
    if all(p.exists() for p in individual):
        batches=[json.loads(p.read_text('utf8')) for p in individual];assert all(r['status']=='rendered' for r in batches);(BASE/'video-render-progress.json').write_text(json.dumps({'status':'rendered','clips':[clip for r in batches for clip in r['clips']]},ensure_ascii=False,indent=2),'utf8')
    report=json.loads((BASE/'video-render-progress.json').read_text('utf8'));assert report['status']=='rendered'
    ffmpeg=shutil.which('ffmpeg') or 'C:/Users/Administrator/AppData/Local/Microsoft/WinGet/Links/ffmpeg.exe';probe=str(Path(ffmpeg).with_name('ffprobe.exe'));results=[]
    for clip in report['clips']:
        assert clip['completed']==clip['frames'];folder=Path(clip['frame_folder']);assert all((folder/('%04d.png'%i)).exists() for i in range(1,clip['frames']+1))
        for i in range(1,clip['frames']+1):
            with Image.open(folder/('%04d.png'%i)) as frame:assert int(frame.info['Frame'])==i,(clip['kind'],i,frame.info.get('Frame'))
        output=OUT/(clip['label']+'.mp4')
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-framerate',str(clip['fps']),'-i',str(folder/'%04d.png'),'-frames:v',str(clip['frames']),'-map_metadata','-1','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],check=True)
        details=json.loads(subprocess.check_output([probe,'-v','error','-select_streams','v:0','-show_entries','stream=width,height,nb_frames,duration,codec_name','-of','json',str(output)]))['streams'][0];assert int(details['nb_frames'])==clip['frames'];assert details['width']==576 and details['height']==720
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-i',str(output),'-f','null','-'],check=True)
        metadata=subprocess.check_output([probe,'-v','error','-show_entries','format_tags:stream_tags','-of','json',str(output)]).decode();assert not re.search(r'[A-Za-z]:[\\/]',metadata)
        results.append({'file':output.name,'bytes':output.stat().st_size,**details,'source_frame_metadata_matched':True,'decoded_without_errors':True})
    (BASE/'video-encode-audit.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf8');print(json.dumps(results,ensure_ascii=False))
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8');contact();clean_metadata()
    if '--encode' in sys.argv:encode()
