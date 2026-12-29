"""Export the declared missing-feature prefab graphs and their exact asset dependencies."""
import json,sys,collections,math
from pathlib import Path
import numpy as np
import render_test_stars as r
import test_server_stars as t

OUT=t.OUT/'blender/source/features'

class FeatureAssets(r.Assets):
    def mesh(self,b,obj):
        key=b+'#'+str(obj.path_id)
        if key not in self.meshes:
            tree=obj.read_typetree(check_read=True);payload=None
            stream=tree.get('m_StreamData')
            if stream and stream.get('path'):
                audit=self.audit(b);node=next(n for n in audit['nodes'] if n['name'].lower()==Path(stream['path']).name.lower())
                t.st.SOURCE=Path(audit['source']);t.st.OUT=OUT/'mesh-blocks'/b.split('/')[-1]
                payload=t.st.ranges_to_bytes(audit,[(node['offset']+stream['offset'],stream['size'])],str(obj.path_id))[0]
            dest=OUT/'meshes'/(str(obj.path_id)+'.obj');dest.parent.mkdir(exist_ok=True)
            meta=r.ea.mesh_export(obj,tree,dest,stream_bytes=payload,include_channels=True)
            data=r.read_obj(dest);data.update(meta.pop('channels'))
            self.meshes[key]={'name':tree['m_Name'],'data':data,'source':{'geometry':meta}}
        return key

def main():
    sys.stdout.reconfigure(encoding='utf-8');r.OUT=OUT
    t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    records,context=t.index()
    assets=FeatureAssets(context)
    paths=json.loads((OUT/'feature-paths.json').read_text('utf-8'))
    targets=[p for p in paths if p['path'].endswith('.prefab') and not p['path'].endswith('_ui.prefab')]
    targets += [{'bundle':'7/c/7c4474c5e6049afa','path':'ch_f_japan_yaodaoji_hair_lv_s16.prefab'},{'bundle':'7/c/7c4474c5e6049afa','path':'ch_f_japan_yaodaoji_lv_ss2.prefab'},{'bundle':'7/4/7447ef56f7a17dc4','path':'wp_blade_saiboss.prefab'}]
    prefabs=[]
    try:
        for target in targets:
            bundle=target['bundle'];file=assets.open(bundle)
            ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
            logical,entry=next((p,v) for p,v in ab['m_Container'] if p.endswith('/'+Path(target['path']).name))
            refs=ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
            objects={p['m_PathID']:file.objects[p['m_PathID']] for p in refs if not p['m_FileID'] and p['m_PathID'] in file.objects}
            selected={}
            for pid,o in objects.items():
                if o.type.name not in ['GameObject','Transform','MonoBehaviour','ParticleSystem','ParticleSystemRenderer','SkinnedMeshRenderer','MeshRenderer','MeshFilter','Animation','AnimationClip','Animator','TrailRenderer','LineRenderer']:continue
                try:
                    try:tree=o.read_typetree(check_read=True)
                    except ValueError as exc:
                        if 'ref type node' not in str(exc):raise
                        from UnityPy.helpers import TypeTreeHelper
                        fast=TypeTreeHelper.read_typetree_boost;TypeTreeHelper.read_typetree_boost=None
                        original_ref=TypeTreeHelper.get_ref_type_node
                        def resolve_ref(value,af):
                            typ=value['type']
                            if typ=={'class':'Terminus','ns':'UnityEngine.DMAT','asm':'FAKE_ASM'}:return None
                            return original_ref(value,af)
                        TypeTreeHelper.get_ref_type_node=resolve_ref
                        try:tree=o.read_typetree(check_read=True)
                        finally:
                            TypeTreeHelper.read_typetree_boost=fast
                            TypeTreeHelper.get_ref_type_node=original_ref
                except Exception as exc:
                    print(json.dumps({'unparsed':o.type.name,'path_id':pid,'bytes':o.byte_size,'error':str(exc)}),flush=True)
                    raw=OUT/'unparsed'/(str(pid)+'.bin');raw.parent.mkdir(exist_ok=True);raw.write_bytes(o.get_raw_data())
                    assets.failures.append({'prefab':logical,'type':o.type.name,'path_id':str(pid),'error':str(exc)})
                    continue
                selected[str(pid)]={'type':o.type.name,'tree':tree}
            dest=OUT/'prefabs'/(Path(logical).stem+'.json');dest.parent.mkdir(exist_ok=True)
            dest.write_text(json.dumps({'path':logical,'bundle':bundle,'objects':selected},ensure_ascii=False,separators=(',',':')),'utf-8')
            mesh_ids=set();material_ids=set()
            for pid,obj in objects.items():
                if obj.type.name not in ['MeshRenderer','SkinnedMeshRenderer','ParticleSystemRenderer','MeshFilter','TrailRenderer','LineRenderer']:continue
                tree=selected[str(pid)]['tree']
                for pointer in tree.get('m_Materials',[]):
                    resolved=assets.resolve(bundle,pointer)
                    if not resolved:continue
                    mb,mo=resolved
                    mt=mo.read_typetree(check_read=True)
                    r.ROLES.update(k for k,_ in mt['m_SavedProperties']['m_TexEnvs'])
                    material_ids.add(assets.material(mb,mo))
                for key in ['m_Mesh','m_Mesh1','m_Mesh2','m_Mesh3']:
                    if key not in tree:continue
                    resolved=assets.resolve(bundle,tree[key])
                    if resolved:mesh_ids.add(assets.mesh(*resolved))
            row={'path':logical,'bundle':bundle,'file':str(dest.relative_to(OUT)),'counts':dict(collections.Counter(x['type'] for x in selected.values())),'meshes':sorted(mesh_ids),'materials':sorted(material_ids)}
            prefabs.append(row)
            print(json.dumps({'prefab':Path(logical).name,'counts':row['counts'],'meshes':len(mesh_ids),'materials':len(material_ids)},ensure_ascii=False),flush=True)
        for key,mat in assets.materials.items():
            bundle,pid=key.split('#');tree=assets.open(bundle).objects[int(pid)].read_typetree(check_read=True)
            mat['textureST']={role:[v['m_Scale']['x'],v['m_Scale']['y'],v['m_Offset']['x'],v['m_Offset']['y']] for role,v in tree['m_SavedProperties']['m_TexEnvs']}
        payload={'prefabs':prefabs,'meshes':{k:v['data'] for k,v in assets.meshes.items()},'materials':assets.materials,'textures':{k:{**v,'file':str((OUT/v['file']).resolve())} for k,v in assets.textures.items()},'failures':assets.failures}
        (OUT/'feature-assets.json').write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),'utf-8')
        print(json.dumps({'prefabs':len(prefabs),'meshes':len(assets.meshes),'textures':len(assets.textures),'failures':assets.failures},ensure_ascii=False),flush=True)
    finally:assets.close()

if __name__=='__main__':main()
