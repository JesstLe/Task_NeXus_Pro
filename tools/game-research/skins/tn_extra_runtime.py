"""Runtime for current-source Yunqing forms and chain-sword presentation/FX."""
import bpy,json,base64,zlib,math
import numpy as np
from mathutils import Matrix,Quaternion,Vector
if __package__:from . import runtime as fx
else:import tn_star_runtime as fx
SCENES={'yunqing':'云庆_神品预览','chain':'链剑_神品预览'}
ITEMS={
 'yunqing':[('STATE1','形态一',''),('SWITCH12','一 → 二',''),('STATE2','形态二',''),('SWITCH21','二 → 一',''),('LOOP','连续切换','')],
 'chain':[('STATIC','冰刃',''),('WATER','水生花',''),('SHOW','展示 · 出现',''),('IDLE','展示 · 待机',''),('MOTION','展示 · 循环',''),('BATTLE0','战斗特效 · 片段一',''),('BATTLE1','战斗特效 · 片段二',''),('BATTLE2','战斗特效 · 片段三','')]
}
_CACHE={}
def data():
    block=bpy.data.texts.get('ExtraSkins.json.zlib.b64')
    if block is None:return None
    key=(bpy.data.filepath,block.as_pointer())
    if _CACHE.get('key')!=key:
        _CACHE.clear();_CACHE.update(key=key,payload=json.loads(zlib.decompress(base64.b64decode(block.as_string()))),skin={},last={})
    return _CACHE['payload']
def items(scene,context):return ITEMS.get(scene.get('tnextra_kind','yunqing'),ITEMS['yunqing'])
def mode(scene):return getattr(scene,'tnextra_mode','STATE1' if scene.get('tnextra_kind')=='yunqing' else 'STATIC')
def plan(scene,time):
    selected=mode(scene);kind=scene.get('tnextra_kind')
    if kind=='yunqing':
        states=[('STATE1',4.),('SWITCH12',1.3),('STATE2',4.),('SWITCH21',1.4)];duration=sum(v for k,v in states) if selected=='LOOP' else dict(states)[selected];local=time%duration
        if selected=='LOOP':
            for label,length in states:
                if local<=length:selected=label;break
                local-=length
        suffix={'STATE1':'state1','SWITCH12':'state1_to_state2','STATE2':'state2','SWITCH21':'state2_to_state1'}[selected]
        phase=0. if selected=='STATE1' else 1. if selected=='STATE2' else min(1,local/1.3) if selected=='SWITCH12' else 1-min(1,local/1.4)
        return 'fx_ch_m_taotie_lv_ss0_'+suffix,local,phase,duration
    return {'SHOW':'male_chainsword_presentation_show_bingjian','IDLE':'male_chainsword_presentation_idle_bingjian','MOTION':'male_chainsword_presentation_loop_bingjian','WATER':'fx_wp_chainsword_bingjian_water_idle'}.get(selected),time,0.,{'SHOW':1.,'IDLE':2.,'MOTION':4.,'WATER':4.}.get(selected,4.)
def matrices(payload,name,clipname,time):
    graph=payload['graphs'][name];local={};active=dict(graph['active']);overrides={}
    clip=next((c for c in payload['clips'].get(name,[]) if c['identity']['name']==clipname),None)
    if clip:
        stop=max(0,clip['stop']-clip['start']);ct=min(stop,time if stop==0 else time%max(stop,.0001));fi=min(len(clip['times'])-1,round(ct*clip['sample_rate']))
        for track in clip['tracks']:
            for target in track['targets']:
                tid=target['transform_id'];value=track['values'][fi];typ=track['binding']['typeID'];attr=track['binding']['attribute']
                if typ==1:active[tid]=value[0]>=.5
                elif typ==4:overrides.setdefault(tid,{})[attr]=value
    for tid,tr in graph['transforms'].items():
        override=overrides.get(tid,{});pos=override.get(1,[tr['m_LocalPosition'][k] for k in 'xyz']);rot=override.get(2,[tr['m_LocalRotation'][k] for k in 'xyzw']);scale=override.get(3,[tr['m_LocalScale'][k] for k in 'xyz']);local[tid]=np.array(Matrix.LocRotScale(Vector(pos),Quaternion((rot[3],rot[0],rot[1],rot[2])),Vector(scale)))
    world={};enabled={}
    def one(tid):
        if tid in world:return world[tid]
        parent=str(graph['transforms'][tid]['m_Father']['m_PathID']);world[tid]=(one(parent) if parent in local else np.eye(4))@local[tid];enabled[tid]=active.get(tid,True) and enabled.get(parent,True);return world[tid]
    for tid in local:one(tid)
    return world,enabled
def visibility(ob,show):
    hidden=not show
    if ob.hide_render!=hidden:ob.hide_render=hidden
    if ob.hide_viewport!=hidden:ob.hide_viewport=hidden
def update(scene):
    payload=data()
    if not payload:return
    fx.data();kind=scene['tnextra_kind'];selected=mode(scene);time=(scene.frame_current-1)/scene.render.fps;clipname,local,phase,duration=plan(scene,time);offset=np.array(payload['offsets'][kind]);axes=fx._camera_axes(scene);worlds={};actives={}
    for name in payload['graphs']:
        if (kind=='yunqing') != ('taotie' in name):continue
        worlds[name],actives[name]=matrices(payload,name,clipname,local)
    renderer_states={}
    if kind=='yunqing':
        control=payload['yunqing_controller']
        for conf in control['m_RendererAssistantConfigs']:
            for ptr in conf['rendererAssistants']:
                name=control['renderer_names'][str(ptr['m_PathID'])];renderer_states[name]=conf['disableType']
    battle_names=sorted(n for n in payload['graphs'] if n.startswith('fx_battle'))
    for row in payload['models']:
        if row['kind']!=kind:continue
        ob=bpy.data.objects.get(row['object'])
        if not ob:continue
        family=row['family'];name=row['part'];show=True
        if kind=='yunqing':
            if family=='hood':show=getattr(scene,'tnextra_hood',True)
            typ=renderer_states.get(name,0)
            if typ==2:show&=phase<.99 if name!='fx_body03' else phase>.01
            elif typ==1:show&=phase>.01
            if name.startswith('fx_'):show&=getattr(scene,'tnextra_fx',True)
        else:
            show=not selected.startswith('BATTLE')
            if family=='water' or 'water' in name:show&=selected=='WATER'
            if 'ice' in name:show&=selected!='WATER'
            if name.startswith('fx_'):show&=getattr(scene,'tnextra_fx',True)
        visibility(ob,show)
        if show and row.get('skin'):
            skin=row['skin'];progress=float(getattr(scene,'tnextra_blend',1. if selected=='WATER' else 0.));key=(selected,scene.frame_current if clipname else 0,progress)
            if _CACHE['last'].get(ob.name)!=key:
                if ob.name not in _CACHE['skin']:_CACHE['skin'][ob.name]={k:np.array(skin[k]) for k in ['bind','weights','indices','source_vertices']}
                s=_CACHE['skin'][ob.name];vertices=s['source_vertices']
                if row.get('morph_delta'):
                    if 'delta' not in s:s['delta']=np.c_[np.array(row['morph_delta']),np.zeros(len(vertices))]
                    vertices=vertices+s['delta']*progress
                palette=np.array([worlds[row['prefab']][b] for b in skin['bones']])@s['bind'];posed=np.einsum('vwij,vj,vw->vi',palette[s['indices']],vertices,s['weights']);convert=np.array(payload['graphs'][row['prefab']]['convert']);coords=(posed@convert.T)[:,:3]+offset;ob.data.vertices.foreach_set('co',coords.ravel());ob.data.update();_CACHE['last'][ob.name]=key
    for row in payload['emitters']:
        if row['kind']!=kind:continue
        ob=bpy.data.objects.get(row['object'])
        if not ob:continue
        family=row['family'];show=getattr(scene,'tnextra_fx',True)
        if kind=='chain':
            if selected.startswith('BATTLE'):show&=family=='battle' and row['prefab']==battle_names[int(selected[-1])]
            else:show&=family in (['water','chain_fx'] if selected=='WATER' else ['ice','chain_fx'])
        show&=actives[row['prefab']][row['transform']]
        visibility(ob,show)
        if show:
            matrix=np.array(payload['graphs'][row['prefab']]['convert'])@worlds[row['prefab']][row['transform']];matrix[:3,3]+=offset;row['matrices']['DEFAULT']=matrix.tolist();fx.update_emitter(scene,row,local,axes,[])
    for material in bpy.data.materials:
        if material.use_nodes and material.name.startswith('ExtraSkin | '):
            for node in material.node_tree.nodes:
                scroll=node.get('tnstar_uv_scroll')
                if scroll:
                    u,v,bu,bv=scroll;node.inputs[1].default_value=(bu+u*time,bv+v*time,0)
def apply(scene,context=None):
    if scene.name not in SCENES.values():return
    _,_,_,duration=plan(scene,0);scene.frame_end=max(2,round(duration*scene.render.fps));scene.frame_set(1);update(scene)
    battle=mode(scene).startswith('BATTLE');cam=scene.camera
    from mathutils import Vector
    center=Vector((0,0,1.1 if scene['tnextra_kind']=='yunqing' else .82))
    if battle:cam.location=(4,-7,4);center=Vector((0,0,1.3));cam.data.lens=37
    else:cam.location=center+Vector((2.5,-6.8,.5));cam.data.lens=74 if scene['tnextra_kind']=='yunqing' else 82
    cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
    import tn_star_viewer as ui
    if hasattr(ui,'apply_rotation'):ui.apply_rotation(scene,reset_base=True)
def set_mode(scene,context=None):
    if scene.get('tnextra_kind')=='chain':scene['tnextra_blend']=1. if mode(scene)=='WATER' else 0.
    apply(scene,context)
