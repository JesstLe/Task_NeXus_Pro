"""Disassemble exported DXBC with Windows' parser; never execute game code."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
import struct

import kurumi_sources  # installs the project's pinned UnityPy/LZ4 path
import lz4.block
from UnityPy.export.ShaderConverter import ShaderProgram
from UnityPy.streams import EndianBinaryReader

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s/native-face'


def disassemble(data, flags=0):
    compiler = ct.WinDLL(str(Path('C:/Windows/System32/d3dcompiler_47.dll')))
    fn = compiler.D3DDisassemble
    fn.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_uint, ct.c_char_p, ct.POINTER(ct.c_void_p)]
    fn.restype = ct.c_long
    pointer = ct.c_void_p()
    buffer = ct.create_string_buffer(data)
    result = fn(buffer, len(data), flags, None, ct.byref(pointer))
    if result < 0:
        raise ValueError(f'D3DDisassemble failed 0x{result & 0xffffffff:08x}')
    table = ct.cast(pointer, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
    get_pointer = ct.WINFUNCTYPE(ct.c_void_p, ct.c_void_p)(table[3])
    get_size = ct.WINFUNCTYPE(ct.c_size_t, ct.c_void_p)(table[4])
    release = ct.WINFUNCTYPE(ct.c_ulong, ct.c_void_p)(table[2])
    try:
        return ct.string_at(get_pointer(pointer), get_size(pointer)).rstrip(b'\0').decode('utf8')
    finally:
        release(pointer)


def main():
    directory = OUT / 'shader-dxbc'
    directory.mkdir(exist_ok=True)
    rows = []
    for name in ['lx22standardcharactercustomface', 'lx22standardcharactereye',
                 'lx22standardcharactereyelash', 'cosmetic_thumbnail']:
        source = OUT / (name + '.json')
        tree = json.loads(source.read_text('utf8'))
        assert tree['platforms'] == [4] and len(tree['offsets'][0]) == 1
        offset, size = tree['offsets'][0][0], tree['compressedLengths'][0][0]
        raw = lz4.block.decompress(bytes(tree['compressedBlob'])[offset:offset+size],
                                   uncompressed_size=tree['decompressedLengths'][0][0])
        programs = ShaderProgram(EndianBinaryReader(raw, endian='<'), (2021, 3, 0, 0))
        for subshader in tree['m_ParsedForm']['m_SubShaders']:
            for shader_pass in subshader['m_Passes']:
                names = {i: n for n, i in shader_pass['m_NameIndices']}
                for stage in ('progVertex', 'progFragment'):
                    for sub in shader_pass[stage]['m_SubPrograms']:
                        registers = {}
                        bindings = {v['m_NameIndex']: v['m_Index'] for v in sub['m_ConstantBufferBindings']}
                        for cb in sub['m_ConstantBuffers']:
                            if cb['m_NameIndex'] not in bindings:
                                continue
                            index = bindings[cb['m_NameIndex']]
                            for key in ('m_VectorParams', 'm_MatrixParams'):
                                for value in cb[key]:
                                    reg, component = divmod(value['m_Index'], 16)
                                    registers[f'cb{index}[{reg}].' + 'xyzw'[component // 4]] = names[value['m_NameIndex']]
                        mapping = {'shader': name, 'pass': shader_pass['m_State']['m_Name'],
                                   'stage': stage, 'blob': sub['m_BlobIndex'], 'registers': registers,
                                   'textures': {str(v['m_Index']): names[v['m_NameIndex']] for v in sub['m_TextureParams']}}
                        # Keep the first complete binding map for each program.
                        file = directory / f'{name}-{sub["m_BlobIndex"]:02}-bindings.json'
                        if not file.exists():
                            file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), 'utf8')
        unique = {}
        for index, program in enumerate(programs.m_SubPrograms):
            data = program.m_ProgramCode
            begin = data.find(b'DXBC')
            assert 0 <= begin <= 16
            length = struct.unpack_from('<I', data, begin + 24)[0]
            assert begin + length == len(data)
            dxbc = data[begin:begin + length]
            digest = hashlib.sha256(dxbc).hexdigest()
            if digest not in unique:
                file = f'{name}-{index:02}.asm'
                (directory / file).write_text(disassemble(dxbc), 'utf8')
                unique[digest] = file
            rows.append({'shader': name, 'subprogram': index, 'type': int(program.m_ProgramType),
                         'keywords': program.m_Keywords, 'dxbc_sha256': digest, 'file': unique[digest]})
    (directory / 'index.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), 'utf8')
    print('DXBC_DISASSEMBLED', len(rows), 'UNIQUE', len(set(r['file'] for r in rows)))


if __name__ == '__main__':
    main()
