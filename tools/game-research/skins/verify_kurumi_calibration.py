"""Source-backed decoding checks plus native face-calibration verification."""
import json,struct,sys
from pathlib import Path
from decode_star_face_presets import parse
from compile_kurumi import FACE,OUT

data=json.loads((OUT/'customer-face.json').read_text('utf8'))
source=json.loads((OUT/'face-calibration/hutao-source-presets.json').read_text('utf8'))
assert len(source)==10
expected=sorted(int(i) for i in data['parameters'])
assert all(p['ids']==expected for p in source)
record=None
for _,_,blob in parse((FACE/'avatar_face_custom_data_archive.bytes').read_bytes()):
    fields=parse(blob)
    if (2,2,b'female_asian_onmyoji') in fields:record=fields;break
assert record
ids=[v for f,w,v in record if f==6 and w==0]
quantized=[v for f,w,v in record if f==8 and w==0]
entries=[v for f,w,v in record if f==7 and w==2]
checks=[]
for ident in [210001,210002,210003,210101,210102,210103,210104]:
    i=ids.index(ident);schema=data['schemas'][str(ident)];lo,hi=schema['ranges']['4']
    actual=dict((f,struct.unpack('<f',v)[0]) for f,w,v in parse(entries[i]) if w==5)
    for side in range(2):
        decoded=lo+(hi-lo)*quantized[i*2+side]/100
        error=abs(decoded-actual[side+1])
        assert error<abs(hi-lo)/100+1e-6,(ident,decoded,actual[side+1])
        checks.append({'parameter':ident,'side':side+1,'quantized':quantized[i*2+side],'decoded':decoded,'shipped_float':actual[side+1],'error':error})
report={'hutao_preset_order_matches':len(source),'source_scalar_range_checks':checks,
        'geometry_layer':'reference-authored and reversible; not proof of exact game importer equivalence'}
(OUT/'face-calibration/decoding-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print('KURUMI_SOURCE_RANGE_CHECKS_PASS',len(checks))
