import bpy,json,time
from pathlib import Path
import tn_star_viewer as ui
import tn_extra_runtime as ex
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';window=next(iter(bpy.context.window_manager.windows));original=window.scene;sequence=[ui.SCENES['hero'],ui.SCENES['weapon'],ex.SCENES['yunqing'],ex.SCENES['chain']];report={'status':'running','scenes':[]};state={'index':0,'started':time.perf_counter(),'frames':[]};target=OUT/'native-playback-audit.json'
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
def begin():
    scene=bpy.data.scenes[sequence[state['index']]];window.scene=scene
    if scene.get('tnextra_kind'):scene.tnextra_mode='LOOP' if scene['tnextra_kind']=='yunqing' else 'MOTION'
    scene.frame_set(1)
    for area in window.screen.areas:
        if area.type=='VIEW_3D':ui.prepare_view(area.spaces.active);area.spaces.active.region_3d.view_perspective='CAMERA';area.spaces.active.region_3d.view_camera_zoom=-16
    state['started']=time.perf_counter();state['frames']=[]
    with bpy.context.temp_override(window=window):bpy.ops.screen.animation_play()
def tick():
    state['frames'].append(window.scene.frame_current);elapsed=time.perf_counter()-state['started']
    if elapsed<12:return .7
    with bpy.context.temp_override(window=window):
        if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
    unique=len(set(state['frames']));report['scenes'].append({'scene':window.scene.name,'seconds':round(elapsed,2),'sampled_frames':state['frames'],'distinct_frames':unique,'passed':unique>=4})
    state['index']+=1;target.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    if state['index']<len(sequence):begin();return .7
    for kind,name in ex.SCENES.items():bpy.data.scenes[name].tnextra_mode='STATE1' if kind=='yunqing' else 'STATIC'
    window.scene=original;report['status']='passed' if all(r['passed'] for r in report['scenes']) else 'failed';target.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');return None
begin();target.write_text(json.dumps(report),'utf8');bpy.app.timers.register(tick,first_interval=.7)
print(json.dumps({'native_playback_started':True,'scenes':4,'seconds_per_scene':12}))
