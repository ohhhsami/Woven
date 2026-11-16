/* A prototype frame on the canvas: edited at rest, played for a while, and a
   reached screen spun off as its own frame. Real workflow surface, no daemon. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const revision = html => crypto.createHash('sha256').update(html).digest('hex').slice(0, 16);
const from = 'source/demo/index.html';
// One page, several states no address can name: a second tab, a typed value
// the page's own code turns into a greeting, a list drawn after load, and an
// entrance animation that ends where it started (no fill).
const page1 = `<!doctype html><html><head><style>
body{font:16px Arial;margin:24px}
.panel{display:none;padding:12px;border:1px solid #999}.panel.on{display:block}
@keyframes rise{from{opacity:0}to{opacity:1}}
#hero{animation:rise .15s linear}
</style></head><body>
<h1 id="hero">Orders</h1>
<nav><button id="tab-a">List</button><button id="tab-b">New order</button></nav>
<section id="panel-a" class="panel on"><ul id="rows"></ul></section>
<section id="panel-b" class="panel"><input id="name" placeholder="Customer"><button id="save">Save</button><p id="out"></p></section>
<script>
const show = id => { for (const p of document.querySelectorAll('.panel')) p.classList.toggle('on', p.id === id); };
document.getElementById('tab-a').onclick = () => show('panel-a');
document.getElementById('tab-b').onclick = () => show('panel-b');
document.getElementById('save').onclick = () => { document.getElementById('out').textContent = 'Saved for ' + document.getElementById('name').value; };
setTimeout(() => { document.getElementById('rows').innerHTML = '<li>Order 1</li><li>Order 2</li>'; }, 120);
</script></body></html>`;
const files = new Map([[from, page1]]);
const data = { meta: { project: 'Frames fixture', prototype: 'demo', sourceRoot: '../source/demo/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
const bootstrap = `
function FramesFixture() {
  const [data,setData]=useState({pan:{x:40,y:120},zoom:1,nodes:[{id:'proto-one',kind:'prototype',prototype:'demo',x:0,y:0,w:720,h:450}],edges:[],wb:[]});
  const selected=useRef(null), deleted=useRef(new Set()), deletedWb=useRef(new Set());
  window.fixtureData=data;
  return html\`<\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]} />\`;
}
createRoot(document.getElementById('root')).render(html\`<\${React.Fragment}><\${FramesFixture}/><\${DialogHost}/><//>\`);
`;
const app = fs.readFileSync(path.join(root, 'app.js'), 'utf8').replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', bootstrap);
const scripts = ['context-policy.js', 'edit-engine.js', 'proto-steps.js', 'edit-components.js', 'edit-controls.js'];
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://fixture');
  res.setHeader('cache-control', 'no-store');
  if (url.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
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
  if (files.has(file)) { const html = files.get(file); res.setHeader('content-type', 'text/html'); return res.end(html.replace('<head>', '<head><meta name="woven-source-revision" content="' + revision(html) + '">')); }
  if (url.pathname === '/editor/app.js') { res.setHeader('content-type', 'text/javascript'); return res.end(app); }
  if (url.pathname === '/editor/kinds/logic_nodes.js') { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, 'kinds', 'logic_nodes.js'))); }
  if (url.pathname === '/editor/styles.css') { res.setHeader('content-type', 'text/css'); return res.end(fs.readFileSync(path.join(root, 'styles.css'))); }
  if (scripts.some(s => url.pathname === '/editor/' + s)) { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, path.basename(url.pathname)))); }
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/editor/styles.css"></head><body><div id="root"></div><script>localStorage.setItem("th-workflow-wb-mode","0");window.EDITOR_DATA=' + JSON.stringify(data) + ';</script>'
    + ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js',
      ...scripts.map(s => '/editor/' + s), '/editor/kinds/logic_nodes.js', '/editor/app.js'].map(src => '<script src="' + src + '"></script>').join('') + '</body></html>');
});
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1900, height: 1000 } });
  const errors = []; page.on('pageerror', e => { errors.push(e.message); console.error(e.stack); });
  const shot = process.env.WOVEN_QA_OUTPUT;
  try {
    await page.goto('http://127.0.0.1:' + server.address().port + '/editor/index.html?project=fixture&prototype=demo');
    const one = page.frameLocator('iframe[data-prototype-id="proto-one"]');
    const authoring = sel => page.locator(sel).evaluate(f => !!f.contentDocument.querySelector('meta[name="woven-authoring"]'));

    // 1. At rest the frame is the authoring copy, taken AFTER the page finished
    //    drawing: the late list is there and the ended animation is not held on
    //    its first (invisible) frame.
    await one.locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' });
    assert.equal(await one.locator('#rows li').count(), 2, 'the copy waits for content drawn after load');
    assert.equal(await one.locator('script').count(), 0, 'the authoring copy runs no scripts');
    await page.waitForFunction(() => getComputedStyle(document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument.getElementById('hero')).opacity === '1',
      null, { timeout: 3000 }).catch(() => assert.fail('an ended entrance animation shows its end state'));

    // 2. A click on the resting frame picks the element for editing.
    await page.locator('.workflow-node[data-node-id="proto-one"]').click({ position: { x: 360, y: 300 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-selected') === 'true');
    // The floating bars line up with the frame: the left bar starts at its left
    // edge, the right strip ends at its right edge, and picking an element
    // swaps the left bar in place (it does not drop onto the title bar).
    const box = sel => page.locator(sel).first().evaluate(n => { const r = n.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top }; });
    await page.locator('.workflow-node-top-actions').waitFor();
    await page.locator('.workflow-asset-action-bar').waitFor();
    const frameBox = await box('.workflow-node[data-node-id="proto-one"]');
    const stripBox = await box('.workflow-node-top-actions');
    const leftBox = await box('.workflow-asset-action-bar');
    assert.ok(Math.abs(stripBox.right - frameBox.right) <= 1, 'the right strip ends at the frame edge');
    assert.ok(Math.abs(leftBox.left - frameBox.left) <= 1, 'the left bar starts at the frame edge');
    await one.locator('#hero').click();
    await page.getByRole('tree', { name: 'Page layers' }).waitFor();
    await page.locator('.workflow-asset-action-bar-picked').waitFor();
    const pickedBox = await box('.workflow-asset-action-bar-picked');
    assert.ok(Math.abs(pickedBox.top - leftBox.top) <= 1, 'the left bar keeps its height when an element is picked: ' + pickedBox.top + ' vs ' + leftBox.top);
    assert.ok(Math.abs(pickedBox.left - leftBox.left) <= 2, 'the left bar keeps its left edge when an element is picked: ' + pickedBox.left + ' vs ' + leftBox.left);
    await page.keyboard.press('Escape');

    // 3. Play: the live page, from the pinned screen.
    await page.locator('.workflow-node[data-node-id="proto-one"]').click({ position: { x: 360, y: 300 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-selected') === 'true');
    // Play floats above the frame with the other strip buttons, not on its bar.
    await page.locator('.workflow-node-top-actions button[aria-label="Play"]').waitFor();
    assert.equal(await page.locator('.workflow-node-bar button[aria-label="Play"]').count(), 0);
    await page.getByRole('button', { name: 'Play', exact: true }).click();
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.readyState === 'complete' && d.location.protocol !== 'about:' && !d.querySelector('meta[name="woven-authoring"]');
    });
    assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing'), 'true');
    await page.waitForTimeout(250);
    await one.locator('#tab-b').click();
    await one.locator('#name').pressSequentially('Ada');
    await one.locator('#save').click();
    assert.equal(await one.locator('#out').textContent(), 'Saved for Ada', 'the playing frame runs the page');
    assert.equal(await authoring('iframe[data-prototype-id="proto-one"]'), false, 'a playing frame is never frozen');

    // 4. The reached screen becomes its own frame.
    for (const name of ['Pin this screen to the frame', 'New frame from this screen', 'Back', 'Forward', 'Prototype home'])
      assert.equal(await page.locator('.workflow-node-top-actions button[aria-label="' + name + '"]').count(), 1, name + ' floats while playing');
    assert.equal(await page.locator('.workflow-node-bar .workflow-node-action-nav').count(), 0, 'the bar holds no Play controls');
    await page.getByRole('button', { name: 'New frame from this screen' }).click();
    const nodes = await page.evaluate(() => window.fixtureData.nodes);
    assert.equal(nodes.length, 2, 'New frame adds a prototype node');
    const spun = nodes[1];
    assert.equal(spun.kind, 'prototype'); assert.equal(spun.prototype, 'demo');
    assert.deepEqual(spun.lockedState.steps.map(s => s.t), ['click', 'input', 'click'], 'the pin holds the steps that lead to the screen');
    assert.equal(spun.lockedState.steps[1].value, 'Ada');
    assert.ok(spun.x >= 720 + 60 && spun.y === 0, 'the new frame sits to the right');
    if (shot) await page.screenshot({ path: path.join(shot, 'proto-frames-playing.png') });

    // 5. Stop: back to the pinned screen, as the authoring copy.
    await page.getByRole('button', { name: 'Stop playing' }).click();
    await one.locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' });
    assert.equal(await one.locator('#panel-a').evaluate(n => getComputedStyle(n).display), 'block', 'Stop returns to the pinned screen');
    assert.equal(await one.locator('#out').textContent(), '', 'nothing done while playing is kept');
    assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing'), 'false');

    // 6. The new frame rests on the state it was made from: the page's own code
    //    rebuilt it, typed value and all.
    const two = page.frameLocator('iframe[data-prototype-id="' + spun.id + '"]');
    await two.locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' });
    assert.equal(await two.locator('#panel-b').evaluate(n => getComputedStyle(n).display), 'block');
    assert.equal(await two.locator('#out').textContent(), 'Saved for Ada');
    assert.equal(await two.locator('#name').getAttribute('value'), 'Ada', 'typed values are in the copy');
    assert.equal(await two.locator('#name').evaluate(n => n.value), 'Ada');

    // 7. Two states of one file are two edit sessions.
    const keys = await page.evaluate((id) => [...document.querySelectorAll('iframe[data-prototype-id]')].map(f => WovenEdit.state(f.contentDocument).key), spun.id);
    assert.equal(keys.length, 2); assert.notEqual(keys[0], keys[1], 'a frame in another state has its own session');
    if (shot) await page.screenshot({ path: path.join(shot, 'proto-frames-rest.png') });

    assert.deepEqual(errors, [], 'no page errors');
    console.log('proto frames: ok');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
