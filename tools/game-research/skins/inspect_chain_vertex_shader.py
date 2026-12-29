"""Read and disassemble a bounded current shader vertex variant; never execute it."""
import json,sys,struct,ctypes,os
from pathlib import Path
import test_server_stars as t
import lz4.block
import render_test_stars as r
from UnityPy.export.ShaderConverter import ShaderSubProgram
from UnityPy.streams import EndianBinaryReader
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins/shader';OUT.mkdir(exist_ok=True);records,context=t.index();assets=r.Assets(context);t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
try:
    material=assets.open('3/8/38ca807c1f26cc73').objects[-4453479340281882853].read_typetree(check_read=True);b,obj=assets.resolve('3/8/38ca807c1f26cc73',material['m_Shader']);tree=obj.read_typetree(check_read=True);shader=obj.read();index=list(shader.platforms).index(4);arr=lambda v:v if isinstance(v,list) else [v];blob=bytes(shader.compressedBlob);segments=[]
    assert sum(arr(shader.decompressedLengths[index]))<64*1024*1024
    for off,size,length in zip(arr(shader.offsets[index]),arr(shader.compressedLengths[index]),arr(shader.decompressedLengths[index])):segments.append(lz4.block.decompress(blob[off:off+size],uncompressed_size=length))
    count=struct.unpack_from('<I',segments[0])[0];variants=[]
    for i in range(count):
        off,size,seg=struct.unpack_from('<III',segments[0],4+12*i);sub=ShaderSubProgram(EndianBinaryReader(segments[seg][off:off+size],endian='<'));keys=set(sub.m_Keywords)|set(sub.m_LocalKeywords or [])
        if 'VertexSM' in sub.m_ProgramType.name and '_VERTEX_ANIMATION_TS_VCOLOR' in keys:variants.append((i,sub))
    assert variants
    i,sub=variants[0];code=bytes(sub.m_ProgramCode);at=code.index(b'DXBC');length=struct.unpack_from('<I',code,at+24)[0];code=code[at:at+length];(OUT/'vertex.dxbc').write_bytes(code)
    dll=ctypes.WinDLL(str(Path(os.environ['SystemRoot'])/'System32/d3dcompiler_47.dll'));fn=dll.D3DDisassemble;fn.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint,ctypes.c_char_p,ctypes.POINTER(ctypes.c_void_p)];fn.restype=ctypes.c_long;buffer=ctypes.create_string_buffer(code);p=ctypes.c_void_p();assert fn(buffer,len(code),0,None,ctypes.byref(p))>=0;vt=ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    try:
        ptr=ctypes.WINFUNCTYPE(ctypes.c_void_p,ctypes.c_void_p)(vt[3])(p);size=ctypes.WINFUNCTYPE(ctypes.c_size_t,ctypes.c_void_p)(vt[4])(p);text=ctypes.string_at(ptr,size).rstrip(b'\0').decode()
    finally:ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(vt[2])(p)
    (OUT/'vertex.asm.txt').write_text(text,'utf8');bindings=[]
    for sh in tree['m_ParsedForm']['m_SubShaders']:
        for pas in sh['m_Passes']:
            names={idx:name for name,idx in pas['m_NameIndices']}
            for prog in pas['progVertex']['m_SubPrograms']:
                if prog['m_BlobIndex']!=i:continue
                slots={x['m_NameIndex']:x['m_Index'] for x in prog['m_ConstantBufferBindings']};values=[]
                for cb in prog['m_ConstantBuffers']:
                    for v in cb['m_VectorParams']:values.append({'name':names[v['m_NameIndex']],'register':f"cb{slots[cb['m_NameIndex']]}[{v['m_Index']//16}]",'component':v['m_Index']%16//4})
                bindings.append({'constants':values,'textures':[{'name':names[x['m_NameIndex']],'register':'t'+str(x['m_Index'])} for x in prog['m_TextureParams']]})
    (OUT/'bindings.json').write_text(json.dumps(bindings,indent=2),'utf8');print(json.dumps({'shader':tree['m_ParsedForm']['m_Name'],'variants':len(variants),'chosen':i,'relevant_constants':[c for b in bindings for c in b['constants'] if 'BlendShape' in c['name'] or 'VertexAnim' in c['name'] or 'VertexColor' in c['name']],'textures':[x for b in bindings for x in b['textures'] if 'Blend' in x['name'] or 'VertexColor' in x['name']]}))
finally:
    for reader,file in assets.files.values():reader.close()
