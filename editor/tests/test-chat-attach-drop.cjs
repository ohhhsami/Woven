/* Attaching files in the chat, against an isolated fixture (a full ChatDrawer,
   history served by a stub, every POST captured, no daemon). The "+" menu has
   one "Attach files" row: the picker asks the daemon to copy images
   (images=attach), an image comes back as an image pill and any other file as
   a by-reference chip. A file dragged anywhere over the chat shows the
   "Release to attach" overlay, which leaves once the drag stops arriving;
   dropping sends each image to /__attachment and the rest to /__upload. A
   drag that carries no files shows nothing.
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
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');
const posts = [];
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      posts.push({ path: u.pathname, search: u.search, body });
      res.setHeader('content-type', 'application/json');
      if (u.pathname === '/__native_file_picker') {
        return res.end(JSON.stringify({ ok: true, files: [
          { path: '/Users/me/Desktop/shot.png', name: 'shot.png', size: 68, rel: null,
            attachment: { path: 'attachments/1-shot.png', mime: 'image/png', size: 68 } },
          { path: '/Users/me/Desktop/notes.md', name: 'notes.md', size: 12, rel: null },
        ] }));
      }
      if (u.pathname === '/__attachment') {
        const name = JSON.parse(body).name;
        return res.end(JSON.stringify({ ok: true, path: 'attachments/2-' + name, mime: 'image/png', size: 68 }));
      }
      if (u.pathname === '/__upload') {
        return res.end(JSON.stringify({ ok: true, files: [{ name: 'brief.txt', path: 'source/uploads/brief.txt', mime: 'text/plain', bytes: 5 }] }));
      }
      res.end('{"ok":true}');
    });
    return;
  }
  if (u.pathname.startsWith('/attachments/')) { res.setHeader('content-type', 'image/png'); return res.end(PNG); }
  if (u.pathname === '/__chat') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ events: HISTORY })); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatAttachHarness() {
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
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatAttachHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('[data-chat-seq="1"]').waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(200); await page.screenshot({ path: path.join(shots, name + '.png') }); } };
    const imageChips = page.locator('.chat-composer-attachments .chat-composer-attachment.is-image');
    const refChips = page.locator('.chat-composer-attachments .chat-composer-fileref');
    const uploadChips = page.locator('.chat-composer-attachments .chat-composer-upload');
    const overlay = page.locator('.chat-drawer .chat-drop-overlay');

    // 1. One "Attach files" row replaces "Attach image" + "Attach files by reference".
    await page.locator('.composer-add-trigger').click();
    const labels = await page.locator('.composer-add-menu .perm-item-label').allTextContents();
    assert.ok(labels.includes('Attach files'), 'Attach files row: ' + labels.join(' | '));
    assert.ok(!labels.some(l => /^Attach image/.test(l) || /by reference/.test(l)), 'old rows gone: ' + labels.join(' | '));
    await shot('menu');

    // 2. Picking an image and a markdown file: the image is a pill, the file a reference.
    await page.locator('.composer-add-menu .perm-item', { hasText: 'Attach files' }).click();
    await imageChips.first().waitFor();
    const pick = posts.find(p => p.path === '/__native_file_picker');
    assert.ok(pick && /images=attach/.test(pick.search), 'picker asked to copy images: ' + (pick && pick.search));
    assert.equal(await imageChips.count(), 1, 'one image pill');
    assert.equal(await imageChips.first().locator('.chat-composer-attachment-name').textContent(), 'shot.png');
    assert.equal(await refChips.count(), 1, 'one by-reference chip');
    assert.equal(await refChips.first().locator('.chat-composer-attachment-name').textContent(), 'notes.md');

    // Drag events built in the page: a DataTransfer holding real Files.
    const drag = (type, target, withFiles = true) => page.evaluate(([type, target, withFiles]) => {
      const dt = new DataTransfer();
      if (withFiles) {
        const png = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='), c => c.charCodeAt(0));
        dt.items.add(new File([png], 'dropped.png', { type: 'image/png' }));
        dt.items.add(new File(['brief'], 'brief.txt', { type: 'text/plain' }));
      } else {
        dt.setData('text/plain', 'just text');
      }
      const el = document.querySelector(target);
      const r = el.getBoundingClientRect();
      el.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: dt, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 }));
    }, [type, target, withFiles]);

    // 3. A file dragged over the transcript (not the message box) shows the overlay.
    await drag('dragover', '.chat-body');
    await overlay.waitFor();
    assert.equal(await overlay.locator('.chat-drop-title').textContent(), 'Release to attach');
    const ov = await overlay.evaluate(el => {
      const cs = getComputedStyle(el), d = el.parentElement.getBoundingClientRect(), r = el.getBoundingClientRect();
      return { pe: cs.pointerEvents, pos: cs.position, covers: r.width > d.width - 20 && r.height > d.height - 20 };
    });
    assert.deepEqual(ov, { pe: 'none', pos: 'absolute', covers: true }, 'overlay covers the drawer and lets the drag through');
    assert.ok(await page.evaluate(() => !document.querySelector('.chat-drawer > .chat-drop-overlay:last-child')), 'overlay is never the last child');
    if (shots) {
      // A held drag keeps sending dragover; the screenshot needs that too.
      await page.evaluate(() => { window.__held = setInterval(() => {
        const dt = new DataTransfer(); dt.items.add(new File(['x'], 'x.png', { type: 'image/png' }));
        document.querySelector('.chat-body').dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: dt }));
      }, 50); });
      await shot('overlay');
      await page.evaluate(() => clearInterval(window.__held));
    }

    // 4. The drag stops arriving (left the window, Escape): the overlay leaves.
    await page.waitForTimeout(350);
    assert.equal(await overlay.count(), 0, 'overlay gone once dragover stops');

    // 5. A drag with no files never shows it.
    await drag('dragover', '.chat-body', false);
    await page.waitForTimeout(50);
    assert.equal(await overlay.count(), 0, 'no overlay for a text drag');

    // 6. Dropping: the image becomes a pill, the text file uploads.
    await drag('dragover', '.chat-composer');
    await overlay.waitFor();
    await drag('drop', '.chat-composer');
    assert.equal(await overlay.count(), 0, 'overlay gone on drop');
    await uploadChips.first().waitFor();
    await page.waitForFunction(() => document.querySelectorAll('.chat-composer-attachments .chat-composer-attachment.is-image').length === 2);
    const att = posts.filter(p => p.path === '/__attachment');
    assert.equal(att.length, 1, 'one image sent to /__attachment');
    assert.equal(JSON.parse(att[0].body).name, 'dropped.png');
    assert.equal(posts.filter(p => p.path === '/__upload').length, 1, 'the rest sent to /__upload');
    assert.ok(posts.find(p => p.path === '/__upload').body.includes('brief.txt'), 'upload carries the text file');
    await shot('dropped');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - chat attach + drop');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
