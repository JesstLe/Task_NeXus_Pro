"""Read-only name evidence from already decoded ordinary client TextAssets.

No DLL execution. Writes only derived evidence below chain-sword-star/names.
"""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/game-research/python'))
import UnityPy

OUT = ROOT / 'artifacts/game-research/chain-sword-star/names'
CAB = ROOT / 'artifacts/game-research/combat/fab72152d7112058/CAB-1bb1a21f2a4fdd434d44819c092abedd'
TARGETS = {'weaponskin', 'rareskin', 'colorfulskinconfig', 'rareskinpreview',
           'rareskincaptureconfig', 'weaponconfig', 'weaponitem', 'herocustom',
           'herofashion', 'fashionconfig', 'heroconfig', 'itemqualityresource', 'characterconfig'}
TERMS = ['链剑', '谪星', 'chain', 'zhulong', 'lianshejian', 'saibo', 'baotajian']

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source_stat = CAB.stat()
    raw_cab = CAB.read_bytes()
    env = UnityPy.load(raw_cab)
    rows = []
    for path, ref in env.container.items():
        if Path(path).stem.lower() not in TARGETS:
            continue
        obj = ref.deref()
        assert obj.type.name == 'TextAsset'
        raw = obj.get_raw_data()
        name_len, = struct.unpack_from('<I', raw)
        name = raw[4:4+name_len].decode('utf-8')
        pos = (4+name_len+3)//4*4
        payload_len, = struct.unpack_from('<I', raw, pos)
        payload = raw[pos+4:pos+4+payload_len]
        assert len(payload) == payload_len and not any(raw[pos+4+payload_len:])
        (OUT / (name+'.bytes')).write_bytes(payload)
        hits=[]
        for term in TERMS:
            for encoding in ['utf-8','utf-16-le']:
                needle=term.encode(encoding)
                for match in re.finditer(re.escape(needle),payload,re.I if term.isascii() else 0):
                    hits.append({'term':term, 'encoding':encoding, 'payload_offset':hex(match.start()),
                                 'context':payload[max(0,match.start()-90):match.end()+150].decode(encoding,'replace')})
        rows.append({'path':path,'name':name,'path_id':str(obj.path_id),'object_offset':hex(obj.byte_start),
                     'object_bytes':obj.byte_size,'payload_offset_in_object':hex(pos+4),
                     'payload_cab_offset':hex(obj.byte_start+pos+4),'payload_bytes':len(payload),
                     'payload_sha256':digest(payload),'head64':payload[:64].hex(), 'literal_matches':hits,
                     'export':str(OUT/(name+'.bytes'))})
    report={'source_cab':str(CAB),'cab_bytes':len(raw_cab),'cab_sha256':digest(raw_cab),
            'source_stat_unchanged':CAB.stat().st_mtime_ns==source_stat.st_mtime_ns,
            'format_status':'TextAsset boundaries validated; XLS custom payload schema unresolved',
            'exports':rows}
    (OUT/'xls-evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2))

if __name__=='__main__':main()
