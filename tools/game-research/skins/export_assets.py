"""Export explicitly selected CAB skin resources and their local preload dependencies.

No game methods are executed. Every object retains its source identity and offsets.
"""
from __future__ import annotations
import argparse
import collections
import gc
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import skin_probe as sp
import UnityPy
from UnityPy.helpers.MeshHelper import MeshHandler
from UnityPy.helpers.PackedBitVector import unpack_floats, unpack_ints

OUT = sp.OUT / 'export'


def safe(value):
    if isinstance(value, (bytes,bytearray)):
        return {'bytes':len(value),'sha256':hashlib.sha256(value).hexdigest()}
    if isinstance(value, dict): return {str(k):safe(v) for k,v in value.items()}
    if isinstance(value, (tuple,list)): return [safe(x) for x in value]
    return value


def save_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(safe(value),ensure_ascii=True,indent=2),encoding='utf-8')


def pointers(value, prefix=''):
    if isinstance(value,dict):
        if set(('m_FileID','m_PathID')) <= set(value):
            if value['m_PathID']:
                yield {'field':prefix,**value}
        else:
            for k,v in value.items(): yield from pointers(v, f'{prefix}/{k}')
    elif isinstance(value,(list,tuple)):
        for i,v in enumerate(value): yield from pointers(v,f'{prefix}/{i}')


def mesh_export(obj, tree, destination, stream_bytes=None, include_channels=False):
    mesh=obj.read()
    if stream_bytes is not None:
        if not mesh.m_StreamData or len(stream_bytes)!=mesh.m_StreamData.size:
            raise ValueError('Explicit mesh stream size mismatch')
        mesh.m_VertexData.m_DataSize=stream_bytes
        mesh.m_StreamData.path=''
    # This client omits the legacy compressed color field. Never infer geometry:
    # only disable a missing optional color stream when compression is absent.
    handler=MeshHandler(mesh)
    compressed=tree['m_CompressedMesh']
    split_xyz=all(compressed.get(k,{}).get('m_NumItems',0)>0 for k in ('m_Vertices','m_VerticesY','m_VerticesZ'))
    custom_note=None
    if split_xyz:
        cp=mesh.m_CompressedMesh
        n=cp.m_Vertices.m_NumItems
        if cp.m_VerticesY.m_NumItems!=n or cp.m_VerticesZ.m_NumItems!=n or tree['m_VertexData']['m_VertexCount']!=0:
            raise ValueError('Unsupported split-axis mesh counts')
        xyz=[list(unpack_floats(getattr(cp,k))) for k in ('m_Vertices','m_VerticesY','m_VerticesZ')]
        handler.m_Vertices=list(zip(*xyz));handler.m_VertexCount=n
        handler.m_IndexBuffer=list(unpack_ints(cp.m_Triangles));handler.m_Use16BitIndices=tree['m_IndexFormat']==0
        if cp.m_UV.m_NumItems>=n*2:
            handler.m_UV0=list(unpack_floats(cp.m_UV,0,n*2,shape=(2,)))
        # Independent geometry check against the serialized mesh AABB.
        for axis,key in enumerate(('x','y','z')):
            values=xyz[axis];center=tree['m_LocalAABB']['m_Center'][key];extent=tree['m_LocalAABB']['m_Extent'][key]
            packed=compressed[('m_Vertices','m_VerticesY','m_VerticesZ')[axis]]
            tolerance=max(0.0001,packed['m_Range']/max(1,2**packed['m_BitSize']-1)*3)
            if abs(min(values)-(center-extent))>tolerance or abs(max(values)-(center+extent))>tolerance:
                raise ValueError('Split-axis geometry disagrees with serialized AABB')
        custom_note='Separate packed X/Y/Z streams decoded and AABB-validated; custom compressed normals omitted.'
    else:
        if not hasattr(mesh.m_CompressedMesh,'m_Colors'):
            if tree['m_MeshCompression'] != 0 or any(v.get('m_NumItems',0) for v in compressed.values() if isinstance(v,dict)):
                raise ValueError('Unsupported custom compressed mesh; no guessed export')
            mesh.m_CompressedMesh.m_Colors=None
        handler.process()
    vertices=handler.m_Vertices or []
    normals=handler.m_Normals or []
    uv=handler.m_UV0 or []
    groups=handler.get_triangles()
    if not vertices or not all(math.isfinite(c) for v in vertices for c in v):
        raise ValueError('Missing/nonfinite vertices')
    if any(i<0 or i>=len(vertices) for group in groups for face in group for i in face):
        raise ValueError('Triangle index out of bounds')
    lines=['# Exported from decoded Unity Mesh; local bind-pose coordinates.\n',f'o mesh_{obj.path_id}\n']
    lines += [f'v {-v[0]:.9g} {v[1]:.9g} {v[2]:.9g}\n' for v in vertices]
    lines += [f'vt {v[0]:.9g} {v[1]:.9g}\n' for v in uv]
    lines += [f'vn {-v[0]:.9g} {v[1]:.9g} {v[2]:.9g}\n' for v in normals]
    has_uv=len(uv)==len(vertices);has_n=len(normals)==len(vertices)
    def idx(i):
        i+=1
        return f'{i}/{i}/{i}' if has_uv and has_n else f'{i}/{i}' if has_uv else f'{i}//{i}' if has_n else str(i)
    for group_index,group in enumerate(groups):
        lines.append(f'g submesh_{group_index}\n')
        for a,b,c in group:lines.append(f'f {idx(c)} {idx(b)} {idx(a)}\n')
    destination.write_text(''.join(lines),encoding='utf-8')
    result={'vertices':len(vertices),'triangles':sum(map(len,groups)),'submeshes':len(groups),
            'uv0':has_uv,'normals':has_n,'coordinate_conversion':'Unity left-handed x negated; triangle winding reversed',
            'custom_geometry_note':custom_note,
            'bounds':[[min(v[i] for v in vertices),max(v[i] for v in vertices)] for i in range(3)]}
    if include_channels:
        result['channels']={key:getattr(handler,source,None) for key,source in [('colors','m_Colors'),('uv1','m_UV1'),('uv2','m_UV2'),('bone_indices','m_BoneIndices'),('bone_weights','m_BoneWeights'),('tangents','m_Tangents')]}
        result['channels']['bindposes']=tree.get('m_BindPose',[])
    return result


def export_bundle(folder, pattern):
    audit=json.loads((folder/'block-audit.json').read_text('utf-8'))
    source=audit['source']; bundle=audit['index_record']['bundle']
    cab=next(folder/x['name'] for x in audit['nodes'] if x['flags']==4)
    env=UnityPy.load(str(cab))
    objects={obj.path_id:obj for obj in env.objects}
    assets=env.file
    externals=[x.path for x in assets.externals]
    at=next(o for o in objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True)
    selected=collections.defaultdict(set)
    external_seeds=[]
    for logical,entry in at['m_Container']:
        if not pattern.search(logical):continue
        refs=[entry['asset']]+at['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']]
        for ref in refs:
            if ref['m_PathID']==0:continue
            if ref['m_FileID']==0:selected[ref['m_PathID']].add(logical)
            else:external_seeds.append({'source_path':logical,**ref,'external':externals[ref['m_FileID']-1]})
    rows=[]
    for pid,paths in selected.items():
        obj=objects.get(pid)
        if not obj:raise ValueError('Preload local object missing')
        kind=obj.type.name
        if kind in {'MonoScript','Shader'}:continue
        row={'bundle':bundle,'source':source,'source_sha256':audit['source_sha256'],'cab':cab.name,
             'path_id':str(pid),'object_offset':hex(obj.byte_start),'object_bytes':obj.byte_size,
             'type':kind,'source_paths':sorted(paths),'exports':{},'dependencies':[]}
        try:
            tree=obj.read_typetree(check_read=True)
            name=tree.get('m_Name') or kind
            row['name']=name
            stem=re.sub(r'[^a-zA-Z0-9_.@-]+','_',name)[:110]+'__'+str(pid)
            subfolder=Path(folder.name)/kind
            base=OUT/subfolder/stem;base.parent.mkdir(parents=True,exist_ok=True)
            for ref in pointers(tree):
                if ref['m_FileID']:
                    ref['external']=externals[ref['m_FileID']-1]
                else:ref['external']=cab.name
                ref['m_PathID']=str(ref['m_PathID'])
                row['dependencies'].append(ref)
            json_path=base.with_suffix(base.suffix+'.json')
            save_json(json_path,{'identity':{k:v for k,v in row.items() if k not in {'exports','dependencies'}},'tree':tree})
            row['exports']['json']=json_path.relative_to(OUT).as_posix()
            if kind=='Mesh':
                dest=base.with_suffix(base.suffix+'.obj')
                row['mesh']=mesh_export(obj,tree,dest)
                row['exports']['obj']=dest.relative_to(OUT).as_posix()
            elif kind=='Texture2D':
                dest=base.with_suffix(base.suffix+'.png')
                img=obj.read().image;img.save(dest)
                row['image']={'width':img.width,'height':img.height,'format':tree['m_TextureFormat'],'stream':tree.get('m_StreamData')}
                row['exports']['png']=dest.relative_to(OUT).as_posix()
            if kind in {'Mesh','AnimationClip','MonoBehaviour','ParticleSystem','ParticleSystemRenderer'}:
                dest=base.with_suffix(base.suffix+'.bin');raw=obj.get_raw_data();dest.write_bytes(raw)
                row['exports']['raw']=dest.relative_to(OUT).as_posix()
                row['raw_sha256']=hashlib.sha256(raw).hexdigest()
            row['status']='exported'
        except Exception as exc:
            row['status']='partial_or_failed';row['error']=f'{type(exc).__name__}: {exc}'
            raw=obj.get_raw_data();subfolder=Path(folder.name)/kind;dest=OUT/subfolder/(str(pid)+'.bin')
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
            row['exports']['raw']=dest.relative_to(OUT).as_posix();row['raw_sha256']=hashlib.sha256(raw).hexdigest()
        rows.append(row)
    save_json(OUT/f'{folder.name}-dependencies.json',{'bundle':bundle,'cab':cab.name,'externals':externals,
              'bundle_dependencies':at['m_Dependencies'],'external_preloads':external_seeds})
    del env,assets,objects
    gc.collect()
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',action='append',required=True)
    p.add_argument('--pattern',default=r'chainsword.*(?:bingjian|zhulong)');a=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    records=[]
    for folder in a.folder:
        rows=export_bundle(sp.OUT/folder,re.compile(a.pattern,re.I));records+=rows
        print(json.dumps({'folder':folder,'objects':len(rows),'types':collections.Counter(x['type'] for x in rows),
                         'errors':collections.Counter(x.get('error') for x in rows if x.get('error'))}),flush=True)
    save_json(OUT/'manifest.json',records)
    save_json(OUT/'summary.json',{'objects':len(records),'types':collections.Counter(x['type'] for x in records),
              'exports':collections.Counter(ext for x in records for ext in x['exports']),
              'failures':[{'cab':x['cab'],'path_id':x['path_id'],'error':x['error']} for x in records if x.get('error')]})


if __name__=='__main__':main()
