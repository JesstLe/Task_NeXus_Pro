"""Render real animated source previews from the portable project in a fresh process."""
import bpy,sys,json,time,math
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';DEST=BASE/'交付';FRAMES=BASE/'video-frames';FRAMES.mkdir(exist_ok=True);sys.path.insert(0,str(BASE/'verify-addon'));import tn_star_viewer as ui
ui.register();bpy.ops.wm.open_mainfile(filepath=str(DEST/'永劫皮肤预览合集.blend'),load_ui=False)
prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
for device in prefs.devices:device.use=device.type=='OPTIX'
only=sys.argv[sys.argv.index('--only')+1] if '--only' in sys.argv else None
report={'status':'running','clips':[]};target=BASE/(('video-render-'+only+'.json') if only else 'video-render-progress.json')
specs=[('hero','100115',20,60,'妖刀姬-动态预览'),('weapon','100120',20,60,'阔刀-动态预览'),('yunqing','LOOP',15,161,'云庆-完整形态循环'),('chain','MOTION',20,80,'链剑-展示动画')]
if only:specs=[s for s in specs if s[0]==only]
for kind,mode,fps,count,label in specs:
    scene=bpy.data.scenes[ui.SCENES[kind] if kind in ui.SCENES else ui.extra.SCENES[kind]]
    window=next(iter(bpy.context.window_manager.windows));window.scene=scene
    if kind in ui.SCENES:scene.tnstar_preset=mode
    else:scene.tnextra_mode=mode
    if kind=='hero':scene.tnstar_carrier_pose='DEFAULT'
    scene.tn_auto_rotate=False;scene.tn_rotate_angle=0;scene.render.engine='CYCLES';scene.cycles.device='GPU';scene.cycles.samples=12;scene.cycles.transparent_max_bounces=64;scene.cycles.use_denoising=True;scene.render.use_persistent_data=True;scene.render.fps=fps;scene.render.resolution_x=576;scene.render.resolution_y=720;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB';scene.render.use_lock_interface=True
    folder=FRAMES/kind;folder.mkdir(exist_ok=True);start=time.perf_counter();entry={'kind':kind,'label':label,'fps':fps,'frames':count,'completed':0,'frame_folder':str(folder)};report['clips'].append(entry)
    camera=scene.camera;original=camera.location.copy();center=Vector((.38,0,1.15)) if kind=='hero' else Vector((0,0,1.35)) if kind=='weapon' else Vector((0,0,1.02 if kind=='yunqing' else .82));relative=original-center
    for frame in range(1,count+1):
        angle=(frame-1)/max(1,count-1)*math.radians(34)-math.radians(17);offset=Vector((relative.x*math.cos(angle)-relative.y*math.sin(angle),relative.x*math.sin(angle)+relative.y*math.cos(angle),relative.z));camera.location=center+offset;camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler();scene.frame_set(frame);scene.render.filepath=str(folder/('%04d.png'%frame));bpy.ops.render.render(write_still=True,scene=scene.name);assert scene.frame_current==frame,(kind,frame,scene.frame_current);entry['completed']=frame
        if frame%5==0 or frame==count:entry['elapsed_seconds']=round(time.perf_counter()-start,2);target.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print('VIDEO_PROGRESS',kind,frame,count,flush=True)
    camera.location=original
report['status']='rendered';target.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print('ALL_VIDEOS_RENDERED',flush=True)
