"""Build a traceable original-DXBC makeup probe, not an inferred shader.

Only copies a balanced instruction prefix and appends an output/return. All
input assets stay read-only; the standalone runner uses Windows WARP, no game.
"""
import ctypes as ct
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess

from disassemble_native_face_shader import disassemble
from UnityPy.export.ShaderConverter import ShaderProgram
from UnityPy.streams import EndianBinaryReader
import lz4.block

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'artifacts/game-research/kurumi-custom-5s/native-face'
OUT = BASE / 'offline-20261110'


def blob_bytes(pointer):
    table = ct.cast(pointer, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
    address = ct.WINFUNCTYPE(ct.c_void_p, ct.c_void_p)(table[3])(pointer)
    size = ct.WINFUNCTYPE(ct.c_size_t, ct.c_void_p)(table[4])(pointer)
    data = ct.string_at(address, size)
    ct.WINFUNCTYPE(ct.c_ulong, ct.c_void_p)(table[2])(pointer)
    return data


def chunks(data):
    assert data[:4] == b'DXBC' and struct.unpack_from('<I', data, 24)[0] == len(data)
    count = struct.unpack_from('<I', data, 28)[0]
    result = []
    for offset in struct.unpack_from('<' + 'I' * count, data, 32):
        size = struct.unpack_from('<I', data, offset + 4)[0]
        result.append((data[offset:offset+4], data[offset+8:offset+8+size]))
    return result


def rebuild(parts):
    offset = 32 + 4 * len(parts)
    offsets, payload = [], b''
    for name, data in parts:
        offsets.append(offset)
        item = name + struct.pack('<I', len(data)) + data
        payload += item
        offset += len(item)
    data = b'DXBC' + b'\0' * 16 + struct.pack('<III', 1, offset, len(parts)) + struct.pack('<' + 'I' * len(parts), *offsets) + payload
    data = data[:4] + dxbc_checksum(data) + data[20:]
    # Also pass the signed result through the system container parser/writer.
    fn = ct.WinDLL('C:/Windows/System32/d3dcompiler_47.dll').D3DSetBlobPart
    fn.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_int, ct.c_uint, ct.c_void_p, ct.c_size_t, ct.POINTER(ct.c_void_p)]
    fn.restype = ct.c_long
    buffer, tag, pointer = ct.create_string_buffer(data), ct.create_string_buffer(b'offline-native-makeup'), ct.c_void_p()
    hr = fn(buffer, len(data), 10, 0, tag, len(tag), ct.byref(pointer))
    if hr < 0: raise RuntimeError(f'D3DSetBlobPart 0x{hr & 0xffffffff:08x}')
    return blob_bytes(pointer)


def dxbc_checksum(container):
    """MD5 compression with DXBC length padding (not ordinary hashlib.md5).

    Padding reference: Wine vkd3d checksum.c, saved with its copyright header in
    this run's research folder. Compression is the standard MD5 round formula.
    """
    data = container[20:]
    state = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476]
    shifts = ([7,12,17,22]*4 + [5,9,14,20]*4 + [4,11,16,23]*4 + [6,10,15,21]*4)
    constants = [int(abs(math.sin(i+1))*2**32) for i in range(64)]
    def block(value):
        words = struct.unpack('<16I', value)
        a,b,c,d = state
        for i in range(64):
            if i<16: f,g=(b&c)|(~b&d),i
            elif i<32: f,g=(d&b)|(~d&c),(5*i+1)%16
            elif i<48: f,g=b^c^d,(3*i+5)%16
            else: f,g=c^(b|~d),(7*i)%16
            v=(a+f+constants[i]+words[g])&0xffffffff
            rotated=((v<<shifts[i])|(v>>(32-shifts[i])))&0xffffffff
            a,d,c,b=d,c,b,(b+rotated)&0xffffffff
        for i,v in enumerate((a,b,c,d)):state[i]=(state[i]+v)&0xffffffff
    end=len(data)//64*64
    for offset in range(0,end,64):block(data[offset:offset+64])
    tail=data[end:]+b'\x80'
    if len(tail)>56:
        block(tail.ljust(64,b'\0'));tail=b''
    bitcount=(len(data)*8)&0xffffffff
    last=(struct.pack('<I',bitcount)+tail).ljust(60,b'\0')+struct.pack('<I',(bitcount>>2)|1)
    block(last)
    return struct.pack('<4I',*state)


def output_tail(target='albedo'):
    if target=='albedo':
        source = b'float4 main(float4 input:TEXCOORD0):SV_TARGET{return float4(input.xyz,1);}'
        mapping={0:3}
    elif target=='surface':
        source = b'float4 main(float4 a:TEXCOORD0,float4 b:TEXCOORD1):SV_TARGET{return float4(a.w,b.y,0,1);}'
        mapping={0:0,1:2}
    elif target=='eye-uv':
        source=b'float4 main(float4 input:TEXCOORD0):SV_TARGET{return float4(input.y,input.z,input.x,1);}'
        mapping={0:0}
    else:raise ValueError(target)
    fn = ct.WinDLL('C:/Windows/System32/d3dcompiler_47.dll').D3DCompile
    fn.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_char_p, ct.c_void_p, ct.c_void_p, ct.c_char_p,
                   ct.c_char_p, ct.c_uint, ct.c_uint, ct.POINTER(ct.c_void_p), ct.POINTER(ct.c_void_p)]
    fn.restype = ct.c_long
    buffer, code, error = ct.create_string_buffer(source), ct.c_void_p(), ct.c_void_p()
    hr = fn(buffer, len(source), b'trace-output', None, None, b'main', b'ps_5_0', 0, 0, ct.byref(code), ct.byref(error))
    if error: print(blob_bytes(error).decode('utf8'))
    if hr < 0: raise RuntimeError('output shader compile failed')
    shader = blob_bytes(code)
    bytecode = dict(chunks(shader))[b'SHEX']
    words = list(struct.unpack('<' + 'I' * (len(bytecode)//4), bytecode))
    offset, result, replaced = 2, [], 0
    while offset < len(words):
        instruction = words[offset:offset + ((words[offset] >> 24) & 127)]
        opcode = instruction[0] & 2047
        if opcode in (54, 62):  # MOV, RET. Preserve compiler-created encodings.
            if opcode == 54 and len(instruction) == 5 and (instruction[3] >> 12) & 255 == 1:
                operand = instruction[3]
                # INPUT -> the original native intermediate register.
                instruction[3] = operand & ~(255 << 12)
                instruction[4] = mapping[instruction[4]]
                replaced += 1
            result.extend(instruction)
        offset += (words[offset] >> 24) & 127
    assert replaced == len(mapping)
    return result


def shader_slice(target='albedo'):
    eye=target=='eye-uv'
    shader_name='lx22standardcharactereye' if eye else 'lx22standardcharactercustomface'
    program_index=8 if eye else 16
    tree = json.loads((BASE / (shader_name+'.json')).read_text('utf8'))
    raw = lz4.block.decompress(bytes(tree['compressedBlob']), uncompressed_size=tree['decompressedLengths'][0][0])
    code = ShaderProgram(EndianBinaryReader(raw, endian='<'), (2021, 3, 0, 0)).m_SubPrograms[program_index].m_ProgramCode
    assert code[:6] == bytes.fromhex('010505020000') or code[6:10] == b'DXBC'
    code = code[6:]
    assert dxbc_checksum(code) == code[4:20], 'checksum algorithm must match original game shader'
    asm = disassemble(code, 0x20)
    marker='r1.xyz, v1.xyxx, t8.xyzw' if eye else 'max r1.x, r1.x, r2.w'
    lines = [line for line in asm.splitlines() if marker in line]
    assert len(lines) == 1
    stop = int(lines[0].split(':')[0], 16)
    parts = chunks(code)
    original = dict(parts)[b'SHEX']
    prefix = original[:stop]
    words = list(struct.unpack('<' + 'I' * (len(prefix)//4), prefix))
    assert stop % 4 == 0
    # Confirm balanced IF blocks and an instruction boundary at the cut.
    offset, depth = 2, 0
    while offset < len(words):
        opcode = words[offset] & 2047
        if opcode == 31: depth += 1
        if opcode == 21: depth -= 1
        offset += (words[offset] >> 24) & 127
    assert offset == len(words) and depth == 0
    words += output_tail(target)
    words[1] = len(words)
    changed = struct.pack('<' + 'I' * len(words), *words)
    result = rebuild([(name, changed if name == b'SHEX' else data) for name, data in parts])
    stem={'albedo':'native-makeup-slice','surface':'native-surface-slice','eye-uv':'native-eye-uv-slice'}[target]
    (OUT / (stem+'.dxbc')).write_bytes(result)
    (OUT / (stem+'.asm')).write_text(disassemble(result), 'utf8')
    audit = {'source_shader':shader_name,'source_program': program_index, 'source_sha256': hashlib.sha256(code).hexdigest(),
             'source_instruction_bytes_preserved': len(prefix)-8, 'cut_offset': hex(stop),
             'scope': ('original view-dependent iris refraction and pupil UV instructions' if eye else
                       'original skin/lip/eyeshadow/blush/eyebrow surface instructions; stops before scar/decal and lighting'),
             'instruction_prefix_unchanged': changed[8:len(prefix)] == original[8:len(prefix)],
             'input_uniforms_native_runtime_verified': False,'output':target,
             'output_sha256': hashlib.sha256(result).hexdigest()}
    audit_name={'albedo':'shader-slice-audit.json','surface':'surface-slice-audit.json','eye-uv':'eye-slice-audit.json'}[target]
    (OUT / audit_name).write_text(json.dumps(audit, indent=2), 'utf8')


def compile_runner():
    installation = subprocess.check_output([
        r'C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe', '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    vc = sorted((Path(installation) / 'VC/Tools/MSVC').iterdir())[-1]
    sdk = Path('C:/Program Files (x86)/Windows Kits/10')
    version = '10.0.22621.0'
    command = [str(vc/'bin/Hostx64/x64/cl.exe'), '/nologo', '/EHsc', '/std:c++17', '/O2',
               '/I'+str(vc/'include'), *['/I'+str(sdk/'Include'/version/name) for name in ('ucrt','shared','um','winrt')],
               str(Path(__file__).with_name('native_shader_runner.cpp')),
               '/Fe:'+str(OUT/'native-shader-runner.exe'), '/Fo:'+str(OUT/'native-shader-runner.obj'),
               '/link', '/LIBPATH:'+str(vc/'lib/x64'), '/LIBPATH:'+str(sdk/'Lib'/version/'um/x64'),
               '/LIBPATH:'+str(sdk/'Lib'/version/'ucrt/x64'), 'd3d11.lib', 'd3dcompiler.lib']
    subprocess.run(command, check=True)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    shader_slice()
    shader_slice('surface')
    shader_slice('eye-uv')
    compile_runner()
    print('NATIVE_SHADER_SLICE_AND_RUNNER_READY')
