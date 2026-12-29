"""Decode bounded XLS samples with an observed repeating XOR mask.

The mask is recovered from zero-dominant WeaponSkin columns, then independently
validated by DDBL/version/UTF-16 table names in every selected payload.
Does not claim an official format or execute game code.
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import struct

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/chain-sword-star/names'

def read_str(data,pos):
    n,=struct.unpack_from('<I',data,pos)
    assert n<10000 and pos+4+n*2<=len(data)
    return data[pos+4:pos+4+n*2].decode('utf-16-le'),pos+4+n*2

def main():
    d=(OUT/'WeaponSkin.bytes').read_bytes()
    period=592
    key=bytes(collections.Counter(d[i::period]).most_common(1)[0][0] for i in range(period))
    assert key.startswith(b'WeaponSkin') and key.endswith(str(len(d)).encode())
    seed=key[len('WeaponSkin'):-len(str(len(d)))]
    assert len(seed)==575 and re.fullmatch(b'[0-9a-f]+',seed)
    rows=[]
    for f in sorted(OUT.glob('*.bytes')):
        raw=f.read_bytes()
        mask=f.stem.encode()+seed+str(len(raw)).encode()
        plain=bytes(x^mask[i%len(mask)] for i,x in enumerate(raw))
        assert plain[:8]==b'DDBL\x01\0\0\0'
        name,pos=read_str(plain,8)
        assert name==f.stem
        count,=struct.unpack_from('<I',plain,pos);pos+=4
        assert count<100
        tables=[]
        for _ in range(count):
            off,=struct.unpack_from('<I',plain,pos);pos+=4
            label,pos=read_str(plain,pos)
            assert pos<=off<len(plain)
            tables.append({'name':label,'offset':hex(off)})
        dest=OUT/(f.stem+'.decoded.bin');dest.write_bytes(plain)
        # Strings are evidence only until the containing row schema is checked.
        hits=[]
        for term in ['链剑','谪星','断昼吟','chainsword','bingjian','zhulong','lianshejian','saibo','baotajian']:
            needle=term.encode('utf-16-le')
            for match in re.finditer(re.escape(needle),plain,re.I if term.isascii() else 0):
                a=max(0,match.start()-140);a+=(match.start()-a)%2
                b=min(len(plain),match.end()+260);b-=(b-a)%2
                hits.append({'term':term,'decoded_payload_offset':hex(match.start()),
                             'context_offset':hex(a),'context':plain[a:b].decode('utf-16-le','replace')})
        rows.append({'name':name,'source':str(f),'source_sha256':hashlib.sha256(raw).hexdigest(),
                     'decoded':str(dest),'decoded_sha256':hashlib.sha256(plain).hexdigest(),
                     'mask_period':len(mask),'header_end':hex(pos),'tables':tables,'matches':hits})
    report={'mask_seed_ascii':seed.decode(),'mask_seed_bytes':len(seed),
            'mask_rule':'table_name_utf8 + seed_ascii + decimal_source_payload_length',
            'mask_recovery':'dominant byte per offset modulo 592 in WeaponSkin; header independently validates on all selected tables',
            'files':rows}
    (OUT/'decoded-evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{'name':r['name'],'tables':r['tables'],'hits':collections.Counter(m['term'] for m in r['matches'])} for r in rows],ensure_ascii=True,indent=2))

if __name__=='__main__':main()
