/* A saved edit is written into the page markup when that is safe, and stays a
   replay op when it is not. Runs the real save code in a real browser. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../tools/node_modules/playwright');
const app = fs.readFileSync(path.join(__dirname, '../app.js'), 'utf8');
const patchCode = app.slice(app.indexOf('function _extractPatchOps('), app.indexOf('function pickSerializeClean('));
// The copy record's hash helper lives elsewhere in app.js.
const hashCode = app.slice(app.indexOf('function wfHashText('), app.indexOf('}', app.indexOf('return h.toString(16);')) + 1);

const PAGE = [
  '<!doctype html>',
  '<html lang="en">',
  '<head>',
  '  <meta charset="utf-8">',
  '  <title>Sample portal</title>',
  '  <!-- <h1 class="title">not a tag</h1> -->',
  '</head>',
  '<body>',
  '  <header class="topbar"><h1 class="title">Orders</h1><a href="?a=1&b=2" title="a > b">Help</a></header>',
  '  <main id="app">',
  '    <p class="lead"  style="color:RED">Welcome back</p>',
  '    <p class="note">Step 2 of 4</p>',
  '    <span id="total">0</span>',
  '    <ul class="rows"><li class="row">Alpha<li class="row">Beta</ul>',
  '    <table><tr><td class="cell">Cell</td></tr></table>',
  '    <input class="field" placeholder="Search">',
  '    <svg width="8" height="8"><circle cx="4" cy="4" r="4"/></svg>',
  '    <div class="banner"><b>Notice</b> read this</div>',
  '  </main>',
  '  <script>document.getElementById("total").textContent = "42";</script>',
  '  <script>var late = document.createElement("p"); late.className = "late"; late.textContent = "Rendered late"; document.getElementById("app").append(late);</script>',
  '</body>',
  '</html>',
  '',
].join('\n');

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    await page.setContent('<!doctype html><title>t</title>');
    await page.addScriptTag({ content: hashCode + '\n' + patchCode + '\nwindow.T = { _injectInspectorPatch, _extractPatchOps, _mergePatchOps, _heldEditCount, _keepsEditsAsOps, _bakePatchOps, _editShows, _extractWrittenLog, _stripEditBlocks };' });
    const save = (html, ops, opts) => page.evaluate(([h, o, x]) => {
      const out = T._injectInspectorPatch(h, o, undefined, x);
      return { html: out, held: T._extractPatchOps(out) };
    }, [html, ops, opts || null]);
    const fp = (tag, cls, text) => Object.assign({ tag }, cls ? { cls } : {}, text ? { text } : {});

    // 1. Text and style on plain markup go into the markup. No replay block,
    //    and every other byte of the file stays as it was.
    {
      const r = await save(PAGE, [
        { type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), was: 'Orders', text: 'Orders & <returns>' },
        { type: 'style', selector: 'main#app > p.lead', fp: fp('p', 'lead', 'Welcome back'), styles: { fontSize: '20px', color: 'blue' } },
        { type: 'text', selector: 'input.field', fp: fp('input', 'field'), was: 'Search', prop: 'placeholder', text: 'Find "it"' },
      ]);
      assert.equal(r.held.length, 0, 'nothing is left to replay');
      assert.ok(!r.html.includes('data-th-patch') && !r.html.includes('woven-held-edits'), 'no replay block is written');
      assert.ok(r.html.includes('<h1 class="title">Orders &amp; &lt;returns&gt;</h1>'), 'text is written, escaped');
      assert.ok(r.html.includes('<p class="lead"  style="color: blue; font-size: 20px;">Welcome back</p>'), 'style is written on the element');
      assert.ok(r.html.includes('<input class="field" placeholder="Find &quot;it&quot;">'), 'placeholder is written');
      const untouched = ['<!-- <h1 class="title">not a tag</h1> -->', '<a href="?a=1&b=2" title="a > b">Help</a>', '<li class="row">Alpha<li class="row">Beta</ul>', '<circle cx="4" cy="4" r="4"/>', 'late.textContent = "Rendered late"'];
      for (const part of untouched) assert.ok(r.html.includes(part), 'unrelated markup keeps its bytes: ' + part);
      assert.equal(r.html.split('\n').length, PAGE.split('\n').length, 'the file keeps its lines');
    }

    // 2. A target a script renders is not in the source: it stays a replay op,
    //    with the note that tells an agent what the block is.
    {
      const r = await save(PAGE, [{ type: 'text', selector: 'main#app > p.late', fp: fp('p', 'late', 'Rendered late'), was: 'Rendered late', text: 'Changed' }]);
      assert.equal(r.held.length, 1);
      assert.ok(/<!-- woven-held-edits: the script below holds 1 edit [^]*?--><script data-th-patch="1">/.test(r.html), 'the note sits right before the block');
      assert.ok(!r.html.includes('>Changed<'), 'the markup is not touched');
    }

    // 3. A script fills the element in on load: the source text is not what the
    //    user saw, so a write would be overwritten. It stays a replay op.
    {
      const r = await save(PAGE, [{ type: 'text', selector: '#total', fp: fp('span'), was: '42', text: '50' }]);
      assert.equal(r.held.length, 1, 'filled-in text is not written');
      assert.ok(r.html.includes('<span id="total">0</span>'));
    }

    // 4. An older op has no record of the text it replaced. It is written only
    //    when the source text has no digits (the fingerprint drops digits).
    {
      const digits = await save(PAGE, [{ type: 'text', selector: 'main#app > p.note', fp: fp('p', 'note', 'Step of'), text: 'Step 3 of 4' }]);
      assert.equal(digits.held.length, 1, 'digits without the replaced text stay a replay op');
      const plain = await save(PAGE, [{ type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), text: 'Invoices' }]);
      assert.equal(plain.held.length, 0);
      assert.ok(plain.html.includes('<h1 class="title">Invoices</h1>'));
    }

    // 5. Order. A kept edit that moves elements keeps every later edit. A
    //    delete is written only when every earlier edit was.
    {
      const insert = { type: 'insert', anchor: 'header.topbar', position: 'after', html: '<div data-th-ins="k1">New</div>', key: 'k1' };
      const text = { type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), was: 'Orders', text: 'Invoices' };
      const del = { type: 'delete', selector: 'main#app > div.banner', fp: fp('div', 'banner', 'Notice read this') };
      const late = { type: 'text', selector: 'main#app > p.late', fp: fp('p', 'late', 'Rendered late'), was: 'Rendered late', text: 'Changed' };
      const afterMove = await save(PAGE, [insert, text]);
      assert.deepEqual(afterMove.held.map(o => o.type), ['insert', 'text'], 'an edit recorded after a kept move is kept');
      assert.ok(afterMove.html.includes('<h1 class="title">Orders</h1>'));
      const delAfterHeld = await save(PAGE, [late, del, text]);
      assert.deepEqual(delAfterHeld.held.map(o => o.type), ['text', 'delete', 'text'], 'a delete after a kept edit is kept, and so is what follows');
      const delClean = await save(PAGE, [text, del]);
      assert.equal(delClean.held.length, 0);
      assert.ok(!delClean.html.includes('class="banner"') && delClean.html.includes('<h1 class="title">Invoices</h1>'), 'a delete after written edits is written');
      assert.ok(delClean.html.includes('<svg width="8" height="8">') && delClean.html.includes('</main>'), 'only the deleted element is gone');
    }

    // 6. Markup the simple tag reader gets wrong never produces a wrong file:
    //    the edit lands on the right element, or it stays a replay op.
    {
      const li = await save(PAGE, [{ type: 'text', selector: 'ul.rows > li.row:nth-child(1 of li.row)', fp: fp('li', 'row', 'Alpha'), was: 'Alpha', text: 'First' }]);
      const parsed = await page.evaluate(h => { const d = new DOMParser().parseFromString(h, 'text/html'); return [...d.querySelectorAll('li.row')].map(n => n.textContent); }, li.html);
      if (li.held.length) assert.deepEqual(parsed, ['Alpha', 'Beta'], 'an unclosed element is left alone when it cannot be proven');
      else assert.deepEqual(parsed, ['First', 'Beta'], 'or the edit lands on the right one');
      const cell = await save(PAGE, [{ type: 'style', selector: 'td.cell', fp: fp('td', 'cell', 'Cell'), styles: { fontWeight: '600' } }]);
      assert.equal(cell.held.length, 0, 'a table without a written tbody still lines up');
      assert.ok(cell.html.includes('<td class="cell" style="font-weight: 600;">Cell</td>'));
    }

    // 7. A copy of a page (a detached frame's page, a draft) saves like any
    //    page: the edit goes into its markup. It also keeps an inert record
    //    of what it wrote, so Apply can still list the edit.
    {
      const flags = await page.evaluate(() => ['source/sample/.detached-n1-index.html', 'source/sample/index.html', '.draft.html'].map(T._keepsEditsAsOps));
      assert.deepEqual(flags, [true, false, true]);
      const op = { type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), was: 'Orders', text: 'Invoices' };
      const r = await save(PAGE, [op], { log: true });
      assert.equal(r.held.length, 0, 'nothing is replayed');
      assert.ok(r.html.includes('<h1 class="title">Invoices</h1>') && !r.html.includes('data-th-patch'));
      const log = await page.evaluate(h => T._extractWrittenLog(h), r.html);
      assert.deepEqual(log.ops, [op], 'the record lists the written edit');
      assert.equal(log.hash, await page.evaluate(h => wfHashText(T._stripEditBlocks(h)), r.html), 'and the markup that save left');
      assert.ok(/<script type="application\/json" data-th-written="1">/.test(r.html), 'the record is a block that runs nothing');
      // A second save adds to the record; an edit that cannot be written is
      // replayed and listed from its block only.
      const late = { type: 'style', selector: 'main#app > p.late', fp: fp('p', 'late', 'Rendered late'), styles: { color: 'green' } };
      const lead = { type: 'style', selector: 'main#app > p.lead', fp: fp('p', 'lead', 'Welcome back'), styles: { color: 'green' } };
      const two = await save(r.html, [lead, late], { log: true });
      assert.deepEqual(two.held.map(o => o.selector), ['main#app > p.late']);
      assert.deepEqual((await page.evaluate(h => T._extractWrittenLog(h), two.html)).ops.map(o => o.type), ['text', 'style']);
      assert.equal((two.html.match(/data-th-written/g) || []).length, 1, 'one record, not one per save');
      // The original gets the edits and no record: Apply writes without one.
      const applied = await save(PAGE, [op]);
      assert.ok(applied.html.includes('Invoices') && !applied.html.includes('data-th-written'));
      const fromCopy = await save(two.html, []);
      assert.ok(!fromCopy.html.includes('data-th-written'), 'a copy written over the original drops its record');
    }

    // 8. A page saved before this existed holds its edits as replay ops. The
    //    next save writes them too, and the old block goes away.
    {
      const held = await save(PAGE, [{ type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), was: 'Orders', text: 'Invoices', replay: true }]);
      const old = { html: held.html.replace(',"replay":true', '') };
      assert.ok(old.html.includes('data-th-patch') && !old.html.includes('"replay"'));
      const again = await save(old.html, [{ type: 'style', selector: 'main#app > p.lead', fp: fp('p', 'lead', 'Welcome back'), styles: { color: 'green' } }]);
      assert.equal(again.held.length, 0);
      assert.ok(!again.html.includes('data-th-patch') && !again.html.includes('woven-held-edits'));
      assert.ok(again.html.includes('<h1 class="title">Invoices</h1>') && again.html.includes('style="color: green;"'));
    }

    // 9. Two text edits of one element merge into one op that still knows the
    //    text the FIRST edit replaced.
    {
      const merged = await page.evaluate(() => T._mergePatchOps([], [
        { type: 'text', selector: 'h1', id: 'a', was: 'Orders', text: 'Invoices' },
        { type: 'text', selector: 'h1', id: 'a', was: 'Invoices', text: 'Bills' },
      ]));
      assert.equal(merged.length, 1);
      assert.equal(merged[0].was, 'Orders');
      assert.equal(merged[0].text, 'Bills');
    }

    // 10. The written page shows the edit with no script: it is in the HTML
    //     the browser paints first, while the page's own scripts still run.
    {
      const r = await save(PAGE, [{ type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), was: 'Orders', text: 'Invoices' }]);
      const view = await browser.newPage({ javaScriptEnabled: false });
      await view.setContent(r.html);
      assert.equal(await view.textContent('h1.title'), 'Invoices', 'the edit needs no script');
      await view.close();
      const live = await browser.newPage();
      await live.setContent(r.html);
      assert.equal(await live.textContent('#total'), '42', 'the page scripts still run');
      assert.equal(await live.textContent('p.late'), 'Rendered late');
      await live.close();
    }

    // 11. The check of the running page. Each written edit says what the page
    //     must show; a page that put the old state back fails it, and the
    //     next save then keeps that edit as a replay op.
    {
      const ops = [
        { type: 'text', selector: 'header.topbar > h1.title', fp: fp('h1', 'title', 'Orders'), was: 'Orders', text: 'Invoices' },
        { type: 'style', selector: 'main#app > p.lead', fp: fp('p', 'lead', 'Welcome back'), styles: { color: 'blue' } },
        { type: 'delete', selector: 'main#app > div.banner', fp: fp('div', 'banner', 'Notice read this') },
      ];
      const shows = await page.evaluate(([h, o]) => {
        const baked = T._bakePatchOps(h, o);
        const parse = x => new DOMParser().parseFromString(x, 'text/html');
        const kept = parse(baked.html), undone = parse(h);
        return { count: baked.written.length, kept: baked.written.map(w => T._editShows(kept, w)), undone: baked.written.map(w => T._editShows(undone, w)), keys: baked.written.map(w => w.key) };
      }, [PAGE, ops]);
      assert.equal(shows.count, 3);
      assert.deepEqual(shows.kept, [true, true, true], 'a page that keeps the edits passes');
      assert.deepEqual(shows.undone, [false, false, false], 'a page back in its old state fails each one');
      const r = await page.evaluate(([h, o, keys]) => {
        const out = T._injectInspectorPatch(h, o, undefined, { replay: new Set(keys.slice(0, 1)) });
        return { html: out, held: T._extractPatchOps(out) };
      }, [PAGE, ops, shows.keys]);
      assert.deepEqual(r.held.map(o => [o.type, o.replay]), [['text', true], ['delete', undefined]], 'the undone edit is replayed, and the delete after it too');
      assert.ok(r.html.includes('<h1 class="title">Orders</h1>') && r.html.includes('style="color: blue;"'));
    }

    // 12. A row moved out of a card, then the emptied card deleted: delete row,
    //     insert the row before the card, delete the card. The replay runs on
    //     every mutation; once the card is gone its selector and fingerprint
    //     must not reach the first card or the moved row.
    {
      const MOVE = [
        '<!doctype html><html><head><title>t</title></head><body>',
        '<div id="v"><div class="wrap">',
        '<div class="card entry"><button class="btn">Sign in</button></div>',
        '<div class="card entry"><div class="row alt"><a class="link" href="#a">Forgot password?</a><a class="link" href="#b">Forgot ID?</a></div></div>',
        '<div class="faq">Questions</div>',
        '</div></div>',
        '<script>setTimeout(function(){document.body.append(document.createElement("i"));},50);</script>',
        '</body></html>',
      ].join('\n');
      const card2 = '#v > div.wrap > :nth-child(2 of div.card.entry)';
      const ops = [
        { type: 'delete', selector: card2 + ' > div.row.alt', fp: fp('div', 'alt row', 'Forgot password?Forgot ID?'), parent: card2, replay: true },
        { type: 'insert', anchor: card2, position: 'before', key: 'k1', html: '<div class="row alt" data-th-ins="k1"><a class="link" href="#a">Forgot password?</a><a class="link" href="#b">Forgot ID?</a></div>' },
        { type: 'delete', selector: card2, fp: fp('div', 'card entry'), parent: '#v > div.wrap' },
      ];
      const r = await save(MOVE, ops);
      assert.equal(r.held.length, 3, 'all three replay (the first is marked replay)');
      const live = await browser.newPage();
      await live.setContent(r.html);
      await live.waitForTimeout(200);
      const kids = await live.$$eval('#v > .wrap > *', ns => ns.map(n => n.className));
      assert.deepEqual(kids, ['card entry', 'row alt', 'faq'], 'first card kept, row moved, emptied card gone');
      await live.close();

      // The save check: the moved copy is not the deleted row coming back.
      const shows = await page.evaluate(() => {
        const d = new DOMParser().parseFromString('<div class="row alt" data-th-ins="k1">Forgot password?Forgot ID?</div>', 'text/html');
        return T._editShows(d, { type: 'delete', tag: 'div', cls: 'alt row', text: 'Forgot password?Forgot ID?', max: 0 });
      });
      assert.equal(shows, true, 'a held insert does not undo a written delete');
    }

    // 13. An op outlives its target. Every case below once landed on the next
    //     lookalike ("Card 2" and "Card 3" share a digit-free fingerprint).
    {
      const doc = (body, script) => '<!doctype html><html><head><title>t</title></head><body><h1 class="title">Sample</h1><main>' + body + '</main>' + (script ? '<script>' + script + '</script>' : '') + '</body></html>';
      const cards = n => Array.from({ length: n }, (_, i) => '<div class="card"><h3>Card ' + (i + 1) + '</h3></div>').join('');
      const C = i => 'main > :nth-child(' + i + ' of div.card)';
      const card = { tag: 'div', cls: 'card', text: 'Card' };
      const rows = '<ul class="rows"><li class="row">Item 1</li><li class="row">Item 2</li><li class="row">Item 3</li><li class="row">Item 4</li></ul>';
      const row2 = { type: 'delete', selector: 'ul.rows > :nth-child(2 of li.row)', fp: { tag: 'li', cls: 'row', text: 'Item', x: 'Item 2' }, parent: 'ul.rows' };
      // A held insert keeps every later edit a replay op.
      const hold = { type: 'insert', anchor: 'h1.title', position: 'after', html: '<p data-th-ins="kb" data-woven-id="wb">note</p>', key: 'kb' };
      const poke = async () => { for (let i = 0; i < 3; i++) { document.body.appendChild(document.createElement('i')); await new Promise(r => setTimeout(r, 30)); } };
      const shown = async (html, ops, act) => {
        const r = await save(html, ops);
        const live = await browser.newPage();
        await live.setContent(r.html);
        await live.waitForTimeout(100);
        await live.evaluate(act || poke);
        await live.waitForTimeout(100);
        const main = await live.$$eval('main > *, main > ul > *', ns => ns.filter(n => n.tagName !== 'UL').map(n => n.textContent.trim() + (n.style.backgroundColor ? ' [' + n.style.backgroundColor + ']' : '')));
        await live.close();
        return { main, html: r.html, held: r.held };
      };

      let r = await shown(doc(cards(5)), [hold,
        { type: 'text', selector: C(2) + ' > h3', id: 'wH', fp: { tag: 'h3', text: 'Card' }, parent: C(2), was: 'Card 2', text: 'Premium' },
        { type: 'delete', selector: C(2), fp: { tag: 'div', cls: 'card', text: 'Premium' }, parent: 'main' }]);
      assert.deepEqual(r.main, ['Card 1', 'Card 3', 'Card 4', 'Card 5'], 'rename then delete: the rename does not walk on to the next card');

      r = await shown(doc(cards(5)), [
        { type: 'insert', anchor: C(2), position: 'inside', html: '<span data-th-ins="k2" data-woven-id="w2">NEW</span>', key: 'k2' },
        { type: 'delete', selector: C(2), fp: { tag: 'div', cls: 'card', text: 'Card NEW' }, parent: 'main' }]);
      assert.deepEqual(r.main, ['Card 1', 'Card 3', 'Card 4', 'Card 5'], 'insert inside then delete: the insert does not move into the next card');

      r = await shown(doc(cards(3)), [hold,
        { type: 'style', selector: C(2), id: 'wA', fp: card, parent: 'main', styles: { backgroundColor: 'red' } },
        { type: 'delete', selector: C(2), fp: card, parent: 'main' }]);
      assert.deepEqual(r.main, ['Card 1', 'Card 3'], 'recolor then delete: the next card keeps its color');

      r = await shown(doc(cards(4)), [
        { type: 'reorder', selector: C(3), id: 'wR', fp: card, parent: 'main', anchor: C(1), anchorMeta: { id: 'wS', fp: card, parent: 'main' }, position: 'before', key: 'kr' },
        { type: 'delete', selector: C(1), fp: card, parent: 'main' }]);
      assert.deepEqual(r.main, ['Card 1', 'Card 2', 'Card 4'], 'move then delete: no other card moves');

      // The page draws the list again: the edits apply again, in order.
      r = await shown(doc(cards(3)), [hold,
        { type: 'text', selector: C(2) + ' > h3', id: 'wH', fp: { tag: 'h3', text: 'Card' }, parent: C(2), was: 'Card 2', text: 'Premium' },
        { type: 'style', selector: C(3), id: 'wB', fp: card, parent: 'main', styles: { backgroundColor: 'red' } },
        { type: 'delete', selector: C(2), fp: { tag: 'div', cls: 'card', text: 'Premium' }, parent: 'main' }],
        async () => { const m = document.querySelector('main'); m.innerHTML = m.innerHTML.replace(/ (style|data-woven-id)="[^"]*"/g, '').replace('</div>', '</div><div class="card"><h3>Card 2</h3></div>'); await new Promise(r => setTimeout(r, 50)); });
      assert.deepEqual(r.main, ['Card 1', 'Card 3 [red]'], 'a redrawn list gets the rename, the recolor and the delete again');

      // The running page adds a row: that is not the deleted row coming back.
      const addRow = () => { const li = document.createElement('li'); li.className = 'row'; li.textContent = 'Item 9'; document.querySelector('ul.rows').append(li); };
      r = await shown(doc(rows), [{ ...row2, replay: true }], addRow);
      assert.deepEqual(r.main, ['Item 1', 'Item 3', 'Item 4', 'Item 9'], 'a row the page adds does not set the delete off again');
      r = await shown(doc(rows), [{ ...row2, replay: true }], () => { const li = document.createElement('li'); li.className = 'row'; li.textContent = 'Item 2'; document.querySelector('ul.rows').append(li); });
      assert.deepEqual(r.main, ['Item 1', 'Item 3', 'Item 4'], 'the deleted row put back is deleted again');

      // Markup with no element has no marker: it is still placed once.
      r = await shown(doc(cards(1)), [{ type: 'insert', anchor: C(1), position: 'after', html: 'hello ', key: 'kt' }]);
      const hellos = await page.evaluate(h => (h.match(/hello /g) || []).length, r.html);
      assert.equal(hellos, 1);
      const live = await browser.newPage();
      await live.setContent(r.html); await live.waitForTimeout(100); await live.evaluate(poke);
      assert.equal(await live.evaluate(() => (document.querySelector('main').textContent.match(/hello/g) || []).length), 1, 'text-only insert is placed once');
      await live.close();

      // Two deletes of lookalikes at one selector are two edits.
      r = await save(doc(rows), [{ ...row2, key: 'd1' }, { ...row2, key: 'd2', fp: { ...row2.fp, x: 'Item 3' } }]);
      assert.ok(!r.html.includes('Item 2') && !r.html.includes('Item 3') && r.html.includes('Item 4'), 'both rows are deleted');

      // Duplicate a card, edit the copy, delete the copy: nothing is left, and
      // the original is not touched (in the file or on the page).
      const two = doc('<div class="card"><h3>Title A</h3></div><div class="card"><h3>Title B</h3></div>');
      const copy = { type: 'insert', anchor: C(1), position: 'after', html: '<div class="card" data-th-ins="kd" data-woven-id="wc"><h3 data-woven-id="wh">Title A</h3></div>', key: 'kd' };
      r = await save(two, [copy,
        { type: 'text', selector: '[data-woven-id="wh"]', id: 'wh', fp: { tag: 'h3', text: 'Title A' }, parent: '[data-woven-id="wc"]', was: 'Title A', text: 'Changed' },
        { type: 'style', selector: '[data-woven-id="wc"]', id: 'wc', fp: { tag: 'div', cls: 'card', text: 'Title A' }, parent: 'main', m: { a: 'data-th-ins', v: 'kd' }, styles: { backgroundColor: 'red' } },
        { type: 'insert', anchor: '[data-woven-id="wc"]', position: 'inside', html: '<b data-th-ins="ki">in</b>', key: 'ki' },
        { type: 'delete', selector: '[data-woven-id="wc"]', fp: { tag: 'div', cls: 'card', text: 'Changed in' }, parent: 'main', cancelIns: 'kd', key: 'd3' }]);
      assert.equal(r.held.length, 0, 'the copy and every edit to it are gone');
      assert.equal(r.html, two, 'the file is as it was');
      // An edit to a copy whose creator is gone finds nothing; it never scans.
      r = await shown(two, [{ type: 'text', selector: '[data-woven-id="wh"]', id: 'wh', fp: { tag: 'h3', text: 'Title A' }, parent: '[data-woven-id="wc"]', was: 'Title A', text: 'Changed' }]);
      assert.deepEqual(r.main, ['Title A', 'Title B'], 'an orphan edit does not land on the original');
      assert.ok(r.html.includes('<h3>Title A</h3>'), 'and is not written onto it');

      // A script adds a lookalike before the target: the selector names the
      // next card in the source. The exact text finds the right one.
      const pre = 'var d=document.createElement("div");d.className="card";d.innerHTML="<h3>Card 0</h3>";document.querySelector("main").prepend(d);';
      r = await save(doc(cards(3), pre), [{ type: 'delete', selector: C(3), fp: { ...card, x: 'Card 2' }, parent: 'main', key: 'd4' }]);
      assert.ok(r.html.includes('Card 3') && !r.html.includes('Card 2'), 'the delete is written on the card the user saw');
      r = await save(doc(cards(3), pre), [{ type: 'style', selector: C(3), id: 'wz', fp: { ...card, x: 'Card 2' }, parent: 'main', styles: { backgroundColor: 'red' } }]);
      assert.ok(/<div class="card" style="background-color: red;"><h3>Card 2/.test(r.html), 'the style is written on the card the user saw');
    }

    // 14. Text never stands in for child elements. An inline edit that landed
    //     on a container once saved the container's whole text, and the
    //     replay flattened every child into one line.
    {
      const banner = { tag: 'div', cls: 'banner', text: 'Notice read this', x: 'Notice read this' };
      const kids = async html => {
        const live = await browser.newPage();
        await live.setContent(html); await live.waitForTimeout(100);
        const out = await live.evaluate(() => ({ b: !!document.querySelector('.banner > b'), text: document.querySelector('.banner').textContent, rows: document.querySelectorAll('ul.rows > li').length }));
        await live.close();
        return out;
      };
      // Nothing changed (`was` is the text): the edit is dropped.
      let r = await save(PAGE, [{ type: 'text', selector: 'main#app > div.banner', fp: banner, was: 'Notice read this', text: 'Notice read this' }]);
      assert.equal(r.html, PAGE, 'an edit that changes nothing leaves the file as it was');
      // Plain text on an element with children: not written, and not replayed.
      r = await save(PAGE, [{ type: 'text', selector: 'main#app > div.banner', fp: banner, was: 'Notice read this', text: 'Flat' }]);
      assert.ok(r.html.includes('<div class="banner"><b>Notice</b> read this</div>'), 'the children stay in the file');
      assert.deepEqual(await kids(r.html), { b: true, text: 'Notice read this', rows: 2 }, 'and on the running page');
      // Text beside a child element is saved with its markup.
      const mixed = { type: 'text', selector: 'main#app > div.banner', fp: banner, was: 'Notice read this', text: 'Notice read that', html: '<b>Notice</b> read that' };
      r = await save(PAGE, [mixed]);
      assert.equal(r.held.length, 0);
      assert.ok(r.html.includes('<div class="banner"><b>Notice</b> read that</div>'), 'the markup is written with the new text');
      r = await save(PAGE, [{ ...mixed, replay: true }]);
      assert.equal(r.held.length, 1);
      assert.deepEqual(await kids(r.html), { b: true, text: 'Notice read that', rows: 2 }, 'a replayed one keeps the child too');
    }

    // 15. Markup is parsed where it goes: SVG shapes stay SVG, table cells
    //     keep their tags.
    {
      const SVGT = '<!doctype html><html><head><title>t</title></head><body><main><svg class="ic" width="20" height="20"><circle class="dot" cx="5" cy="5" r="4"/></svg><table class="t"><tbody><tr class="r"><td class="c">A</td><td class="c">B</td></tr></tbody></table></main></body></html>';
      const r = await save(SVGT, [
        { type: 'insert', anchor: 'main > svg.ic > circle.dot', position: 'after', html: '<rect data-th-ins="k1" width="4" height="4"></rect>', key: 'k1' },
        { type: 'replace', selector: 'main > table.t > tbody > tr.r > :nth-child(1 of td.c)', fp: fp('td', 'c', 'A'), key: 'k3', html: '<td class="c" data-th-rep="k3">New</td>' },
      ]);
      const live = await browser.newPage();
      await live.setContent(r.html); await live.waitForTimeout(100);
      const got = await live.evaluate(() => ({ rect: document.querySelector('svg rect')?.namespaceURI, cells: [...document.querySelectorAll('td')].map(n => n.textContent).join(',') }));
      await live.close();
      assert.deepEqual(got, { rect: 'http://www.w3.org/2000/svg', cells: 'New,B' });
    }

    console.log('edit write-back: ok');
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exit(1); });
