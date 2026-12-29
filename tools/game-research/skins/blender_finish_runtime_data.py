import bpy,json,zlib,base64,textwrap,math,numpy as np
from pathlib import Path
import tn_star_runtime as fx
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';window=next(iter(bpy.context.window_manager.windows))
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
def unpack(name):return json.loads(zlib.decompress(base64.b64decode(bpy.data.texts[name].as_string())))
def pack(name,value):
    text=bpy.data.texts[name];text.clear();text.write('\n'.join(textwrap.wrap(base64.b64encode(zlib.compress(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode())).decode(),100)))
extra=unpack('ExtraSkins.json.zlib.b64');morph=json.loads((OUT/'source/extra-skins/chain-morph.json').read_text('utf8'))
for row in extra['models']:
    if row['part']=='wp_chainsword_bingjian_01':row['morph_delta']=morph['delta_local']
pack('ExtraSkins.json.zlib.b64',extra)
payload=unpack('StarFeatures.json.zlib.b64');original=json.loads((OUT/'source/features/compiled-features.json').read_text('utf8'));fixed=0
for row,source in zip(payload['emitters'],original['emitters']):
    assert row['seed']==source['seed'];ps=row['particle'];em=ps['EmissionModule'];rate=row['rate'];duration=ps['lengthInSec'];births=[(i+.01)/rate for i in range(math.ceil(duration*rate))] if rate else []
    for burst in em.get('m_Bursts',[]):
        if not em['enabled']:continue
        for cycle in range(max(1,burst.get('cycleCount',1))):births.extend([burst['time']+cycle*burst.get('repeatInterval',0)]*int(round(fx.mm(burst.get('countCurve',burst.get('count')),0,.5))))
    births=sorted(t for t in births if t<=duration)
    if births==row['birth_times']:continue
    row['birth_times']=births;n=min(int(ps['InitialModule']['maxNumParticles']),max(1,math.ceil(row['max_lifetime']*rate)+len(births)+2));row['capacity']=n;ob=bpy.data.objects[row['object']];old=ob.data;me=bpy.data.meshes.new(ob.name+' corrected');nv=len(row['base_vertices']);faces=[tuple(c[0]+i*nv for c in face) for i in range(n) for face in source['faces']];me.from_pydata(np.zeros((n*nv,3)).tolist(),[],faces);me.update()
    for mat in old.materials:me.materials.append(mat)
    layer=me.uv_layers.new(name='SourceUV');layer.data.foreach_set('uv',np.tile(np.array(row['base_uvs']),[n,1]).ravel());me.color_attributes.new(name='FXColor',type='FLOAT_COLOR',domain='POINT');ob.data=me;fixed+=1
pack('StarFeatures.json.zlib.b64',payload);fx._CACHE.clear()
for scene in bpy.data.scenes:
    if 'tnstar_kind' in scene or scene.get('tnextra_kind') or scene.name in ['妖刀姬_星格预览','阔刀_星格预览']:
        scene.sync_mode='FRAME_DROP';scene.render.use_lock_interface=True
for ob in bpy.data.objects:
    if ob.get('tnstar_particle') or ob.name.startswith(('StarFeature | fx_','hair | fx_','weapon | fx_','ExtraSkin | fx_')):
        ob.visible_shadow=False
        for mat in ob.data.materials:
            if hasattr(mat,'surface_render_method'):mat.surface_render_method='BLENDED'
with bpy.context.temp_override(window=window):bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
print(json.dumps({'burst_emitters_corrected':fixed,'crystal_morph_vertices':len(morph['delta_local']),'fixed_topology_frame_pre':True,'fx_shadow_casting':False}))
