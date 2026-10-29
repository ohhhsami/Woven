/* The canvas search palette against an isolated fixture (the real
   WorkflowSearchPalette, no daemon). Tabs run Navigation, Agent chats, then
   Canvas text & nodes. Navigation lists only sections; the canvas tab finds
   whiteboard text, nodes (by title, kind or body) and offers Add rows, and
   never repeats a section. The preview drops the canvas tab: a request for it
   lands on Navigation and Tab cycles the two that are left. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function SearchPaletteHarness() {
  const [p, setP] = useState({ open: false, tab: "nav", preview: false });
  window.__pal = (next) => setP(s => ({ ...s, ...next }));
  window.__picked = window.__picked || [];
  const nodes = [
    { id: "s1", kind: "section", title: "Checkout flow" },
    { id: "s2", kind: "section", title: "Onboarding" },
    { id: "n1", kind: "prompt", title: "Hero brief", text: "A calm checkout hero" },
    { id: "n2", kind: "agent", title: "Builder" },
  ];
  const wb = [{ id: "w1", type: "sticky", text: "checkout copy needs work" }];
  return html\`<\${WorkflowSearchPalette}
    open=\${p.open} initialTab=\${p.tab} preview=\${p.preview}
    onClose=\${() => setP(s => ({ ...s, open: false }))}
    nodes=\${nodes} wb=\${wb}
    onFocusNode=\${(id) => window.__picked.push("node:" + id)}
    onFocusWb=\${(it) => window.__picked.push("wb:" + it.id)}
    onAddNode=\${(kind) => window.__picked.push("add:" + kind)}
    onOpenRun=\${() => {}}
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

    // 1. Canvas: Navigation, Agent chats, Canvas text & nodes - in that order.
    await page.evaluate(() => window.__pal({ open: true, tab: 'nav', preview: false }));
    await page.locator('.wf-pal').waitFor();
    assert.deepEqual(await tabs(), ['Navigation', 'Agent chats', 'Canvas text & nodes']);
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

    // 4. Tab cycles Navigation -> Agent chats -> Canvas text & nodes -> Navigation.
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Navigation');
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Agent chats');
    await page.locator('.wf-pal-input').press('Shift+Tab');
    assert.equal(await activeTab(), 'Navigation');
    await page.keyboard.press('Escape');

    // 5. The preview: no canvas tab; asking for it (Cmd+F) lands on Navigation.
    await page.evaluate(() => window.__pal({ open: true, tab: 'canvas', preview: true }));
    await page.locator('.wf-pal').waitFor();
    assert.deepEqual(await tabs(), ['Navigation', 'Agent chats']);
    assert.equal(await activeTab(), 'Navigation');
    assert.deepEqual(await kinds(), ['nav', 'nav']);
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Agent chats');
    await page.locator('.wf-pal-input').press('Tab');
    assert.equal(await activeTab(), 'Navigation');

    assert.deepEqual(errors, []);
    console.log('PASS test-search-palette');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
