"""One integrated pass over persistence, presets/random, navigation views and renders."""
import bpy, json, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
project=OUT/'谪星街区漫游.blend'
bpy.ops.wm.open_mainfile(filepath=str(project))
import tn_star_viewer as ui
window=next(iter(bpy.context.window_manager.windows))
area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
report={'addon_enabled':'tn_star_viewer' in bpy.context.preferences.addons, 'panel_after_reopen':hasattr(bpy.types,'TNSTAR_PT_controls'), 'packed_images':sum(bool(i.packed_file) for i in bpy.data.images if i.type=='IMAGE'), 'random':[], 'presets':[], 'renders':[]}
assert report['addon_enabled'] and report['panel_after_reopen'] and report['packed_images']==28
snapshots={}
for kind,name in ui.SCENES.items():
    scene=bpy.data.scenes[name]
    assert len(scene.objects)>650 and bpy.data.collections['TN | 自由漫游街区'].name in scene.collection.children
    snapshots[kind]=[int(bpy.data.objects['星格数值 | '+kind][k]) for k in ui.LABELS[kind]]
    with bpy.context.temp_override(window=window,area=area,region=region):
        window.scene=scene
        for p in ui.parameters()['presets']:
            if p['kind']!=kind:continue
            scene.tnstar_preset=str(p['preview_id'])
            assert [int(bpy.data.objects['星格数值 | '+kind][k]) for k in ui.LABELS[kind]]==p['values']
            report['presets'].append(p['preview_id'])
        fingerprints=[]
        for i in range(16):
            assert bpy.ops.tnstar.random()=={'FINISHED'}
            controller=bpy.data.objects['星格数值 | '+kind]
            values=[int(controller[k]) for k in ui.LABELS[kind]]
            assert values[-1] in (0,1)
            for value,dim in zip(values,ui.parameters()['rules'][kind]['dimensionIdConfigs']):
                assert 0<=value<10**(dim['digitRange']['y']-dim['digitRange']['x']+1)
            assert scene['星格数值']==' / '.join(map(str,values))
            fingerprint=tuple(tuple(n.outputs[0].default_value) for m in bpy.data.materials if m.get('rule_kind')==kind and m.use_nodes for n in m.node_tree.nodes if n.name.startswith('Star::') and n.type=='RGB')
            fingerprints.append(fingerprint)
        assert len(set(fingerprints))>1
        report['random'].append({'kind':kind,'runs':16,'colors_changed':True})
        controller=bpy.data.objects['星格数值 | '+kind]
        for label,value in zip(ui.LABELS[kind],snapshots[kind]):controller[label]=value
        ui.apply_values(scene)
        for mode in ['MODEL','WIDE','ENTRY']:
            bpy.ops.tnstar.view(mode=mode)
            assert area.spaces.active.shading.type=='MATERIAL'
        ui.set_view(bpy.context,'WIDE')

def render(scene,path,width,height,camera=None):
    original_camera=scene.camera
    original_size=(scene.render.resolution_x,scene.render.resolution_y)
    original_path=scene.render.filepath
    if camera:scene.camera=camera
    window.scene=scene
    scene.render.resolution_x,scene.render.resolution_y=width,height
    scene.render.filepath=str(path)
    start=time.perf_counter()
    with bpy.context.temp_override(window=window):
        bpy.ops.render.render(write_still=True,scene=scene.name)
    report['renders'].append({'file':path.name,'seconds':round(time.perf_counter()-start,2),'size':[width,height]})
    scene.camera=original_camera
    scene.render.resolution_x,scene.render.resolution_y=original_size
    scene.render.filepath=original_path

hero=bpy.data.scenes[ui.SCENES['hero']]
weapon=bpy.data.scenes[ui.SCENES['weapon']]
render(hero,OUT/'街区全景.png',1920,1080,bpy.data.objects['街区全景相机'])
render(hero,OUT/'妖刀姬-街区预览.png',1080,1440)
render(weapon,OUT/'阔刀-街区预览.png',1080,1440)
window.scene=hero
with bpy.context.temp_override(window=window,area=area,region=region):
    ui.set_view(bpy.context,'MODEL')
    bpy.ops.wm.save_as_mainfile(filepath=str(project),compress=True)
(OUT/'district-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False))
