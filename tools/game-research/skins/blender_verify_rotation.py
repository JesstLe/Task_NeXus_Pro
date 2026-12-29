"""One focused live audit for all four camera orbits and paused automatic rotation."""
import bpy,json,time
from pathlib import Path
import tn_star_viewer as ui
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
window=next(iter(bpy.context.window_manager.windows));before=window.scene;names=list(ui.SCENES.values())+list(ui.extra.SCENES.values());report={'status':'running','checks':[]};target=OUT/'rotation-audit.json';state={'index':0}
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
for name in names:
    scene=bpy.data.scenes[name];scene.tn_auto_rotate=False;scene.tn_rotate_angle=0;start=scene.camera.location.copy();positions=[]
    for angle in [0,90,180,270,360]:scene.tn_rotate_angle=angle;positions.append(tuple(round(x,5) for x in scene.camera.location))
    scene.tn_rotate_angle=0
    report['checks'].append({'scene':name,'kind':'manual full orbit','passed':len(set(positions[:4]))==4 and (scene.camera.location-start).length<.00001,'positions':positions})
def begin():
    scene=bpy.data.scenes[names[state['index']]];window.scene=scene;scene.tn_rotate_speed=30;scene.tn_rotate_angle=0;state['frame']=scene.frame_current;state['started']=time.perf_counter();scene.tn_auto_rotate=True
def tick():
    scene=window.scene;elapsed=time.perf_counter()-state['started']
    if elapsed<2:return .3
    angle=scene.tn_rotate_angle;fixed_frame=scene.frame_current==state['frame'];scene.tn_auto_rotate=False;scene.tn_rotate_angle=0;scene.tn_rotate_speed=15
    report['checks'].append({'scene':scene.name,'kind':'automatic while paused','angle_degrees':angle,'elapsed':round(elapsed,2),'frame_unchanged':fixed_frame,'passed':angle>15 and fixed_frame and not window.screen.is_animation_playing})
    state['index']+=1
    if state['index']<len(names):begin();return .3
    window.scene=before;report['status']='passed' if all(c['passed'] for c in report['checks']) else 'failed';target.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
    return None
begin();target.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');bpy.app.timers.register(tick,first_interval=.3);print('Rotation audit started: four models, manual full orbit and paused auto rotation')
