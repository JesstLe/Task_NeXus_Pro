"""Compile only LOD0 visible feature geometry, source poses and emitter bindings."""
import json,sys,math,re
from pathlib import Path
import numpy as np
from prepare_star_feature_runtime import Graph
import render_test_stars as r
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender/source/features'
C={'hero':np.array([[-1,0,0,0],[0,0,-1,0],[0,1,0,0],[0,0,0,1.]]),'weapon':np.array([[0,1,0,0],[1,0,0,0],[0,0,1,0],[0,0,0,1.]])}

def main():
    sys.stdout.reconfigure(encoding='utf-8');src=json.loads((OUT/'runtime-source.json').read_text('utf-8'));rules=json.loads((OUT.parent.parent/'star-parameters.json').read_text('utf-8'))['rules']
    prefabs={p['name']:p for p in src['prefabs']};instances=json.loads((OUT/'instances.json').read_text('utf-8'))
    rootnames={'hero':'ch_f_japan_yaodaoji_lv_ss2','hair':'ch_f_japan_yaodaoji_hair_lv_s16','weapon':'wp_blade_saiboss'}
    graphs={k:Graph(json.loads((OUT/'prefabs'/(v+'.json')).read_text('utf-8'))) for k,v in rootnames.items()}
    attachments={};instance_byname={}
    for inst in instances:
        name=Path(inst['loader']['path']).stem;g=graphs[inst['kind']];attachments[name]=g.matrix(g.transform_of(inst['tree']));instance_byname[name]=str(inst['id'])
    carrier_attach=attachments['fx_ch_f_japan_yaodaoji_lv_ss2_01']
    bindings={k:next(v for v in prefabs[name]['components'].values() if 'ruleConfig' in v) for k,name in rootnames.items()}
    result={'version':1,'models':[],'emitters':[],'hair_configs':src['hair_configs'],'hair_meshes':{},'materials':src['materials'],'textures':src['textures'],'warnings':[]}
    for name,p in prefabs.items():
        if not name.startswith('fx_'):continue
        carrier='yaodaoji_lv_ss2_' in name
        variant=int(name.rsplit('_',1)[1])-1 if carrier else -1
        kind='hero' if p['kind'] in ['hero','hair'] else 'weapon'
        family='carrier' if carrier else 'hair_high' if 'hair02_02' in name else 'hair_low' if p['kind']=='hair' else 'weapon_low' if name.endswith('_01') else 'weapon_high'
        attach=carrier_attach if carrier else attachments[name]
        trans=p['transforms'];component=next((v for v in p['components'].values() if 'm_PoseGroups' in v),None)
        effect=next((v for v in p['components'].values() if 'particles' in v and 'renderers' in v),None)
        poses={'DEFAULT':{},'THRUST':{},'INAIR':{}}
        if component:
            for group in component['m_PoseGroups']:
                label={'Default':'DEFAULT','Thrust':'THRUST','InAir':'INAIR'}[group['name']]
                pose=next(v for v in group['poses'] if v['kind']==0)
                for b,q in zip(component['m_Bones'],pose['rotations']):poses[label][str(b['bone']['m_PathID'])]=[q[k] for k in 'xyzw']
        worlds={}
        def world(tid,pose='DEFAULT'):
            key=(tid,pose)
            if key not in worlds:
                t=trans[tid];q=poses[pose].get(tid,t['rotation']);tree={'m_LocalPosition':dict(zip('xyz',t['position'])),'m_LocalRotation':dict(zip('xyzw',q)),'m_LocalScale':dict(zip('xyz',t['scale']))};mat=r.trs(tree)
                worlds[key]=(world(t['parent'],pose) if t['parent'] in trans else np.eye(4))@mat
            return worlds[key]
        material_groups={};particle_groups={}
        if component:
            for g in component['m_MaterialGroups']:
                for ptr in g['renderers']:material_groups[str(ptr['m_PathID'])]=g['groupIndex']
            for g in component['m_ParticleGroups']:
                for ptr in g['particles']:particle_groups[str(ptr['m_PathID'])]=['hero',11,0]
        elif effect:
            binding=bindings[p['kind']];inst_id=instance_byname[name]
            for group in binding['materialGroupConfigs']:
                for v in group['effectRenderers']:
                    if str(v['effectNode']['m_PathID'])!=inst_id:continue
                    for index in v['rendererIndices']:material_groups[str(effect['renderers'][index]['m_PathID'])]=group['groupIndex']
            for group in binding['particleGroupConfigs']:
                for v in group['effectParticles']:
                    if str(v['effectNode']['m_PathID'])!=inst_id:continue
                    rule=rules[p['kind']]['particleApplyGroups'][group['groupIndex']]['particleConfigs'][0]['logicRuleIndex']
                    for index in v['particleIndices']:particle_groups[str(effect['particles'][index]['m_PathID'])]=[p['kind'],rule['x'],rule['y']]
        for part in p['renderers']:
            if re.search(r'_L[123]$',part['name']) or not part['active'] or not any(part['materials']):continue
            if part['type']=='ParticleSystemRenderer':continue
            key=part['mesh']
            if not key:
                result['warnings'].append({'part':part['name'],'reason':'no source mesh'});continue
            mesh=src['meshes'][key];raw=np.array(mesh['vertices']);raw[:,0]*=-1;homo=np.c_[raw,np.ones(len(raw))]
            shapes={}
            for pose in (['DEFAULT','THRUST','INAIR'] if carrier else ['DEFAULT']):
                if mesh.get('bone_weights') and part['tree'].get('m_Bones'):
                    bones=[str(q['m_PathID']) for q in part['tree']['m_Bones']];bind=np.array([[[m['e'+str(i)+str(j)] for j in range(4)] for i in range(4)] for m in mesh['bindposes']]);matrices=np.array([world(b,pose) for b in bones])@bind
                    ids=np.array(mesh['bone_indices']);weights=np.array(mesh['bone_weights']);v=np.einsum('vwij,vj,vw->vi',matrices[ids],homo,weights)
                else:v=homo@world(part['transform'],pose).T
                shapes[pose]=(v@(C[kind]@attach).T)[:,:3].tolist()
            result['models'].append({'name':name+' | '+part['name'],'kind':kind,'family':family,'variant':variant,'material':next(k for k in part['materials'] if k),'application_group':material_groups.get(part['id']),'rule_kind':p['kind'],'shapes':shapes,'faces':mesh['faces'],'uvs':mesh['uvs'],'source':{'prefab':name,'renderer':part['id'],'mesh':key}})
        bytransform={v['transform']:v for v in p['renderers'] if v['type']=='ParticleSystemRenderer'}
        for particle in p['particles']:
            rend=bytransform.get(particle['transform'])
            if not rend or not any(rend['materials']):continue
            ps=particle['tree'];mode=rend['tree']['m_RenderMode'];key=rend['mesh'];mesh=src['meshes'].get(key) if key else None
            if mode==4 and not mesh:
                result['warnings'].append({'part':particle['name'],'reason':'mesh particle without mesh'});continue
            if mode==5:continue
            if mesh:
                verts=np.array(mesh['vertices']);verts[:,0]*=-1;faces=mesh['faces'];uvs=mesh['uvs']
            else:verts=np.array([[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]]);faces=[[[0,0,-1],[1,1,-1],[2,2,-1]],[[0,0,-1],[2,2,-1],[3,3,-1]]];uvs=[[0,0],[1,0],[1,1],[0,1]]
            initial=ps['InitialModule'];l=initial['startLifetime'];life=max(l.get('scalar',1),l.get('minScalar',1),.1);emit=ps['EmissionModule'];rate=max(0,emit['rateOverTime'].get('scalar',0)) if emit['enabled'] else 0;duration=max(.01,ps['lengthInSec'])
            births=[(i+.01)/rate for i in range(int(math.ceil(duration*rate)))] if rate else []
            for burst in emit.get('m_Bursts',[]):
                when=burst.get('time',0);count=int(burst.get('countCurve',burst.get('count',{})).get('scalar',burst.get('maxCount',1)))
                for repeat in range(max(1,int(burst.get('cycleCount',1)))):births.extend([when+repeat*burst.get('repeatInterval',0)]*count)
            capacity=min(int(initial['maxNumParticles']),max(1,int(math.ceil(life*rate))+sum(1 for v in births if rate==0)+3))
            if not births:continue
            result['emitters'].append({'name':name+' | '+particle['name']+' | '+particle['id'],'kind':kind,'family':family,'variant':variant,'source_name':particle['name'],'seed':abs(int(particle['id']))%4294967295,'particle':ps,'material':next(k for k in rend['materials'] if k),'rule_kind':p['kind'],'application_group':material_groups.get(rend['id']),'color_rule':particle_groups.get(particle['id']),'render_mode':mode,'alignment':rend['tree'].get('m_RenderAlignment',0),'length_scale':rend['tree'].get('m_LengthScale',1),'capacity':capacity,'max_lifetime':life,'rate':rate,'birth_times':sorted(v for v in births if v<=duration),'base_vertices':verts.tolist(),'faces':faces,'uvs':uvs,'matrices':{pose:(C[kind]@attach@world(particle['transform'],pose)).tolist() for pose in ['DEFAULT','THRUST','INAIR']},'source':{'prefab':name,'particle':particle['id'],'renderer':rend['id']}})
    original=json.loads((OUT.parent/'scene-data.json').read_text('utf-8'))
    for model in original['models']:
        if model['kind']=='hair':
            for p in model['parts']:result['hair_meshes'][p['name']]=src['meshes'][p['mesh']]
    (OUT/'compiled-features.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),'utf-8')
    print(json.dumps({'models':len(result['models']),'emitters':len(result['emitters']),'capacities':sum(p['capacity'] for p in result['emitters']),'warnings':result['warnings'],'bytes':(OUT/'compiled-features.json').stat().st_size},ensure_ascii=False))

if __name__=='__main__':main()
