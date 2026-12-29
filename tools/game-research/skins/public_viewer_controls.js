}catch(e){$('loading').hidden=true;$('error').textContent='3D 预览无法启动，请更换浏览器后重试。';$('error').hidden=false;return;}
$('model').onchange=e=>{poseIndex=-1;$('pose').value='-1';poseTime=0;poseNote();selectMesh(e.target.value);};
$('displayMode').onchange=render;$('fxMode').onchange=render;
function poseNote(){const c=skinData.clips[poseIndex];$('poseReadout').textContent=poseTime.toFixed(2)+' / '+(c?.duration||0).toFixed(2)+' s';$('poseTime').disabled=!c;$('posePlay').disabled=!c;$('poseTime').value=poseTime;}
$('pose').onchange=()=>{poseIndex=Number($('pose').value);poseTime=0;$('poseTime').max=skinData.clips[poseIndex]?.duration||1;$('model').value='assembly';selectMesh('assembly');if(poseIndex>=0){viewBounds=skinData.clips[poseIndex].bounds;fitCamera();}poseNote();render();};
$('poseTime').oninput=()=>{poseTime=Number($('poseTime').value);poseNote();render();};
$('zoom').oninput=()=>{zoom=Number($('zoom').value);render();};
$('reset').onclick=()=>{yaw=.70;pitch=.03;zoom=.88;$('zoom').value=zoom;render();};
$('save').onclick=()=>{render();const a=document.createElement('a');a.download='model-preview.png';a.href=canvas.toDataURL('image/png');a.click();};
$('fullscreen').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen?.();else document.documentElement.requestFullscreen?.();};
window.addEventListener('resize',resize);
new ResizeObserver(resize).observe(canvas);
let pointers=new Map(),pinch=0;
canvas.addEventListener('pointerdown',e=>{pointers.set(e.pointerId,[e.clientX,e.clientY]);canvas.setPointerCapture(e.pointerId);canvas.focus();if(pointers.size===2){const [a,b]=[...pointers.values()];pinch=Math.hypot(a[0]-b[0],a[1]-b[1]);}});
canvas.addEventListener('pointermove',e=>{const old=pointers.get(e.pointerId);if(!old)return;pointers.set(e.pointerId,[e.clientX,e.clientY]);if(pointers.size===2){const [a,b]=[...pointers.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(pinch>0)zoom=Math.max(.2,Math.min(5,zoom*d/pinch));pinch=d;}else{yaw+=(e.clientX-old[0])*.009;pitch+=(e.clientY-old[1])*.009;}$('zoom').value=zoom;render();});
for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,e=>{pointers.delete(e.pointerId);pinch=0;});
canvas.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.2,Math.min(5,zoom*Math.exp(-e.deltaY*.001)));$('zoom').value=zoom;render();},{passive:false});
canvas.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','=','Home'].includes(e.key)){e.preventDefault();if(e.key==='ArrowLeft')yaw-=.12;if(e.key==='ArrowRight')yaw+=.12;if(e.key==='ArrowUp')pitch-=.12;if(e.key==='ArrowDown')pitch+=.12;if(e.key==='+'||e.key==='=')zoom=Math.min(5,zoom*1.12);if(e.key==='-')zoom=Math.max(.2,zoom/1.12);if(e.key==='Home'){yaw=.7;pitch=.03;zoom=.88;}$('zoom').value=zoom;render();}});
poseNote();
let last=performance.now();
function frame(now){const dt=document.hidden?0:Math.min(.1,(now-last)/1000);last=now;let dirty=false;if($('animate').checked&&!$('animate').disabled){clock+=dt;dirty=true;}if($('rotate').checked&&pointers.size===0){yaw+=dt*.32;dirty=true;}if($('posePlay').checked&&poseIndex>=0){const c=skinData.clips[poseIndex];poseTime=(poseTime+dt)%c.duration;poseNote();dirty=true;}if(dirty)render();requestAnimationFrame(frame);}
requestAnimationFrame(frame);
