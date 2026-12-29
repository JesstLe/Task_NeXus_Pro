"""Encode, decode-check and package the corrected five-second test film."""
from pathlib import Path
import json,subprocess,shutil,hashlib,zipfile
import numpy as np
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s'
DEST=OUT/'交付'
def compose_head_updates(records):
    dst=OUT/'frames-final';dst.mkdir(exist_ok=True)
    for record in records:
        frame=record['frame'];box=tuple(record['head_update_box'])
        base=Image.open(OUT/f'frames/frame_{frame:04d}.png').convert('RGB')
        update=Image.open(OUT/f'eye-patches/eye_{frame:04d}.png').convert('RGB')
        assert update.size==base.size==(1920,1080)
        a=np.array(base.crop(box),dtype=np.float32);b=np.array(update.crop(box),dtype=np.float32)
        yy,xx=np.indices(a.shape[:2]);edge=np.minimum.reduce([xx,yy,a.shape[1]-1-xx,a.shape[0]-1-yy])
        alpha=np.clip(edge/16,0,1)[...,None]
        composite=np.clip(a*(1-alpha)+b*alpha,0,255).round().astype(np.uint8)
        base.paste(Image.fromarray(composite),box[:2]);base.save(dst/f'frame_{frame:04d}.png')
    return dst
if '--test' in __import__('sys').argv:
    compose_head_updates(json.loads((OUT/'eye-update-test.json').read_text('utf8')))
    print('HEAD_UPDATE_TEST_READY')
    raise SystemExit
records=json.loads((OUT/'eye-update-audit.json').read_text('utf8'))
assert [r['frame'] for r in records]==list(range(1,151))
final_frames=compose_head_updates(records)
frames=[final_frames/f'frame_{i:04d}.png' for i in range(1,151)]
assert all(p.is_file() for p in frames)
assert len({hashlib.sha256(p.read_bytes()).digest() for p in frames})==150
movie=DEST/'胡桃-灯海回眸-5秒.mp4'
subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-framerate','30','-start_number','1',
               '-i',str(final_frames/'frame_%04d.png'),'-frames:v','150','-vf','scale=out_color_matrix=bt709',
               '-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-colorspace','bt709',
               '-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart','-map_metadata','-1','-an',str(movie)],check=True)
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(movie)]))
video=next(s for s in probe['streams'] if s['codec_type']=='video')
assert (video['width'],video['height'],int(video['nb_frames']),video['avg_frame_rate'])==(1920,1080,150,'30/1')
assert abs(float(probe['format']['duration'])-5)<.001
assert len(probe['streams'])==1
subprocess.run(['ffmpeg','-v','error','-i',str(movie),'-f','null','-'],check=True,capture_output=True)
raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vf','scale=160:90','-f','rawvideo','-pix_fmt','rgb24','-'])
small=np.frombuffer(raw,dtype=np.uint8).reshape(-1,90,160,3)
assert len(small)==150
diff=np.abs(np.diff(small.astype(np.float32),axis=0)).mean(axis=(1,2,3))
assert float(diff.max())<12, float(diff.max())
# Build the review strip from the actual encoded film, not just source images.
raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vf',r'select=not(mod(n\,15)),scale=480:270',
                             '-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'])
thumbs=np.frombuffer(raw,dtype=np.uint8).reshape(-1,270,480,3)
assert len(thumbs)==10
sheet=Image.new('RGB',(2400,600),(15,21,32));draw=ImageDraw.Draw(sheet)
font=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',18)
for i,t in enumerate(thumbs):
    x,y=(i%5)*480,(i//5)*300
    sheet.paste(Image.fromarray(t),(x,y));draw.text((x+12,y+275),f'{i*.5:.1f}s',(215,223,233),font=font)
sheet.save(DEST/'动作检查.png')
shutil.copyfile(frames[-1],DEST/'修正后近景.png')
audit=json.loads((OUT/'delivery-audit.json').read_text('utf8'))
audit.update(video={'codec':video['codec_name'],'width':1920,'height':1080,'fps':30,'frames':150,
                    'duration_seconds':5,'full_decode_pass':True,'unique_source_frames':150,
                    'max_adjacent_frame_mean_absolute_rgb_difference_255':float(diff.max())},
             visual_status='Encoded-film contact sheet and corrected close-up ready for visual inspection.')
(OUT/'delivery-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8')
print(json.dumps(audit,ensure_ascii=False))
print('KURUMI_MOVIE_DECODE_PASS',flush=True)
