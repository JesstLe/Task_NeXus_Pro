import bpy,json
window=next(iter(bpy.context.window_manager.windows))
scene=window.scene
report={'file':bpy.data.filepath,'scene':scene.name,'objects':len(scene.objects),'collection':[{'name':c.name,'hide':c.hide_viewport,'objects':len(c.objects)} for c in scene.collection.children], 'floor':[{'name':o.name,'hide':o.hide_viewport,'render':o.hide_render} for o in scene.objects if 'ground' in o.name or '地基' in o.name], 'camera':{'name':scene.camera.name,'location':list(scene.camera.location),'scale':scene.camera.data.ortho_scale},'values':dict(bpy.data.objects['星格数值 | hero'].items()),'viewlayers':[{'name':c.name,'exclude':c.exclude,'hide':c.hide_viewport} for c in window.view_layer.layer_collection.children], 'view':[{'shading':a.spaces.active.shading.type,'local':bool(a.spaces.active.local_view),'view':a.spaces.active.region_3d.view_perspective} for a in window.screen.areas if a.type=='VIEW_3D']}
print(json.dumps(report,ensure_ascii=False))
