// Offline, authored WebGL viewer. It interprets exported data only.
const $ = id => document.getElementById(id), canvas = $('canvas');
let yaw=.70, pitch=.03, zoom=.88, active=Object.keys(meshes)[0], gl, program, ready=false;
let hdrTarget, halfFloat, postProgram, postPosition, postBuffer, postImage, hdrAvailable=false;
const uniforms={}, buffers={}, textures={}, locations={}, started=performance.now();
let clock=0, playing=false, savedTime=0;
let poseIndex=-1,poseTime=0,posePlaying=false,poseLast=0;
for(const [i,c] of skinData.clips.entries()){const o=document.createElement('option');o.value=i;o.textContent=c.name.replace('male_chainsword_presentation_','')+' · '+c.duration+'s';$('pose').append(o);}
for(const [id,m] of Object.entries(meshes)) {
  const o=document.createElement('option');o.value=id;o.textContent=m.name.replace('m_-1361945933@','');$('model').append(o);
}
const vertexSource=`attribute vec3 position;attribute vec3 normal;attribute vec2 uv;attribute vec4 tangent;attribute vec4 boneWeight;attribute vec4 boneIndex;
uniform bool useSkin;uniform mat4 boneMatrices[16];
uniform vec3 center;uniform float radius,yaw,pitch,zoom,aspect;varying vec3 vNormal;varying vec2 vUV;varying vec4 vTangent;
vec3 rot(vec3 p){float cy=cos(yaw),sy=sin(yaw),cx=cos(pitch),sx=sin(pitch);vec3 q=vec3(p.x*cy+p.z*sy,p.y,-p.x*sy+p.z*cy);return vec3(q.x,q.y*cx-q.z*sx,q.y*sx+q.z*cx);}
void main(){vec4 skinned=vec4(position,1.);vec3 sn=normal,st=tangent.xyz;if(useSkin){mat4 m=boneMatrices[int(boneIndex.x)]*boneWeight.x+boneMatrices[int(boneIndex.y)]*boneWeight.y+boneMatrices[int(boneIndex.z)]*boneWeight.z+boneMatrices[int(boneIndex.w)]*boneWeight.w;skinned=m*skinned;sn=mat3(m)*sn;st=mat3(m)*st;}vec3 p=rot((skinned.xyz-center)/radius);gl_Position=vec4(p.x*zoom/aspect,p.y*zoom,-p.z*.2,1.);vNormal=rot(sn);vUV=uv;vTangent=vec4(rot(st),tangent.w);}`;
const fragmentSource=`precision highp float;varying vec3 vNormal;varying vec2 vUV;varying vec4 vTangent;
uniform sampler2D diffuse,fxMain,fxSecond,fxMask,fxDistort;
uniform sampler2D normalMap,gemMap,volumeMap,matcapMap;
uniform bool textured,useSecond,useMask,useDistort;uniform int effect;
uniform bool useNormal,useGem,useVolume,useMatcap,cutout,useFresnel,distortIsNormal,forceClampMask;
uniform float time,cutoff,normalScale,glossScale,ior,matcapStrength,volumeStrength,volumeShrink,absorption,scatterPower,scatterWeight,fresnelMin,fresnelMax,fresnelPower;
uniform vec4 stMain,stSecond,stMask,stDistort,scrollMain,scrollSecond,scrollMask,scrollDistort,tintMain,tintSecond,tintGeneral,distortion;
uniform vec4 bodyColor,specularColor,volumeColor,scatterColor,volumeST,fresnelCenter,fresnelRim;
vec2 coord(vec4 st,vec4 scroll){return vUV*st.xy+st.zw+scroll.xy*time;}
vec3 linearRGB(vec3 c){return pow(max(c,vec3(0.)),vec3(2.2));}
void main(){
 if(effect==2){gl_FragColor=vec4(.41,.69,.83,1.);return;}
 if(effect==3){
  vec2 noise=useDistort?texture2D(fxDistort,coord(stDistort,scrollDistort)).ag*2.-1.:vec2(0.);
  vec4 a=texture2D(fxMain,coord(stMain,scrollMain)+noise*distortion.xy)*tintMain;
  gl_FragColor=vec4(a.rgb,a.a);return;
 }
 if(effect==1){
  vec4 distortSample=texture2D(fxDistort,coord(stDistort,scrollDistort));
  vec2 noise=useDistort?((distortIsNormal?distortSample.ag:distortSample.rg)*2.-1.):vec2(0.);
  vec4 a=texture2D(fxMain,coord(stMain,scrollMain)+noise*distortion.xy)*tintMain;
  vec4 b=useSecond?texture2D(fxSecond,coord(stSecond,scrollSecond)+noise*distortion.zw)*tintSecond:vec4(1.);
  vec2 maskUV=coord(stMask,scrollMask);if(forceClampMask)maskUV=clamp(maskUV,0.,1.);
  vec4 mask=useMask?texture2D(fxMask,maskUV):vec4(1.);
  vec3 rgb=a.rgb*b.rgb*tintGeneral.rgb;
  float opacity=clamp(a.a*b.a*mask.a*tintGeneral.a,0.,1.);
  if(useFresnel){float f=clamp((pow(1.-abs(normalize(vNormal).z),fresnelPower)-fresnelMin)/max(.001,fresnelMax-fresnelMin),0.,1.);vec4 tint=mix(fresnelCenter,fresnelRim,f);rgb*=tint.rgb;opacity*=tint.a;}
  gl_FragColor=vec4(rgb*opacity,opacity);return;
 }
 vec3 n=normalize(vNormal);vec3 geometricNormal=n;
 vec4 baseSample=texture2D(diffuse,vUV);
 if(effect==4){
  if(cutout&&baseSample.a<cutoff)discard;
  vec4 normalSpec=useNormal?texture2D(normalMap,vUV):vec4(.5,.5,0.,.5);
  vec4 gem=useGem?texture2D(gemMap,vUV):vec4(1.);
  vec3 t=normalize(vTangent.xyz-n*dot(n,vTangent.xyz));vec3 bt=normalize(cross(n,t))*vTangent.w;
  vec3 viewTS=normalize(vec3(t.z,bt.z,n.z));
  if(useNormal){vec2 xy=(normalSpec.rg*2.-1.)*normalScale;vec3 nt=vec3(xy,sqrt(max(0.,1.-min(dot(xy,xy),1.))));n=normalize(t*nt.x+bt*nt.y+n*nt.z);}
  if(!gl_FrontFacing)n=-n;
  vec3 light=normalize(vec3(.24,.42,.875));float ndl=max(0.,dot(n,light));float ndv=abs(n.z);
  vec3 albedo=linearRGB(baseSample.rgb)*bodyColor.rgb;
  vec3 diffuseColor=(1.-normalSpec.b)*albedo;
  vec3 f0=mix(vec3(.04),albedo,normalSpec.b);
  float roughness=1.-(1.-normalSpec.a)*glossScale;
  float spec=pow(max(dot(n,normalize(light+vec3(0.,0.,1.))),0.),2.+pow(1.-roughness,2.)*256.);
  // Shader's packed channel math is recovered; studio illumination/global F0 are approximations.
  vec3 rgb=diffuseColor*(.27+.73*ndl)+spec*f0;
  if(useMatcap)rgb+=linearRGB(texture2D(matcapMap,geometricNormal.xy*.5+.5).rgb)*matcapStrength*gem.b;
  if(useVolume){vec2 uv0=vUV*volumeST.xy+volumeST.zw*time;float a0=texture2D(volumeMap,uv0).a;vec4 vol=texture2D(volumeMap,uv0-viewTS.xy*volumeStrength*a0);rgb+=linearRGB(vol.rgb)*volumeColor.rgb*vol.a*clamp(ndv-volumeShrink,0.,1.)*gem.a;}
  rgb+=scatterColor.rgb*exp(-gem.r*absorption)*pow(1.-ndv,scatterPower)*scatterWeight;
  // MainTex A belongs to a scene-color refraction blend, not opacity. The unavailable
  // game scene/refraction pass is deliberately omitted rather than inventing one.
  gl_FragColor=vec4(rgb,bodyColor.a);return;
 }
 float l=.48+.52*abs(dot(n,normalize(vec3(.24,.42,.875))));
 vec3 base=textured?linearRGB(baseSample.rgb):linearRGB(vec3(.48,.62,.73));gl_FragColor=vec4(base*l,1.);
}`;
const postVertex=`attribute vec2 position;varying vec2 uv;void main(){uv=position*.5+.5;gl_Position=vec4(position,0.,1.);}`;
const postFragment=`precision highp float;varying vec2 uv;uniform sampler2D image;void main(){vec3 c=max(texture2D(image,uv).rgb,vec3(0.));float peak=max(c.r,max(c.g,c.b));c=c/(1.+peak);gl_FragColor=vec4(pow(c,vec3(1./2.2)),1.);}`;
function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
function bindBuffer(data){gl.bindBuffer(gl.ARRAY_BUFFER,data);for(const [name,size,offset] of [['position',3,0],['normal',3,12],['uv',2,24],['tangent',4,32],['boneWeight',4,48],['boneIndex',4,64]]){gl.enableVertexAttribArray(locations[name]);gl.vertexAttribPointer(locations[name],size,gl.FLOAT,false,80,offset);}}
function makeBuffer(m,wire=false){const data=[];for(const f of m.faces){const p=f.map(c=>m.vertices[c[0]]),uv=f.map(c=>m.uvs[c[1]]||[0,0]),a=p[1].map((x,i)=>x-p[0][i]),b=p[2].map((x,i)=>x-p[0][i]),n=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],du1=uv[1][0]-uv[0][0],dv1=uv[1][1]-uv[0][1],du2=uv[2][0]-uv[0][0],dv2=uv[2][1]-uv[0][1],denom=du1*dv2-du2*dv1,inv=Math.abs(denom)>1e-12?1/denom:0,t=inv?a.map((x,i)=>(x*dv2-b[i]*dv1)*inv):[1,0,0],bt=inv?b.map((x,i)=>(x*du1-a[i]*du2)*inv):[0,1,0];for(const c of (wire?[f[0],f[1],f[1],f[2],f[2],f[0]]:f)){const norm=m.normals[c[2]]||n,cross=[norm[1]*t[2]-norm[2]*t[1],norm[2]*t[0]-norm[0]*t[2],norm[0]*t[1]-norm[1]*t[0]],sign=cross.reduce((sum,x,i)=>sum+x*bt[i],0)<0?-1:1;data.push(...m.vertices[c[0]],...norm,...(m.uvs[c[1]]||[0,0]),...t,sign);}}
 const expanded=[];let cursor=0;const skin=skinData.meshes[m.path_id];for(const f of m.faces){for(const c of (wire?[f[0],f[1],f[1],f[2],f[2],f[0]]:f)){expanded.push(...data.slice(cursor,cursor+12),...(skin?.weights[c[0]]||[1,0,0,0]),...(skin?.indices[c[0]]||[0,0,0,0]));cursor+=12;}}
 const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(expanded),gl.STATIC_DRAW);return {buffer,count:expanded.length/20};}
function loadTexture(id,uri){const tx=gl.createTexture();textures[id]=tx;gl.bindTexture(gl.TEXTURE_2D,tx);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);const im=new Image();im.onload=()=>{gl.bindTexture(gl.TEXTURE_2D,tx);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,im);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.generateMipmap(gl.TEXTURE_2D);window.previewLoadedTextureCount=(window.previewLoadedTextureCount||0)+1;if(id==='base')window.previewTextureLoaded=true;render();};im.onerror=()=>{window.previewTextureError=id;};im.src=uri;}
function bindTexture(unit,id){gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,textures[id]||textures.white);}
function u4(name,value){gl.uniform4fv(uniforms[name],new Float32Array(value));}
function u1(name,value){gl.uniform1f(uniforms[name],value);}
function blendValue(value){return [gl.ZERO,gl.ONE,gl.DST_COLOR,gl.SRC_COLOR,gl.ONE_MINUS_DST_COLOR,gl.SRC_ALPHA,gl.ONE_MINUS_SRC_COLOR,gl.DST_ALPHA,gl.ONE_MINUS_DST_ALPHA,gl.SRC_ALPHA_SATURATE,gl.ONE_MINUS_SRC_ALPHA][value]??gl.ONE;}
function culling(value){if(value===0)gl.disable(gl.CULL_FACE);else{gl.enable(gl.CULL_FACE);gl.cullFace(value===1?gl.FRONT:gl.BACK);}}
function fxMaterial(binding){const c=binding.colors,t=binding.textures;
 culling(binding.floats._Cull??binding.floats._Culling??0);
 const water=!!t._MainTex&&!t._MainTexture;
 if(water){
   bindTexture(1,t._MainTex.path_id);bindTexture(4,t._UVDistortTex?.path_id);gl.uniform1i(uniforms.fxMain,1);gl.uniform1i(uniforms.fxDistort,4);
   const st=c._MainTexScaleScroll||[1,1,0,0],anchor=c._MainTexOffsetAnchor||[0,0,0,0];u4('stMain',[st[0],st[1],anchor[0],anchor[1]]);u4('scrollMain',[st[2],st[3],0,0]);
   u4('stDistort',c._UVDistortScaleOffset||[1,1,0,0]);u4('scrollDistort',[0,0,0,0]);u4('distortion',c._UVDistortStrength||[0,0,0,0]);u4('tintMain',c._MainTexColor||[1,1,1,1]);gl.uniform1i(uniforms.useDistort,!!t._UVDistortTex);
   gl.uniform1i(uniforms.effect,3);
 }else{
 for(const [uniform,role,unit] of [['fxMain','_MainTexture',1],['fxSecond','_SecondTexture',2],['fxMask','_MaskTexture',3],['fxDistort','_DistortTexture',4]]){bindTexture(unit,t[role]?.path_id);gl.uniform1i(uniforms[uniform],unit);}
 for(const [uniform,key] of [['stMain','_MainTextureScaleOffset'],['stSecond','_SecondTextureScaleOffset'],['stMask','_MaskTextureScaleOffset'],['stDistort','_DistortScaleOffset']])u4(uniform,c[key]||[1,1,0,0]);
 for(const [uniform,key] of [['scrollMain','_MainTextureAnimateRotate'],['scrollSecond','_SecondTextureScrollRotate'],['scrollMask','_MaskTextureScrollRotate'],['scrollDistort','_DistortScrollAnchor']])u4(uniform,c[key]||[0,0,0,0]);
 u4('tintMain',c._MainTextureTint||[1,1,1,1]);u4('tintSecond',c._SecondTextureTintColor||[1,1,1,1]);u4('tintGeneral',c._GeneralTintColor||[1,1,1,1]);u4('distortion',c._DistortMainSecond||[0,0,0,0]);
 gl.uniform1i(uniforms.useSecond,!!t._SecondTexture&&binding.floats._SECOND_LAYER===1);gl.uniform1i(uniforms.useMask,!!t._MaskTexture&&binding.floats._MASK_LAYER===1);gl.uniform1i(uniforms.useDistort,!!t._DistortTexture&&binding.floats._UV_DISTORT===1);
 gl.uniform1i(uniforms.forceClampMask,binding.floats._MaskTextureForceClamp===1);gl.uniform1i(uniforms.distortIsNormal,binding.floats._DistortIsNormal===1);
 gl.uniform1i(uniforms.useFresnel,binding.floats._FRESNEL===1);u1('fresnelMin',binding.floats._FresnelMin||0);u1('fresnelMax',binding.floats._FresnelMax??1);u1('fresnelPower',binding.floats._FresnelPower||1);u4('fresnelCenter',c._FresnelCenterTint||[1,1,1,1]);u4('fresnelRim',c._FresnelRimTint||[1,1,1,1]);
 }
 gl.blendFuncSeparate(blendValue(binding.floats._SrcBlend??1),blendValue(binding.floats._DstBlend??1),blendValue(binding.floats._SrcAlphaBlend??1),blendValue(binding.floats._DstAlphaBlend??1));
}
function bodyMaterial(binding){const c=binding.colors,f=binding.floats,t=binding.textures;
 culling(f._Culling??f._Cull??2);
 for(const [uniform,role,unit] of [['normalMap','_NormalSpecMap',1],['gemMap','_GemParamMap',2],['volumeMap','_VolumeTexture',3],['matcapMap','_SpecMatcap',4]]){bindTexture(unit,t[role]?.path_id);gl.uniform1i(uniforms[uniform],unit);}
 // Exact packed channel mapping recovered from the main DX11 pixel shader, program 578.
 gl.uniform1i(uniforms.useNormal,!!t._NormalSpecMap);gl.uniform1i(uniforms.useGem,!!t._GemParamMap);gl.uniform1i(uniforms.useVolume,!!t._VolumeTexture&&binding.shader_keywords.includes('_USE_VOLUME_TEX'));gl.uniform1i(uniforms.useMatcap,!!t._SpecMatcap&&binding.shader_keywords.includes('_USE_MATCAP_SPECULAR'));gl.uniform1i(uniforms.cutout,binding.shader_keywords.includes('_USE_CUTOUT'));
 u4('bodyColor',c._Color||[1,1,1,1]);u4('volumeColor',c._VolumeColor||[0,0,0,0]);u4('scatterColor',c._ScatterColor||[0,0,0,0]);u4('volumeST',c._VolumeTextureParam||[1,1,0,0]);
 u1('cutoff',f._Cutoff??.5);u1('normalScale',f._BumpScale??1);u1('glossScale',f._GlossMapScale??1);u1('ior',f._RefractionIndex??1.5);u1('matcapStrength',f._SpecMatcapStr??0);u1('volumeStrength',f._VolumeStrength??0);u1('volumeShrink',f._VolumeShrinkStrength??0);u1('absorption',f._ScatterAbsorbtion??1);u1('scatterPower',f._DirectScatterPower??4);u1('scatterWeight',f._ScatterRim??0);
}
function makeTarget(){if(hdrTarget){gl.deleteTexture(hdrTarget.texture);gl.deleteFramebuffer(hdrTarget.framebuffer);gl.deleteRenderbuffer(hdrTarget.depth);}const texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,canvas.width,canvas.height,0,gl.RGBA,hdrAvailable?halfFloat.HALF_FLOAT_OES:gl.UNSIGNED_BYTE,null);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);const framebuffer=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,framebuffer);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,texture,0);const depth=gl.createRenderbuffer();gl.bindRenderbuffer(gl.RENDERBUFFER,depth);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,canvas.width,canvas.height);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth);if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('离屏渲染目标不完整');hdrTarget={texture,framebuffer,depth};}
function finish(){gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.disable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.useProgram(postProgram);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,hdrTarget.texture);gl.uniform1i(postImage,0);gl.bindBuffer(gl.ARRAY_BUFFER,postBuffer);gl.enableVertexAttribArray(postPosition);gl.vertexAttribPointer(postPosition,2,gl.FLOAT,false,8,0);gl.drawArrays(gl.TRIANGLES,0,3);gl.useProgram(program);gl.enable(gl.DEPTH_TEST);}
function draw(id,wire=false){const key=id+(wire?':wire':'');if(!buffers[key])buffers[key]=makeBuffer(meshes[id],wire);const clip=skinData.clips[poseIndex],palettes=clip?.palettes[id];gl.uniform1i(uniforms.useSkin,!!palettes);if(palettes){const frame=Math.min(palettes.length-1,Math.max(0,Math.round(poseTime*30)));gl.uniformMatrix4fv(uniforms['boneMatrices[0]'],false,new Float32Array(palettes[frame]));}bindBuffer(buffers[key].buffer);gl.drawArrays(wire?gl.LINES:gl.TRIANGLES,0,buffers[key].count);}
function render(){if(!ready||!hdrTarget)return;gl.useProgram(program);gl.bindFramebuffer(gl.FRAMEBUFFER,hdrTarget.framebuffer);gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(.007,.018,.032,1);gl.depthMask(true);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.uniform1f(uniforms.yaw,yaw);gl.uniform1f(uniforms.pitch,pitch);gl.uniform1f(uniforms.zoom,zoom);gl.uniform1f(uniforms.aspect,canvas.width/canvas.height);gl.uniform1f(uniforms.time,clock);gl.uniform1i(uniforms.effect,0);bindTexture(0,'base');gl.uniform1i(uniforms.diffuse,0);gl.uniform1i(uniforms.textured,meshes[active].texture&&$('displayMode').value!=='clay'&&!!textureURI);
 const materialMode=$('displayMode').value==='material';if(materialMode&&meshes[active].texture){for(const id of meshes[active].source_path_ids||[active]){gl.uniform1i(uniforms.effect,4);bodyMaterial(bodyBindings[id]);draw(id);}}else draw(active);
 let fxDraws=0;const mode=$('fxMode').value;if(mode!=='off'&&active==='assembly'&&poseIndex<0){
   gl.depthMask(false);gl.disable(gl.CULL_FACE);if(mode==='simple')gl.enable(gl.BLEND);
   for(const [id,binding] of Object.entries(fxBindings)){gl.uniform1i(uniforms.effect,mode==='geometry'?2:1);if(mode==='simple')fxMaterial(binding);draw(id,mode==='geometry');fxDraws++;}
   gl.disable(gl.BLEND);gl.depthMask(true);
 }
 finish();
 window.previewState={pathID:active,sourcePathIDs:meshes[active].source_path_ids||[active],vertices:meshes[active].vertices.length,triangles:meshes[active].faces.length,textured:!!meshes[active].texture,displayMode:$('displayMode').value,hdr:hdrAvailable,fxDraws,fxMode:mode,yaw,pitch,zoom,textureTime:clock,glError:gl.getError()};
}
function updateModeNote(){const m=meshes[active],mode=$('displayMode').value;$('bindingNote').textContent=!m.texture?'此对照网格未绑定专用材质。':mode==='material'?'已接原始法线、参数图、晶体与 Matcap。折射场景、光照、FX 层组合与最终调色仍为离线近似。':mode==='texture'?'仅原始 UV 主色与简化光照，便于对照晶体材质。':'仅几何与简化光照。';}
function selectMesh(id){active=id;const m=meshes[id],low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];for(const v of m.vertices)v.forEach((x,i)=>{low[i]=Math.min(low[i],x);high[i]=Math.max(high[i],x);});gl.uniform3fv(uniforms.center,new Float32Array(low.map((v,i)=>(v+high[i])/2)));gl.uniform1f(uniforms.radius,Math.max(...low.map((v,i)=>high[i]-v))/2||1);$('modelName').textContent=m.name;$('modelInfo').textContent=`${m.vertices.length.toLocaleString()} 顶点\n${m.faces.length.toLocaleString()} 三角面\n${m.source_path_ids?'源 pathID '+m.source_path_ids.join(' / '):'pathID '+id}`;$('objLink').href=m.obj;$('objLink').textContent=id==='assembly'?'下载主刃 OBJ':'下载当前 OBJ';updateModeNote();$('fxMode').disabled=id!=='assembly';$('animate').disabled=id!=='assembly';yaw=.70;pitch=.03;zoom=.88;render();}
function resize(){const r=canvas.getBoundingClientRect(),ratio=Math.min(window.devicePixelRatio||1,2);canvas.width=Math.max(1,Math.round(r.width*ratio));canvas.height=Math.max(1,Math.round(r.height*ratio));if(ready)makeTarget();render();}
try{
 gl=canvas.getContext('webgl',{antialias:true,preserveDrawingBuffer:true});if(!gl)throw Error('此浏览器未提供 WebGL；可查看下方三视角图片。');program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,vertexSource));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,fragmentSource));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);
 for(let i=0;i<gl.getProgramParameter(program,gl.ACTIVE_UNIFORMS);i++){const n=gl.getActiveUniform(program,i).name;uniforms[n]=gl.getUniformLocation(program,n);}
 for(const n of ['position','normal','uv','tangent','boneWeight','boneIndex'])locations[n]=gl.getAttribLocation(program,n);
 halfFloat=gl.getExtension('OES_texture_half_float');hdrAvailable=!!halfFloat&&!!gl.getExtension('EXT_color_buffer_half_float');
 postProgram=gl.createProgram();gl.attachShader(postProgram,shader(gl.VERTEX_SHADER,postVertex));gl.attachShader(postProgram,shader(gl.FRAGMENT_SHADER,postFragment));gl.linkProgram(postProgram);if(!gl.getProgramParameter(postProgram,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(postProgram));postPosition=gl.getAttribLocation(postProgram,'position');postImage=gl.getUniformLocation(postProgram,'image');postBuffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,postBuffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
 gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);textures.white=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,textures.white);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
 if(textureURI)loadTexture('base',textureURI);for(const [id,uri] of Object.entries(fxImages))loadTexture(id,uri);ready=true;selectMesh(active);resize();
}catch(e){$('error').textContent=e.message;$('error').style.display='block';window.previewError=e.message;}
$('model').addEventListener('change',e=>{if(ready)selectMesh(e.target.value);});$('displayMode').addEventListener('change',()=>{updateModeNote();render();});$('fxMode').addEventListener('change',render);
function poseNote(){const c=skinData.clips[poseIndex];$('poseReadout').textContent=c?poseTime.toFixed(2)+' / '+c.duration+'s · 主刃骨骼动作；配件静态，冰水层暂隐藏':' ';window.poseState={clip:c?.name,time:poseTime,frames:c?.times.length};}
$('pose').onchange=()=>{poseIndex=Number($('pose').value);poseTime=0;$('poseTime').value=0;$('poseTime').max=skinData.clips[poseIndex]?.duration||1;$('model').value='assembly';$('displayMode').value='material';selectMesh('assembly');if(poseIndex>=0){const [low,high]=skinData.clips[poseIndex].bounds;gl.uniform3fv(uniforms.center,new Float32Array(low.map((v,i)=>(v+high[i])/2)));gl.uniform1f(uniforms.radius,Math.max(...low.map((v,i)=>high[i]-v))/2*1.05);}poseNote();render();};
$('poseTime').oninput=()=>{poseTime=Number($('poseTime').value);poseNote();render();};
function poseFrame(now){if(!posePlaying)return;const c=skinData.clips[poseIndex];if(c){poseTime=(poseTime+Math.min(.1,(now-poseLast)/1000))%c.duration;$('poseTime').value=poseTime;poseNote();render();}poseLast=now;requestAnimationFrame(poseFrame);}
$('posePlay').onchange=()=>{posePlaying=$('posePlay').checked;poseLast=performance.now();if(posePlaying)requestAnimationFrame(poseFrame);};
function animateFrame(now){if(!playing)return;clock=savedTime+(now-started)/1000;render();requestAnimationFrame(animateFrame);}
$('animate').addEventListener('change',()=>{playing=$('animate').checked;if(playing){savedTime=clock-(performance.now()-started)/1000;requestAnimationFrame(animateFrame);}});
$('reset').onclick=()=>{yaw=.70;pitch=.03;zoom=.88;render();};$('save').onclick=()=>{render();const a=document.createElement('a');a.download='chain-sword-candidate-'+active+'.png';a.href=canvas.toDataURL('image/png');a.click();};window.addEventListener('resize',resize);
let drag=null;canvas.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);canvas.focus();});canvas.addEventListener('pointermove',e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.009;pitch+=(e.clientY-drag[1])*.009;drag=[e.clientX,e.clientY];render();});canvas.addEventListener('pointerup',()=>drag=null);canvas.addEventListener('pointercancel',()=>drag=null);canvas.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.2,Math.min(5,zoom*Math.exp(-e.deltaY*.001)));render();},{passive:false});canvas.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','=','Home'].includes(e.key)){e.preventDefault();if(e.key==='ArrowLeft')yaw-=.12;if(e.key==='ArrowRight')yaw+=.12;if(e.key==='ArrowUp')pitch-=.12;if(e.key==='ArrowDown')pitch+=.12;if(e.key==='+'||e.key==='=')zoom=Math.min(5,zoom*1.12);if(e.key==='-')zoom=Math.max(.2,zoom/1.12);if(e.key==='Home'){yaw=.7;pitch=.03;zoom=.88;}render();}});
for(const kind of [...new Set(records.map(r=>r.type))].sort()){const o=document.createElement('option');o.value=kind;o.textContent=kind;$('kind').append(o);}
let limit=60;function inventory(){const query=$('search').value.toLowerCase(),kind=$('kind').value,branch=$('branch').value;const selected=records.filter(r=>(!kind||r.type===kind)&&(!query||[r.name,r.path_id,...(r.source_paths||[])].join(' ').toLowerCase().includes(query))&&(!branch||[r.name,...(r.source_paths||[])].join(' ').includes(branch)));$('rows').replaceChildren();for(const r of selected.slice(0,limit)){const row=document.createElement('tr');for(const text of [r.type,r.name||'(未命名)',r.path_id]){const cell=document.createElement('td');cell.textContent=text;row.append(cell);}const source=document.createElement('div');source.className='small';source.style.color='#60778a';source.textContent=(r.source_paths||[])[0]||r.bundle;row.children[1].append(source);const links=document.createElement('td');for(const [label,path] of Object.entries(r.exports||{})){const a=document.createElement('a');a.textContent=label.toUpperCase();a.href='../export/'+path;links.append(a);}row.append(links);$('rows').append(row);}$('count').textContent=`${selected.length.toLocaleString()} 条匹配，当前显示 ${Math.min(limit,selected.length).toLocaleString()} 条；完整导出 ${records.length.toLocaleString()} 条。`;$('more').hidden=selected.length<=limit;}
for(const id of ['search','kind','branch'])$(id).addEventListener(id==='search'?'input':'change',()=>{limit=60;inventory();});$('more').onclick=()=>{limit+=100;inventory();};inventory();
