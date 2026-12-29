"""Resolve hood/FX dependencies read-only; export only explicit referenced objects."""
import collections
import hashlib
import json
from pathlib import Path
import skin_probe as sp
import shared_textures as st
import star_assets as sa
import export_assets as ea
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment
from UnityPy.export.Texture2DConverter import parse_image_data

OUT=sp.OUT/'yunqing/preview-assets'
FX='5/c/5c851bafca6c83f7'
HOOD='d/6/d639b8d5a09b6687'
CORE='a/c/ac415d1ddc0a1ff2'


def blocked(*a,**k):
    raise ValueError('Automatic dependency resolution disabled')


class Resources:
    def __init__(self):
        self.audits={}
        self.cabs={}
        self.loaded={}
        self.records={}
        for p in sp.OUT.rglob('directory-audit.json'):
            a=json.loads(p.read_text('utf-8'))
            if 'bundle' not in a:continue
            self.audits[a['bundle']]=a
            for n in a['nodes']:
                if n['flags']==4:self.cabs[n['name'].lower()]=a['bundle']

    def open(self,bundle):
        if bundle in self.loaded:return self.loaded[bundle][1]
        a=self.audits[bundle];stat=Path(a['source']).stat()
        assert (stat.st_size,stat.st_mtime_ns)==(a['source_bytes'],a['source_mtime_ns'])
        n=next(n for n in a['nodes'] if n['flags']==4)
        reader=sa.LazyCab(a,n);env=UnityPy.load(reader)
        self.loaded[bundle]=(reader,env.file)
        return env.file

    def resolve(self,bundle,ptr):
        if not ptr['m_PathID']:return None
        if ptr['m_FileID']:
            file=self.open(bundle)
            cab=file.externals[ptr['m_FileID']-1].path.split('/')[-1].lower()
            bundle=self.cabs[cab]
        file=self.open(bundle)
        return bundle,file.objects[ptr['m_PathID']]

    def export(self,bundle,obj):
        key=bundle+'#'+str(obj.path_id)
        if key in self.records:return self.records[key]
        kind=obj.type.name;tree=obj.read_typetree(check_read=True)
        base=OUT/kind/(str(obj.path_id));base.parent.mkdir(parents=True,exist_ok=True)
        row={'key':key,'bundle':bundle,'path_id':str(obj.path_id),'type':kind,'name':tree.get('m_Name'),
             'source_sha256':self.audits[bundle]['source_sha256'],'object_offset':obj.byte_start,
             'object_bytes':obj.byte_size,'exports':{'json':str(base.with_suffix('.json').relative_to(OUT))}}
        ea.save_json(base.with_suffix('.json'),tree)
        if kind=='Mesh':
            row['geometry']=ea.mesh_export(obj,tree,base.with_suffix('.obj'))
            row['exports']['obj']=str(base.with_suffix('.obj').relative_to(OUT))
        if kind=='Texture2D':
            tex=obj.read();stream=tex.m_StreamData
            if stream.path:
                audit=self.audits[bundle];node=next(n for n in audit['nodes'] if n['name']==Path(stream.path).name)
                st.SOURCE=Path(audit['source']);st.OUT=OUT/'texture-blocks'/bundle.split('/')[-1]
                payload=st.ranges_to_bytes(audit,[(node['offset']+stream.offset,stream.size)],str(obj.path_id))[0]
                im=parse_image_data(payload,tex.m_Width,tex.m_Height,tex.m_TextureFormat,obj.assets_file.version,obj.assets_file.target_platform,getattr(tex,'m_PlatformBlob',None))
            else:im=tex.image
            im.save(base.with_suffix('.png'))
            row['exports']['png']=str(base.with_suffix('.png').relative_to(OUT));row['dimensions']=im.size
        self.records[key]=row
        return row

    def material(self,bundle,obj):
        row=self.export(bundle,obj);tree=obj.read_typetree(check_read=True);bindings={}
        for role,tex in tree['m_SavedProperties']['m_TexEnvs']:
            resolved=self.resolve(bundle,tex['m_Texture'])
            if not resolved:continue
            rb,ro=resolved;r=self.export(rb,ro)
            bindings[role]=r['key']
        row['texture_bindings']=bindings
        return row

    def close(self):
        audits=[]
        for bundle,(reader,file) in self.loaded.items():
            stat=Path(self.audits[bundle]['source']).stat()
            assert (stat.st_size,stat.st_mtime_ns)==(self.audits[bundle]['source_bytes'],self.audits[bundle]['source_mtime_ns'])
            audits.append({'bundle':bundle,'source_sha256':self.audits[bundle]['source_sha256'],
                           'decoded_work_bytes':reader.total_decoded,'blocks':list(reader.used.values())})
            reader.close()
        ea.save_json(OUT/'source-audit.json',audits)


def main():
    SerializedFile.load_dependencies=blocked;Environment.find_file=blocked
    sp.index();OUT.mkdir(exist_ok=True);resources=Resources()
    try:
        hood=resources.open(HOOD)
        for obj in hood.objects.values():
            if obj.type.name in ['Mesh','Material','Texture2D','Texture2DArray','Transform','GameObject','SkinnedMeshRenderer','MonoBehaviour']:
                if obj.type.name=='Material':resources.material(HOOD,obj)
                else:resources.export(HOOD,obj)
        # Preserve the source rig solely for the explicitly declared bone anchors.
        core=resources.open(CORE)
        for obj in core.objects.values():
            if obj.type.name in ['Transform','GameObject']:
                resources.export(CORE,obj)
        manifest=json.loads((sp.OUT/'yunqing/export/manifest.json').read_text('utf-8'))
        for row in manifest:
            if row['type'] not in ['Material','ParticleSystemRenderer','ParticleSystem']:continue
            if 'json' not in row['exports']:continue
            tree=json.loads((sp.OUT/'yunqing'/row['exports']['json']).read_text('utf-8'))
            if row['type']=='Material':
                obj=resources.open(FX).objects[int(row['path_id'])];resources.material(FX,obj)
            elif row['type']=='ParticleSystemRenderer':
                for ptr in tree['m_Materials']:
                    resolved=resources.resolve(FX,ptr)
                    if resolved:resources.material(*resolved)
                if tree['m_Mesh']['m_PathID']:
                    resources.export(*resources.resolve(FX,tree['m_Mesh']))
            else:
                shape=tree['ShapeModule']
                if shape['enabled'] and shape['type'] in [6,13,14] and shape['m_Mesh']['m_PathID']:
                    resources.export(*resources.resolve(FX,shape['m_Mesh']))
        ea.save_json(OUT/'manifest.json',list(resources.records.values()))
        print(json.dumps({'objects':len(resources.records),'types':dict(collections.Counter(r['type'] for r in resources.records.values())),
              'shape_meshes':[{'bundle':r['bundle'],'name':r['name'],'vertices':r['geometry']['vertices']} for r in resources.records.values() if r['type']=='Mesh']}))
    finally:resources.close()


if __name__=='__main__':main()
