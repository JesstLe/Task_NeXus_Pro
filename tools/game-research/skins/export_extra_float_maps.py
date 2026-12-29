import json,sys,numpy as np
from pathlib import Path
import test_server_stars as t
import render_test_stars as r
from UnityPy.enums import TextureFormat
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins';r.OUT=OUT;d=json.loads((OUT/'assets.json').read_text('utf8'));t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;records,context=t.index();assets=r.Assets(context);rows=[]
try:
    for key,material in d['materials'].items():
        if material['name'] not in ['wp_chainsword_bingjian_01_ui','fx_wp_chainsword_bingjian_044_ui']:continue
        bundle,pid=key.split('#');obj=assets.open(bundle).objects[int(pid)];tree=obj.read_typetree(check_read=True)
        for role,record in tree['m_SavedProperties']['m_TexEnvs']:
            if role!='_BlendShapePosTex':continue
            rb,ro=assets.resolve(bundle,record['m_Texture']);tex=ro.read();stream=tex.m_StreamData
            if stream.path:
                audit=assets.audit(rb);node=next(n for n in audit['nodes'] if n['name'].lower()==Path(stream.path).name.lower());t.st.SOURCE=Path(audit['source']);t.st.OUT=OUT/'float-blocks'/rb.split('/')[-1];raw=t.st.ranges_to_bytes(audit,[(node['offset']+stream.offset,stream.size)],str(ro.path_id))[0]
            else:raw=tex.image_data
            fmt=TextureFormat(tex.m_TextureFormat).name;dtype='<f2' if 'Half' in fmt else '<f4';channels={'RGBAFloat':4,'RGBAHalf':4,'RGFloat':2,'RGHalf':2,'RFloat':1,'RHalf':1}[fmt];size=tex.m_Width*tex.m_Height*channels;arr=np.frombuffer(raw,dtype=dtype,count=size).reshape(tex.m_Height,tex.m_Width,channels).astype(np.float32);target=OUT/(str(ro.path_id)+'-positions.npy');np.save(target,arr);rows.append({'material':key,'name':material['name'],'texture':rb+'#'+str(ro.path_id),'file':str(target),'format':fmt,'shape':list(arr.shape),'min':arr.min(axis=(0,1)).tolist(),'max':arr.max(axis=(0,1)).tolist()})
    (OUT/'float-maps.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8');print(json.dumps(rows,ensure_ascii=False))
finally:
    for reader,file in assets.files.values():reader.close()
