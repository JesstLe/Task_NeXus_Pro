"""Derive static textured previews from explicit current-test prefabs, read-only."""
import base64
import collections
import json
import math
from pathlib import Path
import re
import sys
import numpy as np
import test_server_stars as t
import export_assets as ea
from build_preview import read_obj
from UnityPy.export.Texture2DConverter import parse_image_data

OUT=t.OUT/'renders'
ROLES={'_MainTex','_BaseMap','_SpecGlossMap','_BumpMap','_NormalBentMap','_EmissionMap','_EmissionLightTex','_HairTex','_MaskTex'}


def trs(tree):
    p,s,q=tree['m_LocalPosition'],tree['m_LocalScale'],tree['m_LocalRotation']
    x,y,z,w=[q[k] for k in 'xyzw'];norm=math.sqrt(x*x+y*y+z*z+w*w);x,y,z,w=[v/norm for v in [x,y,z,w]]
    mat=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),p['x']],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),p['y']],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),p['z']],[0,0,0,1.]])
    mat[:3,:3]=mat[:3,:3]@np.diag([s[k] for k in 'xyz']);return mat


class Assets:
    def __init__(self,context):
        self.context=context;self.audits={};self.cabs={};self.files={};self.deps=set();self.textures={};self.materials={};self.failures=[];self.meshes={}
        for p in (t.OUT/'directories').glob('*/directory-audit.json'):
            a=json.loads(p.read_text('utf-8'));self.register(a)

    def register(self,a):
        self.audits[a['bundle']]=a
        for n in a['nodes']:
            if n['flags']==4:self.cabs[n['name'].lower()]=a['bundle']

    def audit(self,b):
        if b not in self.audits:self.register(t.directory(b,self.context))
        a=self.audits[b];s=Path(a['source']).stat();assert (s.st_size,s.st_mtime_ns)==(a['source_bytes'],a['source_mtime_ns']);return a

    def open(self,b):
        if b not in self.files:
            a=self.audit(b);n=next(x for x in a['nodes'] if x['flags']==4);reader=t.sa.LazyCab(a,n);file=t.UnityPy.load(reader).file
            self.files[b]=(reader,file)
            ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
            self.deps.update(ab['m_Dependencies'])
        return self.files[b][1]

    def resolve(self,b,pointer):
        if not pointer['m_PathID']:return None
        file=self.open(b)
        if pointer['m_FileID']:
            cab=file.externals[pointer['m_FileID']-1].path.split('/')[-1].lower()
            if cab not in self.cabs:
                for dep in sorted(self.deps,key=lambda v:(not v.startswith('c/o/common_character'),v)):
                    if dep not in self.audits:self.audit(dep)
                    if cab in self.cabs:break
            if cab not in self.cabs:raise ValueError('Declared CAB not located: '+cab)
            b=self.cabs[cab];file=self.open(b)
        return b,file.objects[pointer['m_PathID']]

    def texture(self,b,obj):
        key=b+'#'+str(obj.path_id)
        if key in self.textures:return key
        assert obj.type.name=='Texture2D'
        tex=obj.read();stream=tex.m_StreamData
        if stream.path:
            a=self.audit(b);node=next(n for n in a['nodes'] if n['name'].lower()==Path(stream.path).name.lower())
            t.st.SOURCE=Path(a['source']);t.st.OUT=OUT/'texture-blocks'/b.split('/')[-1]
            payload=t.st.ranges_to_bytes(a,[(node['offset']+stream.offset,stream.size)],str(obj.path_id))[0]
            image=parse_image_data(payload,tex.m_Width,tex.m_Height,tex.m_TextureFormat,obj.assets_file.version,obj.assets_file.target_platform,getattr(tex,'m_PlatformBlob',None))
        else:image=tex.image
        size=image.size
        if max(size)>2048:image.thumbnail((2048,2048))
        dest=OUT/'textures'/('t'+str(len(self.textures))+'.png');dest.parent.mkdir(parents=True,exist_ok=True);image.save(dest)
        self.textures[key]={'name':tex.m_Name,'file':str(dest.relative_to(OUT)),'bundle':b,'path_id':str(obj.path_id),'source_dimensions':size,'preview_dimensions':image.size,'sha256':t.sha(dest.read_bytes())}
        return key

    def material(self,b,obj):
        key=b+'#'+str(obj.path_id)
        if key in self.materials:return key
        tree=obj.read_typetree(check_read=True);props=tree['m_SavedProperties'];textures={}
        for role,binding in props['m_TexEnvs']:
            if role not in ROLES or not binding['m_Texture']['m_PathID']:continue
            rb,ro=self.resolve(b,binding['m_Texture'])
            try:textures[role]=self.texture(rb,ro)
            except Exception as e:self.failures.append({'material':tree['m_Name'],'role':role,'error':str(e)})
        self.materials[key]={'name':tree['m_Name'],'floats':dict(props['m_Floats']),'colors':{k:[v[c] for c in 'rgba'] for k,v in props['m_Colors']},'textures':textures,'keywords':tree.get('m_ShaderKeywords',tree.get('m_ValidKeywords',[]))}
        return key

    def mesh(self,b,obj):
        key=b+'#'+str(obj.path_id)
        if key not in self.meshes:
            dest=OUT/'meshes'/(str(obj.path_id)+'.obj');dest.parent.mkdir(parents=True,exist_ok=True)
            tree=obj.read_typetree(check_read=True);meta=ea.mesh_export(obj,tree,dest);data=read_obj(dest)
            self.meshes[key]={'name':tree['m_Name'],'data':data,'source':{'bundle':b,'path_id':str(obj.path_id),'source_sha256':self.audits[b]['source_sha256'],'object_sha256':t.sha(obj.get_raw_data()),'geometry':meta}}
        return key

    def prefab(self,b,suffix,mode='static'):
        file=self.open(b);ab=next(o for o in file.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
        logical,entry=next((p,v) for p,v in ab['m_Container'] if p.endswith('/'+suffix))
        refs=ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
        objects={p['m_PathID']:file.objects[p['m_PathID']] for p in refs if not p['m_FileID'] and p['m_PathID'] in file.objects}
        transforms={pid:o.read_typetree(check_read=True) for pid,o in objects.items() if o.type.name=='Transform'}
        bygo={tr['m_GameObject']['m_PathID']:pid for pid,tr in transforms.items()};world={}
        def matrix(pid):
            if pid not in world:
                tr=transforms[pid];parent=tr['m_Father']['m_PathID'];world[pid]=(matrix(parent) if parent in transforms else np.eye(4))@trs(tr)
            return world[pid]
        mirror=np.diag([-1.,1,1,1]);parts=[]
        for pid,obj in objects.items():
            if obj.type.name not in ['SkinnedMeshRenderer','MeshRenderer']:continue
            rt=obj.read_typetree(check_read=True);go=file.objects[rt['m_GameObject']['m_PathID']].read_typetree(check_read=True);name=go['m_Name']
            if re.search(r'_L[123]$',name,re.I) or not go['m_IsActive'] or not rt.get('m_Enabled',True) or not rt['m_Materials']:continue
            if mode=='static' and (name.startswith('fx_') or name in ['cloth01_sim','body05_01','body04','body07','fx_hair02']):continue
            # Alternative shells and texture-only animation layers need custom game state;
            # retain the static source body, never stack mutually exclusive shells.
            if obj.type.name=='MeshRenderer':
                mf=next(file.objects[c['component']['m_PathID']] for c in go['m_Component'] if file.objects[c['component']['m_PathID']].type.name=='MeshFilter')
                meshptr=mf.read_typetree(check_read=True)['m_Mesh']
            else:meshptr=rt['m_Mesh']
            rb,ro=self.resolve(b,meshptr);mk=self.mesh(rb,ro);mb,mo=self.resolve(b,rt['m_Materials'][0]);matkey=self.material(mb,mo)
            if mode=='static' and '_MainTex' not in self.materials[matkey]['textures']:
                self.failures.append({'component':name,'reason':'No verified diffuse texture; excluded from static textured pass'});continue
            mat=mirror@matrix(bygo[rt['m_GameObject']['m_PathID']])@mirror
            parts.append({'name':name,'mesh':mk,'material':matkey,'matrix':mat.T.flatten().tolist()})
        return {'source_prefab':logical,'parts':parts}

    def close(self):
        stats=[]
        for b,(reader,file) in self.files.items():
            self.audit(b);stats.append({'bundle':b,'source_sha256':self.audits[b]['source_sha256'],'decoded_bytes':reader.total_decoded});reader.close()
        ea.save_json(OUT/'read-audit.json',{'bundles':stats,'failures':self.failures})


def build():
    sys.stdout.reconfigure(encoding='utf-8');OUT.mkdir(parents=True,exist_ok=True)
    records,context=t.index();t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    assets=Assets(context)
    try:
        body=assets.prefab('7/c/7c4474c5e6049afa','ch_f_japan_yaodaoji_lv_ss2.prefab')
        hair=assets.prefab('7/c/7c4474c5e6049afa','ch_f_japan_yaodaoji_hair_lv_s16.prefab')
        weapon=assets.prefab('7/4/7447ef56f7a17dc4','wp_blade_saiboss.prefab')
        models=[{'name':'妖刀姬 ss2 资源预览','parts':body['parts']+hair['parts']},{'name':'阔刀 saiboss 资源预览','parts':weapon['parts']}]
        for m in models:
            verts=[]
            for part in m['parts']:
                xyz=assets.meshes[part['mesh']]['data']['vertices'];matrix=np.array(part['matrix']).reshape((4,4)).T
                v=np.c_[np.array(xyz),np.ones(len(xyz))]@matrix.T;verts.extend(v[:,:3].tolist())
            assert verts
            m['bounds']=[np.min(verts,axis=0).tolist(),np.max(verts,axis=0).tolist()]
        payload={'models':models,'meshes':{k:v['data'] for k,v in assets.meshes.items()},'materials':assets.materials,'images':{k:'data:image/png;base64,'+base64.b64encode((OUT/v['file']).read_bytes()).decode() for k,v in assets.textures.items()}}
        ea.save_json(OUT/'model-evidence.json',{'models':models,'meshes':{k:v['source'] for k,v in assets.meshes.items()},'textures':assets.textures,'limits':['Static prefab-derived geometry and source texture bindings only.','Custom star mutations, game face customization, translucent shells, numeric decals and particle effects are not reproduced.','ss2/saiboss association to named skins remains a candidate because business config points to placeholders.']})
        template=Path(__file__).with_name('test_star_render.html').read_text('utf-8')
        js=json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
        (OUT/'preview.html').write_text(template.replace('/* MODEL_DATA */',js),'utf-8')
        print(json.dumps({'models':[(m['name'],len(m['parts']),m['bounds']) for m in models],'meshes':len(assets.meshes),'textures':len(assets.textures),'failures':assets.failures},ensure_ascii=False),flush=True)
    finally:assets.close()


if __name__=='__main__':build()
