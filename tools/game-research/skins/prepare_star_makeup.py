import json,struct,sys,re
from pathlib import Path
from decode_star_face_presets import parse,walk,summary,OUT
sys.stdout.reconfigure(encoding='utf-8')
body=json.loads((OUT.parent.parent/'bindings/6013940812802743117.json').read_text('utf-8'));selected=set(body['FaceParamIDs']);presets=[]
for i in range(1,17):
    name='female_asian_yaodaoji_ss2_%02d'%i;fields=parse((OUT/(name+'.pb')).read_bytes());ids=[v for f,w,v in fields if f==6 and w==0];vals=[v for f,w,v in fields if f==7 and w==2];assert len(ids)==len(vals)
    values={}
    for ident,blob in zip(ids,vals):
        sub=parse(blob);values[str(ident)]={str(f):struct.unpack('<f',v)[0] for f,w,v in sub if w==5}
    presets.append({'name':name,'parameters':values,'selected_parameters':{k:v for k,v in values.items() if int(k) in selected}})
(OUT/'makeup-presets.json').write_text(json.dumps(presets,ensure_ascii=False,indent=2),'utf-8')
configs=[]
for path,fields in walk((OUT/'avatar_face_custom_config_data_archive.bytes').read_bytes()):
    numbers=[v for f,w,v in fields if w==0];strings=[]
    for f,w,v in fields:
        if w!=2:continue
        try:s=v.decode('utf-8')
        except UnicodeDecodeError:continue
        if s and all(c.isprintable() for c in s):strings.append([f,s])
    if any(v in selected for v in numbers) and strings:configs.append({'path':path,'fields':summary(fields)})
(OUT/'makeup-parameter-schema.json').write_text(json.dumps(configs,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({'preset_count':len(presets),'ids_per_preset':len(presets[0]['parameters']),'selected':presets[0]['selected_parameters'],'config_matches':len(configs),'first_configs':configs[:5]},ensure_ascii=False))
