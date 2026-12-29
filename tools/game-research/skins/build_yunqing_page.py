"""Build the public partial-character viewer from anonymous derived assets."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
DEST = ROOT / 'sites/chain-sword-viewer/dist'


def main():
    original = (HERE / 'preview_viewer.js').read_text('utf-8')
    shared = original[original.index('const vertexSource='):original.index('function draw(')]
    shared = re.sub(r'^\s*//.*$', '', shared, flags=re.M)
    shared = shared.replace('.path_id', '.key')
    shared = shared.replace('uniform bool useSkin;', 'uniform mat4 particleMatrix;uniform vec4 particleUV;uniform bool useSkin;')
    shared = shared.replace('vec3 p=rot((skinned.xyz-center)/radius);', 'skinned=particleMatrix*skinned;sn=mat3(particleMatrix)*sn;st=mat3(particleMatrix)*st;vec3 p=rot((skinned.xyz-center)/radius);')
    shared = shared.replace('vUV=uv;', 'vUV=uv*particleUV.xy+particleUV.zw;')
    shared = shared.replace('uniform bool textured,', 'uniform sampler2D sceneColor;uniform vec4 screenInfo,refractParams,particleColor;uniform float alphaFactor;uniform bool textured,')
    shared = shared.replace('gl_FragColor=vec4(a.rgb,a.a);', 'gl_FragColor=vec4(a.rgb*particleColor.rgb,a.a*particleColor.a);')
    shared = shared.replace('gl_FragColor=vec4(rgb*opacity,opacity);', 'opacity*=particleColor.a;gl_FragColor=vec4(rgb*particleColor.rgb*opacity,opacity);')
    shared = shared.replace('max(.001,fresnelMax-fresnelMin)', '(abs(fresnelMax-fresnelMin)<.001?.001:fresnelMax-fresnelMin)')
    shared = shared.replace(' if(effect==4){', '''
 if(effect==7){
  vec4 a=texture2D(fxMain,coord(stMain,scrollMain));
  vec4 b=useSecond?texture2D(fxSecond,coord(stSecond,scrollSecond)):vec4(0.);
  vec4 mask=useMask?texture2D(fxMask,coord(stMask,scrollMask)):vec4(1.);
  float opacity=clamp(max(a.a*refractParams.z,b.a*refractParams.w)*mask.a*particleColor.a,0.,1.);
  vec2 d=(a.rg-b.rg)*refractParams.xy*opacity;
  vec2 screen=gl_FragCoord.xy/screenInfo.xy;
  vec3 rgb=texture2D(sceneColor,clamp(screen+d,vec2(0.),vec2(1.))).rgb;
  gl_FragColor=vec4(rgb,opacity);return;
 }
 if(effect==6){
  vec4 noise=texture2D(fxMain,vUV*stMain.xy+scrollMain.xy*time);
  float rim=pow(1.-abs(n.z),max(.1,fresnelPower));
  vec3 rgb=fresnelRim.rgb*(.14+rim)+mix(tintMain.rgb,tintSecond.rgb,noise.r)*noise.g;
  float alpha=clamp((.12+rim*.8+noise.r*.12)*alphaFactor,0.,.9);
  gl_FragColor=vec4(rgb,alpha);return;
 }
 if(effect==5){
  if(cutout&&baseSample.a<cutoff)discard;
  if(useNormal){vec3 t=normalize(vTangent.xyz-n*dot(n,vTangent.xyz));vec3 b=normalize(cross(n,t))*vTangent.w;vec2 xy=(texture2D(normalMap,vUV).rg*2.-1.)*normalScale;n=normalize(t*xy.x+b*xy.y+n*sqrt(max(.001,1.-min(dot(xy,xy),.999))));}
  if(!gl_FrontFacing)n=-n;
  vec3 light=normalize(vec3(.24,.42,.875));float ndl=max(0.,dot(n,light));
  vec4 spec=useGem?texture2D(gemMap,vUV):vec4(.2,.2,.2,.5);
  vec3 rgb=linearRGB(baseSample.rgb)*bodyColor.rgb*(.28+.72*ndl);
  rgb+=spec.rgb*pow(max(0.,dot(n,normalize(light+vec3(0.,0.,1.)))),8.+spec.a*glossScale*120.);
  if(useVolume)rgb+=linearRGB(texture2D(volumeMap,vUV).rgb)*volumeColor.rgb*volumeStrength;
  if(useMatcap)rgb+=linearRGB(texture2D(matcapMap,n.xy*.5+.5).rgb)*matcapStrength;
  gl_FragColor=vec4(rgb,1.);return;
 }
 if(effect==4){''')
    shared = shared.replace("window.previewLoadedTextureCount=(window.previewLoadedTextureCount||0)+1;if(id==='base')window.previewTextureLoaded=true;", "loadedTextures++;checkLoaded();")
    shared = shared.replace('window.previewTextureError=id;', "showError('贴图加载失败，请刷新重试');")
    shared = shared.replace('gl.enableVertexAttribArray(locations[name]);gl.vertexAttribPointer', 'if(locations[name]<0)continue;gl.enableVertexAttribArray(locations[name]);gl.vertexAttribPointer')
    runtime = (HERE / 'yunqing_viewer.js').read_text('utf-8')
    runtime = runtime.replace("const mode=$('model').value,display=", "bindTexture(0,'white');const mode=$('model').value,display=")
    runtime = runtime.replace('let draws=0;if(', '''
gl.activeTexture(gl.TEXTURE5);gl.bindTexture(gl.TEXTURE_2D,sceneCopy);gl.copyTexSubImage2D(gl.TEXTURE_2D,0,0,0,0,0,canvas.width,canvas.height);
let draws=0;if(''')
    runtime = runtime.replace('if(material)fxMaterial(materials[system.material]);', 'if(material){const binding=materials[system.material];if(binding.floats._GeneralDistortAmountX!==undefined)refractionMaterial(binding);else fxMaterial(binding);}')
    runtime = runtime.replace('makeTarget();fitCamera();render();', '''
makeTarget();if(sceneCopy)gl.deleteTexture(sceneCopy);sceneCopy=gl.createTexture();textures.scene=sceneCopy;gl.activeTexture(gl.TEXTURE5);gl.bindTexture(gl.TEXTURE_2D,sceneCopy);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,canvas.width,canvas.height,0,gl.RGBA,hdrAvailable?halfFloat.HALF_FLOAT_OES:gl.UNSIGNED_BYTE,null);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);fitCamera();render();''')
    runtime = runtime.replace('gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S', 'gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S')
    js = runtime.replace('/* SHARED_RENDERER */', shared)
    (DEST / 'yunqing.js').write_text(js, 'utf-8')
    (DEST / 'yunqing.html').write_text((HERE / 'yunqing_viewer.html').read_text('utf-8'), 'utf-8')
    index = (DEST / 'index.html').read_text('utf-8')
    nav = '<nav class="model-nav" aria-label="预览切换"><a href="./">链剑</a><a href="./yunqing.html">云庆</a></nav>'
    if 'model-nav' not in index:
        index = index.replace('<h1>链剑</h1>', nav+'\n    <h1>链剑</h1>')
        (DEST / 'index.html').write_text(index, 'utf-8')
    style = (DEST / 'style.css').read_text('utf-8')
    if '.model-nav{' not in style:
        style += '\n.model-nav{display:flex;gap:6px;margin:-8px 0 24px;grid-column:1/-1}.model-nav a{font-size:13px;padding:7px 15px;border:1px solid #ccd7df;border-radius:6px;text-decoration:none;color:#334954;background:white}.model-nav a[aria-current]{background:#dcecf2;border-color:#8dbbc9}.part-label{font-size:11px;font-weight:400;letter-spacing:0;color:#70838e;display:block;margin-top:8px}.tight{margin-bottom:16px}\n'
        (DEST / 'style.css').write_text(style, 'utf-8')
    for path in [DEST/'yunqing.js',DEST/'yunqing.html']:
        text=path.read_text('utf-8')
        for forbidden in ['path_id','source_path','CAB-','Naraka','taotie','saibodoumao','D:\\','E:\\','C:\\']:
            assert forbidden not in text,(path,forbidden)
    print('Built partial character page; privacy scan passed.')


if __name__=='__main__':
    main()
