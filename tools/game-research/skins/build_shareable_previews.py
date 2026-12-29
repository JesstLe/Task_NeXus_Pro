"""Package only the anonymous public viewer as two self-contained HTML files."""
import base64
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / 'sites/chain-sword-viewer/dist'
OUT = ROOT / 'artifacts/game-research/chain-sword-star/shareable'

RECORDER = r'''
(() => {
 const button=document.getElementById('record'),canvas=document.getElementById('canvas');
 let recorder=null,stream=null,timer=null;
 const reset=()=>{clearTimeout(timer);stream?.getTracks().forEach(t=>t.stop());stream=null;recorder=null;button.textContent='录制视频';};
 button.onclick=()=>{
  if(recorder){if(recorder.state==='recording'){button.disabled=true;button.textContent='正在保存…';recorder.stop();}return;}
  if(!window.MediaRecorder||!canvas.captureStream){alert('当前浏览器不支持录制，请使用新版 Chrome 或 Edge。');return;}
  const mime=['video/mp4;codecs=avc1.42001E','video/webm;codecs=vp9','video/webm;codecs=vp8','video/webm'].find(t=>MediaRecorder.isTypeSupported(t));
  if(!mime){alert('当前浏览器没有可用的视频编码器。');return;}
  try{
   stream=canvas.captureStream(30);
   recorder=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:8000000});
   const chunks=[];recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
   recorder.onerror=()=>{reset();button.disabled=false;alert('录制失败，请更换浏览器后重试。');};
   recorder.onstop=()=>{const blob=new Blob(chunks,{type:mime}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=document.title+(mime.startsWith('video/mp4')?'.mp4':'.webm');a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);reset();button.disabled=false;};
   recorder.start(1000);button.textContent='停止并保存';timer=setTimeout(()=>{if(recorder?.state==='recording')button.click();},60000);
  }catch(e){reset();button.disabled=false;alert('无法开始录制，请更换浏览器后重试。');}
 };
 window.addEventListener('pagehide',()=>{stream?.getTracks().forEach(t=>t.stop());});
})();
'''


def encode_file(path):
    mime = 'image/png' if path.suffix == '.png' else 'application/octet-stream'
    return f'data:{mime};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def inline_assets(value):
    if isinstance(value, dict):
        return {k: inline_assets(v) for k, v in value.items()}
    if isinstance(value, list):
        return [inline_assets(v) for v in value]
    if isinstance(value, str) and value.startswith('./'):
        asset = (DIST / value).resolve()
        assert asset.is_relative_to(DIST.resolve()) and asset.is_file(), value
        return encode_file(asset)
    return value


def build(kind, filename):
    character = kind == 'yunqing'
    page = (DIST / ('yunqing.html' if character else 'index.html')).read_text('utf-8')
    data = inline_assets(json.loads((DIST / ('yunqing/model.json' if character else 'model.json')).read_text('utf-8')))
    js = (DIST / ('yunqing.js' if character else 'app.js')).read_text('utf-8')
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    if character:
        preamble = "const response=await fetch('./yunqing/model.json');if(!response.ok)throw Error();\nconst data=await response.json(),"
        assert preamble in js
        js = js.replace(preamble, 'const data=' + payload + ',')
        binary = "const r=await fetch(clips[index].samples);if(!r.ok)throw Error();binaryCache.set(index,new Float32Array(await r.arrayBuffer()));"
        assert binary in js
        js = js.replace(binary, "const raw=atob(clips[index].samples.split(',')[1]);const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));binaryCache.set(index,new Float32Array(bytes.buffer));")
    else:
        preamble = "const response=await fetch('./model.json');if(!response.ok)throw Error('模型加载失败');const {meshes,skinData,textureURI,fxBindings,bodyBindings,fxImages}=await response.json();"
        assert preamble in js
        js = js.replace(preamble, 'const {meshes,skinData,textureURI,fxBindings,bodyBindings,fxImages}=' + payload + ';')
    assert 'fetch(' not in js
    page = re.sub(r'<nav class="model-nav".*?</nav>', '', page)
    page = page.replace('<link rel="stylesheet" href="./style.css">', '<style>' + (DIST/'style.css').read_text('utf-8') + '\n#record{grid-column:1/-1}\n</style>')
    page = page.replace('</button></div>', '</button><button id="record" type="button">录制视频</button></div>')
    script_name = 'yunqing.js' if character else 'app.js'
    page = page.replace(f'<script src="./{script_name}" defer></script>', '<script>\n' + js.replace('</script', '<\\/script') + '\n</script><script>' + RECORDER + '</script>')
    for forbidden in ['path_id', 'source_path', 'pathID', 'CAB-', 'Naraka', 'bingjian', 'taotie', 'source_sha256', 'D:\\', 'E:\\', 'C:\\', '179.236.', 'root@']:
        assert forbidden not in page, forbidden
    assert not re.search(r'(?:src|href)="(?:https?:|\./)', page)
    target = OUT / filename
    target.write_text(page, 'utf-8')
    return {'file': filename, 'bytes': target.stat().st_size}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', action='store_true', help='Zip the completed HTML and MP4 files without rebuilding.')
    if parser.parse_args().package:
        names = ['链剑-离线预览.html', '云庆部件-离线预览.html', '链剑-预览.mp4', '云庆部件-预览.mp4', '使用说明.txt']
        target = OUT / '模型预览-可转发.zip'
        with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name in names:
                archive.write(OUT / name, name)
        with zipfile.ZipFile(target) as archive:
            assert archive.namelist() == names
            assert archive.testzip() is None
        audit = json.loads((OUT/'package-audit.json').read_text('utf-8'))
        audit['archive'] = {'file': target.name, 'bytes': target.stat().st_size, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'entries': names, 'integrity': 'passed'}
        (OUT/'package-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), 'utf-8')
        print(json.dumps(audit['archive'], ensure_ascii=False))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    report = [build('chain', '链剑-离线预览.html'), build('yunqing', '云庆部件-离线预览.html')]
    (OUT/'使用说明.txt').write_text('两个 HTML 文件均为独立离线预览，电脑用新版 Chrome 或 Edge 直接打开。无需解压其他素材、安装软件或启动服务器。\n支持拖动旋转、缩放、播放、截图和录制视频；单次录制最多60秒，只记录模型画面，不含声音。浏览器录制格式为 MP4 或 WebM，取决于浏览器支持。\n云庆仅包含已还原的兜帽、残影和特效，不是完整时装。所有效果均为当前预览还原效果。\n手机文件管理器或聊天软件可能拦截 HTML，手机直接观看请使用 MP4。\n', 'utf-8-sig')
    (OUT/'package-audit.json').write_text(json.dumps({'files': report, 'privacy_scan': 'passed', 'network_dependencies': 0}, ensure_ascii=False, indent=2), 'utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
