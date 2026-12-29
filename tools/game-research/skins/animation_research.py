"""Read exported Unity trees; recover bingjian clip tracks and particle provenance.

No game process, assemblies, or installation files are executed or modified.
"""
from __future__ import annotations
import collections
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'artifacts/game-research/chain-sword-star'
EXPORT = BASE / 'export'
OUT = BASE / 'render-research/animations'

def read(path): return json.loads(path.read_text(encoding='utf8'))
def write(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')

def identity(row):
    return {k: row.get(k) for k in ['bundle','cab','path_id','object_offset','object_bytes','name','type','source_paths','raw_sha256','exports']}

def key(row): return row['cab'], str(row['path_id'])
def ptr(cab, p): return (cab, str(p.get('m_PathID', 0))) if p.get('m_FileID',0)==0 else None

def parse_stream(data, count):
    raw = struct.pack('<' + 'I'*len(data), *data)
    pos = 0
    curves = [[] for _ in range(count)]
    frames = []
    while pos < len(raw):
        off = pos
        time, n = struct.unpack_from('<fI', raw, pos); pos += 8
        assert n <= count
        ids = []
        for _ in range(n):
            idx,*coeff = struct.unpack_from('<I4f', raw, pos); pos+=20
            assert idx < count
            ids.append(idx)
            # Unity's negative sentinel is an initial value, not a playback frame.
            curves[idx].append({'time': time, 'coefficients': coeff, 'stream_byte_offset': hex(pos-20)})
        frames.append({'time': time if math.isfinite(time) else str(time), 'indices': ids, 'stream_byte_offset':hex(off)})
    assert pos == len(raw)
    return curves, frames

def sample_stream(curve, time):
    valid = [k for k in curve if k['time'] <= time]
    chosen = valid[-1] if valid else curve[0]
    a,b,c,d = chosen['coefficients']
    dt = max(0.0, time-chosen['time']) if chosen['time'] > -1e30 else 0
    return ((a*dt+b)*dt+c)*dt+d

def clip_decode(row, tree, node_hashes, properties):
    muscle = tree['m_MuscleClip']; data=muscle['m_Clip']['data']
    streamed=data['m_StreamedClip']; dense=data['m_DenseClip']; const=data['m_ConstantClip']['data']
    curves, frames=parse_stream(streamed['data'], streamed['curveCount'])
    nc=streamed['curveCount']; nd=dense['m_CurveCount']; total=nc+nd+len(const)
    assert len(dense['m_SampleArray'])==dense['m_FrameCount']*nd
    start=muscle['m_StartTime']; stop=muscle['m_StopTime']; rate=tree['m_SampleRate']
    times=[min(stop,start+i/rate) for i in range(math.ceil((stop-start)*rate)+1)]
    if times[-1] < stop: times.append(stop)
    def scalar_at(i,t):
        if i < nc: return sample_stream(curves[i],t)
        if i < nc+nd:
            f=min(dense['m_FrameCount']-1,max(0,round((t-dense['m_BeginTime'])*dense['m_SampleRate'])))
            return dense['m_SampleArray'][f*nd+i-nc]
        return const[i-nc-nd]
    tracks=[]; offset=0; checks=[]
    for binding in tree['m_ClipBindingConstant']['genericBindings']:
        is_transform=binding['typeID']==4
        attr=binding['attribute']; width=({1:3,2:4,3:3,4:3}.get(attr,1) if is_transform else 1)
        matches=[v for v in node_hashes.get(binding['path'],[]) if v['cab']==row['cab']]
        matches=[v for v in matches if set(v['source_paths']) & set(row['source_paths'])]
        dedup={ (v['transform_id'],v['relative_path']):v for v in matches }
        prop=({1:'localPosition',2:'localRotationQuaternion',3:'localScale',4:'localEulerAngles'}.get(attr) if is_transform else None)
        candidate=[]
        if not is_transform:
            candidate=sorted(p for p in properties if (zlib.crc32(p.encode())&0xfffffff)==(attr&0xfffffff))
            if len(candidate)==1:
                channel={4:'.r',5:'.g',6:'.b',7:'.a',8:''}.get(attr>>28,'[unknown-channel]')
                prop=candidate[0]+channel
        values=[[scalar_at(offset+j,t) for j in range(width)] for t in times]
        track={'binding':binding,'scalar_offset':offset,'width':width,'resolved_property':prop,'property_hash_candidates':candidate,'targets':list(dedup.values()),'values':values}
        track['stream_keys']=[curves[j] if j<nc else [] for j in range(offset,offset+width)]
        tracks.append(track)
        for j in range(width):
            declared=muscle['m_ValueArrayDelta'][offset+j]
            checks.append({'index':offset+j,'start_error':abs(values[0][j]-declared['m_Start']),'stop_error':abs(values[-1][j]-declared['m_Stop'])})
        offset+=width
    assert offset==total==len(muscle['m_ValueArrayDelta'])
    return {'identity':identity(row),'start':start,'stop':stop,'sample_rate':rate,'loop':muscle['m_LoopTime'],'times':times,'tracks':tracks,'stream_frames':frames,'curve_counts':{'stream':nc,'dense':nd,'constant':len(const),'total':total},'endpoint_checks':checks}

def main():
    manifest=read(EXPORT/'manifest.json')
    rows=[r for r in manifest if any('bingjian' in p for p in r.get('source_paths',[]))]
    parsed=[r for r in rows if 'json' in r.get('exports',{})]
    trees={key(r):read(EXPORT/r['exports']['json'])['tree'] for r in parsed}
    rowmap={key(r):r for r in rows}
    transforms={key(r):trees[key(r)] for r in parsed if r['type']=='Transform'}
    gos={key(r):trees[key(r)] for r in parsed if r['type']=='GameObject'}
    gotrans={ptr(cab,t['m_GameObject']):(cab,tid) for (cab,tid),t in transforms.items()}
    def path(k):
        t=transforms[k]; g=gos.get(ptr(k[0],t['m_GameObject']),{})
        own=g.get('m_Name', '?'); parent=ptr(k[0],t['m_Father'])
        return path(parent)+'/'+own if parent in transforms else own
    nodes=[]; node_hashes=collections.defaultdict(list)
    for k,t in transforms.items():
        go=gos[ptr(k[0],t['m_GameObject'])]; full=path(k)
        node={'cab':k[0],'transform_id':k[1],'gameobject_id':str(t['m_GameObject']['m_PathID']),'full_path':full,'source_paths':rowmap[k]['source_paths'],'active':go['m_IsActive'],'local_position':t['m_LocalPosition'],'local_rotation':t['m_LocalRotation'],'local_scale':t['m_LocalScale'],'parent_transform_id':str(t['m_Father']['m_PathID'])}
        nodes.append(node)
        parts=full.split('/')
        for i in range(len(parts)):
            rel='/'.join(parts[i:]); h=zlib.crc32(rel.encode())
            node_hashes[h].append({**node,'relative_path':rel,'path_crc32':h})
    node_by_id={(n['cab'],n['transform_id']):n for n in nodes}
    players=[]
    for r in parsed:
        if r['type']!='MonoBehaviour':continue
        t=trees[key(r)]
        if 'm_States' not in t or 'm_Clip' not in t:continue
        gk=ptr(r['cab'],t['m_GameObject'])
        if gk not in gotrans:continue
        players.append({'identity':identity(r),'node':node_by_id[gotrans[gk]],'tree':t})
    properties=set()
    for r in parsed:
        if r['type']=='Material':
            for v in trees[key(r)]['m_SavedProperties'].values(): properties.update(p[0] for p in v)
    clips=[clip_decode(r, trees[key(r)], node_hashes, properties) for r in parsed if r['type']=='AnimationClip']
    for c in clips:
        owners=[p for p in players if any(str(s['clip']['m_PathID'])==c['identity']['path_id'] for s in p['tree']['m_States'])]
        c['players']=[{'path_id':p['identity']['path_id'],'node':p['node'],'enabled':p['tree']['m_Enabled'],'states':[s for s in p['tree']['m_States'] if str(s['clip']['m_PathID'])==c['identity']['path_id']]} for p in owners]
        for track in c['tracks']:
            for target in track['targets']:
                target['player_matched']=any(target['full_path']==p['node']['full_path']+'/'+target['relative_path'] for p in owners)
                gk=(target['cab'],target['gameobject_id']);render=[]
                for cp in gos[gk]['m_Component']:
                    ck=ptr(target['cab'],cp.get('component',cp))
                    if ck not in rowmap or rowmap[ck]['type'] not in ['MeshFilter','MeshRenderer','SkinnedMeshRenderer']:continue
                    component=trees[ck];refs=[]
                    for field in ['m_Mesh','m_Materials']:
                        if field not in component:continue
                        pointers=component[field] if isinstance(component[field],list) else [component[field]]
                        for p in pointers:
                            rk=ptr(target['cab'],p);ref={'field':field,'pointer':p}
                            if rk in rowmap:ref['object']=identity(rowmap[rk])
                            refs.append(ref)
                    render.append({'identity':identity(rowmap[ck]),'references':refs})
                target['render_components']=render
    animators=[];particles=[]
    for r in parsed:
        if r['type'] not in ['Animator','ParticleSystem']: continue
        t=trees[key(r)];gk=ptr(r['cab'],t['m_GameObject']);tk=gotrans[gk]
        node=node_by_id[tk]
        if r['type']=='Animator': animators.append({'identity':identity(r),'node':node,'tree':t,'dependencies':r.get('dependencies',[])})
        else:
            components=gos[gk]['m_Component']
            renderers=[]
            for c in components:
                ck=ptr(r['cab'],c.get('component',c))
                if ck in rowmap and rowmap[ck]['type']=='ParticleSystemRenderer':
                    renderers.append({'identity':identity(rowmap[ck]),'tree':trees[ck]})
            particles.append({'identity':identity(r),'node':node,'tree':t,'renderers':renderers})
    write('clips.json', clips);write('nodes.json',nodes);write('animators.json',animators);write('particles.json',particles);write('players.json',players)
    summary={'source_manifest':str(EXPORT/'manifest.json'),'source_manifest_sha256':hashlib.sha256((EXPORT/'manifest.json').read_bytes()).hexdigest(),'selected_types':dict(collections.Counter(r['type'] for r in rows)),'clips':[{'name':c['identity']['name'],'duration':c['stop']-c['start'],'loop':c['loop'],'bindings':len(c['tracks']),'resolved_bindings':sum(bool(t['targets']) for t in c['tracks']),'max_start_error':max(x['start_error'] for x in c['endpoint_checks']),'max_stop_error':max(x['stop_error'] for x in c['endpoint_checks'])} for c in clips],'particles_by_prefab':dict(collections.Counter(n['node']['full_path'].split('/')[0] for n in particles))}
    write('summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
