"""Fresh Blender process: sanitize a share copy and verify packaged-addon recovery."""
import bpy,sys,json,hashlib,base64,zlib,textwrap,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';DEST=BASE/'交付';sys.path.insert(0,str(BASE/'verify-addon'))
import tn_star_viewer as ui
assert ui.__package__=='tn_star_viewer',ui.__file__
ui.register();bpy.ops.wm.open_mainfile(filepath=str(BASE/'谪星动态参数预览.blend'),load_ui=False)
keep={'StarRules.json.zlib.b64','StarFeatures.json.zlib.b64','ExtraSkins.json.zlib.b64'}
for text in list(bpy.data.texts):
    if text.name not in keep:bpy.data.texts.remove(text)
    else:text.use_fake_user=True
rules=bpy.data.texts['StarRules.json.zlib.b64'];payload=json.loads(zlib.decompress(base64.b64decode(rules.as_string())));payload={k:payload[k] for k in ['rules','presets']};rules.clear();rules.write('\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode())).decode(),100)))
host_path=re.compile(r'[A-Za-z]:[\\/]|[\\/]Users[\\/]')
def portable(value):
    if isinstance(value,dict):return {k:portable(v) for k,v in value.items()}
    if isinstance(value,list):return [portable(v) for v in value]
    if isinstance(value,str) and host_path.search(value):return 'packed://'+value.replace('\\','/').split('/')[-1]
    return value
for name in keep:
    block=bpy.data.texts[name];payload=portable(json.loads(zlib.decompress(base64.b64decode(block.as_string()))));block.clear();block.write('\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode())).decode(),100)))
guide=bpy.data.texts.new('使用说明');guide.use_fake_user=True;guide.write((DEST/'使用说明.txt').read_text('utf-8-sig'))
for i,image in enumerate(bpy.data.images):
    if image.packed_file:image.filepath='//textures/packed-'+str(i)+'.'+(Path(image.filepath).suffix.lstrip('.') or 'png')
for obj in list(bpy.data.objects)+list(bpy.data.materials)+list(bpy.data.scenes):
    for key in list(obj.keys()):
        value=obj[key]
        if isinstance(value,str) and re.search(r'[A-Za-z]:[\\/]|[\\/]Users[\\/]',value):del obj[key]
for scene in bpy.data.scenes:
    scene.render.filepath='//renders/'+scene.name+'.png'
    scene.render.use_stamp_filename=False
    if scene.name in list(ui.SCENES.values())+list(ui.extra.SCENES.values()):scene.tn_auto_rotate=False;scene.tn_rotate_angle=0
    if scene.name==ui.SCENES['hero']:scene.tnstar_carrier_pose='DEFAULT'
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':area.spaces.active.region_3d.view_camera_zoom=-16
# Source-backed JSON is explicitly kept, while old unused preview materials and
# scenery left by iterations may be pruned in this share copy only.
bpy.data.orphans_purge(do_local_ids=True,do_linked_ids=False,do_recursive=True)
target=DEST/'永劫皮肤预览合集.blend';bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True)
bpy.ops.wm.open_mainfile(filepath=str(target),load_ui=False)
report={'addon_package':ui.__package__,'version':list(ui.bl_info['version']),'scenes':list(ui.SCENES.values())+list(ui.extra.SCENES.values()),'checks':[]}
def check(condition,name):
    report['checks'].append({'check':name,'passed':bool(condition)});assert condition,name
check(all(n in bpy.data.scenes for n in report['scenes']),'four scenes restored')
check(all(bpy.data.texts.get(n) for n in keep),'all runtime JSON blocks restored')
check(not any(host_path.search(zlib.decompress(base64.b64decode(bpy.data.texts[n].as_string())).decode()) for n in keep),'no host paths in packed runtime JSON')
check(all(i.packed_file or i.source in ['GENERATED','VIEWER'] or i.users==0 for i in bpy.data.images),'all used images embedded')
check(not any(re.search(r'[A-Za-z]:[\\/]|[\\/]Users[\\/]',i.filepath) for i in bpy.data.images if i.users),'no host paths in used images')
check(hasattr(bpy.types.Scene,'tnstar_value1') and hasattr(bpy.types.Scene,'tnextra_mode'),'star and extra controls registered')
check(all(hasattr(bpy.types.Scene,p) for p in ['tn_auto_rotate','tn_rotate_angle','tn_rotate_speed']) and bpy.app.timers.is_registered(ui.rotation_tick),'rotation controls and timer survive reopen')
hero=bpy.data.scenes[ui.SCENES['hero']];original=hero.tnstar_value1;hero.tnstar_value1=0;a=hero['tnstar_hair_config'];hero.tnstar_value1=975;b=hero['tnstar_hair_config'];check((a,b)==(0,14),'numeric makeup recovery after reopen');hero.tnstar_value1=original
for kind,name in ui.extra.SCENES.items():
    scene=bpy.data.scenes[name];scene.tnextra_mode='LOOP' if kind=='yunqing' else 'MOTION';scene.frame_set(16);scene.frame_set(46);check(any(o.get('active_particles',0)>0 for o in scene.objects if not o.hide_render),kind+' particles update after reopen')
report['packed_images']=sum(bool(i.packed_file) for i in bpy.data.images if i.users);report['bytes']=target.stat().st_size;report['passed']=True
(BASE/'delivery-cold-start.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps(report,ensure_ascii=False))
