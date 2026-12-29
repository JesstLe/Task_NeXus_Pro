// One grouped check of file://, offline interactions and recording downloads.
const {chromium}=require('C:/Users/Administrator/.agents/skills/browser-debugging/scripts/node_modules/playwright');
const fs=require('fs'),path=require('path'),{pathToFileURL}=require('url'),{execFileSync}=require('child_process');
const out=path.resolve(__dirname,'../../../artifacts/game-research/chain-sword-star/shareable');
let browser;
(async()=>{
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--enable-unsafe-swiftshader']});
 const context=await browser.newContext({viewport:{width:1280,height:800},deviceScaleFactor:1,offline:true,acceptDownloads:true}),reports=[];
 for(const character of [false,true]){
  const page=await context.newPage(),errors=[],network=[];page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
  const file=character?'云庆部件-离线预览.html':'链剑-离线预览.html';
  await page.goto(pathToFileURL(path.join(out,file)).href,{waitUntil:'load'});
  await page.waitForFunction(()=>document.getElementById('loading').hidden&&!document.getElementById('error').textContent);
  if(!character)await page.locator('#pose').selectOption('0');
  await page.locator('#posePlay').uncheck();
  for(const value of character?['0','1','2','3']:['0','1','2']){
   await page.locator('#pose').selectOption(value);
   await page.waitForFunction(()=>document.getElementById('loading').hidden);
   await page.locator('#poseTime').evaluate(e=>{e.value=Number(e.max)*.5;e.dispatchEvent(new Event('input'));});
   if(character&&await page.locator('canvas').getAttribute('data-gl-error')!=='0')throw Error('WebGL export error');
  }
  await page.locator('#model').selectOption(character?'hood':'blade');
  await page.locator('canvas').focus();await page.keyboard.press('ArrowRight');
  await page.screenshot({path:path.join(out,character?'云庆离线版.png':'链剑离线版.png')});
  const imageDownload=page.waitForEvent('download');await page.locator('#save').click();
  const saved=await imageDownload;await saved.saveAs(path.join(out,character?'cloud-save-check.png':'chain-save-check.png'));
  if(character){await page.locator('#model').selectOption('all');}
  await page.locator('#pose').selectOption(character?'0':'1');
  await page.waitForFunction(()=>document.getElementById('loading').hidden);
  await page.locator('#record').click();await page.locator('#posePlay').check();
  await page.waitForFunction(()=>Number(document.getElementById('poseTime').value)>.8);
  const videoDownload=page.waitForEvent('download');await page.locator('#record').click();
  const video=await videoDownload,recording=path.join(out,(character?'cloud':'chain')+'-recording-check'+path.extname(video.suggestedFilename()));await video.saveAs(recording);
  const media=JSON.parse(execFileSync('ffprobe',['-v','error','-show_entries','stream=codec_name,width,height:format=duration,size','-of','json',recording],{encoding:'utf8'}));
  if(Number(media.format.duration)<.3||Number(media.format.size)<1000||errors.length||network.length)throw Error(JSON.stringify({file,media,errors,network}));
  reports.push({file,offline:true,errors,externalRequests:network,recording:media});await page.close();
 }
 fs.writeFileSync(path.join(out,'offline-audit.json'),JSON.stringify(reports,null,2));
 console.log(JSON.stringify({status:'passed',files:reports.map(x=>x.file),recordingDownloads:reports.length}));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();});
