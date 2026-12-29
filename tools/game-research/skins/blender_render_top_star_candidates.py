"""Read-only opening of delivery blend; render visual candidates into a separate folder."""
import bpy,sys,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';OUT=BASE/'top-star-analysis';OUT.mkdir(exist_ok=True);sys.path.insert(0,str(BASE/'verify-addon'))
import tn_star_viewer as ui
ui.register();bpy.ops.wm.open_mainfile(filepath=str(BASE/'交付/永劫皮肤预览合集.blend'),load_ui=False)
prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
for device in prefs.devices:device.use=device.type=='OPTIX'
window=next(iter(bpy.context.window_manager.windows));scene=bpy.data.scenes[ui.SCENES['hero']];window.scene=scene;scene.tn_auto_rotate=False;scene.tn_rotate_angle=0;scene.tnstar_carrier_pose='DEFAULT';scene.render.engine='CYCLES';scene.cycles.device='GPU';scene.cycles.samples=32;scene.cycles.transparent_max_bounces=64;scene.render.resolution_x=750;scene.render.resolution_y=1000;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.use_stamp_filename=False
report=[]
if '--pink-white' in sys.argv:candidates=[[975,999,975,1],[975,963,975,1]]
elif '--boundary' in sys.argv:candidates=[[975,987,975,1]]
else:candidates=[[975,975,975,1],[984,984,900,1],[999,999,999,1]]
for values in candidates:
    controller=bpy.data.objects['星格数值 | hero']
    for label,value in zip(ui.LABELS['hero'],values):controller[label]=value
    ui.apply_values(scene);scene.frame_set(46);stem='-'.join(map(str,values));scene.render.filepath=str(OUT/(stem+'.png'));bpy.ops.render.render(write_still=True,scene=scene.name);report.append({'values':values,'file':stem+'.png'})
if (OUT/'renders.json').exists():report=[r for r in json.loads((OUT/'renders.json').read_text('utf8')) if r['file'] not in [n['file'] for n in report]]+report
(OUT/'renders.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print('CANDIDATE_RENDERS_COMPLETE')
