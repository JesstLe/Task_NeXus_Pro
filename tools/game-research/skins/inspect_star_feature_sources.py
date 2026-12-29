"""Resolve missing star features from declared prefab callbacks and instances."""
import json,sys
from pathlib import Path
import render_test_stars as r
import test_server_stars as t

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out=t.OUT/'blender/source/features';out.mkdir(parents=True,exist_ok=True);r.OUT=out
    t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    records,context=t.index()
    assets=r.Assets(context);sources=[]
    roots=[('hero','7/c/7c4474c5e6049afa',[5509894170180584922]),('hair','7/c/7c4474c5e6049afa',[-669944093965866189,-4647128562266898783]),('weapon','7/4/7447ef56f7a17dc4',[1320979272732681602,3668637597501567375])]
    try:
        for kind,bundle,ids in roots:
            file=assets.open(bundle)
            for pid in ids:
                obj=file.objects[pid];tree=obj.read_typetree(check_read=True)
                target=out/(kind+'_'+str(pid)+'.json');target.write_text(json.dumps(tree,ensure_ascii=False,indent=2),'utf-8')
                loader=file.objects[tree['loader']['m_PathID']].read_typetree(check_read=True)
                sources.append({'kind':kind,'bundle':bundle,'id':pid,'type':obj.type.name,'tree':tree,'loader':loader})
        (out/'instances.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),'utf-8')
        print(json.dumps(sources,ensure_ascii=False))
        paths=[{'path':p['path'],'bundle':record['bundle']} for record in records for p in record['assets']]
        selected=[{'path':p['path'],'bundle':p['bundle']} for p in paths if ('yaodaoji_lv_ss2' in p['path'] and '/effect/' in p['path'] and p['path'].endswith('.prefab')) or 'fx_wp_balade_saiboss' in p['path'] or ('fx_ch_f_japan_yaodaoji_hair' in p['path'] and 's16' in p['path'])]
        (out/'feature-paths.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2),'utf-8')
        print('PATHS',json.dumps(selected,ensure_ascii=False))
    finally:assets.close()

if __name__=='__main__':main()
