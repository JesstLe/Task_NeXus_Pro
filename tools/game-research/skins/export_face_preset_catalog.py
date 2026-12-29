"""Export all 16 existing presets and reuse existing renders; never launch Blender."""
from pathlib import Path
import json,csv,zipfile,hashlib,sys
from PIL import Image,ImageDraw,ImageFont
from blender_star_parameters import evaluate
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103';FACE=BASE/'blender/source/features/face';OUT=BASE/'blender/top-star-analysis/presets-16';OUT.mkdir(exist_ok=True)
rules=json.loads((BASE/'assets/ch_f_japan_yaodaoji_lv_ss2_rule.json').read_text('utf8'));presets=json.loads((FACE/'makeup-presets.json').read_text('utf8'));features=json.loads((BASE/'blender/source/features/compiled-features.json').read_text('utf8'));shape_data=json.loads((FACE/'compiled-face.json').read_text('utf8'));rule=rules['ruleGroups'][1]['ruleDatas'][0];groups={}
for value in range(1000):groups.setdefault(int(round(evaluate(rule,[975,value,975,1],rules['dimensionIdConfigs'])['value'])),[]).append(value)
examples=[100,200,300,400,550,600,700,750,800,850,900,925,950,963,975,999];rows=[];records=[];geometry=[]
for index in range(16):
    numbers=groups[index];assert numbers==list(range(min(numbers),max(numbers)+1));seed=[975,examples[index],975,1];assert int(round(evaluate(rule,seed,rules['dimensionIdConfigs'])['value']))==index
    signature=hashlib.sha256(json.dumps([part['shapes'][index] for part in shape_data['parts']],separators=(',',':')).encode()).hexdigest()
    if signature not in geometry:geometry.append(signature)
    quality='良品' if index<4 else '优品' if index<8 else '极品' if index<12 else '神品'
    row={'预设':f'{index+1:02d}','二孔妆发范围':f'{min(numbers):03d}–{max(numbers):03d}','示例妆发值':examples[index],'妆发品质':quality if index else '000为初始；001–124良品','完整组合示例':' / '.join(map(str,seed)),'源预设':presets[index]['name']};rows.append(row)
    records.append({'preset':index+1,'makeup_range':[min(numbers),max(numbers)],'example_values':seed,'source_name':presets[index]['name'],'selected_face_parameters':presets[index]['selected_parameters'],'full_face_parameters':presets[index]['parameters'],'hair_configuration':features['hair_configs'][index],'reconstructed_geometry_group':geometry.index(signature)+1})
with (OUT/'16套妆发数值表.csv').open('w',encoding='utf-8-sig',newline='') as file:
    writer=csv.DictWriter(file,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
(OUT/'16套妆发参数.json').write_text(json.dumps({'presets':records,'notes':['These are source-authored presets, not proof that the game exposes a free face editor.','The 16 compiled previews contain 2 distinct face geometry groups; most variation is makeup, hair and eye parameters.','Only the second star value selects this index; the same value also influences other appearance effects.']},ensure_ascii=False,indent=2),'utf8')
(OUT/'使用说明.txt').write_text('只改第二孔“妆发”即可切换16套预设。其他孔可先固定为颜色975、载机975、超频炽光1。\nCSV给出每套区间和可直接填写的示例；JSON包含16套源面部参数和头发配置。\n编号01–16是原预设顺序，不是新增的品质等级。第13–16套为当前测试规则的神品妆发。\n这些是星格选择的预置妆发方案，不能据此认定游戏已开放自由捏脸或捏脸码导入。\n当前还原中，16套面部几何实际归为2组，主要区别是眼部参数，不能称为16张完全不同的脸。\n面部截图从已经完成的渲染图裁切，不新增渲染，不改动用户当前场景。\n','utf-8-sig')
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22);image=Image.new('RGB',(960,420),(28,33,37));draw=ImageDraw.Draw(image)
for i,(number,stem) in enumerate([(14,'975-963-975-1'),(15,'975-975-975-1'),(16,'975-999-975-1')]):
    with Image.open(OUT.parent/(stem+'.png')) as source:
        tile=source.convert('RGB').crop((280,300,460,510)).resize((300,350),Image.Resampling.LANCZOS);image.paste(tile,(i*320+10,60))
    draw.text((i*320+15,16),f'预设{number:02d} · 二孔{stem.split("-")[1]}',font=font,fill=(242,240,235))
image.save(OUT/'已有妆发截图对照.png')
archive=OUT/'妖刀姬16套妆发预设.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as zipped:
    for name in ['16套妆发数值表.csv','16套妆发参数.json','使用说明.txt','已有妆发截图对照.png']:zipped.write(OUT/name,name)
with zipfile.ZipFile(archive) as zipped:assert zipped.testzip() is None
sys.stdout.reconfigure(encoding='utf8');print(json.dumps({'preset_count':len(records),'ranges':rows,'distinct_reconstructed_face_geometries':len(geometry),'archive_bytes':archive.stat().st_size},ensure_ascii=False))
