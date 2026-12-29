bl_info = {'name': 'TN 皮肤预览', 'author': 'TN', 'version': (1, 4, 0), 'blender': (4, 5, 0), 'category': '3D View'}

import base64
import json
import math
import random
import time
import zlib
import bpy
from bpy.app.handlers import persistent
from mathutils import Vector
try:
    if __package__:
        from . import runtime as features
    else:
        import tn_star_runtime as features
except ImportError:
    features = None
try:
    if __package__:from . import extra
    else:import tn_extra_runtime as extra
except ImportError:extra=None

_CACHE = {}
_APPLYING = set()
LABELS = {'hero': ['颜色', '妆发', '载机', '超频炽光'], 'weapon': ['颜色', '刃光', '超载锋芒']}
SCENES = {'hero': '妖刀姬_星格预览', 'weapon': '阔刀_星格预览'}
_ROTATION_CLOCK = None


def rotation_center(scene):
    kind=scene.get('tnextra_kind') or kind_of(scene)
    if kind=='hero':return Vector((.38,0,1.15))
    if kind=='weapon':return Vector((0,0,1.4))
    if kind=='yunqing':return Vector((0,0,1.1))
    return Vector((0,0,1.3 if getattr(scene,'tnextra_mode','').startswith('BATTLE') else .82))


def apply_rotation(scene,context=None,reset_base=False):
    if scene.camera is None:return
    center=rotation_center(scene)
    if reset_base or 'tn_rotate_base' not in scene:scene['tn_rotate_base']=list(scene.camera.location-center)
    base=Vector(scene['tn_rotate_base']);angle=math.radians(getattr(scene,'tn_rotate_angle',0));scene.camera.location=center+Vector((base.x*math.cos(angle)-base.y*math.sin(angle),base.x*math.sin(angle)+base.y*math.cos(angle),base.z));scene.camera.rotation_euler=(center-scene.camera.location).to_track_quat('-Z','Y').to_euler()
    for win in bpy.context.window_manager.windows:
        if win.scene==scene:
            for area in win.screen.areas:
                if area.type=='VIEW_3D':
                    if context is not None:area.spaces.active.region_3d.view_perspective='CAMERA'
                    area.tag_redraw()
    if features:features.update_frame(scene,True)


def rotation_update(scene,context):
    apply_rotation(scene,context)


def enable_rotation(scene,context):
    global _ROTATION_CLOCK
    _ROTATION_CLOCK=time.perf_counter()
    if scene.tn_auto_rotate:
        for win in bpy.context.window_manager.windows:
            if win.scene==scene:
                for area in win.screen.areas:
                    if area.type=='VIEW_3D':area.spaces.active.region_3d.view_perspective='CAMERA'
    apply_rotation(scene)


def rotation_tick():
    global _ROTATION_CLOCK
    now=time.perf_counter();dt=min(.12,max(0,now-(_ROTATION_CLOCK or now)));_ROTATION_CLOCK=now;active=False
    if not bpy.app.is_job_running('RENDER'):
        for scene in bpy.data.scenes:
            if getattr(scene,'tn_auto_rotate',False) and (project(scene) or scene.get('tnextra_kind')):
                active=True;scene.tn_rotate_angle=(scene.tn_rotate_angle+scene.tn_rotate_speed*dt)%360
    return 1/30 if active else .15


def draw_rotation(layout,scene):
    box=layout.box();box.prop(scene,'tn_auto_rotate',text='自动旋转');box.prop(scene,'tn_rotate_angle',text='角度');box.prop(scene,'tn_rotate_speed',text='速度 °/秒');box.operator('tnstar.rotation_reset',text='回到正面',icon='LOOP_BACK')


def parameters():
    text = bpy.data.texts.get('StarRules.json.zlib.b64')
    if text is None:
        return None
    key = (bpy.data.filepath, text.as_pointer())
    if _CACHE.get('key') != key:
        data = json.loads(zlib.decompress(base64.b64decode(text.as_string())))
        _CACHE.clear()
        _CACHE.update(key=key, data=data)
        for kind in LABELS:
            _CACHE[kind] = [('CUSTOM', '自定义 / 随机', '手动输入或随机生成', 0)] + [(str(p['preview_id']), p['display'], '客户端预设 ' + str(p['preview_id']), p['preview_id']) for p in data['presets'] if p['kind'] == kind]
    return _CACHE['data']


def kind_of(scene):
    return scene.get('tnstar_kind', 'weapon' if scene.name.startswith('阔刀') else 'hero')


def project(scene):
    return scene is not None and scene.name in SCENES.values() and bpy.data.objects.get('星格数值 | ' + kind_of(scene)) is not None


def srgb_linear(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def color32(value, gamma):
    rgba = [((value >> (i * 8)) & 255) / 255 for i in range(4)]
    return [srgb_linear(v) if gamma and i < 3 else v for i, v in enumerate(rgba)]


def evaluate(rule, values, dimensions):
    packed = sum(int(v) * 10 ** d['digitRange']['x'] for v, d in zip(values, dimensions))
    interval = rule['ruleIndexRange']
    number = (packed // 10 ** interval['x']) % 10 ** (interval['y'] - interval['x'] + 1)
    found = [s for s in rule['subRules'] if s['subRuleStartNumber'] <= number <= s['subRuleEndNumber']]
    if len(found) != 1:
        raise ValueError('规则区间未唯一命中：' + rule['ruleName'])
    sub = found[0]
    mode, ptype = sub['interpolation'], sub['paramType']
    if mode not in (0, 1):
        raise ValueError('尚未支持的规则插值')
    start, end = sub['subRuleStartNumber'], sub['subRuleEndNumber']
    factor = (number - start) / (end - start) if mode == 1 and end > start else 0
    if ptype == 0:
        return bool(sub['booleanValue'])
    if ptype == 5:
        a = color32(sub['color32StartValue']['rgba'], sub['gamma'])
        b = color32(sub['color32EndValue']['rgba'], sub['gamma'])
    else:
        width = {1: 1, 2: 2, 3: 3, 4: 4, 6: 4}[ptype]
        a = [sub['vectorStartValue'][k] for k in 'xyzw'][:width]
        b = [sub['vectorEndValue'][k] for k in 'xyzw'][:width]
    value = [x + (y - x) * factor for x, y in zip(a, b)]
    if not all(math.isfinite(v) for v in value):
        raise ValueError('规则值非有限数')
    return value[0] if ptype == 1 else value


def apply_values(scene):
    key = scene.as_pointer()
    if key in _APPLYING:
        return None
    _APPLYING.add(key)
    try:
        return _apply_values(scene)
    finally:
        _APPLYING.discard(key)


def _apply_values(scene):
    data = parameters()
    kind = kind_of(scene)
    controller = bpy.data.objects['星格数值 | ' + kind]
    values = [int(controller[label]) for label in LABELS[kind]]
    if values[-1] not in (0, 1):
        raise ValueError(LABELS[kind][-1] + '只支持关闭0或开启1')
    for v, d in zip(values, data['rules'][kind]['dimensionIdConfigs']):
        width = d['digitRange']['y'] - d['digitRange']['x'] + 1
        if not 0 <= v < 10 ** width:
            raise ValueError('星格数值超出范围')
    count = 0
    changed = 0
    changed_visible = 0
    visible_materials = {slot.material.name for obj in scene.objects if not obj.hide_render and not obj.hide_viewport for slot in obj.material_slots if slot.material}
    resolved = {}
    for material in bpy.data.materials:
        rule_kind = material.get('rule_kind')
        group = material.get('source_rule_group_index')
        if rule_kind not in LABELS and rule_kind != 'hair':
            continue
        if (rule_kind == 'weapon') != (kind == 'weapon') or group is None:
            continue
        rules = data['rules'][rule_kind]
        evaluated = {r['ruleName']: evaluate(r, values, rules['dimensionIdConfigs']) for r in rules['ruleGroups'][group]['ruleDatas']}
        for node in material.node_tree.nodes:
            if not node.name.startswith('Star::'):
                continue
            if 'tnstar_rule_group' in node:
                binding = (node['tnstar_rule_kind'], int(node['tnstar_rule_group']), int(node['tnstar_rule_index']))
                if binding not in resolved:
                    rule_set = data['rules'][binding[0]]
                    resolved[binding] = evaluate(rule_set['ruleGroups'][binding[1]]['ruleDatas'][binding[2]], values, rule_set['dimensionIdConfigs'])
                value = resolved[binding]
            else:
                value = evaluated.get(node.name[6:])
            if value is None:
                continue
            target = tuple(value[:3] + [1.]) if isinstance(value, list) else float(value)
            previous = node.outputs[0].default_value
            delta = max(abs(a-b) for a,b in zip(previous,target)) if isinstance(target,tuple) else abs(previous-target)
            if delta > 1e-7:
                node.outputs[0].default_value = target
                changed += 1
                if material.name in visible_materials and node.outputs[0].is_linked:
                    changed_visible += 1
            count += 1
        material['当前参数JSON'] = json.dumps(evaluated, ensure_ascii=False)
    if kind == 'hero':
        rules = data['rules']['hero']
        rule = next(r for g in rules['ruleGroups'] for r in g['ruleDatas'] if r['ruleName'] == '腰部皮肤显示')
        obj = bpy.data.objects.get('hero | body_01')
        if obj:
            hidden = not evaluate(rule, values, rules['dimensionIdConfigs'])
            if obj.hide_render != hidden or obj.hide_viewport != hidden:
                changed_visible += 1
            obj.hide_render = hidden
            obj.hide_viewport = hidden
    if features is not None and bpy.data.texts.get('StarFeatures.json.zlib.b64'):
        changed_visible += features.apply_features(scene,kind,values)
    preset = next((p for p in data['presets'] if p['kind'] == kind and p['values'] == values), None)
    scene['客户端预览ID'] = preset['preview_id'] if preset else 0
    selection = str(preset['preview_id']) if preset else 'CUSTOM'
    if scene.tnstar_preset != selection:
        scene.tnstar_preset = selection
    scene['星格数值'] = ' / '.join(map(str, values))
    scene['tnstar_feedback'] = '已更新预览' if changed_visible else '已应用；已接入的效果未变化'
    scene['tnstar_last_changed_nodes'] = changed
    scene['tnstar_last_visible_changes'] = changed_visible
    for window in bpy.context.window_manager.windows:
        if window.scene == scene:
            window.view_layer.update()
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    return {'kind': kind, 'values': values, 'updated_nodes': count, 'changed_nodes': changed, 'visible_changes': changed_visible}


def preset_items(self, context):
    return _CACHE.get(kind_of(self), []) if parameters() else []


def preset_update(self, context):
    if not project(self) or self.as_pointer() in _APPLYING:
        return
    data = parameters()
    kind = kind_of(self)
    preset = next((p for p in data['presets'] if p['kind'] == kind and str(p['preview_id']) == self.tnstar_preset), None)
    if preset:
        controller = bpy.data.objects['星格数值 | ' + kind]
        for i, (label, value) in enumerate(zip(LABELS[kind], preset['values'])):
            controller[label] = bool(value) if i == len(LABELS[kind])-1 else value
        apply_values(self)


def dimension_get(index):
    def getter(scene):
        if not project(scene):
            return False if index == -1 else 0
        value = bpy.data.objects['星格数值 | '+kind_of(scene)][LABELS[kind_of(scene)][index]]
        return bool(value) if index == -1 else int(value)
    return getter


def dimension_set(index):
    def setter(scene, value):
        if not project(scene):
            return
        kind = kind_of(scene)
        label = LABELS[kind][index]
        if index == -1:
            value = bool(value)
        else:
            dr = parameters()['rules'][kind]['dimensionIdConfigs'][index]['digitRange']
            value = max(0,min(int(value),10**(dr['y']-dr['x']+1)-1))
        bpy.data.objects['星格数值 | '+kind][label] = value
    return setter


def dimension_update(scene, context):
    if not project(scene) or scene.as_pointer() in _APPLYING:
        return
    if scene.tnstar_auto_apply:
        apply_values(scene)
    else:
        scene['tnstar_feedback'] = '数值已修改，尚未应用'


def automatic_update(scene, context):
    if project(scene) and scene.tnstar_auto_apply:
        apply_values(scene)


def prepare_view(space):
    space.shading.type = 'MATERIAL'
    space.shading.use_scene_lights = True
    space.shading.use_scene_world = True
    space.show_region_ui = True
    space.overlay.show_overlays = False
    space.clip_start = .1
    space.clip_end = 4000


def set_view(context, mode):
    if mode!='MODEL':context.scene.tn_auto_rotate=False
    space = context.space_data
    prepare_view(space)
    region = space.region_3d
    if mode == 'MODEL':
        region.view_perspective = 'CAMERA'
        region.view_camera_zoom = -16
        region.view_camera_offset = (0, 0)
        return
    if mode == 'WIDE':
        if context.scene.get('tnstar_environment')=='sakura':eye,target=Vector((-26,-40,13)),Vector((4,20,10))
        else:eye, target = Vector((38, -43, 30)), Vector((0, 8, 3))
        space.lens=36
    elif mode == 'FACE':
        eye,target=Vector((.5,-1.4,1.75)),Vector((.38,0,1.68));space.lens=85
    elif mode == 'BACK':
        eye,target=Vector((-1.4,6.8,2.25)),Vector((.38,0,1.25));space.lens=50
    else:
        eye, target = Vector((0, -11, 1.7)), Vector((0, 3, 1.7))
        space.lens=40
    region.view_perspective = 'PERSP'
    region.view_rotation = (target - eye).to_track_quat('-Z', 'Y')
    region.view_distance = 0.0
    region.view_location = eye


class TNSTAR_OT_apply(bpy.types.Operator):
    bl_idname = 'tnstar.apply'
    bl_label = '应用星格数值'
    def execute(self, context):
        try:
            apply_values(context.scene)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class TNSTAR_OT_rotation_reset(bpy.types.Operator):
    bl_idname='tnstar.rotation_reset'
    bl_label='回到正面'
    def execute(self,context):
        context.scene.tn_auto_rotate=False;context.scene.tn_rotate_angle=0
        return {'FINISHED'}


class TNSTAR_OT_random(bpy.types.Operator):
    bl_idname = 'tnstar.random'
    bl_label = '随机星格'
    bl_description = '按当前模型各星格维度的合法范围随机取值并立即应用'
    def execute(self, context):
        kind = kind_of(context.scene)
        data = parameters()
        controller = bpy.data.objects['星格数值 | ' + kind]
        for i, (label, dimension) in enumerate(zip(LABELS[kind], data['rules'][kind]['dimensionIdConfigs'])):
            width = dimension['digitRange']['y'] - dimension['digitRange']['x'] + 1
            controller[label] = bool(random.randrange(2)) if i == len(LABELS[kind])-1 else random.randrange(10 ** width)
        apply_values(context.scene)
        return {'FINISHED'}


class TNSTAR_OT_play(bpy.types.Operator):
    bl_idname='tnstar.play'
    bl_label='播放 / 暂停特效'
    def execute(self,context):
        bpy.ops.screen.animation_play()
        return {'FINISHED'}


class TNSTAR_OT_restart(bpy.types.Operator):
    bl_idname='tnstar.restart'
    bl_label='重新播放'
    def execute(self,context):
        context.scene.frame_set(1)
        if not context.screen.is_animation_playing:bpy.ops.screen.animation_play()
        return {'FINISHED'}


class TNSTAR_OT_scene(bpy.types.Operator):
    bl_idname = 'tnstar.scene'
    bl_label = '切换模型'
    kind: bpy.props.EnumProperty(items=[('hero', '妖刀姬', ''), ('weapon', '阔刀', ''),('yunqing','云庆',''),('chain','链剑','')])
    def execute(self, context):
        context.window.scene = bpy.data.scenes[(SCENES if self.kind in SCENES else extra.SCENES)[self.kind]]
        set_view(context, 'MODEL')
        return {'FINISHED'}


class TNSTAR_OT_view(bpy.types.Operator):
    bl_idname = 'tnstar.view'
    bl_label = '切换视角'
    mode: bpy.props.EnumProperty(items=[('MODEL', '模型全身', ''), ('FACE','妆发近景',''), ('BACK','载机背面',''), ('WIDE', '庭院全景', ''), ('ENTRY', '地面入口', '')])
    def execute(self, context):
        set_view(context, self.mode)
        return {'FINISHED'}


class TNSTAR_OT_walk(bpy.types.Operator):
    bl_idname = 'tnstar.walk'
    bl_label = '进入自由漫游'
    bl_description = 'WASD移动，鼠标转向，滚轮调速，左键确认，Esc退出'
    def execute(self, context):
        context.scene.tn_auto_rotate=False
        if context.region.type != 'WINDOW':
            region = next(r for r in context.area.regions if r.type == 'WINDOW')
            with context.temp_override(region=region):
                if context.space_data.region_3d.view_perspective == 'CAMERA':
                    set_view(context, 'ENTRY')
                return self.start(context)
        if context.space_data.region_3d.view_perspective == 'CAMERA':
            set_view(context, 'ENTRY')
        return self.start(context)
    def start(self, context):
        bpy.ops.view3d.walk('INVOKE_DEFAULT')
        return {'FINISHED'}


class TNSTAR_PT_controls(bpy.types.Panel):
    bl_label = '皮肤预览'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = '谪星'
    @classmethod
    def poll(cls, context):
        return project(context.scene) or bool(extra and context.scene.name in extra.SCENES.values())
    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for kind, label in [('hero', '妖刀姬'), ('weapon', '阔刀')]:
            row.operator('tnstar.scene', text=label, depress=project(context.scene) and kind_of(context.scene) == kind).kind = kind
        if extra and bpy.data.texts.get('ExtraSkins.json.zlib.b64'):
            row=layout.row(align=True)
            for kind,label in [('yunqing','云庆'),('chain','链剑')]:row.operator('tnstar.scene',text=label,depress=context.scene.get('tnextra_kind')==kind).kind=kind
        if context.scene.get('tnextra_kind'):
            box=layout.box();box.prop(context.scene,'tnextra_mode',text='形态 / 动作')
            if context.scene.get('tnextra_kind')=='yunqing':box.prop(context.scene,'tnextra_hood',text='兜帽')
            else:box.prop(context.scene,'tnextra_blend',text='晶体变形')
            box.prop(context.scene,'tnextra_fx',text='特效')
            row=box.row(align=True);row.operator('tnstar.play',text='暂停' if context.screen.is_animation_playing else '播放',icon='PAUSE' if context.screen.is_animation_playing else 'PLAY');row.operator('tnstar.restart',text='重播',icon='FILE_REFRESH');box.prop(context.scene,'frame_current',text='帧')
            draw_rotation(layout,context.scene)
            row=layout.row(align=True);row.operator('tnstar.view',text='模型全身').mode='MODEL';row.operator('tnstar.view',text='庭院全景').mode='WIDE';layout.operator('tnstar.walk');return
        box = layout.box()
        box.prop(context.scene, 'tnstar_preset', text='预设')
        kind = kind_of(context.scene)
        extended=features is not None and bpy.data.texts.get('StarFeatures.json.zlib.b64') is not None
        box.prop(context.scene, 'tnstar_value0', text='颜色')
        box.prop(context.scene, 'tnstar_value1', text='妆发' if kind=='hero' else '刃光')
        if kind == 'hero':
            box.prop(context.scene, 'tnstar_value2', text='载机' if extended else '载机（未还原）')
        box.prop(context.scene, 'tnstar_fx', text=LABELS[kind][-1]+('' if extended else '（未还原）'))
        box.prop(context.scene, 'tnstar_auto_apply', text='输入后自动应用')
        box.operator('tnstar.apply', icon='CHECKMARK')
        box.operator('tnstar.random', icon='FILE_REFRESH')
        box.label(text=context.scene.get('tnstar_feedback',''))
        if extended:
            animation=layout.box()
            if kind=='hero':
                animation.prop(context.scene,'tnstar_carrier_pose',text='载机姿态')
                animation.label(text='妆发配置 '+str(context.scene.get('tnstar_hair_config',0)+1)+' / 16')
            row=animation.row(align=True)
            row.operator('tnstar.play',text='暂停特效' if context.screen.is_animation_playing else '播放特效',icon='PAUSE' if context.screen.is_animation_playing else 'PLAY')
            row.operator('tnstar.restart',text='重播',icon='FILE_REFRESH')
            animation.prop(context.scene,'frame_current',text='帧')
        layout.separator()
        draw_rotation(layout,context.scene)
        row = layout.row(align=True)
        row.operator('tnstar.view', text='模型全身', icon='VIEW_CAMERA').mode = 'MODEL'
        row.operator('tnstar.view', text='庭院全景' if context.scene.get('tnstar_environment')=='sakura' else '街区全景', icon='WORLD').mode = 'WIDE'
        if kind=='hero':
            row=layout.row(align=True)
            row.operator('tnstar.view',text='妆发近景').mode='FACE'
            row.operator('tnstar.view',text='载机背面').mode='BACK'
        layout.operator('tnstar.view', text='地面入口', icon='VIEW_PERSPECTIVE').mode = 'ENTRY'
        layout.operator('tnstar.walk', icon='VIEW_PAN')
        col = layout.column(align=True)
        col.scale_y = .85
        col.label(text='WASD 移动 · 鼠标转向')
        col.label(text='滚轮调速 · 左键确认 · Esc 退出')


@persistent
def on_load(_):
    _CACHE.clear()
    for window in bpy.context.window_manager.windows:
        if project(window.scene):
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    prepare_view(area.spaces.active)
    if bpy.data.texts.get('StarRules.json.zlib.b64'):
        parameters()
        for scene in bpy.data.scenes:
            if project(scene):
                kind = kind_of(scene)
                controller = bpy.data.objects['星格数值 | ' + kind]
                label = LABELS[kind][-1]
                controller[label] = bool(controller[label])
                apply_values(scene)
    if extra:
        for name in extra.SCENES.values():
            if name in bpy.data.scenes:extra.apply(bpy.data.scenes[name])


CLASSES = (TNSTAR_OT_apply, TNSTAR_OT_rotation_reset, TNSTAR_OT_random, TNSTAR_OT_play, TNSTAR_OT_restart, TNSTAR_OT_scene, TNSTAR_OT_view, TNSTAR_OT_walk, TNSTAR_PT_controls)


def deferred_ready():
    on_load(None)
    return None


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tnstar_preset = bpy.props.EnumProperty(name='客户端预设', items=preset_items, update=preset_update)
    bpy.types.Scene.tnstar_auto_apply = bpy.props.BoolProperty(name='输入后自动应用',default=True,update=automatic_update)
    bpy.types.Scene.tn_auto_rotate=bpy.props.BoolProperty(name='自动旋转',default=False,update=enable_rotation)
    bpy.types.Scene.tn_rotate_angle=bpy.props.FloatProperty(name='旋转角度',min=0,max=360,default=0,update=rotation_update)
    bpy.types.Scene.tn_rotate_speed=bpy.props.FloatProperty(name='旋转速度',min=-90,max=90,default=15)
    bpy.app.timers.register(rotation_tick,first_interval=.15,persistent=True)
    for index in range(3):
        setattr(bpy.types.Scene,'tnstar_value'+str(index),bpy.props.IntProperty(name='星格数值',min=0,max=9999 if index==0 else 999,get=dimension_get(index),set=dimension_set(index),update=dimension_update))
    bpy.types.Scene.tnstar_fx = bpy.props.BoolProperty(name='特效开关',get=dimension_get(-1),set=dimension_set(-1),update=dimension_update)
    bpy.types.Scene.tnstar_carrier_pose=bpy.props.EnumProperty(name='载机姿态',items=[('DEFAULT','常态','原始Default姿态'),('THRUST','推进','原始Thrust姿态与推进粒子'),('INAIR','滞空','原始InAir姿态与滞空粒子')],default='DEFAULT',update=dimension_update)
    if extra:
        bpy.types.Scene.tnextra_mode=bpy.props.EnumProperty(name='形态 / 动作',items=extra.items,update=extra.set_mode)
        bpy.types.Scene.tnextra_hood=bpy.props.BoolProperty(name='兜帽',default=True,update=extra.apply)
        bpy.types.Scene.tnextra_fx=bpy.props.BoolProperty(name='特效',default=True,update=extra.apply)
        bpy.types.Scene.tnextra_blend=bpy.props.FloatProperty(name='晶体变形',min=0,max=1,default=0,update=extra.apply)
    if features is not None:features.register_handlers()
    bpy.app.handlers.load_post.append(on_load)
    bpy.app.timers.register(deferred_ready, first_interval=.2)


def unregister():
    if bpy.app.timers.is_registered(rotation_tick):bpy.app.timers.unregister(rotation_tick)
    if bpy.app.timers.is_registered(deferred_ready):
        bpy.app.timers.unregister(deferred_ready)
    if on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(on_load)
    if hasattr(bpy.types.Scene, 'tnstar_preset'):
        del bpy.types.Scene.tnstar_preset
    for name in ['tnstar_auto_apply','tnstar_value0','tnstar_value1','tnstar_value2','tnstar_fx','tnstar_carrier_pose','tnextra_mode','tnextra_hood','tnextra_fx','tnextra_blend','tn_auto_rotate','tn_rotate_angle','tn_rotate_speed']:
        if hasattr(bpy.types.Scene,name):delattr(bpy.types.Scene,name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    _CACHE.clear()
    if features is not None:features.unregister_handlers()
