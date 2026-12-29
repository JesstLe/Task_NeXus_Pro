import bpy,json,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
backup=OUT/'backups'/('before-dynamic-features-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.blend');backup.parent.mkdir(exist_ok=True)
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=str(backup),compress=True,copy=True)
report={'current':bpy.data.filepath,'backup':str(backup),'scene':window.scene.name,'hero_offset':list(bpy.data.objects['hero | body02'].location),'weapon_offset':list(bpy.data.objects['weapon | wp_blade_saiboss'].location),'parameters':{k:dict(bpy.data.objects['星格数值 | '+k].items()) for k in ['hero','weapon']}}
(OUT/'feature-rebuild-start.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(report,ensure_ascii=False))
