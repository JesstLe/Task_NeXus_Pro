import json,sys
from pathlib import Path
import render_test_stars as r
import test_server_stars as t
sys.stdout.reconfigure(encoding='utf-8');out=t.OUT/'blender/source/features/face';out.mkdir(exist_ok=True);r.OUT=out
t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
assets=r.Assets(None);bundle='a/2/a2ddc57ac521814d';file=assets.open(bundle)
ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
for name,entry in ab['m_Container']:
    if not any(name.endswith('/'+s) for s in ['ch_f_avatar_data.asset','ch_f_face_ui_data.asset','ch_f_face_ui.prefab']):continue
    paths=[entry['asset']] if name.endswith('.asset') else ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
    result={}
    for ptr in paths:
        if ptr['m_FileID']:continue
        obj=file.objects[ptr['m_PathID']]
        if obj.type.name not in ['MonoBehaviour','GameObject','Transform','SkinnedMeshRenderer','MeshFilter','MeshRenderer']:continue
        tree=obj.read_typetree(check_read=True);result[str(obj.path_id)]={'type':obj.type.name,'tree':tree}
        if obj.type.name in ['MonoBehaviour','SkinnedMeshRenderer']:
            print(name, obj.path_id,obj.type.name, json.dumps({k:(list(v) if isinstance(v,dict) else len(v) if isinstance(v,list) else v) for k,v in tree.items()},ensure_ascii=False)[:2200])
    (out/(Path(name).stem+'.json')).write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),'utf-8')
for reader,af in assets.files.values():reader.close()
