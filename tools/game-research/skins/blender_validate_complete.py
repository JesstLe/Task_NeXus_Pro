"""One grouped source-boundary, geometry, frame-motion and packaging-readiness audit."""
import bpy,json,hashlib,numpy as np,time
from pathlib import Path
from bpy_extras.object_utils import world_to_camera_view
import tn_star_viewer as ui
import tn_star_runtime as fx
import tn_extra_runtime as ex
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender';window=next(iter(bpy.context.window_manager.windows));before=window.scene;report={'checks':[],'hair':[],'carriers':[],'fx':[],'poses':[],'motion':[],'feet':{},'rules':{}};errors=[]
with bpy.context.temp_override(window=window):
    if window.screen.is_animation_playing:bpy.ops.screen.animation_cancel(restore_frame=False)
snapshot={k:[int(bpy.data.objects['星格数值 | '+k][l]) for l in ui.LABELS[k]] for k in ui.SCENES};poses={k:bpy.data.scenes[n].tnstar_carrier_pose for k,n in ui.SCENES.items()}
def check(condition,message):
    report['checks'].append({'check':message,'passed':bool(condition)})
    if not condition:errors.append(message)
def setvalues(kind,values):
    scene=bpy.data.scenes[ui.SCENES[kind]];window.scene=scene
    for l,v in zip(ui.LABELS[kind],values):bpy.data.objects['星格数值 | '+kind][l]=v
    ui.apply_values(scene);return scene
def meshhash(ob):
    data=np.empty(len(ob.data.vertices)*3,dtype=np.float32);ob.data.vertices.foreach_get('co',data);return hashlib.sha256(data.tobytes()).hexdigest()
payload=fx.data();hero=bpy.data.scenes[ui.SCENES['hero']];hairvals=[0,125,250,375,500,575,650,725,800,837,875,912,950,963,975,987]
for index,value in enumerate(hairvals):
    setvalues('hero',[500,value,500,1]);target=bpy.data.meshes[payload['hair_targets'][0]['mesh']].color_attributes['StarHairColor'];color=np.empty(len(target.data)*4,dtype=np.float32);target.data.foreach_get('color',color);face=[list(n.outputs[0].default_value) if n.type=='RGB' else n.outputs[0].default_value for m in bpy.data.materials if m.name.startswith('StarFace | ') for n in m.node_tree.nodes if n.get('tnstar_face_ids')];report['hair'].append({'value':value,'index':hero['tnstar_hair_config'],'hair_hash':hashlib.sha256(color.tobytes()).hexdigest(),'makeup_hash':hashlib.sha256(json.dumps(face).encode()).hexdigest()});check(hero['tnstar_hair_config']==index,'妆发 '+str(value)+' -> '+str(index))
check(len({r['hair_hash'] for r in report['hair']})==16,'16组分区发色均有不同数据');check(len({r['makeup_hash'] for r in report['hair']})==16,'16组妆容均有不同参数')
for value,expected in [(0,0),(150,6),(300,2),(450,4),(600,3),(700,1),(800,7),(900,5),(950,8)]:
    setvalues('hero',[500,500,value,1]);visible={int(o['tnstar_variant']) for o in hero.objects if o.get('tnstar_family')=='carrier' and not o.hide_render};report['carriers'].append({'value':value,'variants':list(visible)});check(visible=={expected},'载机 '+str(value)+' 唯一映射')
for pose in ['DEFAULT','THRUST','INAIR']:
    setvalues('hero',[500,500,950,1]);hero.tnstar_carrier_pose=pose;visible=[o for o in hero.objects if o.get('tnstar_family')=='carrier' and not o.hide_render and o.data.shape_keys];state=[(o.name,[(k.name,k.value) for k in o.data.shape_keys.key_blocks]) for o in visible];report['poses'].append({'pose':pose,'state_hash':hashlib.sha256(json.dumps(state).encode()).hexdigest()})
check(len({r['state_hash'] for r in report['poses']})==3,'载机三姿态具有不同形态键状态')
for kind,base in [('hero',[975,975,975]),('weapon',[9999,999])]:
    counts=[]
    for flag in [0,1]:
        scene=setvalues(kind,base+[flag]);scene.frame_set(31);visible=[o.name for o in scene.objects if o.get('tnstar_family') and not o.hide_render];active=sum(o.get('active_particles',0) for o in scene.objects if o.get('tnstar_particle') and not o.hide_render);counts.append(set(visible));report['fx'].append({'kind':kind,'flag':flag,'visible_objects':len(visible),'active_particles':active})
    check(counts[0]!=counts[1],kind+' 开关0/1改变实际特效对象')
for kind,mode in [('hero',None),('weapon',None),('yunqing','LOOP'),('chain','MOTION')]:
    scene=bpy.data.scenes[ui.SCENES[kind] if kind in ui.SCENES else ex.SCENES[kind]];window.scene=scene
    if mode:scene.tnextra_mode=mode
    hashes=[];start=time.perf_counter()
    for frame in [1,16,31,46,61]:
        scene.frame_set(frame);obs=[o for o in scene.objects if not o.hide_render and (o.get('tnstar_particle') or o.get('tnextra_part')=='wp_chainsword_bingjian_01')];hashes.append(hashlib.sha256(''.join(meshhash(o) for o in obs).encode()).hexdigest())
    report['motion'].append({'kind':kind,'sample_frames':[1,16,31,46,61],'unique_geometry_states':len(set(hashes)),'seconds':round(time.perf_counter()-start,3)});check(len(set(hashes))>1,kind+' 实际帧间几何运动')
chain=bpy.data.scenes[ex.SCENES['chain']];chain.tnextra_mode='STATIC';chain.tnextra_blend=0;h0=meshhash(bpy.data.objects['ExtraSkin | wp_chainsword_bingjian_01']);chain.tnextra_blend=1;h1=meshhash(bpy.data.objects['ExtraSkin | wp_chainsword_bingjian_01']);check(h0!=h1,'链剑源顶点位移贴图0/1改变几何')
for kind,values in snapshot.items():
    scene=setvalues(kind,values);scene.tnstar_carrier_pose=poses[kind]
for kind,name in ex.SCENES.items():bpy.data.scenes[name].tnextra_mode='STATE1' if kind=='yunqing' else 'STATIC'
for kind,name in {**ui.SCENES,**ex.SCENES}.items():
    scene=bpy.data.scenes[name];window.scene=scene;window.view_layer.update()
    objects=[o for o in scene.objects if o.type=='MESH' and not o.hide_render and (o.name.startswith(('hero | ','hair | ')) if kind=='hero' else o.name.startswith('weapon | ') if kind=='weapon' else bool(o.get('tnextra_part')) and not o['tnextra_part'].startswith('fx_'))]
    points=[o.matrix_world@v.co for o in objects for v in o.data.vertices];low=min(p.z for p in points);report['feet'][kind]=low;check(low>=.009 and low<=.016,kind+' 最低实体顶点高于路面且间隙小于1.6cm')
    for n in scene.node_tree.nodes:
        if n.type=='R_LAYERS':check(n.scene==scene or n.scene is None,kind+' 渲染图层指向本场景')
for kind in ['hero','hair','weapon']:
    rules=set()
    for mat in bpy.data.materials:
        if not mat.use_nodes:continue
        for node in mat.node_tree.nodes:
            if node.get('tnstar_rule_kind')==kind and node.outputs[0].is_linked:rules.add((int(node['tnstar_rule_group']),int(node['tnstar_rule_index'])))
    report['rules'][kind]={'explicit_connected_bindings':len(rules)}
check(sum(1 for o in bpy.data.collections['TN | 樱花庭院'].objects if o.name.startswith('庭院 | 连续石路'))==1,'石路为单一连续表面')
check(all(i.packed_file or i.source in ['GENERATED','VIEWER'] or i.users==0 for i in bpy.data.images),'所有使用中的外部图片已打包')
check(any(f.__module__=='tn_star_runtime' for f in bpy.app.handlers.frame_change_pre),'播放更新位于依赖图求值之前')
check(not any(f.__module__=='tn_star_runtime' for f in bpy.app.handlers.frame_change_post),'无重复的求值后粒子回调')
window.scene=before;report['errors']=errors;(OUT/'complete-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps({'checks':len(report['checks']),'errors':errors,'motion':report['motion'],'feet':report['feet'],'rules':report['rules']},ensure_ascii=False))
assert not errors,errors
