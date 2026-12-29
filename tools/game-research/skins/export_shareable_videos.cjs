// Deterministic local render of the same anonymous offline viewer; no game code.
const {chromium}=require('C:/Users/Administrator/.agents/skills/browser-debugging/scripts/node_modules/playwright');
const fs=require('fs'),path=require('path'),{spawn,execFileSync}=require('child_process');
const root=path.resolve(__dirname,'../../..'),out=path.join(root,'artifacts/game-research/chain-sword-star/shareable');
const FPS=30,WIDTH=720,HEIGHT=1080;
const captureCSS='<style>main{display:block!important;height:100vh!important;min-height:0!important}.stage{width:100vw!important;height:100vh!important;min-height:0!important}aside,.fullscreen{display:none!important}</style>';
function hook(character){return character?`
window.exportFrame=async(mode,index,t,angle)=>{sequence=false;$('posePlay').checked=false;$('rotate').checked=false;if($('model').value!==mode){$('model').value=mode;$('model').onchange();}if(clipIndex!==index||!clipData)await selectClip(index);clock=t;yaw=.35+angle;readout();render();return canvas.toDataURL('image/jpeg',.95);};
`:`
window.exportFrame=async(mode,index,t,angle)=>{$('posePlay').checked=false;$('rotate').checked=false;$('animate').checked=false;if(poseIndex!==index){$('pose').value=index;$('pose').onchange();}clock=t;poseTime=t;yaw=.7+angle;poseNote();render();return canvas.toDataURL('image/jpeg',.95);};
`;}
async function render(browser,character){
 const input=path.join(out,character?'云庆部件-离线预览.html':'链剑-离线预览.html'),filename=character?'云庆部件-预览.mp4':'链剑-预览.mp4';
 const report={file:filename,externalRequests:[],errors:[]};
 const context=await browser.newContext({viewport:{width:WIDTH,height:HEIGHT},deviceScaleFactor:1,offline:true});
 const page=await context.newPage();page.on('pageerror',e=>report.errors.push(String(e)));page.on('request',r=>{if(/^https?:/.test(r.url()))report.externalRequests.push(r.url());});
 // A private in-memory copy adds deterministic render control, never written to delivery HTML.
 let html=fs.readFileSync(input,'utf8').replaceAll('\r\n','\n'),anchor='}\nmain().catch(';
 if(!html.includes(anchor))throw Error('Render anchor missing');
 html=html.replace(anchor,hook(character)+'}\nmain().catch(').replace('</style>', '</style>'+captureCSS);
 await page.goto('about:blank');await page.setContent(html,{waitUntil:'load',timeout:120000});
 await page.waitForFunction(()=>document.getElementById('loading').hidden&&!document.getElementById('error').textContent,null,{timeout:120000});
 await page.waitForFunction(()=>!!window.exportFrame,null,{timeout:30000});
 const duration=character?20.7:19;
 const video=spawn('ffmpeg',['-hide_banner','-loglevel','error','-y','-f','image2pipe','-framerate',String(FPS),'-vcodec','mjpeg','-i','pipe:0','-an','-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p','-movflags','+faststart','-map_metadata','-1',path.join(out,filename)],{stdio:['pipe','ignore','pipe']});
 let ffError='';video.stderr.on('data',b=>ffError+=b);const exit=new Promise((resolve,reject)=>{video.on('error',reject);video.on('close',code=>code===0?resolve():reject(Error(ffError)));});
 try{
  for(let frame=0;frame<Math.round(duration*FPS);frame++){
   const time=frame/FPS;let mode='all',index=-1,t=time,angle=time/12*Math.PI*2;
   if(character){
    if(time<10.7){let offset=time;index=0;const lengths=[4,1.3,4,1.4];while(offset>=lengths[index]&&index<3){offset-=lengths[index++];}t=Math.min(offset,lengths[index]-.001);angle=.18*Math.sin(time*.5);}
    else if(time<16.7){mode='hood';index=2;t=(time-10.7)%4;angle=(time-10.7)/6*Math.PI*2;}
    else{mode='fx';index=2;t=(time-16.7)%4;angle=.1;}
   }else if(time>=12){const time2=time-12;if(time2<1){index=0;t=time2;}else if(time2<3){index=1;t=time2-1;}else{index=2;t=time2-3;}angle=0;}
   const uri=await page.evaluate(async args=>await window.exportFrame(...args),[mode,index,t,angle]);
   const jpeg=Buffer.from(uri.slice(uri.indexOf(',')+1),'base64');
   if(!video.stdin.write(jpeg))await new Promise(resolve=>video.stdin.once('drain',resolve));
   if(frame===Math.round(FPS*2))await page.screenshot({path:path.join(out,character?'云庆预览.png':'链剑预览.png')});
   if(frame%150===0)console.log(JSON.stringify({file:filename,frame,total:Math.round(duration*FPS)}));
  }
  video.stdin.end();await exit;
  report.media=JSON.parse(execFileSync('ffprobe',['-v','error','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration,size','-of','json',path.join(out,filename)],{encoding:'utf8'}));
  report.glError=await page.locator('canvas').getAttribute('data-gl-error');
  if(report.errors.length||report.externalRequests.length||(report.glError&&report.glError!=='0'))throw Error(JSON.stringify(report));
 }catch(e){video.kill();throw e;}finally{await context.close();}
 return report;
}
let browser;
(async()=>{
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--enable-unsafe-swiftshader']});
 const reports=[];for(const character of [false,true])reports.push(await render(browser,character));
 fs.writeFileSync(path.join(out,'video-audit.json'),JSON.stringify(reports,null,2));
 console.log(JSON.stringify({status:'passed',videos:reports.map(r=>({file:r.file,...r.media.format}))}));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();});
