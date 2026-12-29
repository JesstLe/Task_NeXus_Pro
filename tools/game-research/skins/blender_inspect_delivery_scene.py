import bpy,json
import tn_star_viewer as ui
def collections(c):return {'name':c.name,'exclude':c.exclude,'hide_viewport':c.hide_viewport,'children':[collections(k) for k in c.children]}
report=[]
for name in list(ui.SCENES.values())+list(ui.extra.SCENES.values()):
    s=bpy.data.scenes[name];report.append({'scene':name,'objects':len(s.objects),'camera':list(s.camera.location),'angle':s.tn_rotate_angle,'auto':s.tn_auto_rotate,'base':list(s.get('tn_rotate_base',[])),'camera_clip':s.camera.data.clip_end,'simplify':s.render.use_simplify,'simplify_camera_cull':s.cycles.use_camera_cull,'layers':[collections(l.layer_collection) for l in s.view_layers]})
print(json.dumps(report,ensure_ascii=False))
