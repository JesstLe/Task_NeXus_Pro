"""Prepare validated source graphs for Blender feature reconstruction."""
import json,sys,zlib,math,collections
from pathlib import Path
import numpy as np
import render_test_stars as r
import test_server_stars as t
OUT=t.OUT/'blender/source/features'

class Graph:
    def __init__(self,data):
        self.data=data;self.objects=data['objects'];self.transforms={pid:v['tree'] for pid,v in self.objects.items() if v['type']=='Transform'}
        self.bygo={str(v['m_GameObject']['m_PathID']):pid for pid,v in self.transforms.items()};self.world={};self.paths={}
    def matrix(self,pid):
        pid=str(pid)
        if pid not in self.world:
            tr=self.transforms[pid];parent=str(tr['m_Father']['m_PathID'])
            self.world[pid]=(self.matrix(parent) if parent in self.transforms else np.eye(4))@r.trs(tr)
        return self.world[pid]
    def path(self,pid):
        pid=str(pid)
        if pid not in self.paths:
            tr=self.transforms[pid];parent=str(tr['m_Father']['m_PathID']);name=self.objects[str(tr['m_GameObject']['m_PathID'])]['tree']['m_Name']
            self.paths[pid]=(self.path(parent)+'/' if parent in self.transforms else '')+name
        return self.paths[pid]
    def transform_of(self,tree):return self.bygo[str(tree['m_GameObject']['m_PathID'])]
    def name(self,tree):return self.objects[str(tree['m_GameObject']['m_PathID'])]['tree']['m_Name']

def main():
    sys.stdout.reconfigure(encoding='utf-8');t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
    original=json.loads((OUT/'feature-assets.json').read_text('utf-8'));assets=r.Assets(None)
    out={'prefabs':[],'materials':original['materials'],'textures':original['textures'],'meshes':original['meshes'],'hair_configs':[]}
    def resolve(bundle,pointer):
        if not pointer or not pointer['m_PathID']:return None
        rb,obj=assets.resolve(bundle,pointer);return rb+'#'+str(obj.path_id)
    try:
        for row in original['prefabs']:
            raw=json.loads((OUT/row['file']).read_text('utf-8'));g=Graph(raw);bundle=row['bundle'];name=Path(row['path']).stem
            kind='weapon' if 'saiboss' in name else 'hair' if 'hair' in name else 'hero'
            prefab={'name':name,'kind':kind,'path':row['path'],'bundle':bundle,'transforms':{},'renderers':[],'particles':[],'components':{},'clips':{}}
            for pid,tr in g.transforms.items():
                prefab['transforms'][pid]={'name':g.name(tr),'path':g.path(pid),'parent':str(tr['m_Father']['m_PathID']),'position':list(tr['m_LocalPosition'].values()),'rotation':[tr['m_LocalRotation'][k] for k in 'xyzw'],'scale':list(tr['m_LocalScale'].values()),'matrix':g.matrix(pid).tolist()}
            for pid,v in raw['objects'].items():
                tree=v['tree'];typ=v['type']
                if typ=='MonoBehaviour':prefab['components'][pid]=tree
                elif typ=='AnimationClip':prefab['clips'][pid]=tree
                elif typ=='ParticleSystem':prefab['particles'].append({'id':pid,'transform':g.transform_of(tree),'name':g.name(tree),'tree':tree})
                elif typ in ['MeshRenderer','SkinnedMeshRenderer','ParticleSystemRenderer']:
                    transform=g.transform_of(tree);go=raw['objects'][str(tree['m_GameObject']['m_PathID'])]['tree'];meshptr=tree.get('m_Mesh')
                    if typ=='MeshRenderer':
                        mf=next((raw['objects'].get(str(c['component']['m_PathID'])) for c in go['m_Component'] if raw['objects'].get(str(c['component']['m_PathID']),{}).get('type')=='MeshFilter'),None)
                        meshptr=mf['tree']['m_Mesh'] if mf else None
                    part={'id':pid,'name':go['m_Name'],'transform':transform,'type':typ,'active':bool(go['m_IsActive']),'mesh':resolve(bundle,meshptr),'materials':[resolve(bundle,p) for p in tree['m_Materials']],'tree':tree}
                    part['matrix']=g.matrix(transform).tolist()
                    if typ=='SkinnedMeshRenderer' and part['mesh']:
                        mesh=original['meshes'][part['mesh']];positions=np.array(mesh['vertices'],dtype=float);positions[:,0]*=-1
                        if mesh.get('bone_weights') and tree.get('m_Bones') and mesh.get('bindposes'):
                            ids=np.array(mesh['bone_indices'],dtype=int);weights=np.array(mesh['bone_weights'],dtype=float)
                            bones=[str(p['m_PathID']) for p in tree['m_Bones']];bind=np.array([[[m['e'+str(i)+str(j)] for j in range(4)] for i in range(4)] for m in mesh['bindposes']])
                            matrices=np.array([g.matrix(b) for b in bones])@bind
                            homo=np.c_[positions,np.ones(len(positions))]
                            posed=np.einsum('vwij,vj,vw->vi',matrices[ids],homo,weights)[:,:3]
                        else:posed=(np.c_[positions,np.ones(len(positions))]@g.matrix(transform).T)[:,:3]
                        part['source_posed_bounds']=[posed.min(axis=0).tolist(),posed.max(axis=0).tolist()]
                    prefab['renderers'].append(part)
            out['prefabs'].append(prefab)
            print(json.dumps({'prefab':name,'lod0_meshes':[{k:v for k,v in p.items() if k in ['name','source_posed_bounds']} for p in prefab['renderers'] if p['type']=='SkinnedMeshRenderer' and '_L' not in p['name']]},ensure_ascii=False),flush=True)
        for i in range(1,17):out['hair_configs'].append(json.loads((OUT.parent/'hair-configs'/('hair_custom_data_%02d.json'%i)).read_text('utf-8')))
        (OUT/'runtime-source.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),'utf-8')
        print(json.dumps({'prefabs':len(out['prefabs']),'bytes':(OUT/'runtime-source.json').stat().st_size}))
    finally:
        for reader,file in assets.files.values():reader.close()

if __name__=='__main__':main()
