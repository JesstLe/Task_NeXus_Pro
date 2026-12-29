"""Build a standalone WebGL battle particle preview from extracted data."""
import json
from pathlib import Path
import skin_probe as sp
B=sp.OUT/'battle'; data=json.loads((B/'battle-data.json').read_text('utf-8'))
safe=lambda x:json.dumps(x,separators=(',',':'),ensure_ascii=False).replace('<','\\u003c')
viewer=Path(__file__).with_name('preview_viewer.js').read_text('utf-8')
viewer=viewer.replace('function render(){','function render(){if(typeof battleData!==\'undefined\')return renderBattle();',1)
viewer=viewer.replace('uniform bool useSkin;','uniform bool useParticle;uniform mat4 particleMatrix;uniform vec4 particleUV;uniform bool useSkin;',1)
viewer=viewer.replace('vec3 p=rot((skinned.xyz-center)/radius);','if(useParticle){skinned=particleMatrix*skinned;sn=mat3(particleMatrix)*sn;}vec3 p=rot((skinned.xyz-center)/radius);',1)
viewer=viewer.replace('vUV=uv;','vUV=useParticle?uv*particleUV.xy+particleUV.zw:uv;',1)
viewer=viewer.replace('uniform sampler2D diffuse,','uniform vec4 particleColor;uniform sampler2D diffuse,',1)
viewer=viewer.replace('gl_FragColor=vec4(a.rgb,a.a);','gl_FragColor=vec4(a.rgb*particleColor.rgb,a.a*particleColor.a);',1)
viewer=viewer.replace('gl_FragColor=vec4(rgb*opacity,opacity);','gl_FragColor=vec4(rgb*opacity*particleColor.rgb*particleColor.a,opacity*particleColor.a);',1)
prefix='const battleData='+safe(data)+';const meshes=battleData.meshes,records=[],textureURI="",fxBindings={},fxImages=battleData.textures,bodyBindings={},skinData={clips:[],meshes:{}};let battleClip=0,battleTime=0,battlePlaying=false,battleLast=0;'
extra=r'''
function renderBattle(){
 if(!ready||!hdrTarget)return;
 const clip=battleData.clips[battleClip],[low,high]=clip.bounds;
 gl.useProgram(program);gl.bindFramebuffer(gl.FRAMEBUFFER,hdrTarget.framebuffer);gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(.007,.018,.032,1);gl.depthMask(true);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 bindTexture(0,'white');gl.uniform1i(uniforms.diffuse,0);gl.uniform3fv(uniforms.center,new Float32Array(low.map((v,i)=>(v+high[i])/2)));gl.uniform1f(uniforms.radius,Math.max(...low.map((v,i)=>high[i]-v))/2*1.1||1);
 u1('yaw',yaw);u1('pitch',pitch);u1('zoom',zoom);u1('aspect',canvas.width/canvas.height);u1('time',battleTime);gl.uniform1i(uniforms.useParticle,1);gl.uniform1i(uniforms.useSkin,0);gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.depthMask(false);
 let visible=0;
 for(const event of clip.events){const age=battleTime-event.birth;if(age<0||age>=event.life)continue;const sys=clip.systems[event.system],sample=event.samples[Math.min(event.samples.length-1,Math.round(age*30))];const binding=battleData.materials[sys.material];
 if(!binding||!meshes[sys.mesh])continue;
 const f=binding.floats;for(const [flag,key] of [['_SECOND_LAYER','_SECOND_LAYER_ON'],['_MASK_LAYER','_MASK_LAYER_ON'],['_UV_DISTORT','_UV_DISTORT_ON'],['_FRESNEL','_FRESNEL_ON']]){if(f[flag]===undefined)f[flag]=binding.shader_keywords.includes(key)?1:0;}
 gl.uniform1i(uniforms.effect,1);fxMaterial(binding);gl.uniformMatrix4fv(uniforms.particleMatrix,false,new Float32Array(sample.slice(0,16)));u4('particleColor',sample.slice(16,20));u4('particleUV',sample.slice(20,24));draw(sys.mesh);visible++;
 }
 gl.disable(gl.BLEND);gl.depthMask(true);finish();document.getElementById('battleReadout').textContent=battleTime.toFixed(2)+' / '+clip.duration.toFixed(2)+'s · '+visible+' 个可见粒子';window.battleState={clip:battleClip,time:battleTime,duration:clip.duration,visible,systems:clip.systems.length,error:gl.getError()};
}
const sel=document.getElementById('battleClip');battleData.clips.forEach((c,i)=>{let o=document.createElement('option');o.value=i;o.textContent=c.name.replace('fx_battle_','');sel.append(o);});
function setBattle(){battleClip=Number(sel.value);battleTime=0;document.getElementById('battleTime').max=battleData.clips[battleClip].duration;document.getElementById('battleTime').value=0;render();}
sel.onchange=setBattle;document.getElementById('battleTime').oninput=e=>{battleTime=Number(e.target.value);render();};
function battleTick(now){if(!battlePlaying)return;const end=battleData.clips[battleClip].duration;battleTime+=Math.min(.1,(now-battleLast)/1000);if(battleTime>end){battleTime=end;battlePlaying=false;document.getElementById('battlePlay').checked=false;}battleLast=now;document.getElementById('battleTime').value=battleTime;render();if(battlePlaying)requestAnimationFrame(battleTick);}
document.getElementById('battlePlay').onchange=e=>{battlePlaying=e.target.checked;if(battlePlaying){if(battleTime>=battleData.clips[battleClip].duration)battleTime=0;battleLast=performance.now();requestAnimationFrame(battleTick);}};
document.getElementById('battleReplay').onclick=()=>{battleTime=0;document.getElementById('battlePlay').checked=true;battlePlaying=true;battleLast=performance.now();requestAnimationFrame(battleTick);};setBattle();
'''
hidden=''.join(f'<{tag} id="{id}"></{tag}>' for tag,id in [('select','model'),('select','pose'),('input','poseTime'),('input','posePlay'),('span','poseReadout'),('select','displayMode'),('select','fxMode'),('input','animate'),('button','reset'),('button','save'),('span','modelName'),('span','modelInfo'),('a','objLink'),('span','bindingNote'),('select','kind'),('select','branch'),('input','search'),('div','rows'),('span','count'),('button','more')])
html='''<!doctype html><meta charset="utf-8"><title>链剑 · 战斗特效离线预览</title><style>body{margin:20px;background:#e9eef2;color:#243a50;font:15px system-ui}canvas{display:block;width:100%;height:72vh;background:#1b2834;border-radius:10px;touch-action:none}select{max-width:100%;padding:8px}input[type=range]{width:300px;max-width:80vw}button{padding:8px}#error{color:#b11}p{font-size:13px}</style><select id="battleClip"></select> <label><input id="battlePlay" type="checkbox">播放</label> <button id="battleReplay">重播</button><br><input id="battleTime" type="range" min="0" max="2" step="0.001" value="0"><span id="battleReadout"></span><canvas id="canvas" tabindex="0"></canvas><p>原始网格、纹理与粒子参数的单次播放预览；Shader、噪声、拖尾及部分运动模块仍未完整恢复。可拖动旋转、滚轮缩放。</p><div id="error"></div><div hidden>'''+hidden+'</div><script>'+prefix+viewer+extra+'</script>'
(B/'preview.html').write_text(html,encoding='utf-8')
print(json.dumps({'file':str(B/'preview.html'),'bytes':len(html.encode())}))

