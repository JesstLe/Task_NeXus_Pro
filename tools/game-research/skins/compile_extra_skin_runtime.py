"""Compile current source meshes, rig transforms, effect emitters and clip bindings."""
import json,sys,re,math,zlib,collections
from pathlib import Path
import numpy as np
import test_server_stars as t
import render_test_stars as r
from prepare_star_feature_runtime import Graph
from animation_research import clip_decode
from animation_research_emission import mm
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins';src=json.loads((OUT/'assets.json').read_text('utf8'));r.OUT=OUT
t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;records,context=t.index();assets=r.Assets(context)
C=np.array([[-1,0,0,0],[0,0,-1,0],[0,1,0,0],[0,0,0,1.]])
result={'models':[],'emitters':[],'graphs':{},'clips':{},'materials':src['materials'],'textures':src['textures'],'yunqing_controller':None}
def resolve(bundle,ptr):
    if not ptr or not ptr['m_PathID']:return None
    rb,obj=assets.resolve(bundle,ptr);return rb+'#'+str(obj.path_id)
def hashes(g,name):
    lookup=collections.defaultdict(list)
    for tid,tr in g.transforms.items():
        path=g.path(tid);parts=path.split('/')
        for i in range(len(parts)):
            rel='/'.join(parts[i:]);lookup[zlib.crc32(rel.encode())].append({'cab':name,'source_paths':[name],'full_path':path,'relative_path':rel,'transform_id':tid,'gameobject_id':str(tr['m_GameObject']['m_PathID'])})
    return lookup
def decode_clip(g,name,pid,tree):
    return clip_decode({'cab':name,'path_id':str(pid),'source_paths':[name],'name':tree['m_Name']},tree,hashes(g,name),{'m_IsActive','m_Enabled'})
try:
    graphs={p['name']:Graph(json.loads(Path(p['file']).read_text('utf8'))) for p in src['prefabs']}
    cg=graphs['wp_presentation_chainsword_bingjian'];cr=next(x['tree'] for x in cg.objects.values() if x['type']=='SkinnedMeshRenderer' and cg.name(x['tree'])=='wp_chainsword_bingjian_01');chain_local=np.linalg.inv(cg.matrix(cg.transform_of(cr)))
    attach={}
    for name in ['ch_m_taotie_lv_ss0_ui','wp_presentation_chainsword_bingjian']:
        g=graphs[name]
        for x in g.objects.values():
            tree=x['tree']
            if x['type']=='MonoBehaviour' and 'path' in tree:attach[Path(tree['path']).stem]=g.matrix(g.transform_of(tree))
            if 'm_RendererAssistantConfigs' in tree:
                controller=dict(tree);controller['renderer_names']={str(pid):g.name(g.objects[str(pid)]['tree']) for item in tree['m_RendererAssistantConfigs'] for p in item['rendererAssistants'] for pid in [p['m_PathID']]};result['yunqing_controller']=controller
    for p in src['prefabs']:
        name=p['name'];g=graphs[name];kind='yunqing' if 'taotie' in name else 'chain';family='body' if name=='ch_m_taotie_lv_ss0_ui' else 'hood' if name.startswith('ch_ornament') else 'chain_model' if name.startswith('wp_presentation') else 'battle' if name.startswith('fx_battle') else 'yunqing_fx' if kind=='yunqing' else 'water' if 'water' in name else 'ice' if 'ice' in name else 'chain_fx'
        transform=C@(chain_local if kind=='chain' and family!='battle' else np.eye(4))@(attach.get(name,np.eye(4)) if family in ['water','ice','chain_fx'] else np.eye(4))
        result['graphs'][name]={'transforms':g.transforms,'active':{tid:bool(g.objects[str(tr['m_GameObject']['m_PathID'])]['tree']['m_IsActive']) for tid,tr in g.transforms.items()},'convert':transform.tolist()}
        renderers={g.transform_of(x['tree']):(pid,x) for pid,x in g.objects.items() if x['type']=='ParticleSystemRenderer'}
        for pid,x in g.objects.items():
            tree=x['tree'];typ=x['type']
            if typ=='AnimationClip':result['clips'].setdefault(name,[]).append(decode_clip(g,name,pid,tree))
            if typ in ['SkinnedMeshRenderer','MeshRenderer']:
                label=g.name(tree)
                if re.search(r'_L[123]$',label) or not tree.get('m_Enabled',True) or not tree['m_Materials']:continue
                ptr=tree.get('m_Mesh')
                if typ=='MeshRenderer':
                    go=g.objects[str(tree['m_GameObject']['m_PathID'])]['tree'];mf=next((g.objects.get(str(q['component']['m_PathID'])) for q in go['m_Component'] if g.objects.get(str(q['component']['m_PathID']),{}).get('type')=='MeshFilter'),None);ptr=mf['tree']['m_Mesh'] if mf else None
                meshkey=resolve(p['bundle'],ptr)
                if not meshkey:continue
                mesh=src['meshes'][meshkey];raw=np.array(mesh['vertices']);raw[:,0]*=-1;homo=np.c_[raw,np.ones(len(raw))];world=g.matrix(g.transform_of(tree));skin=None
                if mesh.get('bone_weights') and tree.get('m_Bones'):
                    bones=[str(b['m_PathID']) for b in tree['m_Bones']];bind=np.array([[[b['e'+str(i)+str(j)] for j in range(4)] for i in range(4)] for b in mesh['bindposes']]);weights=np.array(mesh['bone_weights']);indices=np.array(mesh['bone_indices']);palette=np.array([g.matrix(b) for b in bones])@bind;posed=np.einsum('vwij,vj,vw->vi',palette[indices],homo,weights)
                    if family=='chain_model':skin={'bones':bones,'bind':bind.tolist(),'weights':weights.tolist(),'indices':indices.tolist(),'source_vertices':homo.tolist()}
                else:posed=homo@world.T
                points=(posed@transform.T)[:,:3];mats=[resolve(p['bundle'],m) for m in tree['m_Materials']];mb,mpid=meshkey.split('#');mt=assets.open(mb).objects[int(mpid)].read_typetree(check_read=True);counts=[int(m['indexCount']//3) for m in mt['m_SubMeshes']];face_materials=[]
                for i,count in enumerate(counts):face_materials += [min(i,len(mats)-1)]*count
                assert len(face_materials)==len(mesh['faces']),(label,len(face_materials),len(mesh['faces']))
                result['models'].append({'name':name+' | '+label,'part':label,'kind':kind,'family':family,'prefab':name,'source_id':pid,'transform':g.transform_of(tree),'vertices':points.tolist(),'faces':mesh['faces'],'uvs':mesh['uvs'],'uv1':mesh.get('uv1'),'uv2':mesh.get('uv2'),'materials':mats,'face_materials':face_materials,'skin':skin})
                print(json.dumps({'mesh':label,'family':family,'bounds':[points.min(0).round(4).tolist(),points.max(0).round(4).tolist()],'materials':[src['materials'][m]['name'] for m in mats]},ensure_ascii=False),flush=True)
            if typ!='ParticleSystem':continue
            tid=g.transform_of(tree)
            if tid not in renderers:continue
            rid,render=renderers[tid];rt=render['tree'];mode=rt['m_RenderMode']
            if mode==5 or not rt['m_Materials']:continue
            meshkey=resolve(p['bundle'],rt.get('m_Mesh')) if mode==4 else None;mesh=src['meshes'].get(meshkey)
            if mesh:
                verts=np.array(mesh['vertices']);verts[:,0]*=-1;faces=mesh['faces'];uvs=mesh['uvs']
            else:verts=np.array([[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]]);faces=[[[0,0,-1],[1,1,-1],[2,2,-1]],[[0,0,-1],[2,2,-1],[3,3,-1]]];uvs=[[0,0],[1,0],[1,1],[0,1]]
            initial=tree['InitialModule'];em=tree['EmissionModule'];duration=max(.01,tree['lengthInSec']);rate=max(0,mm(em['rateOverTime'],0,.5)) if em['enabled'] else 0;life=max(.01,max(mm(initial['startLifetime'],q/10,z) for q in range(11) for z in [0,1]));births=[(i+.01)/rate for i in range(math.ceil(duration*rate))] if rate else []
            for burst in em.get('m_Bursts',[]):
                if not em['enabled']:continue
                for cycle in range(max(1,burst.get('cycleCount',1))):births += [burst['time']+cycle*burst.get('repeatInterval',0)]*int(round(mm(burst.get('countCurve',burst.get('count',{})),0,.5)))
            if not births:continue
            capacity=min(int(initial['maxNumParticles']),max(1,math.ceil(life*rate)+len(births)+2));matrix=transform@g.matrix(tid)
            result['emitters'].append({'name':name+' | '+g.name(tree)+' | '+pid,'prefab':name,'kind':kind,'family':family,'source_name':g.name(tree),'transform':tid,'seed':abs(int(pid))%4294967295,'particle':tree,'material':resolve(p['bundle'],rt['m_Materials'][0]),'color_rule':None,'render_mode':mode,'alignment':rt.get('m_RenderAlignment',0),'length_scale':rt.get('m_LengthScale',1),'capacity':capacity,'max_lifetime':life,'rate':rate,'birth_times':sorted(x for x in births if x<=duration),'base_vertices':verts.tolist(),'faces':faces,'uvs':uvs,'matrices':{'DEFAULT':matrix.tolist()},'active':bool(g.objects[str(tree['m_GameObject']['m_PathID'])]['tree']['m_IsActive'])})
    # Decode the currently installed weapon presentation clips, not old bakes.
    evidence=json.loads((OUT/'current-test-evidence.json').read_text('utf8'));name='wp_presentation_chainsword_bingjian';g=graphs[name]
    for path in evidence['paths']:
        if not path['path'].endswith('.anim') or 'presentation' not in path['path']:continue
        file=assets.open(path['bundle']);ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True);entry=next(v for p,v in ab['m_Container'] if p==path['path']);cb,obj=assets.resolve(path['bundle'],entry['asset']);tree=obj.read_typetree(check_read=True)
        if obj.type.name!='AnimationClip':
            (OUT/(Path(path['path']).stem+'-adapter.json')).write_text(json.dumps(tree,ensure_ascii=False,indent=2),'utf8');print('ANIM_ADAPTER',list(tree));continue
        result['clips'].setdefault(name,[]).append(decode_clip(g,name,obj.path_id,tree))
    (OUT/'compiled.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),'utf8');print(json.dumps({'models':len(result['models']),'emitters':len(result['emitters']),'capacity':sum(e['capacity'] for e in result['emitters']),'clips':[(k,[c['identity']['name'] for c in v]) for k,v in result['clips'].items()]}))
finally:
    for reader,file in assets.files.values():reader.close()
