/* The hover card over a queued message, against an isolated fixture (a full
   ChatDrawer, the run's queue served by a stub, every POST captured, no
   daemon). A queued row shows one truncated line; resting on it opens a card
   ABOVE the row with the whole text, a thumbnail per image and the names of
   its uploads and file references. Sweeping across a row opens nothing,
   leaving or pressing closes it, and an images-only message shows just its
   thumbnails. The row no longer carries a title (the tooltip system drops a
   labelled row's title anyway); its full text rides on aria-description.
   Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const HISTORY = [
  { seq: 0, type: 'user_message', data: { text: 'Make the header bigger.' } },
  { seq: 1, type: 'agent', data: { type: 'text_delta', delta: 'Done, the header is 64px now.' } },
];
const LONG = 'The spacing between the cards is too tight on the second screen.\n\nUse the same gap as the header row and check the footer links line up with the grid columns.';
const QUEUE = [
  { id: 'q1', text: LONG, send: LONG, meta: {
    attachments: [{ path: 'attachments/1-cards.png', name: 'cards.png' }, { path: 'attachments/2-footer.png', name: 'footer.png' }],
    uploads: [{ name: 'spec.pdf', path: 'source/uploads/spec.pdf' }],
    fileRefs: [{ path: 'source/demo/index.html', name: 'index.html', scope: 'project' }],
  } },
  { id: 'q2', text: '', send: '', meta: { attachments: [{ path: 'attachments/3-only.png', name: 'only.png' }] } },
];
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');
const posts = [];
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    // A queue mutation answers with the fixture queue unchanged, so the rows
    // stay put after the click that pulls one back into the composer.
    req.on('end', () => { posts.push({ path: u.pathname, body }); res.setHeader('content-type', 'application/json'); res.end(u.pathname === '/__run/run1/queue' ? JSON.stringify({ ok: true, queue: QUEUE }) : '{"ok":true}'); });
    return;
  }
  if (u.pathname.startsWith('/attachments/')) { res.setHeader('content-type', 'image/png'); return res.end(PNG); }
  if (u.pathname === '/__chat') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ events: HISTORY })); }
  if (u.pathname === '/__run/run1/queue') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ queue: QUEUE })); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatQueuePeekHarness() {
  const [run] = useState(() => ({ runId: 'run1', title: 'Fixture chat', historical: true }));
  return html\`<div style=\${{ width: '460px', height: '900px', display: 'flex', flexDirection: 'column' }}>
    <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true}
      onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${async () => run}/>
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1000, height: 950 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatQueuePeekHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    const rows = page.locator('.chat-composer-queue-item');
    await rows.nth(1).waitFor();
    const peek = page.locator('body > .chat-queue-peek');
    const body0 = rows.nth(0).locator('.chat-composer-queue-body');
    const body1 = rows.nth(1).locator('.chat-composer-queue-body');

    // 1. The row keeps its full text for screen readers, with no title of its own.
    assert.equal(await body0.getAttribute('title'), null, 'row has no title');
    assert.ok((await body0.getAttribute('aria-description')).includes('check the footer links'), 'full text on aria-description');

    // 2. Sweeping across a row opens nothing.
    await body0.hover();
    await page.locator('.chat-composer-textarea, textarea').first().hover();
    await page.waitForTimeout(400);
    assert.equal(await peek.count(), 0, 'no card after a sweep');

    // 3. Resting on it opens the card above the row with everything it carries.
    await body0.hover();
    await peek.waitFor();
    assert.equal(await peek.locator('.chat-queue-peek-text').textContent(), LONG.trim(), 'whole text, newlines kept');
    assert.equal(await peek.locator('.chat-queue-peek-images img').count(), 2, 'one thumbnail per image');
    assert.deepEqual(await peek.locator('.chat-queue-peek-files span').allTextContents(), ['spec.pdf', 'index.html'], 'upload and reference names');
    await page.waitForFunction(() => [...document.querySelectorAll('.chat-queue-peek-images img')].every(i => i.complete && i.naturalWidth > 0));
    const pr = await peek.boundingBox();
    const rr = await rows.nth(0).boundingBox();
    assert.ok(pr.y + pr.height <= rr.y, `card above the row (card bottom ${pr.y + pr.height}, row top ${rr.y})`);
    assert.ok(pr.x >= 0 && pr.x + pr.width <= 1000, 'card inside the viewport');
    const lines = await peek.locator('.chat-queue-peek-text').evaluate(el => Math.round(el.scrollHeight / parseFloat(getComputedStyle(el).lineHeight)));
    assert.ok(lines > 2, 'text wraps over several lines: ' + lines);
    if (shots) await page.screenshot({ path: path.join(shots, 'queue-peek.png') });

    // 4. Leaving closes it.
    await page.mouse.move(900, 20);
    await peek.waitFor({ state: 'detached' });

    // 5. Pressing the row closes it (the click pulls the message back to edit).
    await body0.hover();
    await peek.waitFor();
    await page.mouse.down();
    await peek.waitFor({ state: 'detached' });
    await page.mouse.up();

    // 6. An images-only message shows just its thumbnail.
    await page.mouse.move(900, 20);
    await rows.nth(0).waitFor();
    const last = rows.last().locator('.chat-composer-queue-body');
    await last.hover();
    await peek.waitFor();
    assert.equal(await peek.locator('.chat-queue-peek-text').count(), 0, 'no text block');
    assert.equal(await peek.locator('.chat-queue-peek-images img').count(), 1, 'one thumbnail');
    if (shots) await page.screenshot({ path: path.join(shots, 'queue-peek-images-only.png') });

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - queued message hover card');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
