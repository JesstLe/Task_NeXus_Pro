"""Export current-test Yunqing and chain-sword prefabs with declared dependencies."""
import json,sys,collections
from pathlib import Path
import test_server_stars as t
import render_test_stars as r
import export_star_feature_prefabs as ef
from UnityPy.helpers import TypeTreeHelper
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins';r.OUT=OUT;ef.OUT=OUT
t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
records,context=t.index();assets=ef.FeatureAssets(context)
selected=json.loads((OUT/'current-test-evidence.json').read_text('utf8'))['paths']
names={'ch_m_taotie_lv_ss0_ui','ch_ornament_hat_taotie_saibodoumao','wp_presentation_chainsword_bingjian','fx_ch_m_taotie_lv_ss0_ui','fx_wp_chainsword_bingjian_ui','fx_wp_chainsword_bingjian_ice_ui','fx_wp_chainsword_bingjian_water_ui','fx_battle_chainsword_attack_shock_light_01_bingjian_1','fx_battle_male_chainsword_attack_hold_light_01_bingjian','fx_battle_sword_shock_270_01_bingjian_1'}
targets=[p for p in selected if p['path'].endswith('.prefab') and Path(p['path']).stem in names]
def typed(o):
    try:return o.read_typetree(check_read=True)
    except ValueError as error:
        if 'ref type node' not in str(error):raise
        boost=TypeTreeHelper.read_typetree_boost;resolve=TypeTreeHelper.get_ref_type_node;TypeTreeHelper.read_typetree_boost=None
        def get(v,f):return None if v['type']=={'class':'Terminus','ns':'UnityEngine.DMAT','asm':'FAKE_ASM'} else resolve(v,f)
        TypeTreeHelper.get_ref_type_node=get
        try:return o.read_typetree(check_read=True)
        finally:TypeTreeHelper.read_typetree_boost=boost;TypeTreeHelper.get_ref_type_node=resolve
prefabs=[]
try:
    for target in targets:
        bundle=target['bundle'];file=assets.open(bundle);ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True);entry=next(v for p,v in ab['m_Container'] if p==target['path']);refs=ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
        objects={p['m_PathID']:file.objects[p['m_PathID']] for p in refs if p['m_FileID']==0 and p['m_PathID'] in file.objects};chosen={};mesh_ids=set();mat_ids=set()
        for pid,o in objects.items():
            if o.type.name not in ['GameObject','Transform','MonoBehaviour','ParticleSystem','ParticleSystemRenderer','SkinnedMeshRenderer','MeshRenderer','MeshFilter','Animation','AnimationClip','Animator','TrailRenderer','LineRenderer']:continue
            try:tree=typed(o)
            except Exception as e:assets.failures.append({'prefab':target['path'],'object':pid,'type':o.type.name,'error':str(e)});continue
            chosen[str(pid)]={'type':o.type.name,'tree':tree}
            if o.type.name in ['SkinnedMeshRenderer','ParticleSystemRenderer','MeshRenderer','TrailRenderer','LineRenderer']:
                for ptr in tree.get('m_Materials',[]):
                    resolved=assets.resolve(bundle,ptr)
                    if resolved:
                        mb,mo=resolved;mt=typed(mo);r.ROLES.update(k for k,v in mt['m_SavedProperties']['m_TexEnvs']);mat_ids.add(assets.material(mb,mo))
            if o.type.name in ['SkinnedMeshRenderer','ParticleSystemRenderer','MeshFilter']:
                for key in ['m_Mesh','m_Mesh1','m_Mesh2','m_Mesh3']:
                    if key in tree:
                        resolved=assets.resolve(bundle,tree[key])
                        if resolved:mesh_ids.add(assets.mesh(*resolved))
        name=Path(target['path']).stem;path=OUT/'prefabs'/(name+'.json');path.parent.mkdir(exist_ok=True);path.write_text(json.dumps({'bundle':bundle,'path':target['path'],'objects':chosen},ensure_ascii=False,separators=(',',':')),'utf8')
        prefabs.append({'name':name,'bundle':bundle,'path':target['path'],'file':str(path),'meshes':sorted(mesh_ids),'materials':sorted(mat_ids),'counts':dict(collections.Counter(v['type'] for v in chosen.values()))});print(json.dumps(prefabs[-1],ensure_ascii=False),flush=True)
    for key,material in assets.materials.items():
        b,pid=key.split('#');tree=typed(assets.open(b).objects[int(pid)]);material['textureST']={role:[v['m_Scale']['x'],v['m_Scale']['y'],v['m_Offset']['x'],v['m_Offset']['y']] for role,v in tree['m_SavedProperties']['m_TexEnvs']}
    payload={'prefabs':prefabs,'meshes':{k:v['data'] for k,v in assets.meshes.items()},'materials':assets.materials,'textures':{k:{**v,'file':str((OUT/v['file']).resolve())} for k,v in assets.textures.items()},'failures':assets.failures}
    (OUT/'assets.json').write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),'utf8');print(json.dumps({'prefabs':len(prefabs),'meshes':len(payload['meshes']),'materials':len(payload['materials']),'textures':len(payload['textures']),'failures':assets.failures},ensure_ascii=False))
finally:assets.close()
