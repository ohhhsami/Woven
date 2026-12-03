/* Updated screens: when a chat turn ends, each screen it changed that no
   frame on the canvas shows gets its own pinned frame (in the state the agent
   named), together in one section on free space; the chat draws the same list
   as buttons that open the screen in Preview in that state. A turn started
   from Preview adds nothing to the canvas. While the turn
   runs, the working avatar shows the agent's last write; the frames of one
   prototype share one avatar.
   Real workflow surface, no daemon: /__runs is scripted. */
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
const data = { meta: { project: 'Updated screens fixture', prototype: 'sample', sourceRoot: '../source/sample/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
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
const run = (over) => Object.assign({ runId: 'run-1', project: 'fixture', title: 'Tidy the orders flow', done: false, turnDone: false, turnsCompleted: 0, touchedPaths: [], updatedScreens: [] }, over);
const ordersState = { page: 'source/sample/orders.html', label: 'Orders, new order tab', search: '?role=manager', steps: [{ t: 'click', sel: '#tab-b' }] };
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1900, height: 1000 } });
  const errors = []; page.on('pageerror', e => { errors.push(e.message); console.error(e.stack); });
  try {
    await page.goto('http://127.0.0.1:' + server.address().port + '/editor/index.html?project=fixture&prototype=sample');
    await page.locator('.workflow-node[data-node-id="proto-one"]').waitFor();
    const board = () => page.evaluate(() => ({ nodes: window.fixtureData.nodes, wb: window.fixtureData.wb || [] }));
    const wait = ms => new Promise(r => setTimeout(r, ms));

    // 1. Pure rules, on the real functions.
    const rules = await page.evaluate(() => ({
      pages: ['source/sample/a.html', '/source/sample/sub/b.html?x=1', 'source/sample/.detached-n1-a.html', 'source/sample/game/runtime.html',
        'source/sample/_polish/x.html', 'source/sample/styles.css', 'design-systems/sample/gallery.html'].map(updatedScreenPage),
      merged: updatedScreensMerge([{ page: 'source/sample/a.html', label: 'A', steps: [{ t: 'click', sel: '#x' }] }], ['source/sample/a.html', 'source/sample/b.html', 'source/sample/styles.css']),
      // A page with no state opens where the turn's own checks loaded it.
      opened: updatedScreensMerge([{ page: 'source/sample/a.html', label: 'A', steps: [{ t: 'click', sel: '#x' }] }, { page: 'source/sample/c.html', label: 'C' }],
        ['source/sample/b.html', 'source/sample/d.html'],
        [{ path: 'sample/b.html', search: '?id=1', hash: '' }, { path: 'a.html', search: '?no=1', hash: '' }, { path: 'c.html', search: '', hash: '#tab' },
          { path: 'b.html', search: '?id=2', hash: '' }, { path: 'xb.html', search: '?id=3', hash: '' },
          { path: 'sample/d.html', search: '?id=4', hash: '', label: 'Details tab', steps: [{ t: 'click', sel: '#tab-d' }] }]).map(s => s.page.slice('source/sample/'.length) + s.search + s.hash + (s.steps.length ? '+' + s.steps[0].sel + '|' + s.label : '')),
      // One section holds the frames: each is bound to it and inside its box.
      tall: (() => {
        const plan = updatedScreensPlan({ nodes: [{ id: 'p', kind: 'prototype', prototype: 'sample', x: 0, y: 0, w: 720, h: 450 }], wb: [] },
          [{ page: 'source/sample/b.html', label: '', search: '', hash: '', steps: [] }],
          { key: 'k', title: 'A long thread title that cannot fit on one line of a single frame' });
        const [sec, f] = plan.nodes;
        return { kinds: plan.nodes.map(n => n.kind), title: sec.title, bound: f.sec.sectionId === sec.id && sec.x + f.sec.ox === f.x && sec.y + f.sec.oy === f.y,
          inside: f.x > sec.x && f.y > sec.y && f.x + f.w < sec.x + sec.w && f.y + f.h < sec.y + sec.h, wb: plan.wb };
      })(),
      // Sections line up in a grid with earlier post-update sections: a new
      // one shares a column and a row with them, on free space only.
      grid: (() => {
        const proto = { id: 'p', kind: 'prototype', prototype: 'sample', x: 0, y: 0, w: 720, h: 450 };
        const sc = (page) => ({ page, label: '', search: '', hash: '', steps: [] });
        const view = { x: -200, y: -300, w: 3000, h: 1800 };
        let d = { nodes: [proto], wb: [] };
        const secs = [];
        for (const [k, page] of [['k1', 'source/sample/b.html'], ['k2', 'source/sample/c.html'], ['k3', 'source/sample/d.html']]) {
          const plan = updatedScreensPlan(d, [sc(page)], { key: k, title: k, view });
          d = { nodes: [...d.nodes, ...plan.nodes], wb: [] };
          secs.push(plan.nodes.find(n => n.kind === 'section'));
        }
        const overlap = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
        const all = [proto, ...secs];
        return {
          xs: secs.map(s => s.x), ys: secs.map(s => s.y), w: secs[0].w, h: secs[0].h,
          aligned: secs.slice(1).every(s => secs.some(o => o !== s && (o.x === s.x || o.x + o.w + 60 === s.x))
            && secs.some(o => o !== s && (o.y === s.y || o.y + o.h + 44 + 60 === s.y))),
          clear: all.every((a, i) => all.every((b, j) => i === j || !overlap(a, b))),
        };
      })(),
      // A frame on the page covers a plain page, not a named state of it.
      missing: updatedScreensMissing(
        [{ page: 'source/sample/index.html' }, { page: 'source/sample/index.html', steps: [{ t: 'click', sel: '#x' }] }, { page: 'source/sample/b.html' }],
        updatedScreensShown([{ id: 'p', kind: 'prototype', prototype: 'sample' }], {})).map(s => s.page + (s.steps ? '+steps' : '')),
      // A frame the user walked away from shows where it is now.
      walked: updatedScreensMissing([{ page: 'source/sample/index.html' }, { page: 'source/sample/b.html' }],
        updatedScreensShown([{ id: 'p', kind: 'prototype', prototype: 'sample' }], { p: { pathname: '/source/sample/b.html', hash: '' } })).map(s => s.page),
      card: parseQuestionForms('Done.\n<updated-screens>\n[{"page":"source/sample/orders.html","label":"Orders, new order tab","steps":[{"t":"click","sel":"#tab-b"}]}]\n</updated-screens>').segments.map(s => s.kind + (s.screens ? ':' + s.screens.length : '')),
      streaming: parseQuestionForms('Done.\n<updated-screens>\n[{"page":"source/sample/or').segments.map(s => s.kind),
    }));
    assert.deepEqual(rules.pages, ['source/sample/a.html', 'source/sample/sub/b.html', null, null, null, null, null], 'only prototype pages count');
    assert.deepEqual(rules.opened, ['a.html+#x|A', 'c.html#tab', 'b.html?id=2', 'd.html?id=4+#tab-d|Details tab'], 'a stateless page takes the last address the turn opened it at, a named state keeps its own');
    assert.ok(rules.tall.kinds.join() === 'section,prototype' && rules.tall.bound && rules.tall.inside && rules.tall.wb.length === 0 && /^Updated screens: A long thread title/.test(rules.tall.title),
      'one section named after the turn holds the frame, and no whiteboard item is added: ' + JSON.stringify(rules.tall));
    assert.ok(rules.grid.aligned && rules.grid.clear, 'post-update sections share columns and rows and overlap nothing: ' + JSON.stringify(rules.grid));
    assert.deepEqual(rules.merged.map(s => s.page + ':' + s.declared), ['source/sample/a.html:true', 'source/sample/b.html:false'], 'named screens first, then other written pages');
    assert.deepEqual(rules.missing, ['source/sample/index.html+steps', 'source/sample/b.html']);
    assert.deepEqual(rules.walked, ['source/sample/index.html']);
    assert.deepEqual(rules.card, ['text', 'updscreens:1'], 'the block becomes a card');
    assert.deepEqual(rules.streaming, ['text'], 'a half-written block shows no raw JSON');

    // 2. A turn runs, then ends. It wrote the page the frame shows, two other
    //    pages and a partial, and named one state of the orders page.
    const touched = ['source/sample/index.html', 'source/sample/orders.html', 'source/sample/settings.html', 'source/sample/partial.html', 'source/sample/styles.css'];
    //    While it runs, the avatar on the frame shows the write being made.
    //    A write that came without its markup (here: through the poll) shows
    //    the file name alone. The write grows while the model types it.
    const all = [['nav', ''], ['h1', 'Orders'], ['input', 'text'], ['input', 'checkbox'], ['button', 'Save'], ['img', ''], ['p', '']];
    const card = '.workflow-agent-badge .aab-build';
    runs = [run({ touchedPaths: touched, writing: { path: 'source/sample/index.html', id: 1, n: 3, tags: all.slice(0, 3), partial: 'input' } })];
    await page.waitForFunction((sel) => (document.querySelector(sel + ' .aab-build-file') || {}).textContent === 'index.html', card, { timeout: 9000 })
      .catch(() => assert.fail('a write without markup shows its file name'));
    assert.equal(await page.locator(card).evaluate(el => el.children.length), 1, 'the file name and nothing else');
    // A pushed update (the canvas event stream) lands without waiting for the poll.
    //    The push also carries the real markup: the card draws it with the
    //    page's own styles, on the element being written and the one before.
    const typed = '<nav class="bar">Menu</nav><h1>Orders</h1><form><input name="q"><label class="pick"><input type="checkbox"> Rush</label>';
    await page.evaluate(([tags, body]) => wfWritingPush('run-1', { path: 'source/sample/index.html', id: 1, n: 4, tags, partial: 'button' },
      { head: '<style>.bar{background:rgb(10, 20, 30);color:#fff;height:40px}.pick{display:block;padding:8px;font-size:20px}</style>', body, bodyClass: 'app' }), [all.slice(0, 4), typed]);
    await page.waitForFunction((sel) => document.querySelector(sel + ' .aab-build-next').getAttribute('data-shape') === 'button', card, { timeout: 1200 })
      .catch(() => assert.fail('a pushed update is drawn at once'));
    const liveDoc = () => page.locator(card + ' iframe.aab-live-frame').evaluate(f => {
      const d = f.contentDocument, cur = d.querySelector('[data-aab-cur]');
      return { mode: d.compatMode, bar: getComputedStyle(d.querySelector('.bar')).backgroundColor, cls: d.body.className,
        cur: cur && cur.tagName + '.' + cur.className, scripts: d.scripts.length, rows: document.querySelectorAll('.aab-build-row:not(.aab-build-next)').length };
    });
    await page.locator(card + ' iframe.aab-live-frame').waitFor({ state: 'attached', timeout: 3000 });
    await page.waitForFunction((sel) => { const f = document.querySelector(sel + ' iframe.aab-live-frame'); return f && f.contentDocument.querySelector('[data-aab-cur]'); }, card, { timeout: 3000 })
      .catch(() => assert.fail('the real markup is drawn'));
    assert.deepEqual(await liveDoc(), { mode: 'CSS1Compat', bar: 'rgb(10, 20, 30)', cls: 'app', cur: 'LABEL.pick', scripts: 0, rows: 0 },
      'the markup is drawn with its styles and the current element is marked');
    await wait(700);   // the view eases to its size
    const viewBox = await page.locator(card + ' .aab-live').evaluate(el => ({ w: el.offsetWidth, h: el.offsetHeight }));   // canvas units: the card zooms with the board
    assert.ok(viewBox.h >= 24 && viewBox.h <= 210 && viewBox.w <= 322, 'the view is sized to the two elements: ' + JSON.stringify(viewBox));
    const cardW = await page.locator(card).evaluate(el => el.offsetWidth);
    assert.ok(cardW <= viewBox.w + 20, 'the card is no wider than the markup it shows: ' + cardW + ' vs ' + viewBox.w);
    // The avatar and its card are in front of every node; only the tether line is behind.
    assert.ok(await page.evaluate(() => {
      const layer = +getComputedStyle(document.querySelector('.workflow-agent-badge-layer')).zIndex;
      const tether = getComputedStyle(document.querySelector('.workflow-agent-tether-layer')).zIndex;
      return [...document.querySelectorAll('.workflow-node, .workflow-wb-layer [data-wb-id]')].every(n => (+getComputedStyle(n).zIndex || 0) < layer) && tether === 'auto';
    }), 'the avatar layer is above the nodes');
    if (process.env.WOVEN_QA_OUTPUT) {
      const b = await page.locator(card).evaluate(el => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; });
      await page.screenshot({ path: process.env.WOVEN_QA_OUTPUT.replace(/\.png$/, '-live.png'), clip: { x: Math.max(0, b.x - 40), y: Math.max(0, b.y - 10), width: b.w + 80, height: b.h + 110 } });
    }
    const writing = { path: 'source/sample/index.html', id: 1, n: 7, tags: all, partial: '', done: true };
    runs = [run({ touchedPaths: touched, writing })];
    // The poll brings the finished outline; the card keeps drawing the markup.
    await page.waitForFunction(() => _wfWriting[0] && _wfWriting[0].n === 7 && !_wfWriting[0].partial, null, { timeout: 9000 })
      .catch(() => assert.fail('the poll keeps the write up to date'));
    assert.equal(await page.locator(card).count(), 1, 'only the node being written has the card');
    assert.deepEqual(await page.locator(card + ' .aab-build-row').evaluateAll(els => els.map(e => e.getAttribute('data-kind') + ':' + e.textContent.replace(/\s+/g, ' ').trim())),
      [], 'with the markup drawn and nothing half typed, no placeholder row is left');
    assert.equal(await page.locator(card + ' iframe.aab-live-frame').count(), 1);
    assert.equal(await page.locator(card + ' .aab-build-file').textContent(), 'index.html');
    if (process.env.WOVEN_QA_OUTPUT) {
      // The avatar moves, so a clip of the page, not an element shot.
      const b = await page.locator(card).evaluate(el => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; });
      await page.screenshot({ path: process.env.WOVEN_QA_OUTPUT.replace(/\.png$/, '-avatar.png'), clip: { x: Math.max(0, b.x - 40), y: Math.max(0, b.y - 10), width: b.w + 80, height: b.h + 110 } });
    }

    //    A file that is not a page has nothing to draw: the file name alone
    //    while it is typed, and no card once the write is done.
    runs = [run({ touchedPaths: touched, writing: { path: 'source/sample/styles.css', id: 2, n: 1, tags: [['css', '']], partial: '' } })];
    await page.waitForFunction((sel) => (document.querySelector(sel + ' .aab-build-file') || {}).textContent === 'styles.css', card, { timeout: 6000 })
      .catch(() => assert.fail('a text write shows its file name'));
    assert.deepEqual(await page.locator(card).evaluate(el => [el.children.length, el.classList.contains('aab-build-name')]), [1, true], 'the file name and nothing else');
    await page.evaluate(() => wfWritingPush('run-1', { path: 'source/sample/styles.css', id: 2, n: 1, tags: [['css', '']], partial: '', done: true }));
    await page.waitForFunction((sel) => !document.querySelector(sel), card, { timeout: 1200 })
      .catch(() => assert.fail('a finished write with nothing to draw leaves no card'));
    assert.equal(await page.locator('.workflow-agent-badge .aab-floater').count(), 1, 'the avatar stays');

    //    A script write says little in its source. When it lands, the page is
    //    read after it ran: the card shows the elements the script now builds.
    runs = [run({ touchedPaths: touched, writing: { path: 'source/sample/app.js', id: 3, n: 1, tags: [['js', '']], partial: '' } })];
    await page.waitForFunction((sel) => (document.querySelector(sel + ' .aab-build-file') || {}).textContent === 'app.js', card, { timeout: 6000 })
      .catch(() => assert.fail('the script write shows on the frame of its prototype'));
    await wait(2500);   // the "before" reading of the page
    files.set('source/sample/app.js', 'document.getElementById("app").innerHTML = "<p>One</p><button>Add order</button><label><input type=checkbox> Rush</label>";');
    await page.evaluate(() => window.dispatchEvent(new CustomEvent('th:asset-refresh', { detail: { paths: ['source/sample/app.js'] } })));
    await page.waitForFunction((sel) => (document.querySelector(sel + ' .aab-build-file') || {}).textContent === 'app.js, rendered', card, { timeout: 12000 })
      .catch(async () => assert.fail('the rendered elements are shown: ' + await page.locator(card).textContent().catch(() => 'no card')));
    assert.deepEqual(await page.evaluate(() => _wfWriting[0].tags), [['button', 'Add order'], ['label', 'Rush'], ['input', 'checkbox']], 'only what the write added, as the page built it');
    // And the card draws those real elements, inside their parent.
    await page.waitForFunction((sel) => { const f = document.querySelector(sel + ' iframe.aab-live-frame'); return f && f.contentDocument.querySelector('#app > button'); }, card, { timeout: 3000 })
      .catch(() => assert.fail('the rendered elements are drawn'));
    assert.equal(await page.locator(card + ' iframe.aab-live-frame').evaluate(f => f.contentDocument.querySelector('#app').textContent.trim()), 'Add order Rush', 'what was there before the write is not drawn again');
    assert.equal(await page.locator('iframe[data-wf-render]').count(), 0, 'the hidden reading frame is removed');
    assert.equal((await board()).nodes.length, 2, 'nothing is added while the turn runs');
    runs = [run({ touchedPaths: touched, turnDone: true, turnsCompleted: 1, updatedScreens: [ordersState], openedScreens: [{ path: 'sample/settings.html', search: '?tab=billing', hash: '', label: 'Billing, plan dialog', steps: [{ t: 'click', sel: '#open-plan' }] }] })];
    await page.waitForFunction(() => window.fixtureData.nodes.length === 5, null, { timeout: 8000 })
      .catch(async () => assert.fail('two frames are added: ' + JSON.stringify((await board()).nodes.map(n => n.id))));
    const after = await board();
    const added = after.nodes.filter(n => n.id.startsWith('npf'));
    assert.deepEqual(added.map(n => n.lockedState.pathname), ['/source/sample/orders.html', '/source/sample/settings.html'], 'the shown page and the partial get no frame');
    assert.deepEqual(added[0].lockedState.steps, ordersState.steps, 'the named state is the pin');
    assert.equal(added[0].lockedState.search, '?role=manager');
    assert.equal(added[1].lockedState.search, '?tab=billing', 'a page the agent did not name is pinned where the turn opened it');
    assert.deepEqual(added[1].lockedState.steps, [{ t: 'click', sel: '#open-plan' }], 'with the steps of the state its check was scoped to');
    assert.ok(added.every(n => /^n[0-9a-z]+$/.test(n.id) && n.kind === 'prototype' && n.prototype === 'sample' && n.w === 720 && n.h === 450), 'frames copy the size of the frame they sit beside');
    const secs = after.nodes.filter(n => n.kind === 'section');
    assert.deepEqual(secs.map(n => n.title), ['Updated screens: Tidy the orders flow'], 'one section, named after the turn');
    assert.ok(/^n[0-9a-z]+$/.test(secs[0].id) && added.every(n => n.sec && n.sec.sectionId === secs[0].id), 'the frames are bound to the section');
    assert.equal(after.wb.length, 0, 'no floating text is added');
    assert.deepEqual(await page.evaluate((ids) => ids.map(id => document.querySelector('.workflow-node[data-node-id="' + id + '"] .workflow-node-label').textContent), added.map(n => n.id)),
      ['Orders, new order tab (orders.html)', 'Billing, plan dialog (settings.html)'], 'each frame names its screen in its own bar');
    // Arranged: one row inside the section, nothing on top of what was there.
    assert.equal(added[0].y, added[1].y, 'one row');
    assert.equal(added[1].x - added[0].x, 720 + 60, 'even spacing');
    // Placed where the user is looking: the whole block is inside the view.
    const seen = await page.evaluate(() => {
      const wrap = document.querySelector('.workflow-canvas-wrap').getBoundingClientRect();
      return [...document.querySelectorAll('.workflow-node[data-node-id^="npf"], .workflow-node-section[data-node-id^="nps"], .workflow-node-section[data-node-id^="nps"] > .workflow-node-section-bar')].every(el => {
        const r = el.getBoundingClientRect();
        return r.left >= wrap.left && r.right <= wrap.right && r.top >= wrap.top && r.bottom <= wrap.bottom;
      });
    });
    assert.ok(seen, 'the section, its title and the new frames are inside the view');
    const hit = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
    const old = after.nodes.filter(n => !n.id.startsWith('npf') && n.kind !== 'section');
    for (const item of [...added, ...secs]) for (const o of old) assert.ok(!hit(item, o), item.id + ' overlaps ' + o.id);
    await page.locator('.workflow-pick-toast-msg', { hasText: '2 updated screens added to the canvas' }).waitFor({ timeout: 3000 });
    assert.equal(await page.locator(card).count(), 0, 'the card leaves when the turn ends');
    // Nodes only: the section and its frames are drawn, and moving the
    // section carries the frames.
    assert.equal(await page.locator('.workflow-node[data-node-id^="npf"]').count(), 2);
    assert.equal(await page.locator('.workflow-node-section[data-node-id^="nps"]').count(), 1);
    assert.equal(await page.locator('.workflow-wb-layer [data-wb-id^="wpf"]').count(), 0);

    // 3. The new frame opens in the named state: query read, steps replayed.
    const orders = page.frameLocator('iframe[data-prototype-id="' + added[0].id + '"]');
    await orders.locator('#panel-b.on').waitFor({ state: 'attached', timeout: 8000 }).catch(() => assert.fail('the steps are replayed in the new frame'));
    assert.equal(await orders.locator('#role').textContent(), 'manager', 'the query reaches the page');

    // 4. The next turn names the same state: it is on the board, nothing is added.
    runs = [run({ touchedPaths: touched, turnsCompleted: 1 })];
    await wait(1800);
    runs = [run({ touchedPaths: touched, turnDone: true, turnsCompleted: 2, updatedScreens: [ordersState] })];
    await wait(4000);
    const again = await board();
    assert.equal(again.nodes.length, 5, 'a state already on the board is not added again');

    // 4b. The file watcher gives a thread mid-turn every page that changes,
    // whoever wrote it (a sibling thread here; a save or a git operation the
    // same way). The thread that did not write it adds no frame for it.
    const sibling = (over) => run(Object.assign({ runId: 'run-2', title: 'Rename a helper' }, over));
    const base = run({ touchedPaths: touched, turnDone: true, turnsCompleted: 2, updatedScreens: [ordersState] });
    const theirs = ['source/sample/app.js', 'source/sample/reports.html'];
    runs = [base, sibling({ touchedPaths: theirs })];
    await wait(1800);
    runs = [base, sibling({ touchedPaths: theirs, watchedPaths: ['source/sample/reports.html'], turnDone: true, turnsCompleted: 1 })];
    await wait(4000);
    const shared = await board();
    assert.equal(shared.nodes.length, 5, 'a page the thread did not write adds no frame');

    if (process.env.WOVEN_QA_OUTPUT) await page.screenshot({ path: process.env.WOVEN_QA_OUTPUT, clip: { x: 30, y: 40, width: 1340, height: 480 } });

    // 5. The chat button: Preview opens the page in the named state.
    await page.evaluate((sc) => openInPreview(sc.page, { state: { search: sc.search, hash: '', steps: sc.steps } }, null, sc.label), ordersState);
    const preview = page.frameLocator('iframe.workflow-proto-frame[data-active="true"]');
    await preview.locator('#panel-b.on').waitFor({ state: 'attached', timeout: 8000 }).catch(() => assert.fail('Preview replays the steps'));
    assert.equal(await preview.locator('#role').textContent(), 'manager');

    // 6. A turn started from Preview adds nothing to the canvas: the user is
    // looking at the page itself. The same turn started on the canvas does.
    files.set('source/sample/help.html', doc('<h1>Help</h1>'));
    const fresh = (id, over) => run(Object.assign({ runId: id, title: 'Add a help page' }, over));
    const help = [{ page: 'source/sample/help.html', label: 'Help' }];
    runs = [base, fresh('run-3', {})];
    await wait(1800);
    runs = [base, fresh('run-3', { turnDone: true, turnsCompleted: 1, updatedScreens: help })];
    await wait(4000);
    assert.equal((await board()).nodes.length, 5, 'a turn started in Preview adds no frame and no section');
    await page.evaluate(() => setWorkflowMainView('canvas'));
    await wait(300);
    runs = [base, fresh('run-4', { touchedPaths: ['source/sample/styles.css'] })];
    await wait(1800);
    // One thread works on the three frames of the prototype: one avatar,
    // tethered to each of them (its line canvas covers them all), no second
    // avatar for the section that holds two of them, and a moving dashed
    // outline on each frame.
    await page.waitForFunction(() => document.querySelectorAll('.workflow-agent-badge .aab-floater').length === 1, null, { timeout: 6000 })
      .catch(async () => assert.fail('the frames of one prototype share one avatar: ' + await page.locator('.workflow-agent-badge .aab-floater').count()));
    const span = await page.evaluate(() => {
      const fr = window.fixtureData.nodes.filter(n => n.kind === 'prototype');
      const x0 = Math.min(...fr.map(n => n.x)), x1 = Math.max(...fr.map(n => n.x + n.w)), y0 = Math.min(...fr.map(n => n.y)), y1 = Math.max(...fr.map(n => n.y + n.h));
      const t = document.querySelector('.workflow-agent-tether');
      return { frames: fr.length, w: x1 - x0, h: y1 - y0, tw: parseFloat(t.style.width), th: parseFloat(t.style.height), tl: parseFloat(t.style.left), tt: parseFloat(t.style.top), x0, y0 };
    });
    assert.deepEqual(await page.locator('.workflow-agent-edit rect').evaluateAll(els => [els.length, new Set(els.map(e => getComputedStyle(e).animationName)).size, getComputedStyle(els[0]).strokeDasharray !== 'none']),
      [3, 1, true], 'each frame being edited has the dashed outline');
    // A second thread on the same prototype is a second avatar.
    runs = [base, fresh('run-4', { touchedPaths: ['source/sample/styles.css'] }), fresh('run-5', { touchedPaths: ['source/sample/app.js'] })];
    await page.waitForFunction(() => document.querySelectorAll('.workflow-agent-badge .aab-floater').length === 2, null, { timeout: 6000 })
      .catch(async () => assert.fail('two threads are two avatars: ' + await page.locator('.workflow-agent-badge .aab-floater').count()));
    assert.equal(await page.locator('.workflow-agent-edit').count(), 3, 'and still one outline per frame');
    runs = [base, fresh('run-4', { touchedPaths: ['source/sample/styles.css'] })];
    await wait(1800);
    assert.ok(span.frames === 3 && span.tw > span.w && span.th > span.h && span.tl < span.x0 && span.tt < span.y0, 'the tether lines reach every frame: ' + JSON.stringify(span));
    runs = [base, fresh('run-4', { turnDone: true, turnsCompleted: 1, updatedScreens: help })];
    await page.waitForFunction(() => window.fixtureData.nodes.length === 7, null, { timeout: 8000 })
      .catch(async () => assert.fail('a turn started on the canvas adds its own section and frame: ' + JSON.stringify((await board()).nodes.map(n => n.id))));

    // 7. Annotate: the notes are placed first, as post-its beside the frame;
    // once the frame has drawn, each gets a box on its element and a line
    // with no diagonal run. A screen with notes gets its own frame even when
    // another frame shows it.
    await page.evaluate(() => saveCanvasPost({ on: true, annotate: true }));
    const long = 'The role is now read from the query and shown under the tabs, so a manager sees the manager view of the orders list as soon as the page opens, with no extra press.';
    const noted = [Object.assign({}, ordersState, { notes: [{ sel: '#tab-b', text: 'The new order tab opens the form.' }, { sel: '#role', text: long }, { sel: '#gone', text: 'An element that is not on the page.' }] })];
    runs = [base, fresh('run-5', {})];
    await wait(1800);
    runs = [base, fresh('run-5', { title: 'Show the role', turnDone: true, turnsCompleted: 1, updatedScreens: noted })];
    await page.waitForFunction(() => (window.fixtureData.wb || []).filter(it => it.type === 'arrow').length === 3, null, { timeout: 20000 })
      .catch(async () => assert.fail('three notes get three lines: ' + JSON.stringify((await board()).wb.map(it => it.type))));
    await wait(900);   // the enter animation scales a new item while it runs
    const drawn = await page.evaluate(() => {
      const d = window.fixtureData, wb = d.wb;
      const frame = d.nodes.filter(n => n.kind === 'prototype').pop();
      const notes = wb.filter(it => it.type === 'sticky'), boxes = wb.filter(it => it.type === 'shape'), lines = wb.filter(it => it.type === 'arrow');
      const f = document.querySelector('iframe[data-prototype-id="' + frame.id + '"]');
      const fr = f.getBoundingClientRect(), k = fr.width / f.offsetWidth;
      const off = (id, sel) => {
        const b = document.querySelector('[data-wb-id="' + id + '"]').getBoundingClientRect(), e = f.contentDocument.querySelector(sel).getBoundingClientRect();
        return Math.max(Math.abs(b.left - (fr.left + e.left * k)), Math.abs(b.top - (fr.top + e.top * k)), Math.abs(b.right - (fr.left + e.right * k)), Math.abs(b.bottom - (fr.top + e.bottom * k)));
      };
      const mid = (it) => it.y + it.h / 2;
      const boxOf = (line) => boxes.find(b => line.startBind && line.startBind.id === b.id), noteOf = (line) => notes.find(n => n.id === line.endBind.id);
      return {
        frame, counts: [notes.length, boxes.length, lines.length],
        bound: wb.every(it => it.sec && it.sec.sectionId === frame.sec.sectionId),
        beside: notes.every(n => n.x >= frame.x + frame.w + 40),
        apart: notes.slice().sort((a, b) => a.y - b.y).every((n, i, all) => !i || all[i - 1].y + all[i - 1].h <= n.y),
        tall: notes.find(n => n.text.length > 100).h > notes.find(n => n.text.length < 40).h,
        off: boxes.map(b => off(b.id, lines.find(l => l.startBind && l.startBind.id === b.id).endBind.id === notes.find(n => /role is now/.test(n.text)).id ? '#role' : '#tab-b')),
        straight: lines.every(l => { const p = wbArrowPoly(l); for (let i = 0; i + 3 < p.length; i += 2) if (Math.abs(p[i] - p[i + 2]) > 0.5 && Math.abs(p[i + 1] - p[i + 3]) > 0.5) return false; return true; }),
        ordered: lines.filter(boxOf).sort((a, b) => mid(boxOf(a)) - mid(boxOf(b))).every((l, i, all) => !i || noteOf(all[i - 1]).y < noteOf(l).y),
        ends: lines.every(l => { const n = noteOf(l); return l.x2 === n.x && l.y2 > n.y && l.y2 < n.y + n.h; }),
        noBox: lines.filter(l => !boxOf(l)).map(l => l.x1 === frame.x + frame.w),
        drawn: document.querySelectorAll('.workflow-wb-layer [data-wb-id^="wpn"], .workflow-wb-layer [data-wb-id^="wpb"], .workflow-wb-layer [data-wb-id^="wpl"]').length,
      };
    });
    if (process.env.WOVEN_QA_OUTPUT) { await page.setViewportSize({ width: 1900, height: 1700 }); await wait(500); await page.screenshot({ path: process.env.WOVEN_QA_OUTPUT.replace(/\.png$/, '-notes.png'), clip: { x: 600, y: 820, width: 700, height: 420 } }); }
    assert.deepEqual(drawn.counts, [3, 2, 3], 'a post-it and a line per note, a box per element found');
    assert.ok(drawn.frame.lockedState.pathname === '/source/sample/orders.html' && drawn.frame.pinLabel, 'a screen with notes gets its own frame');
    assert.ok(drawn.bound, 'every item is bound to the section');
    assert.ok(drawn.beside && drawn.apart && drawn.tall, 'post-its sit beside the frame, sized to their text, none on another: ' + JSON.stringify(drawn));
    assert.ok(drawn.off.every(px => px < 8), 'each box is on its element: ' + JSON.stringify(drawn.off));
    assert.ok(drawn.straight, 'no line has a diagonal run');
    assert.ok(drawn.ordered && drawn.ends, 'post-its follow the order of their boxes and each line ends on its post-it');
    assert.deepEqual(drawn.noBox, [true], 'a note whose element is not there keeps its post-it, with a line from the frame edge');
    assert.equal(drawn.drawn, 8, 'the whiteboard items are drawn');

    // 7b. A later turn changes the same screen: its earlier frame leaves
    // with its post-its, boxes and lines and its emptied section, and the
    // screen comes back once, in the new turn's section, with the new notes.
    const prior = await page.evaluate(() => {
      const d = window.fixtureData, frame = d.nodes.filter(n => n.kind === 'prototype').pop();
      return { frame: frame.id, section: frame.sec.sectionId, wb: d.wb.map(it => it.id), nodes: d.nodes.length };
    });
    const renoted = [Object.assign({}, ordersState, { notes: [{ sel: '#role', text: 'Only a manager may open this view.' }] })];
    runs = [base, fresh('run-5b', {})];
    await wait(1800);
    runs = [base, fresh('run-5b', { title: 'Lock the role', turnDone: true, turnsCompleted: 1, updatedScreens: renoted })];
    await page.waitForFunction((id) => !window.fixtureData.nodes.some(n => n.id === id)
      && (window.fixtureData.wb || []).filter(it => it.type === 'arrow').length === 1, prior.frame, { timeout: 20000 })
      .catch(async () => assert.fail('the older frame is replaced: ' + JSON.stringify((await board()).wb.map(it => it.type))));
    const swapped = await page.evaluate((prior) => {
      const d = window.fixtureData, frame = d.nodes.filter(n => n.kind === 'prototype').pop();
      return {
        gone: !d.nodes.some(n => n.id === prior.frame || n.id === prior.section) && !d.wb.some(it => prior.wb.includes(it.id)),
        nodes: d.nodes.length, section: frame.sec.sectionId,
        notes: d.wb.filter(it => it.type === 'sticky').map(it => it.text),
        types: d.wb.map(it => it.type).sort(),
      };
    }, prior);
    assert.ok(swapped.gone, 'the older frame, its section and its notes are gone');
    assert.equal(swapped.nodes, prior.nodes, 'one section and one frame took their place');
    assert.notEqual(swapped.section, prior.section);
    assert.deepEqual(swapped.notes, ['Only a manager may open this view.']);
    assert.deepEqual(swapped.types, ['arrow', 'shape', 'sticky']);

    // 7c. Deleting the section takes everything in it: the frame, the
    // post-it, the box and the line (a line has no x / w of its own).
    await wait(900);
    const fading = await page.evaluate((id) => {
      const el = document.querySelector('.workflow-canvas [data-node-id="' + id + '"]');
      const key = Object.keys(el).find(k => k.startsWith('__reactFiber$'));
      // The contents leave WITH the section, in the same beat: each one drawn
      // on the canvas carries the exit class as soon as the section does.
      const exiting = () => {
        const d = window.fixtureData;
        const inside = d.nodes.filter(n => n.sec && n.sec.sectionId === id).map(n => '.workflow-canvas [data-node-id="' + n.id + '"]')
          .concat(d.wb.filter(it => it.sec && it.sec.sectionId === id).map(it => '.workflow-wb-layer [data-wb-id="' + it.id + '"]'));
        const drawn = inside.map(sel => document.querySelector(sel)).filter(Boolean);
        return { section: el.classList.contains('wf-exit'), drawn: drawn.length, exiting: drawn.filter(c => c.classList.contains('wf-exit')).length };
      };
      for (let f = el[key]; f; f = f.return) {
        const p = f.memoizedProps;
        if (p && typeof p.onRemove === 'function') { p.onRemove(id); return exiting(); }
        if (p && typeof p.onDelete === 'function') { p.onDelete(id); return exiting(); }
      }
      throw new Error('no remove handler on the section');
    }, swapped.section);
    assert.ok(fading.section && fading.drawn >= 4 && fading.exiting === fading.drawn,
      'the section and everything in it fade out together: ' + JSON.stringify(fading));
    await page.waitForFunction((id) => !window.fixtureData.nodes.some(n => n.id === id), swapped.section, { timeout: 5000 });
    const left = await page.evaluate(() => window.fixtureData.wb.filter(it => /^wp[nbl]/.test(it.id)).map(it => it.type));
    assert.deepEqual(left, [], 'a deleted section takes its lines, boxes and post-its');

    // 7d. Flow: the screens are laid out one column per step, and each way
    // out gets a box on the element pressed and an arrow to the screen it
    // opens. Arrows run only in the gaps between frames and above them.
    await page.evaluate(() => saveCanvasPost({ on: true, flow: true }));
    assert.equal(await page.evaluate(() => canvasNotesWanted()), 'flow', 'the next message asks for the flow');
    files.set('source/sample/cart.html', doc('<h1>Cart</h1><button id="checkout">Check out</button><p><a id="home-link" href="index.html">Home</a></p>'));
    files.set('source/sample/done.html', doc('<h1>Thanks</h1><p style="margin-top:220px"><button id="again">Shop again</button></p>'));
    const flowed = [
      { page: 'source/sample/cart.html', label: 'Cart', flow: [{ sel: '#checkout', to: 1, text: 'Check out' }, { sel: '#home-link', to: 2, text: 'Home' }] },
      { page: 'source/sample/done.html', label: 'Thanks', flow: [{ sel: '#again', to: 0, text: 'Shop again' }] },
      { page: 'source/sample/index.html', label: 'Home, unchanged' },
    ];
    runs = [base, fresh('run-7', {})];
    await wait(1800);
    runs = [base, fresh('run-7', { title: 'Checkout flow', turnDone: true, turnsCompleted: 1, updatedScreens: flowed })];
    await page.waitForFunction(() => (window.fixtureData.wb || []).filter(it => /^wfl/.test(it.id)).length === 3, null, { timeout: 25000 })
      .catch(async () => assert.fail('three ways out get three arrows: ' + JSON.stringify((await board()).wb.map(it => it.id))));
    await wait(900);
    const flow = await page.evaluate(() => {
      const d = window.fixtureData;
      const frames = d.nodes.filter(n => n.kind === 'prototype' && /cart|done|index/.test((n.lockedState || {}).pathname || '') && n.sec && /^Updated screens: Checkout flow/.test((d.nodes.find(s => s.id === n.sec.sectionId) || {}).title || ''));
      const at = (name) => frames.find(f => f.lockedState.pathname.endsWith('/' + name + '.html'));
      const lines = d.wb.filter(it => /^wfl/.test(it.id)), boxes = d.wb.filter(it => /^wfb/.test(it.id));
      const inside = (x, y, f) => x > f.x + 1 && x < f.x + f.w - 1 && y > f.y + 1 && y < f.y + f.h - 1;
      const crosses = (l) => {
        const p = wbArrowPoly(l);
        for (let i = 2; i + 3 < p.length; i += 2) {   // the first run leaves the source frame
          for (let t = 0.05; t < 1; t += 0.05) {
            const x = p[i] + (p[i + 2] - p[i]) * t, y = p[i + 1] + (p[i + 3] - p[i + 1]) * t;
            if (frames.some(f => inside(x, y, f))) return true;
          }
        }
        return false;
      };
      const f = document.querySelector('iframe[data-prototype-id="' + at('cart').id + '"]');
      const fr = f.getBoundingClientRect(), k = fr.width / f.offsetWidth, e = f.contentDocument.querySelector('#checkout').getBoundingClientRect();
      const b = document.querySelector('[data-wb-id="' + lines.find(l => l.labels[0].text === 'Check out').startBind.id + '"]').getBoundingClientRect();
      return {
        frames: frames.length,
        columns: [at('cart').x < at('done').x, at('done').x === at('index').x, at('done').y !== at('index').y],
        counts: [lines.length, boxes.length],
        labels: lines.map(l => (l.labels[0] || {}).text).sort(),
        ends: lines.map(l => { const t = d.nodes.find(n => n.id === l.endBind.id); return l.x2 === t.x && l.y2 > t.y && l.y2 < t.y + t.h; }),
        targets: lines.map(l => (d.nodes.find(n => n.id === l.endBind.id).lockedState.pathname.match(/(\w+)\.html/) || [])[1]).sort(),
        straight: lines.every(l => { const p = wbArrowPoly(l); for (let i = 0; i + 3 < p.length; i += 2) if (Math.abs(p[i] - p[i + 2]) > 0.5 && Math.abs(p[i + 1] - p[i + 3]) > 0.5) return false; return true; }),
        clear: lines.filter(crosses).map(l => l.labels[0].text),
        bound: [...lines, ...boxes].every(it => it.sec && it.sec.sectionId === at('cart').sec.sectionId),
        box: Math.max(Math.abs(b.left - (fr.left + e.left * k)), Math.abs(b.top - (fr.top + e.top * k))),
      };
    });
    if (process.env.WOVEN_QA_OUTPUT) await page.screenshot({ path: process.env.WOVEN_QA_OUTPUT.replace(/\.png$/, '-flow.png') });
    assert.equal(flow.frames, 3, 'every screen of the flow gets its own frame, the unchanged home page too');
    assert.deepEqual(flow.columns, [true, true, true], 'one column per step, the two screens of step two stacked');
    assert.deepEqual(flow.counts, [3, 3], 'an arrow per way out, a box per element found');
    assert.deepEqual(flow.labels, ['Check out', 'Home', 'Shop again']);
    assert.deepEqual(flow.targets, ['cart', 'done', 'index']);
    assert.ok(flow.ends.every(Boolean), 'each arrow ends on the left edge of the screen it opens');
    assert.ok(flow.straight, 'no arrow has a diagonal run');
    assert.deepEqual(flow.clear, [], 'no arrow runs over a frame after it leaves its own');
    assert.ok(flow.bound, 'arrows and boxes are bound to the section');
    assert.ok(flow.box < 8, 'the box is on the pressed element: ' + flow.box);

    // 8. Canvas post-update off: nothing is added, and Annotate and Flow go off with it.
    await page.evaluate(() => saveCanvasPost({ on: false, annotate: true, flow: true }));
    assert.deepEqual(await page.evaluate(() => loadCanvasPost()), { on: false, annotate: false, flow: false });
    const before = (await board()).nodes.length;
    files.set('source/sample/faq.html', doc('<h1>FAQ</h1>'));
    runs = [base, fresh('run-6', {})];
    await wait(1800);
    runs = [base, fresh('run-6', { turnDone: true, turnsCompleted: 1, updatedScreens: [{ page: 'source/sample/faq.html', label: 'FAQ' }] })];
    await wait(4000);
    assert.equal((await board()).nodes.length, before, 'with Canvas post-update off a turn adds nothing');

    // 9. The rows of the checks menu: Annotate and Flow cannot be ticked while
    // Canvas post-update is off, and ticking a row saves it.
    const rows = await page.evaluate(async () => {
      const host = document.body.appendChild(document.createElement('div'));
      ReactDOM.createRoot(host).render(html`<${CanvasPostMenuRows}/>`);
      const tick = () => new Promise(r => setTimeout(r, 80));
      await tick();
      const read = () => [...host.querySelectorAll('button')].map(b => b.textContent.trim().split('\n')[0].trim().slice(0, 18) + ':' + b.getAttribute('aria-checked') + ':' + b.disabled);
      const off = read();
      host.querySelectorAll('button')[0].click(); await tick();
      host.querySelectorAll('button')[1].click(); await tick();
      const out = { off, on: read(), saved: loadCanvasPost(), wanted: canvasNotesWanted() };
      host.remove();
      return out;
    });
    assert.deepEqual(rows.off.map(r => r.split(':').slice(1).join(':')), ['false:false', 'false:true', 'false:true'], 'Annotate and Flow are disabled while Canvas post-update is off: ' + JSON.stringify(rows.off));
    assert.deepEqual(rows.on.map(r => r.split(':').slice(1).join(':')), ['true:false', 'true:false', 'false:false']);
    assert.ok(/^Canvas post-update/.test(rows.off[0]) && /^Annotate/.test(rows.off[1]) && /^Flow/.test(rows.off[2]), JSON.stringify(rows.off));
    assert.deepEqual([rows.saved, rows.wanted], [{ on: true, annotate: true, flow: false }, 'notes'], 'the next message asks for notes');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('updated screens: ok');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
