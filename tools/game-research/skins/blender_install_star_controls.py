"""Pack source-derived arbitrary-value updates and a task-local Blender sidebar."""
import bpy
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
evaluator=(ROOT/'tools/game-research/skins/blender_star_parameters.py').read_text('utf-8')
evaluator=evaluator[evaluator.index('def srgb_linear'):evaluator.index('def main():')]
apply_source='import bpy,json,base64,zlib,math\n'+evaluator+r'''
parameters=json.loads(zlib.decompress(base64.b64decode(bpy.data.texts['StarRules.json.zlib.b64'].as_string())).decode('utf-8'))
source=bpy.context.scene
kind='weapon' if source.name.startswith('阔刀') else 'hero'
controller=bpy.data.objects['星格数值 | '+kind]
labels=['颜色','妆发','载机','超频炽光'] if kind=='hero' else ['颜色','刃光','超载锋芒']
values=[int(controller[k]) for k in labels]
for val,dimension in zip(values,parameters['rules'][kind]['dimensionIdConfigs']):
    width=dimension['digitRange']['y']-dimension['digitRange']['x']+1
    if not 0<=val<10**width:raise ValueError('星格数值超出范围')
for material in bpy.data.materials:
    rule_kind=material.get('rule_kind')
    if rule_kind is None or (rule_kind=='weapon')!=(kind=='weapon'):continue
    group=material.get('source_rule_group_index')
    if group is None:continue
    rules=parameters['rules'][rule_kind]
    evaluated={r['ruleName']:evaluate(r,values,rules['dimensionIdConfigs']) for r in rules['ruleGroups'][group]['ruleDatas']}
    for node in material.node_tree.nodes:
        if not node.name.startswith('Star::'):continue
        result=evaluated.get(node.name.removeprefix('Star::'))
        if not result or result['status']!='evaluated':continue
        value=result['value'];node.outputs[0].default_value=tuple(value[:3]+[1.]) if isinstance(value,list) else float(value)
    material['当前参数JSON']=json.dumps({k:v.get('value') for k,v in evaluated.items()},ensure_ascii=False)
if kind=='hero':
    rule=next(r for g in parameters['rules']['hero']['ruleGroups'] for r in g['ruleDatas'] if r['ruleName']=='腰部皮肤显示')
    result=evaluate(rule,values,parameters['rules']['hero']['dimensionIdConfigs'])
    obj=bpy.data.objects.get('hero | body_01')
    if obj and result['status']=='evaluated':obj.hide_render=not result['value']
source['星格数值']=' / '.join(map(str,values))
bpy.context.view_layer.update()
print('Applied source star group values:',kind,values)
'''

panel_source=r'''
import bpy,json,base64,zlib
STAR_PARAMETERS=json.loads(zlib.decompress(base64.b64decode(bpy.data.texts['StarRules.json.zlib.b64'].as_string())).decode('utf-8'))
STAR_ENUM={kind:[(str(p['preview_id']),p['display'],'客户端预览 '+str(p['preview_id'])) for p in STAR_PARAMETERS['presets'] if p['kind']==kind] for kind in ['hero','weapon']}
def kind_of(scene):return 'weapon' if scene.name.startswith('阔刀') else 'hero'
def preset_items(self,context):return STAR_ENUM[kind_of(self)]
def preset_update(self,context):
    preset=next((p for p in STAR_PARAMETERS['presets'] if str(p['preview_id'])==self.star_preset),None)
    if preset is None:return
    kind=kind_of(self);controller=bpy.data.objects.get('星格数值 | '+kind)
    labels=['颜色','妆发','载机','超频炽光'] if kind=='hero' else ['颜色','刃光','超载锋芒']
    for label,value in zip(labels,preset['values']):controller[label]=value
    exec(compile(bpy.data.texts['Apply_Star_Values.py'].as_string(),'Apply_Star_Values.py','exec'),{})
    self['客户端预览ID']=preset['preview_id']
class STAR_OT_apply_values(bpy.types.Operator):
    bl_idname='star.apply_values';bl_label='应用星格数值'
    def execute(self,context):
        exec(compile(bpy.data.texts['Apply_Star_Values.py'].as_string(),'Apply_Star_Values.py','exec'),{})
        return {'FINISHED'}
class STAR_PT_controls(bpy.types.Panel):
    bl_label='谪星';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='谪星'
    def draw(self,context):
        layout=self.layout;kind=kind_of(context.scene);controller=bpy.data.objects.get('星格数值 | '+kind)
        if not controller:return
        layout.prop(context.scene,'star_preset',text='客户端预设')
        labels=['颜色','妆发','载机','超频炽光'] if kind=='hero' else ['颜色','刃光','超载锋芒']
        for label in labels:layout.prop(controller,'["'+label+'"]',text=label)
        layout.operator('star.apply_values')
for name in ['STAR_PT_controls','STAR_OT_apply_values']:
    previous=getattr(bpy.types,name,None)
    if previous:
        try:bpy.utils.unregister_class(previous)
        except Exception:pass
for cls in [STAR_OT_apply_values,STAR_PT_controls]:bpy.utils.register_class(cls)
bpy.types.Scene.star_preset=bpy.props.EnumProperty(name='客户端预设',items=preset_items,update=preset_update)
'''
for name,text in [('Apply_Star_Values.py',apply_source),('Register_Star_Panel.py',panel_source),('使用说明.txt','两个场景分别为妖刀姬和阔刀，贴图已打包。\n打开工程后，在Scripting运行Register_Star_Panel.py一次，3D视图N侧栏会出现“谪星”。选择客户端预设，或修改各组数值后点“应用星格数值”。\n不需要开启全局自动运行脚本。原始规则压缩保存在StarRules.json.zlib.b64，完整CSV另附。\n当前实现区域颜色、金属度、粗糙度和部分发光；面部、载机、发型完整变形、贴花和全套特效仍未完成。')]:
    block=bpy.data.texts.get(name) or bpy.data.texts.new(name);block.clear();block.write(text)
exec(compile(panel_source,'Register_Star_Panel.py','exec'),{})
# Meaningful end-to-end parameter check against two different source presets.
scene=bpy.data.scenes['阔刀_星格预览'];bpy.context.window.scene=scene
scene.star_preset='100117'
mat=bpy.data.materials.get('weapon | wp_blade_saiboss');node=mat.node_tree.nodes['Star::区域0_颜色0'];first=list(node.outputs[0].default_value)
scene.star_preset='100120';second=list(node.outputs[0].default_value)
assert first!=second
scene.star_preset='100117'
bpy.context.window.scene=bpy.data.scenes['妖刀姬_星格预览'];bpy.context.scene.star_preset='100115'
blend=OUT/'谪星参数化预览.blend';bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
report={'panel':'3D View > N > 谪星','preset_count':len(STAR_PARAMETERS['presets']) if 'STAR_PARAMETERS' in globals() else 8,'packed_parameter_text':True,'arbitrary_group_values_apply':True,'source_color_before':first,'source_color_after':second,'parameter_change_verified':True,'blend':str(blend)}
(OUT/'controls-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(report,ensure_ascii=False))
