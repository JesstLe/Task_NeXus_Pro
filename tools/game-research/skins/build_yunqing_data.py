"""Build anonymous hood/ghost data and parameter-based particle playback."""
import collections
import json
import math
import random
from pathlib import Path
import numpy as np
from PIL import Image
import skin_probe as sp
import export_assets as ea
from build_preview import read_obj
from skin_motion import mat
from bake_battle import color,rotation
from animation_research_emission import mm
from yunqing_scene import source_trees,hierarchy
from yunqing_preview_assets import HOOD,CORE,FX

ROOT=sp.BASE
BASE=sp.OUT/'yunqing'
AS=BASE/'preview-assets'
DEST=ROOT/'sites/chain-sword-viewer/dist/yunqing'
MIRROR=np.diag([-1.,1,1,1])


def transform(t):
    return mat({'local_position':t['m_LocalPosition'],'local_rotation':t['m_LocalRotation'],'local_scale':t['m_LocalScale']})


def main():
    DEST.mkdir(parents=True,exist_ok=True);(DEST/'textures').mkdir(exist_ok=True)
    rows=json.loads((AS/'manifest.json').read_text('utf-8'))
    rmap={r['key']:r for r in rows}
    trees={r['key']:json.loads((AS/r['exports']['json']).read_text('utf-8')) for r in rows if r['type'] in ['Material','Transform','GameObject','SkinnedMeshRenderer']}
    fxrows,fxmap,fxtrees=source_trees();tr,gos,gt,paths=hierarchy(fxmap,fxtrees)
    for r in fxrows:
        if r['type']=='Mesh' and 'obj' in r['exports']:
            rmap.setdefault(FX+'#'+r['path_id'],{**r,'key':FX+'#'+r['path_id'],'_base':BASE})
    texture_map={};textures={}
    for r in rows:
        if 'png' not in r['exports']:continue
        key='t'+str(len(texture_map));texture_map[r['key']]=key
        target=DEST/'textures'/(key+'.png')
        with Image.open(AS/r['exports']['png']) as image:
            image.convert('RGBA').save(target,optimize=True)
        textures[key]='./yunqing/textures/'+target.name
    material_map={};materials={};ignored_textures=[]
    for r in rows:
        if r['type']!='Material':continue
        t=trees[r['key']];props=t['m_SavedProperties'];key='a'+str(len(material_map));material_map[r['key']]=key
        tx={}
        for role,ref in r['texture_bindings'].items():
            if ref in texture_map:tx[role]={'key':texture_map[ref]}
            else:ignored_textures.append({'material':r['key'],'role':role,'resource':ref})
        materials[key]={'floats':dict(props['m_Floats']),'colors':{name:[v[k] for k in 'rgba'] for name,v in props['m_Colors']},'textures':tx,'shader_keywords':t.get('m_ShaderKeywords','')}
    meshes={};mesh_map={}
    def add_mesh(ref):
        if ref not in mesh_map:
            r=rmap[ref];parsed=read_obj(r.get('_base',AS)/r['exports']['obj']);key='m'+str(len(mesh_map));mesh_map[ref]=key
            meshes[key]={**parsed,'key':key,'texture':False}
        return mesh_map[ref]
    def graph(bundle):
        tt={r['path_id']:trees[r['key']] for r in rows if r['bundle']==bundle and r['type']=='Transform'}
        gg={r['path_id']:trees[r['key']] for r in rows if r['bundle']==bundle and r['type']=='GameObject'}
        memo={};pp={}
        def w(k):
            if k in memo:return memo[k]
            t=tt[k];parent=str(t['m_Father']['m_PathID']);memo[k]=(w(parent) if parent in tt else np.eye(4))@transform(t)
            pp[k]=(pp[parent]+'/' if parent in tt else '')+gg[str(t['m_GameObject']['m_PathID'])]['m_Name'];return memo[k]
        for k in tt:w(k)
        return tt,gg,memo,pp
    hood_tr,hood_go,hood_world,hood_paths=graph(HOOD)
    hood_go_to_tr={str(t['m_GameObject']['m_PathID']):k for k,t in hood_tr.items()}
    hood=[]
    for r in rows:
        if r['bundle']!=HOOD or r['type']!='SkinnedMeshRenderer':continue
        t=trees[r['key']]
        if not t['m_Materials']:continue
        ref=HOOD+'#'+str(t['m_Mesh']['m_PathID']);mesh=rmap[ref]
        if '_L' in mesh['name']:continue
        hood.append({'mesh':add_mesh(ref),'material':material_map[HOOD+'#'+str(t['m_Materials'][0]['m_PathID'])],
                     'matrix':(MIRROR@hood_world[hood_go_to_tr[str(t['m_GameObject']['m_PathID'])]]@MIRROR).T.flatten().tolist()})
    ghost={'mesh':add_mesh(FX+'#8856754765158226404'),'material':material_map[FX+'#-7127601580518793969'],
           'matrix':(MIRROR@np.array([[1,0,0,0],[0,0,1,0],[0,-1,0,0],[0,0,0,1.]])@MIRROR).T.flatten().tolist()}
    meshes['quad']={'key':'quad','vertices':[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]],'normals':[[0,0,1]]*4,'uvs':[[0,0],[1,0],[1,1],[0,1]],'faces':[[[0,0,0],[1,1,1],[2,2,2]],[[0,0,0],[2,2,2],[3,3,3]]],'texture':False}
    clips=json.loads((AS/'clips.json').read_text('utf-8'));order=['state1','state1_to_state2','state2','state2_to_state1'];labels=['形态一','一 → 二','形态二','二 → 一']
    output=[];limits=[];systems_audit=[]
    # Source UI prefab retains bind-pose bone positions/rotations. Keep those
    # authored transforms instead of displaying another costume as the body.
    selected=[r for r in fxrows if r['type']=='ParticleSystem' and paths[gt[str(fxtrees[r['path_id']]['m_GameObject']['m_PathID'])]].startswith('fx_ch_m_taotie_lv_ss0_ui/')]
    for ci,(suffix,label) in enumerate(zip(order,labels)):
        clip=next(c for c in clips if c['identity']['name']=='fx_ch_m_taotie_lv_ss0_'+suffix)
        duration=4.0 if clip['stop']==clip['start'] else clip['stop']-clip['start']
        frames=math.ceil(duration*30)+1;world_frames=[];active_frames=[]
        ui_root='fx_ch_m_taotie_lv_ss0_ui/'
        for fi in range(frames):
            ct=min(clip['stop'],fi/30);src_frame=min(len(clip['times'])-1,round(ct*clip['sample_rate']))
            local={k:transform(t) for k,t in tr.items()};active={k:bool(gos[str(t['m_GameObject']['m_PathID'])]['m_IsActive']) for k,t in tr.items()}
            for track in clip['tracks']:
                for target in track['targets']:
                    if not target['full_path'].startswith(ui_root):continue
                    k=target['transform_id'];value=track['values'][src_frame]
                    if track['binding']['typeID']==1:active[k]=value[0]>=.5
                    elif track['resolved_property']=='localPosition':local[k][:3,3]=value
            wm={};am={}
            def world(k):
                if k in wm:return wm[k]
                parent=str(tr[k]['m_Father']['m_PathID']);wm[k]=(world(parent) if parent in tr else np.eye(4))@local[k]
                am[k]=active[k] and (am[parent] if parent in tr else True);return wm[k]
            for k in tr:world(k)
            world_frames.append(wm);active_frames.append(am)
        systems=[];events=[];floats=[];rng=random.Random(3403513)
        for r in selected:
            t=fxtrees[r['path_id']];go=gos[str(t['m_GameObject']['m_PathID'])];tid=gt[str(t['m_GameObject']['m_PathID'])]
            renderer=next(fxtrees[str(c['component']['m_PathID'])] for c in go['m_Component'] if str(c['component']['m_PathID']) in fxmap and fxmap[str(c['component']['m_PathID'])]['type']=='ParticleSystemRenderer')
            mr=renderer['m_Materials'][0];owner=FX if not mr['m_FileID'] else next(r2['bundle'] for r2 in rows if r2['path_id']==str(mr['m_PathID']) and r2['type']=='Material')
            sid=len(systems);mode=renderer['m_RenderMode'];mesh='quad' if mode!=4 else add_mesh(FX+'#'+str(renderer['m_Mesh']['m_PathID']))
            systems.append({'mesh':mesh,'material':material_map[owner+'#'+str(mr['m_PathID'])],'mode':mode,'active':[int(a[tid]) for a in active_frames]})
            for name in ['NoiseModule','TrailModule','SubModule','CustomDataModule','CollisionModule']:
                if t[name]['enabled']:limits.append({'system':r['path_id'],'module':name})
            init=t['InitialModule'];em=t['EmissionModule'];shape=t['ShapeModule'];speed=t['simulationSpeed'];length=t['lengthInSec'];delay=mm(t['startDelay'],0,.5)
            births=[]
            if not em['enabled']:continue
            rate=mm(em['rateOverTime'],0,.5)
            if rate>0:births += [i/rate for i in range(1,math.floor((duration-delay)*speed*rate)+1)]
            loops=math.ceil(duration*speed/length) if t['looping'] else 1
            for loop in range(loops):
                for burst in em['m_Bursts']:
                    for cycle in range(burst['cycleCount']):
                        tm=loop*length+burst['time']+cycle*burst['repeatInterval']
                        if rng.random()<=burst['probability']:births += [tm]*round(mm(burst['countCurve'],tm/max(length,1e-6),rng.random()))
            alive=[]
            for birth in sorted(births):
                bt=delay+birth/speed
                if bt>=duration or (not t['looping'] and birth>length):continue
                if not active_frames[min(frames-1,round(bt*30))][tid]:continue
                alive=[v for v in alive if v>bt]
                if len(alive)>=init['maxNumParticles']:continue
                f=rng.random();life=mm(init['startLifetime'],birth/max(length,1e-6),f)
                if life<=0:continue
                alive.append(bt+life/speed);position=np.zeros(3);direction=np.array([0.,0,1.])
                if shape['enabled']:
                    typ=shape['type'];rad=shape['radius']['value']
                    if typ in [0,1,2,3]:
                        direction=np.array([rng.gauss(0,1) for _ in range(3)]);direction/=np.linalg.norm(direction)
                        if typ in [2,3]:direction[2]=abs(direction[2])
                        position=direction*rad*(rng.random()**(1/3) if typ in [0,2] else 1)
                    elif typ in [5,15,16]:position=np.array([rng.uniform(-.5,.5) for _ in range(3)])
                    elif typ in [4,7,8,9,10,11]:
                        angle=rng.random()*math.tau;rr=rad*math.sqrt(rng.random());position=np.array([math.cos(angle)*rr,math.sin(angle)*rr,0.]);a=math.radians(shape['angle']);direction=np.array([math.cos(angle)*math.sin(a),math.sin(angle)*math.sin(a),math.cos(a)])
                    elif typ in [6,13,14]:
                        sm=shape['m_Mesh'];ref=next(x['key'] for x in rows if x['type']=='Mesh' and x['path_id']==str(sm['m_PathID']));source=read_obj(AS/rmap[ref]['exports']['obj']);v=source['vertices'][rng.randrange(len(source['vertices']))];position=np.array([-v[0],v[1],v[2]])
                    else:limits.append({'system':r['path_id'],'module':'shape '+str(typ)})
                    sr=rotation([math.radians(shape['m_Rotation'][k]) for k in 'xyz']);position=sr@(position*np.array([shape['m_Scale'][k] for k in 'xyz']))+np.array([shape['m_Position'][k] for k in 'xyz']);direction=sr@direction
                velocity=direction*mm(init['startSpeed'],birth/max(length,1e-6),f);size=np.array([mm(init['startSize'],0,f)]*3)
                if init['size3D']:size=np.array([size[0],mm(init['startSizeY'],0,f),mm(init['startSizeZ'],0,f)])
                rot=np.array([mm(init['startRotationX'],0,f),mm(init['startRotationY'],0,f),mm(init['startRotation'],0,f)])
                startc=color(init['startColor'],0,f);offset=len(floats)//25;sample_count=math.ceil(min(life/speed,duration-bt)*30)+1;vp=np.zeros(3);rl=np.zeros(3)
                for frame in range(sample_count):
                    age=min(life,frame/30*speed);u=age/life;scale=size.copy();sz=t['SizeModule'];dt=0 if frame==0 else speed/30
                    if sz['enabled']:scale*=np.array([mm(sz['curve'],u,f),mm(sz['y'],u,f),mm(sz['z'],u,f)]) if sz['separateAxes'] else mm(sz['curve'],u,f)
                    vm=t['VelocityModule']
                    if vm['enabled']:vp+=np.array([mm(vm[k],u,f) for k in 'xyz'])*dt
                    rm=t['RotationModule']
                    if rm['enabled']:rl+=np.array([mm(rm['x'],u,f) if rm['separateAxes'] else 0,mm(rm['y'],u,f) if rm['separateAxes'] else 0,mm(rm['curve'],u,f)])*dt
                    local=np.eye(4);local[:3,:3]=rotation(rot+rl)@np.diag(scale);local[:3,3]=position+velocity*age+vp+np.array([0,-4.905*mm(init['gravityModifier'],u,f)*age*age,0])
                    wt=bt+age/speed if t['moveWithTransform'] else bt;w=world_frames[min(frames-1,round(wt*30))][tid];matrix=MIRROR@w@local@MIRROR
                    col=startc*(color(t['ColorModule']['gradient'],u,f) if t['ColorModule']['enabled'] else 1)
                    uv=t['UVModule'];uvmap=[1,1,0,0]
                    if uv['enabled']:
                        frameuv=int((mm(uv['frameOverTime'],u,f)*uv['cycles']+mm(uv['startFrame'],0,f))*uv['tilesX']*uv['tilesY'])%(uv['tilesX']*uv['tilesY']);uvmap=[1/uv['tilesX'],1/uv['tilesY'],frameuv%uv['tilesX']/uv['tilesX'],1-(frameuv//uv['tilesX']+1)/uv['tilesY']]
                    floats.extend([*matrix.T.flatten(),*col,*uvmap,float(rot[2]+rl[2])])
                events.append([sid,round(bt,6),round(life/speed,6),offset,sample_count])
            systems_audit.append({'clip':suffix,'system':r['path_id'],'source_path':paths[tid]})
        assert len(floats)%25==0 and np.isfinite(floats).all()
        binary=np.array(floats,dtype='<f4').tobytes();(DEST/f'c{ci}.bin').write_bytes(binary)
        output.append({'name':label,'duration':round(duration,6),'systems':systems,'events':events,'samples':f'./yunqing/c{ci}.bin'})
        print(json.dumps({'clip':ci,'systems':len(systems),'events':len(events),'sample_bytes':len(binary)}),flush=True)
    payload={'meshes':meshes,'materials':materials,'textures':textures,'hood':hood,'ghost':ghost,'clips':output,
             'bounds':[[-.85,-.12,-.65],[.85,2.25,.65]]}
    text=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    for forbidden in ['path_id','source_path','CAB-','taotie','saibodoumao','Naraka','D:\\','E:\\','C:\\']:assert forbidden not in text,forbidden
    (DEST/'model.json').write_text(text,'utf-8')
    ea.save_json(BASE/'preview-assets/playback-audit.json',{'clips':[{'name':c['name'],'duration':c['duration'],'systems':len(c['systems']),'events':len(c['events'])} for c in output],
        'ignored_textures':ignored_textures,'unsupported_modules':limits,'systems':systems_audit,
        'limits':['Offline conditional particle simulation; source state tracks and authored bone anchor poses retained.',
                  'Hood retains its original prefab transform; mesh already uses actor-space Z-up coordinates. Complete ss0 body and full dynamic cloth are unavailable.',
                  'Ghost scene refraction and animated vertex deformation approximated for standalone viewing.',
                  'Noise, trails, collisions, sub-emitters, vertex custom data, exact Unity RNG and several velocity-space behaviors are incomplete.']})
    print(json.dumps({'meshes':len(meshes),'materials':len(materials),'textures':len(textures),'hood_parts':len(hood),'privacy_scan':'passed'}))


if __name__=='__main__':main()
