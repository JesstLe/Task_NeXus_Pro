from pathlib import Path
import json,subprocess,hashlib,shutil
import numpy as np
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/kurumi-custom-5s';DEST=OUT/'交付-面部校准'
records=json.loads((OUT/'face-calibration/clip-region-audit.json').read_text('utf8'))
assert [r['frame'] for r in records]==list(range(1,151))
frames=OUT/'frames-calibrated';frames.mkdir(exist_ok=True)
for record in records:
    frame=record['frame'];box=tuple(record['head_update_box'])
    base=Image.open(OUT/f'frames/frame_{frame:04d}.png').convert('RGB')
    patch=Image.open(OUT/f'calibrated-patches/character_{frame:04d}.png').convert('RGB')
    assert base.size==patch.size==(1920,1080)
    a=np.array(base.crop(box),dtype=np.float32);b=np.array(patch.crop(box),dtype=np.float32)
    y,x=np.indices(a.shape[:2]);edge=np.minimum.reduce([x,y,a.shape[1]-x-1,a.shape[0]-y-1]);alpha=np.clip(edge/16,0,1)[...,None]
    base.paste(Image.fromarray(np.clip(a*(1-alpha)+b*alpha,0,255).round().astype(np.uint8)),box[:2])
    base.save(frames/f'frame_{frame:04d}.png')
movie=DEST/'胡桃-面部校准-5秒.mp4'
subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-framerate','30','-start_number','1','-i',str(frames/'frame_%04d.png'),
               '-frames:v','150','-vf','scale=out_color_matrix=bt709','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p',
               '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart','-map_metadata','-1','-an',str(movie)],check=True)
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(movie)]))
v=probe['streams'][0];assert (v['width'],v['height'],v['nb_frames'],v['avg_frame_rate'])==(1920,1080,'150','30/1')
assert abs(float(probe['format']['duration'])-5)<.001
subprocess.run(['ffmpeg','-v','error','-i',str(movie),'-f','null','-'],check=True,capture_output=True)
raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vf','scale=160:90','-pix_fmt','rgb24','-f','rawvideo','-'])
arr=np.frombuffer(raw,dtype=np.uint8).reshape(-1,90,160,3);assert len(arr)==150
delta=float(np.abs(np.diff(arr.astype(float),axis=0)).mean(axis=(1,2,3)).max());assert delta<12,delta
raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vf',r'select=not(mod(n\,15)),scale=480:270','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'])
thumbs=np.frombuffer(raw,dtype=np.uint8).reshape(-1,270,480,3);assert len(thumbs)==10
sheet=Image.new('RGB',(2400,600),(15,21,32));draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',18)
for i,t in enumerate(thumbs):
    x,y=i%5*480,i//5*300;sheet.paste(Image.fromarray(t),(x,y));draw.text((x+12,y+275),f'{i*.5:.1f}s',(220,225,235),font=font)
sheet.save(DEST/'动作检查.png')
shutil.copyfile(frames/'frame_0150.png',DEST/'影片近景.png')
shutil.copyfile(OUT/'face-calibration/face-portrait-calibrated.png',DEST/'正面近景.png')
for angle in [-20,20]:shutil.copyfile(OUT/f'face-calibration/face-angle-{angle:+d}.png',DEST/f'侧面{angle:+d}.png')
report={'resolution':[1920,1080],'fps':30,'frames':150,'seconds':5,'full_decode_pass':True,'max_adjacent_mean_rgb_difference_255':delta,
        'all_pose_vertex_checks_passed':all(r['lowest_character_vertex_m']>.005 for r in records),'exact_game_import_equivalence':'unverified',
        'delivery_kind':'decoded-parameter base plus explicit reference sculpt and reference material adaptation'}
(OUT/'face-calibration/video-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print('KURUMI_CALIBRATED_VIDEO_PASS',json.dumps(report),flush=True)
