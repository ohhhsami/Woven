/* Agent replies, against an isolated fixture: every image in a reply opens
   the zoom lightbox (a markdown ![alt](src), an image-URL thumbnail, the
   Caretaker review thumbnail, and a direction card's images once the card is
   answered), and the expand button beside Copy opens the reply in a wide
   reader that stays live while the reply streams, lets an image in it zoom on
   top, keeps its mouse events from reaching the chat's ancestors, and closes
   on Esc or a backdrop click. Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const svg = (fill, w, h) => `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect width="100%" height="100%" fill="${fill}"/></svg>`;
const posts = [];
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') { posts.push(u.pathname); res.setHeader('content-type', 'application/json'); return res.end('{"ok":true}'); }
  if (u.pathname.startsWith('/img/')) { res.setHeader('content-type', 'image/svg+xml'); return res.end(svg(u.pathname.includes('b') ? '#2a7' : '#c42', 800, 500)); }
  if (u.pathname === '/__caretaker/proposals') {
    res.setHeader('content-type', 'application/json');
    return res.end(JSON.stringify({ proposals: [{ id: 'p1', kind: 'entry', slug: 'aesthetic-test', title: 'Test aesthetic', status: 'pending',
      summary: 'A test entry', review: { note: 'Looks right.' }, images: [{ exists: true, url: '/img/ck.svg', reason: 'Sample' }] }] }));
  }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const REPLY = 'Here is the hero: ![hero shot](img/a.svg)\n\nAnd a remote one https://example.com/pics/b.png in the text.\n\n'
  + '| Option | Look |\n| --- | --- |\n| 1 | Pixel |\n| 2 | Handheld |\n\n<caretaker-review run="r1"></caretaker-review>';
// The harness: one streaming reply, one answered direction card, and a
// mousedown counter on the chat's ancestor.
const HARNESS = `
function ChatTestHarness() {
  const [text, setText] = useState(${JSON.stringify(REPLY)});
  window.__setReply = setText;
  const direction = { id: 'direction', prompt: 'Pick a look', options: [
    { value: '1', label: 'Pixel', badge: 'auto-preview · no LLM', images: [{ src: 'img/d1.svg', axis: 'aesthetic' }, { src: 'img/d2b.svg', axis: 'style' }] },
    { value: '2', label: 'Handheld', image: { src: 'img/d3.svg' } }] };
  return html\`<div className="chat-body" style=\${{ width: '420px', height: '860px' }}
      onMouseDown=\${() => { window.__ancestorDowns = (window.__ancestorDowns || 0) + 1; }}>
    <\${ChatBlock} block=\${{ kind: 'text', text, key: 't1' }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
    <\${DirectionOptionsCard} direction=\${direction} runId="run1" answered="1" onAnswered=\${() => {}} processEnded=\${false}/>
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } }); const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.route('https://example.com/**', route => route.fulfill({ status: 200, contentType: 'image/svg+xml', body: svg('#36c', 640, 400) }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatTestHarness}/><${ChatImageLightbox}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('[data-caretaker-review] img').waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(400); await page.screenshot({ path: path.join(shots, name + '.png') }); } };
    const lightboxSrc = () => page.evaluate(() => document.querySelector('.chat-image-lightbox img')?.getAttribute('src') || null);
    // force: Playwright treats anything under an aria-disabled ancestor as not
    // clickable; force still sends a real mouse click at the element.
    const expectZoom = async (locator, want, label, force = false) => {
      await locator.click({ force });
      await page.locator('.chat-image-lightbox').waitFor();
      const src = await lightboxSrc();
      assert.ok(src && src.includes(want), `${label}: lightbox shows ${want} (got ${src})`);
      await page.keyboard.press('Escape');
      await page.locator('.chat-image-lightbox').waitFor({ state: 'detached' });
    };

    // 1. Images in the reply open the lightbox.
    const row = page.locator('.chat-body > .chat-text').first();
    await expectZoom(row.locator('.md-image'), 'img/a.svg', 'markdown image');
    await expectZoom(row.locator('.md-asset-thumb'), 'example.com/pics/b.png', 'image URL thumbnail');
    await expectZoom(row.locator('[data-caretaker-review] button[title="Preview image"]'), 'img/ck.svg', 'Caretaker review thumbnail');

    // 2. An answered direction card is inert, but its images still zoom.
    const opt = page.locator('.chat-direction-opt').first();
    assert.equal(await opt.getAttribute('aria-disabled'), 'true', 'answered option is aria-disabled');
    await expectZoom(opt.locator('.chat-direction-image').first(), 'img/d1.svg', 'answered direction strip image', true);
    await expectZoom(page.locator('.chat-direction-opt').nth(1).locator('.chat-direction-image'), 'img/d3.svg', 'answered direction single image', true);
    await opt.locator('.chat-direction-title').click({ force: true });
    assert.deepEqual(posts.filter(p => /^\/__(run|decision)\//.test(p)), [], 'clicking an answered option sends nothing');

    // 3. The actions cluster (in the sticky rail ahead of the reply): hidden
    // until hover, expand sits beside copy.
    const actions = row.locator(':scope > .chat-msg-rail > .chat-msg-actions');
    await page.mouse.move(1300, 860);
    await page.waitForTimeout(250);
    assert.equal(await actions.evaluate(el => getComputedStyle(el).opacity), '0', 'actions hidden at rest');
    await row.hover();
    await page.waitForTimeout(200);
    assert.equal(await actions.evaluate(el => getComputedStyle(el).opacity), '1', 'actions shown on hover');
    assert.deepEqual(await actions.locator('button').evaluateAll(bs => bs.map(b => b.getAttribute('aria-label'))), ['Expand message', 'Copy message']);
    await shot('1-hover-actions');

    // 4. Expand opens the wide reader with the whole reply.
    await actions.locator('button[aria-label="Expand message"]').click();
    const reader = page.locator('.chat-reader');
    await reader.waitFor();
    const box = await reader.boundingBox();
    assert.ok(box.width >= 1000, `reader is wide (${box.width}px)`);
    for (const sel of ['.md-table', '.md-image', '[data-caretaker-review]', '.modal-head .chat-copy-btn']) {
      assert.equal(await reader.locator(sel).count(), 1, `reader shows ${sel}`);
    }
    await page.locator('[data-caretaker-review] img').nth(1).waitFor();
    await shot('2-reader');

    // 5. Mouse events inside the reader never reach the chat's ancestors.
    const before = await page.evaluate(() => window.__ancestorDowns || 0);
    await reader.locator('.md-table').click();
    assert.equal(await page.evaluate(() => window.__ancestorDowns || 0), before, 'reader mousedown stays inside');

    // 6. A streaming reply keeps growing in the reader.
    await page.evaluate(t => window.__setReply(t + '\n\nOne more streamed line.'), REPLY);
    await reader.getByText('One more streamed line.').waitFor();

    // 7. An image in the reader zooms on top of it; Esc closes the lightbox
    //    first, then the reader.
    await reader.locator('.md-image').click();
    await page.locator('.chat-image-lightbox').waitFor();
    await page.waitForTimeout(300);
    assert.ok(await page.evaluate(() => !!document.elementFromPoint(innerWidth / 2, innerHeight / 2)?.closest('.chat-image-lightbox')), 'lightbox is above the reader');
    await shot('3-lightbox-over-reader');
    await page.keyboard.press('Escape');
    await page.locator('.chat-image-lightbox').waitFor({ state: 'detached' });
    assert.equal(await reader.count(), 1, 'reader survives the first Esc');
    await page.keyboard.press('Escape');
    await reader.waitFor({ state: 'detached' });

    // 8. Esc after focus left the reader, and a backdrop click, both close it.
    await row.hover();
    await actions.locator('button[aria-label="Expand message"]').click();
    await reader.waitFor();
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    await page.keyboard.press('Escape');
    await reader.waitFor({ state: 'detached' });
    await row.hover();
    await actions.locator('button[aria-label="Expand message"]').click();
    await reader.waitFor();
    await page.mouse.click(8, 8);
    await reader.waitFor({ state: 'detached' });

    // 9. A reply with titles gets a list of them down the left of the reader:
    //    headings and bold-only lines, a click scrolls to the title, and the
    //    list marks the title the reader is at. A reply without titles has none.
    await row.hover();
    await actions.locator('button[aria-label="Expand message"]').click();
    await reader.waitFor();
    assert.equal(await reader.locator('.chat-reader-nav').count(), 0, 'no title list for a reply without titles');
    const filler = n => Array.from({ length: n }, (_, i) => `- Filler line ${i + 1} with **bold words** inside it.`).join('\n');
    await page.evaluate(t => window.__setReply(t), `## Report title\n\n${filler(3)}\n\n### 1. First item\n\n**Where it stands**\n\n${filler(30)}\n\n**Knock-on effects**\n\n${filler(30)}\n\n### 2. Second item\n\n**Where it stands**\n\n${filler(40)}`);
    const navItems = reader.locator('.chat-reader-nav-item');
    await navItems.first().waitFor();
    assert.deepEqual(await navItems.evaluateAll(bs => bs.map(b => b.dataset.level + ' ' + b.textContent)),
      ['0 Report title', '1 1. First item', '2 Where it stands', '2 Knock-on effects', '1 2. Second item', '2 Where it stands'], 'title list: headings and bold-only lines');
    assert.equal(await navItems.first().getAttribute('aria-current'), 'true', 'first title is current at the top');
    const titleOffset = text => page.evaluate(text => {
      const body = document.querySelector('.chat-reader-body');
      const el = [...body.querySelectorAll('.md > .md-h, .md > .md-p')].find(e => e.textContent.trim() === text);
      return Math.round(el.getBoundingClientRect().top - body.getBoundingClientRect().top);
    }, text);
    await navItems.nth(3).click();
    await page.waitForFunction(() => document.querySelector('.chat-reader-body').scrollTop > 200);
    await page.waitForTimeout(700);
    const off = await titleOffset('Knock-on effects');
    assert.ok(off >= 0 && off <= 40, `clicked title sits at the top of the body (${off}px)`);
    assert.equal(await navItems.nth(3).getAttribute('aria-current'), 'true', 'clicked title is current');
    await shot('4-reader-title-nav');
    await reader.locator('.chat-reader-body').hover();
    await page.mouse.wheel(0, -100000);
    await page.waitForFunction(() => document.querySelector('.chat-reader-nav-item')?.getAttribute('aria-current') === 'true');
    await navItems.nth(5).click();
    await page.waitForTimeout(700);
    assert.equal(await navItems.nth(5).getAttribute('aria-current'), 'true', 'a title near the end stays current after its click');
    await page.keyboard.press('Escape');
    await reader.waitFor({ state: 'detached' });

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - chat reader + lightbox');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
