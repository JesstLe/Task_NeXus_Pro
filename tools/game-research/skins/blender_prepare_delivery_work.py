import bpy,json,time
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'backups'/('delivery-start-'+time.strftime('%Y%m%d-%H%M%S')+'.blend')),compress=True,copy=True)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='CONSOLE':area.type='VIEW_3D'
        for space in area.spaces:
            if space.type=='VIEW_3D':space.shading.type='SOLID'
import tn_star_viewer as ui
snapshot={'scene':window.scene.name,'values':{k:[int(bpy.data.objects['星格数值 | '+k][v]) for v in ui.LABELS[k]] for k in ui.SCENES},'poses':{k:bpy.data.scenes[n].tnstar_carrier_pose for k,n in ui.SCENES.items()},'frame':{k:bpy.data.scenes[n].frame_current for k,n in ui.SCENES.items()}}
(OUT/'delivery-start-state.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),'utf8');print(json.dumps(snapshot,ensure_ascii=False))
