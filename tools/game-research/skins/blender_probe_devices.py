import bpy,json
prefs=bpy.context.preferences.addons['cycles'].preferences
available=[]
for device_type in ['OPTIX','CUDA']:
    try:
        prefs.compute_device_type=device_type;prefs.get_devices()
        available.append({'type':device_type,'devices':[{'name':d.name,'type':d.type} for d in prefs.devices]})
    except Exception as e:available.append({'type':device_type,'error':str(e)})
print(json.dumps({'blender':bpy.app.version_string,'devices':available,'objects':[o.name for o in bpy.context.scene.objects]}))
