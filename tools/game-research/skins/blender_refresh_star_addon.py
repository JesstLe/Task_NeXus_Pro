import bpy, addon_utils, shutil, sys, importlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
directory=Path(bpy.utils.user_resource('SCRIPTS',path='addons',create=True))
module=sys.modules.get('tn_star_viewer')
if module:
    try:module.unregister()
    except Exception:pass
    sys.modules.pop('tn_star_viewer',None)
shutil.copy2(ROOT/'tools/game-research/skins/tn_star_viewer.py',directory/'tn_star_viewer.py')
shutil.copy2(ROOT/'tools/game-research/skins/tn_star_viewer.py',OUT/'tn_star_viewer.py')
if (ROOT/'tools/game-research/skins/tn_star_runtime.py').exists():
    if 'tn_star_runtime' in sys.modules:
        sys.modules['tn_star_runtime'].unregister_handlers()
        sys.modules.pop('tn_star_runtime',None)
    shutil.copy2(ROOT/'tools/game-research/skins/tn_star_runtime.py',directory/'tn_star_runtime.py')
    shutil.copy2(ROOT/'tools/game-research/skins/tn_star_runtime.py',OUT/'tn_star_runtime.py')
importlib.invalidate_caches()
if (ROOT/'tools/game-research/skins/tn_extra_runtime.py').exists():
    sys.modules.pop('tn_extra_runtime',None)
    shutil.copy2(ROOT/'tools/game-research/skins/tn_extra_runtime.py',directory/'tn_extra_runtime.py')
    shutil.copy2(ROOT/'tools/game-research/skins/tn_extra_runtime.py',OUT/'tn_extra_runtime.py')
addon_utils.enable('tn_star_viewer',default_set=True,persistent=True)
import tn_star_viewer as ui
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):
    bpy.ops.wm.save_userpref()
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'enabled':addon_utils.check('tn_star_viewer'),'kind':ui.kind_of(window.scene),'presets':len(ui.parameters()['presets'])}))
