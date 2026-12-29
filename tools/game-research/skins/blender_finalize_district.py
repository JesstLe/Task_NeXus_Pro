import bpy,json
from pathlib import Path
import tn_star_viewer as ui
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
guide=(OUT/'街区漫游使用说明.txt').read_text('utf-8-sig')
text=bpy.data.texts.get('使用说明.txt') or bpy.data.texts.new('使用说明.txt')
text.clear();text.write(guide)
for name in ['Register_Star_Panel.py','Apply_Star_Values.py']:
    text=bpy.data.texts.get(name)
    if text:bpy.data.texts.remove(text)
window=next(iter(bpy.context.window_manager.windows))
window.scene=bpy.data.scenes[ui.SCENES['hero']]
area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
with bpy.context.temp_override(window=window,area=area,region=region):
    ui.set_view(bpy.context,'MODEL')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星街区漫游.blend'),compress=True)
# Reopen the saved file so UI edits use the updated scene as their undo baseline.
bpy.ops.wm.open_mainfile(filepath=str(OUT/'谪星街区漫游.blend'))
window=next(iter(bpy.context.window_manager.windows))
assert len(window.scene.objects)>650
print(json.dumps({'file':bpy.data.filepath,'scene':window.scene.name,'objects':len(window.scene.objects),'ready':True},ensure_ascii=False))
