"""Build an allowlisted static viewer without exporting research provenance."""
import base64
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'artifacts/game-research/chain-sword-star/preview/portable.html'
DEST = ROOT / 'sites/chain-sword-viewer/dist'


def read_constant(page, name):
    marker = ('const ' if name in ('skinData', 'meshes') else ', ') + name + '='
    start = page.index(marker) + len(marker)
    return json.JSONDecoder().raw_decode(page[start:])[0]


def main():
    page = SOURCE.read_text('utf-8')
    data = {k: read_constant(page, k) for k in ('skinData', 'meshes', 'textureURI', 'fxBindings', 'fxImages', 'bodyBindings')}
    ids = {'assembly': 'assembly', '-4571312367449093429': 'blade', '-7515988328550622986': 'accessory'}
    ids.update({k: f'effect-{i}' for i, k in enumerate(data['fxBindings'])})
    labels = {'assembly': '完整模型', 'blade': '主刃', 'accessory': '配件'}
    mesh = {}
    for old, new in ids.items():
        m = data['meshes'][old]
        mesh[new] = {k: m[k] for k in ('vertices', 'uvs', 'normals', 'faces', 'texture')}
        mesh[new].update(key=new, name=labels.get(new, '效果'))
        if old == 'assembly':
            mesh[new]['parts'] = ['blade', 'accessory']

    texture_ids = {}
    image_paths = {}
    (DEST / 'textures').mkdir(parents=True, exist_ok=True)

    def texture_ref(old):
        if old not in texture_ids:
            key = f't{len(texture_ids):02}'
            uri = data['fxImages'][old]
            assert uri.startswith('data:image/png;base64,')
            raw = base64.b64decode(uri.split(',', 1)[1])
            # Strip ancillary PNG chunks, including possible source metadata.
            assert raw.startswith(b'\x89PNG\r\n\x1a\n')
            chunks = [raw[:8]]
            pos = 8
            while pos < len(raw):
                size = int.from_bytes(raw[pos:pos+4], 'big')
                kind = raw[pos+4:pos+8]
                if kind in (b'IHDR', b'PLTE', b'tRNS', b'IDAT', b'IEND'):
                    chunks.append(raw[pos:pos+size+12])
                pos += size + 12
            (DEST / 'textures' / f'{key}.png').write_bytes(b''.join(chunks))
            texture_ids[old] = key
            image_paths[key] = f'./textures/{key}.png'
        return texture_ids[old]

    def binding(b):
        return {
            'floats': b['floats'], 'colors': b['colors'],
            'shader_keywords': b.get('shader_keywords', []),
            'textures': {role: {'key': texture_ref(v['path_id'])} for role, v in b['textures'].items() if v.get('path_id') in data['fxImages']}
        }

    fx = {ids[k]: binding(b) for k, b in data['fxBindings'].items()}
    body = {ids[k]: binding(b) for k, b in data['bodyBindings'].items()}
    base = next(k for k, uri in data['fxImages'].items() if uri == data['textureURI'])
    base_path = image_paths[texture_ref(base)]
    motion = {
        'meshes': {ids[k]: {p: m[p] for p in ('weights', 'indices')} for k, m in data['skinData']['meshes'].items() if k in ids},
        'clips': [{
            'name': ['出现', '待机', '循环'][i], 'duration': c['duration'],
            'bounds': c['bounds'], 'times': c['times'],
            'palettes': {ids[k]: v for k, v in c['palettes'].items() if k in ids}
        } for i, c in enumerate(data['skinData']['clips'])]
    }
    payload = dict(meshes=mesh, skinData=motion, textureURI=base_path, fxBindings=fx, bodyBindings=body, fxImages=image_paths)
    (DEST / 'model.json').write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), 'utf-8')

    js = Path(__file__).with_name('preview_viewer.js').read_text('utf-8')
    js = js[:js.index('for(const kind of')]
    js = js.replace('// Offline, authored WebGL viewer. It interprets exported data only.', '')
    js = re.sub(r'^\s*//.*$', '', js, flags=re.M)
    js = js.replace('m.path_id', 'm.key').replace('.source_path_ids', '.parts').replace('.path_id', '.key')
    js = js.replace("c.name.replace('male_chainsword_presentation_','')", 'c.name')
    js = js.replace("m.name.replace('m_-1361945933@','')", 'm.name')
    js = js.replace("for(const [id,m] of Object.entries(meshes)) {", "for(const [id,m] of Object.entries(meshes).filter(([id])=>['assembly','blade','accessory'].includes(id))) {")
    js = re.sub(r' window.previewState=\{[^\n]+\};', '', js)
    start = js.index('function updateModeNote()')
    end = js.index('function resize()', start)
    js = js[:start] + """let viewBounds=null;
function fitCamera(){if(!viewBounds)return;const [low,high]=viewBounds;gl.uniform3fv(uniforms.center,new Float32Array(low.map((v,i)=>(v+high[i])/2)));const span=low.map((v,i)=>high[i]-v);gl.uniform1f(uniforms.radius,Math.max(span[1],Math.hypot(span[0],span[2])/Math.max(.1,canvas.width/canvas.height))/2||1);}
function selectMesh(id){active=id;const m=meshes[id],low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];for(const v of m.vertices)v.forEach((x,i)=>{low[i]=Math.min(low[i],x);high[i]=Math.max(high[i],x);});viewBounds=[low,high];fitCamera();$('fxMode').disabled=id!=='assembly'||poseIndex>=0;$('animate').disabled=id!=='assembly'||poseIndex>=0;render();}
""" + js[end:]
    js = js.replace('if(ready)makeTarget();render();}', 'if(ready){makeTarget();fitCamera();}render();}')
    js = js.replace("window.previewLoadedTextureCount=(window.previewLoadedTextureCount||0)+1;if(id==='base')window.previewTextureLoaded=true;", "loadedTextures++;canvas.dataset.textures=loadedTextures;if(loadedTextures===Object.keys(fxImages).length+1)$('loading').hidden=true;")
    js = js.replace('window.previewTextureError=id;', "$('error').textContent='贴图加载失败，请刷新重试';$('error').hidden=false;")
    js = js.replace('let clock=0, playing=false, savedTime=0;', 'let clock=0,loadedTextures=0;')
    js = js.replace('let poseIndex=-1,poseTime=0,posePlaying=false,poseLast=0;', 'let poseIndex=-1,poseTime=0;')
    js = js.replace("此浏览器未提供 WebGL；可查看下方三视角图片。", '此浏览器暂不支持 3D 预览，请更换浏览器后重试。')
    start = js.index("}catch(e){$('error')")
    js = js[:start] + Path(__file__).with_name('public_viewer_controls.js').read_text('utf-8')
    js = "async function main(){\nconst response=await fetch('./model.json');if(!response.ok)throw Error('模型加载失败');const {meshes,skinData,textureURI,fxBindings,bodyBindings,fxImages}=await response.json();\n" + js + "\n}\nmain().catch(()=>{document.getElementById('loading').hidden=true;const el=document.getElementById('error');el.textContent='模型加载失败，请刷新重试';el.hidden=false;});\n"
    (DEST / 'app.js').write_text(js, 'utf-8')
    # No raw resource identities or provenance may cross the publication boundary.
    for path in (DEST / 'model.json', DEST / 'app.js'):
        content = path.read_text('utf-8')
        for term in ('source_path', 'path_id', 'pathID', 'CAB-', 'Naraka', 'bingjian', 'zhulong', 'source_sha256', 'D:\\', 'E:\\', 'C:\\'):
            assert term not in content, (path.name, term)
        for old in ids:
            if old != 'assembly':
                assert old not in content, (path.name, 'original object identity')
    print(json.dumps({'files': len(list(DEST.rglob('*.*'))), 'textures': len(image_paths), 'meshes': len(mesh), 'clips': len(motion['clips']), 'bytes': sum(p.stat().st_size for p in DEST.rglob('*') if p.is_file()), 'privacy_scan': 'passed'}))


if __name__ == '__main__':
    main()
