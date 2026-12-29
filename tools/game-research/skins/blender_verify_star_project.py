"""Reopen the packed project, exercise custom values, and persist portable paths."""
import bpy
import json
from pathlib import Path
import base64
import zlib

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
blend=OUT/'谪星参数化预览.blend'
bpy.ops.wm.open_mainfile(filepath=str(blend))
def verify():
    assert len([image for image in bpy.data.images if image.type=='IMAGE' and image.source=='FILE'])==28
    assert all(image.packed_file for image in bpy.data.images if image.type=='IMAGE' and image.source=='FILE')
    exec(compile(bpy.data.texts['Register_Star_Panel.py'].as_string(),'Register_Star_Panel.py','exec'),{})
    scene=bpy.data.scenes['阔刀_星格预览'];bpy.context.window.scene=scene
    controller=bpy.data.objects['星格数值 | weapon'];controller['颜色']=1234;controller['刃光']=567;controller['超载锋芒']=0
    exec(compile(bpy.data.texts['Apply_Star_Values.py'].as_string(),'Apply_Star_Values.py','exec'),{})
    params=json.loads(zlib.decompress(base64.b64decode(bpy.data.texts['StarRules.json.zlib.b64'].as_string())).decode('utf-8'))
    ns={};exec(bpy.data.texts['Apply_Star_Values.py'].as_string().split('parameters=json.loads')[0],ns)
    rule=params['rules']['weapon']['ruleGroups'][0]['ruleDatas'][0]
    expected=ns['evaluate'](rule,[1234,567,0],params['rules']['weapon']['dimensionIdConfigs'])['value']
    actual=list(bpy.data.materials['weapon | wp_blade_saiboss'].node_tree.nodes['Star::区域0_颜色0'].outputs[0].default_value)
    assert max(abs(a-b) for a,b in zip(expected,actual))<1e-6
    scene.star_preset='100117'
    bpy.context.window.scene=bpy.data.scenes['妖刀姬_星格预览'];bpy.context.scene.star_preset='100115'
    for kind,labels in [('hero',['超频炽光']),('weapon',['超载锋芒'])]:
        for label in labels:bpy.data.objects['星格数值 | '+kind].id_properties_ui(label).update(min=0,max=9)
    for i,image in enumerate(image for image in bpy.data.images if image.type=='IMAGE' and image.source=='FILE'):
        image.filepath='//packed/t'+str(i).zfill(3)+'.png'
    for scene in bpy.data.scenes:
        scene.render.filepath='//renders/'+('weapon' if scene.name.startswith('阔刀') else 'hero')+'.png'
        for node in scene.node_tree.nodes:
            if node.type=='R_LAYERS':assert node.scene==scene
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.region_3d.view_perspective='CAMERA'
                area.spaces.active.show_region_ui=True
    bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
    result={'status':'passed','reopened_project':True,'packed_images':28,'missing_external_images':0,'custom_values':[1234,567,0],'expected_color':expected,'actual_node_color':actual,'custom_value_match_tolerance':1e-6,'preset_count':len(params['presets']),'relative_image_paths':True,'correct_scene_compositors':True,'renderer':'Cycles / OptiX'}
    (OUT/'project-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps(result))

window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):
    verify()
