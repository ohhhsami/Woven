/* Edit mode, against an isolated fixture: the selection ring and side `+`
   buttons follow canvas zoom, a double-click on a `+` opens its menu clear
   of the handle (never a menu pick), the side `+` popover shows real component
   thumbnails (primitives and the library, with labels, kept on screen), and
   the Effects section edits shadows / blur / filters as fields instead of
   one CSS string. Set SHOTS=<dir> to save screenshots of each state. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
let source = '<!doctype html><html><head><style>body{font:16px Arial;margin:0;padding:48px;background:#f4f4f2}main{display:flex;gap:16px;align-items:flex-start}'
  + '.button{padding:10px 16px;border-radius:6px;border:1px solid #126b68;background:#126b68;color:#fff}.button.outline{background:#fff;color:#126b68}'
  + '.card{width:260px;padding:20px;border-radius:10px;background:#fff;box-shadow:0 2px 6px rgba(0,0,0,.2)}</style></head>'
  + '<body><main><button class="button" id="sample">Continue</button><div class="card" id="card"><h3>Card title</h3><p>Body copy</p></div></main></body></html>';
const hash = (value = source) => crypto.createHash('sha256').update(value).digest('hex').slice(0, 16);
const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (u.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (u.pathname === '/__edit_source') return res.end(JSON.stringify({ html: source, version: hash() }));
    if (u.pathname === '/__edit_components') return res.end(JSON.stringify({ definitions: [], version: 'initial' }));
    return res.end('{}');
  }
  if (u.pathname === '/design-systems/fixture/meta.json') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ id: 'fixture', version: '1' })); }
  if (u.pathname === '/design-systems/fixture/styles.css') { res.setHeader('content-type', 'text/css'); return res.end('.ds-tag{display:inline-block;padding:4px 10px;border-radius:4px;background:rgb(12,110,90);color:white}'); }
  if (u.pathname === '/design-systems/fixture/gallery.html') { res.setHeader('content-type', 'text/html'); return res.end('<!doctype html><link rel="stylesheet" href="styles.css"><section class="comp" id="c-tag"><div class="comp__bar"><h3>Tag</h3><code>.ds-tag</code></div><div class="vgroup"><h5>Default</h5><span class="ds-tag">Library tag</span></div></section>'); }
  if (u.pathname === '/source/demo/index.html') { res.setHeader('content-type', 'text/html'); return res.end(source.replace('<head>', '<head><meta name="woven-source-revision" content="' + hash() + '">')); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } }); const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    for (const name of ['tools/_shared/node-controls.js','tools/_shared/interaction.js','edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, name) });
    // data.js library rows carry no label (as in real projects): { id, from, variant }.
    await page.evaluate(() => {
      window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo', dsRef: { id: 'fixture', version: '1' } }, frames: [], entities: [], tokens: [],
        primitives: [{ name: 'Button', variants: ['primary', 'outline'], htmlByVariant: { primary: '<button class="button">Primary</button>', outline: '<button class="button outline">Outline</button>' } },
          { name: 'Card', variants: ['plain'], htmlByVariant: { plain: '<div class="card"><h3>Card</h3><p>Preview body copy that is long enough to wrap.</p></div>' } },
          // Enough cards to overflow the list: rows must not squeeze to slivers.
          { name: 'Tag', variants: Array.from({ length: 14 }, (_, i) => 't' + i), htmlByVariant: Object.fromEntries(Array.from({ length: 14 }, (_, i) => ['t' + i, '<span class="button">Tag ' + i + '</span>'])) }],
        library: [{ id: 'Button.primary', from: 'Button', variant: 'primary' }, { id: 'Button.outline', from: 'Button', variant: 'outline' }] };
    });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    app = app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ZoomOverlay} filePath="source/demo/index.html" branch="demo" data=${{nodes:[],edges:[]}} setData=${()=>{}} onClose=${()=>{}}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app });
    await page.waitForFunction(() => document.querySelector('.zoom-overlay iframe')?.contentDocument?.querySelector('meta[name="woven-authoring"]'));
    const frame = page.frameLocator('.zoom-overlay iframe').first();
    const shot = async name => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };

    // 1. Ring + side buttons follow the canvas zoom.
    await frame.locator('#sample').click();
    await page.locator('.zoom-selection-ring').waitFor();
    const drift = () => page.evaluate(() => {
      const el = document.querySelector('.zoom-overlay iframe').contentDocument.querySelector('#sample');
      const want = zoomRectFor(el);
      const box = n => { const r = document.querySelector(n).getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; };
      const ring = box('.zoom-selection-ring'), buttons = box('.zoom-slot-buttons');
      return Math.max(...['x', 'y', 'w', 'h'].flatMap(k => [Math.abs(ring[k] - want[k]), Math.abs(buttons[k] - want[k])]));
    });
    assert.ok(await drift() < 1.5, 'ring matches before zoom');
    const zoom = async deltaY => {
      await page.evaluate(d => {
        const host = document.querySelector('.zoom-iframe-host'), r = host.getBoundingClientRect();
        host.dispatchEvent(new WheelEvent('wheel', { deltaY: d, ctrlKey: true, clientX: r.left + 40, clientY: r.top + 40, bubbles: true, cancelable: true }));
      }, deltaY);
      await page.waitForTimeout(250);
    };
    for (const d of [120, 120, -300, -300]) {
      await zoom(d);
      const px = await drift();
      assert.ok(px < 1.5, 'ring and + buttons follow zoom ' + d + ' (off by ' + px.toFixed(1) + 'px at ' + await page.locator('.zoom-overlay').evaluate(() => document.querySelector('.zoom-iframe-frame').style.transform) + ')');
    }
    await shot('1-ring-after-zoom');
    await page.evaluate(() => { [...document.querySelectorAll('.zoom-tool, button')].find(b => /%$/.test(b.textContent.trim()))?.click(); });
    await page.waitForTimeout(250);
    assert.ok(await drift() < 1.5, 'ring matches after zoom reset');

    // A double-click on a `+` opens its menu and stops there: the menu opens
    // clear of the handle, so the second click cannot pick a menu item.
    for (const side of ['top', 'right', 'bottom', 'left']) {
      const plus = await page.locator('.zoom-slot-plus[data-side="' + side + '"]').boundingBox();
      await page.mouse.dblclick(plus.x + plus.width / 2, plus.y + plus.height / 2);
      const menu = page.locator('.zoom-popover');
      await menu.waitFor();
      assert.equal(await menu.locator('.zoom-popover-title').textContent(), 'Add element to ' + side, side + ': a double-click leaves the menu open, no item picked');
      const box = await menu.boundingBox();
      assert.ok(box.x >= plus.x + plus.width || box.x + box.width <= plus.x || box.y >= plus.y + plus.height || box.y + box.height <= plus.y,
        side + ' menu opens clear of its + ' + JSON.stringify({ box, plus }));
      await menu.getByRole('button', { name: 'Cancel' }).click();
    }

    // 2. Side + popover: primitive thumbnails, labelled, on screen.
    await page.locator('.zoom-slot-plus[data-side="right"]').click();
    await page.getByRole('button', { name: /Insert primitive/ }).click();
    const pop = page.locator('.zoom-popover.is-picker');
    await pop.waitFor();
    assert.deepEqual(await pop.locator('.woven-component-group > span').allTextContents(), ['Button', 'Card', 'Tag']);
    assert.deepEqual((await pop.locator('.woven-edit-component-list button > span').allTextContents()).slice(0, 4), ['primary', 'outline', 'plain', 't0']);
    const heights = await pop.locator('.woven-edit-component-list button').evaluateAll(ns => ns.map(n => n.getBoundingClientRect().height));
    assert.ok(heights.length === 17 && heights.every(h => h > 90), 'cards keep their height in an overflowing list: ' + heights.join(','));
    assert.ok(await pop.locator('.woven-edit-component-list').evaluate(n => n.scrollHeight > n.clientHeight), 'the list scrolls');
    await page.waitForFunction(() => [...document.querySelectorAll('.zoom-popover .woven-edit-component-preview iframe')].slice(0, 3).every(f => f.style.opacity === '1'));
    const fits = await page.evaluate(() => [...document.querySelectorAll('.zoom-popover .woven-edit-component-preview')].slice(0, 3).map(box => {
      const f = box.querySelector('iframe'), inner = f.contentDocument.body.firstElementChild.getBoundingClientRect();
      const scale = +(/scale\(([\d.]+)\)/.exec(f.style.transform) || [0, 0])[1];
      return { w: inner.width * scale, h: inner.height * scale, bw: box.clientWidth, bh: box.clientHeight, scale, bg: getComputedStyle(f.contentDocument.querySelector('.button, .card')).backgroundColor };
    }));
    for (const f of fits) assert.ok(f.w > 10 && f.w <= f.bw && f.h <= f.bh, 'thumbnail fits its card: ' + JSON.stringify(f));
    assert.equal(fits[0].scale, 1, 'small components render at 1:1');
    assert.equal(fits[0].bg, 'rgb(18, 107, 104)', 'thumbnails use the page stylesheet');
    const inView = async () => { const b = await pop.boundingBox(); return b.x >= 0 && b.y >= 0 && b.x + b.width <= 1440 && b.y + b.height <= 900; };
    assert.ok(await inView(), 'picker stays inside the viewport');
    const overStage = async () => { const b = await pop.boundingBox(), h = await page.locator('.zoom-iframe-host').boundingBox(); return b.x >= h.x && b.x + b.width <= h.x + h.width; };
    assert.ok(await overStage(), 'picker stays over the stage, off the Layers / Design panels');
    await shot('2-primitive-picker');
    await pop.getByRole('button', { name: 'Button / outline', exact: true }).click();
    await page.waitForFunction(() => document.querySelector('.zoom-overlay iframe').contentDocument.querySelector('#sample + button.outline[data-woven-component]'));

    // 3. Library: DS gallery + primitives, every card labelled; left side opens leftward.
    await frame.locator('#card').click();
    await page.locator('.zoom-slot-plus[data-side="left"]').click();
    await page.getByRole('button', { name: /From library/ }).click();
    await pop.waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('.zoom-popover .woven-component-group > span')].some(n => n.textContent === 'Tag'));
    const labels = await pop.locator('.woven-edit-component-list button > span').allTextContents();
    assert.ok(labels.length >= 4 && labels.every(l => l.trim()), 'every library card has a label: ' + JSON.stringify(labels));
    assert.ok(await inView(), 'library picker stays inside the viewport');
    const card = await frame.locator('#card').boundingBox();
    const pb = await pop.boundingBox();
    const ring = await page.locator('.zoom-selection-ring').boundingBox();
    assert.ok(pb.x + pb.width <= ring.x + 1 || pb.x >= ring.x + ring.width - 1, 'a side picker never covers the selection (no room on the stage either side, so it opens over the Layers panel) ' + JSON.stringify({ pb, ring, host: await page.locator('.zoom-iframe-host').boundingBox() }));
    await pop.getByLabel('Search components').fill('ds-tag');
    assert.deepEqual(await pop.locator('.woven-edit-component-list button > span').allTextContents(), ['Default / ds-tag']);
    await shot('3-library-picker');
    await pop.getByRole('button', { name: /Tag \/ Default/ }).click();
    await page.waitForFunction(() => document.querySelector('.zoom-overlay iframe').contentDocument.querySelector('.ds-tag + #card, .ds-tag[data-woven-component]'));
    assert.equal(card != null, true);

    // 4. Effects: the stylesheet shadow is a real row with fields.
    await frame.locator('#card').click({ position: { x: 200, y: 10 } });
    const fx = page.locator('.woven-effects');
    await fx.waitFor();
    assert.equal(await fx.locator('.woven-section-meta').textContent(), 'From stylesheet');
    assert.equal(await fx.getByLabel('Effect 1 type').inputValue(), 'drop');
    const inlineFx = () => frame.locator('#card').evaluate(n => ({ shadow: n.style.boxShadow, filter: n.style.filter, backdrop: n.style.backdropFilter }));
    const history = () => page.evaluate(() => WovenEdit.state(document.querySelector('.zoom-overlay iframe').contentDocument).history.length);
    await fx.getByLabel('Horizontal offset').fill('5');
    await fx.getByLabel('Horizontal offset').press('Enter');
    assert.equal((await inlineFx()).shadow, 'rgba(0, 0, 0, 0.2) 5px 2px 6px 0px');
    // Scrubbing the label paints live and records ONE edit.
    const before = await history();
    const label = fx.locator('.woven-scrub-label', { hasText: 'Blur' }).first();
    await label.scrollIntoViewIfNeeded();
    const lb = await label.boundingBox();
    await page.mouse.move(lb.x + 4, lb.y + 4); await page.mouse.down();
    for (let i = 1; i <= 10; i++) await page.mouse.move(lb.x + 4 + i * 2, lb.y + 4);
    assert.match((await inlineFx()).shadow, / 5px 2px 16px 0px$/, 'scrub previews live');
    await page.mouse.up();
    assert.equal(await history(), before + 1, 'a scrub is one undo step');
    assert.match((await inlineFx()).shadow, / 5px 2px 16px 0px$/);
    await fx.getByRole('button', { name: 'Add effect' }).click();
    assert.equal(await fx.getByLabel('Effect 2 type').inputValue(), 'inner');
    assert.match((await inlineFx()).shadow, /, rgba\(0, 0, 0, 0\.12\) 0px 2px 4px 0px inset$/);
    await fx.getByLabel('Effect 2 type').selectOption('blur');
    let now = await inlineFx();
    assert.equal(now.filter, 'blur(4px)'); assert.doesNotMatch(now.shadow, /inset/);
    // Rows group the way CSS stores them: shadows, then filters, then backdrop.
    await fx.getByRole('button', { name: 'Add effect' }).click();
    assert.equal(await fx.getByLabel('Effect 2 type').inputValue(), 'inner');
    await fx.getByLabel('Effect 2 type').selectOption('backdrop');
    now = await inlineFx();
    assert.equal(now.backdrop, 'blur(12px)'); assert.equal(now.filter, 'blur(4px)'); assert.doesNotMatch(now.shadow, /inset/);
    assert.equal(await fx.getByLabel('Effect 3 type').inputValue(), 'backdrop');
    await fx.getByLabel('Effect 3 type').selectOption('brightness');
    assert.equal((await inlineFx()).backdrop, 'none');
    const slider = fx.getByLabel('Brightness amount');
    await slider.focus(); await page.keyboard.press('ArrowRight');
    now = await inlineFx();
    assert.equal(now.filter, 'blur(4px) brightness(121%)', 'slider commits on release');
    await shot('4-effects');
    await fx.getByRole('button', { name: 'Remove effect 1' }).click();
    assert.equal((await inlineFx()).shadow, 'none', 'removing the last shadow overrides the stylesheet one');
    await fx.getByLabel('Effect 1 type').selectOption('custom');
    await fx.getByLabel('Effect 1 CSS').fill('blur(2px) url(#noise)');
    await fx.getByLabel('Effect 1 CSS').press('Enter');
    assert.equal(await fx.getByLabel('Effect 1 type').inputValue(), 'blur', 'parsable custom CSS becomes fields');
    assert.equal(await fx.getByLabel('Effect 2 type').inputValue(), 'custom', 'unparsable CSS is kept as Custom CSS');
    await fx.getByRole('button', { name: 'Reset effects to stylesheet' }).click();
    now = await inlineFx();
    assert.deepEqual(now, { shadow: '', filter: '', backdrop: '' });
    assert.equal(await fx.locator('.woven-section-meta').textContent(), 'From stylesheet');
    assert.deepEqual(errors, []);
    console.log('PASS: ring + side buttons follow canvas zoom, a double-click on + opens its menu clear of the handle, side + picker shows fitted thumbnails for primitives and the library (labelled, on screen), Effects edits shadows / blur / filters as fields with live scrub and one undo step.');
  } finally { await browser.close(); server.close(); }
})().catch(e => { console.error(e); process.exit(1); });
