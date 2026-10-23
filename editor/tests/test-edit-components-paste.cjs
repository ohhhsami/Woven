/* Insert component on a document-DS page: the library is read from
   design-systems/<id>/paste/snippets.json (ds_paste.py's own extraction), every
   instance is stamped data-ds-paste="ref@hash", and the inserted markup, baked
   into a page or left in the editor's saved edits, passes the DS's own copy of
   `ds_paste.py check`. */
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { execFileSync, spawnSync } = require('node:child_process');
const { chromium } = require('../tools/node_modules/playwright');

const EDITOR = path.join(__dirname, '..');
const PLAIN = '<!doctype html><html><head><link rel="stylesheet" href="styles.css"></head><body>' +
  '<section id="pills"><h2>Pills</h2><div class="ds-sample" data-variant="info"><span class="pill">Info</span></div></section></body></html>';

(async()=>{
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'woven-paste-insert-'));
  const browser = await chromium.launch({ headless: true });
  try {
    const ds = path.join(tmp, 'design-systems', 'woven');
    fs.cpSync(path.join(EDITOR, 'default-design-system'), ds, { recursive: true });
    fs.rmSync(path.join(ds, 'paste'), { recursive: true, force: true });
    execFileSync('python3', [path.join(EDITOR, 'tools/ds/ds_paste.py'), 'snippets', '--ds-dir', ds, '--no-chrome']);
    fs.mkdirSync(path.join(tmp, 'design-systems', 'plain'));
    fs.writeFileSync(path.join(tmp, 'design-systems', 'plain', 'gallery.html'), PLAIN);
    fs.mkdirSync(path.join(tmp, 'source', 'main'), { recursive: true });
    const page = name => path.join(tmp, 'source', 'main', name);
    const shell = body => '<!doctype html><html><head><link rel="stylesheet" href="../../design-systems/woven/all.css"></head><body>\n' + body + '\n</body></html>\n';
    fs.writeFileSync(page('index.html'), shell('<main><p id="anchor">Start</p></main>'));
    const snippets = JSON.parse(fs.readFileSync(path.join(ds, 'paste', 'snippets.json'), 'utf8'));
    const refs = snippets.families.flatMap(f => f.snippets.map(s => s.id + '@' + s.hash));

    const tab = await browser.newPage(); const errors = [];
    tab.on('pageerror', e => errors.push(e.message));
    await tab.route('http://woven.test/**', route => {
      const file = path.join(tmp, decodeURIComponent(new URL(route.request().url()).pathname));
      if (!file.startsWith(tmp) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) return route.fulfill({ status: 404, body: 'missing' });
      const type = { '.html': 'text/html', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }[path.extname(file)] || 'application/octet-stream';
      route.fulfill({ status: 200, contentType: type, body: fs.readFileSync(file) });
    });
    await tab.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await tab.goto('http://woven.test/source/main/index.html');
    for (const name of ['edit-engine.js', 'edit-components.js']) await tab.addScriptTag({ path: path.join(EDITOR, name) });
    const result = await tab.evaluate(async () => {
      const C = WovenComponents, E = WovenEdit;
      const rows = await C.loadCatalog('woven', p => p);
      const anchor = document.getElementById('anchor');
      // the same two calls app.js executeSelectionCommand makes for insert-component
      const inserted = rows.map(def => E.paste(anchor, { outerHTML: C.instance(def, document).outerHTML }, 'after').html);
      const nav = rows.find(d => d.id === 'woven:c-nav/top-menu');
      const sample = C.instance(rows[0], document);
      const local = C.definition('local:x', 'Mine', E.cleanClone(sample).outerHTML);
      const plain = await C.loadCatalog('plain', p => p);
      return {
        rows: rows.map(d => ({ id: d.id, paste: d.paste, stylesheets: d.stylesheets })), inserted,
        logo: C.instance(nav, document).querySelector('img').getAttribute('src'),
        detached: C.detach(C.instance(rows[0], document)).outerHTML.includes('data-ds-paste'),
        local: local.html.includes('data-ds-paste'),
        plain: plain.map(d => ({ id: d.id, paste: d.paste || null })),
      };
    });
    assert.deepEqual(errors, []);
    assert.equal(result.rows.length, refs.length, 'every snippet is offered');
    assert.deepEqual(result.rows.map(d => d.paste), refs);
    assert.equal(result.rows[0].id, 'woven:c-button/primary');
    assert.ok(result.rows[0].stylesheets.includes('/design-systems/woven/all.css'));
    assert.equal(result.logo, '../../design-systems/woven/assets/logo.svg', 'URLs are written relative to the page, like ds_paste expand');
    assert.equal(result.detached, false);
    assert.equal(result.local, false, 'a project component made from an instance is not a snippet');
    assert.deepEqual(result.plain, [{ id: 'plain:pills.info', paste: null }], 'no paste/: the gallery fallback still works');
    result.inserted.forEach((html, i) => assert.ok(html.includes('data-ds-paste="' + refs[i] + '"'), refs[i]));

    // Baked into the markup (Save + agent), and as the editor saves it (replay ops).
    fs.writeFileSync(page('baked.html'), shell(result.inserted.join('\n')));
    const ops = result.inserted.map((html, i) => ({ type: 'insert', anchor: '#anchor', position: 'after', html, key: 'k' + i }));
    fs.writeFileSync(page('saved.html'), shell('<main><p id="anchor">Start</p></main>' +
      '<script data-th-patch="1">(function(){var OPS=' + JSON.stringify(ops).replace(/</g, '\\u003c') + ';if(!OPS||!OPS.length)return;})();</script>'));
    const check = spawnSync('python3', ['-I', path.join(ds, 'paste', 'ds_paste.py'), 'check', page('baked.html'), page('saved.html')], { encoding: 'utf8' });
    assert.equal(check.status, 0, check.stdout + check.stderr);
    assert.equal(check.stdout.trim(), '', 'check reports nothing');
    // check really reads both pages: an edited class is caught in each
    const baked = fs.readFileSync(page('baked.html'), 'utf8'), saved = fs.readFileSync(page('saved.html'), 'utf8');
    fs.writeFileSync(page('baked.html'), baked.replace('class="btn btn--primary"', 'class="btn btn--big"'));
    fs.writeFileSync(page('saved.html'), saved.replace('class=\\"btn btn--primary\\"', 'class=\\"btn btn--big\\"'));
    const drift = spawnSync('python3', ['-I', path.join(ds, 'paste', 'ds_paste.py'), 'check', page('baked.html'), page('saved.html')], { encoding: 'utf8' });
    assert.equal(drift.status, 1);
    assert.equal((drift.stdout.match(/the root lost class btn--primary/g) || []).length, 2, drift.stdout);
    assert.ok(drift.stdout.includes("in the editor's saved edits"), drift.stdout);
    console.log('PASS: ' + refs.length + ' paste snippets offered, stamped on insert, page-relative URLs, detach and local components unstamped, gallery fallback, ds_paste check clean on baked and saved edits.');
  } finally { await browser.close(); fs.rmSync(tmp, { recursive: true, force: true }); }
})().catch(e => { console.error(e); process.exitCode = 1; });
