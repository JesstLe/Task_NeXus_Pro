async function main(){
const response=await fetch('./yunqing/model.json');if(!response.ok)throw Error();
const data=await response.json(),{meshes,materials,clips,hood,ghost}=data,skinData={meshes:{},clips:[]};
const $=id=>document.getElementById(id),canvas=$('canvas');
let yaw=.35,pitch=.03,zoom=.88,gl,program,ready=false,hdrTarget,halfFloat,postProgram,postPosition,postBuffer,postImage,hdrAvailable=false,sceneCopy;
const uniforms={},buffers={},textures={},locations={};let clock=0,loadedTextures=0,clipIndex=2,clipData=null,requestId=0,assetsReady=false,sequence=true;
const binaryCache=new Map(),identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];let viewBounds=data.bounds;
function showError(message){$('loading').hidden=true;$('error').textContent=message;$('error').hidden=false;}
function checkLoaded(){if(assetsReady&&loadedTextures===Object.keys(data.textures).length)$('loading').hidden=true;}
/* SHARED_RENDERER */
function setup(){
gl=canvas.getContext('webgl',{antialias:true,preserveDrawingBuffer:true});if(!gl)throw Error('3D unavailable');
program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,vertexSource));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,fragmentSource));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);
for(let i=0;i<gl.getProgramParameter(program,gl.ACTIVE_UNIFORMS);i++){const n=gl.getActiveUniform(program,i).name;uniforms[n]=gl.getUniformLocation(program,n);}
for(const n of ['position','normal','uv','tangent','boneWeight','boneIndex'])locations[n]=gl.getAttribLocation(program,n);
halfFloat=gl.getExtension('OES_texture_half_float');hdrAvailable=!!halfFloat&&!!gl.getExtension('EXT_color_buffer_half_float');
postProgram=gl.createProgram();gl.attachShader(postProgram,shader(gl.VERTEX_SHADER,postVertex));gl.attachShader(postProgram,shader(gl.FRAGMENT_SHADER,postFragment));gl.linkProgram(postProgram);if(!gl.getProgramParameter(postProgram,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(postProgram));postPosition=gl.getAttribLocation(postProgram,'position');postImage=gl.getUniformLocation(postProgram,'image');postBuffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,postBuffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
textures.white=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,textures.white);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
gl.enable(gl.DEPTH_TEST);gl.uniform1i(uniforms.useSkin,false);gl.uniform1i(uniforms.diffuse,0);
for(const [id,uri] of Object.entries(data.textures))loadTexture(id,uri);
ready=true;resize();
}
function draw(key,wire=false){const id=key+(wire?':wire':'');if(!buffers[id])buffers[id]=makeBuffer(meshes[key],wire);bindBuffer(buffers[id].buffer);gl.drawArrays(wire?gl.LINES:gl.TRIANGLES,0,buffers[id].count);}
function transform(matrix,color=[1,1,1,1],uv=[1,1,0,0]){gl.uniformMatrix4fv(uniforms.particleMatrix,false,matrix);u4('particleColor',color);u4('particleUV',uv);}
function clothMaterial(binding){const {floats:f,colors:c,textures:t}=binding;
gl.uniform1i(uniforms.effect,5);culling(0);
for(const [uniform,role,unit] of [['diffuse','_MainTex',0],['normalMap',t._BumpMap?'_BumpMap':'_NormalIridMap',1],['gemMap','_SpecGlossMap',2],['volumeMap','_EmissionMap',3],['matcapMap','_IridescenceMatcap',4]]){bindTexture(unit,t[role]?.key);gl.uniform1i(uniforms[uniform],unit);}
gl.uniform1i(uniforms.useNormal,!!(t._BumpMap||t._NormalIridMap));gl.uniform1i(uniforms.useGem,!!t._SpecGlossMap);gl.uniform1i(uniforms.useVolume,!!t._EmissionMap);gl.uniform1i(uniforms.useMatcap,!!t._IridescenceMatcap);gl.uniform1i(uniforms.cutout,binding.shader_keywords.includes('_USE_CUTOUT')||binding.shader_keywords.includes('_ALPHATEST_ON'));
u4('bodyColor',c._Color||[1,1,1,1]);u4('volumeColor',c._EmissionColor||[1,1,1,1]);u1('volumeStrength',f._EmissionWeight??1);u1('normalScale',f._BumpScale??1);u1('glossScale',f._GlossMapScale??1);u1('cutoff',f._Cutoff??.5);u1('matcapStrength',c._IridescenceMatcapStrength?.[0]??0);
}
function ghostMaterial(){const b=materials[ghost.material],c=b.colors,t=b.textures;
gl.uniform1i(uniforms.effect,6);bindTexture(1,t._GlitchTexture?.key);gl.uniform1i(uniforms.fxMain,1);u4('stMain',c._GlitchAlphaScaleScroll||[1,1,0,0]);const s=c._GlitchAlphaScaleScroll||[1,1,0,0];u4('scrollMain',[s[2],s[3],0,0]);u4('fresnelRim',c._FresnelColor||[1,1,1,1]);u4('tintMain',c._GlitchColor1||[.2,.2,1,1]);u4('tintSecond',c._GlitchColor2||[1,.1,.1,1]);u1('fresnelPower',c._FresnelParam?.[2]??2);u1('alphaFactor',Number($('opacity').value));culling(2);
}
function refractionMaterial(b){const c=b.colors,f=b.floats,t=b.textures;
fxMaterial(b);gl.uniform1i(uniforms.effect,7);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);culling(0);
u4('scrollMain',c._MainTextureScrollAnchor||[0,0,0,0]);u4('scrollSecond',c._SecondTextureScrollAnchor||[0,0,0,0]);u4('scrollMask',c._MaskTextureScrollAnchor||[0,0,0,0]);
u4('refractParams',[f._GeneralDistortAmountX??0,f._GeneralDistortAmountY??0,f._MainTextureAlphaScale??0,f._SecondTextureAlphaScale??0]);
bindTexture(5,'scene');gl.uniform1i(uniforms.sceneColor,5);u4('screenInfo',[canvas.width,canvas.height,0,0]);
}
for(const binding of Object.values(materials)){const f=binding.floats,k=binding.shader_keywords;for(const [name,keyword] of [['_SECOND_LAYER','_SECOND_LAYER_ON'],['_MASK_LAYER','_MASK_LAYER_ON'],['_UV_DISTORT','_UV_DISTORT_ON'],['_FRESNEL','_FRESNEL_ON']])if(f[name]===undefined&&k.includes(keyword))f[name]=1;}
function billboard(source,roll){const out=source.slice(),sx=Math.hypot(...source.slice(0,3)),sy=Math.hypot(...source.slice(4,7)),sz=Math.hypot(...source.slice(8,11)),cy=Math.cos(yaw),syaw=Math.sin(yaw),cx=Math.cos(pitch),sp=Math.sin(pitch),cr=Math.cos(roll),sr=Math.sin(roll);
const x=[cy,0,syaw],y=[syaw*sp,cx,-cy*sp],z=[-syaw*cx,sp,cy*cx];
for(let i=0;i<3;i++){out[i]=(x[i]*cr+y[i]*sr)*sx;out[i+4]=(-x[i]*sr+y[i]*cr)*sy;out[i+8]=z[i]*sz;}return out;}
function render(){if(!ready||!hdrTarget)return;gl.useProgram(program);gl.bindFramebuffer(gl.FRAMEBUFFER,hdrTarget.framebuffer);gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(.007,.018,.032,1);gl.depthMask(true);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.uniform1f(uniforms.yaw,yaw);gl.uniform1f(uniforms.pitch,pitch);gl.uniform1f(uniforms.zoom,zoom);gl.uniform1f(uniforms.aspect,canvas.width/canvas.height);gl.uniform1f(uniforms.time,clock);gl.uniform1i(uniforms.textured,false);gl.uniform1i(uniforms.useSkin,false);
const mode=$('model').value,display=$('displayMode').value,wire=display==='wire',material=display==='material';
if(mode==='all'||mode==='hood')for(const part of hood){transform(part.matrix);if(material)clothMaterial(materials[part.material]);else gl.uniform1i(uniforms.effect,wire?2:0);draw(part.mesh,wire);}
gl.depthMask(false);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
if(mode==='all'||mode==='ghost'){transform(ghost.matrix);if(material)ghostMaterial();else gl.uniform1i(uniforms.effect,wire?2:0);draw(ghost.mesh,wire);}
let draws=0;if((mode==='all'||mode==='fx')&&clipData){const clip=clips[clipIndex],frame=Math.min(clip.systems[0].active.length-1,Math.round(clock*30));for(const [sid,birth,life,offset,count] of clip.events){const age=clock-birth,system=clip.systems[sid];if(age<0||age>=life||!system.active[frame])continue;const index=(offset+Math.min(count-1,Math.round(age*30)))*25,s=clipData.subarray(index,index+25);if(s[19]<=.001)continue;const matrix=system.mode===4?s.subarray(0,16):billboard(s.subarray(0,16),s[24]);transform(matrix,s.subarray(16,20),s.subarray(20,24));if(material)fxMaterial(materials[system.material]);else{gl.uniform1i(uniforms.effect,wire?2:0);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);}draw(system.mesh,wire);draws++;}}
gl.depthMask(true);finish();canvas.dataset.draws=draws;canvas.dataset.glError=gl.getError();
}
function fitCamera(){if(!ready)return;const [low,high]=viewBounds;gl.useProgram(program);gl.uniform3fv(uniforms.center,new Float32Array(low.map((v,i)=>(v+high[i])/2)));const span=low.map((v,i)=>high[i]-v);gl.uniform1f(uniforms.radius,Math.max(span[1],Math.hypot(span[0],span[2])/Math.max(.1,canvas.width/canvas.height))/2||1);}
function componentBounds(parts){const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(const part of parts){const m=part.matrix;for(const v of meshes[part.mesh].vertices)for(let i=0;i<3;i++){const n=m[i]*v[0]+m[i+4]*v[1]+m[i+8]*v[2]+m[i+12];lo[i]=Math.min(lo[i],n);hi[i]=Math.max(hi[i],n);}}return[lo,hi];}
function resize(){const r=canvas.getBoundingClientRect(),ratio=Math.min(window.devicePixelRatio||1,2);canvas.width=Math.max(1,Math.round(r.width*ratio));canvas.height=Math.max(1,Math.round(r.height*ratio));if(ready){makeTarget();fitCamera();render();}}
function readout(){const c=clips[clipIndex];$('poseReadout').textContent=(sequence?c.name+' · ':'')+clock.toFixed(2)+' / '+c.duration.toFixed(2)+' s';$('poseTime').value=clock;}
async function selectClip(index){const id=++requestId;clipIndex=index;clipData=null;clock=0;assetsReady=false;$('loading').hidden=false;$('poseTime').max=clips[index].duration;readout();if(!binaryCache.has(index)){const r=await fetch(clips[index].samples);if(!r.ok)throw Error();binaryCache.set(index,new Float32Array(await r.arrayBuffer()));}if(id!==requestId)return;clipData=binaryCache.get(index);assetsReady=true;checkLoaded();render();}
const cycle=document.createElement('option');cycle.value='cycle';cycle.textContent='完整循环';$('pose').append(cycle);
for(const [i,c] of clips.entries()){const o=document.createElement('option');o.value=i;o.textContent=c.name;$('pose').append(o);}$('pose').value='cycle';
setup();await selectClip(clipIndex);
$('pose').onchange=()=>{sequence=$('pose').value==='cycle';selectClip(sequence?0:Number($('pose').value)).catch(()=>showError('动作加载失败，请刷新重试'));};
$('poseTime').oninput=()=>{clock=Number($('poseTime').value);readout();render();};
$('model').onchange=()=>{viewBounds=$('model').value==='hood'?componentBounds(hood):$('model').value==='ghost'?componentBounds([ghost]):data.bounds;zoom=.88;$('zoom').value=zoom;fitCamera();render();};
$('displayMode').onchange=render;$('opacity').oninput=render;$('zoom').oninput=()=>{zoom=Number($('zoom').value);render();};
$('reset').onclick=()=>{yaw=.35;pitch=.03;zoom=.88;$('zoom').value=zoom;render();};
$('save').onclick=()=>{render();const a=document.createElement('a');a.download='yunqing-preview.png';a.href=canvas.toDataURL('image/png');a.click();};
$('fullscreen').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen?.();else document.documentElement.requestFullscreen?.();};
new ResizeObserver(resize).observe(canvas);window.addEventListener('resize',resize);
const pointers=new Map();let pinch=0;
canvas.addEventListener('pointerdown',e=>{pointers.set(e.pointerId,[e.clientX,e.clientY]);canvas.setPointerCapture(e.pointerId);canvas.focus();if(pointers.size===2){const [a,b]=[...pointers.values()];pinch=Math.hypot(a[0]-b[0],a[1]-b[1]);}});
canvas.addEventListener('pointermove',e=>{const old=pointers.get(e.pointerId);if(!old)return;pointers.set(e.pointerId,[e.clientX,e.clientY]);if(pointers.size===2){const [a,b]=[...pointers.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(pinch>0)zoom=Math.max(.2,Math.min(5,zoom*d/pinch));pinch=d;}else{yaw+=(e.clientX-old[0])*.009;pitch+=(e.clientY-old[1])*.009;}$('zoom').value=zoom;render();});
for(const name of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(name,e=>{pointers.delete(e.pointerId);pinch=0;});
canvas.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.2,Math.min(5,zoom*Math.exp(-e.deltaY*.001)));$('zoom').value=zoom;render();},{passive:false});
canvas.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','=','Home'].includes(e.key))return;e.preventDefault();if(e.key==='ArrowLeft')yaw-=.12;if(e.key==='ArrowRight')yaw+=.12;if(e.key==='ArrowUp')pitch-=.12;if(e.key==='ArrowDown')pitch+=.12;if(e.key==='+'||e.key==='=')zoom=Math.min(5,zoom*1.12);if(e.key==='-')zoom=Math.max(.2,zoom/1.12);if(e.key==='Home')$('reset').click();$('zoom').value=zoom;render();});
let last=performance.now();function frame(now){const dt=document.hidden?0:Math.min(.1,(now-last)/1000);last=now;let dirty=false;if($('posePlay').checked&&clipData){if(sequence&&clock+dt>=clips[clipIndex].duration)selectClip((clipIndex+1)%clips.length).catch(()=>showError('动作加载失败，请刷新重试'));else clock=(clock+dt)%clips[clipIndex].duration;readout();dirty=true;}if($('rotate').checked&&pointers.size===0){yaw+=dt*.32;dirty=true;}if(dirty)render();requestAnimationFrame(frame);}requestAnimationFrame(frame);
}
main().catch(error=>{console.error(error);document.getElementById('loading').hidden=true;const e=document.getElementById('error');e.textContent='预览加载失败，请刷新或更换浏览器重试';e.hidden=false;});
