"""Bounded follow-up: battle assets and star candidates, no dependency auto-load."""
import collections, hashlib, json, re
from pathlib import Path
import star_assets as sa
import shared_textures as shared
import skin_probe as sp
import export_assets as ea
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment

OUT=sp.OUT/'continuation'
OUT.mkdir(parents=True,exist_ok=True)

def blocked(*a,**k):raise ValueError('Automatic dependency loading disabled')

def run():
    sa.index()
    paths=json.loads((sp.OUT/'candidate-paths.json').read_text('utf-8'))
    stars=json.loads((sa.OUT/'candidate-paths.json').read_text('utf-8'))
    selected={x['path']:x for x in paths if 'bingjian' in x['path'] and
        ('/battle/male_chainsword/' in x['path'] or '/animclipadapter/' in x['path'])}
    for x in stars:
        p=x['path']
        if ('lanmeng' in p and 'weiba' in p and p.endswith(('.fbx','.prefab'))) or ('/weapon_total/punch/' in p and p.endswith('.mat')):
            selected[p]=x
    groups=collections.defaultdict(list)
    for x in selected.values():groups[x['bundle']].append(x['path'])
    result={'scope':list(selected),'bundles':[],'objects':[],'failures':[]}
    old,oldfind=SerializedFile.load_dependencies,Environment.find_file
    SerializedFile.load_dependencies=blocked;Environment.find_file=blocked
    try:
        for bundle,logical_paths in groups.items():
            reader=None
            try:
                shared.BUNDLE=bundle;shared.TARGETS=logical_paths
                shared.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle
                shared.OUT=OUT/'directories'/bundle.split('/')[-1]
                audit=shared.directory();node=next(n for n in audit['nodes'] if n['flags']==4)
                reader=sa.LazyCab(audit,node);env=UnityPy.load(reader)
                ab=next(o for o in env.file.objects.values() if o.type.name=='AssetBundle').read_typetree()
                entries=dict(ab['m_Container']);seeds=collections.defaultdict(list)
                for path in logical_paths:
                    e=entries[path]
                    for ref in [e['asset']]+ab['m_PreloadTable'][e['preloadIndex']:e['preloadIndex']+e['preloadSize']]:
                        if ref['m_FileID']==0 and ref['m_PathID']:seeds[ref['m_PathID']].append(path)
                for pid,sources in seeds.items():
                    o=env.file.objects[pid]
                    if o.type.name not in ['GameObject','Material','MonoBehaviour','AnimationClip','ParticleSystem','ParticleSystemRenderer','MeshRenderer','SkinnedMeshRenderer','MeshFilter','Transform']:continue
                    row={'bundle':bundle,'cab':node['name'],'path_id':str(pid),'type':o.type.name,'sources':sorted(set(sources)),
                         'offset':o.byte_start,'bytes':o.byte_size,'externals':[e.path for e in env.file.externals]}
                    try:
                        tree=o.read_typetree(check_read=True);row['name']=tree.get('m_Name')
                        out=OUT/'objects'/bundle.split('/')[-1]/(str(pid)+'.json');ea.save_json(out,tree)
                        row['json']=str(out.relative_to(OUT))
                        if o.type.name=='Material':
                            row.update(shader=tree['m_Shader'],keywords=tree.get('m_ShaderKeywords',''),properties=[next(iter(v)) if isinstance(v,dict) else v[0] for v in tree['m_SavedProperties']['m_Colors']])
                        row['raw_sha256']=hashlib.sha256(o.get_raw_data()).hexdigest()
                    except Exception as e:
                        row['parse_error']=str(e);raw=o.get_raw_data();row['raw_sha256']=hashlib.sha256(raw).hexdigest()
                        out=OUT/'objects'/bundle.split('/')[-1]/(str(pid)+'.bin');out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw);row['raw']=str(out.relative_to(OUT))
                    result['objects'].append(row)
                result['bundles'].append({'bundle':bundle,'source_sha256':audit['source_sha256'],'decoded_work_bytes':reader.total_decoded,'blocks':list(reader.used.values())})
                print(json.dumps({'bundle':bundle,'objects':len(seeds)}),flush=True)
            except Exception as e:result['failures'].append({'bundle':bundle,'paths':logical_paths,'error':str(e)})
            finally:
                if reader:reader.close()
                (OUT/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    finally:SerializedFile.load_dependencies=old;Environment.find_file=oldfind
    print(json.dumps({'paths':len(selected),'bundles':len(result['bundles']),'objects':len(result['objects']),'failures':result['failures']}))

if __name__=='__main__':run()
