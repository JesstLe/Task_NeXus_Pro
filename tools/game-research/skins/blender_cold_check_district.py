"""Read-only check in a fresh Blender process using its saved user preferences."""
import bpy,json
from pathlib import Path
report={'file':bpy.data.filepath,'addon_enabled':'tn_star_viewer' in bpy.context.preferences.addons,'panel':hasattr(bpy.types,'TNSTAR_PT_controls'),'random_operator':hasattr(bpy.types,'TNSTAR_OT_random'),'objects':{s.name:len(s.objects) for s in bpy.data.scenes},'plinth_exists':bpy.data.objects.get('模型圆形展台') is not None,'packed_images':sum(bool(i.packed_file) for i in bpy.data.images if i.type=='IMAGE')}
assert report['addon_enabled'] and report['panel'] and report['random_operator']
assert all(n>650 for n in report['objects'].values())
assert not report['plinth_exists'] and report['packed_images']==28
report['automatic_parameter_properties']=all(hasattr(s,'tnstar_value0') and hasattr(s,'tnstar_fx') and s.tnstar_auto_apply for s in bpy.data.scenes)
assert report['automatic_parameter_properties']
Path(bpy.data.filepath).with_name('cold-start-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False))
