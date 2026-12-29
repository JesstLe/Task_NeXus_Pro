"""Isolated render so live user interaction does not alter delivery camera views."""
import bpy,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';sys.path.insert(0,str(BASE/'verify-addon'))
import tn_star_viewer as ui
ui.register();bpy.ops.wm.open_mainfile(filepath=str(BASE/'交付/永劫皮肤预览合集.blend'),load_ui=False)
prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
for device in prefs.devices:device.use=device.type=='OPTIX'
for scene in bpy.data.scenes:
    scene.tn_auto_rotate=False;scene.tn_rotate_angle=0;scene.cycles.device='GPU'
helper=ROOT/'tools/game-research/skins/blender_render_final_stills.py'
exec(compile(helper.read_text('utf8'),str(helper),'exec'))
