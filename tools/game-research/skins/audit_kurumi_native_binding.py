"""Export current texture flags, source cosmetic structures and Burst entries."""
import hashlib,json,re,struct
from pathlib import Path
from kurumi_sources import context,typed
import export_star_feature_prefabs as ef
from native_face_schema import FACE
from decode_star_face_presets import parse
import pefile,capstone

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/kurumi-custom-5s/native-face/model-integration'


def proto_tree(data):
    result={}
    for f,w,v in parse(data):
        if w==5:value=struct.unpack('<f',v)[0]
        elif w==0:value=v
        elif w==2:
            try:s=v.decode('utf8')
            except UnicodeDecodeError:s=None
            if s is not None and (not s or all(c.isprintable() for c in s)):value=s
            else:value=proto_tree(v)
        else:raise ValueError(w)
        result.setdefault(str(f),[]).append(value)
    return result


def main():
    OUT.mkdir(exist_ok=True)
    base=OUT.parent.parent;c=json.loads((base/'source/cosmetics/assets.json').read_text('utf8'))
    assets=ef.FeatureAssets(context());textures=[]
    try:
        for path,meta in c['images'].items():
            tree=typed(assets.open(meta['bundle']).objects[int(meta['path_id'])])
            textures.append({'path':path,'file':meta['file'],'color_space':tree['m_ColorSpace'],
                             'settings':tree['m_TextureSettings'],'bundle':meta['bundle'],'path_id':meta['path_id']})
    finally:assets.close()
    (OUT/'texture-bindings.json').write_text(json.dumps(textures,ensure_ascii=False,indent=2),'utf8')
    raw=(FACE/'avatar_face_custom_default_data_archive.bytes').read_bytes()
    (OUT/'default-override-structure.json').write_text(json.dumps({'source_sha256':hashlib.sha256(raw).hexdigest(),
        'warning':'source example hero is 1000004, not a verified Kurumi runtime default; do not apply as customer defaults',
        'fields':proto_tree(raw)},ensure_ascii=False,indent=2),'utf8')
    path=Path(r'D:/Games/Steam/steamapps/common/NARAKA BLADEPOINT - Test Server/NarakaBladepoint_Data/Plugins/x86_64/lib_burst_generated.dll')
    data=path.read_bytes();pe=pefile.PE(data=data);md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64);md.detail=True
    entries=[]
    for e in pe.DIRECTORY_ENTRY_EXPORT.symbols:
        instructions=list(md.disasm(pe.get_data(e.address,32),e.address))
        row={'hash_or_name':e.name.decode() if e.name else None,'rva':hex(e.address)}
        for i in instructions:
            if i.mnemonic=='call' and i.operands and i.operands[0].type==capstone.x86.X86_OP_MEM and i.operands[0].mem.base==capstone.x86.X86_REG_RIP:
                slot=i.address+i.size+i.operands[0].mem.disp;raw_slot=pe.get_data(slot,8)
                value=struct.unpack('<Q',raw_slot)[0] if len(raw_slot)==8 else 0
                row.update(dispatch_slot_rva=hex(slot),initial_target_rva=hex(value-pe.OPTIONAL_HEADER.ImageBase) if value else None);break
        entries.append(row)
    strings=[m.group().decode() for m in re.finditer(rb'[\x20-\x7e]{10,}',data)]
    report={'source_sha256':hashlib.sha256(data).hexdigest(),'exports':entries,
            'named_transform_callbacks':[s for s in strings if 'TransformAccess::' in s],
            'face_job_identified':False,'binary_executed':False,
            'limitation':'hash export names and native job layouts are not mapped to AvatarFace; do not call unidentified functions'}
    slots={int(e['dispatch_slot_rva'],16):e['hash_or_name'] for e in entries if e.get('dispatch_slot_rva')}
    section=next(s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text')
    assignments=[];previous=None;md.skipdata=True
    for i in md.disasm(section.get_data(),section.VirtualAddress):
        if i.id==0:previous=None;continue
        if i.mnemonic=='mov' and len(i.operands)==2 and i.operands[0].type==capstone.x86.X86_OP_MEM and i.operands[0].mem.base==capstone.x86.X86_REG_RIP:
            slot=i.address+i.size+i.operands[0].mem.disp
            if slot in slots and previous and previous.mnemonic=='lea' and previous.operands[1].type==capstone.x86.X86_OP_MEM and previous.operands[1].mem.base==capstone.x86.X86_REG_RIP and i.operands[1].type==capstone.x86.X86_OP_REG and i.operands[1].reg==previous.operands[0].reg:
                target=previous.address+previous.size+previous.operands[1].mem.disp
                assert section.VirtualAddress<=target<section.VirtualAddress+section.SizeOfRawData
                assignments.append({'export_hash':slots[slot],'slot_rva':hex(slot),'initializer_write_rva':hex(i.address),'native_target_rva':hex(target)})
        previous=i
    report['static_dispatch_assignments']=assignments
    report['mapped_hash_exports']=len({v['export_hash'] for v in assignments})
    report['face_job_identified']=False
    (OUT/'burst-entry-audit.json').write_text(json.dumps(report,indent=2),'utf8')
    from compile_kurumi import face_geometry
    params=json.loads((OUT.parent/'customer-source-version.json').read_text('utf8'))['parameters']
    parts,_,_=face_geometry(params)
    (OUT/'eye-attribute-bindings.json').write_text(json.dumps(next(p for p in parts if p['name']=='eyes_lm1'),ensure_ascii=False),'utf8')
    print('SOURCE_BINDING_AUDIT_READY',len(textures),'TEXTURES',len(entries),'BURST_EXPORTS',len(assignments),'STATIC_TARGET_ASSIGNMENTS')


if __name__=='__main__':main()
