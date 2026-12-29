"""Test each dimension independently and render the actual same/different-rule examples."""
import bpy,json,time
from pathlib import Path
import tn_star_viewer as ui
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
evidence=OUT/'parameter-response';evidence.mkdir(exist_ok=True)
window=next(iter(bpy.context.window_manager.windows))
original_scene=window.scene
snapshots={k:[int(bpy.data.objects['星格数值 | '+k][label]) for label in ui.LABELS[k]] for k in ui.SCENES}
report={'snapshots':snapshots,'checks':[],'renders':[]}

def signature(scene):
    visible={slot.material.name for o in scene.objects if not o.hide_render and not o.hide_viewport for slot in o.material_slots if slot.material}
    nodes=[]
    for m in bpy.data.materials:
        if not m.use_nodes or m.name not in visible:continue
        for n in m.node_tree.nodes:
            if n.name.startswith('Star::') and n.outputs[0].is_linked:
                value=n.outputs[0].default_value
                nodes.append((m.name,n.name,tuple(value) if hasattr(value,'__iter__') else value))
    return (tuple(nodes),tuple((o.name,o.hide_render,o.hide_viewport) for o in scene.objects if o.get('source_kind')))

def set_values(scene,kind,values):
    c=bpy.data.objects['星格数值 | '+kind]
    for i,(label,value) in enumerate(zip(ui.LABELS[kind],values)):c[label]=bool(value) if i==len(values)-1 else value
    ui.apply_values(scene)

def render(scene,name):
    saved=(scene.render.resolution_x,scene.render.resolution_y,scene.render.filepath,scene.cycles.samples)
    scene.render.resolution_x=720;scene.render.resolution_y=960;scene.cycles.samples=48
    scene.render.filepath=str(evidence/(name+'.png'))
    t=time.perf_counter()
    with bpy.context.temp_override(window=window):bpy.ops.render.render(write_still=True,scene=scene.name)
    report['renders'].append({'file':name+'.png','values':scene['星格数值'],'seconds':round(time.perf_counter()-t,2)})
    scene.render.resolution_x,scene.render.resolution_y,scene.render.filepath,scene.cycles.samples=saved

try:
    hero=bpy.data.scenes[ui.SCENES['hero']];window.scene=hero
    hero.tnstar_auto_apply=True
    set_values(hero,'hero',[648,650,912,0])
    baseline=signature(hero)
    render(hero,'color_648')
    hero.tnstar_value0=649
    assert hero['星格数值']=='649 / 650 / 912 / 0'
    assert signature(hero)==baseline and hero['tnstar_last_visible_changes']==0
    report['checks'].append({'name':'输入颜色648到649自动应用，但源规则与已接效果相同','passed':True})
    render(hero,'color_649')
    hero.tnstar_value0=0
    assert hero['星格数值']=='0 / 650 / 912 / 0' and signature(hero)!=baseline
    report['checks'].append({'name':'只输入颜色0，不点击应用，材质立即改变','visible_changes':hero['tnstar_last_visible_changes'],'passed':True})
    render(hero,'color_000')
    set_values(hero,'hero',[648,650,912,0])
    baseline=signature(hero)
    hero.tnstar_value1=651
    assert signature(hero)==baseline
    hero.tnstar_value1=0
    assert signature(hero)!=baseline
    report['checks'].append({'name':'妆发650到651不变，650到0改变现有发光参数','passed':True})
    set_values(hero,'hero',[648,650,912,0]);baseline=signature(hero)
    hero.tnstar_value2=0
    assert signature(hero)==baseline and hero['星格数值']=='648 / 650 / 0 / 0'
    hero.tnstar_fx=True
    assert signature(hero)==baseline and hero['星格数值']=='648 / 650 / 0 / 1'
    report['checks'].append({'name':'载机和炽光仅保存数值，界面如实标记未还原','passed':True})
    hero.tnstar_auto_apply=False
    before=signature(hero);applied=hero['星格数值'];hero.tnstar_value0=0
    assert signature(hero)==before and hero['星格数值']==applied
    with bpy.context.temp_override(window=window):assert bpy.ops.tnstar.apply()=={'FINISHED'}
    assert signature(hero)!=before
    report['checks'].append({'name':'关闭自动应用后须点应用按钮，开启时输入即生效','passed':True})
    hero.tnstar_auto_apply=True
    weapon=bpy.data.scenes[ui.SCENES['weapon']];window.scene=weapon
    weapon.tnstar_auto_apply=True
    set_values(weapon,'weapon',[7000,700,0]);before=signature(weapon)
    weapon.tnstar_value0=9999
    assert signature(weapon)!=before
    before=signature(weapon);weapon.tnstar_value1=0
    assert signature(weapon)!=before
    before=signature(weapon);weapon.tnstar_fx=True
    assert signature(weapon)==before
    report['checks'].append({'name':'阔刀颜色及部分刃光已响应，锋芒开关仍未接画面','passed':True})
    for kind,name in ui.SCENES.items():
        window.scene=bpy.data.scenes[name]
        for p in ui.parameters()['presets']:
            if p['kind']!=kind:continue
            window.scene.tnstar_preset=str(p['preview_id'])
            assert [int(bpy.data.objects['星格数值 | '+kind][l]) for l in ui.LABELS[kind]]==p['values']
        with bpy.context.temp_override(window=window):assert bpy.ops.tnstar.random()=={'FINISHED'}
        assert int(bpy.data.objects['星格数值 | '+kind][ui.LABELS[kind][-1]]) in [0,1]
    report['checks'].append({'name':'两对象全部8个预设及随机数值仍有效','passed':True})
finally:
    for kind,name in ui.SCENES.items():
        set_values(bpy.data.scenes[name],kind,snapshots[kind])
        bpy.data.scenes[name].tnstar_auto_apply=True
    window.scene=original_scene

with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星街区漫游.blend'),compress=True)
(evidence/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False))
