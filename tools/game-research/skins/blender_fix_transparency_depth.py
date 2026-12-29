import bpy,json
report=[]
for scene in bpy.data.scenes:
    if scene.get('tnstar_kind') or scene.get('tnextra_kind'):
        report.append({'scene':scene.name,'before':scene.cycles.transparent_max_bounces,'after':64});scene.cycles.transparent_max_bounces=64
window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps(report,ensure_ascii=False))
