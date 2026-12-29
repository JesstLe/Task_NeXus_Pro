// Independent file:// browser verification; no TaskNexus/native-window access.
// Uses actual generated entries. A separate temporary text-rendering fixture is marked synthetic.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const documentPath = path.join(root, 'docs/performance/reference/index.html');
const html = await fs.readFile(documentPath, 'utf8');
const embedded = /(<script id="reference-data" type="application\/json">)([\s\S]*?)(<\/script>)/;
const match = html.match(embedded);
assert.ok(match, 'embedded data script must exist');
const data = JSON.parse(match[2]);
assert.ok(data.entries.length, 'reference must contain real entries');
const longestCodeEntry = data.entries.filter(entry => entry.code?.length).sort((a,b) => Math.max(...b.code.map(block => block.content.length)) - Math.max(...a.code.map(block => block.content.length)))[0];
const output = path.join(root, 'artifacts/reference-verification', new Date().toISOString().replace(/[:.]/g, '-'));
await fs.mkdir(output, { recursive: true });
const modulePath = process.env.PLAYWRIGHT_MODULE_PATH || 'C:\\Users\\Administrator\\.agents\\skills\\browser-debugging\\scripts\\node_modules\\playwright';
const { chromium } = await import(pathToFileURL(path.join(modulePath, 'index.mjs')).href);
const { expect } = await import(pathToFileURL(path.join(modulePath, 'test.mjs')).href);
const results = [];
const screenshots = [];
let browser;
let context;
let page;
const errors = [];
const network = [];
const normalize = value => String(value || '').normalize('NFKC').toLocaleLowerCase();
async function check(name, fn) { const start=Date.now(); try { await fn(); results.push({name,passed:true,elapsed_ms:Date.now()-start});console.log('PASS '+name); } catch(error) { results.push({name,passed:false,error:String(error.stack||error)});console.error('FAIL '+name+': '+error.message); } }
async function shot(name) { await page.screenshot({path:path.join(output,name+'.png'),animations:'disabled'}); screenshots.push(name+'.png'); }
async function navigate(entry) { await page.goto(pathToFileURL(documentPath).href+'#entry='+encodeURIComponent(entry.id)); await expect(page.locator('main h1')).toHaveText(entry.title); }
try {
    browser = await chromium.launch({headless:true,executablePath:process.env.TN_UI_BROWSER_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'});
    context = await browser.newContext({viewport:{width:1440,height:1000},locale:'zh-CN',reducedMotion:'reduce'});
    await context.route('**/*',route=>{const url=route.request().url();if(/^https?:/.test(url)){network.push(url);return route.abort();}return route.continue();});
    page = await context.newPage(); page.on('pageerror',error=>errors.push(error.message));
    await check('file://离线首页及真实条目总数',async()=>{
        await page.goto(pathToFileURL(documentPath).href);
        await expect(page.locator('main h1')).toHaveText('游戏研究参考');
        await expect(page.locator('.catalog-list li')).toHaveCount(data.entries.length);
        await expect(page.locator('#result-count')).toHaveText(`${data.entries.length} / ${data.entries.length} 个条目`);
        assert.equal(await page.locator('script[src],link[rel=stylesheet],img[src]').count(),0);
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
        await shot('1440x1000-index');
    });
    await check('全部条目深链接和代码原文逐块一致',async()=>{
        for(const entry of data.entries){
            await navigate(entry);
            const values=await page.locator('.code-block code').allTextContents();
            assert.deepEqual(values,(entry.code||[]).map(block=>block.content),entry.id+' code fidelity');
            assert.equal(await page.locator('.code-block code *').count(),0,'code must contain text only');
            const relations=await page.locator('.relations a').evaluateAll(links=>links.map(link=>new URLSearchParams(link.hash.slice(1)).get('entry')));
            relations.forEach(id=>assert.ok(data.entries.some(value=>value.id===id),'relation target must exist'));
        }
    });
    await check('标题/签名/代码全文搜索、无结果和清除',async()=>{
        await page.goto(pathToFileURL(documentPath).href);
        const search=page.getByRole('searchbox',{name:'搜索标题、函数、字段或代码'});
        const chosen=data.entries.find(entry=>entry.signature && entry.code?.length)||data.entries[0];
        const candidates=[chosen.title,chosen.signature].filter(Boolean);
        const codeToken=chosen.code?.map(block=>block.content).join('\n').match(/[A-Za-z_][A-Za-z0-9_]{9,}/)?.[0];
        if(codeToken)candidates.push(codeToken);
        for(const text of candidates){
            await search.fill(text);
            const tokens=normalize(text).trim().split(/\s+/).filter(Boolean);
            const expected=data.entries.filter(entry=>tokens.every(token=>normalize(JSON.stringify(entry)).includes(token))).length;
            await expect(page.locator('.catalog-list li')).toHaveCount(expected);
            await expect(page.locator('.catalog-list a').filter({hasText:chosen.title}).first()).toBeVisible();
        }
        await search.fill('zz_nonexistent_reference_query_79b2');
        await expect(page.locator('main h2')).toHaveText('没有匹配条目');
        await page.locator('main').getByRole('button',{name:'清除筛选'}).click();
        await expect(page.locator('.catalog-list li')).toHaveCount(data.entries.length);
        await page.keyboard.press('Control+k');await expect(search).toBeFocused();
    });
    await check('模块及证据等级组合筛选',async()=>{
        const entry=data.entries[0];const module=entry.module||'未分组';const status=['observed','inferred','hypothesis','unknown'].includes(entry.status)?entry.status:'unknown';
        await page.locator('#module-filter').selectOption(module);await page.locator('#status-filter').selectOption(status);
        const expected=data.entries.filter(value=>(value.module||'未分组')===module&&(['observed','inferred','hypothesis','unknown'].includes(value.status)?value.status:'unknown')===status).length;
        await expect(page.locator('.catalog-list li')).toHaveCount(expected);
        await page.locator('.catalog-list a').first().click();
        await page.locator('.breadcrumb').getByRole('link',{name:'全部条目'}).click();await expect(page.locator('.catalog-list li')).toHaveCount(data.entries.length);
    });
    await check('内部关联/页内目录可导航及本地资料路径存在',async()=>{
        const selected=data.entries.find(entry=>entry.relations?.some(relation=>data.entries.some(value=>value.id===relation.target)));
        if(selected){await navigate(selected);const link=page.locator('.relations a').first();const id=await link.evaluate(link=>new URLSearchParams(link.hash.slice(1)).get('entry'));await link.click();await expect(page.locator('main h1')).toHaveText(data.entries.find(entry=>entry.id===id).title);}
        const entry=longestCodeEntry;assert.ok(entry,'a code entry is required');await navigate(entry);
        const toc=page.locator('#toc a').last();const section=await toc.evaluate(link=>new URLSearchParams(link.hash.slice(1)).get('section'));await toc.click();await expect(page).toHaveURL(new RegExp('section='+section));
        assert.ok(await page.locator('#section-'+section).evaluate(element=>element.getBoundingClientRect().top>=0));
        for(const entry of data.entries)for(const source of entry.sources||[]){const url=new URL(source.url,pathToFileURL(documentPath));assert.ok(['http:','https:','file:'].includes(url.protocol));if(url.protocol==='file:')await fs.access(fileURLToPath(url));}
        await navigate(entry);await shot('1440x1000-entry-code');
    });
    await check('复制处理器保持原文且不写系统剪贴板',async()=>{
        const entry=data.entries.find(entry=>entry.code?.length);await navigate(entry);
        await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>{window.__copiedReferenceText=text;}}}));
        await page.locator('.copy-button').first().click();await expect(page.locator('#copy-status')).toHaveText('代码已复制');
        assert.equal(await page.evaluate(()=>window.__copiedReferenceText),entry.code[0].content);
    });
    await check('900px正文和390px目录/代码窄屏布局',async()=>{
        const entry=longestCodeEntry;await page.setViewportSize({width:900,height:700});await navigate(entry);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await shot('900x700-entry');
        await page.setViewportSize({width:390,height:844});await page.goto(pathToFileURL(documentPath).href);
        await expect(page.locator('#sidebar')).toBeHidden();await page.locator('#nav-toggle').click();await expect(page.locator('#sidebar')).toBeVisible();await expect(page.locator('#nav-toggle')).toHaveAttribute('aria-expanded','true');await shot('390x844-navigation');
        await page.locator('#entry-navigation a').filter({hasText:entry.title}).first().click();await expect(page.locator('#sidebar')).toBeHidden();await expect(page.locator('main h1')).toHaveText(entry.title);await expect(page.locator('#nav-toggle')).toHaveAttribute('aria-expanded','false');
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await page.locator('.code-block').first().scrollIntoViewIfNeeded();await shot('390x844-code');
        const scrollChecks=await page.locator('.code-block pre').evaluateAll(blocks=>blocks.map(block=>{const overflow=block.scrollHeight>block.clientHeight+1;block.scrollTop=block.scrollHeight;const reachedEnd=block.scrollTop+block.clientHeight>=block.scrollHeight-1;block.scrollTop=0;return {overflow,reachedEnd,height:block.clientHeight};}));
        scrollChecks.forEach(check=>{assert.ok(check.height<=540);if(check.overflow)assert.equal(check.reachedEnd,true);});
        await page.locator('#nav-toggle').click();await page.keyboard.press('Escape');await expect(page.locator('#sidebar')).toBeHidden();
    });
    await check('特殊代码文本不创建节点或执行脚本',async()=>{
        const content='<img src=x onerror="window.__entryCodeExecuted=true"><script>window.__entryCodeExecuted=true</script>\n</script> & < > " quotes';
        const fixture={schema:1,generatedAt:'synthetic UI safety fixture',manifest:[],unresolvedRelations:[],entries:[{id:'synthetic-render-safety',title:'Synthetic rendering fixture',status:'unknown',code:[{label:'Synthetic text only',sourceKind:'example',content}]}]};
        const encoded=JSON.stringify(fixture).replace(/[<>&\u2028\u2029]/g,value=>'\\u'+value.charCodeAt(0).toString(16).padStart(4,'0'));
        const fixturePath=path.join(output,'synthetic-render-safety.html');await fs.writeFile(fixturePath,html.replace(embedded,(_whole,open,_body,close)=>open+encoded+close));
        await page.goto(pathToFileURL(fixturePath).href+'#entry=synthetic-render-safety');await expect(page.locator('.code-block code')).toHaveText(content);assert.equal(await page.locator('.code-block img,.code-block script').count(),0);assert.equal(await page.evaluate(()=>window.__entryCodeExecuted),undefined);
    });
    await check('无外部资源请求及未处理浏览器错误',async()=>{assert.deepEqual(network,[]);assert.deepEqual(errors,[]);});
} catch(error){results.push({name:'测试环境启动或调度',passed:false,error:String(error.stack||error)});console.error(error.message);}
finally{
    await context?.close();await browser?.close();
    const report={scope:'Offline file:// reference only. Actual research entries rendered; clipboard writer replaced for verification. Synthetic safety fixture is not research evidence.',generated_at:new Date().toISOString(),entries:data.entries.length,files:data.manifest.map(item=>item.file),passed:results.filter(item=>item.passed).length,failed:results.filter(item=>!item.passed).length,results,screenshots,output};
    await fs.writeFile(path.join(output,'report.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({passed:report.passed,failed:report.failed,output}));if(report.failed)process.exitCode=1;
}
