/* Preview edit mode inspector fields, against an isolated fixture: a value the
   page would drop shows an inline error and is never staged; stroke, fill,
   color picker, opacity, font, weight and grid tracks write values that take;
   Save persists only those. Also: export subtree size + inherited variables,
   the legacy canvas Pending edits Remove / Align, and the Find tab's skipped
   files and null record fields. Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
let source = '<!doctype html><html><head><style>:root{--brand:#126b68;--font-body:Georgia, serif}'
  + 'body{font:16px Arial;margin:0;padding:40px;background:#f4f4f2}'
  + '.hero{background:linear-gradient(90deg, rgb(255, 0, 0), rgb(0, 0, 255));padding:20px;color:white}'
  + '.box{width:220px;padding:10px;margin-top:12px}.grid{display:grid;grid-template-columns:100px 100px 100px;gap:8px;margin-top:12px}'
  + '.scope{--accent-local: rgb(1, 2, 3)}</style></head>'
  + '<body class="scope"><div class="hero" id="hero">Hero text</div><div class="box" id="box">Box text</div>'
  + '<div class="grid" id="grid"><span>a</span><span>b</span><span>c</span></div>'
  + '<p id="scoped" style="color:var(--accent-local)">Scoped</p>'
  + '<div id="window" style="width:300px;height:120px;background:#ddd"><div style="height:600px;width:200px;background:linear-gradient(#bbb,#222)"><div id="window-item" style="height:60px;width:200px;background:#bbb">Item</div></div></div>'
  + '<div id="hug" style="width:300px;background:#ccc;margin-top:12px">Grows with its text</div>'
  + '<img id="pic" alt="" width="40" height="40" style="display:block;margin-top:12px;background:#aaa"></body></html>';
const hash = (value = source) => crypto.createHash('sha256').update(value).digest('hex').slice(0, 16);
const saves = [], exported = [];
const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://fixture');
  const body = async () => { let d = ''; for await (const b of req) d += b; return JSON.parse(d); };
  if (u.pathname === '/__global_fonts/_fontface.css') { res.setHeader('content-type', 'text/css'); return res.end('@font-face{font-family:"Fixture Sans";src:local("Arial")}'); }
  if (u.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (u.pathname === '/__edit_source') return res.end(JSON.stringify({ html: source, version: hash() }));
    if (u.pathname === '/__edit_components') return res.end(JSON.stringify({ definitions: [], version: 'initial' }));
    if (u.pathname === '/__fonts') return res.end(JSON.stringify({ items: u.searchParams.get('scope') === 'global' ? [{ family: 'Fixture Sans', cat: 'sans', cssUrl: '/__global_fonts/_fontface.css' }] : [] }));
    if (u.pathname === '/__html_save') { const b = await body(); saves.push(b); source = b.html; return res.end(JSON.stringify({ ok: true, version: hash() })); }
    if (u.pathname === '/__component_export') { exported.push(await body()); return res.end(JSON.stringify({ ok: true })); }
    if (u.pathname === '/__list_files') return res.end(JSON.stringify({ files: [{ path: 'source/demo/index.html', size: 900 }, { path: 'source/demo/big.js', size: 2600000 }, { path: 'source/demo/gone.js', size: 40 }] }));
    return res.end('{}');
  }
  if (u.pathname === '/source/demo/gone.js') { res.statusCode = 404; return res.end('missing'); }
  if (u.pathname === '/frame.html') { res.setHeader('content-type', 'text/html'); return res.end('<!doctype html><body><main style="display:grid"><div id="a">A</div><div id="b">B</div></main></body>'); }
  if (u.pathname === '/source/demo/index.html') { res.setHeader('content-type', 'text/html'); return res.end(source.replace('<head>', '<head><meta name="woven-source-revision" content="' + hash() + '">')); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div><div id="legacy"></div></body></html>');
});
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } }); const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, name) });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    let app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
    app = app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ZoomOverlay} filePath="source/demo/index.html" branch="demo" data=${{nodes:[],edges:[]}} setData=${()=>{}} onClose=${()=>{}}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app });
    await page.waitForFunction(() => document.querySelector('.zoom-overlay iframe')?.contentDocument?.querySelector('meta[name="woven-authoring"]'));
    const frame = page.frameLocator('.zoom-overlay iframe').first();
    const shot = async name => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };
    const panel = page.locator('.zoom-inspector-panel');
    const history = () => page.evaluate(() => WovenEdit.state(document.querySelector('.zoom-overlay iframe').contentDocument).history.length);
    const inline = (sel, prop) => frame.locator(sel).evaluate((n, p) => n.style[p], prop);
    const computed = (sel, prop) => frame.locator(sel).evaluate((n, p) => getComputedStyle(n)[p], prop);
    const commit = async (label, value) => { const f = panel.getByLabel(label, { exact: true }); await f.fill(value); await f.press('Enter'); };

    // 1. Invalid values: inline error, nothing staged; a valid one applies.
    await frame.locator('#box').click();
    await panel.waitFor();
    let before = await history();
    await commit('Padding', 'qqq');
    assert.match(await panel.locator('.woven-field-error').first().innerText(), /"qqq" is not a valid padding value/);
    assert.equal(await panel.getByLabel('Padding', { exact: true }).getAttribute('aria-invalid'), 'true');
    assert.equal(await inline('#box', 'padding'), '', 'a dropped value is not left on the element');
    assert.equal(await history(), before, 'a dropped value is not staged');
    await commit('Text color', 'notacolor');
    assert.match(await panel.locator('.woven-field-error', { hasText: 'color value' }).innerText(), /Use a hex/);
    await panel.locator('.woven-inspector-more > summary').first().click();
    await commit('Min width', '-5px');
    assert.match(await panel.locator('.woven-field-error', { hasText: 'min-width' }).innerText(), /cannot be negative/);
    assert.equal(await history(), before, 'still nothing staged');
    await shot('1-invalid');
    await commit('Padding', '12');
    assert.equal(await inline('#box', 'padding'), '12px');
    assert.equal(await panel.locator('.woven-field-error', { hasText: 'padding' }).count(), 0, 'error clears once a value takes');
    assert.equal(await history(), before + 1);
    // The engine refuses on its own too, for every caller.
    assert.deepEqual(await page.evaluate(() => WovenEdit.applyStyles(document.querySelector('.zoom-overlay iframe').contentDocument.getElementById('box'), { color: 'nope', gap: '4px' })), { gap: '4px' });

    // 2. Stroke on a borderless element becomes a visible 1px solid line.
    await commit('Stroke', '#ff0000');
    assert.equal(await inline('#box', 'borderStyle'), 'solid');
    assert.equal(await inline('#box', 'borderWidth'), '1px');
    assert.equal(await computed('#box', 'borderTopColor'), 'rgb(255, 0, 0)');

    // 3. Color picker: free color + opacity + tokens; moving paints, one edit records.
    await panel.getByRole('button', { name: 'Color picker for Fill' }).click();
    const pop = panel.getByRole('dialog', { name: 'Fill color' });
    await pop.waitFor();
    assert.ok(await pop.getByRole('button', { name: /--brand/ }).count(), 'tokens sit alongside the picker');
    before = await history();
    await pop.getByLabel('Fill color picker').evaluate(n => { const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; set.call(n, '#00ff00'); n.dispatchEvent(new Event('input', { bubbles: true })); });
    assert.equal(await computed('#box', 'backgroundColor'), 'rgb(0, 255, 0)', 'the picker previews live');
    assert.equal(await history(), before, 'previewing records nothing');
    await pop.getByLabel('Fill color picker').evaluate(n => n.dispatchEvent(new Event('change', { bubbles: true })));
    assert.equal(await history(), before + 1, 'closing the picker records one edit');
    assert.equal(await inline('#box', 'backgroundColor'), 'rgb(0, 255, 0)');
    const alpha = pop.getByLabel('Fill opacity');
    await alpha.focus(); for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowLeft');
    assert.equal(await inline('#box', 'backgroundColor'), 'rgba(0, 255, 0, 0.97)', 'opacity composes rgba and commits on release');
    await shot('3-color-picker');
    await pop.getByRole('button', { name: /--brand/ }).click();
    assert.equal(await inline('#box', 'backgroundColor'), 'var(--brand)');

    // 4. Opacity: decimals are fractions, whole numbers percent, slider commits on release.
    await commit('Opacity', '0.5');
    assert.equal(await inline('#box', 'opacity'), '0.5');
    await commit('Opacity', '40');
    assert.equal(await inline('#box', 'opacity'), '0.4');
    const op = panel.getByLabel('Opacity amount');
    before = await history();
    await op.focus(); await page.keyboard.press('ArrowRight');
    assert.equal(await inline('#box', 'opacity'), '0.41'); assert.equal(await history(), before + 1);

    // 5. Font: DS variables, page fonts and the library; weight is a 100-900 select.
    const font = panel.getByLabel('Font family', { exact: true });
    await font.click();
    await panel.getByRole('listbox', { name: 'Fonts' }).waitFor();
    assert.ok(await panel.getByRole('option', { name: '--font-body' }).count(), 'DS font variables are offered');
    await panel.getByRole('option', { name: '--font-body' }).click();
    assert.equal(await inline('#box', 'fontFamily'), 'var(--font-body)');
    await font.click();
    await panel.getByRole('option', { name: /Fixture Sans/ }).waitFor();
    await shot('5-font');
    await panel.getByRole('option', { name: /Fixture Sans/ }).click();
    assert.equal(await inline('#box', 'fontFamily'), '"Fixture Sans", sans-serif');
    assert.equal(await frame.locator('link[href*="_fontface.css"]').count(), 1, 'a library face brings its stylesheet');
    await font.fill('Times New Roman, serif'); await font.press('Enter');
    assert.equal(await inline('#box', 'fontFamily'), '"Times New Roman", serif');
    await panel.getByLabel('Font weight').selectOption('700');
    assert.equal(await inline('#box', 'fontWeight'), '700');

    // 6. Fill over a stylesheet gradient: shows it, writes the color longhand only.
    await frame.locator('#hero').click({ position: { x: 300, y: 10 } });
    assert.match(await panel.getByLabel('Fill', { exact: true }).getAttribute('placeholder'), /linear-gradient/);
    assert.match(await panel.innerText(), /gradient paints over this color/);
    await commit('Fill', '#00ff00');
    assert.equal(await inline('#hero', 'backgroundColor'), 'rgb(0, 255, 0)');
    assert.match(await computed('#hero', 'backgroundImage'), /linear-gradient/, 'the stylesheet gradient survives');
    await commit('Fill', 'linear-gradient(red, blue)');
    assert.equal(await inline('#hero', 'backgroundImage'), 'linear-gradient(red, blue)');
    await commit('Stroke weight', '3');
    assert.equal(await inline('#hero', 'borderStyle'), 'solid', 'a stroke weight also makes the stroke visible');
    assert.equal(await computed('#hero', 'borderTopWidth'), '3px');

    // 7. Grid tracks: N x size builder.
    await frame.locator('#grid').click({ position: { x: 340, y: 5 } });
    await panel.locator('.woven-inspector-more').first().evaluate(n => { n.open = true; });
    assert.equal(await panel.getByLabel('Columns count').getAttribute('placeholder'), '3', 'the count starts from the rendered tracks');
    await commit('Columns count', '4');
    assert.equal(await inline('#grid', 'gridTemplateColumns'), 'repeat(4, 1fr)');
    await shot('7-tracks');

    // 7b. Overflow: crop and scroll write one value, reset returns to the
    // stylesheet, and a scrolling frame takes a real wheel in edit mode.
    // The free corner, measured: the overlay may show the page zoomed out.
    const selectWindow = async () => { const b = await frame.locator('#window').boundingBox(); await frame.locator('#window').click({ position: { x: b.width - 3, y: 3 } }); };
    await frame.locator('#window').scrollIntoViewIfNeeded();
    await selectWindow();
    const overflow = panel.getByLabel('Overflow', { exact: true });
    assert.equal(await overflow.inputValue(), '', 'an untouched frame follows its stylesheet');
    assert.match(await overflow.locator('option[value=""]').innerText(), /From stylesheet: Visible/);
    const host = page.locator('.zoom-iframe-host');
    const hostTop = () => host.evaluate(n => n.scrollTop);
    const windowTop = () => frame.locator('#window').evaluate(n => n.scrollTop);
    const wheelOverWindow = async () => {
      const b = await frame.locator('#window').boundingBox();
      await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
      await page.mouse.wheel(0, 90);
      await page.waitForTimeout(120);
    };
    before = await history();
    await overflow.selectOption('crop');
    assert.equal(await inline('#window', 'overflow'), 'hidden');
    assert.equal(await history(), before + 1, 'choosing records one edit');
    assert.equal(await overflow.inputValue(), 'crop');
    const cropped = await frame.locator('#window').evaluate(n => { const c = n.firstElementChild.getBoundingClientRect(), f = n.getBoundingClientRect(), d = n.ownerDocument; return d.elementFromPoint(f.left + 5, f.bottom + 4)?.closest('#window') ? 'hit' : c.height > f.height ? 'cropped' : 'short'; });
    assert.equal(cropped, 'cropped', 'content past the edge is cut and cannot be clicked');
    await shot('7b-overflow-crop');
    await wheelOverWindow();
    assert.equal(await windowTop(), 0, 'a wheel does not move a cropped frame');
    await overflow.selectOption('y');
    assert.equal(await computed('#window', 'overflowY'), 'auto');
    assert.equal(await computed('#window', 'overflowX'), 'hidden');
    assert.equal(await panel.locator('.woven-overflow + .woven-edit-note').count(), 0, 'no note once content really overflows');
    await shot('7b-overflow-scroll');
    const hostBefore = await hostTop();
    await wheelOverWindow();
    assert.ok(await windowTop() > 0, 'the wheel scrolls the frame in edit mode');
    assert.equal(await hostTop(), hostBefore, 'the editor view stays put while the frame scrolls');
    // The ring on a child follows the scroll, and the wheel leaves at the end.
    await frame.locator('#window').evaluate(n => { n.scrollTop = 0; });
    await page.keyboard.press('Escape');
    await frame.locator('#window-item').click({ position: { x: 3, y: 3 } });
    const ringTop = () => page.locator('.zoom-selection-ring').evaluate(n => parseFloat(n.style.top));
    const ringBefore = await ringTop();
    await wheelOverWindow();
    assert.ok(await ringTop() < ringBefore, 'the selection ring follows the scrolling frame');
    // At 100% the editor view has room to pan; fitted, it has none.
    await page.locator('.zoom-canvas-pct').click();
    await frame.locator('#window').scrollIntoViewIfNeeded();
    await frame.locator('#window').evaluate(n => { n.scrollTop = n.scrollHeight; });
    const hostAtEnd = await hostTop();
    await wheelOverWindow();
    assert.ok(await hostTop() > hostAtEnd, 'at the end of the frame the wheel moves on to the editor view');
    await page.keyboard.press('Escape');
    await selectWindow();
    assert.ok(await windowTop() > 0, 'the frame is still scrolled from the wheel');
    await overflow.selectOption('crop');
    assert.equal(await windowTop(), 0, 'a frame the wheel can no longer move does not stay scrolled');
    await overflow.selectOption('x');
    assert.equal(await computed('#window', 'overflowX'), 'auto');
    assert.match(await panel.locator('.woven-overflow + .woven-edit-note').innerText(), /Nothing overflows yet.*maximum width/, 'an axis with nothing to scroll says what to change');
    await overflow.selectOption('both');
    assert.equal(await inline('#window', 'overflow'), 'auto');
    assert.match(await overflow.locator('option[value=""]').innerText(), /^From stylesheet$/, 'with a choice set the first option is the reset');
    before = await history();
    await overflow.selectOption('');
    assert.equal(await inline('#window', 'overflow'), '');
    assert.equal(await computed('#window', 'overflowY'), 'visible', 'reset returns to the stylesheet');
    assert.equal(await history(), before + 1);
    await overflow.selectOption('y');
    // A frame that hugs its content has nothing to scroll: the panel says so.
    await page.keyboard.press('Escape');
    await frame.locator('#hug').click();
    await overflow.selectOption('crop');
    assert.match(await panel.locator('.woven-overflow + .woven-edit-note').innerText(), /Nothing overflows yet.*width or height/);
    await shot('7b-overflow-note');
    // Images draw their own box, so they do not offer it.
    await page.keyboard.press('Escape');
    await frame.locator('#pic').click();
    assert.equal(await overflow.count(), 0, 'no overflow control on a replaced element');
    const rootNote = await page.evaluate(() => {
      const d = document.querySelector('.zoom-overlay iframe').contentDocument, tall = d.createElement('div');
      tall.style.height = '3000px'; d.body.append(tall); d.body.style.overflow = 'hidden';
      const note = WovenEdit.overflowNote(d.body);
      d.body.style.overflow = ''; tall.remove();
      return note;
    });
    assert.equal(rootNote, '', 'a cropped page root measures the viewport, not its own grown box');

    // Save persists what took and nothing that was refused.
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await page.waitForFunction(() => !WovenEdit.state(document.querySelector('.zoom-overlay iframe').contentDocument).dirty);
    const saved = saves.at(-1).html;
    // A style edit on plain markup is written on the element ("padding: 12px");
    // one that cannot be written stays a replay op ("padding":"12px").
    for (const [prop, value] of [['padding', '12px'], ['border-style', 'solid'], ['opacity', '0.41'], ['font-weight', '700'], ['grid-template-columns', 'repeat(4, 1fr)'], ['overflow', 'hidden auto'], ['overflow', 'hidden'], ['background-image', 'linear-gradient(red, blue)']]) {
      assert.ok(saved.includes(prop + ': ' + value) || saved.includes('"' + prop + '":"' + value + '"'), 'the save keeps ' + prop + ': ' + value);
    }
    assert.ok(saved.includes('"type":"stylesheet"'), 'saved ops include the stylesheet link');
    for (const refused of ['qqq', 'notacolor', '-5px']) assert.ok(!saved.includes(refused), 'saved ops never carry ' + refused);

    // 8. Export: number + unit size, ancestor variables on the wrapper when asked.
    await frame.locator('#scoped').click();
    await page.getByRole('button', { name: /Export selection/ }).click();
    const exp = page.locator('.zoom-export-panel');
    await exp.locator('input').first().fill('scoped-card');
    await exp.getByLabel('Export width unit').selectOption('px');
    await exp.getByLabel('Export width', { exact: true }).fill('320');
    await exp.getByRole('button', { name: 'Export', exact: true }).click();
    await page.waitForTimeout(300);
    let wrap = /<body>\s*<div style="([^"]*)">/.exec(exported.at(-1).html)[1];
    assert.match(wrap, /width:320px/);
    assert.match(wrap, /--accent-local: rgb\(1, 2, 3\)/, 'inherited variables ride on the wrapper');
    assert.match(exported.at(-1).html, /:root \{\n {2}--brand: #126b68;/, 'checked: :root variables are harvested');
    // Still in the export tool: picking a layer opens the panel at its size.
    await frame.locator('#scoped').click();
    await exp.waitFor();
    assert.match(await exp.getByLabel('Export width', { exact: true }).inputValue(), /^\d+$/, 'the picked width prefills as a number');
    assert.equal(await exp.getByLabel('Export width unit').inputValue(), 'px');
    await exp.locator('input').first().fill('scoped-bare');
    await exp.getByLabel('Export width unit').selectOption('auto');
    await exp.getByLabel('Export height unit').selectOption('auto');
    await exp.getByText('Inherit ancestor CSS variables').click();
    await exp.getByRole('button', { name: 'Export', exact: true }).click();
    await page.waitForTimeout(300);
    assert.ok(!/:root \{\n {2}--/.test(exported.at(-1).html), 'unchecked: no harvested :root variables');
    assert.ok(!/<body>\s*<div style=/.test(exported.at(-1).html), 'Auto size and no variables: no wrapper style');

    // 9. Legacy canvas Pending edits: Remove reloads the frame and replays the rest; Align keeps sizing.
    await page.evaluate(() => {
      const host = document.getElementById('legacy');
      host.innerHTML = '<div class="frame" data-frame-id="f1"><iframe src="/frame.html" style="width:300px;height:100px"></iframe></div>';
    });
    await page.waitForFunction(() => document.querySelector('[data-frame-id="f1"] iframe').contentDocument?.getElementById('b'));
    const e1 = { frameId: 'f1', selector: '#a', kind: 'style', styles: { color: 'rgb(255, 0, 0)' } };
    const e2 = { frameId: 'f1', selector: '#b', kind: 'style', styles: { color: 'rgb(0, 0, 255)' } };
    await page.evaluate(([a, b]) => { applyEditToFrame(a); applyEditToFrame(b); window.__oldFrameDoc = document.querySelector('[data-frame-id="f1"] iframe').contentDocument; reloadFrameWithEdits('f1', [b]); }, [e1, e2]);
    await page.waitForFunction(() => { const d = document.querySelector('[data-frame-id="f1"] iframe').contentDocument; return d !== window.__oldFrameDoc && d?.getElementById('b')?.style.color === 'rgb(0, 0, 255)'; });
    assert.equal(await page.evaluate(() => document.querySelector('[data-frame-id="f1"] iframe').contentDocument.getElementById('a').style.color), '', 'the removed edit is gone');
    const aligned = await page.evaluate(() => new Promise(resolve => {
      const host = document.createElement('div'); document.body.append(host);
      const picked = { frameId: 'f1', selector: '#a', rect: { w: 100, h: 20 }, parent: { tag: 'main', layout: { display: 'grid' } } };
      const edits = [{ kind: 'style', frameId: 'f1', selector: '#a', styles: { widthMode: 'fixed', width: '120px', widthFixed: 120 } }];
      ReactDOM.createRoot(host).render(html`<${InspectorPanel} picked=${picked} tool="select" edits=${edits} onStyle=${resolve} onMove=${() => {}}/>`);
      setTimeout(() => host.querySelector('button[title="Left"]').click(), 50);
    }));
    assert.deepEqual(aligned, { widthMode: 'fixed', width: '120px', widthFixed: 120, justifySelf: 'start' }, 'Align keeps earlier sizing edits');
    assert.equal(await page.evaluate(() => typeof updateSource), 'undefined');

    // 10. Find: skipped files are reported; a null field takes a typed value.
    const found = await page.evaluate(() => wovenFindSearch('source/demo', 'zzz-no-hit', false));
    assert.deepEqual(found.skipped.map(f => f.path), ['source/demo/big.js', 'source/demo/gone.js']);
    assert.match(found.skipped[0].reason, /too large \(2\.6 MB\)/);
    assert.match(found.skipped[1].reason, /could not be read \(404\)/);
    assert.equal(found.scanned, 1);
    assert.deepEqual(await page.evaluate(() => ['Alice "A"', '42', 'true', '', 'null'].map(v => wovenFindLiteral({ type: 'null', raw: 'null', key: 'k' }, v))),
      ['"Alice \\"A\\""', '42', 'true', 'null', 'null']);
    assert.deepEqual(errors, []);
    console.log('PASS: inspector fields refuse values the page would drop (inline reason, nothing staged), stroke turns solid, color picker previews and records once, opacity / font / weight / grid tracks write valid CSS, fill keeps stylesheet gradients, overflow crops, scrolls with a real wheel and resets, Save persists only applied values; export size + inherited variables; legacy Remove replays the rest and Align keeps sizing; Find reports skipped files and fills null fields.');
  } finally { await browser.close(); server.close(); }
})().catch(e => { console.error(e); process.exit(1); });
