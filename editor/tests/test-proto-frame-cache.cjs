/* The frame cache: a prototype frame's authoring copy is kept across reloads
   of the canvas and shown again without loading the live page, until a file
   the page loaded changes. Real workflow surface, no daemon. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const revision = text => crypto.createHash('sha256').update(text).digest('hex').slice(0, 16);
const pageHtml = (title) => `<!doctype html><html><head><link rel="stylesheet" href="shared.css"><style>
.panel{display:none}.panel.on{display:block}
@keyframes rise{from{opacity:0}to{opacity:1}}
#hero{animation:rise .15s linear}
</style></head><body>
<h1 id="hero">${title}</h1><p id="boot"></p>
<nav><button id="tab-a">List</button><button id="tab-b">New</button></nav>
<section id="panel-a" class="panel on"><ul id="rows"></ul></section>
<section id="panel-b" class="panel"><input id="name"></section>
<script>
document.getElementById('boot').textContent = String(Math.random());
const show = id => { for (const p of document.querySelectorAll('.panel')) p.classList.toggle('on', p.id === id); };
document.getElementById('tab-a').onclick = () => show('panel-a');
document.getElementById('tab-b').onclick = () => show('panel-b');
setTimeout(() => { document.getElementById('rows').innerHTML = '<li>Row 1</li><li>Row 2</li>'; }, 120);
</script></body></html>`;
const INDEX = 'source/demo/index.html', OTHER = 'source/demo/other.html', CSS = 'source/demo/shared.css';
const files = new Map([[INDEX, pageHtml('Orders')], [OTHER, pageHtml('Clients')], [CSS, 'body{font:16px Arial;margin:24px}']]);
const stamp = new Map([...files.keys()].map(k => [k, 1]));
const write = (file, text) => { files.set(file, text); stamp.set(file, stamp.get(file) + 1); };
const hits = { [INDEX]: 0, [OTHER]: 0 };
let stampsOn = true, stampCalls = 0;
const data = { meta: { project: 'Cache fixture', prototype: 'demo', sourceRoot: '../source/demo/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
const nodes = [
  { id: 'f-steps', kind: 'prototype', prototype: 'demo', x: 0, y: 0, w: 560, h: 350, lockedState: { pathname: '/' + INDEX, hash: '', steps: [{ t: 'click', sel: '#tab-b' }] } },
  { id: 'f-plain', kind: 'prototype', prototype: 'demo', x: 600, y: 0, w: 560, h: 350 },
  { id: 'f-other', kind: 'prototype', prototype: 'demo', x: 1200, y: 0, w: 560, h: 350, lockedState: { pathname: '/' + OTHER, hash: '' } },
];
const bootstrap = `
function CacheFixture() {
  const [data,setData]=useState({pan:{x:40,y:120},zoom:1,nodes:${JSON.stringify(nodes)},edges:[],wb:[]});
  const selected=useRef(null), deleted=useRef(new Set()), deletedWb=useRef(new Set());
  return html\`<\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]} onStartChatWithPrompt=\${() => {}} />\`;
}
createRoot(document.getElementById('root')).render(html\`<\${React.Fragment}><\${CacheFixture}/><\${DialogHost}/><//>\`);
`;
const app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8').replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', bootstrap);
const scripts = ['points.js', 'context-policy.js', 'edit-engine.js', 'proto-steps.js', 'proto-cache.js', 'edit-components.js', 'edit-controls.js'];
const readBody = req => new Promise(r => { let b = ''; req.on('data', c => b += c); req.on('end', () => r(b)); });
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://fixture');
  res.setHeader('cache-control', 'no-store');
  if (url.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (url.pathname === '/__fs_stamps') {
      if (!stampsOn) { res.statusCode = 404; return res.end('{}'); }
      stampCalls++;
      const out = {};
      for (const p of JSON.parse(await readBody(req)).paths) {
        let file = p.replace(/^\//, ''); if (file.endsWith('/')) file += 'index.html';
        out[p] = stamp.has(file) ? String(stamp.get(file)) : null;
      }
      return res.end(JSON.stringify({ ok: true, stamps: out }));
    }
    if (url.pathname === '/__edit_source') {
      const html = files.get(url.searchParams.get('path'));
      if (html == null) { res.statusCode = 404; return res.end('{"error":"Missing fixture source"}'); }
      return res.end(JSON.stringify({ html, version: revision(html) }));
    }
    if (url.pathname === '/__edit_components') return res.end('{"definitions":[],"version":"v1"}');
    if (url.pathname === '/__projects') return res.end('{"projects":[]}');
    return res.end('{}');
  }
  let file = url.pathname.slice(1);
  if (file.endsWith('/')) file += 'index.html';
  if (file.startsWith('source/') && !files.has(file)) { res.statusCode = 404; return res.end('missing'); }
  if (file === CSS) { res.setHeader('content-type', 'text/css'); return res.end(files.get(file)); }
  if (files.has(file)) { hits[file]++; const html = files.get(file); res.setHeader('content-type', 'text/html'); return res.end(html.replace('<head>', '<head><meta name="woven-source-revision" content="' + revision(html) + '">')); }
  if (url.pathname === '/editor/app.js') { res.setHeader('content-type', 'text/javascript'); return res.end(app); }
  if (url.pathname === '/editor/kinds/logic_nodes.js') { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, 'kinds', 'logic_nodes.js'))); }
  if (url.pathname === '/editor/tools/_shared/interaction.js') { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, 'tools', '_shared', 'interaction.js'))); }
  if (url.pathname === '/editor/styles.css') { res.setHeader('content-type', 'text/css'); return res.end(fs.readFileSync(path.join(root, 'styles.css'))); }
  if (scripts.some(s => url.pathname === '/editor/' + s)) { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, path.basename(url.pathname)))); }
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/editor/styles.css"></head><body><div id="root"></div><script>localStorage.setItem("th-workflow-wb-mode","0");window.EDITOR_DATA=' + JSON.stringify(data) + ';</script>'
    + ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js',
      '/editor/tools/_shared/interaction.js', ...scripts.map(s => '/editor/' + s), '/editor/kinds/logic_nodes.js', '/editor/app.js'].map(src => '<script src="' + src + '"></script>').join('') + '</body></html>');
});
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1900, height: 1000 } });
  const errors = []; page.on('pageerror', e => { errors.push(e.message); console.error(e.stack); });
  const ids = ['f-steps', 'f-plain', 'f-other'];
  const sel = id => 'iframe[data-prototype-id="' + id + '"]';
  const frame = id => page.frameLocator(sel(id));
  const rested = async () => { for (const id of ids) await frame(id).locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' }); };
  const kept = () => page.evaluate(() => new Promise(resolve => {
    const req = indexedDB.open('woven-frame-cache');
    req.onsuccess = () => { try { const c = req.result.transaction('meta').objectStore('meta').count(); c.onsuccess = () => resolve(c.result); } catch { resolve(0); } };
    req.onerror = () => resolve(0);
  }));
  const boot = id => frame(id).locator('#boot').textContent();
  const refresh = paths => page.evaluate(p => window.dispatchEvent(new CustomEvent('th:asset-refresh', { detail: { paths: p } })), paths);
  const tag = () => page.evaluate(() => { for (const f of document.querySelectorAll('iframe[data-prototype-id]')) f.__tag = true; });
  const tagged = id => page.locator(sel(id)).evaluate(f => !!f.__tag);
  const settle = ms => new Promise(r => setTimeout(r, ms));
  try {
    const address = 'http://127.0.0.1:' + server.address().port + '/editor/index.html?project=fixture&prototype=demo';
    // 1. First open: every frame is built from the live page, and kept.
    await page.goto(address);
    await rested();
    assert.deepEqual(hits, { [INDEX]: 2, [OTHER]: 1 }, 'each frame loads its live page once');
    for (let i = 0; i < 40 && await kept() < 3; i++) await settle(100);
    assert.equal(await kept(), 3, 'one kept copy per frame state');
    const first = { steps: await boot('f-steps'), plain: await boot('f-plain'), other: await boot('f-other') };

    // 2. Reload: the kept copies are shown, and no live page is loaded.
    const calls = stampCalls;
    await page.reload();
    await rested();
    await settle(400);
    assert.deepEqual(hits, { [INDEX]: 2, [OTHER]: 1 }, 'a reload loads no live page');
    assert.equal(stampCalls - calls, 1, 'the frames ask for their stamps in one request');
    assert.deepEqual({ steps: await boot('f-steps'), plain: await boot('f-plain'), other: await boot('f-other') }, first, 'the frames show the copies that were kept');
    assert.equal(await frame('f-steps').locator('#panel-b.on').count(), 1, 'the pinned steps are in the kept copy');
    assert.equal(await frame('f-plain').locator('#panel-a.on').count(), 1);
    assert.equal(await frame('f-plain').locator('#rows li').count(), 2, 'content drawn after load is in the kept copy');
    assert.equal(await frame('f-plain').locator('script').count(), 0, 'a kept copy runs no scripts');
    await page.waitForFunction(() => getComputedStyle(document.querySelector('iframe[data-prototype-id="f-plain"]').contentDocument.getElementById('hero')).opacity === '1',
      null, { timeout: 3000 }).catch(() => assert.fail('an ended entrance animation shows its end state in a kept copy'));
    // The kept copy is edited like a fresh one: a click picks the element.
    await page.locator('.workflow-node[data-node-id="f-plain"]').click({ position: { x: 280, y: 200 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="f-plain"]').getAttribute('data-selected') === 'true');
    await frame('f-plain').locator('#hero').click();
    await page.locator('.workflow-asset-action-bar-picked').waitFor();
    await page.keyboard.press('Escape');

    // 3. A file only one frame's page loaded changes: only that frame reloads.
    await tag();
    write(OTHER, pageHtml('Clients v2'));
    await refresh([OTHER]);
    await frame('f-other').locator('#hero', { hasText: 'Clients v2' }).waitFor();
    await rested();
    assert.equal(hits[INDEX], 2, 'frames of another page are left alone');
    assert.equal(hits[OTHER], 2);
    assert.equal(await tagged('f-steps') && await tagged('f-plain'), true, 'the other frames were not remounted');
    assert.equal(await tagged('f-other'), false);

    // 4. A file every page loads changes: every frame is built again.
    write(CSS, 'body{font:16px Arial;margin:30px}');
    await refresh([CSS]);
    await page.waitForFunction(() => [...document.querySelectorAll('iframe[data-prototype-id]')].every(f => !f.__tag));
    await rested();
    await settle(300);
    assert.deepEqual(hits, { [INDEX]: 4, [OTHER]: 3 });
    await settle(600);   // the new copies are kept

    // 5. A file changed while the editor was closed: on open, only the frames
    //    built from it load their live page.
    write(INDEX, pageHtml('Orders v2'));
    await page.reload();
    await rested();
    await settle(400);
    assert.deepEqual(hits, { [INDEX]: 6, [OTHER]: 3 }, 'only the changed page is loaded again');
    assert.equal(await frame('f-plain').locator('#hero').textContent(), 'Orders v2');
    assert.equal(await frame('f-steps').locator('#panel-b.on').count(), 1, 'the rebuilt frame replays its steps');
    assert.equal(await frame('f-other').locator('#hero').textContent(), 'Clients v2');
    await settle(600);

    // 6. Play on a kept copy loads the live page from the pin.
    await page.reload();
    await rested();
    await settle(300);
    assert.deepEqual(hits, { [INDEX]: 6, [OTHER]: 3 });
    await page.locator('.workflow-node[data-node-id="f-steps"]').click({ position: { x: 280, y: 200 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="f-steps"]').getAttribute('data-selected') === 'true');
    await page.locator('.workflow-node-top-actions[data-node-id="f-steps"] button[aria-label="Play"]').click();
    await page.waitForFunction(() => { const d = document.querySelector('iframe[data-prototype-id="f-steps"]').contentDocument; return d && !d.querySelector('meta[name="woven-authoring"]') && d.querySelector('script') && d.querySelector('#panel-b.on'); });
    assert.equal(hits[INDEX], 7, 'Play loads the live page');

    // 7. A daemon without the stamps endpoint: frames load live, as before.
    stampsOn = false;
    await page.reload();
    await rested();
    assert.deepEqual(hits, { [INDEX]: 9, [OTHER]: 4 }, 'with no stamps every frame is built from the live page');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - proto frame cache');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
