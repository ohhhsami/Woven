/* Scratchpads in the chat composer, against an isolated fixture (a ChatDrawer
   next to the dock's ScratchPanel, the /__scratch API served from memory,
   every POST captured, no daemon).
   "+" > Scratchpad opens a picker (pads + a still of the highlighted one + a
   new blank one); picking opens the pad SMALL above the message box, its tool
   strip a row along the top and the view zoomed out to frame the board, with
   that view never saved. A board open in the dock and small in the chat is
   one doc: strokes show in both. The check button attaches it as a chip
   (snapshot + path) whose click opens the snapshot in the lightbox. The
   dock's "Attach to chat" opens the small board instead of attaching; "Open
   in panel" switches the dock to the pad; Send takes an open board along.
   A new pad is a draft until attached or opened in the dock: discarded, or
   sent empty, it never writes a file.
   The chat sits inside a main-canvas body in Preview with the dock open, as
   it does in the editor, so that body's descendant rules are in play.
   Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';

const HISTORY = [
  { seq: 0, type: 'user_message', data: { text: 'Sketch the login flow with me.' } },
  { seq: 1, type: 'agent', data: { type: 'text_delta', delta: 'Sure - draw it and attach the board.' } },
];
const now = Date.now();
const pads = new Map([
  ['p1', { name: 'Flow sketch', updated: now - 60000, pan: { x: 40, y: 30 }, zoom: 1, nodes: [], edges: [], wb: [
    { id: 'w1', type: 'sticky', x: 100, y: 100, w: 180, h: 180, text: 'Idea', color: 'yellow', fontSize: 'sm', align: 'left', vAlign: 'top', z: 1 },
    { id: 'w2', type: 'text', x: 420, y: 120, w: 260, h: 32, text: 'Login', fontSize: 'md', color: 'ink', z: 2 },
    { id: 'w3', type: 'ink', x: 120, y: 360, w: 500, h: 120, points: [0, 0, 120, 80, 260, 20, 500, 120], color: 'blue', size: 4, z: 3 },
  ] }],
  ['p2', { name: 'Empty one', updated: now - 3600000, pan: { x: 0, y: 0 }, zoom: 1, nodes: [], edges: [], wb: [] }],
]);
const posts = [];
const files = new Map();
const json = (res, obj) => { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(obj)); };
const listing = () => [...pads.entries()].map(([id, p]) => ({ id, name: p.name, nodes: p.nodes.length, items: p.wb.length, updated: p.updated }))
  .sort((a, b) => b.updated - a.updated);
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      posts.push({ path: u.pathname, body });
      if (u.pathname === '/__attachment') {
        const name = 'attachments/' + posts.length + '-scratch.png';
        files.set('/' + name, Buffer.from(JSON.parse(body).data_uri.split(',')[1], 'base64'));
        return json(res, { ok: true, path: name });
      }
      if (u.pathname === '/__scratch') {
        const b = JSON.parse(body);
        if (b.op === 'create') {
          const id = 'p' + (pads.size + 1);
          pads.set(id, { name: b.name, updated: Date.now(), pan: { x: 0, y: 0 }, zoom: 1, nodes: [], edges: [], wb: [] });
          return json(res, { ok: true, pad: listing().find(p => p.id === id) });
        }
        return json(res, { ok: true });
      }
      const m = /^\/__scratch\/(\w+)$/.exec(u.pathname);
      if (m) {
        const doc = JSON.parse(body);
        pads.set(m[1], { ...pads.get(m[1]), ...doc, updated: Date.now() });
        return json(res, { ok: true });
      }
      json(res, { ok: true });
    });
    return;
  }
  if (files.has(u.pathname)) { res.setHeader('content-type', 'image/png'); return res.end(files.get(u.pathname)); }
  if (u.pathname === '/__chat') return json(res, { events: HISTORY });
  if (u.pathname === '/__scratch') return json(res, { pads: listing() });
  const m = /^\/__scratch\/(\w+)$/.exec(u.pathname);
  if (m) { const p = pads.get(m[1]); if (!p) { res.statusCode = 404; return json(res, {}); } return json(res, { id: m[1], ...p }); }
  if (u.pathname.startsWith('/__')) return json(res, {});
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ScratchMiniHarness() {
  const [run] = useState(() => ({ runId: 'run1', title: 'Fixture chat', historical: true }));
  return html\`<div style=\${{ display: 'flex', gap: '16px', alignItems: 'flex-start' }}>
    <div className="workflow-body" data-view="proto" data-chat-active="true" style=\${{ display: 'block' }}>
      <div className="chat-fixture" style=\${{ width: '680px', height: '900px', display: 'flex', flexDirection: 'column' }}>
        <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true}
          onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${async () => run}/>
      </div>
    </div>
    <div className="dock-fixture" style=\${{ width: '520px', height: '640px', position: 'relative' }}>
      <\${ScratchPanel}/>
    </div>
  </div>\`;
}`;

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 960 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js', 'https://unpkg.com/html2canvas-pro@1.5.8/dist/html2canvas-pro.min.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['tools/_shared/interaction.js', 'edit-engine.js', 'proto-steps.js', 'proto-cache.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js', 'board.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ScratchMiniHarness}/><${ChatImageLightbox}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('.chat-composer-input').waitFor();
    await page.locator('.dock-fixture .scratch-row').first().waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(300); await page.screenshot({ path: path.join(shots, name + '.png') }); } };
    const mini = page.locator('.chat-fixture .scratch-mini');
    const savesOf = (id) => posts.filter(p => p.path === '/__scratch/' + id);
    const clickTool = (scope, label) => page.evaluate(([scope, label]) => {
      const b = [...document.querySelectorAll(scope + ' .workflow-wb-tool-btn')].find(x => x.querySelector('.workflow-wb-tool-label').textContent === label);
      b.click();
    }, [scope, label]);
    const drawIn = async (scope, dx) => {
      const r = await page.locator(scope + ' .workflow-canvas-wrap').boundingBox();
      const y = r.y + r.height * 0.75;
      await page.mouse.move(r.x + 30 + dx, y);
      await page.mouse.down();
      for (let i = 1; i <= 8; i++) await page.mouse.move(r.x + 30 + dx + i * 12, y - i * 4);
      await page.mouse.up();
      await page.waitForTimeout(700);   // past the 400ms debounced save
    };
    const wbCount = (scope) => page.locator(scope + ' .workflow-wb-layer [data-wb-id]').count();

    // 1. "+" has a Scratchpad row; it opens the picker over the composer.
    await page.locator('.chat-fixture .composer-add-trigger').click();
    await page.locator('.composer-add-menu .perm-item', { hasText: 'Scratchpad' }).click();
    const picker = page.locator('.scratch-pick-menu');
    await picker.waitFor();
    assert.equal(await page.locator('.composer-add-menu').count(), 0, '+ menu closed');
    await picker.locator('.scratch-pick-item', { hasText: 'Flow sketch' }).waitFor();
    assert.deepEqual(await picker.locator('.scratch-pick-item .chat-slash-item-token').allTextContents(), ['New scratchpad', 'Flow sketch', 'Empty one'], 'new first, then pads newest first');
    assert.equal(await picker.locator('.chat-slash-detail-name').textContent(), 'New scratchpad', 'new is highlighted first');
    await page.keyboard.press('ArrowDown');
    assert.equal(await picker.locator('.chat-slash-detail-name').textContent(), 'Flow sketch', 'arrow moves the highlight');
    await picker.locator('.scratch-pick-preview .workflow-wb-layer [data-wb-id]').first().waitFor();
    assert.equal(await picker.locator('.scratch-pick-preview [data-wb-id]').count(), 3, 'preview draws the pad items');
    const pv = await page.evaluate(() => {
      const box = document.querySelector('.scratch-pick-preview').getBoundingClientRect();
      return [...document.querySelectorAll('.scratch-pick-preview [data-wb-id]')].every(el => {
        const r = el.getBoundingClientRect();
        return r.left >= box.left - 1 && r.right <= box.right + 1 && r.top >= box.top - 1 && r.bottom <= box.bottom + 1;
      });
    });
    assert.ok(pv, 'preview frames every item');
    await picker.locator('.scratch-pick-item', { hasText: 'Empty one' }).hover();
    await picker.locator('.scratch-pick-preview-note', { hasText: 'Empty board' }).waitFor();
    await picker.locator('.scratch-pick-item', { hasText: 'Flow sketch' }).hover();
    await shot('1-picker');
    await page.keyboard.press('Enter');

    // 2. The pad opens small above the message box: tools in a row, zoomed out.
    await mini.locator('.workflow-wb-layer [data-wb-id]').first().waitFor();
    assert.equal(await picker.count(), 0, 'picker closed');
    const geo = await page.evaluate(() => {
      const m = document.querySelector('.chat-fixture .scratch-mini');
      const input = document.querySelector('.chat-fixture .chat-composer-input-wrap').getBoundingClientRect();
      const tops = [...m.querySelectorAll('.workflow-wb-tool-btn')].map(b => Math.round(b.getBoundingClientRect().top));
      const lefts = [...m.querySelectorAll('.workflow-wb-tool-btn')].map(b => Math.round(b.getBoundingClientRect().left));
      const wrap = m.querySelector('.workflow-canvas-wrap').getBoundingClientRect();
      const t = m.querySelector('.workflow-canvas').style.transform;
      const items = [...m.querySelectorAll('.workflow-wb-layer [data-wb-id]')].map(el => el.getBoundingClientRect());
      const acts = m.querySelector('.scratch-mini-actions').getBoundingClientRect();
      return {
        above: m.getBoundingClientRect().bottom <= input.top,
        oneRow: new Set(tops).size === 1, tools: tops.length, ltr: lefts.every((x, i) => !i || x > lefts[i - 1]),
        zoom: Number((/scale\(([\d.]+)\)/.exec(t) || [])[1]),
        framed: items.every(r => r.left >= wrap.left - 1 && r.right <= wrap.right + 1 && r.top >= wrap.top - 1 && r.bottom <= wrap.bottom + 1),
        toolsClearActions: [...m.querySelectorAll('.workflow-wb-tool-btn')].every(b => b.getBoundingClientRect().right <= acts.left + 1),
        wrapH: wrap.height,
      };
    });
    assert.ok(geo.above, 'small board sits above the message box');
    assert.ok(geo.oneRow && geo.tools > 8 && geo.ltr, 'tool strip is one row, left to right: ' + JSON.stringify(geo));
    assert.ok(geo.zoom > 0 && geo.zoom <= 0.5, 'zoomed out: ' + geo.zoom);
    assert.ok(geo.framed, "the whole board is in view: " + JSON.stringify(geo));
    assert.ok(geo.toolsClearActions, 'tool row stops before the board buttons');
    assert.ok(geo.wrapH > 150, 'canvas keeps most of the height: ' + geo.wrapH);
    await shot('2-mini');

    // 3. Drawing in it saves the stroke, but not the small board's view.
    await clickTool('.chat-fixture .scratch-mini', 'Pen');
    const hidden = await page.evaluate(() => {
      const m = document.querySelector('.chat-fixture .scratch-mini');
      const box = m.getBoundingClientRect();
      const acts = m.querySelector('.scratch-mini-actions').getBoundingClientRect();
      const wrap = m.querySelector('.workflow-canvas-wrap').getBoundingClientRect();
      const ctl = [...m.querySelectorAll('.workflow-wb-swatch, .workflow-wb-seg-btn')];
      return { n: ctl.length, wrapH: wrap.height, bad: ctl.map(el => el.getBoundingClientRect()).filter(r =>
        r.right > box.right || r.bottom > wrap.top + 1 || (r.right > acts.left && r.top < acts.bottom)).length };
    });
    assert.ok(hidden.n >= 9 && hidden.bad === 0 && hidden.wrapH > 120, 'pen colours and sizes all reachable above the canvas: ' + JSON.stringify(hidden));
    await shot('2b-pen');
    await drawIn('.chat-fixture .scratch-mini', 0);
    assert.equal(await wbCount('.chat-fixture .scratch-mini'), 4, 'stroke drawn');
    let saved = JSON.parse(savesOf('p1').at(-1).body);
    assert.equal(saved.wb.length, 4, 'stroke saved');
    assert.deepEqual([saved.zoom, saved.pan], [1, { x: 40, y: 30 }], 'the pad keeps its own view');

    // 4. Open in the dock too: one doc, strokes show in both.
    await page.locator('.dock-fixture .scratch-row', { hasText: 'Flow sketch' }).click();
    await page.locator('.dock-fixture .workflow-wb-layer [data-wb-id]').first().waitFor();
    assert.equal(await wbCount('.dock-fixture'), 4, 'dock board has the stroke');
    await drawIn('.chat-fixture .scratch-mini', 140);
    assert.equal(await wbCount('.dock-fixture'), 5, 'a stroke in the chat shows in the dock');
    await clickTool('.dock-fixture', 'Pen');
    await drawIn('.dock-fixture', 0);
    assert.equal(await wbCount('.chat-fixture .scratch-mini'), 6, 'a stroke in the dock shows in the chat');
    assert.equal(JSON.parse(savesOf('p1').at(-1).body).wb.length, 6, 'both boards save to one doc');
    await shot('3-both');

    // 5. Check attaches: snapshot + path chip; the board closes.
    const atts = () => posts.filter(p => p.path === '/__attachment').length;
    await mini.locator('.scratch-mini-btn-ok').click();
    const chip = page.locator('.chat-fixture .chat-composer-scratchpad');
    await chip.waitFor();
    assert.equal(await mini.count(), 0, 'board closed');
    assert.equal(atts(), 1, 'snapshot uploaded');
    assert.equal(await chip.locator('.chat-composer-attachment-name').textContent(), 'Flow sketch');
    const png = [...files.values()][0];
    const dims = [png.readUInt32BE(16), png.readUInt32BE(20)];
    assert.ok(dims[0] >= 800, 'snapshot is legible: ' + dims);
    // Cropped to the content (the board is wider than tall, the drawing isn't).
    assert.ok(dims[0] / dims[1] < 2.6, 'snapshot cropped to the drawing: ' + dims);
    const ink = await page.evaluate(async (b64) => {
      const img = new Image();
      img.src = 'data:image/png;base64,' + b64;
      await img.decode();
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
      const g = c.getContext('2d'); g.drawImage(img, 0, 0);
      const d = g.getImageData(0, 0, c.width, c.height).data;
      let blue = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i + 2] > d[i] + 60 && d[i + 2] > d[i + 1] + 20) blue++;
      return blue;
    }, png.toString('base64'));
    assert.ok(ink > 200, 'the blue pen stroke is in the snapshot: ' + ink + ' px');
    await shot('4-chip');

    // 6. The chip opens the snapshot like an image.
    await chip.locator('.chat-composer-scratchpad-open').click();
    const lb = page.locator('.chat-image-lightbox');
    await lb.waitFor();
    assert.match(await lb.locator('img').first().getAttribute('src'), /attachments\/\d+-scratch\.png/, 'lightbox shows the snapshot');
    await shot('5-lightbox');
    await page.keyboard.press('Escape');
    await lb.waitFor({ state: 'detached' });

    // 7. The dock's "Attach to chat" opens the small board, attaches nothing yet.
    await page.locator('.dock-fixture .scratch-attach-btn').click();
    await mini.waitFor();
    assert.equal(atts(), 1, 'nothing uploaded by Attach to chat');
    assert.equal(await mini.locator('.scratch-mini-name').textContent(), 'Flow sketch');
    await mini.locator('.scratch-mini-btn[aria-label^="Close"]').click();
    assert.equal(await mini.count(), 0, 'close drops the board');
    assert.equal(await chip.count(), 1, 'the earlier chip stays');

    // 8. A new scratchpad is a draft: drawn on and discarded, it writes nothing.
    const openNew = async () => {
      await page.locator('.chat-fixture .composer-add-trigger').click();
      await page.locator('.composer-add-menu .perm-item', { hasText: 'Scratchpad' }).click();
      await picker.locator('.scratch-pick-item', { hasText: 'Flow sketch' }).waitFor();
      await picker.locator('.scratch-pick-item', { hasText: 'New scratchpad' }).click();
      await mini.locator('.workflow-canvas-wrap').waitFor();
    };
    const creates = () => posts.filter(p => p.path === '/__scratch' && JSON.parse(p.body).op === 'create').length;
    const writes = () => posts.filter(p => p.path.startsWith('/__scratch')).length;
    await openNew();
    assert.equal(await mini.locator('.scratch-mini-name').textContent(), 'Scratchpad 3');
    let w0 = writes();
    await clickTool('.chat-fixture .scratch-mini', 'Pen');
    await drawIn('.chat-fixture .scratch-mini', 0);
    assert.equal(await wbCount('.chat-fixture .scratch-mini'), 1, 'drawn on the new board');
    assert.equal(writes(), w0, 'nothing saved while it is a draft');
    await mini.locator('.scratch-mini-btn[aria-label="Discard this new board"]').click();
    await page.waitForTimeout(600);
    assert.equal(await mini.count(), 0, 'discarded');
    assert.equal(writes(), w0, 'a discarded draft never reaches disk');

    // 9. Open in panel writes the draft (with what was drawn) and moves the
    // dock and the small board onto the real pad.
    await openNew();
    await clickTool('.chat-fixture .scratch-mini', 'Sticky note');
    const r = await page.locator('.chat-fixture .scratch-mini .workflow-canvas-wrap').boundingBox();
    await page.mouse.click(r.x + r.width / 2, r.y + r.height / 2);
    await page.waitForTimeout(600);
    assert.equal(creates(), 0, 'still a draft');
    await mini.locator('.scratch-mini-btn[aria-label="Open in the scratchpad panel"]').click();
    await page.waitForFunction(() => document.querySelector('.dock-fixture .scratch-name-input')?.value === 'Scratchpad 3');
    assert.equal(creates(), 1, 'pad created on Open in panel');
    assert.equal(JSON.parse(savesOf('p3').at(-1).body).wb.length, 1, 'with the sticky in it');
    await page.locator('.dock-fixture .workflow-wb-layer [data-wb-id]').first().waitFor();
    assert.equal(await wbCount('.dock-fixture'), 1, 'dock shows the sticky');
    await mini.locator('.workflow-wb-layer [data-wb-id]').first().waitFor();
    assert.equal(await mini.locator('.scratch-mini-btn[aria-label^="Close"]').count(), 1, 'the small board is on the real pad now');

    // 10. Send with the board still open takes it along with the chip.
    await page.locator('.chat-fixture .chat-composer-input').fill('Here is the flow');
    let before = posts.length;
    await page.locator('.chat-fixture .chat-composer-send').click();
    await page.waitForFunction(() => !document.querySelector('.chat-fixture .scratch-mini'));
    await page.waitForTimeout(500);
    const sent = posts.slice(before).find(p => p.body.includes('Here is the flow'));
    assert.ok(sent, 'message sent: ' + posts.slice(before).map(p => p.path).join(', '));
    assert.ok(sent.body.includes('workflow/scratch/p1.json') && sent.body.includes('workflow/scratch/p3.json'), 'both boards ride the message');
    assert.equal(await chip.count(), 0, 'chips cleared after send');
    assert.equal(atts(), 2, 'the open board was snapshotted on send');

    // 11. An empty new board doesn't enable Send, and goes away unattached.
    await openNew();
    // The board reports itself empty from an effect, a frame after it mounts.
    await page.waitForFunction(() => document.querySelector('.chat-fixture .chat-composer-send')?.disabled, null, { timeout: 2000 })
      .catch(() => assert.fail('nothing to send yet'));
    await page.locator('.chat-fixture .chat-composer-input').fill('Only words');
    before = posts.length;
    w0 = writes();
    await page.locator('.chat-fixture .chat-composer-send').click();
    await page.waitForFunction(() => !document.querySelector('.chat-fixture .scratch-mini'));
    await page.waitForTimeout(500);
    const sent2 = posts.slice(before).find(p => p.body.includes('Only words'));
    assert.ok(sent2 && !sent2.body.includes('workflow/scratch/'), 'sent without a board');
    assert.equal(writes(), w0, 'the empty draft wrote nothing');
    assert.equal(atts(), 2, 'and uploaded nothing');

    // 12. The check button on a new board writes it, then attaches it.
    await openNew();
    await clickTool('.chat-fixture .scratch-mini', 'Pen');
    await drawIn('.chat-fixture .scratch-mini', 0);
    assert.equal(creates(), 1, 'still a draft before the check');
    await mini.locator('.scratch-mini-btn-ok').click();
    await chip.waitFor();
    assert.equal(creates(), 2, 'created on attach');
    assert.equal(JSON.parse(savesOf('p4').at(-1).body).wb.length, 1, 'with the stroke in it');
    assert.match(await chip.getAttribute('title'), /workflow\/scratch\/p4\.json/, 'chip points at the new file');
    assert.equal(atts(), 3, 'snapshot uploaded');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - scratchpad picker, small board, shared doc, chip lightbox, dock attach, send');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
