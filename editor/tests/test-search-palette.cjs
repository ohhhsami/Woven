/* The canvas search palette against an isolated fixture (the real
   WorkflowSearchPalette, no daemon). Tabs run Navigation, Agent chats, Pages,
   then Canvas text & nodes. Navigation lists only sections; the canvas tab
   finds whiteboard text, nodes (by title, kind or body) and offers Add rows,
   and never repeats a section. Pages searches the prototype's files the way
   edit mode's Find does, reading each file once per open: a page hit opens
   that page with the match to flash, a script hit the page that loads it, a
   script no page loads its source. The preview drops the canvas tab: a
   request for it lands on Pages and Tab cycles the three that are left. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const FILES = {
  'source/demo/index.html': '<!doctype html><html><head><title>Demo</title></head><body>\n<h1 class="hero-title">Checkout today</h1>\n<p>Plain words</p>\n<script src="app.js"></script>\n</body></html>',
  'source/demo/app.js': 'const label = "Checkout later";\n',
  'source/demo/orphan.js': 'const unused = "checkout orphan";\n',
};
const reads = {};
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  const json = (o) => { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(o)); };
  if (u.pathname === '/__list_files') return json({ files: Object.keys(FILES).map(p => ({ path: p, size: FILES[p].length })) });
  if (u.pathname === '/__edit_source') { const p = u.searchParams.get('path'); reads[p] = (reads[p] || 0) + 1; return json({ html: FILES[p], version: 'v1' }); }
  const file = decodeURIComponent(u.pathname.slice(1));
  if (FILES[file]) { reads[file] = (reads[file] || 0) + 1; res.setHeader('content-type', 'text/javascript'); return res.end(FILES[file]); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function SearchPaletteHarness() {
  const [p, setP] = useState({ open: false, tab: "nav", preview: false });
  window.__pal = (next) => setP(s => ({ ...s, ...next }));
  window.__picked = window.__picked || [];
  window.__opened = window.__opened || [];
  const nodes = [
    { id: "s1", kind: "section", title: "Checkout flow" },
    { id: "s2", kind: "section", title: "Onboarding" },
    { id: "n1", kind: "prompt", title: "Hero brief", text: "A calm checkout hero" },
    { id: "n2", kind: "agent", title: "Builder" },
  ];
  const wb = [{ id: "w1", type: "sticky", text: "checkout copy needs work" }];
  return html\`<\${WorkflowSearchPalette}
    open=\${p.open} initialTab=\${p.tab} preview=\${p.preview} pagesRoot="source/demo"
    onClose=\${() => setP(s => ({ ...s, open: false }))}
    nodes=\${nodes} wb=\${wb}
    onFocusNode=\${(id) => window.__picked.push("node:" + id)}
    onFocusWb=\${(it) => window.__picked.push("wb:" + it.id)}
    onAddNode=\${(kind) => window.__picked.push("add:" + kind)}
    onOpenRun=\${() => {}}
    onOpenPage=\${(path, focus, kind) => window.__opened.push({ path, focus, kind: kind || null })}
  />\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    await page.evaluate(() => localStorage.clear());
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${SearchPaletteHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.waitForFunction(() => typeof window.__pal === 'function');

    const tabs = () => page.locator('.wf-pal-tab').allTextContents();
    const activeTab = () => page.locator('.wf-pal-tab[data-active="true"]').textContent();
    const kinds = () => page.locator('.wf-pal-row').evaluateAll(els => els.map(e => e.dataset.kind));
    const type = async (text) => { await page.locator('.wf-pal-input').fill(text); await page.waitForTimeout(50); };
    // A Pages search has landed: no spinner, and the rows are on screen.
    const settled = () => page.waitForFunction(() => !document.querySelector('.wf-pal-spinner') && document.querySelectorAll('.wf-pal-row').length > 0);

    // 1. Canvas: Navigation, Agent chats, Canvas text & nodes - in that order.
    await page.evaluate(() => window.__pal({ open: true, tab: 'nav', preview: false }));
    await page.locator('.wf-pal').waitFor();
    assert.deepEqual(await tabs(), ['Navigation', 'Agent chats', 'Pages', 'Canvas text & nodes']);
    assert.equal(await activeTab(), 'Navigation');

    // 2. Navigation lists sections only, and filters them.
    assert.deepEqual(await kinds(), ['nav', 'nav']);
    await type('check');
    assert.deepEqual(await kinds(), ['nav']);
    await page.keyboard.press('Enter');
    assert.deepEqual(await page.evaluate(() => window.__picked.splice(0)), ['node:s1']);

    // 3. The canvas tab: whiteboard text, then nodes (a body match counts),
    //    then Add rows; the sections stay on Navigation.
    await page.evaluate(() => window.__pal({ open: true, tab: 'canvas' }));
    await page.locator('.wf-pal').waitFor();
    assert.equal(await activeTab(), 'Canvas text & nodes');
    assert.deepEqual(await kinds(), ['node', 'node'], 'empty query lists the nodes, no sections');
    await type('checkout');
    assert.deepEqual(await kinds(), ['wb', 'node']);
    await type('agent');
    const k = await kinds();
    assert.equal(k[0], 'node');
    assert.ok(k.includes('add'), 'Add rows show for a kind');

    // 4. Tab cycles round: Canvas text & nodes -> Navigation -> Agent chats.
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Navigation');
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Agent chats');
    await page.locator('.wf-pal-input').press('Shift+Tab');
    assert.equal(await activeTab(), 'Navigation');
    await page.keyboard.press('Escape');

    // 5. Pages: one header per file (pages first), its matches beneath.
    await page.evaluate(() => window.__pal({ open: true, tab: 'pages' }));
    await page.locator('.wf-pal').waitFor();
    assert.equal(await activeTab(), 'Pages');
    await type('checko');
    await page.waitForFunction(() => document.querySelectorAll('.wf-pal-row').length === 6);
    await type('checkout');
    await settled();
    assert.deepEqual(await kinds(), ['page', 'hit', 'page', 'hit', 'page', 'hit']);
    const labels = await page.locator('.wf-pal-row[data-kind="page"] .wf-pal-row-label').allTextContents();
    const metas = await page.locator('.wf-pal-row[data-kind="page"] .wf-pal-row-meta').allTextContents();
    assert.deepEqual(labels, ['index.html', 'app.js', 'orphan.js']);
    assert.deepEqual(metas, ['1 match', '1 match · on index.html', '1 match · source']);
    assert.deepEqual(reads, { 'source/demo/index.html': 1, 'source/demo/app.js': 1, 'source/demo/orphan.js': 1 }, 'each file read once per open');

    // 6. Picks: the page itself; the page that loads the script; the source.
    await page.keyboard.press('Enter');
    let opened = await page.evaluate(() => window.__opened.splice(0));
    assert.equal(opened.length, 1);
    assert.equal(opened[0].path, 'source/demo/index.html');
    assert.equal(opened[0].focus.find.query, 'checkout');
    assert.equal(opened[0].focus.find.tag.tag, 'h1');
    // The viewer places the match the way edit mode's Find does.
    const placed = await page.evaluate((focus) => {
      const h = document.createElement('h1'); h.className = 'hero-title'; h.textContent = 'Checkout today';
      const decoy = document.createElement('p'); decoy.textContent = 'checkout elsewhere';
      document.body.append(decoy, h);
      const el = protoFocusTarget(document, focus);
      const ok = el === h;
      h.remove(); decoy.remove();
      return ok;
    }, opened[0].focus);
    assert.ok(placed, 'protoFocusTarget finds the matched element');
    for (const [i, want] of [[3, { path: 'source/demo/index.html', kind: null }], [5, { path: 'source/demo/orphan.js', kind: 'code' }]]) {
      await page.evaluate(() => window.__pal({ open: true, tab: 'pages' }));
      await type('checkout');
      await settled();
      await page.locator('.wf-pal-row').nth(i).click();
      opened = await page.evaluate(() => window.__opened.splice(0));
      assert.equal(opened[0].path, want.path);
      assert.equal(opened[0].kind, want.kind);
      if (want.kind === 'code') assert.equal(opened[0].focus, null);
      else assert.equal(opened[0].focus.find.hit.match, 'Checkout');
    }

    // 7. The preview: no canvas tab; asking for it (Cmd+F) lands on Pages.
    await page.evaluate(() => window.__pal({ open: true, tab: 'canvas', preview: true }));
    await page.locator('.wf-pal').waitFor();
    assert.deepEqual(await tabs(), ['Navigation', 'Agent chats', 'Pages']);
    assert.equal(await activeTab(), 'Pages');
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Navigation');
    assert.deepEqual(await kinds(), ['nav', 'nav']);
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Agent chats');

    assert.deepEqual(errors, []);
    console.log('PASS test-search-palette');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
