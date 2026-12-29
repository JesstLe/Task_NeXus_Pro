"""Run via Blender MCP: shared architectural district and persistent local controls."""
import bpy
import addon_utils
import importlib
import json
import math
import shutil
import sys
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/test-stars-20261103/blender'
SCENES = [bpy.data.scenes[n] for n in ['妖刀姬_星格预览', '阔刀_星格预览']]

# Replace only the generated environment owned by this script.
old = bpy.data.collections.get('TN | 自由漫游街区')
if old:
    for obj in list(old.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(old)
district = bpy.data.collections.new('TN | 自由漫游街区')
district['task_owned'] = True
for scene in SCENES:
    scene.collection.children.link(district)

mesh_cache = {}
materials = {}


def material(name, color, metal=0, rough=.5, emission=0, noise=False):
    name = '街区 | ' + name
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    bsdf = tree.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Metallic'].default_value = metal
    bsdf.inputs['Roughness'].default_value = rough
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*color, 1)
        bsdf.inputs['Emission Strength'].default_value = emission
    if noise:
        tex = tree.nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value = 16
        bump = tree.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = .16
        bump.inputs['Distance'].default_value = .035
        tree.links.new(tex.outputs['Fac'], bump.inputs['Height'])
        tree.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    materials[name] = mat
    return mat


ivory = material('浅色石材', (.53, .56, .55), rough=.63, noise=True)
concrete = material('深色混凝土', (.12, .155, .18), rough=.72, noise=True)
metal = material('钛金属', (.12, .16, .19), .78, .29)
dark = material('幕墙玻璃', (.028, .095, .12), .62, .14)
floor = material('广场灰石', (.22, .27, .29), .13, .62, noise=True)
road = material('道路沥青', (.045, .061, .075), rough=.85, noise=True)
water = material('水池', (.025, .16, .20), .62, .12)
teal = material('青色灯带', (.035, .65, .82), .25, .25, 4)
amber = material('暖色灯带', (1., .43, .15), .18, .32, 3)
windowlit = material('窗内暖光', (.75, .42, .20), .1, .4, .8)
wood = material('木质座椅', (.25, .12, .065), rough=.6, noise=True)
green = material('树冠青绿', (.045, .16, .12), rough=.9)
green2 = material('树冠浅绿', (.12, .23, .15), rough=.9)
soil = material('种植土', (.045, .035, .025), rough=1)


def mesh_object(name, verts, faces, mat, loc=(0, 0, 0), key=None):
    cachekey = (key, mat.name)
    mesh = mesh_cache.get(cachekey) if key else None
    if mesh is None:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(mat)
        mesh.update()
        if key:
            mesh_cache[cachekey] = mesh
    obj = bpy.data.objects.new(name, mesh)
    district.objects.link(obj)
    obj.location = loc
    return obj


def box(name, loc, dims, mat, bevel=0):
    x, y, z = [v / 2 for v in dims]
    verts = [(-x,-y,-z), (x,-y,-z), (x,y,-z), (-x,y,-z), (-x,-y,z), (x,-y,z), (x,y,z), (-x,y,z)]
    faces = [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]
    obj = mesh_object(name, verts, faces, mat, loc, ('box', *dims))
    if bevel:
        mod = obj.modifiers.new('建筑倒角', 'BEVEL')
        mod.width, mod.segments = bevel, 2
    return obj


def cylinder(name, loc, radius, depth, mat, count=48):
    verts = [(radius * math.cos(i * math.tau / count), radius * math.sin(i * math.tau / count), z) for z in (-depth / 2, depth / 2) for i in range(count)]
    faces = [tuple(range(count-1,-1,-1)), tuple(range(count,count*2))] + [(i, (i+1)%count, (i+1)%count+count, i+count) for i in range(count)]
    return mesh_object(name, verts, faces, mat, loc, ('cyl', radius, depth, count))


def ring(name, loc, radius, thickness, mat, vertical=False):
    count, sides = 96, 8
    verts = []
    for i in range(count):
        a = i * math.tau / count
        for j in range(sides):
            b = j * math.tau / sides
            r = radius + thickness * math.cos(b)
            p = (r * math.cos(a), r * math.sin(a), thickness * math.sin(b))
            verts.append((p[0], -p[2], p[1]) if vertical else p)
    faces = [(i*sides+j, ((i+1)%count)*sides+j, ((i+1)%count)*sides+(j+1)%sides, i*sides+(j+1)%sides) for i in range(count) for j in range(sides)]
    obj = mesh_object(name, verts, faces, mat, loc, ('ring', radius, thickness, vertical))
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


# A 140 x 140 m ground, a 38 m plaza, and walkable architectural volumes.
box('街区地基', (0, 8, -.23), (140, 140, .4), concrete)
box('中央广场', (0, 4, -.08), (38, 38, .14), floor, .06)
for x in (-23, 23):
    box('纵向街道', (x, 8, -.01), (7, 110, .04), road)
    for y in range(-40, 60, 6):
        box('道路分隔线', (x, y, .018), (.12, 2.7, .016), ivory)
for y in (-19, 37):
    box('横向街道', (0, y, -.01), (70, 6, .04), road)
for x in range(-16, 19, 4):
    box('广场伸缩缝', (x, 4, -.002), (.025, 38, .012), concrete)
for y in range(-12, 24, 4):
    box('广场伸缩缝', (0, y, -.002), (38, .025, .012), concrete)
for x in (-3.3, 3.3):
    box('步行轴线灯', (x, -4, .018), (.045, 20, .025), teal)

# A portal behind the real character/weapon; no plinth under their feet.
ring('展台后方建筑环', (0, 4.4, 2.65), 2.6, .13, metal, True)
ring('建筑环内灯', (0, 4.39, 2.65), 2.43, .025, teal, True)
for x in (-2.6, 2.6):
    box('建筑环基座', (x, 4.4, .25), (.7, 1.1, .5), concrete, .06)

# Open-front museum: real roof, side walls and an accessible interior.
box('主展馆台基', (0, 24, .25), (27, 16, .5), concrete, .1)
for i in range(3):
    box('展馆入口台阶', (0, 15.5 - i*.55, .065*(3-i)), (18, .7, .13*(3-i)), ivory, .025)
box('主展馆后墙', (0, 31.5, 4.3), (27, .5, 8.1), concrete, .08)
box('主展馆西墙', (-13.2, 24, 4.3), (.6, 15, 8.1), ivory, .08)
box('主展馆东墙', (13.2, 24, 4.3), (.6, 15, 8.1), ivory, .08)
box('主展馆悬挑屋盖', (0, 23.8, 8.55), (29, 18, .65), ivory, .1)
box('主展馆深色檐口', (0, 14.83, 8.48), (29, .15, .3), metal)
box('主展馆檐口灯', (0, 14.73, 8.44), (28.5, .045, .05), amber)
for x in (-11, -7, 7, 11):
    box('展馆立柱', (x, 17, 4.5), (.38, .65, 8), metal, .035)
    box('立柱竖灯', (x, 16.66, 4.5), (.045, .02, 7.1), teal)
for x in (-9, 9):
    box('入口侧玻璃', (x, 17.2, 3.9), (7, .09, 6.4), dark)
for x in range(-10, 12, 2):
    box('后墙竖向金属格栅', (x, 31.2, 4.5), (.07, .18, 7.1), metal)
for x in (-7, 0, 7):
    cylinder('室内陈列台', (x, 25.8, .85), 1.2, .7, metal)
    ring('室内展台灯', (x, 25.8, 1.21), 1.12, .018, teal)
    box('室内顶部灯', (x, 25, 8.18), (4, 3, .03), windowlit)

# Side gallery and laboratory, with recessed windows, fins and colonnades.
for side in (-1, 1):
    x = side * 16
    box('西画廊' if side < 0 else '东实验楼', (x, 2, 5), (7, 21, 10), ivory, .12)
    box('侧楼深色幕墙', (x - side*3.55, 2, 5.1), (.08, 18, 7.8), dark)
    for y in range(-6, 12, 3):
        box('幕墙竖框', (x - side*3.65, y, 5), (.22, .18, 8.1), metal)
        box('幕墙亮窗', (x - side*3.61, y+1.1, 6.9), (.06, 1.9, .11), windowlit)
    for z in (1.3, 4.2, 7.1, 9.2):
        box('幕墙横框', (x - side*3.67, 2, z), (.26, 19, .16), metal)
    box('侧楼遮阳顶', (side*11, 2, 3.8), (5, 24, .25), concrete, .04)
    for y in range(-9, 14, 4):
        box('广场连廊柱', (side*9.3, y, 1.85), (.22, .3, 3.7), metal)
    box('连廊灯带', (side*9.25, 2, 3.62), (.035, 23, .035), teal)
    for y in (-5, 6):
        box('画廊外侧入口窗', (x, y, 4.1), (7.15, 2.1, 3.5), dark)
    box('侧楼屋顶设备', (x, 5, 10.6), (4.8, 7, 1.2), metal, .1)
    for y in range(3, 8):
        box('屋顶散热片', (x, y, 11.27), (4.2, .12, .12), concrete)

# Elevated rear bridge and a distant skyline made of detailed block volumes.
box('空中连桥底板', (0, 34, 6), (43, 3.2, .4), metal, .05)
box('空中连桥屋盖', (0, 34, 9), (43, 3.6, .22), ivory, .05)
for x in range(-20, 22, 3):
    for y in (32.5, 35.5):
        box('连桥骨架', (x, y, 7.5), (.12, .12, 2.8), metal)
for y in (32.35, 35.65):
    box('连桥沿线灯', (0, y, 6.25), (43, .035, .04), teal)
for i, (x, y, w, d, h) in enumerate([(-38,29,13,15,27), (34,27,12,16,21), (-35,52,16,13,36), (-12,55,14,16,28), (14,58,16,13,43), (36,53,11,15,31), (-38,-13,12,12,14), (36,-12,10,13,18)]):
    box('远景塔楼%02d'%i, (x,y,h/2), (w,d,h), concrete, .15)
    box('塔楼前幕墙', (x,y-d/2-.04,h/2), (w*.8,.08,h*.9), dark)
    for z in range(2, int(h)-1, 3):
        box('塔楼层间线', (x,y-d/2-.13,z), (w*.9,.18,.12), metal)
        for col in range(4):
            if (i+col+z)%3 != 0:
                box('塔楼室内窗光', (x-w*.31+col*w*.207,y-d/2-.15,z+.65), (w*.12,.03,.75), windowlit)
    for dx in (-w*.38, 0, w*.38):
        box('塔楼立面肋', (x+dx,y-d/2-.2,h/2), (.16,.3,h*.94), ivory)
    box('塔楼冠部', (x,y,h+.35), (w+.7,d+.7,.7), metal, .1)
    box('塔楼冠部灯', (x,y-d/2-.4,h+.18), (w*.9,.04,.07), teal)

# Reflecting pools, benches, lamps and planted trees at human scale.
for x in (-6, 6):
    box('水池围边', (x, 8.5, .1), (3.7, 7.8, .22), concrete, .08)
    box('浅水池', (x, 8.5, .22), (3.35, 7.45, .025), water)
    for yy in (5, 12):
        box('水池内灯', (x, yy, .245), (2.8,.035,.02), teal)
for x in (-6.3, 6.3):
    for y in (-6.8, 1.4, 13.5):
        box('座椅底座', (x,y,.2), (2.9,.7,.4), concrete, .05)
        for j in range(5):
            box('座椅木条', (x,y-.25+j*.125,.43), (2.9,.095,.065), wood, .015)
for x in (-10, 10, -28, 28):
    for y in (-12, 2, 16, 39):
        box('树池', (x,y,.19), (2,2,.4), ivory, .09)
        box('树池土', (x,y,.4), (1.7,1.7,.03), soil)
        cylinder('树干', (x,y,2), .11, 3.3, wood, 10)
        # Faceted layered canopies: geometry is shared across all trees.
        for radius,z,depth in [(1.05,3.2,1.0), (1.3,3.8,1.2), (.85,4.6,.85)]:
            cylinder('几何树冠', (x,y,z), radius, depth, green if x<0 else green2, 9)
for x in (-18, 18):
    for y in (-13, 12, 35):
        box('路灯杆', (x,y,2.3), (.1,.1,4.6), metal, .025)
        box('路灯悬臂', (x-.35,y,4.6), (.8,.13,.1), metal)
        box('路灯发光面', (x-.7,y,4.52), (.6,.24,.035), amber)

# Scene illumination: readable materials, late-afternoon sun and soft product lights.
sun_data = bpy.data.lights.new('街区夕照', 'SUN')
sun_data.energy = 2.2
sun_data.angle = math.radians(12)
sun_data.color = (1, .79, .59)
sun = bpy.data.objects.new('街区夕照', sun_data)
district.objects.link(sun)
sun.rotation_euler = (math.radians(28), math.radians(-24), math.radians(-35))
for x in (-7, 7):
    ld = bpy.data.lights.new('展馆室内面光', 'AREA')
    ld.energy = 650
    ld.shape = 'DISK'
    ld.size = 6
    ld.color = (.68,.85,1.)
    obj = bpy.data.objects.new('展馆室内面光',ld)
    district.objects.link(obj)
    obj.location = (x,24,7.8)

world = bpy.data.worlds.get('TN | 街区天空') or bpy.data.worlds.new('TN | 街区天空')
world.use_nodes = True
nodes = world.node_tree.nodes
nodes.clear()
sky = nodes.new('ShaderNodeTexSky')
sky.sky_type = 'NISHITA'
sky.sun_disc = False
sky.sun_elevation = math.radians(20)
sky.sun_rotation = math.radians(145)
background = nodes.new('ShaderNodeBackground')
background.inputs['Strength'].default_value = .22
output = nodes.new('ShaderNodeOutputWorld')
world.node_tree.links.new(sky.outputs['Color'], background.inputs['Color'])
world.node_tree.links.new(background.outputs[0], output.inputs[0])

for scene, kind in zip(SCENES, ['hero','weapon']):
    scene['tnstar_kind'] = kind
    scene['布景范围'] = '140m × 140m；主广场、展馆、连廊、街道、水池、8幢远景塔楼'
    scene.world = world
    for name in [kind+' ground']:
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_render = True
            obj.hide_viewport = True
    for obj in scene.objects:
        if obj.name.startswith(('hero | ', 'hair | ', 'weapon | ')):
            if obj.get('tnstar_plinth_lift'):
                obj.location.z -= obj['tnstar_plinth_lift']
                del obj['tnstar_plinth_lift']
        # Hidden source effect shells must also stay hidden in material preview.
        if obj.type == 'MESH' and obj.name.startswith(('hero | ', 'hair | ', 'weapon | ')):
            obj.hide_viewport = obj.hide_render
    camera = scene.camera
    camera.location = (2.65,-8.5,2.9) if kind=='hero' else (2.5,-8.7,3.1)
    target = Vector((0,0,1.18 if kind=='hero' else 1.52))
    camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.ortho_scale = 2.85 if kind=='hero' else 3.4
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1440

# A shared panoramic camera, in addition to each model camera.
cam_data = bpy.data.cameras.new('街区全景相机')
cam = bpy.data.objects.new('街区全景相机',cam_data)
district.objects.link(cam)
cam.location = (43,-49,35)
cam.rotation_euler = (Vector((0,12,5))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.lens = 38
cam.data.clip_end = 1500

# Install this reviewed local add-on; do not enable global automatic Python execution.
addon_dir = Path(bpy.utils.user_resource('SCRIPTS', path='addons', create=True))
source = ROOT / 'tools/game-research/skins/tn_star_viewer.py'
shutil.copy2(source, addon_dir / 'tn_star_viewer.py')
shutil.copy2(source, OUT / 'tn_star_viewer.py')
for name in ['STAR_PT_controls','STAR_OT_apply_values']:
    cls = getattr(bpy.types,name,None)
    if cls:
        bpy.utils.unregister_class(cls)
if hasattr(bpy.types.Scene,'star_preset'):
    del bpy.types.Scene.star_preset
if 'tn_star_viewer' in sys.modules:
    addon_utils.disable('tn_star_viewer', default_set=True)
    del sys.modules['tn_star_viewer']
bpy.utils.refresh_script_paths()
importlib.invalidate_caches()
addon_utils.enable('tn_star_viewer', default_set=True, persistent=True)
import tn_star_viewer as ui
for scene, preset in zip(SCENES, ['100115','100117']):
    kind = ui.kind_of(scene)
    values = [int(bpy.data.objects['星格数值 | '+kind][label]) for label in ui.LABELS[kind]]
    match = next((p for p in ui.parameters()['presets'] if p['kind']==kind and p['values']==values),None)
    if match:
        scene.tnstar_preset = str(match['preview_id'])
    else:
        ui.apply_values(scene)

# Save an uncluttered Material Preview and open the sidebar in every project view.
window = next(iter(bpy.context.window_manager.windows))
window.scene = SCENES[0]
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            ui.prepare_view(area.spaces.active)
            area.spaces.active.region_3d.view_perspective = 'CAMERA'
            area.spaces.active.region_3d.view_camera_zoom = 0
            if hasattr(area.spaces.active, 'show_region_tool_header'):
                area.spaces.active.show_region_tool_header = False
            region = next((r for r in area.regions if r.type=='UI'),None)
            if region:
                try: region.active_panel_category = '谪星'
                except (AttributeError,TypeError): pass
with bpy.context.temp_override(window=window):
    bpy.ops.wm.save_userpref()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'谪星街区漫游.blend'), compress=True)
report = {'scene_objects': {s.name: len(s.objects) for s in SCENES}, 'district_objects':len(district.objects), 'district_meshes':len(mesh_cache), 'addon':str(addon_dir/'tn_star_viewer.py'), 'panel':hasattr(bpy.types,'TNSTAR_PT_controls'), 'autoexec_unchanged':not bpy.context.preferences.filepaths.use_scripts_auto_execute, 'views':{screen.name:[a.spaces.active.shading.type for a in screen.areas if a.type=='VIEW_3D'] for screen in bpy.data.screens}, 'extent_m':140}
(OUT/'district-build-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False))
