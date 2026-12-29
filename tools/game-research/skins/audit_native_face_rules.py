"""Offline rule boundaries: version layouts, control bindings, protected code."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np

from native_face_schema import FACE,schema,hero_layout,migration_operations,presets,geometry_bindings
from native_face_versions import source_layout,decode_source,migrate_strict,UnverifiedMigration
from native_shader_probe import OUT,BASE,dxbc_checksum,chunks
from audit_native_face import customer_numbers
from kurumi_sources import context
from disassemble_native_face_shader import ShaderProgram,EndianBinaryReader
import pefile
import lz4.block


def digest_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    context()  # Verify the source snapshot still matches the installed test data.
    avatar=next(iter(json.loads((FACE/'ch_f_avatar_data.json').read_text('utf8')).values()))['tree']
    binding_sets=[geometry_bindings(avatar,v) for v in range(5)]
    assert all(b==binding_sets[4] for b in binding_sets)
    versions=[]
    for v in range(5):
        ids=source_layout(v);ops=migration_operations(v)
        assert all(op['id']>=200000 for op in ops)
        versions.append({'version':v,'pairs':len(ids),'operations':ops,
                         'all_migrations_cosmetic_only_in_config':True,
                         'geometry_bindings_identical_to_v4':True,
                         'lip_roughness_range':schema(v)[240002]['ranges']['4'],
                         'strict_migration_supported':all(op['opcode']==1 for op in ops)})
    raw=customer_numbers();source=decode_source(raw)
    assert source['parameters']['240002']=={'1':.5,'2':.5}
    rejected=False
    try:migrate_strict(raw)
    except UnverifiedMigration:rejected=True
    assert rejected,'unverified v2 import must not silently migrate'
    current=next(p for p in presets() if p['name']=='female_asian_onmyoji')
    latest=[1000001,4]+current['quantized']
    assert migrate_strict(latest)==latest
    v3=[1000001,3]+current['quantized'][:-2]
    assert migrate_strict(v3)==latest
    bad_version=list(latest);bad_version[1]=2
    try:decode_source(bad_version)
    except ValueError:pass
    else:raise AssertionError('wrong-version length must fail')
    (OUT/'customer-source-version.json').write_text(json.dumps(source,ensure_ascii=False,indent=2),'utf8')
    protected=[]
    game=Path(r'D:/Games/Steam/steamapps/common/NARAKA BLADEPOINT - Test Server')
    for name in ['UnityPlayer.dll','GameAssembly.dll','GameAssembly_Super.dll']:
        path=game/name;pe=pefile.PE(str(path),fast_load=True)
        sections=[{'name':s.Name.rstrip(b'\0').decode(),'virtual_bytes':s.Misc_VirtualSize,'raw_bytes':s.SizeOfRawData}
                  for s in pe.sections]
        protected.append({'file':name,'sha256':digest_file(path),'sections':sections,
                          'original_text_has_no_file_bytes':all(s['raw_bytes']==0 for s in sections if s['name']=='.text')})
        pe.close()
    checksum_cases=0
    for name in ['lx22standardcharactercustomface','lx22standardcharactereye','lx22standardcharactereyelash','cosmetic_thumbnail']:
        data=json.loads((BASE/(name+'.json')).read_text('utf8'))
        raw=lz4.block.decompress(bytes(data['compressedBlob']),uncompressed_size=data['decompressedLengths'][0][0])
        for prog in ShaderProgram(EndianBinaryReader(raw,endian='<'),(2021,3,0,0)).m_SubPrograms:
            code=prog.m_ProgramCode[6:]
            assert code[:4]==b'DXBC' and dxbc_checksum(code)==code[4:20]
            checksum_cases+=1
    report={'versions':versions,'geometry_binding_count':len(binding_sets[4]),
            'customer_source_roughness':source['parameters']['240002'],
            'customer_v2_migration_rejected_until_semantics_known':rejected,
            'v3_structural_migration_and_v4_identity_checked':True,
            'checksum_matched_original_shader_containers':checksum_cases,
            'native_order_recovered':False,'native_order_blocker':'original executable sections have no file-backed bytes; only protected payload remains',
            'native_method_evidence':protected,
            'evidence_boundary':'No native order inferred from photo similarity or the order yielding preferred geometry.'}
    (OUT/'native-rules-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    print('NATIVE_RULES_AUDIT_PASS',len(binding_sets[4]),'BINDINGS',checksum_cases,'SHADER_CHECKSUMS','V2_STRICT_REJECTED')


if __name__=='__main__':main()
