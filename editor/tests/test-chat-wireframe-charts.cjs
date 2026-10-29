/* The timing chart and the scenario grid that Plan and Triage draw
   (WIREFRAME_RULES in kinds/capabilities.py) render in the chat as the rules
   promise. The examples are read from the rules themselves, so the pictures
   the agent is shown are the ones checked here:
   - a `timeline` block is a BEFORE and an AFTER time line under the same
     moments: a card per moment something happens, the `- ` / `? ` / `! ` /
     `> ` marks off the words and on the card's colour, an empty cell left as
     a gap, the `! ` card red, a removed card crossed out, a curved arrow from
     a moved step's old place, an arrow from a `>> ` card to the card it
     affects (its head's tip just off the card's edge, the line stopping at
     the head), `& ` parts drawn as one card cut into pieces, a `= ` card as a
     stack, and the legend naming what is in use;
   - a `scenarios` block is a grid: the corner names both conditions, each
     cell takes its status, and the legend counts the statuses;
   - an impact map is a mermaid chart whose every arrow carries its reason as
     a label, an effect of an effect hangs off that box, the place is bold
     and the `~ ` / `? ` marks come off the words onto the box colour.
   Set SHOTS=<dir> to save screenshots (light and dark). */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const rules = execFileSync('python3', ['-c', 'import sys; sys.path.insert(0, "."); from kinds import capabilities as c; print(c.chat_mode_message("triage", "normal", "x"))'], { cwd: root, encoding: 'utf8' });
const fence = (lang, starts) => {
  const re = new RegExp('```' + lang + '\\n([\\s\\S]*?)\\n```', 'g');
  for (const m of rules.matchAll(re)) if (m[1].startsWith(starts)) return m[1];
  throw new Error('no ' + lang + ' example starting ' + starts);
};
const REPLY = '### Knock-on effects\n\n```mermaid\n' + fence('mermaid', 'flowchart LR\n  X[') + '\n```\n\n### Order and timing\n\n```timeline\n' + fence('timeline', '| | Saves') + '\n```\n\n```timeline\n' + fence('timeline', '| | Day 1') + '\n```\n\n### Gaps\n\n```scenarios\n' + fence('scenarios', '|') + '\n```';
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET' || u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatTestHarness() {
  return html\`<div className="chat-body" style=\${{ width: '640px', padding: '8px' }}>
    <\${ChatBlock} block=\${{ kind: 'text', text: ${JSON.stringify(REPLY)}, key: 't1', seq: 1 }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 700, height: 1100 } }); const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    // The editor page loads mermaid 11 itself (index.html), so the chat uses that build.
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js', 'https://unpkg.com/mermaid@11/dist/mermaid.min.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatTestHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('.md-tl').first().waitFor();
    await page.locator('.md-scen').waitFor();
    await page.locator('.md-mermaid[data-ready="true"]').waitFor();

    const r = await page.evaluate(() => {
      const tl = document.querySelector('.md-tl');
      const lines = [...tl.querySelectorAll('tbody tr')].map(tr => ({
        name: tr.querySelector('th').textContent,
        cells: [...tr.querySelectorAll('td')].map(td => {
          const c = td.querySelector('.md-tl-card');
          return c ? { kind: [...c.classList].find(x => x !== 'md-tl-card') || '', label: c.querySelector('small')?.textContent || '', text: c.querySelector('span').textContent, border: getComputedStyle(c).borderTopColor } : null;
        }),
      }));
      const scen = document.querySelector('.md-scen');
      const cells = [...scen.querySelectorAll('.md-scen-cell')].map(c => ({ status: [...c.classList].find(x => x !== 'md-scen-cell') || '', label: c.querySelector('small')?.textContent || '', text: c.querySelector('span')?.textContent || '', bg: getComputedStyle(c).backgroundImage }));
      return {
        lines,
        moments: [...tl.querySelectorAll('thead th')].slice(1).map(t => t.textContent),
        legend: [...tl.querySelectorAll('.md-chart-key')].map(k => k.textContent.trim()),
        links: [...tl.querySelectorAll('.md-tl-links g')].map(g => ({ kind: g.getAttribute('class').replace('md-tl-link-', ''), d: g.querySelector('.md-tl-line').getAttribute('d'), head: g.querySelector('.md-tl-head').getAttribute('d') })),
        pieces: [...document.querySelectorAll('.md-tl')[1].querySelectorAll('tbody tr:nth-child(2) .md-tl-card')].map(c => { const cs = getComputedStyle(c); return { cls: c.className, label: c.querySelector('small')?.textContent || '', radius: cs.borderRadius, left: cs.borderLeftStyle, right: cs.borderRightStyle, color: cs.borderTopColor, shadow: cs.boxShadow !== 'none', height: Math.round(c.getBoundingClientRect().height) }; }),
        tl2Legend: [...document.querySelectorAll('.md-tl')[1].querySelectorAll('.md-chart-key')].map(k => k.textContent.trim()),
        lineEnd: (() => { const td = tl.querySelector('tbody td:last-child'); const a = getComputedStyle(td, '::before'), b = getComputedStyle(td, '::after'); return { lineRight: a.right, lineColor: a.borderTopColor, headRight: b.right, headColor: b.borderLeftColor }; })(),
        cardBox: Object.fromEntries([...tl.querySelectorAll('[data-tl]')].map(c => { const b = tl.querySelector('.md-tl-box').getBoundingClientRect(), r = c.getBoundingClientRect(); return [c.dataset.tl, [r.left - b.left, r.top - b.top, r.width, r.height].map(Math.round)]; })),
        removedBadge: (() => { const c = tl.querySelector('.md-tl-card.md-tl-removed'); return c ? getComputedStyle(c, '::after').backgroundImage : ''; })(),
        tlOverflow: tl.scrollWidth - tl.clientWidth,
        corner: [scen.querySelector('.md-scen-cols')?.textContent, scen.querySelector('.md-scen-rows')?.textContent],
        cols: [...scen.querySelectorAll('thead th:not(.md-scen-corner)')].map(t => t.textContent),
        rows: [...scen.querySelectorAll('tbody th')].map(t => t.textContent),
        cells,
        scenLegend: [...scen.querySelectorAll('.md-chart-key')].map(k => k.textContent.replace(/\s+/g, ' ').trim()),
        overflow: scen.scrollWidth - scen.clientWidth,
      };
    });

    // Timing chart: the same moments on both lines, the marks on the cards, a gap where nothing happens.
    assert.deepEqual(r.moments, ['Saves the task', '2 days before due', 'Due date', 'Later']);
    assert.deepEqual(r.lines.map(l => l.name), ['BEFORE', 'AFTER']);
    const [before, after] = r.lines;
    assert.deepEqual(before.cells.map(c => c && c.kind), ['', '', '', null], 'plain BEFORE cards, nothing later');
    assert.deepEqual(after.cells.map(c => c.kind), ['md-tl-removed', 'md-tl-broken', 'md-tl-undecided', 'md-tl-moved']);
    assert.equal(after.cells[0].text, 'Due date asked on save', 'the >> pointer comes off the words');
    assert.match(r.removedBadge, /data:image\/svg/, 'a removed card carries an X badge');
    assert.ok(!after.cells.some(c => /^[+\-~?!] /.test(c.text)), 'no mark left in the words');
    assert.equal(after.cells[1].label, 'Goes wrong');
    assert.equal(after.cells[1].text, 'No reminder: no day to count from');
    assert.equal(after.cells[1].border, 'rgb(220, 38, 38)', 'the moment it goes wrong is red');
    assert.deepEqual(r.legend, ['Goes wrong', 'Removed', 'Moved', 'Undecided', 'Breaks']);
    // The time line stops where its end arrow starts, both solid, so nothing doubles up darker.
    assert.deepEqual([r.lineEnd.lineRight, r.lineEnd.headRight], ['8px', '0px']);
    assert.ok(!/\/|rgba|transparent/.test(r.lineEnd.lineColor + r.lineEnd.headColor), 'solid line colours: ' + JSON.stringify(r.lineEnd));
    // Two arrows: the moved step curves from BEFORE's first card down to AFTER's last,
    // and the removed step arcs under its row into the card it breaks.
    assert.deepEqual(r.links.map(l => l.kind).sort(), ['broke', 'moved']);
    const pt = (d) => d.match(/-?[\d.]+/g).map(Number);
    const moved = r.links.find(l => l.kind === 'moved'), mv = pt(moved.d), mh = pt(moved.head), [b0, a3] = [r.cardBox['0-0'], r.cardBox['1-3']];
    assert.ok(Math.abs(mv[1] - (b0[1] + b0[3])) < 2 && mv[0] > b0[0] && mv[0] < b0[0] + b0[2], 'moved arrow leaves the bottom of the BEFORE card');
    assert.ok(Math.abs(mh[1] - (a3[1] - 1)) < 1.5 && mh[0] > a3[0] && mh[0] < a3[0] + a3[2], 'its tip lands just above its new place: ' + mh + ' vs ' + a3);
    assert.ok(Math.abs(mv[7] - mh[3]) < 0.5 && Math.abs(mv[6] - mh[0]) < 0.5, 'the line stops at the head base, under the tip');
    const broke = r.links.find(l => l.kind === 'broke'), br = pt(broke.d), bh = pt(broke.head), [a0, a1] = [r.cardBox['1-0'], r.cardBox['1-1']];
    assert.ok(br[0] > a0[0] && br[0] < a0[0] + a0[2] && bh[0] > a1[0] && bh[0] < a1[0] + a1[2], 'removed card points at the card it breaks');
    assert.ok(Math.abs(bh[1] - (a1[1] + a1[3] + 1)) < 1.5 && bh[3] > bh[1], 'tip just under that card, pointing up');

    // Split parts are one card cut into pieces; the merge is a stack.
    const [p1, p2, mg] = r.pieces;
    assert.deepEqual([p1.label, p2.label, mg.label], ['Split', '', 'Merged']);
    assert.deepEqual([p1.radius, p1.left, p1.right], ['4px 0px 0px 4px', 'solid', 'dashed']);
    assert.deepEqual([p2.radius, p2.left, p2.right], ['0px 4px 4px 0px', 'dashed', 'solid']);
    assert.equal(p1.color, p2.color, 'one colour for the set');
    assert.equal(p1.height, p2.height, 'the pieces share one height');
    assert.ok(mg.shadow, 'the merged card is drawn as a stack');
    assert.deepEqual(r.tl2Legend, ['Split', 'Merged']);
    assert.ok(r.tlOverflow <= 0, 'the timeline fits a 640px chat');

    // Scenario grid: both conditions in the corner, every cell typed, the gap counted.
    assert.deepEqual(r.corner, ['Moment', 'Person']);
    assert.deepEqual(r.cols, ['Placing the order', 'Order on its way', 'Sending it back']);
    assert.deepEqual(r.rows, ['Signed in', 'Guest']);
    assert.deepEqual(r.cells.map(c => c.status), ['md-scen-changed', 'md-scen-same', 'md-scen-same', 'md-scen-changed', 'md-scen-changed', 'md-scen-gap']);
    const gap = r.cells[5];
    assert.equal(gap.label, 'Gap');
    assert.equal(gap.text, 'no order history to start a return from');
    assert.match(gap.bg, /repeating-linear-gradient/, 'a gap is hatched');
    assert.deepEqual(r.scenLegend, ['Gap 1', 'Changed 3', 'Same 2']);
    assert.ok(r.overflow <= 0, 'the grid fits a 640px chat');

    // Impact map: every arrow says why the change reaches that place, and the
    // returns box hangs off order history, the effect that causes it.
    const im = await page.evaluate(() => {
      const m = document.querySelector('.md-mermaid');
      const node = (id) => m.querySelector('g.node[id*="flowchart-' + id + '-"]');
      return {
        links: [...m.querySelectorAll('path.flowchart-link')].map(p => (/L[-_](\w+)[-_](\w+)[-_]\d+$/.exec(p.id) || []).slice(1).join('>')).sort(),
        reasons: [...m.querySelectorAll('g.edgeLabel')].map(e => e.textContent.trim()).filter(Boolean),
        marks: ['A', 'B', 'C'].map(id => [...node(id).classList].find(c => c.startsWith('md-mer-')) || ''),
        place: node('B').querySelector('b')?.textContent,
        words: node('C').textContent.trim(),
        legend: [...m.querySelectorAll('.md-mermaid-key')].map(k => k.textContent.trim()),
      };
    });
    assert.deepEqual(im.links, ['B>C', 'X>A', 'X>B']);
    assert.deepEqual(im.reasons, ['the guest typesan email address', 'no account tosave the order to', 'returns startfrom order history']);
    assert.deepEqual(im.marks, ['md-mer-changed', 'md-mer-changed', 'md-mer-undecided']);
    assert.equal(im.place, 'Order history', 'the place is bold');
    assert.ok(im.words.startsWith('Returns'), 'the mark comes off the words: ' + im.words);
    assert.deepEqual(im.legend, ['Changed', 'Undecided']);

    // Loose agent writing still parses: bold status words, a bare status, the `/` corner, a third condition.
    const loose = await page.evaluate(() => scenariosParse('On a phone\n| Person / Moment | Later |\n|---|---|\n| Guest | **Breaks**: dead end |\n| Member | Same |\n\nOn a computer\n| Person / Moment | Later |\n|---|---|\n| Guest | Fine |'));
    assert.equal(loose.length, 2);
    assert.deepEqual([loose[0].title, loose[0].rowsName, loose[0].colsName], ['On a phone', 'Person', 'Moment']);
    assert.deepEqual(loose[0].rows.map(x => x.cells[0]), [{ status: 'breaks', text: 'dead end' }, { status: 'same', text: '' }]);
    assert.deepEqual(loose[1].rows[0].cells[0], { status: '', text: 'Fine' });
    assert.equal(await page.evaluate(() => scenariosParse('no table here')), null);
    const tlLoose = await page.evaluate(() => timelineParse('| | Day 1 | Day 3 |\n|---|---|---|\n| AFTER | - Email goes out | - |'));
    assert.deepEqual(tlLoose.lines[0].events, [{ kind: 'removed', text: 'Email goes out', to: '' }, { kind: '', text: '', to: '' }]);
    // A pointer whose words are only on BEFORE lands on this row's card at that moment.
    const ptr = await page.evaluate(() => timelineLinks(timelineParse('| | A | B |\n|---|---|---|\n| BEFORE | Enters the date | Reminder day set |\n| AFTER | - Enters the date >> Reminder day set | ! No reminder day |')).map(l => [l.kind, l.from.r + '-' + l.from.c, l.to.r + '-' + l.to.c]));
    assert.deepEqual(ptr, [['broke', '1-0', '1-1']]);

    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      await page.locator('.chat-body').screenshot({ path: path.join(shots, 'charts-light.png') });
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await page.locator('.chat-body').screenshot({ path: path.join(shots, 'charts-dark.png') });
    }
    assert.deepEqual(errors, []);
    console.log('PASS test-chat-wireframe-charts');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
