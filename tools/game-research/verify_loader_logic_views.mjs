import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const root=process.cwd();
const directory=path.resolve(process.argv[2]??'');
assert(process.argv[2], 'Pass the completed reference-verification directory');
const previous=JSON.parse(await fs.readFile(path.join(directory,'report.json'),'utf8'));
assert.equal(previous.failed,0);
assert.equal(previous.passed,9);
const entries=(await Promise.all(['entries-core-loader-logic.json','entries-input-consumers.json'].map(async name=>
  JSON.parse(await fs.readFile(path.join(root,'docs/performance/reference',name),'utf8'))))).flat();
const {chromium}=await import(pathToFileURL('C:/Users/Administrator/.agents/skills/browser-debugging/scripts/node_modules/playwright/index.mjs').href);
const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
const checks=[];
try {
  const page=await browser.newPage({viewport:{width:1440,height:1000},locale:'zh-CN'});
  for(const id of ['logic-add','logic-nand','logic-events','input-consumer-config','input-consumer-native']) {
    const entry=entries.find(e=>e.id===id);
    assert(entry,id);
    for(const width of [1440,390]) {
      await page.setViewportSize({width,height:width===1440?1000:844});
      await page.goto(pathToFileURL(path.join(root,'docs/performance/reference/index.html')).href+'#entry='+id);
      await page.locator('main h1').waitFor();
      assert.equal(await page.locator('main h1').innerText(),entry.title);
      const dimensions=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,client:document.documentElement.clientWidth}));
      assert(dimensions.scroll<=dimensions.client+1);
      const screenshot=`${width}-${id}.png`;
      await page.screenshot({path:path.join(directory,screenshot),animations:'disabled'});
      checks.push({id,width,dimensions,screenshot});
    }
  }
  await fs.writeFile(path.join(directory,'loader-logic-input-views.json'),JSON.stringify({passed:true,checks},null,2)+'\n');
  console.log(JSON.stringify({passed:true,checks}));
} finally {await browser.close();}
