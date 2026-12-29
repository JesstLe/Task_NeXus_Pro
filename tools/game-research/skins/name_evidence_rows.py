"""Validate DDBL numeric row directories and extract selected row evidence."""
from pathlib import Path
import hashlib
import json
import re
import struct

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/chain-sword-star/names'
KEYWORDS=['链剑','谪星','bingjian','zhulong','lianshejian','saibo','baotajian','蓝梦','lanmeng','punch','拳刃','zhenmo']

def strings(data,base):
    hits=[]
    for off in range(len(data)-4):
        n,=struct.unpack_from('<I',data,off)
        if not 2<=n<=2000 or off+4+n*2>len(data):continue
        try:s=data[off+4:off+4+n*2].decode('utf-16-le')
        except UnicodeDecodeError:continue
        if not all(c.isprintable() or c in '\n\t\r' for c in s):continue
        if sum(c.isalnum() or c in '_/<>.=-#·【】（）。，、！：；？\\ ' for c in s)<len(s)*.8:continue
        hits.append({'offset':hex(base+off),'char_length':n,'value':s})
    return hits

def main():
    report=json.loads((OUT/'decoded-evidence.json').read_text('utf-8'))
    allrows=[];tables=[]
    for f in report['files']:
        data=Path(f['decoded']).read_bytes()
        for ti,t in enumerate(f['tables']):
            start=int(t['offset'],16)
            end=int(f['tables'][ti+1]['offset'],16) if ti+1<len(f['tables']) else len(data)
            count,size=struct.unpack_from('<II',data,start)
            if size!=count*8:
                tables.append({'file':f['name'],'table':t['name'],'status':'unsupported_key_directory','count':count,'size':size})
                continue
            pos=start+8+size; rows=[]
            for i in range(count):
                ident,length=struct.unpack_from('<II',data,start+8+i*8)
                assert pos+length<=end
                row=data[pos:pos+length]
                rid,=struct.unpack_from('<I',row)
                assert rid==ident, (f['name'],t['name'],i,ident,rid)
                ss=strings(row,pos)
                rowinfo={'file':f['name'],'table':t['name'],'id':ident,'row_index':i,'offset':hex(pos),
                         'length':length,'sha256':hashlib.sha256(row).hexdigest(),
                         'strings':ss,'raw_head64':row[:64].hex()}
                rows.append(rowinfo);allrows.append(rowinfo);pos+=length
            assert pos==end,(t['name'],hex(pos),hex(end))
            tables.append({'file':f['name'],'table':t['name'],'status':'row_ids_lengths_and_end_validated',
                           'count':count,'offset':hex(start),'end':hex(end)})
    selected=[r for r in allrows if r['id'] in [2312127,2312113] or any(term in s['value'] for s in r['strings'] for term in KEYWORDS)]
    (OUT/'table-row-audit.json').write_text(json.dumps(tables,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'all-rows.json').write_text(json.dumps(allrows,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'selected-rows.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(tables,ensure_ascii=False,indent=2))
    print('TOTAL',len(allrows),'SELECTED',len(selected))
    print(json.dumps([r for r in selected if r['id'] in [2312127,2312113]],ensure_ascii=False,indent=2))

if __name__=='__main__':main()
