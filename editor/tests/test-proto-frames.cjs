/* A prototype frame on the canvas: edited at rest, played for a while, Stop
   keeps the reached screen, a reached screen spun off as its own frame, and a
   frame detached onto its own copy whose edits go back to the original on
   Apply. Real workflow surface, no daemon. */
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
<h1 id="hero">Orders</h1><p id="boot"></p>
<label id="agree-label"><input type="checkbox" id="agree"> Agree</label>
<nav><button id="tab-a">List</button><button id="tab-b">New order</button></nav>
<section id="panel-a" class="panel on"><ul id="rows"></ul></section>
<section id="panel-b" class="panel"><input id="name" placeholder="Customer"><button id="save">Save</button><p id="out"></p></section>
<script>
document.getElementById('boot').textContent = String(Math.random());
const show = id => { for (const p of document.querySelectorAll('.panel')) p.classList.toggle('on', p.id === id); };
document.getElementById('tab-a').onclick = () => show('panel-a');
document.getElementById('tab-b').onclick = () => show('panel-b');
document.getElementById('save').onclick = () => { document.getElementById('out').textContent = 'Saved for ' + document.getElementById('name').value; };
setTimeout(() => { document.getElementById('rows').innerHTML = '<li>Order 1</li><li>Order 2</li>'; }, 120);
</script></body></html>`;
const widget = 'source/demo/widget.html';
const files = new Map([[from, page1], [widget, '<!doctype html><html><body><h2 id="w">Widget</h2></body></html>']]);
const data = { meta: { project: 'Frames fixture', prototype: 'demo', sourceRoot: '../source/demo/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
const bootstrap = `
function FramesFixture() {
  const [data,setData]=useState({pan:{x:40,y:120},zoom:1,nodes:[{id:'proto-one',kind:'prototype',prototype:'demo',x:0,y:0,w:720,h:450},{id:'asset-one',kind:'asset',assetKind:'html',path:'source/demo/widget.html',name:'Widget',x:0,y:470,w:320,h:200}],edges:[],wb:[]});
  const selected=useRef(null), deleted=useRef(new Set()), deletedWb=useRef(new Set());
  window.fixtureData=data; window.fixtureSetData=setData;
  return html\`<\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]} onStartChatWithPrompt=\${(p) => { (window.__prompts = window.__prompts || []).push(p); }} />\`;
}
createRoot(document.getElementById('root')).render(html\`<\${React.Fragment}><\${FramesFixture}/><\${DialogHost}/><//>\`);
`;
const app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8').replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', bootstrap);
const scripts = ['points.js', 'context-policy.js', 'edit-engine.js', 'proto-steps.js', 'proto-cache.js', 'edit-components.js', 'edit-controls.js'];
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
    // The frame cache is on for this whole flow: a stamp per file.
    if (url.pathname === '/__fs_stamps') {
      const body = JSON.parse(await new Promise(r => { let b = ''; req.on('data', c => b += c); req.on('end', () => r(b)); }));
      const out = {};
      for (const p of body.paths) { let f = p.replace(/^\//, ''); if (f.endsWith('/')) f += 'index.html'; out[p] = files.has(f) ? revision(files.get(f)) : null; }
      return res.end(JSON.stringify({ ok: true, stamps: out }));
    }
    if (url.pathname === '/__edit_components') return res.end('{"definitions":[],"version":"v1"}');
    // The two writes a detached frame makes: the copy, and saves / Apply.
    if (url.pathname === '/__component_export' || url.pathname === '/__html_save') {
      const body = JSON.parse(await new Promise(r => { let b = ''; req.on('data', c => b += c); req.on('end', () => r(b)); }));
      const cur = files.get(body.path);
      if (body.expectedVersion && cur != null && revision(cur) !== body.expectedVersion) { res.statusCode = 409; return res.end('{"error":"conflict"}'); }
      files.set(body.path, body.html);
      return res.end(JSON.stringify({ ok: true, version: revision(body.html) }));
    }
    if (url.pathname === '/__fs_delete') {
      const body = JSON.parse(await new Promise(r => { let b = ''; req.on('data', c => b += c); req.on('end', () => r(b)); }));
      const at = body.root + '/' + body.name;
      if (!files.has(at)) { res.statusCode = 404; return res.end('{"error":"no such entry"}'); }
      files.delete(at);
      return res.end('{"ok":true}');
    }
    if (url.pathname === '/__projects') return res.end('{"projects":[]}');
    return res.end('{}');
  }
  let file = url.pathname.slice(1);
  if (file.endsWith('/')) file += 'index.html';
  if (file.startsWith('source/') && !files.has(file)) { res.statusCode = 404; return res.end('missing'); }
  if (files.has(file)) { const html = files.get(file); res.setHeader('content-type', 'text/html'); return res.end(html.replace('<head>', '<head><meta name="woven-source-revision" content="' + revision(html) + '">')); }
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
    // edge, the right strip (Play, Detach, code, share) ends at its right edge,
    // and both clear the title bar, which holds the views and zoom. Picking an
    // element swaps the left bar in place (it does not drop onto the title bar).
    const box = sel => page.locator(sel).first().evaluate(n => { const r = n.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom }; });
    const strip = '.workflow-node-top-actions[data-node-id="proto-one"]';
    await page.locator(strip).waitFor();
    await page.locator('.workflow-asset-action-bar').waitFor();
    for (const name of ['Play', 'Detach this frame', 'Show prototype source code', 'Share prototype'])
      assert.equal(await page.locator(strip + ' button[aria-label="' + name + '"]').count(), 1, name + ' floats in the strip');
    for (const name of ['Open architecture view', 'Zoom'])
      assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"] .workflow-node-bar button[aria-label="' + name + '"]').count(), 1, name + ' is on the title bar');
    for (const name of ['Play', 'Show prototype source code', 'Share prototype'])
      assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"] .workflow-node-bar button[aria-label="' + name + '"]').count(), 0, name + ' is not on the title bar');
    const frameBox = await box('.workflow-node[data-node-id="proto-one"]');
    const barBox = await box('.workflow-node[data-node-id="proto-one"] .workflow-node-bar');
    const stripBox = await box(strip);
    const leftBox = await box('.workflow-asset-action-bar');
    assert.ok(Math.abs(stripBox.right - frameBox.right) <= 1, 'the right strip ends at the frame edge');
    assert.ok(Math.abs(leftBox.left - frameBox.left) <= 1, 'the left bar starts at the frame edge');
    assert.ok(stripBox.bottom <= barBox.top && leftBox.bottom <= barBox.top, 'the floating bars clear the title bar');
    // Screen flows sits in the architecture views menu.
    await page.locator('.workflow-node[data-node-id="proto-one"] button[aria-label="Open architecture view"]').click();
    assert.deepEqual(await page.locator('.workflow-node-top-menu .workflow-node-top-menu-label').allTextContents(),
      ['User flow', 'Information architecture', 'Timeline', 'Screen flows']);
    await page.locator('.workflow-node[data-node-id="proto-one"] button[aria-label="Open architecture view"]').click();
    await page.locator('.workflow-node-top-menu').waitFor({ state: 'detached' });
    await one.locator('#hero').click();
    await page.getByRole('tree', { name: 'Page layers' }).waitFor();
    await page.locator('.workflow-asset-action-bar-picked').waitFor();
    const pickedBox = await box('.workflow-asset-action-bar-picked');
    assert.ok(Math.abs(pickedBox.top - leftBox.top) <= 1, 'the left bar keeps its height when an element is picked: ' + pickedBox.top + ' vs ' + leftBox.top);
    assert.ok(Math.abs(pickedBox.left - leftBox.left) <= 2, 'the left bar keeps its left edge when an element is picked: ' + pickedBox.left + ' vs ' + leftBox.left);
    await page.keyboard.press('Escape');

    // The swap veil: each time the first frame changes its document, a still
    // picture of the old screen must cover it first and fade out after.
    await page.evaluate(() => {
      const log = window.__veilLog = [];
      const mine = n => n.parentNode && n.parentNode.querySelector('iframe[data-prototype-id="proto-one"]');
      new MutationObserver(list => {
        for (const m of list) {
          const n = m.target;
          if (m.type === 'attributes' && n.classList.contains('workflow-node-iframe-ghost') && mine(n) && n.hasAttribute(m.attributeName)) log.push(m.attributeName === 'data-shown' ? 'shown' : 'leaving');
          else if (m.type === 'attributes' && m.attributeName === 'srcdoc' && n.getAttribute('data-prototype-id') === 'proto-one') log.push('swap');
          else if (m.type === 'childList') for (const a of m.addedNodes) if (a.nodeType === 1 && a.getAttribute('data-prototype-id') === 'proto-one') log.push('remount');
        }
      }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-shown', 'data-leaving', 'srcdoc'] });
    });
    const veiled = async (what, change) => {
      await page.waitForFunction(() => window.__veilLog.includes('leaving') && !document.querySelector('.workflow-node-iframe-ghost'), null, { timeout: 8000 })
        .catch(() => assert.fail(what + ': the veil came up and went away'));
      const log = await page.evaluate(() => window.__veilLog.splice(0));
      assert.ok(log.indexOf('shown') >= 0 && log.indexOf('shown') < log.indexOf(change), what + ': the old screen covers the frame before it changes (' + log.join(' ') + ')');
      assert.ok(log.lastIndexOf('leaving') > log.lastIndexOf(change), what + ': the veil lifts after the last change (' + log.join(' ') + ')');
    };

    // 3. Play: the live page, from the pinned screen.
    await page.locator('.workflow-node[data-node-id="proto-one"]').click({ position: { x: 360, y: 300 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-selected') === 'true');
    await page.locator('.workflow-node-top-actions[data-node-id="proto-one"] button[aria-label="Play"]').click();
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.readyState === 'complete' && d.location.protocol !== 'about:' && !d.querySelector('meta[name="woven-authoring"]');
    });
    assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing'), 'true');
    await veiled('Play', 'swap');
    await page.waitForTimeout(250);
    await one.locator('#tab-b').click();
    await one.locator('#name').pressSequentially('Ada');
    await one.locator('#save').click();
    assert.equal(await one.locator('#out').textContent(), 'Saved for Ada', 'the playing frame runs the page');
    assert.equal(await authoring('iframe[data-prototype-id="proto-one"]'), false, 'a playing frame is never frozen');

    // 4. The reached screen becomes its own frame.
    for (const name of ['Edit this screen', 'New frame from this screen', 'Back', 'Forward', 'Prototype home'])
      assert.equal(await page.locator('.workflow-node-top-actions[data-node-id="proto-one"] button[aria-label="' + name + '"]').count(), 1, name + ' floats while playing');
    assert.equal(await page.locator('button[aria-label="Detach this frame"]').count(), 0, 'no Detach while playing');
    await page.getByRole('button', { name: 'New frame from this screen' }).click();
    const nodes = (await page.evaluate(() => window.fixtureData.nodes)).filter(n => n.kind === 'prototype');
    assert.equal(nodes.length, 2, 'New frame adds a prototype node');
    const spun = nodes[1];
    assert.equal(spun.kind, 'prototype'); assert.equal(spun.prototype, 'demo');
    assert.deepEqual(spun.lockedState.steps.map(s => s.t), ['click', 'input', 'click'], 'the pin holds the steps that lead to the screen');
    assert.equal(spun.lockedState.steps[1].value, 'Ada');
    assert.ok(spun.x >= 720 + 60 && spun.y === 0, 'the new frame sits to the right');
    if (shot) { await page.waitForTimeout(400); await page.screenshot({ path: path.join(shot, 'proto-frames-playing.png') }); }

    // 5. Stop keeps the reached screen: it becomes the frame's pin and comes
    //    back as the authoring copy, ready to edit.
    const bootBefore = await one.locator('#boot').textContent();
    await page.getByRole('button', { name: 'Edit this screen' }).click();
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]') && d.getElementById('out').textContent === 'Saved for Ada';
    }, null, { timeout: 8000 }).catch(() => assert.fail('Stop stays on the reached screen as the authoring copy'));
    assert.equal(await one.locator('#boot').textContent(), bootBefore, 'the running page is frozen where it stands, not reloaded and replayed');
    assert.equal(await one.locator('#panel-b').evaluate(n => getComputedStyle(n).display), 'block', 'the reached tab is still open');
    assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing'), 'false');
    const onePin = (await page.evaluate(() => window.fixtureData.nodes))[0].lockedState;
    assert.deepEqual(onePin.steps.map(s => s.t), ['click', 'input', 'click'], 'Stop pins the steps that lead to the reached screen');
    await veiled('Edit', 'swap');
    // A change to the page reloads the frame under the same veil.
    await page.evaluate(p => window.dispatchEvent(new CustomEvent('th:asset-refresh', { detail: { paths: [p] } })), from);
    await page.waitForFunction(() => window.__veilLog.includes('remount'));
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]') && d.getElementById('out').textContent === 'Saved for Ada';
    }, null, { timeout: 8000 }).catch(() => assert.fail('a refreshed frame comes back on its pinned screen'));
    await veiled('Refresh', 'remount');
    // A second change that comes while the first reload is still landing: the
    // veil stays up until the LAST reload has drawn.
    await page.evaluate(p => {
      const fire = () => window.dispatchEvent(new CustomEvent('th:asset-refresh', { detail: { paths: [p] } }));
      let again = true;
      const mo = new MutationObserver(list => {
        for (const m of list) if (again && m.attributeName === 'srcdoc' && m.target.getAttribute('data-prototype-id') === 'proto-one' && m.target.hasAttribute('srcdoc')) { again = false; mo.disconnect(); fire(); }
      });
      mo.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['srcdoc'] });
      fire();
    }, from);
    await page.waitForFunction(() => window.__veilLog.filter(x => x === 'remount').length >= 2 && window.__veilLog.includes('leaving') && !document.querySelector('.workflow-node-iframe-ghost'), null, { timeout: 12000 })
      .catch(() => assert.fail('two refreshes in a row both reload the frame'));
    const burst = await page.evaluate(() => window.__veilLog.splice(0));
    assert.ok(burst.indexOf('leaving') > burst.lastIndexOf('remount'), 'the veil stays up across both reloads (' + burst.join(' ') + ')');
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]') && d.getElementById('out').textContent === 'Saved for Ada';
    }, null, { timeout: 8000 });
    // An HTML asset node reloads under the same veil when its file changes.
    await page.frameLocator('iframe[data-asset-id="asset-one"]').locator('#w').waitFor();
    await page.evaluate(() => {
      const log = window.__assetVeil = [];
      new MutationObserver(list => {
        for (const m of list) {
          if (m.type === 'attributes' && m.target.classList.contains('workflow-node-iframe-ghost') && m.target.hasAttribute(m.attributeName)) log.push(m.attributeName === 'data-shown' ? 'shown' : 'leaving');
          else if (m.type === 'childList') for (const a of m.addedNodes) if (a.nodeType === 1 && a.getAttribute('data-asset-id') === 'asset-one') log.push('remount');
        }
      }).observe(document.querySelector('.workflow-node[data-node-id="asset-one"]'), { subtree: true, childList: true, attributes: true, attributeFilter: ['data-shown', 'data-leaving'] });
    });
    const fit = await page.evaluate(() => new Promise(resolve => {
      const node = document.querySelector('.workflow-node[data-node-id="asset-one"]');
      const seen = new MutationObserver(() => {
        const g = node.querySelector('.workflow-node-iframe-ghost[data-shown="true"]');
        if (!g) return;
        seen.disconnect();
        const a = g.getBoundingClientRect(), b = node.querySelector('iframe[data-asset-id]').getBoundingClientRect();
        resolve(Math.max(Math.abs(a.left - b.left), Math.abs(a.top - b.top), Math.abs(a.width - b.width), Math.abs(a.height - b.height)));
      });
      seen.observe(node, { subtree: true, attributes: true, attributeFilter: ['data-shown'] });
      window.dispatchEvent(new CustomEvent('th:asset-refresh', { detail: { paths: ['source/demo/widget.html'] } }));
    }));
    assert.ok(fit < 1.5, 'the veil sits exactly on the asset frame (off by ' + fit + 'px)');
    await page.waitForFunction(() => window.__assetVeil.includes('leaving') && !document.querySelector('.workflow-node[data-node-id="asset-one"] .workflow-node-iframe-ghost'), null, { timeout: 8000 })
      .catch(() => assert.fail('asset refresh: the veil came up and went away'));
    const assetLog = await page.evaluate(() => window.__assetVeil);
    assert.deepEqual(assetLog, ['shown', 'remount', 'leaving'], 'asset refresh: old screen, reload, fade');

    // 6. The new frame rests on the state it was made from: the page's own code
    //    rebuilt it, typed value and all.
    const two = page.frameLocator('iframe[data-prototype-id="' + spun.id + '"]');
    await two.locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' });
    assert.equal(await two.locator('#panel-b').evaluate(n => getComputedStyle(n).display), 'block');
    assert.equal(await two.locator('#out').textContent(), 'Saved for Ada');
    assert.equal(await two.locator('#name').getAttribute('value'), 'Ada', 'typed values are in the copy');
    assert.equal(await two.locator('#name').evaluate(n => n.value), 'Ada');

    // 7. Frames in one state of a file share an edit session; another state of
    //    it (frame one played back to the list, then stopped) has its own.
    const keys = () => page.evaluate(() => [...document.querySelectorAll('iframe[data-prototype-id]')].map(f => (WovenEdit.state(f.contentDocument) || {}).key));
    const same = await keys();
    assert.equal(same.length, 2); assert.equal(same[0], same[1], 'frames in the same state share a session');
    await page.locator('.workflow-node-top-actions[data-node-id="proto-one"] button[aria-label="Play"]').click();
    await page.waitForFunction(() => { const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument; return d && d.readyState === 'complete' && d.location.protocol !== 'about:' && !d.querySelector('meta[name="woven-authoring"]'); });
    await page.waitForFunction(() => document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument.getElementById('out').textContent === 'Saved for Ada', null, { timeout: 8000 });
    await page.waitForTimeout(250);
    await one.locator('#tab-a').click();

    // A real press on the label text (a locator click is sent to the control).
    const agreeBox = await one.locator('#agree-label').boundingBox();
    await page.mouse.click(agreeBox.x + agreeBox.width - 12, agreeBox.y + agreeBox.height / 2);
    await page.getByRole('button', { name: 'Edit this screen' }).click();
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]') && getComputedStyle(d.getElementById('panel-a')).display === 'block';
    }, null, { timeout: 8000 }).catch(() => assert.fail('a second Stop keeps the list tab'));
    const agreePin = (await page.evaluate(() => window.fixtureData.nodes))[0].lockedState;
    assert.equal(agreePin.steps.filter(s => /agree/.test(s.sel)).length, 1, 'a press on a label is one step, not label plus control');
    assert.equal(await one.locator('#agree').evaluate(n => n.checked), true, 'the ticked box is ticked in the copy');
    await page.waitForFunction(() => [...document.querySelectorAll('iframe[data-prototype-id]')].every(f => WovenEdit.state(f.contentDocument)));
    const apart = await keys();
    assert.notEqual(apart[0], apart[1], 'a frame in another state has its own session');
    if (shot) await page.screenshot({ path: path.join(shot, 'proto-frames-rest.png') });

    // 7b. Shortcuts on the selected frame. Shift+click presses the element for
    //     real and comes back to Edit on the result; Shift+Backspace goes back
    //     to the screen before; the backtick key switches Play and Edit.
    const oneNode = page.locator('.workflow-node[data-node-id="proto-one"]');
    if (await oneNode.getAttribute('data-selected') !== 'true') await oneNode.click({ position: { x: 360, y: 300 } });
    const restOn = (panel, why) => page.waitForFunction((id) => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]') && getComputedStyle(d.getElementById(id)).display === 'block';
    }, panel, { timeout: 9000 }).catch(() => assert.fail(why));
    const pinOne = async () => (await page.evaluate(() => window.fixtureData.nodes))[0].lockedState;
    const before = await pinOne();
    const nodeCount = (await page.evaluate(() => window.fixtureData.nodes)).length;
    await page.evaluate(() => {
      window.__played = false;
      new MutationObserver(() => { if (document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing') === 'true') window.__played = true; })
        .observe(document.querySelector('.workflow-node[data-node-id="proto-one"]'), { attributes: true, attributeFilter: ['data-playing'] });
    });
    const tabB = await one.locator('#tab-b').boundingBox();
    await page.keyboard.down('Shift');
    await page.mouse.click(tabB.x + tabB.width / 2, tabB.y + tabB.height / 2);
    await page.keyboard.up('Shift');
    await restOn('panel-b', 'Shift+click presses the tab for real and rests on the result');
    const pressed = await pinOne();
    assert.equal(pressed.steps.length, before.steps.length + 1, 'the press is one more step in the pin');
    assert.equal(pressed.steps[pressed.steps.length - 1].sel, '#tab-b');
    assert.equal(await one.locator('.th-pick-selected').count(), 0, 'Shift+click picks nothing');
    assert.equal(await page.evaluate(() => window.__played), false, 'the strip never flips to Play for a press');
    assert.equal(await one.locator('#agree').evaluate(n => n.checked), true, 'the rest of the screen is as it was');
    await page.keyboard.press('Shift+Backspace');
    await restOn('panel-a', 'Shift+Backspace goes back to the screen before');
    assert.deepEqual(await pinOne(), before, 'the pin is the earlier one again');
    assert.equal((await page.evaluate(() => window.fixtureData.nodes)).length, nodeCount, 'Shift+Backspace deletes nothing');
    await page.waitForFunction(() => !document.querySelector('.workflow-node-iframe-ghost'));
    await page.keyboard.press('`');
    await page.waitForFunction(() => {
      const d = document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument;
      return document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing') === 'true'
        && d && d.readyState === 'complete' && d.location.protocol !== 'about:' && d.getElementById('agree').checked;
    }, null, { timeout: 8000 }).catch(() => assert.fail('the backtick key starts Play'));
    await page.waitForTimeout(300);
    // The page has the focus now, and not in a field (typing is left alone).
    await page.evaluate(() => { const w = document.querySelector('iframe[data-prototype-id="proto-one"]').contentWindow; w.focus(); const a = w.document.activeElement; if (a && a.blur) a.blur(); });
    await page.keyboard.press('`');
    await restOn('panel-a', 'the backtick key pressed inside the playing page goes back to Edit');
    assert.equal(await oneNode.getAttribute('data-playing'), 'false');
    assert.deepEqual(await pinOne(), before, 'a Play that went nowhere keeps the pin');

    // 8. Detach: the second frame gets its own copy of the page. Its edits save
    //    into the copy, the original stays as it was until Apply.
    const twoNode = page.locator('.workflow-node[data-node-id="' + spun.id + '"]');
    await twoNode.click({ position: { x: 200, y: 300 } });
    await page.waitForFunction((id) => document.querySelector('.workflow-node[data-node-id="' + id + '"]').getAttribute('data-selected') === 'true', spun.id);
    await page.locator('.workflow-node-top-actions[data-node-id="' + spun.id + '"] button[aria-label="Detach this frame"]').click();
    const copyPath = 'source/demo/.detached-' + spun.id + '-index.html';
    await page.waitForFunction((p) => {
      const f = [...document.querySelectorAll('iframe[data-prototype-id]')][1];
      const d = f && f.contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]')?.content === p;
    }, copyPath, { timeout: 8000 }).catch(() => assert.fail('the detached frame shows its copy as the authoring copy'));
    assert.equal(files.get(copyPath), page1, 'the copy starts as the page bytes');
    assert.equal(await twoNode.getAttribute('data-proto-detached'), 'true');
    assert.equal(await two.locator('#out').textContent(), 'Saved for Ada', 'the copy shows the pinned state (steps replay on it)');
    const saved = await page.evaluate(async (id) => {
      const f = document.querySelector('iframe[data-prototype-id="' + id + '"]');
      const doc = f.contentDocument, at = WovenEdit.sourcePath(f);
      doc.getElementById('hero').textContent = 'Orders v2';
      const op = { type: 'text', selector: '#hero', text: 'Orders v2' };
      WovenEdit.stage(doc, op);
      await WovenEdit.save(doc, at, apiUrl, [op], _injectInspectorPatch, null);
      return at;
    }, spun.id);
    assert.equal(saved, copyPath, 'an edit on a detached frame saves into its copy');
    assert.ok(files.get(copyPath).includes('Orders v2'));
    assert.equal(files.get(from), page1, 'the original is untouched');

    // 9. Apply lists the copy's edits and carries the chosen ones back.
    await page.locator('.workflow-node-top-actions[data-node-id="' + spun.id + '"] button[aria-label="Apply to the original"]').click();
    await page.locator('.workflow-detach-apply .workflow-modal-row').first().waitFor();
    assert.equal(await page.locator('.workflow-detach-apply .workflow-modal-row').count(), 1);
    assert.match(await page.locator('.workflow-detach-apply .workflow-modal-name').first().textContent(), /h1 "Orders v2"/);
    await page.getByRole('button', { name: 'Apply (1)' }).click();
    await page.locator('.workflow-detach-apply').waitFor({ state: 'detached' });
    assert.ok(files.get(from).includes('data-th-patch') && files.get(from).includes('Orders v2'), 'Apply writes the edit into the original');
    // This edit could not go into the markup (it carries no record of the
    // element it was made on), so Apply hands it to an agent at once. The
    // agent's run freezes no frame.
    await page.waitForFunction(() => (window.__prompts || []).length === 1);
    const brief = await page.evaluate(() => window.__prompts[0]);
    assert.ok(brief.includes('`' + from + '`') && brief.includes('"Orders v2"'), 'the agent gets the edit Apply could not write');
    assert.equal(await page.locator('.wf-page-write').count(), 0, 'an agent at work freezes nothing');
    assert.equal(await twoNode.getAttribute('data-proto-detached'), 'true', 'the frame stays detached after Apply');
    await page.locator('.workflow-node-top-actions[data-node-id="' + spun.id + '"] button[aria-label="Apply to the original"]').click();
    await page.locator('.workflow-detach-apply .workflow-modal-tag').first().waitFor();
    assert.equal(await page.locator('.workflow-detach-apply .workflow-modal-tag').first().textContent(), 'in original', 'an applied edit is marked');
    if (shot) { await page.waitForTimeout(300); await page.screenshot({ path: path.join(shot, 'proto-frames-apply.png') }); }
    await page.getByRole('button', { name: 'Cancel' }).click();

    // 9b. Apply is a worded button. While the editor itself writes a page (a
    //     save, an Apply), each frame of that page is frozen: a cover with a
    //     status line, and the buttons that change the page are off.
    const applyBtn = page.locator('.workflow-node-top-actions[data-node-id="' + spun.id + '"] button[aria-label="Apply to the original"]');
    assert.equal((await applyBtn.innerText()).trim(), 'Apply', 'Apply shows its name');
    const heldStrip = await page.locator('.workflow-node-top-actions[data-node-id="' + spun.id + '"]').boundingBox();
    const nodeBox = await twoNode.boundingBox();
    assert.ok(Math.abs(heldStrip.x + heldStrip.width - (nodeBox.x + nodeBox.width)) < 2, 'the strip still ends at the frame edge');
    const cover = twoNode.locator('.wf-page-write');
    assert.equal(await cover.count(), 0);
    await page.evaluate((p) => { window.__writeDone = wfPageWrite(p, 'Saving edits'); }, copyPath);
    await cover.waitFor();
    assert.equal(await twoNode.getAttribute('data-page-write'), 'true');
    assert.equal((await cover.innerText()).trim(), 'Saving edits');
    assert.equal(await applyBtn.isDisabled(), true, 'Apply is off while the page is written');
    assert.equal(await page.locator('.workflow-node[data-node-id="proto-one"] .wf-page-write').count(), 0, 'a frame of another page is not frozen');
    // The cover takes the pointer: a click on the page selects nothing.
    const cb = await cover.boundingBox();
    await page.mouse.click(cb.x + 60, cb.y + 60);
    assert.equal(await page.locator('iframe[data-prototype-id="' + spun.id + '"]').evaluate(f => f.contentDocument.querySelectorAll('.th-pick-selected').length), 0);
    if (shot) { await page.waitForTimeout(300); await page.screenshot({ path: path.join(shot, 'proto-frames-page-write.png') }); }
    await page.evaluate(() => window.__writeDone());
    await cover.waitFor({ state: 'detached' });
    assert.equal(await applyBtn.isDisabled(), false, 'the frame is free again when the write ends');

    // 9c. A save on the detached copy is the save of any page: the edit goes
    //     into the copy's markup. Apply still lists it, from the copy's record
    //     of what it wrote, and writes it into the original's markup.
    await page.evaluate(async (id) => {
      const f = document.querySelector('iframe[data-prototype-id="' + id + '"]');
      const doc = f.contentDocument;
      doc.getElementById('tab-a').style.padding = '9px';
      const op = { type: 'style', selector: '#tab-a', fp: { tag: 'button', text: 'List' }, styles: { padding: '9px' } };
      WovenEdit.stage(doc, op);
      const saving = _saveEditsChecked(f, doc, WovenEdit.sourcePath(f), [op], null);
      window.__frozeOnSave = !!wfPageWriteOf(WovenEdit.sourcePath(f));
      await saving;
      window.__freeAfterSave = !wfPageWriteOf(WovenEdit.sourcePath(f));
    }, spun.id);
    assert.deepEqual(await page.evaluate(() => [window.__frozeOnSave, window.__freeAfterSave]), [true, true], 'a real save freezes its page only while it runs');
    assert.ok(files.get(copyPath).includes('<button id="tab-a" style="padding: 9px;">'), 'the copy has the edit in its markup');
    assert.ok(files.get(copyPath).includes('data-th-written'), 'and a record of it for Apply');
    assert.ok(!files.get(from).includes('9px'));
    await applyBtn.click();
    await page.locator('.workflow-detach-apply .workflow-modal-row').nth(1).waitFor();
    assert.equal(await page.locator('.workflow-detach-apply .workflow-modal-row').count(), 2, 'Apply lists the written edit and the replayed one');
    assert.equal(await page.locator('.workflow-detach-apply .workflow-modal-row[data-applied="true"]').count(), 1, 'the edit applied before stays marked');
    assert.ok(!(await page.locator('.workflow-detach-apply').innerText()).includes("this list can't carry"), 'a written edit is not an unlisted change');
    await page.getByRole('button', { name: 'Apply (1)' }).click();
    await page.locator('.workflow-detach-apply').waitFor({ state: 'detached' });
    assert.ok(files.get(from).includes('<button id="tab-a" style="padding: 9px;">'), 'Apply writes it into the original markup');
    assert.ok(!files.get(from).includes('data-th-written'), 'the original keeps no record block');
    assert.ok(!/"selector":"#tab-a"/.test(files.get(from)), 'and no replay op for it');

    // 10. Re-attach goes back to the shared page.
    await page.locator('.workflow-node-top-actions[data-node-id="' + spun.id + '"] button[aria-label="Re-attach to the shared page"]').click();
    await page.getByRole('button', { name: 'Re-attach', exact: true }).click();
    await page.waitForFunction((p) => {
      const f = [...document.querySelectorAll('iframe[data-prototype-id]')][1];
      const d = f && f.contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]')?.content === p;
    }, from, { timeout: 8000 }).catch(() => assert.fail('Re-attach shows the original page again'));
    assert.equal(await twoNode.getAttribute('data-proto-detached'), 'false');
    assert.equal((await page.evaluate((id) => window.fixtureData.nodes.find(n => n.id === id), spun.id)).detached, null);
    // ...and deletes the copy, no trash left behind.
    for (let i = 0; i < 40 && files.has(copyPath); i++) await page.waitForTimeout(100);
    assert.equal(files.has(copyPath), false, 'Re-attach deletes the copy');

    // 11. An undo that brings the detached frame back writes the copy again,
    //     edits included, from what was kept when it was deleted.
    const detachedState = { path: copyPath, from, fromHash: 'x', baseHash: 'y' };
    await page.evaluate(([id, d]) => window.fixtureSetData(x => ({ ...x, nodes: x.nodes.map(n => n.id === id ? { ...n, detached: d } : n) })), [spun.id, detachedState]);
    for (let i = 0; i < 40 && !files.has(copyPath); i++) await page.waitForTimeout(100);
    assert.ok(files.has(copyPath) && files.get(copyPath).includes('Orders v2'), 'undo restores the deleted copy with its edits');
    await page.waitForFunction((p) => {
      const f = [...document.querySelectorAll('iframe[data-prototype-id]')][1];
      const d = f && f.contentDocument;
      return d && d.querySelector('meta[name="woven-authoring"]')?.content === p;
    }, copyPath, { timeout: 8000 }).catch(() => assert.fail('the restored frame shows its copy'));

    // 12. Removing a detached frame from the canvas deletes its copy too.
    await page.evaluate((id) => window.fixtureSetData(x => ({ ...x, nodes: x.nodes.filter(n => n.id !== id) })), spun.id);
    for (let i = 0; i < 40 && files.has(copyPath); i++) await page.waitForTimeout(100);
    assert.equal(files.has(copyPath), false, 'removing the frame deletes its copy');

    // 13. A frame whose copy is gone, with nothing to restore, goes back to the
    //     shared page.
    await page.evaluate((f) => window.fixtureSetData(x => ({ ...x, nodes: x.nodes.map(n => n.id === 'proto-one' ? { ...n, detached: { path: 'source/demo/.detached-gone-index.html', from: f } } : n) })), from);
    await page.waitForFunction(() => window.fixtureData.nodes.find(n => n.id === 'proto-one').detached === null, null, { timeout: 5000 })
      .catch(() => assert.fail('a frame with a missing copy re-attaches'));

    // 14. The point tool on a frame. At rest it points at an element of the
    //     edit copy and the copy's own hover outline is dropped; the floating
    //     Play / Edit buttons still work while the tool is on.
    const pf = 'iframe[data-prototype-id="proto-one"]';
    const pOne = page.frameLocator(pf);
    await pOne.locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' });
    const inFrame = (sel) => page.locator(pf).evaluate((f, sel) => {
      const e = f.contentDocument.querySelector(sel).getBoundingClientRect(), r = f.getBoundingClientRect(), k = r.width / f.clientWidth;
      return { x: r.left + (e.left + e.width / 2) * k, y: r.top + (e.top + e.height / 2) * k };
    }, sel);
    const pointed = () => page.evaluate(() => window.WovenPoints.list('draft').map(p => p.anchor && p.anchor.selector));
    let at = await inFrame('#hero');
    await page.mouse.click(at.x, at.y);   // selects the frame, so its page takes the pointer
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-selected') === 'true');
    at = await inFrame('#tab-a');
    await page.mouse.move(at.x, at.y);
    await pOne.locator('#tab-a.th-pick-hover').waitFor({ state: 'attached' });
    await page.evaluate(() => { window.WovenPoints.setActive('draft'); window.WovenPoints.arm({ threadKey: 'draft', oneShot: false }); });
    await pOne.locator('.th-pick-hover').waitFor({ state: 'detached' }).catch(() => assert.fail('arming drops the edit hover outline'));
    at = await inFrame('#tab-b');
    await page.mouse.click(at.x, at.y);
    await page.waitForFunction(() => window.WovenPoints.list('draft').length === 1);
    assert.deepEqual(await pointed(), ['#tab-b'], 'a click on the resting frame points at the element');
    assert.equal(await pOne.locator('.th-pick-selected').count(), 0, 'and does not pick it for editing');
    const press = async (name) => {
      const b = await page.locator('.workflow-node-top-actions[data-node-id="proto-one"] button[aria-label="' + name + '"]').boundingBox();
      await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
    };
    await press('Play');
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing') === 'true', null, { timeout: 3000 })
      .catch(() => assert.fail('Play works while the point tool is on'));
    await pOne.locator('#save').waitFor({ state: 'attached' });
    await page.waitForFunction((sel) => !document.querySelector(sel).contentDocument.querySelector('meta[name="woven-authoring"]'), pf);
    at = await inFrame('#tab-a');
    await page.mouse.click(at.x, at.y);
    await page.waitForFunction(() => window.WovenPoints.list('draft').length === 2);
    assert.equal(await page.evaluate(() => window.WovenPoints.mode().armed), true, 'the tool stays on through Play');
    await press('Edit this screen');
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-playing') === 'false', null, { timeout: 3000 })
      .catch(() => assert.fail('Edit works while the point tool is on'));
    assert.equal((await pointed()).length, 2, 'the bar buttons are not pointed at');
    await page.evaluate(() => window.WovenPoints.disarm());

    assert.deepEqual(errors, [], 'no page errors');
    console.log('proto frames: ok');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
