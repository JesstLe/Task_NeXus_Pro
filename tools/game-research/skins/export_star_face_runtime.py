"""Export source runtime face mesh streams, materials and cosmetic config references."""
import json,sys
from pathlib import Path
import render_test_stars as r
import test_server_stars as t
sys.stdout.reconfigure(encoding='utf-8');out=t.OUT/'blender/source/features/face';out.mkdir(exist_ok=True);r.OUT=out
records,context=t.index();t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;assets=r.Assets(context)
prefab=json.loads((out/'ch_f_face_ui.json').read_text('utf-8'));parts=[]
try:
    bundle='a/2/a2ddc57ac521814d';file=assets.open(bundle)
    for pid,x in prefab.items():
        if x['type']!='MonoBehaviour' or not x['tree'].get('avatarMeshAsset',{}).get('m_PathID'):continue
        assistant=x['tree'];mesh=file.objects[assistant['avatarMeshAsset']['m_PathID']].read_typetree(check_read=True);render=file.objects[assistant['_renderer']['m_PathID']].read_typetree(check_read=True)
        mats=[]
        for ptr in render['m_Materials']:
            mb,mo=assets.resolve(bundle,ptr);mt=mo.read_typetree(check_read=True);r.ROLES.update(k for k,_ in mt['m_SavedProperties']['m_TexEnvs']);mats.append(assets.material(mb,mo))
        parts.append({'name':assistant['gameObjectName'],'mesh':mesh,'render':render,'materials':mats})
    cb='a/8/a89c86ec6df2a5d1';cf=assets.open(cb);ab=next(o for o in cf.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
    path,entry=next((p,v) for p,v in ab['m_Container'] if p.endswith('/face_custom_config.asset'))
    rb,obj=assets.resolve(cb,entry['asset']);config=obj.read_typetree(check_read=True)
    (out/'face_custom_config.json').write_text(json.dumps(config,ensure_ascii=False,separators=(',',':')),'utf-8')
    result={'parts':parts,'materials':assets.materials,'textures':{k:{**v,'file':str((out/v['file']).resolve())} for k,v in assets.textures.items()},'failures':assets.failures}
    (out/'face-runtime.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),'utf-8')
    print(json.dumps({'parts':[p['name'] for p in parts],'materials':list(assets.materials),'textures':len(assets.textures),'config_keys':{k:(len(v) if isinstance(v,list) else list(v) if isinstance(v,dict) else v) for k,v in config.items()},'mesh_first_vertex':parts[0]['mesh']['m_VertexData'][0],'failures':assets.failures},ensure_ascii=False))
finally:
    for reader,af in assets.files.values():reader.close()
