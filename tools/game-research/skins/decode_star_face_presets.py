"""Strict protobuf wire parsing of shipped face presets, without game execution."""
import json,struct,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender/source/features/face'

def varint(data,pos):
    result=0
    for shift in range(0,70,7):
        if pos>=len(data):raise ValueError('truncated varint')
        b=data[pos];pos+=1;result|=(b&127)<<shift
        if not b&128:return result,pos
    raise ValueError('oversize varint')

def parse(data):
    fields=[];pos=0
    while pos<len(data):
        start=pos;tag,pos=varint(data,pos);field,wire=tag>>3,tag&7
        if not field:raise ValueError('zero field')
        if wire==0:value,pos=varint(data,pos)
        elif wire in (1,5):
            size=8 if wire==1 else 4;value=data[pos:pos+size];pos+=size
            if len(value)!=size:raise ValueError('truncated fixed value')
        elif wire==2:
            size,pos=varint(data,pos);value=data[pos:pos+size];pos+=size
            if len(value)!=size:raise ValueError('truncated blob')
        else:raise ValueError('unsupported wire type')
        fields.append((field,wire,value))
    return fields

def summary(fields):
    result=[]
    for f,w,v in fields:
        if w==0:value=v
        elif w==5:value={'float':struct.unpack('<f',v)[0],'hex':v.hex()}
        elif w==1:value={'double':struct.unpack('<d',v)[0],'hex':v.hex()}
        else:
            try:s=v.decode('utf-8');value=s if all(c.isprintable() or c.isspace() for c in s) else {'bytes':len(v),'head':v[:20].hex()}
            except UnicodeDecodeError:value={'bytes':len(v),'head':v[:20].hex()}
        result.append([f,w,value])
    return result

def walk(blob,path=(),depth=0):
    if depth>10:return
    try:fields=parse(blob)
    except (ValueError,IndexError):return
    yield path,fields
    for index,(f,w,v) in enumerate(fields):
        if w==2 and v:
            try:s=v.decode('utf-8')
            except UnicodeDecodeError:s=''
            if s and all(c.isprintable() or c.isspace() for c in s):continue
            yield from walk(v,path+(f,index),depth+1)

def main():
    sys.stdout.reconfigure(encoding='utf-8');data=(OUT/'avatar_face_custom_data_archive.bytes').read_bytes();selected=[]
    for f,w,blob in parse(data):
        if w!=2:continue
        if re.search(rb'female_asian_yaodaoji_ss2_\d\d',blob):
            record=parse(blob);name=next(v.decode() for f,w,v in record if w==2 and re.fullmatch(rb'female_asian_yaodaoji_ss2_\d\d',v))
            (OUT/(name+'.pb')).write_bytes(blob);selected.append({'name':name,'fields':summary(record)})
    (OUT/'face-preset-wire-summary.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps({'found':len(selected),'names':[v['name'] for v in selected]},ensure_ascii=False))
    if selected:
        record=parse((OUT/(selected[0]['name']+'.pb')).read_bytes())
        for f,w,v in record[:5]:
            if w!=2:continue
            try:nested=parse(v)
            except ValueError:continue
            print('nested',f,json.dumps(summary(nested[:6]),ensure_ascii=False))

if __name__=='__main__':main()
