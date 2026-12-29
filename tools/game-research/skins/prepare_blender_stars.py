"""Export source meshes, textures and typed prefab parameter bindings for Blender."""
from pathlib import Path
import json
import sys
import collections
import render_test_stars as r
import test_server_stars as t
import export_assets as ea

OUT=t.OUT/'blender'


def main():
    sys.stdout.reconfigure(encoding='utf-8');OUT.mkdir(exist_ok=True)
    r.OUT=OUT/'source';r.OUT.mkdir(parents=True,exist_ok=True)
    # Only image assets referenced by the selected materials are read. Cube maps
    # and procedural game shaders are outside this static Cycles reconstruction.
    r.ROLES.update({'_MutateMaskTex','_VertexMaskTex','_PatternAtlasTex','_PatternDetailTex','_EffectLightMap','_MainTexture','_SecondTexture','_MaskTexture','_MaskTex','_LogoMaskTex','_FontTex','_HairIdTex','_SurfaceDetailTex'})
    records,context=t.index();t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    assets=r.Assets(context)
    models=[];bindings=[]
    roots=[('hero','7/c/7c4474c5e6049afa','ch_f_japan_yaodaoji_lv_ss2.prefab'),('hair','7/c/7c4474c5e6049afa','ch_f_japan_yaodaoji_hair_lv_s16.prefab'),('weapon','7/4/7447ef56f7a17dc4','wp_blade_saiboss.prefab')]
    try:
        for kind,bundle,suffix in roots:
            model=assets.prefab(bundle,suffix,mode='blender');model['kind']=kind;models.append(model)
            file=assets.open(bundle);ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
            logical,entry=next((p,v) for p,v in ab['m_Container'] if p.endswith('/'+suffix))
            refs=ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
            for ptr in refs:
                if ptr['m_FileID']:continue
                obj=file.objects.get(ptr['m_PathID'])
                if not obj or obj.type.name!='MonoBehaviour':continue
                try:
                    tree=obj.read_typetree(check_read=True)
                    if any('group' in k.lower() or 'rule' in k.lower() or 'mutat' in k.lower() for k in tree):
                        target=OUT/'source/bindings'/(str(obj.path_id)+'.json');ea.save_json(target,tree)
                        bindings.append({'kind':kind,'bundle':bundle,'path_id':str(obj.path_id),'name':tree.get('m_Name'),'fields':list(tree),'file':str(target.relative_to(OUT))})
                except Exception as error:bindings.append({'kind':kind,'path_id':str(obj.path_id),'unparsed':str(error)})
        for key,mat in assets.materials.items():
            b,pid=key.split('#');obj=assets.open(b).objects[int(pid)];tree=obj.read_typetree(check_read=True)
            mat['textureST']={role:[v['m_Scale']['x'],v['m_Scale']['y'],v['m_Offset']['x'],v['m_Offset']['y']] for role,v in tree['m_SavedProperties']['m_TexEnvs']}
        payload={'models':models,'meshes':{k:v['data'] for k,v in assets.meshes.items()},'materials':assets.materials,'textures':{k:{**v,'file':str((r.OUT/v['file']).resolve())} for k,v in assets.textures.items()},'bindings':bindings}
        ea.save_json(OUT/'source/scene-data.json',payload)
        print(json.dumps({'models':[(m['kind'],len(m['parts'])) for m in models],'mesh_count':len(assets.meshes),'textures':len(assets.textures),'bindings':bindings,'failures':assets.failures},ensure_ascii=False))
    finally:assets.close()


if __name__=='__main__':main()
