const {chromium}=require('C:/Users/Administrator/.agents/skills/browser-debugging/scripts/node_modules/playwright');
const fs=require('fs'),path=require('path');
const out=path.resolve('artifacts/game-research/chain-sword-star/battle');
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--enable-unsafe-swiftshader']});try{
 const page=await browser.newPage({viewport:{width:1100,height:850}}),errors=[],network=[];page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(/^http/.test(r.url()))network.push(r.url());});
 await page.goto('file:///'+path.join(out,'preview.html').replaceAll('\\','/'));
 await page.waitForFunction(()=>window.previewError||window.previewLoadedTextureCount>=Object.keys(fxImages).length);
 const problem=await page.evaluate(()=>window.previewError);if(problem)throw Error(problem);
 const clips=[];
 for(let i=0;i<3;i++){await page.locator('#battleClip').selectOption(String(i));
  const states=[];for(const fraction of [.15,.35,.65,.99]){await page.locator('#battleTime').evaluate((e,f)=>{e.value=Number(e.max)*f;e.dispatchEvent(new Event('input'));},fraction);const state=await page.evaluate(()=>window.battleState);if(state.error)throw Error('GL error '+state.error);states.push(state);if(fraction===.35)await page.locator('canvas').screenshot({path:path.join(out,'battle-'+i+'.png')});}
  if(!states.some(s=>s.visible>0))throw Error('No visible particles in '+i);clips.push(states);
 }
 await page.locator('#battleReplay').click();await page.waitForFunction(()=>window.battleState.time>.08);await page.locator('#battlePlay').uncheck();
 await page.setViewportSize({width:390,height:800});const width=await page.evaluate(()=>document.documentElement.scrollWidth);if(width>390)throw Error('Mobile overflow');
 if(errors.length||network.length)throw Error(JSON.stringify({errors,network}));const report={status:'passed',clips,errors,network,textures:await page.evaluate(()=>window.previewLoadedTextureCount),mobileWidth:width};fs.writeFileSync(path.join(out,'browser-verification.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({status:'passed',textures:report.textures,clips:clips.length}));
 }finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
