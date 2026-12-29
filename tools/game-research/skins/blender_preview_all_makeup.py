"""Fast Eevee closeups, neutral lighting, no aura: compare actual 16 source presets."""
import bpy,sys,json,time,hashlib
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';OUT=BASE/'top-star-analysis/presets-16/近景';OUT.mkdir(exist_ok=True);sys.path.insert(0,str(BASE/'verify-addon'))
import tn_star_viewer as ui
ui.register();bpy.ops.wm.open_mainfile(filepath=str(BASE/'交付/永劫皮肤预览合集.blend'),load_ui=False)
scene=bpy.data.scenes[ui.SCENES['hero']];window=next(iter(bpy.context.window_manager.windows));window.scene=scene;scene.tn_auto_rotate=False;scene.tn_rotate_angle=0
for collection in list(scene.collection.children):
    if collection.name.startswith(('TN | 樱花庭院','TN | 庭院自然细节')):scene.collection.children.unlink(collection)
for ob in scene.objects:
    if ob.type=='LIGHT':ob.hide_render=True
def exclude(layer):
    if layer.name=='TN | 动态星格 | hero':layer.exclude=True
    for child in layer.children:exclude(child)
for layer in scene.view_layers:exclude(layer.layer_collection)
world=bpy.data.worlds.new('Makeup comparison studio');world.use_nodes=True;world.node_tree.nodes['Background'].inputs['Color'].default_value=(.22,.24,.27,1);world.node_tree.nodes['Background'].inputs['Strength'].default_value=.45;scene.world=world
faces=[o for o in scene.objects if o.type=='MESH' and o.name.startswith('StarFace | face')]
assert len(faces)==1,[o.name for o in faces];face=faces[0];positions=[face.matrix_world@v.co for v in face.data.vertices];center=Vector(tuple((min(v[i] for v in positions)+max(v[i] for v in positions))*.5 for i in range(3)));target=center+Vector((0,.025,.045))
camera=scene.camera;camera.data.type='ORTHO';camera.data.ortho_scale=.57;camera.data.dof.use_dof=False;camera.location=target+Vector((0,-1.8,.01));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler();camera.data.clip_start=.01
def area(name,offset,power,size):
    data=bpy.data.lights.new(name,'AREA');data.energy=power;data.shape='DISK';data.size=size;obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=center+Vector(offset);obj.rotation_euler=(center-obj.location).to_track_quat('-Z','Y').to_euler()
area('Makeup key',(-.65,-.9,.75),38,1.2);area('Makeup fill',(.7,-.75,.2),23,1.1);area('Makeup rim',(.25,.5,.6),25,.8)
scene.render.engine='BLENDER_EEVEE_NEXT'
if hasattr(scene,'eevee') and hasattr(scene.eevee,'taa_render_samples'):scene.eevee.taa_render_samples=32
scene.render.resolution_x=640;scene.render.resolution_y=800;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB';scene.render.use_compositing=False;scene.render.use_sequencer=False;scene.render.use_stamp_filename=False;scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast';scene.view_settings.exposure=0
values=[100,200,300,400,550,600,700,750,800,850,900,925,950,963,975,999];report={'engine':'EEVEE','aura':False,'same_camera_and_lighting':True,'face_center':list(center),'camera_scale':camera.data.ortho_scale,'presets':[]}
for index,value in enumerate(values):
    ctrl=bpy.data.objects['星格数值 | hero']
    for label,v in zip(ui.LABELS['hero'],[975,value,975,0]):ctrl[label]=v
    ui.apply_values(scene);scene.frame_set(1);assert scene['tnstar_hair_config']==index
    name=f'{index+1:02d}-二孔{value:03d}.png';scene.render.filepath=str(OUT/name);start=time.perf_counter();bpy.ops.render.render(write_still=True,scene=scene.name);report['presets'].append({'index':index+1,'value':value,'file':name,'seconds':round(time.perf_counter()-start,2)});(OUT/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print('MAKEUP_PREVIEW',index+1,value,flush=True)
    if '--first' in sys.argv:break
print('MAKEUP_PREVIEWS_READY',flush=True)
