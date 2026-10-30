/* App node opened as a Preview tab: the node's own iframe moves into the tab,
   the panels dock (top row + side columns) and "Back to node" returns it.
   The native editors (Vector, Composer) portal their UI into the tab instead;
   Vector also draws and deletes a shape there. Each node is renamed first
   (double-click the title) and the tab carries the new name. In-memory
   fixture server: no running daemon, no project writes. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.resolve(__dirname, '../..');
const output = process.env.WOVEN_QA_OUTPUT || '/tmp/woven-preview-tab';
const app = fs.readFileSync(path.join(root, 'editor/app.js'), 'utf8');
const registry = app.slice(app.indexOf('const APP_NODE_TOOLS = {'), app.indexOf('// Normalize a resolved asset input', app.indexOf('const APP_NODE_TOOLS = {')));
const NATIVE = { 'vector-editor': 'vector', composer: 'composer' };
const kinds = [...registry.matchAll(/^  "([a-z0-9-]+)": \{/gm)].map(m => m[1]).concat('spline-3d', ...Object.keys(NATIVE));
const only = process.env.KINDS ? process.env.KINDS.split(',') : null;
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://fixture');
  if (url.pathname === '/fixture') { res.setHeader('Content-Type', 'text/html'); return res.end('<!doctype html><div id="root"></div>'); }
  if (url.pathname.startsWith('/__')) { res.setHeader('Content-Type', 'application/json'); return res.end('{}'); }
  const file = path.resolve(root, '.' + url.pathname);
  if (!file.startsWith(root + '/') || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end(); }
  res.setHeader('Content-Type', ({ '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.json': 'application/json' })[path.extname(file)] || 'application/octet-stream');
  res.end(fs.readFileSync(file));
});
async function boot(page, base) {
  await page.goto(base + '/fixture?view=workflow');
  for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
  await page.addStyleTag({ path: path.join(root, 'editor/styles.css') });
  await page.addStyleTag({ path: path.join(root, 'editor/tools/_shared/node-controls.css') });
  for (const name of ['tools/_shared/node-controls.js', 'tools/_shared/interaction.js', 'edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, 'editor', name) });
  await page.evaluate(() => { localStorage.clear(); window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [] }; });
  const src = app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', 'window.fixtureRoot = createRoot(document.getElementById("root"));');
  await page.addScriptTag({ content: src + `
  function TabFixture({ kind }) {
    const [node, setNode] = useState({ id: 'app1', kind, x: 20, y: 20, w: 600, h: 420 });
    const change = useCallback(p => setNode(n => ({ ...n, ...p })), []);
    const noop = useCallback(() => {}, []), empty = useMemo(() => [], []);
    const report = useCallback((id, lay) => { window.appLayout = lay; }, []);
    window.fixtureNode = node;
    const Node = { 'spline-3d': WorkflowSpline3DNode, 'vector-editor': WorkflowVectorEditorNode, composer: WorkflowComposerNode }[kind] || WorkflowDrivenToolNode;
    return html\`<div style=\${{ position: 'fixed', inset: 0 }} data-input-surface="main" onPointerDownCapture=\${e => wfClaimSurface('main', e)}>
      <div style=\${{ position: 'absolute', left: 0, top: 0, width: '640px', bottom: 0, overflow: 'hidden' }}>
        <\${Node} node=\${node} zoom=\${1} selected=\${false} lodVisible=\${true} onSelect=\${noop} onDeselect=\${noop}
          onChange=\${change} onMove=\${noop} onResize=\${noop} onRemove=\${noop} onStartEdge=\${noop} onBakeAutoCreateOutput=\${noop}
          reportAppNodeLayout=\${report} reportLayerGeom=\${noop} allNodes=\${empty} allEdges=\${empty}/>
      </div>
      <div className="workflow-body" data-view="proto" style=\${{ position: 'absolute', left: '640px', top: 0, right: 0, bottom: 0, display: 'grid', gridTemplateColumns: '0 0 0 1fr', gridTemplateRows: '100%' }}>
        <\${WorkflowProtoViewer} active=\${true} onActivePathChange=\${noop}/>
      </div>
    </div>\`;
  }
  window.mountTab = kind => fixtureRoot.render(html\`<\${TabFixture} key=\${kind} kind=\${kind}/>\`);
  ` });
}
const near = (a, b, msg) => assert.ok(Math.abs(a - b) <= 2, msg + ' (' + a + ' vs ' + b + ')');
// Double-click the bar name, type, Enter: node.title and the bar update;
// Escape leaves the name alone; an empty name falls back to the tool label.
async function rename(page, node, kind, name) {
  const label = node.locator('.workflow-node-bar .workflow-node-label');
  const fallback = await label.textContent();
  await label.dblclick();
  const input = node.locator('.workflow-node-title-input');
  await input.fill('Scratch');
  await input.press('Escape');
  assert.equal(await page.evaluate(() => window.fixtureNode.title || null), null, kind + ': Escape keeps the old name');
  await label.dblclick();
  await input.fill('');
  await input.press('Enter');
  assert.equal(await label.textContent(), fallback, kind + ': empty name shows the tool label');
  await label.dblclick();
  await input.fill(name);
  assert.equal(await input.evaluate(el => getComputedStyle(el).textTransform), 'none', kind + ': the name shows as typed while editing');
  const bar = await node.locator('.workflow-node-bar').boundingBox();
  await page.screenshot({ path: path.join(output, kind + '-rename.png'), clip: { x: bar.x, y: bar.y, width: bar.width, height: bar.height + 40 } });
  await input.press('Enter');
  assert.equal(await page.evaluate(() => window.fixtureNode.title), name, kind + ': title saved on the node');
  assert.equal(await label.textContent(), name, kind + ': bar shows the new name');
}
async function placeholderFills(node, kind) {
  const r = await node.evaluate(el => ({ node: el.getBoundingClientRect().bottom, ph: el.querySelector('.workflow-apptool-intab').getBoundingClientRect().bottom }));
  near(r.ph, r.node, kind + ': placeholder fills the node to its bottom');
}
async function nativeTab(page, node, kind) {
  const pre = NATIVE[kind];
  await node.locator('.workflow-' + pre + '-body').waitFor({ state: 'attached' });
  await rename(page, node, kind, 'Hero ' + kind);
  await node.locator('button[aria-label="Open in a Preview tab"]').click();
  const ui = page.locator('.workflow-proto-apphost[data-active="true"] > .workflow-apptab-native');
  await ui.waitFor();
  assert.equal(await node.locator('.workflow-' + pre + '-body').count(), 0, kind + ': UI left the node');
  assert.ok(await node.locator('.workflow-apptool-intab').isVisible(), kind + ': node shows the placeholder');
  await placeholderFills(node, kind);
  assert.ok(!(await page.locator('.workflow-proto-apphost[data-active="true"] > .workflow-proto-empty').isVisible()), kind + ': host fallback hidden');
  assert.equal(await page.locator('.workflow-proto-tab.is-active .workflow-proto-tab-label').textContent(), 'Hero ' + kind, kind + ': tab label is the node name');
  await page.waitForTimeout(200);
  const g = await ui.evaluate((el, pre) => {
    const rect = n => { const r = n.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
    return { box: rect(el), top: rect(el.querySelector(':scope > .wn-toolbar')), left: rect(el.querySelector('.workflow-' + pre + '-left')),
      right: rect(el.querySelector('.workflow-' + pre + '-right')), mid: rect(el.querySelector('.workflow-' + pre + '-middle')) };
  }, pre);
  near(g.top.l, g.box.l, kind + ': toolbar starts at the left edge'); near(g.top.r, g.box.r, kind + ': toolbar spans the width'); near(g.top.t, g.box.t, kind + ': toolbar at the top');
  near(g.left.l, g.box.l, kind + ': left column at the left edge'); near(g.left.t, g.top.b, kind + ': left column under the toolbar'); near(g.left.b, g.box.b, kind + ': left column full height');
  near(g.right.r, g.box.r, kind + ': right column at the right edge'); near(g.right.t, g.top.b, kind + ': right column under the toolbar'); near(g.right.b, g.box.b, kind + ': right column full height');
  near(g.mid.l, g.left.r, kind + ': stage meets the left column'); near(g.mid.r, g.right.l, kind + ': stage meets the right column');
  near(g.mid.t, g.top.b, kind + ': stage meets the toolbar'); near(g.mid.b, g.box.b, kind + ': stage reaches the bottom');
  const lines = await ui.evaluate((el, pre) => ['left', 'right'].map(side => {
    const first = el.querySelector('.workflow-' + pre + '-' + side + ' [class$="-section"]');
    return first ? getComputedStyle(first).borderTopWidth : '0px';
  }), pre);
  assert.deepEqual(lines, ['0px', '0px'], kind + ': no divider doubles the toolbar border');
  if (kind === 'vector-editor') {
    assert.deepEqual(await page.evaluate(() => window.appLayout), { panelL: 0, panelR: 0, panelT: 0, panelB: 0 }, kind + ': canvas anchors dropped while in the tab');
    await ui.locator('button[aria-label="Rectangle"]').click();
    const s = await ui.locator('svg.workflow-vector-stage').boundingBox();
    await page.mouse.move(s.x + s.width * 0.3, s.y + s.height * 0.3);
    await page.mouse.down();
    await page.mouse.move(s.x + s.width * 0.5, s.y + s.height * 0.5, { steps: 6 });
    await page.mouse.up();
    await page.waitForTimeout(150);
    const shapes = await page.evaluate(() => (window.fixtureNode.shapes || []).length);
    assert.equal(shapes, 1, kind + ': drew a rectangle in the tab');
    assert.equal(await ui.locator('.workflow-vector-layer-row').count(), 1, kind + ': layer row shows in the docked panel');
    await page.keyboard.press('Delete');
    await page.waitForTimeout(150);
    assert.equal(await page.evaluate(() => (window.fixtureNode.shapes || []).length), 0, kind + ': Delete in the tab removed the shape');
  }
  await page.screenshot({ path: path.join(output, kind + '.png') });
  await node.locator('.workflow-apptool-intab button', { hasText: 'Back to node' }).click();
  await node.locator('.workflow-' + pre + '-body').waitFor({ state: 'attached' });
  assert.equal(await page.locator('.workflow-proto-apphost').count(), 0, kind + ': tab closed');
  console.log('PASS ' + kind + ': UI docked in the tab (toolbar row + side columns)' + (kind === 'vector-editor' ? ', drew and deleted a shape there' : '') + ', back to node');
}
(async () => {
  fs.mkdirSync(output, { recursive: true });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch({ headless: true, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    const page = await browser.newPage({ viewport: { width: 1640, height: 960 }, reducedMotion: 'reduce' });
    await boot(page, base);
    for (const kind of kinds.filter(k => !only || only.includes(k))) {
      await page.evaluate(k => { localStorage.clear(); window.appLayout = undefined; window.mountTab(k); }, kind);
      const node = page.locator('[data-node-id="app1"]');
      if (NATIVE[kind]) { await nativeTab(page, node, kind); continue; }
      await node.locator(':scope > iframe').waitFor({ state: 'attached' });
      await rename(page, node, kind, 'Hero ' + kind);
      await node.locator('button[aria-label="Open in a Preview tab"]').click();
      const host = page.locator('.workflow-proto-apphost[data-active="true"]');
      await host.locator('iframe').waitFor({ state: 'attached' });
      assert.equal(await node.locator(':scope > iframe').count(), 0, kind + ': iframe left the node');
      assert.ok(await node.locator('.workflow-apptool-intab').isVisible(), kind + ': node shows the placeholder');
      await placeholderFills(node, kind);
      assert.equal(await page.locator('.workflow-proto-tab.is-active .workflow-proto-tab-label').textContent(), 'Hero ' + kind, kind + ': tab label is the node name');
      const frame = page.frameLocator('.workflow-proto-apphost[data-active="true"] iframe');
      const tool = await page.evaluate(k => k === 'spline-3d' ? SPLINE_TOOL_SRC : APP_NODE_TOOLS[k].tool, kind);
      const docked = /data-float-panel=/.test(fs.readFileSync(path.join(root, tool), 'utf8'));
      if (docked) {
        await frame.locator('body.detached-panels.wv-tab-panels').waitFor({ state: 'attached', timeout: 15000 });
        await page.waitForTimeout(400);
        const g = await frame.locator('body').evaluate(() => {
          const rect = el => { const r = el.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
          const pick = side => [...document.querySelectorAll('[data-float-panel="' + side + '"]')].filter(el => getComputedStyle(el).display !== 'none').map(rect)[0] || null;
          return { w: innerWidth, h: innerHeight, top: pick('top'), left: pick('left'), right: pick('right'), core: rect(document.getElementById('coreCanvas')) };
        });
        const topB = g.top ? g.top.b : 0;
        if (g.top) { near(g.top.l, 0, kind + ': top bar starts at the left edge'); near(g.top.r, g.w, kind + ': top bar spans the width'); near(g.top.t, 0, kind + ': top bar at the top'); }
        if (g.left) { near(g.left.l, 0, kind + ': left column at the left edge'); near(g.left.t, topB, kind + ': left column under the top row'); near(g.left.b, g.h, kind + ': left column full height'); }
        if (g.right) { near(g.right.r, g.w, kind + ': right column at the right edge'); near(g.right.t, topB, kind + ': right column under the top row'); near(g.right.b, g.h, kind + ': right column full height'); }
        near(g.core.l, g.left ? g.left.r : 0, kind + ': canvas meets the left column');
        near(g.core.r, g.right ? g.right.l : g.w, kind + ': canvas meets the right column');
        near(g.core.t, topB, kind + ': canvas meets the top row');
        near(g.core.b, g.h, kind + ': canvas reaches the bottom');
      }
      assert.deepEqual(await page.evaluate(() => window.appLayout), { panelL: 0, panelR: 0, panelT: 0, panelB: 0 }, kind + ': canvas anchors dropped while in the tab');
      await page.screenshot({ path: path.join(output, kind + '.png') });
      await node.locator('.workflow-apptool-intab button', { hasText: 'Back to node' }).click();
      await node.locator(':scope > iframe').waitFor({ state: 'attached' });
      assert.equal(await page.locator('.workflow-proto-apphost').count(), 0, kind + ': tab closed');
      console.log('PASS ' + kind + (docked ? ': docked top row + side columns, back to node' : ': hosted in the tab (no floating panels), back to node'));
    }
  } finally { await browser.close(); server.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; server.close(); });
