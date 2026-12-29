"""Offline DXBC disassembly via Windows System32 compiler, never game DLLs.

Only exact material-keyword variants from render_shader's validated manifest.
"""
from pathlib import Path
import ctypes
import hashlib
import json
import os

BASE=Path(__file__).resolve().parents[3]
OUT=BASE/'artifacts/game-research/chain-sword-star/render-research'


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    dllpath=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/d3dcompiler_47.dll'
    dll=ctypes.WinDLL(str(dllpath))
    fn=dll.D3DDisassemble
    fn.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint,ctypes.c_char_p,ctypes.POINTER(ctypes.c_void_p)]
    fn.restype=ctypes.c_long
    manifest=json.loads((OUT/'platform-4-program-manifest.json').read_text('utf-8'))
    result={'tool':str(dllpath),'tool_sha256':sha(dllpath.read_bytes()),
            'operation':'D3DDisassemble only; bytecode not executed','programs':[]}
    for row in manifest:
        if not row['exact_material_local_keywords']:continue
        path=Path(row['dxbc']['export']);code=path.read_bytes()
        if sha(code)!=row['dxbc']['sha256']:raise ValueError('DXBC fingerprint changed')
        source=ctypes.create_string_buffer(code);blob=ctypes.c_void_p()
        hr=fn(source,len(code),0,None,ctypes.byref(blob))
        if hr<0 or not blob.value:raise ValueError(f'D3DDisassemble failed {hr}')
        vt=ctypes.cast(blob,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        release=ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(vt[2])
        try:
            pointer=ctypes.WINFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p)(vt[3])(blob)
            size=ctypes.WINFUNCTYPE(ctypes.c_size_t,ctypes.c_void_p)(vt[4])(blob)
            if size>4*1024*1024:raise ValueError('Disassembly exceeds bounded text size')
            text=ctypes.string_at(pointer,size).rstrip(b'\0').decode('utf-8')
        finally:release(blob)
        dest=path.with_suffix('.asm.txt');dest.write_text(text,encoding='utf-8')
        result['programs'].append({'index':row['index'],'type':row['gpu_program_type_name'],
             'global_keywords':row['global_keywords'],'local_keywords':row['local_keywords'],
             'dxbc_sha256':row['dxbc']['sha256'],'disassembly':str(dest),
             'disassembly_sha256':sha(text.encode()),'disassembly_bytes':len(text.encode())})
    (OUT/'disassembly-audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    tree=json.loads((OUT/'bingjian-main-shader-tree.json').read_text('utf-8'));bindings=[]
    ids={r['index'] for r in result['programs']}
    for si,s in enumerate(tree['m_ParsedForm']['m_SubShaders']):
        for pi,p in enumerate(s['m_Passes']):
            names={n:name for name,n in p['m_NameIndices']}
            for stage in ('progVertex','progFragment'):
                for sub in p[stage]['m_SubPrograms']:
                    if sub['m_BlobIndex'] not in ids:continue
                    cbslots={x['m_NameIndex']:x['m_Index'] for x in sub['m_ConstantBufferBindings']}
                    cb=[]
                    for b in sub['m_ConstantBuffers']:
                        slot=cbslots[b['m_NameIndex']]
                        values=[]
                        for kind in ('m_VectorParams','m_MatrixParams'):
                            for v in b[kind]:
                                values.append({**v,'name':names[v['m_NameIndex']],
                                  'register':f"cb{slot}[{v['m_Index']//16}]",'component_start':(v['m_Index']%16)//4})
                        cb.append({'name':names[b['m_NameIndex']],'slot':slot,'bytes':b['m_Size'],'parameters':values})
                    bindings.append({'subshader':si,'pass_index':pi,'stage':stage,'blob_index':sub['m_BlobIndex'],
                        'textures':[{**x,'name':names[x['m_NameIndex']],'register':'t'+str(x['m_Index'])} for x in sub['m_TextureParams']],
                        'constant_buffers':cb,'samplers':sub['m_Samplers'],'state':p['m_State'],
                        'pass_tags':p['m_Tags'],'subshader_tags':s['m_Tags']})
    (OUT/'exact-variant-bindings.json').write_text(json.dumps(bindings,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
