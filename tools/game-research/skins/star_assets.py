"""Narrow offline resource research for Lanmeng and punch star skins.

Discovery is not identity proof. Exports require an explicit confirmed family
pattern and bundle; all derived outputs stay in new-stars. No game execution.
"""
from __future__ import annotations
import argparse
import bisect
import collections
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys

BASE=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(BASE/'tools/game-research/python'),str(Path(__file__).parent)]
import lz4.block
import skin_probe as sp
OUT=sp.OUT/'new-stars'


class LazyCab(io.RawIOBase):
    """Seekable read-only CAB projection: max 8 MiB cache, 128 MiB decoded."""
    def __init__(self,audit,node):
        super().__init__();self.audit=audit;self.node=node;self.pos=0
        self.source=Path(audit['source']).open('rb');self.cache=collections.OrderedDict()
        self.cache_bytes=0;self.used={};self.total_decoded=0
        self.starts=[b['decoded_offset'] for b in audit['blocks']]
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        p=offset if whence==0 else self.pos+offset if whence==1 else self.node['bytes']+offset
        if p<0 or p>self.node['bytes']:raise ValueError('CAB seek outside bounds')
        self.pos=p;return p
    def block(self,i):
        if i in self.cache:self.cache.move_to_end(i);return self.cache[i]
        b=self.audit['blocks'][i]
        if b['decoded_bytes']>8*1024*1024:raise ValueError('Block exceeds cache cap')
        self.total_decoded+=b['decoded_bytes']
        if self.total_decoded>128*1024*1024:raise ValueError('Lazy decode work budget exceeded')
        self.source.seek(b['file_offset']);p=self.source.read(b['compressed_bytes'])
        padding=self.source.read(b['aligned_bytes']-b['compressed_bytes'])
        if len(p)!=b['compressed_bytes'] or any(padding):raise ValueError('Block length/padding mismatch')
        d=p if b['flags']==0 else lz4.block.decompress(p,uncompressed_size=b['decoded_bytes'])
        if len(d)!=b['decoded_bytes']:raise ValueError('Decoded size mismatch')
        self.used[i]={**b,'decoded_sha256':hashlib.sha256(d).hexdigest()}
        while self.cache and self.cache_bytes+len(d)>8*1024*1024:
            _,old=self.cache.popitem(last=False);self.cache_bytes-=len(old)
        self.cache[i]=d;self.cache_bytes+=len(d);return d
    def read(self,size=-1):
        if size is None or size<0:size=self.node['bytes']-self.pos
        size=min(size,self.node['bytes']-self.pos)
        if size>16*1024*1024:raise ValueError('Single read exceeds 16 MiB')
        chunks=[];absolute=self.node['offset']+self.pos;end=absolute+size
        while absolute<end:
            i=bisect.bisect_right(self.starts,absolute)-1;b=self.audit['blocks'][i]
            block=self.block(i);off=absolute-b['decoded_offset'];n=min(end-absolute,len(block)-off)
            chunks.append(block[off:off+n]);absolute+=n
        self.pos+=size;return b''.join(chunks)
    def close(self):
        if hasattr(self,'source'):self.source.close()
        super().close()


def inspect_objects(audit,logical_paths):
    import UnityPy
    from UnityPy.files.SerializedFile import SerializedFile
    from UnityPy.environment import Environment
    import export_assets as ea
    nodes=[n for n in audit['nodes'] if n['flags']==4]
    if len(nodes)!=1:raise ValueError('Expected one metadata CAB')
    # Ensure inspecting a pointer cannot trigger automatic dependency reads.
    original=SerializedFile.load_dependencies
    original_find=Environment.find_file
    def no_dependencies(*args,**kwargs):raise ValueError('Automatic dependency load disabled')
    SerializedFile.load_dependencies=no_dependencies
    Environment.find_file=no_dependencies
    reader=LazyCab(audit,nodes[0]);rows=[]
    try:
        env=UnityPy.load(reader)
        for logical in logical_paths:
            if logical not in env.file.container:raise ValueError('Exact path absent from CAB container')
            ref=env.file.container[logical]
            if ref.m_FileID!=0:raise ValueError('Selected object is external; no automatic loading')
            obj=env.file.objects[ref.m_PathID];raw=obj.get_raw_data()
            base=OUT/'exact-objects'/(Path(logical).stem+'__'+str(obj.path_id))
            base.parent.mkdir(parents=True,exist_ok=True)
            raw_path=base.with_suffix('.bin');raw_path.write_bytes(raw)
            tree=obj.read_typetree(check_read=True)
            tree_path=base.with_suffix('.json');ea.save_json(tree_path,tree)
            row={'logical_path':logical,'source':audit['source'],'source_sha256':audit['source_sha256'],
                 'cab':nodes[0]['name'],'path_id':str(obj.path_id),'type':obj.type.name,
                 'object_offset':obj.byte_start,'object_bytes':obj.byte_size,
                 'raw_sha256':hashlib.sha256(raw).hexdigest(),'raw_export':str(raw_path),
                 'tree_export':str(tree_path),'name':tree.get('m_Name'),
                 'parsed_shader_name':tree.get('m_ParsedForm',{}).get('m_Name'),
                 'dependencies':list(ea.pointers(tree))}
            rows.append(row)
        stat=Path(audit['source']).stat()
        if stat.st_size!=audit['source_bytes'] or stat.st_mtime_ns!=audit['source_mtime_ns']:
            raise ValueError('Source changed during lazy read')
        write('exact-objects/manifest.json',rows)
        write('exact-objects/lazy-block-audit.json',{'source_sha256':audit['source_sha256'],
              'cab':nodes[0],'cache_limit_bytes':8*1024*1024,'decoded_work_bytes':reader.total_decoded,
              'blocks':list(reader.used.values()),'source_stat_unchanged':True})
        return rows
    finally:
        reader.close();SerializedFile.load_dependencies=original;Environment.find_file=original_find


def find_shader_references(data,pattern,target_id,retry_failures=False):
    """Inspect only indexed matching Materials, never all objects/dependencies."""
    import UnityPy
    import shared_textures as shared
    import export_assets as ea
    from UnityPy.files.SerializedFile import SerializedFile
    from UnityPy.environment import Environment
    candidates=json.loads((OUT/'candidate-paths.json').read_text('utf-8'))
    grouped=collections.defaultdict(list)
    for x in candidates:
        if x['path'].endswith('.mat') and pattern.search(x['path']):grouped[x['bundle']].append(x['path'])
    target_cab='CAB-9fccbd5598a9de4edd5c3477ae34ca13'
    result={'target_path_id':str(target_id),'target_cab':target_cab,'pattern':pattern.pattern,
            'bundles':[],'matches':[],'failures':[]}
    if retry_failures:
        previous=json.loads((OUT/'shader-reference-audit.json').read_text('utf-8'))
        if previous['target_path_id']!=str(target_id) or previous['pattern']!=pattern.pattern:
            raise ValueError('Retry identity does not match existing audit')
        if not (OUT/'shader-reference-audit-before-header-variation.json').exists():
            write('shader-reference-audit-before-header-variation.json',previous)
        retries={f['bundle'] for f in previous['failures']}
        grouped={b:p for b,p in grouped.items() if b in retries}
        result={**previous,'failures':[]}
    original=SerializedFile.load_dependencies
    original_find=Environment.find_file
    def no_dependencies(*args,**kwargs):raise ValueError('Automatic dependency load disabled')
    SerializedFile.load_dependencies=no_dependencies
    Environment.find_file=no_dependencies
    try:
        for bundle,paths in grouped.items():
            reader=None
            try:
                shared.BUNDLE=bundle;shared.TARGETS=paths
                shared.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle
                shared.OUT=OUT/'directories'/bundle.split('/')[-1]
                audit=shared.directory()
                nodes=[n for n in audit['nodes'] if n['flags']==4]
                if len(nodes)!=1:raise ValueError('Expected one metadata CAB')
                reader=LazyCab(audit,nodes[0]);env=UnityPy.load(reader);rows=[]
                for path in paths:
                    ref=env.file.container[path]
                    if ref.m_FileID!=0:raise ValueError('Selected material is external; no automatic loading')
                    obj=env.file.objects[ref.m_PathID]
                    if obj.type.name!='Material':raise ValueError('Indexed material has different type')
                    tree=obj.read_typetree(check_read=True);shader=tree['m_Shader']
                    shader_cab=env.file.externals[shader['m_FileID']-1].path if shader['m_FileID'] else nodes[0]['name']
                    row={'path':path,'path_id':str(obj.path_id),'object_offset':obj.byte_start,'object_bytes':obj.byte_size,
                         'shader_path_id':str(shader['m_PathID']),'shader_cab':shader_cab}
                    rows.append(row)
                    if shader['m_PathID']==target_id and target_cab.lower() in shader_cab.lower():
                        raw=obj.get_raw_data();base=OUT/'shader-ref-materials'/(Path(path).stem+'__'+str(obj.path_id))
                        base.parent.mkdir(parents=True,exist_ok=True);base.with_suffix('.bin').write_bytes(raw)
                        ea.save_json(base.with_suffix('.json'),tree)
                        result['matches'].append({**row,'source_sha256':audit['source_sha256'],
                            'cab':nodes[0]['name'],'raw_sha256':hashlib.sha256(raw).hexdigest()})
                stat=Path(audit['source']).stat()
                if stat.st_size!=audit['source_bytes'] or stat.st_mtime_ns!=audit['source_mtime_ns']:
                    raise ValueError('Source changed during read')
                result['bundles'].append({'bundle':bundle,'source_sha256':audit['source_sha256'],'cab':nodes[0]['name'],
                    'materials':rows,'decoded_work_bytes':reader.total_decoded,'blocks':list(reader.used.values())})
                print(json.dumps({'material_bundle':bundle,'checked':len(rows),'matches':len(result['matches']),
                                  'decoded_work_bytes':reader.total_decoded}),flush=True)
                del env
            except Exception as e:
                failure={'bundle':bundle,'paths':paths,'error':f'{type(e).__name__}: {e}'}
                source=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle
                h=hashlib.sha256()
                with source.open('rb') as f:
                    for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
                    f.seek(0);header=f.read(128)
                c=header.index(0,12)+1;end=header.index(0,c)
                total,comp,dec,flags=struct.unpack_from('>QIII',header,end+1)
                failure.update({'source':str(source),'source_bytes':source.stat().st_size,'source_sha256':h.hexdigest(),
                    'declared_total':total,'declared_compressed_info':comp,'declared_decoded_info':dec,'flags':flags,
                    'status':'unsupported container or parse boundary recorded; not treated as absence'})
                result['failures'].append(failure)
                print(json.dumps({'material_bundle':bundle,'error':str(e)}),flush=True)
            finally:
                if reader:reader.close()
                write('shader-reference-audit.json',result)
    finally:SerializedFile.load_dependencies=original;Environment.find_file=original_find
    return result


def write(name,value):
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def index():
    data=(sp.COMBAT/'appres-index.dat').read_bytes()
    audit=json.loads((sp.COMBAT/'index-audit.json').read_text('utf-8'))
    if hashlib.sha256(data).hexdigest()!=audit['entry_sha256']:raise ValueError('Derived index changed')
    source=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets/AppRes.info'
    h=hashlib.sha256()
    with source.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    if h.hexdigest()!=audit['sha256']:raise ValueError('Installed index changed')
    write('index-audit.json',audit)
    return data


def discover(data,pattern):
    boundaries=[]
    for m in re.finditer(rb'\x20[0-9a-f]{32}\x20[0-9a-f]{32}',data):
        value,end,start=sp.action_probe.read_index_string(data,m.end()+4)
        if re.fullmatch(r'[a-z0-9]/[a-z0-9]/[a-z0-9_]+',value):boundaries.append((start,value))
    starts=[x[0] for x in boundaries]
    paths=json.loads((sp.COMBAT/'asset-paths.json').read_text('utf-8'))
    cache={};selected=[]
    for x in paths:
        if not pattern.search(x['path']):continue
        off=int(x['offset'],16);bundle=boundaries[bisect.bisect_right(starts,off)-1][1]
        if bundle not in cache:cache[bundle]=sp.bundle_record(data,bundle)
        record=cache[bundle]
        match=[a for a in record['assets'] if a['path']==x['path'] and int(a['index_data_offset'],16)==off]
        if len(match)!=1:raise ValueError('Exact index path not in inferred record')
        selected.append({**x,'bundle':bundle,'source_bytes':record['declared_size']})
    write('candidate-paths.json',selected)
    summaries=[{'bundle':b,'source_bytes':r['declared_size'],'asset_count':r['asset_count'],
                'selected_paths':sum(x['bundle']==b for x in selected)} for b,r in cache.items()]
    write('candidate-bundles.json',summaries)
    result={'pattern':pattern.pattern,'path_count':len(selected),'bundle_count':len(cache),
            'literal_zhexing_paths':[x for x in selected if 'zhexing' in x['path']],
            'families':collections.Counter('/'.join(x['path'].split('/')[:6]) for x in selected
                       if any(t in x['path'] for t in ('/item/','/character/','/characters/'))),
            'status':'candidate_index_paths_only; no name/rarity/release claim'}
    write('discovery-summary.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='families'},ensure_ascii=True),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--discover',action='store_true')
    p.add_argument('--pattern',default=r'lanmeng|punch|fcalw|fclaw')
    p.add_argument('--bundle',action='append',default=[])
    p.add_argument('--directory-only',action='store_true')
    p.add_argument('--export',action='store_true')
    p.add_argument('--inspect-bundle',action='append',default=[])
    p.add_argument('--logical',action='append',default=[])
    p.add_argument('--find-shader-ref',type=int)
    p.add_argument('--retry-failures',action='store_true')
    a=p.parse_args();data=index()
    if a.discover:discover(data,re.compile(a.pattern,re.I))
    if a.find_shader_ref:find_shader_references(data,re.compile(a.pattern,re.I),a.find_shader_ref,a.retry_failures)
    for bundle in a.inspect_bundle:
        import shared_textures as shared
        record=sp.bundle_record(data,bundle)
        shared.BUNDLE=bundle
        shared.SOURCE=sp.ROOT/'NarakaBladepoint_Data/StreamingAssets'/bundle
        shared.TARGETS=[x['path'] for x in record['assets'] if re.search(a.pattern,x['path'],re.I)]
        if not shared.TARGETS:raise ValueError('Inspect pattern selects no indexed asset')
        shared.OUT=OUT/'directories'/bundle.split('/')[-1]
        audit=shared.directory()
        print(json.dumps({'bundle':bundle,'source_bytes':audit['source_bytes'],
                          'source_sha256':audit['source_sha256'],'total_decoded':audit['total_decoded'],
                          'nodes':audit['nodes']},ensure_ascii=True),flush=True)
        if a.logical:print(json.dumps(inspect_objects(audit,a.logical),ensure_ascii=True),flush=True)
    rows=[]
    for bundle in a.bundle:
        sp.action_probe.OUTPUT=OUT
        audit=sp.action_probe.decode_resource_bundle(sp.ROOT,data,bundle,256,a.directory_only)
        print(json.dumps({'bundle':bundle,'source_bytes':audit['source_bytes'],
                         'total_decoded':audit['total_decoded'],'nodes':audit['nodes']},ensure_ascii=True),flush=True)
        if a.export and not a.directory_only:
            import export_assets
            export_assets.OUT=OUT/'export'
            rows+=export_assets.export_bundle(OUT/bundle.split('/')[-1],re.compile(a.pattern,re.I))
    if rows:
        write('export/manifest.json',rows)
        write('export/summary.json',{'objects':len(rows),'types':collections.Counter(x['type'] for x in rows),
              'exports':collections.Counter(ext for x in rows for ext in x['exports']),
              'failures':[{'cab':x['cab'],'path_id':x['path_id'],'error':x['error']} for x in rows if x.get('error')]})


if __name__=='__main__':main()
