/* Catalog board, against an isolated fixture: the board payload is built by
   taste.board() from the repo's own catalog (a temp workspace, so no user
   data), plus a waiting Caretaker find, a font and an own pin with neutral
   names. A stub serves it and keeps taste notes in memory; every POST is
   captured. Checks: the board opens on Suggestions (the Caretaker's find,
   with its Add action); My taste holds the own pin and the first-visit taste
   strip; the Catalog list's masonry in several columns that does not move
   when more cards load; Vibes / Patterns and family chips; like from the
   card, and the liked card then on My taste; the pin detail (tag added,
   cycled and scoped; notes with #tag and [[link]] completion; a box drawn on
   the image); remove with undo (never a dislike); an image added from a file;
   "Not my taste" on the find turns it down, it moves to My taste, and the
   empty Suggestions list can start the Caretaker; no overflow at 1280 and 760
   wide; dark mode renders. Set SHOTS=<dir> to save
   screenshots, BOARD_FIXTURE=<file> to use another payload. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const repo = path.join(root, '..');
const shots = process.env.SHOTS || '';

function buildFixture() {
  if (process.env.BOARD_FIXTURE) return JSON.parse(fs.readFileSync(process.env.BOARD_FIXTURE, 'utf8'));
  const py = `
import json, sys, tempfile
sys.path.insert(0, ${JSON.stringify(root)})
import serve, taste
serve.WORKSPACE_DIR = tempfile.mkdtemp()
print(json.dumps(taste.board()))`;
  const data = JSON.parse(execFileSync('python3', ['-c', py], { maxBuffer: 64 << 20 }).toString());
  const img = data.items.find(i => i.images.length).images[0];
  data.items.unshift(
    { id: 'p:aesthetic-sample-signal', source: 'proposal', family: 'aesthetic', kind: 'vibe', title: 'Sample signal noise',
      summary: 'Found on three recent studio sites: hairline grids broken by one loud scanned texture per page.',
      images: [img], status: 'pending', runKey: 'muse-1', button: 'Add to catalog', deliverable: 'entry', createdAt: Date.now() / 1000, labels: [] },
    { id: 'p:photo-sample-dawn-img', source: 'proposal', family: 'photo', kind: 'vibe', title: 'New image: Sample dawn',
      summary: 'Sample image this entry declares but never had.', images: [img], status: 'pending', runKey: 'backfill-1',
      button: 'Add image', deliverable: 'image', createdAt: Date.now() / 1000 - 60, labels: [] },
    { id: 'f:sample-sans', source: 'font', family: 'font', kind: 'vibe', title: 'Sample Sans', summary: 'A test family.',
      images: [], font: { family: 'Georgia', cssUrl: '', cat: 'serif', roles: ['display'], weights: [400, 700], hasItalic: true },
      labels: ['serif', 'display'] },
    { id: 'o:sample000001', source: 'own', family: '', kind: '', title: 'Sample reference shot', summary: '',
      images: [{ ...img, src: '/__taste/file/o--sample000001/image-1.png' }], createdAt: Date.now() / 1000 });
  for (const it of data.items) it.taste = {};
  data.tastes = [{ slug: 'mine', name: 'Mine', brand: false, marks: 0 },
                 { slug: 'sample-co', name: 'Sample Co', brand: true, marks: 0, description: 'A calm portal brand.', projects: [{ id: 'sample-portal', label: 'Sample portal' }], designSystems: [] }];
  return data;
}

const board = buildFixture();
board.tastes = board.tastes || [{ slug: 'mine', name: 'Mine', brand: false, marks: 0 }];
const notesBy = { mine: {} };           // marks per taste
const notes = notesBy.mine;
const tasteOf = (t) => (board.tastes.some(x => x.slug === t) ? t : 'mine');
const posts = [];
const os = require('node:os');
let VIDEO = '';
try {
  VIDEO = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'board-video-')), 'video-1.webm');
  execFileSync('ffmpeg', ['-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=10', '-t', '2',
                          '-c:v', 'libvpx-vp9', '-b:v', '200k', VIDEO]);
} catch { VIDEO = ''; }
const fileFor = (src) => {
  const p = decodeURIComponent(src.split('?')[0]);
  if (VIDEO && /\.webm$/.test(p)) return VIDEO;
  if (p.startsWith('/catalog/')) return path.join(repo, p);
  if (p.startsWith('/__taste/file/')) return path.join(repo, 'catalog', board.items.find(i => i.images.length && i.source === 'entry').images[0].src.slice('/catalog/'.length));
  if (p.startsWith('/__caretaker/file/') && process.env.CARETAKER_DIR) return path.join(process.env.CARETAKER_DIR, 'proposals', ...p.split('/').slice(3));
  return '';
};
const tagsAll = (n) => {
  const have = new Set((n.tags || []).map(t => t.tag));
  const extra = [...((n.notes || '').matchAll(/(?<![\w&/#])#([A-Za-z][\w/-]{0,39})/g))].map(m => m[1].toLowerCase())
    .filter(t => !have.has(t)).map(t => ({ tag: t, pol: 0, scope: n.family || 'global', fromNotes: true }));
  return [...(n.tags || []), ...extra];
};
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  const json = (o, code = 200) => { res.statusCode = code; res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(o)); };
  if (req.method !== 'GET') {
    const chunks = [];
    req.on('data', c => { chunks.push(c); });
    req.on('end', () => {
      const raw = Buffer.concat(chunks);
      if (u.pathname === '/__taste/own-file') {
        posts.push({ path: u.pathname, body: { name: u.searchParams.get('name'), taste: u.searchParams.get('taste'), bytes: raw.length } });
        const item = { id: 'o:upv' + posts.length, source: 'own', family: '', kind: '', title: u.searchParams.get('name'), summary: '',
                       images: [{ src: '/__taste/file/o--upv/video-1.webm', type: 'video', thumb: '', w: 320, h: 180, exists: true }],
                       createdAt: Date.now() / 1000, taste: {}, home: tasteOf(u.searchParams.get('taste')) };
        board.items.unshift(item);
        return json({ ok: true, item });
      }
      const body = raw.toString('utf8');
      const b = body ? JSON.parse(body) : {};
      posts.push({ path: u.pathname, body: b });
      if (u.pathname === '/__taste/pin') {
        const t = tasteOf(b.taste);
        const bucket = (notesBy[t] = notesBy[t] || {});
        const n = bucket[b.id] || { id: b.id, family: b.family, title: b.title };
        for (const k of ['pol', 'tags', 'regions', 'notes']) if (k in b) n[k] = b[k];
        if (b.tags) n.tags = b.tags.map(t => ({ tag: String(t.tag).toLowerCase(), pol: t.pol || 0, scope: t.scope || n.family || 'global' }));
        bucket[b.id] = n;
        const view = { ...n, tagsAll: tagsAll(n), links: [...((n.notes || '').matchAll(/\[\[([^\]]+)\]\]/g))].map(m => m[1]) };
        return json({ ok: true, note: view });
      }
      if (u.pathname === '/__taste/brands' && b.op === 'create') {
        const slug = b.name.toLowerCase().replace(/[^a-z0-9]+/g, '-');
        board.tastes.push({ slug, name: b.name, brand: true, marks: 0, description: '', projects: [], designSystems: [] });
        return json({ ok: true, brand: { slug, name: b.name } });
      }
      if (u.pathname === '/__taste/parts') {
        const from = board.items.find(i => i.id === b.id);
        const items = b.parts.map((p, k) => ({ id: 'o:part' + posts.length + k, source: 'own', family: b.family, kind: 'vibe',
          title: (p.tag ? p.tag + ', from ' : 'Part of ') + b.title, summary: '', images: from.images.slice(0, 1),
          createdAt: Date.now() / 1000, home: tasteOf(b.taste), part: { of: b.id, title: b.title },
          taste: { pol: p.pol, tags: p.tag ? [{ tag: p.tag, pol: p.pol, scope: p.scope }] : [] } }));
        board.items = [...items, ...board.items.filter(i => i !== from)];
        board.removed = [...(board.removed || []), { id: from.id, title: from.title }];
        board.__trash = [...(board.__trash || []), from];
        return json({ ok: true, items, removed: [b.id] });
      }
      if (u.pathname === '/__taste/remove') {
        const gone = board.items.filter(i => b.ids.includes(i.id));
        board.items = board.items.filter(i => !b.ids.includes(i.id));
        board.removed = [...(board.removed || []), ...gone.map(i => ({ id: i.id, title: i.title }))];
        board.__trash = [...(board.__trash || []), ...gone];
        return json({ ok: true, removed: b.ids, errors: [] });
      }
      if (u.pathname === '/__taste/restore') {
        const back = (board.__trash || []).filter(i => b.ids.includes(i.id));
        board.items = [...back, ...board.items];
        board.__trash = (board.__trash || []).filter(i => !b.ids.includes(i.id));
        board.removed = (board.removed || []).filter(r => !b.ids.includes(r.id));
        return json({ ok: true, restored: b.ids, errors: [] });
      }
      const sm = u.pathname.match(/^\/__caretaker\/proposals\/([a-z0-9-]+)\/(samples|more)$/);
      if (sm) {
        const it = board.items.find(i => i.id === 'p:' + sm[1]);
        if (it && sm[2] === 'samples') { const im = it.images.find(x => x.key === b.sample); if (im) im.pick = b.pick; }
        if (it && sm[2] === 'more') it.moreRun = 'muse-more-1';
        return json({ ok: true });
      }
      const pm = u.pathname.match(/^\/__caretaker\/proposals\/([a-z0-9-]+)\/(reject|accept)$/);
      if (pm) {
        const it = board.items.find(i => i.id === 'p:' + pm[1]);
        if (it && pm[2] === 'reject') Object.assign(it, { status: 'rejected', reason: b.reason || '' });
        if (it && pm[2] === 'accept') board.items = board.items.filter(i => i !== it);
        return json({ ok: true, id: pm[1] });
      }
      if (u.pathname === '/__taste/region') {
        board.regions = b.delete ? (board.regions || []).filter(r => r.name !== b.name)
          : [...(board.regions || []), { name: b.name, members: b.members, pol: b.pol || 0 }];
        return json({ ok: true });
      }
      if (u.pathname === '/__taste/own') {
        const src = board.items.find(i => i.images.length && i.source === 'entry').images[0];
        const item = { id: 'o:new' + posts.length, source: 'own', family: '', kind: '', title: b.title || 'Untitled pin',
                       summary: '', images: [src], createdAt: Date.now() / 1000, taste: {}, home: tasteOf(b.taste) };
        board.items.unshift(item);
        return json({ ok: true, item });
      }
      return json({ ok: true });
    });
    return;
  }
  if (u.pathname === '/__catalog/board') {
    const { __trash, ...out } = board;
    const t = tasteOf(u.searchParams.get('taste'));
    const view = (n) => (n ? { pol: n.pol || 0, tags: tagsAll(n), regions: (n.regions || []).length } : null);
    out.active = t;
    out.items = board.items.map(it => {
      const own = view((notesBy[t] || {})[it.id]);
      const row = { ...it, taste: own || (t === 'mine' && it.status === 'rejected' && (it.forTaste || 'mine') === 'mine' ? it.taste : {}) };
      if (t !== 'mine' && notes[it.id]) row.mine = view(notes[it.id]);
      return row;
    });
    return json(out);
  }
  if (u.pathname === '/__taste/pin') {
    const id = u.searchParams.get('id');
    const n = (notesBy[tasteOf(u.searchParams.get('taste'))] || {})[id] || { id };
    return json({ ok: true, note: { ...n, tagsAll: tagsAll(n), links: [], backlinks: [] } });
  }
  if (u.pathname.startsWith('/__global_fonts/') && process.env.FONTS_DIR) {
    const f = path.join(process.env.FONTS_DIR, path.basename(u.pathname));
    if (fs.existsSync(f)) { res.setHeader('content-type', f.endsWith('.css') ? 'text/css' : 'font/' + path.extname(f).slice(1)); return res.end(fs.readFileSync(f)); }
  }
  if (u.pathname === '/__thumb' || u.pathname.startsWith('/catalog/') || u.pathname.startsWith('/__taste/file/') || u.pathname.startsWith('/__caretaker/file/')) {
    const f = fileFor(u.pathname === '/__thumb' ? u.searchParams.get('src') : u.pathname);
    if (f && fs.existsSync(f)) { res.setHeader('content-type', /\.webm$/.test(f) ? 'video/webm' : 'image/png'); return res.end(fs.readFileSync(f)); }
    res.statusCode = 404; return res.end();
  }
  if (u.pathname === '/__gfonts/meta') return json({ ok: true, families: [
    { family: 'Sample Display', category: 'Display', designers: ['A. Type'], dateAdded: '2026-10-01', weights: [400, 700], hasItalic: false, axes: [], classifications: ['display'] },
    { family: 'Georgia', category: 'Serif', designers: [], dateAdded: '2020-01-01', weights: [400], axes: [] }] });
  if (u.pathname === '/__gfonts/about') return json({ ok: true, text: 'Sample Display is a loud poster face.', licence: 'SIL Open Font License 1.1' });
  if (u.pathname === '/__fonts') return json({ items: [{ family: 'Georgia', slug: 'sample-sans', ds: 'global', cat: 'serif', roles: ['display'], note: 'A test family.', faces: [], cssUrl: '' }] });
  if (u.pathname.startsWith('/__')) return json({});
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});

const HARNESS = `
function BoardHarness() {
  return html\`<div className="landing-main-inner" style=\${{ padding: '16px 20px' }}><\${CatalogBoard} onOpenCaretaker=\${(it) => { window.__caretakerAsked = it ? it.id : 'open'; }}/></div>\`;
}`;

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 1000 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js', 'board.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${BoardHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('.bd-card').first().waitFor();
    const shot = async (name) => { if (shots) { await page.waitForTimeout(300); await page.screenshot({ path: path.join(shots, name + '.png') }); } };
    const lastPin = () => posts.filter(p => p.path === '/__taste/pin').slice(-1)[0];
    const waitPost = async (where, since = 0) => {
      for (let i = 0; i < 100 && posts.filter(p => p.path === where).length <= since; i++) await page.waitForTimeout(50);
      return posts.filter(p => p.path === where).slice(-1)[0];
    };
    const toList = async (label) => {
      await page.locator('.bd-lists .bd-list', { hasText: label }).click();
      await page.waitForFunction((l) => document.querySelector('.bd-list.is-active').textContent.includes(l), label);
    };
    const cardIds = () => page.evaluate(() => [...document.querySelectorAll('.bd-card')].map(c => c.dataset.cardId));

    if (process.env.SHOTS_ONLY) {
      // Another payload (BOARD_FIXTURE): each list at three widths, with the
      // overflow audit, then a find's detail, Vibes and Fonts.
      for (const l of ['Suggestions', 'My taste', 'Catalog']) {
        await toList(l);
        for (const w of [1440, 1100, 760]) {
          await page.setViewportSize({ width: w, height: 1000 });
          await page.waitForTimeout(400);
          const over = await page.evaluate(() => {
            const rootR = document.querySelector('.bd-root').getBoundingClientRect();
            return [...document.querySelectorAll('.bd-root *')].filter(e => { const r = e.getBoundingClientRect();
              return r.width && (r.right > rootR.right + 1 || r.left < rootR.left - 1) && !e.closest('.bd-starter-row'); })
              .slice(0, 5).map(e => e.className);
          });
          console.log(l, w, (await cardIds()).length, 'cards, overflow:', JSON.stringify(over));
          await shot('real-' + l.replace(' ', '-').toLowerCase() + '-' + w);
        }
        await page.setViewportSize({ width: 1440, height: 1000 });
        const p = page.locator('.bd-card[data-card-id^="p:"]').first();
        if (await p.count()) { await p.click(); await page.locator('.bd-detail').waitFor(); await shot('real-detail-' + l.replace(' ', '-').toLowerCase()); await page.keyboard.press('Escape'); }
      }
      const vibes = page.locator('.bd-filters .ref-filter-chip', { hasText: 'Vibes' });
      if (await vibes.count()) { await vibes.first().click(); await shot('real-vibes'); await vibes.first().click(); }
      const fontCard = page.locator('.bd-card[data-card-id^="f:"]').first();
      if (await fontCard.count()) { await page.locator('.bd-filters-sub .ref-filter-chip').filter({ hasText: /^Fonts$/ }).click(); await shot('real-fonts'); await page.locator('.bd-filters-sub .ref-filter-chip').filter({ hasText: /^Fonts$/ }).click(); }
      assert.deepEqual(errors, [], 'no page errors');
      console.log('ok - shots only');
      return;
    }

    // 0. First visit opens on Suggestions: only the Caretaker's find, with Add.
    assert.match(await page.locator('.bd-list.is-active').textContent(), /Suggestions/, 'opens on Suggestions');
    assert.deepEqual((await cardIds()).sort(), ['p:aesthetic-sample-signal', 'p:photo-sample-dawn-img'], 'Suggestions holds only waiting finds');
    assert.equal(await page.locator('.bd-card[data-card-id="p:aesthetic-sample-signal"] .bd-act[aria-label="Add to catalog"]').count(), 1, 'a find can be added from its card');
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'Sample images' }).click();
    assert.deepEqual(await cardIds(), ['p:photo-sample-dawn-img'], 'chip narrows to sample images for entries already in the catalog');
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'All' }).click();
    await shot('board-suggestions');

    // My taste: the own pin, and the strip that asks for a first yes or no.
    await toList('My taste');
    assert.deepEqual(await cardIds(), ['o:sample000001'], 'My taste holds own pins');
    assert.equal(await page.locator('.bd-starter').count(), 1, 'first visit shows the taste strip');
    await shot('board-first-visit');

    // The Catalog: a several-column masonry.
    await toList('Catalog');
    const ids0 = await cardIds();
    assert.ok(ids0.length > 20 && ids0.every(id => /^[ef]:/.test(id)), 'Catalog holds entries and fonts');
    const cols = await page.locator('.bd-col').count();
    assert.ok(cols >= 4, `several columns at 1280 wide (got ${cols})`);
    // 1. Masonry does not move when the next batch loads.
    const where = (ids) => page.evaluate((ids) => {
      const cards = ids ? ids.map(id => document.querySelector(`.bd-card[data-card-id="${CSS.escape(id)}"]`))
                        : [...document.querySelectorAll('.bd-card')];
      return cards.map(c => [c.dataset.cardId, [...c.parentElement.parentElement.children].indexOf(c.parentElement),
                             Math.round(c.getBoundingClientRect().top + window.scrollY)]);
    }, ids);
    const before = await where();
    assert.deepEqual(await where(before.map(b => b[0])), before, 'cards already shown stay put after more load');

    // 2. Kind and family chips.
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'Patterns' }).click();
    const fams = await page.evaluate(() => [...new Set([...document.querySelectorAll('.bd-card .bd-card-fam')].map(e => e.textContent.trim()))]);
    for (const f of fams) assert.ok(['Shells', 'Recipes', 'Motion scenes'].includes(f), 'patterns only: ' + f);
    await page.locator('.bd-filters-sub .ref-filter-chip', { hasText: 'Shells' }).click();
    const shellFams = await page.evaluate(() => [...new Set([...document.querySelectorAll('.bd-card .bd-card-fam')].map(e => e.textContent.trim()))]);
    assert.deepEqual(shellFams, ['Shells'], 'family chip narrows to shells');
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'Patterns' }).click();

    // 3. Like from the card (hover actions), the strip goes away once taste exists.
    const firstEntry = page.locator('.bd-card[data-card-id^="e:"]').first();
    const firstId = await firstEntry.getAttribute('data-card-id');
    await firstEntry.hover();
    await firstEntry.locator('.bd-act[aria-label="Like"]').click();
    await page.waitForFunction((id) => document.querySelector(`.bd-card[data-card-id="${id}"] .bd-pol.is-like`), firstId);
    assert.equal(lastPin().body.pol, 1, 'like saved');

    // 4. Pin detail: tags, scope, notes completion, a box on the image.
    await page.locator(`.bd-card[data-card-id="${firstId}"]`).click();
    await page.locator('.bd-detail').waitFor();
    const tagIn = page.locator('.bd-detail .bd-taginput').first();
    await tagIn.fill('warm-grain');
    await tagIn.press('Enter');
    await page.waitForFunction(() => [...document.querySelectorAll('.bd-tagrow')].some(r => r.textContent.includes('#warm-grain')));
    assert.deepEqual(lastPin().body.tags.map(t => [t.tag, t.pol]), [['warm-grain', 0]], 'tag added neutral');
    await page.locator('.bd-tagrow', { hasText: '#warm-grain' }).locator('.bd-tagpol').click();
    await page.waitForTimeout(150);
    assert.equal(lastPin().body.tags[0].pol, 1, 'click cycles to liked');
    await page.locator('.bd-tagrow', { hasText: '#warm-grain' }).locator('select.bd-scope').selectOption('global');
    await page.waitForTimeout(150);
    assert.equal(lastPin().body.tags[0].scope, 'global', 'scope widened to everywhere');
    const notesBox = page.locator('.bd-notes-text');
    await notesBox.click();
    await page.keyboard.type('Ink sits nicely #war');
    await page.locator('.bd-notes-sug button', { hasText: '#warm-grain' }).waitFor();
    await page.keyboard.press('Tab');
    await page.keyboard.type('next to [[bau');
    await page.locator('.bd-notes-sug button').first().waitFor();
    await page.keyboard.press('Enter');
    assert.match(await notesBox.inputValue(), /#warm-grain .*\[\[[a-z0-9-]+\]\]/, 'tag and link completed');
    await page.locator('.bd-detail-side .bd-side-head', { hasText: 'Tags' }).click();   // blur saves the notes
    await page.waitForTimeout(200);
    assert.match(lastPin().body.notes || '', /\[\[/, 'notes saved');
    await page.locator('.bd-stage-tools .bd-btn', { hasText: 'Mark a part' }).click();
    const frame = await page.locator('.bd-stage-frame').boundingBox();
    await page.mouse.move(frame.x + frame.width * 0.2, frame.y + frame.height * 0.2);
    await page.mouse.down();
    await page.mouse.move(frame.x + frame.width * 0.6, frame.y + frame.height * 0.5, { steps: 6 });
    await page.mouse.up();
    await page.locator('.bd-region-editor').waitFor();
    const reg = lastPin().body.regions[0];
    assert.ok(Math.abs(reg.box[0] - 0.2) < 0.03 && Math.abs(reg.box[2] - 0.4) < 0.03, 'box saved as fractions: ' + reg.box);
    await page.locator('.bd-region-editor .bd-taginput').first().fill('ink-overlap');
    assert.equal(reg.pol, 1, 'a drawn box is a yes until flipped');
    await page.locator('.bd-region-editor .bd-taginput').first().blur();
    await page.waitForTimeout(150);
    assert.deepEqual([lastPin().body.regions[0].tag, lastPin().body.regions[0].pol], ['ink-overlap', 1], 'region tagged and liked');
    await shot('board-detail');
    await page.keyboard.press('Escape');
    await page.locator('.bd-detail').waitFor({ state: 'detached' });

    // 5. Remove is not a dislike, and Undo brings it back.
    const victim = page.locator('.bd-card[data-card-id^="e:"]').nth(1);
    const vid = await victim.getAttribute('data-card-id');
    await victim.hover();
    await victim.locator('.bd-act[aria-label="Remove"]').click();
    await page.locator('.modal button', { hasText: 'Remove' }).click();
    await page.locator('.bd-toast').waitFor();
    assert.deepEqual(posts.filter(p => p.path === '/__taste/remove').slice(-1)[0].body.ids, [vid]);
    assert.ok(!posts.some(p => p.path === '/__taste/pin' && p.body.id === vid), 'remove wrote no taste');
    await page.locator('.bd-toast button', { hasText: 'Undo' }).click();
    await page.waitForFunction((id) => document.querySelector(`.bd-card[data-card-id="${id}"]`), vid);

    // 6. An image added from a file becomes an own pin.
    await page.evaluate(async () => {
      const b64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';
      const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
      const file = new File([bytes], 'sample-moodboard.png', { type: 'image/png' });
      window.dispatchEvent(new CustomEvent('th:board-add', { detail: { files: [file] } }));
    });
    await page.waitForFunction(() => document.querySelector('.bd-toast') && /Added 1/.test(document.querySelector('.bd-toast').textContent));
    const own = posts.filter(p => p.path === '/__taste/own').slice(-1)[0].body;
    assert.match(own.image, /^data:image\/png;base64,/);
    assert.equal(own.title, 'sample-moodboard');

    // 7. My taste now has the liked card and the new pin; the strip is gone.
    await toList('My taste');
    const mine = await cardIds();
    assert.ok(mine.includes(firstId) && mine.includes('o:sample000001') && mine.some(id => id.startsWith('o:new')), 'My taste: liked card and pins ' + mine);
    assert.equal(await page.locator('.bd-starter').count(), 0, 'strip hides once something is marked');

    // 7b. A waiting find is not only yes or no: mark a part yes and a part no,
    //     keep the parts only. The find leaves (Undo brings it back), the parts
    //     stay on My taste as cards of their own.
    {
      await toList('Suggestions');
      await page.locator('.bd-card[data-card-id="p:aesthetic-sample-signal"]').click();
      const keep = page.locator('.bd-detail-actions .bd-btn', { hasText: /Keep .*parts? only/ });
      assert.ok(await keep.isDisabled(), 'nothing to keep until a part is marked');
      const draw = async (x0, y0, x1, y1) => {
        await page.locator('.bd-stage-tools .bd-btn', { hasText: 'Mark a part' }).click();
        const f = await page.locator('.bd-stage-frame').boundingBox();
        await page.mouse.move(f.x + f.width * x0, f.y + f.height * y0);
        await page.mouse.down();
        await page.mouse.move(f.x + f.width * x1, f.y + f.height * y1, { steps: 5 });
        await page.mouse.up();
        await page.locator('.bd-region-editor').waitFor();
      };
      await draw(0.1, 0.1, 0.4, 0.4);
      await page.locator('.bd-region-editor .bd-taginput').first().fill('hairline-grid');
      await page.locator('.bd-region-editor .bd-taginput').first().press('Enter');
      await draw(0.55, 0.55, 0.9, 0.9);
      await page.locator('.bd-region-editor .bd-act[aria-label="Not my taste - this part"]').click();
      await page.locator('.bd-region.pol--1').waitFor();
      assert.equal(await page.locator('.bd-region.pol-1').count(), 1);
      await page.locator('.bd-detail-actions .bd-btn:not([disabled])', { hasText: 'Keep 2 parts only' }).waitFor();
      await shot('board-parts-marked');
      const before = posts.filter(p => p.path === '/__taste/parts').length;
      await page.locator('.bd-detail-actions .bd-btn', { hasText: 'Keep 2 parts only' }).click();
      const sent = (await waitPost('/__taste/parts', before)).body;
      assert.equal(sent.id, 'p:aesthetic-sample-signal');
      assert.equal(sent.remove, true);
      assert.deepEqual(sent.parts.map(p => [p.tag, p.pol]), [['hairline-grid', 1], ['', -1]]);
      assert.ok(sent.parts.every(p => /^data:image\/(png|jpeg);base64,.{40,}/.test(p.image)), 'each part carries its cut-out picture');
      await page.locator('.bd-toast', { hasText: 'Kept 2 parts' }).waitFor();
      await page.waitForFunction(() => !document.querySelector('.bd-card[data-card-id="p:aesthetic-sample-signal"]'));
      await shot('board-parts-kept');
      await page.locator('.bd-detail .fontprev-titles h2', { hasText: 'Sample dawn' }).waitFor();   // the next find opens
      await page.keyboard.press('Escape');
      await page.locator('.bd-detail').waitFor({ state: 'detached' });
      await page.locator('.bd-toast button', { hasText: 'Undo' }).click();
      await page.locator('.bd-card[data-card-id="p:aesthetic-sample-signal"]').waitFor();
      await toList('My taste');
      const partIds = (await cardIds()).filter(id => id.startsWith('o:part'));
      assert.equal(partIds.length, 2, 'both parts are cards on My taste');
      await page.locator(`.bd-card[data-card-id="${partIds[0]}"]`).click();
      assert.match(await page.locator('.bd-detail .fontprev-titles p').textContent(), /a part you kept from Sample signal noise/);
      assert.equal(await page.locator('.bd-detail-actions .bd-btn', { hasText: /parts? only/ }).count(), 0, 'a part is not cut again');
      await page.keyboard.press('Escape');
      await page.locator('.bd-detail').waitFor({ state: 'detached' });
      // the stub keeps the find's boxes after Undo; clear them for the checks below
      delete notes['p:aesthetic-sample-signal'];
    }

    // 8. A waiting find: "Not my taste" turns it down at the Caretaker, the find
    //    moves to My taste as a "no", and the empty Suggestions list can start
    //    the Caretaker.
    await toList('Suggestions');
    const imgFind = page.locator('.bd-card[data-card-id="p:photo-sample-dawn-img"]');
    await imgFind.hover();
    await imgFind.locator('.bd-act[aria-label="Add image"]').click();
    await page.locator('.bd-toast', { hasText: 'Image added to Sample dawn' }).waitFor();
    assert.ok(posts.some(p => p.path === '/__caretaker/proposals/photo-sample-dawn-img/accept'), 'image find added from its card');
    await page.waitForFunction(() => !document.querySelector('.bd-card[data-card-id="p:photo-sample-dawn-img"]'));
    const find = page.locator('.bd-card[data-card-id="p:aesthetic-sample-signal"]');
    await find.hover();
    await find.locator('.bd-act[aria-label="Not my taste"]').click();
    await page.locator('.bd-suggest-empty').waitFor();
    assert.ok(posts.some(p => p.path === '/__caretaker/proposals/aesthetic-sample-signal/reject'), 'find rejected at the Caretaker');
    await page.locator('.bd-suggest-empty .bd-btn', { hasText: 'Find new references' }).click();
    await page.waitForTimeout(150);
    assert.ok(posts.some(p => p.path === '/__caretaker/run'), 'empty Suggestions starts the Caretaker');
    await shot('board-suggestions-empty');
    await toList('My taste');
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'Not my taste' }).click();
    assert.deepEqual(await cardIds(), ['p:aesthetic-sample-signal'], 'the turned-down find is a "no" on My taste');
    const turned = page.locator('.bd-card[data-card-id="p:aesthetic-sample-signal"]');
    const removesBefore = posts.filter(p => p.path === '/__taste/remove').length;
    await turned.hover();
    await turned.locator('.bd-act[aria-label="Remove"]').click();
    await page.waitForFunction(() => !document.querySelector('.bd-card[data-card-id="p:aesthetic-sample-signal"]'));
    assert.deepEqual((await waitPost('/__taste/remove', removesBefore)).body.ids, ['p:aesthetic-sample-signal'], 'a turned-down find can be removed');
    await page.locator('.bd-toast button', { hasText: 'Undo' }).click();
    await page.locator('.bd-card[data-card-id="p:aesthetic-sample-signal"]').waitFor();
    await toList('Catalog');

    // 8b. Brands: a new brand from the picker; marks and pins go to it and stay
    //     apart from the user's own; the Catalog is the same for every brand
    //     (no picker, the user's own likes), a card's detail can mark for a
    //     brand; finds per taste in Suggestions.
    assert.equal(await page.locator('.bd-filters .bd-taste-btn').count(), 0, 'no taste picker on the Catalog');
    await toList('Suggestions');
    await page.locator('.bd-taste-btn').click();
    assert.deepEqual(await page.locator('.bd-taste-menu .bd-taste-item').allTextContents(), ['Mine', 'Sample Co']);
    await page.locator('.bd-taste-menu .popover-item', { hasText: 'New brand' }).click();
    await page.locator('.modal input').first().fill('Bolt');
    await page.locator('.modal button', { hasText: 'Create' }).click();
    await page.waitForFunction(() => /Bolt/.test(document.querySelector('.bd-taste-btn').textContent));
    assert.match(await page.locator('.bd-list', { hasText: 'Bolt' }).textContent(), /Bolt/, 'My taste reads the brand');
    await toList('Catalog');
    assert.equal(await page.locator('.bd-filters .bd-taste-btn').count(), 0, 'still no picker on the Catalog with a brand picked');
    await page.waitForFunction((id) => document.querySelector(`.bd-card[data-card-id="${id}"] .bd-pol.is-like`), firstId);
    const eIds = (await cardIds()).filter(id => id.startsWith('e:') && id !== firstId);
    const [catLikeId, brandCardId] = [eIds[3], eIds[2]];
    const catLike = page.locator(`.bd-card[data-card-id="${catLikeId}"]`);
    await catLike.hover();
    await catLike.locator('.bd-act[aria-label="Like"]').click();
    await page.waitForFunction((id) => document.querySelector(`.bd-card[data-card-id="${id}"] .bd-pol.is-like`), catLikeId);
    assert.equal(lastPin().body.taste, 'mine', 'a like on the Catalog is the user\'s own');
    await page.evaluate(() => { document.scrollingElement.scrollTop = 0; document.querySelectorAll('*').forEach(e => { if (e.scrollTop) e.scrollTop = 0; }); });
    await page.mouse.move(5, 5);
    await shot('board-catalog-brand');
    const boltCount = async () => Number((await page.locator('.bd-list', { hasText: 'Bolt' }).textContent()).replace(/\D/g, '') || 0);
    const boltBefore = await boltCount();
    await page.locator(`.bd-card[data-card-id="${brandCardId}"]`).click();
    const forBtn = page.locator('.bd-detail .bd-taste-btn');
    assert.equal((await forBtn.textContent()).trim(), 'For me', 'the detail marks for the user by default');
    await forBtn.click();
    await shot('board-detail-for-menu');
    await page.locator('.bd-detail .bd-taste-menu .popover-item', { hasText: 'Bolt' }).click();
    await page.waitForFunction(() => /For Bolt/.test(document.querySelector('.bd-detail .bd-taste-btn').textContent));
    await page.locator('.bd-detail .fontprev-tools .bd-act[aria-label="Like"]').click();
    await page.waitForFunction(() => document.querySelector('.bd-detail .fontprev-tools .bd-act[aria-label="Like"].is-on'));
    assert.equal(lastPin().body.taste, 'bolt', 'the detail saved the like for the brand');
    await shot('board-detail-for-brand');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator(`.bd-card[data-card-id="${brandCardId}"] .bd-pol.is-like`).count(), 0, 'the Catalog card still shows the user\'s own marks');
    await page.waitForFunction((n) => Number(document.querySelector('.bd-lists .bd-list:nth-child(2)').textContent.replace(/\D/g, '')) === n, boltBefore + 1);
    await toList('Bolt');
    await page.evaluate(async () => {
      const b64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';
      const file = new File([Uint8Array.from(atob(b64), c => c.charCodeAt(0))], 'bolt-mood.png', { type: 'image/png' });
      window.dispatchEvent(new CustomEvent('th:board-add', { detail: { files: [file] } }));
    });
    await page.waitForFunction(() => document.querySelector('.bd-toast') && /Added 1/.test(document.querySelector('.bd-toast').textContent));
    assert.equal(posts.filter(p => p.path === '/__taste/own').slice(-1)[0].body.taste, 'bolt', 'a pin dropped under a brand is the brand\'s');
    await page.waitForFunction((id) => document.querySelector(`.bd-card[data-card-id="${id}"]`) && document.querySelector('.bd-card[data-card-id^="o:new"]'), brandCardId);
    const boltIds = await cardIds();
    assert.ok(boltIds.includes(brandCardId) && boltIds.some(id => id.startsWith('o:new')), 'brand list: its like and its pin ' + boltIds);
    assert.ok(!boltIds.includes(firstId) && !boltIds.includes(catLikeId) && !boltIds.includes('o:sample000001'), 'the user\'s own marks and pins stay out');
    await page.locator('.bd-brand-head', { hasText: 'Bolt' }).waitFor();
    await shot('board-brand');
    await page.locator('.bd-taste-btn').click();
    await page.locator('.bd-taste-menu .popover-item', { hasText: 'Mine' }).click();
    await page.waitForFunction(() => /My taste/.test(document.querySelector('.bd-list.is-active').textContent));
    await page.waitForFunction((id) => document.querySelector(`.bd-card[data-card-id="${id}"]`), firstId);
    const mineIds = await cardIds();
    assert.ok(mineIds.includes(firstId) && mineIds.includes(catLikeId) && !mineIds.includes(brandCardId), 'back on Mine: the Catalog like is the user\'s, the brand\'s is not');
    assert.ok(!mineIds.some(id => id.startsWith('o:new' ) && boltIds.includes(id)), 'the brand\'s pin is not on Mine');
    // Finds for two tastes: a chip each, the brand's labelled.
    board.items.unshift(
      { id: 'p:aesthetic-sample-mine2', source: 'proposal', family: 'aesthetic', kind: 'vibe', title: 'Sample quiet grid', summary: 'For you.',
        images: board.items.find(i => i.images.length).images, status: 'pending', deliverable: 'entry', button: 'Add to catalog', forTaste: 'mine', createdAt: Date.now() / 1000, labels: [] },
      { id: 'p:aesthetic-sample-brand', source: 'proposal', family: 'aesthetic', kind: 'vibe', title: 'Sample Co signage', summary: 'For the brand.',
        images: board.items.find(i => i.images.length).images, status: 'pending', deliverable: 'entry', button: 'Add to catalog', forTaste: 'sample-co', createdAt: Date.now() / 1000, labels: [] });
    await page.evaluate(() => window.dispatchEvent(new Event('th:caretaker-changed')));
    await toList('Suggestions');
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'For Sample Co' }).waitFor();
    assert.equal(await page.locator('.bd-card[data-card-id="p:aesthetic-sample-brand"] .bd-card-for').textContent(), 'for Sample Co');
    await page.locator('.bd-filters .ref-filter-chip', { hasText: 'For Sample Co' }).click();
    assert.deepEqual(await cardIds(), ['p:aesthetic-sample-brand'], 'a chip per taste');
    await shot('board-suggestions-tastes');
    const brandFind = page.locator('.bd-card[data-card-id="p:aesthetic-sample-brand"]');
    await brandFind.hover();
    await brandFind.locator('.bd-act[aria-label="Not my taste"]').click();
    await page.waitForTimeout(200);
    assert.equal(posts.filter(p => p.path === '/__taste/pin').slice(-1)[0].body.taste, 'sample-co', 'a find is turned down in the taste it was found for');
    await toList('Catalog');

    // 8c. Video and embeds: a video card plays while on screen and pauses off
    //     it; an embed opens its player in the detail; a dropped video file is
    //     sent as raw bytes.
    if (VIDEO) {
      await page.route('https://www.youtube-nocookie.com/**', route => route.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><title>player</title>' }));
      board.items.unshift(
        { id: 'o:vid0000001', source: 'own', family: '', kind: '', title: 'Sample reel', summary: '', createdAt: Date.now() / 1000, home: 'mine',
          images: [{ src: '/__taste/file/o--vid0000001/video-1.webm', type: 'video', thumb: '', w: 320, h: 180, exists: true }] },
        { id: 'o:emb0000001', source: 'own', family: '', kind: '', title: 'Sample talk', summary: '', createdAt: Date.now() / 1000 - 1, home: 'mine',
          sourceUrl: 'https://youtu.be/xyzxyzxyzxy',
          images: [{ src: '', type: 'embed', embed: 'https://www.youtube-nocookie.com/embed/xyzxyzxyzxy', thumb: '', w: 0, h: 0, exists: true }] });
      await page.evaluate(() => window.dispatchEvent(new Event('th:catalog-changed')));
      await toList('My taste');
      const vid = '.bd-card[data-card-id="o:vid0000001"] video';
      await page.locator(vid).waitFor();
      await page.waitForFunction((sel) => { const v = document.querySelector(sel); return v && !v.paused && v.muted; }, vid);
      await shot('board-video');
      await page.evaluate((sel) => { document.querySelector(sel).closest('.bd-card').style.marginTop = '6000px'; }, vid);
      await page.waitForFunction((sel) => document.querySelector(sel).paused, vid);
      await page.evaluate((sel) => { document.querySelector(sel).closest('.bd-card').style.marginTop = ''; }, vid);
      await page.waitForFunction((sel) => !document.querySelector(sel).paused, vid);
      assert.equal(await page.locator('.bd-card[data-card-id="o:emb0000001"] .bd-card-embed-name').textContent(), 'YouTube');
      await page.locator('.bd-card[data-card-id="o:emb0000001"]').click();
      await page.locator('.bd-detail-player iframe[src^="https://www.youtube-nocookie.com/embed/"]').waitFor();
      await shot('board-embed-detail');
      await page.keyboard.press('Escape');
      await page.locator('.bd-card[data-card-id="o:vid0000001"]').click();
      await page.locator('.bd-detail-player video[controls]').waitFor();
      assert.equal(await page.locator('.bd-detail .bd-btn', { hasText: 'Mark a part' }).count(), 0, 'boxes are for pictures');
      await page.keyboard.press('Escape');
      const clip = fs.readFileSync(VIDEO).toString('base64');
      await page.waitForFunction(() => !document.querySelector('.bd-toast'), null, { timeout: 8000 }).catch(() => {});
      await page.evaluate(async (b64) => {
        const file = new File([Uint8Array.from(atob(b64), c => c.charCodeAt(0))], 'sample-reel.webm', { type: 'video/webm' });
        window.dispatchEvent(new CustomEvent('th:board-add', { detail: { files: [file] } }));
      }, clip);
      const up = (await waitPost('/__taste/own-file')).body;
      assert.deepEqual([up.name, up.taste, up.bytes], ['sample-reel.webm', 'mine', fs.statSync(VIDEO).size], 'a video goes up as raw bytes');
      await toList('Catalog');
    } else console.log('# skipped video checks: no ffmpeg');

    // 8d. Several takes: a waiting find shows its samples side by side; keep
    //     one, drop one, ask for more like the keepers; one opens large.
    {
      const pic = board.items.find(i => i.images.length && i.source === 'entry').images[0];
      const take = (key, kind, extra) => ({ ...pic, type: 'image', key, pick: 0, kind, exists: true, ...extra });
      board.items.unshift({ id: 'p:aesthetic-sample-takes', source: 'proposal', family: 'aesthetic', kind: 'vibe', title: 'Sample takes',
        summary: 'Three ways to show it.', status: 'pending', deliverable: 'entry', button: 'Add to catalog', forTaste: 'mine',
        createdAt: Date.now() / 1000 + 5, labels: [], images: [
          take('cap-1.png', 'capture', { source: 'https://studio.example/work', reason: 'The studio panel' }),
          take('aesthetic-sample-takes-ui.png', 'take', { reason: 'A screen in this style' }),
          take('cap-2.png', 'capture', { source: 'https://www.other.example/p', reason: 'A poster', new: true })] });
      await page.evaluate(() => window.dispatchEvent(new Event('th:caretaker-changed')));
      await toList('Suggestions');
      const card = page.locator('.bd-card[data-card-id="p:aesthetic-sample-takes"]');
      assert.equal((await card.locator('.bd-card-count').textContent()).trim(), '3 samples');
      await card.click();
      await page.locator('.bd-samples .bd-sample').first().waitFor();
      assert.equal(await page.locator('.bd-samples .bd-sample').count(), 3);
      assert.deepEqual((await page.locator('.bd-sample-what').allTextContents()).map(t => t.trim()), ['studio.example', 'Generated', 'other.example']);
      assert.equal(await page.locator('.bd-sample-new').count(), 1);
      assert.ok(await page.locator('.bd-samples-bar .bd-btn', { hasText: 'More like my keepers' }).isDisabled(), 'more needs a keeper');
      const samplesBefore = posts.filter(p => p.path.endsWith('/samples')).length;
      await page.locator('.bd-sample').nth(0).locator('.bd-act[aria-label="Keep"]').click();
      assert.deepEqual((await waitPost('/__caretaker/proposals/aesthetic-sample-takes/samples', samplesBefore)).body, { sample: 'cap-1.png', pick: 1 });
      await page.locator('.bd-sample').nth(1).locator('.bd-act[aria-label="Drop"]').click();
      await page.waitForFunction(() => document.querySelectorAll('.bd-sample.is-kept').length === 1 && document.querySelectorAll('.bd-sample.is-dropped').length === 1);
      assert.match(await page.locator('.bd-samples-bar .bd-muted').textContent(), /1 kept, 1 dropped/);
      assert.match(await page.locator('.bd-detail .bd-btn.bd-primary').textContent(), /Add to catalog with 1 sample$/);
      await shot('board-samples');
      await page.locator('.bd-samples-bar .bd-btn', { hasText: 'More like my keepers' }).click();
      await waitPost('/__caretaker/proposals/aesthetic-sample-takes/more');
      await page.locator('.bd-samples-bar .bd-btn', { hasText: 'Finding more' }).waitFor();
      await page.locator('.bd-sample').nth(2).locator('.bd-sample-media').click();
      await page.locator('.bd-stage-tools .bd-btn', { hasText: 'All samples' }).waitFor();
      assert.equal(await page.locator('.bd-samples').count(), 0, 'one sample opens large');
      await page.locator('.bd-stage-tools .bd-btn', { hasText: 'All samples' }).click();
      await page.locator('.bd-samples').waitFor();
      await page.setViewportSize({ width: 760, height: 1000 });
      await shot('board-samples-760');
      await page.setViewportSize({ width: 1280, height: 1000 });
      await page.keyboard.press('Escape');
      await toList('Catalog');
    }

    // 9. Fonts: the Google Fonts chip lists families you do not have; one is added
    //    from its card, and an installed family keeps its library fields.
    await page.locator('.bd-filters-sub .ref-filter-chip').filter({ hasText: /^Fonts$/ }).click();
    await page.locator('.bd-filters-sub .ref-filter-chip', { hasText: 'Google Fonts' }).click();
    await page.locator('.bd-card[data-card-id="g:Sample Display"]').waitFor();
    await page.locator('.bd-card[data-card-id="g:Sample Display"]').click();
    await page.locator('.bd-font-about', { hasText: 'loud poster face' }).waitFor();
    await page.locator('.bd-font-panel .bd-btn', { hasText: 'Add to my fonts' }).click();
    await page.locator('.bd-toast', { hasText: 'Added Sample Display' }).waitFor();
    assert.deepEqual(posts.filter(p => p.path === '/__gfonts/install').slice(-1)[0].body, { family: 'Sample Display' });
    await page.locator('.bd-card[data-card-id="f:sample-sans"]').click();
    await page.locator('.bd-font-panel .bd-btn', { hasText: 'text' }).click();
    await page.waitForTimeout(150);
    assert.deepEqual(posts.filter(p => p.path === '/__font_note').slice(-1)[0].body, { roles: ['display', 'text'] });
    await shot('board-font');
    await page.keyboard.press('Escape');
    await page.locator('.bd-filters-sub .ref-filter-chip').filter({ hasText: /^Fonts$/ }).click();

    // 10. Taste map (a fake embedder stands in for CLIP): cards placed, marks
    //    coloured, a lassoed group saved as a named region, tag poles asked
    //    of the text model.
    await page.evaluate(() => {
      const vec = (s) => { const v = []; let h = 7; for (let i = 0; i < 16; i++) { for (const c of s) h = (h * 31 + c.charCodeAt(0) + i) % 9973; v.push(h / 9973 - 0.5); } return v; };
      window.__textsAsked = [];
      window.__bdEmbed = {
        images: async (items) => Object.fromEntries(items.map(it => [bdEmbedKey(it), vec(it.id)])),
        texts: (list) => { window.__textsAsked.push(...list); return list.map(vec); },
      };
    });
    await page.locator('.bd-view-switch button[aria-label="Taste map"]').click();
    await page.locator('.bd-map-status .bd-btn').click();
    await page.waitForFunction(() => document.querySelectorAll('.bd-map-pt').length > 100);
    assert.ok(posts.some(p => p.path === '/__taste/embeddings'), 'vectors kept by the daemon');
    assert.ok(await page.locator('.bd-map-pt.pol-1').count() >= 1, 'liked card coloured');
    const svg = await page.locator('.bd-map-svg').boundingBox();
    await page.mouse.move(svg.x + 5, svg.y + 5);
    await page.mouse.down();
    for (const [fx, fy] of [[0.95, 0.03], [0.97, 0.97], [0.03, 0.98], [0.01, 0.02]]) await page.mouse.move(svg.x + svg.width * fx, svg.y + svg.height * fy, { steps: 4 });
    await page.mouse.up();
    await page.locator('.modal input, .modal textarea').first().fill('Everything so far');
    await page.locator('.modal button', { hasText: 'Save' }).click();
    await page.locator('.bd-map-region', { hasText: 'Everything so far' }).waitFor();
    const region = posts.filter(p => p.path === '/__taste/region').slice(-1)[0].body;
    assert.ok(region.members.length > 100, 'lasso caught the cards inside');
    await page.locator('.bd-map-axis select').first().selectOption('tags');
    await page.locator('.bd-map-axis select[aria-label="Toward"]').first().selectOption('warm-grain');
    await page.waitForFunction(() => window.__textsAsked.length > 0);
    assert.match(await page.evaluate(() => window.__textsAsked[0]), /warm grain/);
    await shot('board-map');
    await page.locator('.bd-view-switch button[aria-label="Board"]').click();

    // 11. No overflow at two widths, on Catalog and on the empty Suggestions; dark renders.
    for (const w of [1280, 760]) {
      await page.setViewportSize({ width: w, height: 1000 });
      await page.waitForTimeout(250);
      const over = await page.evaluate(() => {
        const rootR = document.querySelector('.bd-root').getBoundingClientRect();
        return [...document.querySelectorAll('.bd-root *')].filter(e => {
          const r = e.getBoundingClientRect();
          return r.width && (r.right > rootR.right + 1 || r.left < rootR.left - 1) && !e.closest('.bd-starter-row, .bd-toast, .bd-dropzone');
        }).slice(0, 5).map(e => e.className + ' ' + Math.round(e.getBoundingClientRect().right));
      });
      assert.deepEqual(over, [], `nothing overflows at ${w}px`);
      await shot('board-' + w);
    }
    await toList('Suggestions');
    const overS = await page.evaluate(() => {
      const rootR = document.querySelector('.bd-root').getBoundingClientRect();
      return [...document.querySelectorAll('.bd-root *')].filter(e => { const r = e.getBoundingClientRect();
        return r.width && (r.right > rootR.right + 1 || r.left < rootR.left - 1) && !e.closest('.bd-starter-row, .bd-toast, .bd-dropzone'); })
        .slice(0, 5).map(e => e.className);
    });
    assert.deepEqual(overS, [], 'empty Suggestions fits at 760px');
    await shot('board-suggestions-760');
    await toList('Catalog');
    await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
    await shot('board-dark');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - catalog board');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
