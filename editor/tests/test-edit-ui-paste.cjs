/* The actual inspector on a document-DS page: Add lists the DS's paste snippets,
   an inserted component carries data-ds-paste like an agent's <ds-paste>
   expansion, and the saved page passes the DS's own copy of ds_paste.py check,
   both as the editor saves it (replay ops) and with the markup baked in. */
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { execFileSync, spawnSync } = require('node:child_process');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'woven-ui-paste-'));
const ds = path.join(tmp, 'design-systems', 'woven');
const pagePath = path.join(tmp, 'source', 'demo', 'index.html');
let source = '<!doctype html><html><head><link rel="stylesheet" href="../../design-systems/woven/all.css"></head><body><main><p id="sample">Start here</p></main></body></html>';
const hash = (value=source) => crypto.createHash('sha256').update(value).digest('hex').slice(0,16);
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.js': 'text/javascript' };
const server = http.createServer(async (req,res)=>{
  const u = new URL(req.url,'http://fixture');
  if (u.pathname.startsWith('/__')) {
    res.setHeader('content-type','application/json');
    if (u.pathname === '/__edit_source') return res.end(JSON.stringify({html:source,version:hash()}));
    if (u.pathname === '/__edit_components') return res.end(JSON.stringify({definitions:[],version:'initial'}));
    if (u.pathname === '/__html_save') {
      let data=''; for await (const b of req) data+=b; const body=JSON.parse(data);
      if (body.expectedVersion!==hash()) {res.statusCode=409;return res.end(JSON.stringify({error:'Source changed'}));}
      source=body.html; fs.writeFileSync(pagePath, source); return res.end(JSON.stringify({ok:true,version:hash()}));
    }
    return res.end('{}');
  }
  if (u.pathname === '/source/demo/index.html') {res.setHeader('content-type','text/html');return res.end(source.replace('<head>','<head><meta name="woven-source-revision" content="'+hash()+'">'));}
  const file = path.join(tmp, decodeURIComponent(u.pathname));
  if (u.pathname.startsWith('/design-systems/')) {
    if (!file.startsWith(ds) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {res.statusCode=404;return res.end('missing');}
    res.setHeader('content-type', TYPES[path.extname(file)] || 'application/octet-stream'); return res.end(fs.readFileSync(file));
  }
  res.setHeader('content-type','text/html');res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
(async()=>{
  fs.cpSync(path.join(root, 'default-design-system'), ds, { recursive: true });
  fs.rmSync(path.join(ds, 'paste'), { recursive: true, force: true });
  execFileSync('python3', [path.join(root, 'tools/ds/ds_paste.py'), 'snippets', '--ds-dir', ds, '--no-chrome']);
  const snippets = JSON.parse(fs.readFileSync(path.join(ds, 'paste', 'snippets.json'), 'utf8'));
  const ref = id => id + '@' + snippets.families.flatMap(f => f.snippets).find(s => s.id === id).hash;
  fs.mkdirSync(path.dirname(pagePath), { recursive: true }); fs.writeFileSync(pagePath, source);
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const browser=await chromium.launch({headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1050}});const errors=[];
    page.on('pageerror',e=>{errors.push(e.message);console.error(e.message);});
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:'+server.address().port+'/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js','https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js','https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({url});
    await page.addStyleTag({content:fs.readFileSync(path.join(root,'styles.css'),'utf8')});
    for (const name of ['tools/_shared/node-controls.js','tools/_shared/interaction.js','edit-engine.js','edit-components.js','edit-controls.js','context-policy.js','kinds/logic_nodes.js']) await page.addScriptTag({path:path.join(root,name)});
    await page.evaluate(()=>{ window.EDITOR_DATA={meta:{project:'Fixture',prototype:'demo',dsRef:{id:'woven',version:'1'}},frames:[],entities:[],tokens:[],library:[],primitives:[]}; });
    let app=fs.readFileSync(path.join(root,'app.js'),'utf8');
    app=app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ZoomOverlay} filePath="source/demo/index.html" branch="demo" data=${{nodes:[],edges:[]}} setData=${()=>{}} onClose=${()=>{}}/><${DialogHost}/><//>`);');
    await page.addScriptTag({content:app});
    await page.waitForFunction(()=>document.querySelector('.zoom-overlay iframe')?.contentDocument?.querySelector('meta[name="woven-authoring"]'));
    const frame=page.frameLocator('.zoom-overlay iframe').first();
    await frame.locator('#sample').click();
    await page.getByRole('button',{name:'Add',exact:true}).click();
    await page.getByLabel('Component library').selectOption('ds');
    for (const name of ['Button / Primary', 'Navigation / Top menu']) {
      await page.getByLabel('Search components').fill(name);
      await page.locator('.woven-edit-component-list').getByRole('button', { name, exact: true }).first().click();
    }
    const placed = await frame.locator('[data-ds-paste]').evaluateAll(ns => ns.map(n => n.getAttribute('data-ds-paste')));
    assert.deepEqual(placed.sort(), [ref('c-button/primary'), ref('c-nav/top-menu')].sort());
    const logo = frame.locator('[data-ds-paste^="c-nav/top-menu@"] img').first();
    assert.equal(await logo.getAttribute('src'), '../../design-systems/woven/assets/logo.svg');
    await page.waitForFunction(()=>[...document.querySelector('.zoom-overlay iframe').contentDocument.querySelectorAll('[data-ds-paste] img')].every(i=>i.complete&&i.naturalWidth>0));
    const baked = await frame.locator('[data-ds-paste]').evaluateAll(ns => ns.map(n => n.outerHTML).join('\n'));
    await page.getByRole('tab',{name:'Layers',exact:true}).click();
    await page.getByRole('button',{name:'Save',exact:true}).click();
    await page.waitForFunction(()=>document.querySelector('.zoom-tool-save').dataset.dirty==='false');
    assert.ok(/<script data-th-patch="1">/.test(source), 'the inserts are saved as editor edits');
    for (const r of placed) assert.ok(source.includes('data-ds-paste=\\"' + r + '\\"'), r + ' is in the saved edits');
    const bakedPath = path.join(tmp, 'source', 'demo', 'baked.html');
    fs.writeFileSync(bakedPath, '<!doctype html><html><head><link rel="stylesheet" href="../../design-systems/woven/all.css"></head><body><main>' + baked + '</main></body></html>');
    const check = spawnSync('python3', ['-I', path.join(ds, 'paste', 'ds_paste.py'), 'check', pagePath, bakedPath], { encoding: 'utf8' });
    assert.equal(check.status, 0, check.stdout + check.stderr);
    assert.equal(check.stdout.trim(), '', 'ds_paste check reports nothing');
    assert.deepEqual(errors,[]);
    console.log('PASS: inspector Add offers the paste snippets, inserted DS components carry data-ds-paste with page-relative URLs, and the saved and baked page pass ds_paste check.');
  } finally {await browser.close();server.close();fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
