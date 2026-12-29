"""Inspect a small explicit prefab graph for runtime star-shader references."""
import collections
import json
import struct
import skin_probe as sp
import export_assets as ea
from yunqing_preview_assets import Resources, blocked
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment


def main():
    sp.index()
    SerializedFile.load_dependencies=blocked
    Environment.find_file=blocked
    resources=Resources()
    targets=[
        ('0/e/0e3c7b38e7c22387','assets/res/prefab/actor_extra_part/ch_ornament_lanmeng_s_xingxiuweiba.prefab'),
        ('2/4/242d8e1a7c67f908','assets/res/prefab/actor_extra_part/ch_ornament_lanmeng_s_lantuweiba.prefab'),
        ('5/c/5c851bafca6c83f7','assets/res/effect/fashion/appearance/lanmeng/fx_ch_f_lanmeng_lv_ss1_xinghua.prefab')]
    results=[]
    target_bytes=struct.pack('<q',8556679408887837704)
    for bundle,path in targets:
        file=resources.open(bundle)
        ref=file.container[path]
        assert not ref.m_FileID
        queue=[ref.m_PathID];seen=set();kinds=collections.Counter();failures=[];hits=[];strings=[]
        while queue:
            oid=queue.pop()
            if oid in seen:continue
            seen.add(oid)
            assert len(seen)<3000
            obj=file.objects[oid];kinds[obj.type.name]+=1
            raw=obj.get_raw_data()
            if target_bytes in raw:hits.append({'object':str(oid),'kind':obj.type.name,'raw_target_id':True})
            for term in [b'zhexing',b'Zhexing',b'RareSkin',b'Shader']:
                if term in raw:strings.append({'object':str(oid),'kind':obj.type.name,'term':term.decode()})
            try:tree=obj.read_typetree(check_read=True)
            except Exception as error:
                failures.append({'object':str(oid),'kind':obj.type.name,'error':str(error)[:200]});continue
            if obj.type.name=='GameObject':
                queue.extend(x['component']['m_PathID'] for x in tree['m_Component'] if not x['component']['m_FileID'] and x['component']['m_PathID'])
            elif obj.type.name=='Transform':
                for child in tree['m_Children']:
                    if child['m_FileID'] or not child['m_PathID']:continue
                    queue.append(child['m_PathID'])
                    ct=file.objects[child['m_PathID']].read_typetree(check_read=True)
                    queue.append(ct['m_GameObject']['m_PathID'])
        results.append({'bundle':bundle,'prefab':path,'objects':len(seen),'types':dict(kinds),'target_id_hits':hits,'string_hints':strings,'parse_failures':failures})
    sp.write('new-stars/prefab-runtime-followup.json',{'scope':'Only three explicit prefab hierarchies, not all runtime objects or a proof of absence','results':results})
    # Keep this audit separate from the main export manifest/audit.
    for reader,file in resources.loaded.values():reader.close()
    print(json.dumps({'prefabs':len(results),'objects':sum(x['objects'] for x in results),'hits':sum(len(x['target_id_hits']) for x in results),'parse_failures':sum(len(x['parse_failures']) for x in results)}))


if __name__=='__main__':main()
