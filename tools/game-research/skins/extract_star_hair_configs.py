"""Read declared hair preset assets from the already verified test-server bundle."""
import json,sys
from pathlib import Path
import render_test_stars as r
import test_server_stars as t

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out=t.OUT/'blender/source/hair-configs';out.mkdir(parents=True,exist_ok=True)
    r.OUT=out
    t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    assets=r.Assets(None)
    result=[]
    try:
        for bundle in ['b/7/b76f2d0f2be1fbc2']:
            file=assets.open(bundle)
            ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
            for name,item in ab['m_Container']:
                if '/ch_f_japan_yaodaoji_hair_lv_s16/hair_custom_data_' not in name:continue
                b,obj=assets.resolve(bundle,item['asset'])
                tree=obj.read_typetree(check_read=True)
                target=out/(Path(name).stem+'.json')
                target.write_text(json.dumps(tree,ensure_ascii=False,indent=2),'utf-8')
                result.append({'path':name,'bundle':b,'path_id':str(obj.path_id),'file':target.name,'fields':list(tree)})
        (out/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
        print(json.dumps({'found':len(result),'examples':result[:2]},ensure_ascii=False))
    finally:assets.close()

if __name__=='__main__':main()
