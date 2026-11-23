/* Frames carry what they hold: a section moved in any way (its title bar, a
   press with the select tool, a multi-selection that includes it) takes its
   nodes and whiteboard items along, through inner sections and tables and
   their cells; deleting a section or table takes the same set. Where two
   sections overlap, an unbound thing belongs to the one on top.
   Real workflow surface, real mouse drags, no daemon. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const revision = html => crypto.createHash('sha256').update(html).digest('hex').slice(0, 16);
const doc = body => '<!doctype html><html><head><style>body{font:16px Arial;margin:24px}.panel{display:none}.panel.on{display:block}</style></head><body>' + body + '</body></html>';
const files = new Map([
  // The home page builds part of itself in a script.
  ['source/sample/index.html', doc('<h1 id="home">Home</h1><div id="app"></div><script src="app.js"></script>')],
  ['source/sample/app.js', 'document.getElementById("app").innerHTML = "<p>One</p>";'],
  // A state no address names: the second tab, reached by a click.
  ['source/sample/orders.html', doc('<h1>Orders</h1><button id="tab-a">List</button><button id="tab-b">New order</button>'
    + '<section id="panel-a" class="panel on">List</section><section id="panel-b" class="panel">New order form</section>'
    + '<p id="role"></p><script>document.getElementById("tab-b").onclick=()=>{document.getElementById("panel-a").classList.remove("on");document.getElementById("panel-b").classList.add("on");};'
    + 'document.getElementById("role").textContent=new URLSearchParams(location.search).get("role")||"none";</script>')],
  ['source/sample/settings.html', doc('<h1 id="settings">Settings</h1>')],
  // A page a sibling thread writes while this one is at work.
  ['source/sample/reports.html', doc('<h1 id="reports">Reports</h1>')],
  // Not a page: a partial another page loads.
  ['source/sample/partial.html', '<div class="row">partial</div>'],
]);
const data = { meta: { project: 'Section carry fixture', prototype: 'sample', sourceRoot: '../source/sample/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
let runs = [];
const bootstrap = `
function ScreensFixture() {
  const [data,setData]=useState({pan:{x:300,y:420},zoom:0.5,nodes:[
    {id:'proto-one',kind:'prototype',prototype:'sample',x:0,y:0,w:720,h:450},
    {id:'note-one',kind:'prompt',title:'Note',text:'In the way',x:780,y:0,w:300,h:200}],edges:[],wb:[]});
  const selected=useRef(null), deleted=useRef(new Set()), deletedWb=useRef(new Set());
  window.fixtureData=data; window.fixtureSetData=setData;
  return html\`<\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]} />\`;
}
createRoot(document.getElementById('root')).render(html\`<\${React.Fragment}><\${ScreensFixture}/><\${DialogHost}/><//>\`);
`;
const app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8').replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', bootstrap);
const scripts = ['points.js', 'context-policy.js', 'edit-engine.js', 'proto-steps.js', 'edit-components.js', 'edit-controls.js'];
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://fixture');
  res.setHeader('cache-control', 'no-store');
  if (url.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (url.pathname === '/__runs') return res.end(JSON.stringify({ runs }));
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
  if (files.has(file) && file.endsWith('.js')) { res.setHeader('content-type', 'text/javascript'); return res.end(files.get(file)); }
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
  try {
    await page.goto('http://127.0.0.1:' + server.address().port + '/editor/index.html?project=fixture&prototype=sample');
    await page.locator('.workflow-node[data-node-id="proto-one"]').waitFor();

    const wait = ms => new Promise(r => setTimeout(r, ms));
    const set = (d) => page.evaluate((d) => window.fixtureSetData(o => ({ ...o, ...d })), d);
    const pos = () => page.evaluate(() => {
      const o = {};
      for (const n of window.fixtureData.nodes) o[n.id] = [Math.round(n.x), Math.round(n.y)];
      for (const it of window.fixtureData.wb) o[it.id] = it.type === 'arrow' ? [Math.round(it.x1), Math.round(it.y1)] : [Math.round(it.x), Math.round(it.y)];
      return o;
    });
    const dragBar = async (sid, dx, dy, pre) => {
      const bar = page.locator('[data-node-id="' + sid + '"] > .workflow-node-section-bar').first();
      const b = await bar.boundingBox();
      if (!b) throw new Error('no bar for ' + sid);
      const x = b.x + 12, y = b.y + b.height / 2;
      await page.mouse.move(x, y); await page.mouse.down();
      for (let i = 1; i <= 8; i++) { await page.mouse.move(x + dx * i / 8, y + dy * i / 8); await wait(20); }
      await page.mouse.up(); await wait(300);
    };
    const scenario = async (name, d, fn) => {
      await set({ pan: { x: 200, y: 200 }, zoom: 0.5, edges: [], ...d });
      await page.keyboard.press('Escape'); await wait(400);
      const a = await pos();
      await (fn || (() => dragBar('sec', 100, 60)))();
      const b = await pos();
      const out = {};
      for (const k of Object.keys(a)) out[k] = b[k] ? [b[k][0] - a[k][0], b[k][1] - a[k][1]].join(',') : 'gone';
      return out;
    };
    const sec = (o) => ({ id: 'sec', kind: 'section', title: 'S', x: 0, y: 0, w: 900, h: 600, ...o });
    const note = (o) => ({ id: 'note', kind: 'prompt', title: 'N', text: 't', x: 100, y: 100, w: 300, h: 200, ...o });
    const out = (o) => ({ id: 'outside', kind: 'prompt', title: 'O', text: 't', x: 1200, y: 100, w: 300, h: 200, ...o });
    const sticky = (o) => ({ id: 'sticky', type: 'sticky', x: 500, y: 100, w: 160, h: 120, text: 'hi', ...o });
    const arrow = (o) => ({ id: 'arrow', type: 'arrow', x1: 500, y1: 300, x2: 700, y2: 400, ...o });
    const shape = (o) => ({ id: 'shape', type: 'shape', shape: 'rect', x: 500, y: 420, w: 120, h: 80, ...o });


    const B = (sid, ox, oy) => ({ sec: { sectionId: sid, ox, oy } });
    const table = (o) => ({ id: 'tbl', kind: 'table', title: 'T', x: 80, y: 320, cols: [160, 160], rows: [80, 80], w: 320, h: 160, ...o });
    const cellTxt = (o) => ({ id: 'ctxt', type: 'text', text: 'cell', x: 90, y: 330, w: 80, h: 24, cell: { tableId: 'tbl', r: 0, c: 0, ox: 10, oy: 10 }, ...o });
    const cellNode = (o) => note({ id: 'cnode', x: 250, y: 410, w: 120, h: 60, cell: { tableId: 'tbl', r: 1, c: 1, ox: 10, oy: 10 }, ...o });
    const inner = (o) => ({ id: 'inner', kind: 'section', title: 'In', x: 480, y: 80, w: 380, h: 300, ...o });
    const remove = (id) => page.evaluate((id) => {
      const el = document.querySelector('.workflow-canvas [data-node-id="' + id + '"]');
      const key = Object.keys(el).find(k => k.startsWith('__reactFiber$'));
      for (let f = el[key]; f; f = f.return) { const p = f.memoizedProps; if (p && typeof p.onRemove === 'function') { p.onRemove(id); return; } }
    }, id);
    const same = (got, want, msg) => assert.deepEqual(got, want, msg + ': ' + JSON.stringify(got));
    const all = (ids, v) => Object.fromEntries(ids.map(id => [id, v]));
    const M = '200,120';   // a 100,60 px drag at 50% zoom

    // Both families ride, bound or not, whatever was selected before the press.
    const plain = { nodes: [sec(), note(), out()], wb: [sticky(), arrow(), shape()] };
    same(await scenario('unbound', plain), { ...all(['sec', 'note', 'sticky', 'arrow', 'shape'], M), outside: '0,0' }, 'a section carries unbound nodes and whiteboard items');
    same(await scenario('bound', { nodes: [sec(), note(B('sec', 100, 100)), out()], wb: [sticky(B('sec', 500, 100)), arrow(B('sec', 500, 300))] }),
      { ...all(['sec', 'note', 'sticky', 'arrow'], M), outside: '0,0' }, 'a section carries what is bound to it');
    same(await scenario('item selected first', plain, async () => {
      const s = await page.locator('.workflow-wb-layer [data-wb-id="sticky"]').boundingBox();
      await page.mouse.click(s.x + 10, s.y + 10); await wait(200);
      await dragBar('sec', 100, 60);
    }), { ...all(['sec', 'note', 'sticky', 'arrow', 'shape'], M), outside: '0,0' }, 'an item selected before the drag still rides, once');
    same(await scenario('multi-selection', plain, async () => {
      const bar = await page.locator('[data-node-id="sec"] > .workflow-node-section-bar').first().boundingBox();
      await page.mouse.click(bar.x + 12, bar.y + bar.height / 2); await wait(150);
      const o = await page.locator('.workflow-canvas [data-node-id="outside"]').boundingBox();
      await page.keyboard.down('Shift'); await page.mouse.click(o.x + 20, o.y + 8); await page.keyboard.up('Shift'); await wait(200);
      await dragBar('sec', 100, 60);
    }), all(['sec', 'note', 'outside', 'sticky', 'arrow', 'shape'], M), 'a section in a multi-selection carries its contents');
    // What the section paints OVER is behind it, not on it.
    same(await scenario('behind', { nodes: [sec({ z: 10 }), note({ z: 2 }), out()], wb: [sticky({ z: 3 })] }),
      { sec: M, note: '0,0', outside: '0,0', sticky: '0,0' }, 'things behind the section stay');

    // Section on section.
    const nestedBound = { nodes: [sec(), note(B('sec', 100, 100)), inner(B('sec', 480, 80)), note({ id: 'inote', x: 520, y: 140, w: 200, h: 120, ...B('inner', 40, 60) }), out()],
      wb: [sticky({ x: 700, y: 300, w: 100, h: 60, ...B('inner', 220, 220) }), shape({ x: 300, y: 480, ...B('sec', 300, 480) })] };
    same(await scenario('outer', nestedBound), { ...all(['sec', 'note', 'inner', 'inote', 'sticky', 'shape'], M), outside: '0,0' }, 'the outer section carries the inner one and its contents');
    same(await scenario('inner', nestedBound, () => dragBar('inner', 40, 30)),
      { ...all(['inner', 'inote', 'sticky'], '80,60'), ...all(['sec', 'note', 'outside', 'shape'], '0,0') }, 'the inner section moves only its own contents');
    const overlap = { nodes: [sec(), { id: 'top', kind: 'section', title: 'Top', x: 600, y: 300, w: 700, h: 500 }, note({ x: 650, y: 350 }), out()], wb: [] };
    same(await scenario('under', overlap), { sec: M, top: '0,0', note: '0,0', outside: '0,0' }, 'a thing on the top section stays when the section under it moves');
    same(await scenario('over', overlap, () => dragBar('top', 60, 40)), { sec: '0,0', top: '120,80', note: '120,80', outside: '0,0' }, 'and rides the top section');

    // Table on a section, with a text and a node in its cells.
    const tbl = { nodes: [sec(), table(B('sec', 80, 320)), cellNode(), out()], wb: [cellTxt(), sticky()] };
    same(await scenario('table', tbl), { ...all(['sec', 'tbl', 'cnode', 'ctxt', 'sticky'], M), outside: '0,0' }, 'the section carries the table and its cells');
    same(await scenario('table alone', tbl, () => dragBar('tbl', 60, 20)),
      { ...all(['tbl', 'cnode', 'ctxt'], '120,40'), ...all(['sec', 'outside', 'sticky'], '0,0') }, 'the table moves with its cells inside the section');
    same(await scenario('table out', tbl, async () => { await dragBar('tbl', 600, 0); await dragBar('sec', 100, 60); }),
      { ...all(['tbl', 'cnode', 'ctxt'], '1200,0'), ...all(['sec', 'sticky'], M), outside: '0,0' }, 'a table dragged out no longer rides the section');

    // Delete takes what the frame carries.
    same(await scenario('delete outer', nestedBound, async () => { await remove('sec'); await wait(500); }),
      { ...all(['sec', 'note', 'inner', 'inote', 'sticky', 'shape'], 'gone'), outside: '0,0' }, 'deleting the outer section takes the inner one and its contents');
    same(await scenario('delete with table', tbl, async () => { await remove('sec'); await wait(500); }),
      { ...all(['sec', 'tbl', 'cnode', 'ctxt', 'sticky'], 'gone'), outside: '0,0' }, 'deleting a section takes the table on it, cells included');
    same(await scenario('delete inner', nestedBound, async () => { await remove('inner'); await wait(500); }),
      { ...all(['inner', 'inote', 'sticky'], 'gone'), ...all(['sec', 'note', 'outside', 'shape'], '0,0') }, 'deleting the inner section leaves the outer one');
    same(await scenario('delete table', tbl, async () => { await remove('tbl'); await wait(500); }),
      { ...all(['tbl', 'cnode', 'ctxt'], 'gone'), ...all(['sec', 'outside', 'sticky'], '0,0') }, 'deleting a table leaves the section');
    assert.deepEqual(errors, []);
    console.log('section carry: ok');
  } finally { await browser.close(); server.close(); }
})();
