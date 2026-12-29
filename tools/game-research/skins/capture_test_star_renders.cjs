const {chromium}=require('C:/Users/Administrator/.agents/skills/browser-debugging/scripts/node_modules/playwright');
const fs=require('fs'),path=require('path'),{pathToFileURL}=require('url');
const dir=path.resolve(__dirname,'../../../artifacts/game-research/test-stars-20261103/renders');
let browser;
(async()=>{
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--enable-unsafe-swiftshader']});
 const context=await browser.newContext({viewport:{width:1080,height:1440},deviceScaleFactor:1,offline:true}),page=await context.newPage(),errors=[],network=[];
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
 await page.goto(pathToFileURL(path.join(dir,'preview.html')).href,{waitUntil:'load'});await page.waitForFunction(()=>window.renderReady,null,{timeout:120000});
 const shots=[[0,-.18,.025,'妖刀姬-资源还原-正面.png'],[0,Math.PI+.32,.025,'妖刀姬-资源还原-背面.png'],[1,.28,.025,'阔刀-资源还原-正面.png'],[1,Math.PI+.28,.025,'阔刀-资源还原-反面.png']];
 const results=[];for(const [id,yaw,pitch,name] of shots){const image=await page.evaluate(args=>window.capture(...args),[id,yaw,pitch]);fs.writeFileSync(path.join(dir,name),Buffer.from(image.split(',')[1],'base64'));const state=await page.evaluate(()=>window.renderState);if(state.glError)throw Error(JSON.stringify(state));results.push({file:name,...state});}
 if(errors.length||network.length)throw Error(JSON.stringify({errors,network}));fs.writeFileSync(path.join(dir,'render-verification.json'),JSON.stringify({status:'passed',results,errors,network},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();});
