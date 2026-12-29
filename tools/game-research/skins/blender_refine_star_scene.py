import bpy,json
for scene in bpy.data.scenes:
    if scene.use_nodes:
        for node in scene.node_tree.nodes:
            if node.type=='R_LAYERS':node.scene=scene
for material in bpy.data.materials:
    if not material.use_nodes:continue
    for node in material.node_tree.nodes:
        if node.type=='BSDF_PRINCIPLED' and node.inputs['Emission Color'].is_linked:
            node.inputs['Emission Strength'].default_value=.08
            material['Preview_EmissionExposureScale']=.08
print(json.dumps({'compositor_scenes_fixed':True,'preview_emission_exposure_scale':.08}))
