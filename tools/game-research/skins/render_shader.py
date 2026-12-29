"""Read-only extraction of the exact shader referenced by bingjian's UI material.

Preserves serialized states and bytes; does not run game shaders or DLLs.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
import struct
from types import SimpleNamespace

BASE=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(BASE/'tools/game-research/python'),str(Path(__file__).parent)]
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from UnityPy.environment import Environment
from UnityPy.export.ShaderConverter import export_shader,ShaderSubProgram,ConvertSerializedShaderParsedForm,HEADER
from UnityPy.streams import EndianBinaryReader
import lz4.block
import star_assets
import shared_textures as shared
import export_assets as ea

ROOT=BASE/'artifacts/game-research/chain-sword-star'
OUT=ROOT/'render-research'
MATERIAL=ROOT/'export/d76238beb9fde3c5/Material/wp_chainsword_bingjian_01_ui__-4453479340281882853.json'
BUNDLE='5/b/5b3ef4d003274edb'
MIB=1024*1024


def write(name,value):
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);ea.save_json(p,value)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    mat=json.loads(MATERIAL.read_text('utf-8'))
    refs=json.loads((ROOT/'export/d76238beb9fde3c5-dependencies.json').read_text('utf-8'))
    pointer=mat['tree']['m_Shader'];pid=pointer['m_PathID'];cab_name=refs['externals'][pointer['m_FileID']-1].split('/')[-1]
    if pid!=1425148498618512780 or cab_name!='cab-9fccbd5598a9de4edd5c3477ae34ca13':
        raise ValueError('Exact material shader identity changed')
    shared.BUNDLE=BUNDLE;shared.SOURCE=shared.skin_probe.ROOT/'NarakaBladepoint_Data/StreamingAssets'/BUNDLE
    shared.TARGETS=[];shared.OUT=OUT/'shader-source'
    audit=shared.directory();node=next(n for n in audit['nodes'] if n['name'].lower()==cab_name)
    reader=star_assets.LazyCab(audit,node)
    origload=SerializedFile.load_dependencies;origfind=Environment.find_file
    def disabled(*a,**k):raise ValueError('Automatic dependency loading disabled')
    SerializedFile.load_dependencies=disabled;Environment.find_file=disabled
    try:
        env=UnityPy.load(reader);obj=env.file.objects[pid]
        if obj.type.name!='Shader':raise ValueError('Expected Shader')
        raw=obj.get_raw_data();tree=obj.read_typetree(check_read=True);shader=obj.read()
        paths=[p for p,r in env.file.container.items() if r.m_FileID==0 and r.m_PathID==pid]
        (OUT/'bingjian-main-shader.bin').write_bytes(raw)
        write('bingjian-main-shader-tree.json',tree)
        write('bingjian-material.json',mat)
        parsed=tree['m_ParsedForm'];passes=[]
        for si,sub in enumerate(parsed['m_SubShaders']):
            for pi,p in enumerate(sub['m_Passes']):
                passes.append({'subshader':si,'pass_index':pi,'name':p.get('m_Name'),
                               'type':p.get('m_Type'),'state':p.get('m_State'),
                               'tags':p.get('m_Tags'),'name_indices':p.get('m_NameIndices'),
                               'keywords':{k:v for k,v in p.items() if 'keyword' in k.lower()}})
        write('shader-render-states.json',passes)
        props=parsed['m_PropInfo']['m_Props']
        summary={'source':audit['source'],'source_sha256':audit['source_sha256'],'cab':node['name'],
                 'path_id':str(pid),'object_offset':obj.byte_start,'object_bytes':obj.byte_size,
                 'raw_sha256':hashlib.sha256(raw).hexdigest(),'logical_paths':paths,'internal_name':parsed['m_Name'],
                 'material_source':str(MATERIAL),'material_json_sha256':hashlib.sha256(MATERIAL.read_bytes()).hexdigest(),
                 'material_keywords':mat['tree']['m_ShaderKeywords'],'properties':props,
                 'material_values':mat['tree']['m_SavedProperties'],'pass_count':len(passes),
                 'dependencies':tree['m_Dependencies'],'platforms':tree['platforms'],
                 'compiled_programs':[],'errors':[]}
        blob=bytes(shader.compressedBlob)
        def array(v):return v if isinstance(v,list) else [v]
        total=sum(sum(array(x)) for x in shader.decompressedLengths)
        if total>64*MIB:raise ValueError('Shader program expansion exceeds 64 MiB bound')
        try:
            text=export_shader(shader)
            (OUT/'bingjian-main-shader.readable.shader.txt').write_text(text,encoding='utf-8')
            summary['readable_export']={'bytes':len(text.encode()),'sha256':hashlib.sha256(text.encode()).hexdigest(),
                'contains_dxbc_unsupported_notice':'not supported on DXBC' in text,
                'valid_compilable_source':False}
        except Exception as exc:summary['errors'].append({'stage':'UnityPy readable export','error':f'{type(exc).__name__}: {exc}'})
        reconstructed_programs=[]
        for i,platform in enumerate(shader.platforms):
            if i>=len(shader.compressedLengths):break
            segments=[];segment_audit=[]
            for si,(off,size,dsize) in enumerate(zip(array(shader.offsets[i]),array(shader.compressedLengths[i]),array(shader.decompressedLengths[i]))):
                if not 0<=off<off+size<=len(blob):raise ValueError('Compiled program segment outside blob')
                decoded=lz4.block.decompress(blob[off:off+size],uncompressed_size=dsize)
                if len(decoded)!=dsize:raise ValueError('Compiled program size mismatch')
                (OUT/f'platform-{platform}-segment-{si}.bin').write_bytes(decoded)
                segments.append(decoded)
                segment_audit.append({'segment':si,'compressed_offset':off,'compressed_bytes':size,
                                      'decoded_bytes':dsize,'decoded_sha256':hashlib.sha256(decoded).hexdigest()})
            count,=struct.unpack_from('<I',segments[0])
            if count>10000 or 4+12*count>len(segments[0]):raise ValueError('Subprogram table outside bounds')
            programs=[];entries=[]
            covered=[4+12*count]+[0]*(len(segments)-1)
            for j in range(count):
                off,size,si=struct.unpack_from('<III',segments[0],4+12*j)
                if not 0<=si<len(segments) or not 0<=off<off+size<=len(segments[si]):raise ValueError('Subprogram range out of bounds')
                if off!=covered[si]:raise ValueError('Subprogram segment has a gap or overlap')
                covered[si]=off+size
                part=segments[si][off:off+size]
                subreader=EndianBinaryReader(part,endian='<');p=ShaderSubProgram(subreader)
                if subreader.Position>size:raise ValueError('Subprogram read exceeds entry')
                programs.append(p);entries.append({'segment':si,'segment_offset':off,'entry_bytes':size,
                                                   'parsed_program_bytes':subreader.Position,'entry_sha256':hashlib.sha256(part).hexdigest()})
            if covered!=[len(s) for s in segments]:raise ValueError('Subprograms do not cover segments exactly')
            reconstructed_programs.append(SimpleNamespace(m_SubPrograms=programs))
            needed=set(mat['tree']['m_ShaderKeywords'].split())
            rows=[]
            for j,p in enumerate(programs):
                keywords=list(p.m_Keywords)+list(p.m_LocalKeywords or [])
                code=bytes(p.m_ProgramCode)
                row={**entries[j],'index':j,'gpu_program_type':int(p.m_ProgramType),'gpu_program_type_name':p.m_ProgramType.name,
                     'keywords':keywords,'bytes':len(code),'sha256':hashlib.sha256(code).hexdigest(),
                     'global_keywords':p.m_Keywords,'local_keywords':p.m_LocalKeywords,
                     'contains_material_keywords':needed<=set(keywords),
                     'exact_material_local_keywords':needed==set(p.m_LocalKeywords or [])}
                if row['contains_material_keywords']:
                    file=OUT/'programs'/f'p{platform}-{j}-{p.m_ProgramType.name}.bin'
                    file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(code);row['export']=str(file)
                    at=code.find(b'DXBC')
                    if at>=0 and at+32<=len(code):
                        dxlen,chunks=struct.unpack_from('<II',code,at+24)
                        if dxlen<32 or at+dxlen>len(code) or chunks>128:raise ValueError('Invalid DXBC boundary')
                        bytecode=code[at:at+dxlen]
                        chunk_offsets=struct.unpack_from('<'+'I'*chunks,bytecode,32)
                        for co in chunk_offsets:
                            clen,=struct.unpack_from('<I',bytecode,co+4)
                            if co<32+4*chunks or co+8+clen>len(bytecode):raise ValueError('Invalid DXBC chunk boundary')
                        dxfile=file.with_suffix('.dxbc');dxfile.write_bytes(bytecode)
                        row['dxbc']={'offset_in_program_code':at,'bytes':dxlen,'sha256':hashlib.sha256(bytecode).hexdigest(),
                                     'export':str(dxfile),'chunks':[bytecode[co:co+4].decode('ascii') for co in chunk_offsets]}
                rows.append(row)
            write(f'platform-{platform}-program-manifest.json',rows)
            summary['compiled_programs'].append({'platform':int(platform),'segments':segment_audit,'program_count':len(rows),
                'material_keyword_programs':sum(x['contains_material_keywords'] for x in rows),
                'exact_material_local_keyword_programs':sum(x['exact_material_local_keywords'] for x in rows)})
        try:
            text=HEADER+ConvertSerializedShaderParsedForm(shader.m_ParsedForm,shader.platforms,reconstructed_programs)
            (OUT/'bingjian-main-shader.readable.shader.txt').write_text(text,encoding='utf-8')
            summary['readable_export']={'bytes':len(text.encode()),'sha256':hashlib.sha256(text.encode()).hexdigest(),
                'contains_dxbc_unsupported_notice':'not supported on DXBC' in text,'valid_compilable_source':False,
                'segment_aware_program_table':True}
        except Exception as exc:summary['errors'].append({'stage':'Segment-aware readable export','error':f'{type(exc).__name__}: {exc}'})
        write('shader-summary.json',summary)
        stat=Path(audit['source']).stat()
        if stat.st_mtime_ns!=audit['source_mtime_ns'] or stat.st_size!=audit['source_bytes']:raise ValueError('Source changed')
        write('shader-lazy-block-audit.json',{'source_sha256':audit['source_sha256'],'cab':node['name'],
             'decoded_work_bytes':reader.total_decoded,'blocks':list(reader.used.values()),'source_stat_unchanged':True})
        print(json.dumps({k:summary[k] for k in ('path_id','internal_name','logical_paths','object_offset','object_bytes','pass_count','compiled_programs','errors')},ensure_ascii=True),flush=True)
    finally:
        reader.close();SerializedFile.load_dependencies=origload;Environment.find_file=origfind


if __name__=='__main__':main()
