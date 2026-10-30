/* Edit mode on a COMPONENT design system (the mini fixture DS, built by
   tools/ds/build_ds.py). "From library" and the inspector Add drawer list the
   DS blocks grouped by block in layer order, without shells; the thumbnails
   show the expanded block styled by build/ds.css even though their frames run
   no scripts. An inserted block is expanded markup in the authoring copy, and
   the save writes its <ds-*> tag (plus ds.css and ds-runtime.js when the page
   did not load them). Reloaded for real, the page expands every tag once,
   runs block behaviors, keeps a later text edit on slotted content, and the
   saved tags pass ds_check. A page that already loads the DS gets the insert
   alone. Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { execFileSync, spawnSync } = require('node:child_process');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'woven-component-ds-'));
const ds = path.join(tmp, 'design-systems', 'mini');
const PLAIN = 'source/demo/index.html';
const CONVERTED = 'source/demo/converted.html';
const pages = {
  [PLAIN]: '<!doctype html><html><head><title>Plain</title><style>body{font:16px Arial;margin:0;padding:48px;background:#f4f4f2}</style></head><body><main><p id="sample">Start here</p></main></body></html>',
  [CONVERTED]: '<!doctype html><html><head><title>Converted</title><link rel="stylesheet" href="../../design-systems/mini/build/ds.css"><script src="../../design-systems/mini/build/ds-runtime.js"></script></head>'
    + '<body><main><p id="sample">Start here</p><ds-button variant="outline" id="existing">Existing</ds-button></main></body></html>',
};
const hash = value => crypto.createHash('sha256').update(value).digest('hex').slice(0, 16);
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.js': 'text/javascript' };
const opsOf = html => JSON.parse(html.match(/<script\s+data-th-patch="1">\(function\(\)\{var OPS=(\[[\s\S]*?\]);if\(!OPS/)[1]);
const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (u.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (u.pathname === '/__edit_source') { const html = pages[u.searchParams.get('path')]; return res.end(JSON.stringify({ html, version: hash(html) })); }
    if (u.pathname === '/__edit_components') return res.end(JSON.stringify({ definitions: [], version: 'initial' }));
    if (u.pathname === '/__html_save') {
      let data = ''; for await (const b of req) data += b; const body = JSON.parse(data);
      if (body.expectedVersion !== hash(pages[body.path])) { res.statusCode = 409; return res.end(JSON.stringify({ error: 'Source changed' })); }
      pages[body.path] = body.html; return res.end(JSON.stringify({ ok: true, version: hash(body.html) }));
    }
    return res.end('{}');
  }
  const page = pages[u.pathname.slice(1)];
  if (page) { res.setHeader('content-type', 'text/html'); return res.end(page.replace('<head>', '<head><meta name="woven-source-revision" content="' + hash(page) + '">')); }
  if (u.pathname.startsWith('/design-systems/')) {
    const file = path.join(tmp, decodeURIComponent(u.pathname));
    if (!file.startsWith(ds) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end('missing'); }
    res.setHeader('content-type', TYPES[path.extname(file)] || 'application/octet-stream'); return res.end(fs.readFileSync(file));
  }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
(async () => {
  fs.cpSync(path.join(root, 'tools', 'ds', 'fixtures', 'mini-project', 'design-systems', 'mini'), ds, { recursive: true });
  fs.rmSync(path.join(ds, 'build'), { recursive: true, force: true });
  // A block title may itself hold " / " (sample has "Key / value").
  const sectionSpec = path.join(ds, 'patterns', 'section', 'component.json');
  fs.writeFileSync(sectionSpec, JSON.stringify({ ...JSON.parse(fs.readFileSync(sectionSpec, 'utf8')), title: 'Form / section' }, null, 2));
  execFileSync('python3', [path.join(root, 'tools', 'ds', 'build_ds.py'), '--ds-dir', ds, '--quiet'], { stdio: 'pipe' });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  const openEditor = async filePath => {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto(origin + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    for (const name of ['tools/_shared/node-controls.js','tools/_shared/interaction.js','edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, name) });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo', dsRef: { id: 'mini', version: '1' } }, frames: [], entities: [], tokens: [], library: [], primitives: [] }; });
    let app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
    app = app.replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);',
      'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ZoomOverlay} filePath=' + JSON.stringify(filePath) + ' branch="demo" data=${{nodes:[],edges:[]}} setData=${()=>{}} onClose=${()=>{}}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app });
    await page.waitForFunction(() => document.querySelector('.zoom-overlay iframe')?.contentDocument?.querySelector('meta[name="woven-authoring"]'));
    return { page, frame: page.frameLocator('.zoom-overlay iframe').first(), doc: fn => page.evaluate(fn) };
  };
  const save = async page => {
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await page.waitForFunction(() => document.querySelector('.zoom-tool-save').dataset.dirty === 'false');
  };
  try {
    // 1. Side + "From library" on a page that does not load the DS yet.
    const { page, frame } = await openEditor(PLAIN);
    const shot = async name => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };
    await frame.locator('#sample').click();
    await page.locator('.zoom-slot-plus[data-side="right"]').click();
    await page.getByRole('button', { name: /From library/ }).click();
    const pop = page.locator('.zoom-popover.is-picker');
    await pop.waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('.zoom-popover .woven-component-group > span')].some(n => n.textContent === 'Button'));
    assert.deepEqual(await pop.locator('.woven-component-group > span').allTextContents(),
      ['Stack', 'Button', 'Filter chip', 'Icon', 'Input affix', 'Select', 'Field', 'Card', 'Table', 'Filter bar', 'Panel', 'Form / section'],
      'blocks grouped by block, layer by layer, shells left out');
    assert.equal(await pop.locator('.woven-edit-component-list button > span').last().textContent(), 'With action');
    assert.deepEqual((await pop.locator('.woven-edit-component-list button > span').allTextContents()).slice(2, 5), ['Primary', 'Outline with icon', 'Text']);
    const rows = await page.evaluate(() => WovenComponents.loadCatalog('mini', apiUrl));
    const primary = rows.find(r => r.id === 'mini:button/primary');
    assert.equal(primary.name, 'Button / Primary');
    assert.equal(primary.html, '<ds-button label="Save"></ds-button>', 'a row is the block\'s <ds-*> source');
    assert.match(primary.expanded, /^<button class="btn btn--primary" type="button" data-ds="button" /, 'and the markup the runtime renders');
    assert.deepEqual(primary.stylesheets, ['/design-systems/mini/build/ds.css']);
    assert.deepEqual(primary.scripts, ['/design-systems/mini/build/ds-runtime.js']);
    assert.equal(rows.find(r => r.id === 'mini:card/with-actions').html, '<ds-card title="Orders"><ds-button variant="text" slot="actions">Clear</ds-button><p>Body</p></ds-card>');
    // Thumbnails: script-free frames that still show the styled block.
    await page.waitForFunction(() => [...document.querySelectorAll('.zoom-popover .woven-edit-component-preview iframe')].slice(0, 5).every(f => f.style.opacity === '1'));
    const thumb = await page.evaluate(() => {
      const card = [...document.querySelectorAll('.zoom-popover .woven-edit-component-list button')].find(b => b.getAttribute('aria-label') === 'Button / Primary');
      const f = card.querySelector('iframe'), btn = f.contentDocument.querySelector('.btn');
      return { sandbox: f.getAttribute('sandbox'), ds: btn?.getAttribute('data-ds'), text: btn?.textContent, bg: btn && getComputedStyle(btn).backgroundColor,
        box: btn && btn.getBoundingClientRect().width, tags: f.contentDocument.querySelectorAll('ds-button').length };
    });
    assert.ok(thumb.box > 20, 'thumbnail has a real size');
    delete thumb.box;
    assert.deepEqual(thumb, { sandbox: 'allow-same-origin', ds: 'button', text: 'Save', bg: 'rgb(31, 91, 216)', tags: 0 }, 'thumbnail renders the expanded, styled block');
    await shot('1-library-blocks');
    await pop.getByRole('button', { name: 'Card / With actions', exact: true }).click();
    const card = frame.locator('.card[data-ds="card"]');
    await card.waitFor();
    assert.deepEqual(await card.evaluate(n => ({ title: n.querySelector('.card__title')?.textContent, action: n.querySelector('.card__actions .btn--text')?.textContent,
      body: n.querySelector('p')?.textContent, component: n.hasAttribute('data-woven-component'), tags: n.ownerDocument.querySelectorAll('ds-card,ds-button').length,
      css: [...n.ownerDocument.querySelectorAll('link[rel="stylesheet"]')].some(l => new URL(l.href).pathname === '/design-systems/mini/build/ds.css'),
      radius: getComputedStyle(n.querySelector('.btn')).borderTopLeftRadius })),
    { title: 'Orders', action: 'Clear', body: 'Body', component: false, tags: 0, css: true, radius: '999px' }, 'the authoring copy shows the expanded block, styled by ds.css');

    // A later text edit on slotted content survives the reload below.
    await card.locator('p').dblclick();
    await card.locator('p[contenteditable]').fill('Body edited');
    await card.locator('p').press('Enter');

    // 2. Left Library lists the same blocks; insert a button and a filter chip.
    await frame.locator('#sample').click();
    await page.getByRole('button', { name: 'Add', exact: true }).click();
    await page.getByLabel('Component library').selectOption('ds');
    await page.waitForFunction(() => [...document.querySelectorAll('.woven-edit-library .woven-component-group > span')].some(n => n.textContent === 'Card'));
    for (const name of ['Button / Primary', 'Filter chip / Default']) {
      await page.getByLabel('Search components').fill(name.split(' / ')[0]);
      await page.locator('.woven-edit-library .woven-edit-component-list').getByRole('button', { name, exact: true }).click();
    }
    assert.equal(await frame.locator('[data-ds="button"].btn--primary').count(), 1);
    assert.equal(await frame.locator('[data-ds="filter-chip"]').count(), 1);
    await page.getByRole('tab', { name: 'Layers', exact: true }).click();
    const placed = await frame.locator('main > [data-ds]').evaluateAll(ns => ns.map(n => n.getAttribute('data-ds')));
    assert.deepEqual([...placed].sort(), ['button', 'card', 'filter-chip']);
    await save(page);
    await shot('2-saved');

    const saved = pages[PLAIN];
    const ops = opsOf(saved);
    const inserts = ops.filter(op => op.type === 'insert');
    assert.deepEqual(ops.filter(op => op.type === 'stylesheet').map(op => op.href), ['/design-systems/mini/build/ds.css?project=fixture'], 'ds.css is linked once');
    assert.deepEqual(ops.filter(op => op.type === 'script').map(op => op.src), ['/design-systems/mini/build/ds-runtime.js?project=fixture'], 'the DS runtime is loaded once');
    assert.equal(inserts.length, 3);
    for (const op of inserts) {
      assert.match(op.html, /^<ds-(card|button|filter-chip)\b[^>]*\bdata-th-ins="[^"]+"/, 'each insert saves its <ds-*> tag with the insert marker: ' + op.html);
      assert.doesNotMatch(op.html, /data-ds|data-woven-component|class="(card|btn|filter-chip)/, 'never frozen expanded markup: ' + op.html);
    }
    const cardOp = inserts.find(op => op.html.startsWith('<ds-card'));
    assert.match(cardOp.html, /^<ds-card title="Orders" data-woven-id="[^"]+" data-th-ins="[^"]+"><ds-button variant="text" data-woven-id="[^"]+" slot="actions">Clear<\/ds-button><p data-woven-id="[^"]+">Body<\/p><\/ds-card>$/);
    assert.ok(ops.some(op => op.type === 'text' && op.text === 'Body edited'));

    // 3. The saved page, loaded for real: tags expand once, behaviors run, styles apply.
    const live = await browser.newPage();
    live.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await live.goto(origin + '/' + PLAIN);
    await live.waitForFunction(() => document.documentElement.classList.contains('ds-ready') && document.querySelector('.card[data-ds="card"] p')?.textContent === 'Body edited');
    await live.waitForTimeout(300);
    const after = await live.evaluate(() => ({
      tags: [...document.querySelectorAll('*')].filter(n => n.localName.startsWith('ds-')).length,
      blocks: [...document.querySelectorAll('main > [data-ds]')].map(n => n.getAttribute('data-ds')),
      inserted: [...document.querySelectorAll('main > [data-ds]')].every(n => n.hasAttribute('data-th-ins')),
      inited: document.querySelector('[data-ds="filter-chip"]').getAttribute('data-ds-inited'),
      bg: getComputedStyle(document.querySelector('.btn--primary')).backgroundColor,
      violations: DS.violations.map(v => v.code), conflicts: window.__wovenEditConflicts.length,
    }));
    assert.deepEqual(after, { tags: 0, blocks: placed, inserted: true, inited: '1', bg: 'rgb(31, 91, 216)', violations: [], conflicts: 0 },
      'the saved page renders every inserted block once, from the library, where it was placed');
    // The saved tags are valid page source for the DS checker.
    const bakedPath = path.join(tmp, 'source', 'demo', 'baked.html');
    fs.mkdirSync(path.dirname(bakedPath), { recursive: true });
    fs.writeFileSync(bakedPath, '<!doctype html><html><head><link rel="stylesheet" href="../../design-systems/mini/build/ds.css"><script src="../../design-systems/mini/build/ds-runtime.js"></script></head><body><main>'
      + inserts.map(op => op.html.replace(/ data-(th-ins|woven-id)="[^"]*"/g, '')).join('\n') + '</main></body></html>');
    const check = spawnSync('python3', [path.join(root, 'tools', 'ds', 'ds_check.py'), '--ds-dir', ds, '--page', bakedPath, '--json'], { encoding: 'utf8' });
    const report = JSON.parse(check.stdout);
    assert.equal(report.ok, true, check.stdout + check.stderr);
    assert.equal(report.counts.error, 0, check.stdout);

    // 4. A page that already loads the DS: the insert alone, anchored next to an existing block.
    const converted = await openEditor(CONVERTED);
    await converted.frame.locator('#existing').click();
    await converted.page.getByRole('button', { name: 'Add', exact: true }).click();
    await converted.page.getByLabel('Component library').selectOption('ds');
    await converted.page.getByLabel('Search components').fill('Outline');
    await converted.page.locator('.woven-edit-library .woven-edit-component-list').getByRole('button', { name: 'Button / Outline with icon', exact: true }).click();
    await converted.frame.locator('#existing + .btn--outline svg').waitFor();
    await save(converted.page);
    const convertedOps = opsOf(pages[CONVERTED]);
    assert.deepEqual(convertedOps.map(op => op.type), ['insert'], 'no stylesheet or script op when the page already loads the DS');
    assert.match(convertedOps[0].html, /^<ds-button variant="outline" icon="edit" label="Edit" data-woven-id="[^"]+" data-th-ins="[^"]+"><\/ds-button>$/);
    await live.goto(origin + '/' + CONVERTED);
    await live.waitForFunction(() => document.querySelector('#existing + .btn--outline[data-th-ins] svg'));
    assert.equal(await live.evaluate(() => document.querySelectorAll('main > .btn').length), 2);
    assert.deepEqual(errors, []);
    console.log('PASS: component DS blocks are listed by block in layer order with styled script-free thumbnails, insert as expanded markup in the authoring copy, save as <ds-*> tags (with ds.css and the runtime only when the page lacks them), render once with behaviors after reload, keep a slotted text edit, and pass ds_check.');
  } finally { await browser.close(); server.close(); fs.rmSync(tmp, { recursive: true, force: true }); }
})().catch(e => { console.error(e); server.close(); process.exitCode = 1; });
