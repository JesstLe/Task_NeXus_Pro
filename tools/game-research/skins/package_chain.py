"""Create a small, inspectable model delivery from verified candidate exports."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
import skin_probe as sp

BASE=sp.OUT
EX=BASE/'export'
DEST=BASE/'deliverables/chain-sword-bingjian'
DEST.mkdir(parents=True,exist_ok=True)
rows=json.loads((EX/'manifest.json').read_text('utf-8'))
ids={'-4571312367449093429','-7515988328550622986'}
records=[]
delivered=set()

def copy_file(source, relative):
    target=DEST/relative
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,target)
    delivered.add(target.relative_to(DEST).as_posix())

def write_file(relative, content):
    target=DEST/relative
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(content,encoding='utf-8')
    delivered.add(target.relative_to(DEST).as_posix())

for row in rows:
    if row['bundle']!='d/7/d76238beb9fde3c5':continue
    if row['type']=='Mesh' and 'obj' in row['exports']:
        source=EX/row['exports']['obj']
        target=DEST/source.name
        content=source.read_text('utf-8')
        if row['path_id'] in ids:
            content='mtllib bingjian_preview.mtl\nusemtl bingjian_preview\n'+content
        write_file(target.name,content)
        records.append({**row,'delivered_obj':target.name})
    elif row['type']=='Material' and 'json' in row['exports']:
        source=EX/row['exports']['json'];copy_file(source,source.name)
        records.append(row)
    elif row['type']=='Texture2D' and 'png' in row['exports']:
        source=EX/row['exports']['png'];copy_file(source,'textures/'+source.name)
        records.append({**row,'delivered_png':'textures/'+source.name})
for suffix in ('d','mask','nx'):
    name=f'wp_chainsword_bingjian_{suffix}.png'
    copy_file(BASE/'shared-textures'/name,name)
fx_manifest=BASE/'preview-textures/textures.json'
if fx_manifest.exists():
    for texture in json.loads(fx_manifest.read_text('utf-8')):
        copy_file(BASE/'preview-textures'/texture['png'],'textures/'+texture['png'])
    copy_file(fx_manifest,'evidence/fx-textures.json')
for source,relative in [
    ('render-research/matcap/crystal_common_04_d.png','textures/crystal_common_04_d.png'),
    ('render-research/matcap/texture-audit.json','evidence/matcap-texture.json'),
    ('render-research/shader-summary.json','evidence/shader-summary.json'),
    ('render-research/exact-variant-bindings.json','evidence/shader-variant-bindings.json'),
    ('render-research/channel-evidence.json','evidence/shader-channel-evidence.json'),
    ('render-research/verification.json','evidence/shader-verification.json'),
    ('render-research/animations/summary.json','evidence/animation-summary.json'),
    ('render-research/animations/clips.json','evidence/animation-clips.json'),
    ('render-research/animations/players.json','evidence/animation-players.json'),
    ('continuation/skin-motion.json','evidence/skin-motion.json'),
    ('continuation/summary.json','evidence/battle-and-star-followup.json'),
    ('continuation/motion-verification.json','evidence/motion-verification.json'),
]:
    if (BASE/source).exists():copy_file(BASE/source,relative)
write_file('bingjian_preview.mtl','newmtl bingjian_preview\nKa 0.2 0.2 0.2\nKd 1 1 1\nKs 0.15 0.15 0.15\nNs 24\nd 1\nillum 2\nmap_Kd wp_chainsword_bingjian_d.png\n')
proof={'status':'已确认客户端链剑神品条目；正式名称仍为占坑；上线状态未由本地文件证明',
       'skin_id':2312127,'table_name':'WeaponSkin_WeaponSkin','display_name':'【占坑】',
       'replacement':'wp_presentation_chainsword_bingjiancut','quality_value':5,'quality_name':'神品',
       'weapon_type':128,'weapon_type_name':'链剑','records':records,
       'identity_evidence_report':'docs/skins/chain-sword-star/name-evidence.md',
       'texture_evidence':json.loads((BASE/'shared-textures/texture-audit.json').read_text('utf-8')),
       'verified_binding':{'renderer_path_id':'644827624814629885','mesh_path_id':'-4571312367449093429',
          'material_path_id':'-4453479340281882853','main_texture_file_id':6,'main_texture_path_id':'-2610321893294531355'},
       'limitations':['MTL仅还原已核验的主色贴图绑定；未复现冰、水、透明和体积着色器。',
                      'OBJ仅网格与UV；HTML可播放主刃原始展示动作，配件静态；战斗粒子动画未接入；水效播放器在原始数据中禁用。',
                      'HTML材质模式为离线移植和近似；完整游戏场景光照、后处理、粒子和展示时序尚未复原。']}
write_file('source-evidence.json',json.dumps(proof,ensure_ascii=False,indent=2))
write_file('README.txt','链剑神品 2312127 / bingjian\n\n配置显示名【占坑】，展示替换项 wp_presentation_chainsword_bingjiancut。品质值5=神品，武器类型128=链剑。正式名与上线时间未知。\n\n双击 preview.html 离线预览、旋转和缩放；具体支持的材质与动画以预览内状态为准。preview.png 是本地浏览器渲染图，不是游戏截图。\n\n打开 m_-1361945933@wp_chainsword_bingjian_01__-4571312367449093429.obj 查看主体；配件为另一个 wp_chainsword_bingjian OBJ。\n共7个OBJ，另5个为冰/水等特效网格。主体和配件已加入简化MTL，引用实际_MainTex。\n\n根目录和 textures/ 保存原始贴图；材质JSON保存原参数；evidence/ 保存纹理来源、Shader绑定和已提取动画曲线。MTL只支持主贴图，不包含HTML里的冰晶效果。\n\nHTML材质模式是离线移植和近似，尚未完整复原游戏场景光照、后处理、粒子和展示时序。名称及身份确认见source-evidence.json。\n')
for filename,target in [('portable.html','preview.html'),('bingjian-rendered-preview.png','preview.png'),('bingjian-show-motion.gif','show-motion.gif'),('preview-audit.json','preview-audit.json'),('browser-verification.json','evidence/browser-verification.json'),('portable-audit.json','evidence/portable-audit.json')]:
    source=BASE/'preview'/filename
    if source.exists():copy_file(source,target)
files=[{'path':relative,'bytes':(DEST/relative).stat().st_size,'sha256':hashlib.sha256((DEST/relative).read_bytes()).hexdigest()} for relative in sorted(delivered)]
write_file('delivery-manifest.json',json.dumps({'files':files},ensure_ascii=False,indent=2))
archive=DEST.parent/'chain-sword-bingjian.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for relative in sorted(delivered):
        z.write(DEST/relative,arcname=DEST.name+'/'+relative)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
audit={'zip':str(archive),'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'files':len(delivered),'crc':'passed'}
(DEST.parent/'chain-sword-bingjian.package-audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
print(json.dumps(audit))
