"""Compare red palettes, or all first-slot palettes, in a temporary Blender scene."""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'artifacts/game-research/test-stars-20261103/blender'
ALL_COLORS = '--all-colors' in sys.argv
if ALL_COLORS:
    catalog = json.loads((BASE / 'top-star-analysis/first-slot-colors/catalog.json').read_text('utf8'))
    candidates = [(r['example'], Path(r['preview_file']).name) for r in catalog['intervals']]
    OUT = BASE / 'top-star-analysis/first-slot-colors/previews'
else:
    candidates = [(v, f'{v}.png') for v in [800, 875]]
    OUT = BASE / 'top-star-analysis/red-band-comparison'
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(BASE / 'verify-addon'))
import tn_star_viewer as ui

ui.register()
bpy.ops.wm.open_mainfile(filepath=str(BASE / '交付/永劫皮肤预览合集.blend'), load_ui=False)
scene = bpy.data.scenes[ui.SCENES['hero']]
next(iter(bpy.context.window_manager.windows)).scene = scene
scene.tn_auto_rotate = False
scene.tn_rotate_angle = 0
for collection in list(scene.collection.children):
    if collection.name.startswith(('TN | 樱花庭院', 'TN | 庭院自然细节')):
        scene.collection.children.unlink(collection)
for obj in scene.objects:
    if obj.type == 'LIGHT':
        obj.hide_render = True

def exclude_effects(layer):
    if layer.name == 'TN | 动态星格 | hero':
        layer.exclude = True
    for child in layer.children:
        exclude_effects(child)

for layer in scene.view_layers:
    exclude_effects(layer.layer_collection)
world = bpy.data.worlds.new('Red palette neutral studio')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (.22, .24, .27, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = .45
scene.world = world
center = Vector((.38, 0, 1.02))
camera = scene.camera
camera.data.type = 'ORTHO'
camera.data.ortho_scale = 2.32
camera.data.dof.use_dof = False
camera.data.clip_start = .01
camera.location = center + Vector((0, -4, .02))
camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()

def area(name, offset, power, size):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = power
    data.shape = 'DISK'
    data.size = size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = center + Vector(offset)
    obj.rotation_euler = (center - obj.location).to_track_quat('-Z', 'Y').to_euler()

area('Red comparison key', (-1.2, -2, 1.5), 280, 2.5)
area('Red comparison fill', (1.3, -1.7, .5), 160, 2)
area('Red comparison rim', (.5, 1.2, 1), 150, 1.8)
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.eevee.taa_render_samples = 32
scene.render.resolution_x = 600
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.use_compositing = False
scene.render.use_sequencer = False
scene.render.use_stamp = False
scene.render.use_stamp_filename = False
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0
report = {'engine': 'EEVEE', 'same_camera_and_lighting': True, 'effects_hidden': True, 'presets': []}
for value, filename in candidates:
    values = [value, 975, 975, 0]
    controller = bpy.data.objects['星格数值 | hero']
    for label, number in zip(ui.LABELS['hero'], values):
        controller[label] = number
    ui.apply_values(scene)
    scene.frame_set(1)
    scene.render.filepath = str(OUT / filename)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    report['presets'].append({'values': values, 'file': filename})
(OUT / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
print('RED_PALETTE_COMPARISON_READY', flush=True)
