/* Moving an element on a canvas prototype frame: arrow keys after a pick made
   while another control held the keyboard, a drag on the page (selection,
   grip handle, Option-drag), a drop on a Layers row, a drag between Layers
   rows, the component hover colour, the selection action buttons and Switch
   component. Real workflow surface, no daemon. */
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
const page1 = `<!doctype html><html><head><link rel="stylesheet" href="/design-systems/sample/styles.css"><style>
body{font:16px Arial;margin:24px}
.row{display:flex;gap:8px;padding:8px;border:1px solid #ccc}
.btn{padding:8px 12px;border:1px solid #333;border-radius:6px;background:#fff}
.card{padding:12px;border:1px solid #999;margin-top:12px}
</style></head><body>
<h1 id="hero">Orders</h1>
<div class="row" id="row"><button class="btn" id="a">Alpha</button><button class="btn" id="b">Beta</button><button class="btn" id="c">Gamma</button></div>
<div class="card" id="card"><p id="p1">First</p><p id="p2">Second</p></div>
<div class="card" id="card2"><p id="p3">Third</p></div>
</body></html>`;
const files = new Map([[from, page1]]);
const data = { meta: { project: 'Frames fixture', prototype: 'demo', sourceRoot: '../source/demo/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
const bootstrap = `
function FramesFixture() {
  const [data,setData]=useState({pan:{x:320,y:120},zoom:1,nodes:[{id:'proto-one',kind:'prototype',prototype:'demo',x:0,y:0,w:720,h:450}],edges:[],wb:[]});
  const selected=useRef(null), deleted=useRef(new Set()), deletedWb=useRef(new Set());
  window.fixtureData=data; window.fixtureSetData=setData;
  return html\`<\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]} />\`;
}
createRoot(document.getElementById('root')).render(html\`<\${React.Fragment}><\${FramesFixture}/><\${DialogHost}/><//>\`);
`;
const app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8').replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', bootstrap);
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
  if (url.pathname === '/design-systems/sample/styles.css') { res.setHeader('content-type', 'text/css'); return res.end('.btn--primary{background:#246;color:#fff}'); }
  if (url.pathname === '/design-systems/sample/meta.json') { res.setHeader('content-type', 'application/json'); return res.end('{"id":"sample","version":"v1"}'); }
  if (url.pathname === '/design-systems/sample/gallery.html') { res.setHeader('content-type', 'text/html'); return res.end('<!doctype html><html><head><link rel="stylesheet" href="styles.css"></head><body></body></html>'); }
  if (url.pathname === '/design-systems/sample/paste/snippets.json') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ format: 1, families: [
    { id: 'c-button', title: 'Button', vocabulary: '.btn .btn--*', snippets: [{ id: 'c-button/default', name: 'Button / Default', hash: 'h1', html: '<button class="btn">Button</button>' }, { id: 'c-button/primary', name: 'Button / Primary', hash: 'h2', html: '<button class="btn btn--primary">Primary</button>' }] },
    { id: 'c-card', title: 'Card', vocabulary: '.card', snippets: [{ id: 'c-card/default', name: 'Card / Default', hash: 'h3', html: '<div class="card"><p>Card</p></div>' }] } ] })); }
  let file = url.pathname.slice(1);
  if (file.endsWith('/')) file += 'index.html';
  if (file.startsWith('source/') && !files.has(file)) { res.statusCode = 404; return res.end('missing'); }
  if (files.has(file)) { const html = files.get(file); res.setHeader('content-type', 'text/html'); return res.end(html.replace('<head>', '<head><meta name="woven-source-revision" content="' + revision(html) + '">')); }
  if (url.pathname === '/editor/app.js') { res.setHeader('content-type', 'text/javascript'); return res.end(app); }
  if (url.pathname === '/editor/kinds/logic_nodes.js') { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, 'kinds', 'logic_nodes.js'))); }
  if (url.pathname === '/editor/styles.css') { res.setHeader('content-type', 'text/css'); return res.end(fs.readFileSync(path.join(root, 'styles.css'))); }
  if (url.pathname.startsWith('/editor/tools/_shared/')) { res.setHeader('content-type', url.pathname.endsWith('.css') ? 'text/css' : 'text/javascript'); return res.end(fs.readFileSync(path.join(root, url.pathname.slice(8)))); }
  if (scripts.some(s => url.pathname === '/editor/' + s)) { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, path.basename(url.pathname)))); }
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/editor/styles.css"></head><body><div id="root"></div><script>localStorage.setItem("th-workflow-wb-mode","0");window.EDITOR_DATA=' + JSON.stringify(data) + ';</script>'
    + ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js',
      '/editor/tools/_shared/node-controls.js', '/editor/tools/_shared/interaction.js', ...scripts.map(s => '/editor/' + s), '/editor/kinds/logic_nodes.js', '/editor/app.js'].map(src => '<script src="' + src + '"></script>').join('') + '</body></html>');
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


    await one.locator('meta[name="woven-authoring"]').waitFor({ state: 'attached' });
    await page.locator('.workflow-node[data-node-id="proto-one"]').click({ position: { x: 360, y: 300 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-selected') === 'true');
    const order = id => one.locator('#' + id).evaluate(n => [...n.children].map(c => c.id).join(','));
    const center = async sel => { const b = await one.locator(sel).boundingBox(); return { x: b.x + b.width / 2, y: b.y + b.height / 2, b }; };
    const pending = () => page.evaluate(() => WovenEdit.state(document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument).pending.map(o => o.type === 'batch' ? o.ops.map(x => x.type).join('+') : o.type));
    await one.locator('#a').click();
    await page.getByRole('tree', { name: 'Page layers' }).waitFor();

    // 1. Selection actions are buttons on show, not a text disclosure.
    assert.deepEqual(await page.locator('.woven-selection-actions button').evaluateAll(bs => bs.map(b => b.getAttribute('aria-label'))),
      ['Copy', 'Cut', 'Paste', 'Duplicate', 'Switch component']);
    assert.equal(await page.locator('.woven-selection-actions').evaluate(n => n.closest('details') === null && n.getBoundingClientRect().height > 0), true);
    // A plain element written with the design system's classes is named as its component.
    await page.waitForFunction(() => document.querySelector('.woven-selection-kind')?.textContent === 'Button');

    // 2. A pick takes the keyboard from whatever held it, so arrows move the element.
    await page.evaluate(() => { const t = document.createElement('textarea'); t.style.cssText = 'position:fixed;left:0;bottom:0;z-index:9'; document.body.append(t); t.focus(); });
    await one.locator('#a').click();
    assert.equal(await page.evaluate(() => document.activeElement === document.body), true, 'the pick releases the focused field');
    await page.keyboard.press('ArrowRight');
    assert.equal(await order('row'), 'b,a,c', 'ArrowRight moves the picked element past its neighbour');

    // 3. Components outline in their own colour on hover; other elements stay blue.
    await one.locator('#b').hover();
    assert.equal(await one.locator('#b').evaluate(n => getComputedStyle(n).outlineColor), 'rgb(151, 71, 255)');
    await one.locator('#hero').hover();
    assert.equal(await one.locator('#hero').evaluate(n => getComputedStyle(n).outlineColor), 'rgb(59, 130, 246)');

    // 4. Drag the selection past a sibling: a line shows the drop, the save is a reorder.
    let from = await center('#a'), to = await center('#c');
    await page.mouse.move(from.x, from.y); await page.mouse.down();
    await page.mouse.move(from.x + 10, from.y, { steps: 2 });
    await page.mouse.move(to.b.x + to.b.width - 3, to.y, { steps: 6 });
    assert.equal(await one.locator('.th-drop-line').count(), 1, 'a line marks the drop');
    await page.mouse.up();
    assert.equal(await order('row'), 'b,c,a');
    assert.equal(await one.locator('.th-drop-line').count(), 0);
    assert.equal(await one.locator('.th-pick-selected').evaluate(n => n.id), 'a', 'the moved element stays selected');

    // 5. The grip handle drags into another parent: delete + insert, HTML id kept.
    await one.locator('.th-drag-handle').waitFor();
    const h = await one.locator('.th-drag-handle').boundingBox();
    to = await center('#p3');
    await page.mouse.move(h.x + h.width / 2, h.y + h.height / 2); await page.mouse.down();
    await page.mouse.move(to.x, to.b.y + to.b.height - 2, { steps: 8 });
    await page.mouse.up();
    assert.equal(await order('row'), 'b,c');
    assert.equal(await order('card2'), 'p3,a', 'the element lands in the other parent with its id');
    assert.equal((await pending()).at(-1), 'delete+insert');

    // 6. A drag that leaves the frame can end on a Layers row.
    const sel = await one.locator('.th-pick-selected').boundingBox();
    const rowCard = page.locator('.woven-layer-row[aria-label="card"]');
    const rb = await rowCard.boundingBox();
    await page.mouse.move(sel.x + sel.width / 2, sel.y + sel.height / 2); await page.mouse.down();
    await page.mouse.move(sel.x + sel.width / 2 - 20, sel.y + sel.height / 2, { steps: 3 });
    await page.mouse.move(rb.x + rb.width / 2, rb.y + rb.height / 2, { steps: 8 });
    assert.match(await rowCard.getAttribute('class'), /is-drop-inside/, 'the row under the pointer shows the drop');
    await page.mouse.up();
    assert.equal(await order('card'), 'p1,p2,a');
    assert.equal(await page.locator('.woven-layer-row[class*="is-drop-"]').count(), 0);

    // 7. A Layers row drags onto another row.
    const r1 = await page.locator('.woven-layer-row[aria-label="hero"]').boundingBox();
    const r2 = await page.locator('.woven-layer-row[aria-label="card2"]').boundingBox();
    await page.mouse.move(r1.x + 60, r1.y + 10); await page.mouse.down();
    await page.mouse.move(r1.x + 60, r1.y + 20, { steps: 2 });
    await page.mouse.move(r2.x + 60, r2.y + r2.height - 3, { steps: 6 });
    await page.mouse.up();
    assert.equal(await one.locator('body').evaluate(n => [...n.children].filter(c => c.id).map(c => c.id).join(',')), 'row,card,card2,hero');

    // 8. Option-drag moves an element that is not selected.
    await page.locator('.workflow-node[data-node-id="proto-one"]').click({ position: { x: 600, y: 400 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').getAttribute('data-selected') === 'true');
    from = await center('#c'); to = await center('#b');
    await page.keyboard.down('Alt');
    await page.mouse.move(from.x, from.y); await page.mouse.down();
    await page.mouse.move(to.b.x + 3, to.y, { steps: 6 });
    await page.mouse.up(); await page.keyboard.up('Alt');
    assert.equal(await order('row'), 'c,b');
    assert.equal(await one.locator('.th-pick-selected').evaluate(n => n.id), 'c');

    // 9. Switch component replaces a plain element with a library instance.
    await one.locator('#b').click();
    await page.locator('.woven-selection-actions button[aria-label="Switch component"]').click();
    assert.equal(await page.locator('.woven-edit-swap input[aria-label="Search components"]').inputValue(), 'Button', 'the list opens on the matched family');
    await page.locator('.woven-edit-swap button[aria-label="Button / Primary"]').click();
    await one.locator('#row .btn--primary[data-woven-component="sample:c-button/primary"]').waitFor();
    assert.equal(await one.locator('#b').count(), 0);
    assert.equal((await pending()).at(-1), 'replace');

    // Nothing of the editor's chrome reaches the saved markup.
    const saved = await page.evaluate(() => WovenEdit.serialize(document.querySelector('iframe[data-prototype-id="proto-one"]').contentDocument));
    assert.ok(!/th-drag-handle|th-drop-|th-pick-|data-th-pick-style/.test(saved), 'no editor chrome in the serialized page');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('canvas element move: ok');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
