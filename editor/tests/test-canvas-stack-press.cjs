/* A press on the canvas goes to what is PAINTED on top under the pointer:
   a title bar that floats above its node's box and lies over another node
   moves its own node, and a whiteboard item under a node stays put while one
   over a node moves. Real workflow surface, no daemon. */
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
const page1 = '<!doctype html><html><head></head><body><h1>Orders</h1></body></html>';
const files = new Map([[from, page1]]);
const data = { meta: { project: 'Frames fixture', prototype: 'demo', sourceRoot: '../source/demo/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
const bootstrap = `
function FramesFixture() {
  const [data,setData]=useState({pan:{x:320,y:120},zoom:1,nodes:[{id:'under',kind:'prototype',prototype:'demo',x:0,y:0,w:400,h:300},{id:'over',kind:'prototype',prototype:'demo',x:40,y:310,w:400,h:260},{id:'solo',kind:'prototype',prototype:'demo',x:620,y:40,w:400,h:260,z:5}],edges:[],wb:[{...wbMakeItem('sticky',{x:640,y:-60}),id:'wb-low',z:0},{...wbMakeItem('sticky',{x:660,y:120}),id:'wb-high',z:9}]});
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
  try {
    await page.goto('http://127.0.0.1:' + server.address().port + '/editor/index.html?project=fixture&prototype=demo');
    await page.locator('.workflow-node[data-node-id="solo"]').waitFor();
    const pos = () => page.evaluate(() => Object.fromEntries([...window.fixtureData.nodes, ...window.fixtureData.wb].map(o => [o.id, o.x + ',' + o.y])));
    const box = sel => page.locator(sel).boundingBox();
    const drag = async (x, y) => {
      await page.mouse.move(x, y, { steps: 4 });
      await page.mouse.down();
      await page.mouse.move(x + 90, y + 10, { steps: 8 });
      await page.mouse.up();
      await page.waitForTimeout(150);
    };
    // The bar shows while its node is hovered: go to the node, then up to the bar.
    const pressBar = async (id, atWorldY) => {
      const n = await box('.workflow-node[data-node-id="' + id + '"]');
      await page.mouse.move(n.x + 200, n.y + 60, { steps: 4 });
      const bar = await box('.workflow-node[data-node-id="' + id + '"] > .workflow-node-bar');
      assert.ok(bar.y + bar.height <= n.y + 1, 'the title bar floats above the node box');
      await drag(bar.x + 60, bar.y + bar.height / 2);
    };
    const moved = (a, b) => Object.keys(a).filter(k => a[k] !== b[k]);

    // 1. Node over node: the bar of "over" lies on the box of "under".
    let before = await pos();
    await pressBar('over');
    assert.deepEqual(moved(before, await pos()), ['over'], 'a press on a floating title bar moves its own node, not the node under it');

    // 2. Whiteboard item UNDER a node: the node's bar takes the press.
    before = await pos();
    await pressBar('solo');
    assert.deepEqual(moved(before, await pos()), ['solo'], 'a whiteboard item under a node does not take the press');

    // 3. Whiteboard item OVER a node still moves.
    before = await pos();
    const hi = await box('[data-wb-id="wb-high"]');
    await drag(hi.x + hi.width / 2, hi.y + hi.height / 2);
    assert.deepEqual(moved(before, await pos()), ['wb-high'], 'a whiteboard item over a node takes the press');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('canvas stack press: ok');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
