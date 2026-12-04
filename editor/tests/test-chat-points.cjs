/* Point tool on the chat transcript, against an isolated fixture (a full
   ChatDrawer with the point tool, history served by a stub, every POST
   captured, no daemon). While pointing, a click on a message points at all
   of it, a drag or a double click points at the selected text, a link under
   the press does not fire, and the "=" one-shot disarms after one point.
   Badges sit on the messages and the selected words are highlighted; the
   A new point opens its note box at the spot and sits in the message box
   as an attachment that carries the note; the attachment reopens the box.
   The send carries the chat lines and the notes in <pointed-targets>, the badges then leave,
   and a sent [n] parses back, previews the words and jumps to the message.
   A new chat's first send keeps the tool on for the spawned run.
   Pictures: a send uploads one sheet (a tile per pictured point: an image,
   an HTML preview element, a diagram, a page element) and names it in the
   block; hover cards show the point's tile, or its picture before the send.
   Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const HISTORY = [
  { seq: 0, type: 'user_message', data: { text: 'Make the header bigger and the footer darker.' } },
  { seq: 1, type: 'agent', data: { type: 'text_delta', delta: 'Here is the plan. First the header grows to 64px. Then the footer gets a darker tone. See [the docs](https://example.com/docs) for details.' } },
  { seq: 2, type: 'agent', data: { type: 'status', label: 'done' } },
  { seq: 3, type: 'user_message', data: { text: 'Thanks, one more thing.' } },
  { seq: 4, type: 'agent', data: { type: 'status', label: 'done', result: 'Second reply, with one word to pick: banana split here.' } },
  { seq: 5, type: 'user_message', data: { text: 'Show me the options.' } },
  { seq: 6, type: 'agent', data: { type: 'text_delta', delta: 'Options below.\n\n| Option | Look |\n| --- | --- |\n| 1 | Pixel |\n| 2 | Handheld |\n\n```js\nconst x = 1;\n```\n\n![hero](img/a.svg)\n\n```html\n<fieldset><legend>Empty-state panel</legend><p>No information has been requested yet.</p><button>Request Information</button></fieldset>\n```\n\nThat is all.' } },
  { seq: 7, type: 'agent', data: { type: 'status', label: 'done' } },
];
const posts = [];
const files = new Map();   // uploaded attachments, served back
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      posts.push({ path: u.pathname, body });
      res.setHeader('content-type', 'application/json');
      if (u.pathname === '/__attachment') {
        const name = 'attachments/' + posts.length + '-points.png';
        files.set('/' + name, Buffer.from(JSON.parse(body).data_uri.split(',')[1], 'base64'));
        return res.end(JSON.stringify({ ok: true, path: name }));
      }
      res.end('{"ok":true}');
    });
    return;
  }
  if (files.has(u.pathname)) { res.setHeader('content-type', 'image/png'); return res.end(files.get(u.pathname)); }
  if (u.pathname.startsWith('/img/')) { res.setHeader('content-type', 'image/svg+xml'); return res.end('<svg xmlns="http://www.w3.org/2000/svg" width="160" height="60"><rect width="100%" height="100%" fill="#2a7"/></svg>'); }
  if (u.pathname === '/__chat') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ events: HISTORY })); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatPointsHarness() {
  // One drawer instance across runs, like the workflow chat (key "left-chat"):
  // the new-chat shell's first send swaps in the spawned run.
  const [run, setRun] = useState(() => ({ runId: 'run1', title: 'Fixture chat', historical: true }));
  window.__harnessSetRun = setRun;
  const spawn = async (...a) => { window.__spawnArgs = JSON.stringify(a); const r = { runId: 'run2', title: 'New chat', historical: true }; setRun(r); return r; };
  // The canvas mounts on demand (step 14), beside the drawer like the app.
  const [canvas, setCanvas] = useState(false);
  window.__harnessCanvas = setCanvas;
  const [data, setData] = useState({ pan: { x: 40, y: 60 }, zoom: 1, edges: [],
    nodes: [{ id: 'n-brief', kind: 'prompt', title: 'Brief', text: 'A short brief', x: 40, y: 320, w: 280, h: 200 }],
    wb: [{ id: 'wb-s', type: 'sticky', x: 60, y: 40, w: 180, h: 180, text: 'Idea one' }] });
  const selected = useRef(null), deleted = useRef(new Set()), deletedWb = useRef(new Set());
  // Step 16: the canvas alone, owning its chat column like the app does,
  // with no thread open yet.
  const [ownRun, setOwnRun] = useState(null);
  useEffect(() => { if (canvas === 'own') window.WovenPoints.setActive(ownRun ? (ownRun.runId || 'draft') : null); }, [canvas, ownRun]);
  if (canvas === 'own') return html\`<div id="canvas-host" style=\${{ position: 'relative', width: '1180px', height: '900px', transform: 'translateZ(0)', overflow: 'hidden' }}>
    <\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]}
      chatExists=\${!!ownRun} onOpenNewChat=\${() => setOwnRun({ runId: null, isNew: true, title: 'New chat' })}
      chatPanel=\${ownRun && html\`<\${ChatDrawer} run=\${ownRun} variant="tile" embedded=\${true} pointTool=\${true} onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${spawn}/>\`}/>
  </div>\`;
  return html\`<div style=\${{ display: 'flex', height: '1460px' }}>
    <div style=\${{ width: '460px', flex: 'none', height: '1460px', display: 'flex', flexDirection: 'column' }}>
      <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true} pointTool=\${true}
        onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${spawn}/>
    </div>
    \${canvas && html\`<div id="canvas-host" style=\${{ position: 'relative', flex: '1 1 0', minWidth: 0, height: '700px', transform: 'translateZ(0)', overflow: 'hidden' }}>
      <\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]}/>
    </div>\`}
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1200, height: 1500 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.route('https://example.com/**', route => route.fulfill({ status: 200, contentType: 'text/html', body: '<p>docs</p>' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js', 'https://unpkg.com/html2canvas-pro@1.5.8/dist/html2canvas-pro.min.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['tools/_shared/interaction.js', 'edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatPointsHarness}/><${ChatImageLightbox}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('[data-chat-seq="4"]').waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(300); await page.screenshot({ path: path.join(shots, name + '.png') }); } };

    const ta = page.locator('.chat-composer-input');
    const points = () => page.evaluate(() => JSON.parse(JSON.stringify(window.WovenPoints.list('run1'))));
    const badges = () => page.locator('.chat-point-layer .wf-point-badge .wf-point-num').allTextContents();
    // Viewport box of a phrase inside a message.
    const phraseBox = (seq, phrase) => page.evaluate(([seq, phrase]) => {
      const row = document.querySelector('[data-chat-seq="' + seq + '"]');
      const w = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
      for (let n = w.nextNode(); n; n = w.nextNode()) {
        const i = n.data.indexOf(phrase);
        if (i < 0) continue;
        const r = document.createRange();
        r.setStart(n, i); r.setEnd(n, i + phrase.length);
        const rs = [...r.getClientRects()];
        const a = rs[0], b = rs[rs.length - 1];
        return { x0: a.left, y0: a.top + a.height / 2, x1: b.right, y1: b.top + b.height / 2 };
      }
      return null;
    }, [seq, phrase]);

    // Every badge in the margin: none of it over any text of its message.
    const badgesClearOfText = () => page.evaluate(() => [...document.querySelectorAll('.chat-point-layer .wf-point-badge')].map(b => {
      const n = Number(b.querySelector('.wf-point-num').textContent);
      const p = window.WovenPoints.get('run1', n);
      const row = document.querySelector('[data-chat-seq="' + p.seq + '"]');
      const br = b.querySelector('.wf-point-num').getBoundingClientRect();
      const w = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
      for (let t = w.nextNode(); t; t = w.nextNode()) {
        const r = document.createRange(); r.selectNodeContents(t);
        for (const q of r.getClientRects()) {
          if (q.width && br.left < q.right - 0.5 && br.right > q.left + 0.5 && br.top < q.bottom - 0.5 && br.bottom > q.top + 0.5) return n + ' covers "' + t.data.trim().slice(0, 20) + '"';
        }
      }
      return null;
    }).filter(Boolean));

    // 1. The crosshair arms pointing on the transcript too.
    await page.locator('.chat-composer-point').click();
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), 'true', 'transcript is armed');

    // 1b. While pointing, the words of a message show the text cursor (a
    // drag there points at them); a part or the space past the words keeps
    // the crosshair.
    const cursorAt = async (x, y) => {
      await page.mouse.move(x, y);
      return page.evaluate(([x, y]) => getComputedStyle(document.elementFromPoint(x, y)).cursor, [x, y]);
    };
    const word = await phraseBox(1, 'header grows');
    assert.equal(await cursorAt((word.x0 + word.x1) / 2, word.y0), 'text', 'text cursor on the words');
    const linkWord = await phraseBox(1, 'the docs');
    assert.equal(await cursorAt((linkWord.x0 + linkWord.x1) / 2, linkWord.y0), 'text', 'text cursor on link words too');
    const lastLine = await phraseBox(6, 'That is all.');
    assert.equal(await cursorAt(lastLine.x1 + 60, lastLine.y1), 'crosshair', 'crosshair past the end of the words');
    const cellWords = await phraseBox(6, 'Handheld');
    assert.equal(await cursorAt((cellWords.x0 + cellWords.x1) / 2, cellWords.y0), 'crosshair', 'crosshair on a table cell (a part)');
    const codeWords = await phraseBox(6, 'const x');
    assert.equal(await cursorAt((codeWords.x0 + codeWords.x1) / 2, codeWords.y0), 'crosshair', 'crosshair on a code block (a part)');
    assert.equal(await cursorAt((word.x0 + word.x1) / 2, word.y0), 'text', 'back on the words');
    await page.mouse.move(1000, 10);
    assert.equal(await page.locator('[data-point-text]').count(), 0, 'leaving the transcript clears the mark');

    // 2. A click on a reply points at the whole reply: chip, badge on its edge.
    const plan = await phraseBox(1, 'Here is the plan');
    await page.mouse.click(plan.x0 + 30, plan.y0);
    await page.waitForTimeout(450);
    let pts = await points();
    assert.equal(pts.length, 1, 'one point');
    assert.deepEqual([pts[0].kind, pts[0].seq, pts[0].role, !!pts[0].quote], ['chat', 1, 'assistant', false]);
    assert.ok(pts[0].excerpt.startsWith('Here is the plan. First the header grows to 64px.'), 'excerpt is the start of the reply: ' + pts[0].excerpt);
    assert.equal(await ta.inputValue(), '', 'nothing lands in the message text');
    const att = n => page.locator('.chat-composer-pointnote[data-pointnote-n="' + n + '"]');
    const box = page.locator('.wf-point-note');
    assert.equal(await att(1).count(), 1, 'the point is an attachment of the message');
    assert.deepEqual(await badges(), ['1']);
    // 2b. Its note box is open at the spot with the caret in it: typing is
    // the note, Enter keeps it, and the attachment then shows the note.
    await box.waitFor();
    assert.equal(await page.evaluate(() => document.activeElement.className), 'wf-point-note-input', 'typing goes to the note');
    const boxAt = await box.boundingBox();
    const colAt = await page.locator('.chat-body').boundingBox();
    assert.ok(boxAt.x >= colAt.x + colAt.width, 'the box stands beside the transcript, not over the message ' + JSON.stringify({ boxAt, colAt }));
    await page.keyboard.type('shorter please');
    await shot('0-note-box');
    await page.keyboard.press('Enter');
    await page.waitForTimeout(100);
    assert.equal(await box.count(), 0, 'Enter closes the box');
    assert.equal((await points())[0].note, 'shorter please', 'the note is on the point');
    assert.equal(await att(1).locator('.chat-composer-pointnote-text').textContent(), 'shorter please', 'the attachment shows the note');
    assert.equal(await page.evaluate(() => document.activeElement.className), 'chat-composer-input', 'focus returns to the message box');
    // 2c. The attachment opens the box again with the note in it.
    await att(1).locator('.chat-composer-pointnote-open').click();
    await box.waitFor();
    assert.equal(await box.locator('textarea').inputValue(), 'shorter please');
    await page.keyboard.type(', and warmer');
    await page.keyboard.press('Escape');
    await page.waitForTimeout(100);
    assert.equal((await points())[0].note, 'shorter please, and warmer', 'Escape keeps what was typed');
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), 'true', 'still pointing');
    const plan2 = await phraseBox(1, 'Here is the plan');
    const geo1 = await page.evaluate(() => {
      const b = document.querySelector('.chat-point-layer .wf-point-badge .wf-point-num').getBoundingClientRect();
      const row = document.querySelector('[data-chat-seq="1"]');
      return { bx: b.left + b.width / 2, by: b.top + b.height / 2, right: b.right, tint: getComputedStyle(row).backgroundColor };
    });
    assert.ok(geo1.right <= plan2.x0 && Math.abs(geo1.by - plan2.y0) < 3, 'badge in the margin, level with the first line ' + JSON.stringify({ geo1, plan2 }));
    assert.ok(!/^(transparent|rgba\(0, 0, 0, 0\))$/.test(geo1.tint), 'a whole reply is tinted: ' + geo1.tint);
    assert.deepEqual(await badgesClearOfText(), [], 'no badge over text');

    // 3. A press on a link inside a message points; the link does not open.
    const link = page.locator('[data-chat-seq="1"] a').first();
    await link.click();
    await page.waitForTimeout(450);
    assert.equal(context.pages().length, 1, 'no page opened by the link');
    assert.equal((await points()).length, 1, 'same message again names the same point');
    assert.equal(await box.locator('textarea').inputValue(), 'shorter please, and warmer', 'and opens its note again');

    // 4. Dragging over words points at exactly those words, highlighted.
    const tone = await phraseBox(1, 'footer gets a darker tone');
    // Starts inside "footer" and stops inside "tone": snaps to whole words.
    await page.mouse.move(tone.x0 + 9, tone.y0);
    await page.mouse.down();
    await page.mouse.move(tone.x1 - 8, tone.y1, { steps: 8 });
    await page.mouse.up();
    await page.waitForTimeout(200);
    pts = await points();
    assert.equal(pts.length, 2, 'drag made a second point');
    assert.deepEqual([pts[1].seq, pts[1].quote], [1, 'footer gets a darker tone']);
    const hl = await page.evaluate(() => {
      const h = CSS.highlights.get('woven-point');
      return h ? [...h].map(r => r.toString()) : null;
    });
    assert.deepEqual(hl, ['footer gets a darker tone'], 'the words are highlighted');
    assert.equal(await page.evaluate(() => getSelection().isCollapsed), true, 'the selection gave way to the highlight');
    const tone2 = await phraseBox(1, 'footer');
    const geo2 = await page.evaluate(() => {
      const b = [...document.querySelectorAll('.chat-point-layer .wf-point-badge')].find(x => x.textContent.trim().startsWith('2'));
      return b ? b.querySelector('.wf-point-num').getBoundingClientRect().toJSON() : null;
    });
    // Level with the words' first line, or stacked one step under badge 1
    // when the words start on the line badge 1 already holds.
    const cy2 = geo2 && geo2.top + geo2.height / 2;
    assert.ok(geo2 && (Math.abs(cy2 - tone2.y0) < 3 || Math.abs(cy2 - tone2.y0 - 21) < 3) && geo2.right <= plan2.x0, 'badge 2 in the margin by its line ' + JSON.stringify({ geo2, tone2 }));
    assert.deepEqual(await badgesClearOfText(), [], 'no badge over text (two on one reply)');

    // 4b. Hovering the words shows a handle at each end; they hold while the
    // pointer slips just off the words, and go a beat after it leaves.
    const shownHandles = () => page.locator('.chat-point-handle[data-show="true"]').count();
    const hlText = () => page.evaluate(() => { const h = CSS.highlights.get('woven-point'); return h ? [...h].map(r => r.toString()) : null; });
    const darker = await phraseBox(1, 'darker');
    await page.mouse.move((darker.x0 + darker.x1) / 2, darker.y0);
    await page.waitForTimeout(50);
    assert.equal(await shownHandles(), 2, 'hover on the words shows both handles');
    await shot('text-handles');
    const hs0 = await page.locator('.chat-point-handle[data-end="start"]').boundingBox();
    const he0 = await page.locator('.chat-point-handle[data-end="end"]').boundingBox();
    assert.ok(Math.abs(hs0.x + 1 - tone.x0) < 3 && Math.abs(he0.x + 1 - tone.x1) < 3, 'handles stand at the ends of the words ' + JSON.stringify({ hs0, he0, tone }));
    await page.mouse.move((darker.x0 + darker.x1) / 2, darker.y0 + 22);
    await page.waitForTimeout(800);
    assert.equal(await shownHandles(), 2, 'just off the words the handles hold');
    await page.mouse.move(1000, darker.y0);
    await page.waitForTimeout(150);
    assert.equal(await shownHandles(), 2, 'off the transcript they wait a beat');
    await page.waitForTimeout(700);
    assert.equal(await shownHandles(), 0, 'then they go');
    // Drags a knob so its line lands on the middle of a phrase.
    const dragKnob = async (end, seq, phrase, edge) => {
      const target = await phraseBox(seq, phrase);
      const words = await phraseBox(1, (await points())[1].quote.split(' ').slice(end === 'end' ? -1 : 0)[0]);
      await page.mouse.move((words.x0 + words.x1) / 2, words.y0);
      await page.waitForTimeout(50);
      const knob = await page.locator('.chat-point-handle[data-end="' + end + '"][data-show="true"] .chat-point-handle-knob').boundingBox();
      const bar = await page.locator('.chat-point-handle[data-end="' + end + '"][data-show="true"]').boundingBox();
      const kx = knob.x + knob.width / 2, ky = knob.y + knob.height / 2;
      // Move only by the line it stands on: the knob is above or below it.
      const dy = ky - (bar.y + bar.height / 2);
      // Slipping off the words on the way to the knob keeps it there.
      await page.mouse.move(kx + 12, ky + (end === 'end' ? 10 : -10));
      await page.waitForTimeout(300);
      await page.mouse.move(kx, ky);
      await page.mouse.down();
      const tx = edge === 'start' ? target.x0 + 2 : edge === 'end' ? target.x1 - 2 : (target.x0 + target.x1) / 2;
      await page.mouse.move(tx, target.y0 + dy, { steps: 10 });
      await page.mouse.up();
      await page.waitForTimeout(100);
    };
    await dragKnob('end', 1, 'docs', 'mid');
    pts = await points();
    assert.equal(pts.length, 2, 'moving a handle makes no new point');
    assert.deepEqual([pts[1].n, pts[1].quote], [2, 'footer gets a darker tone. See the docs'], 'the end moved to the word under it');
    assert.deepEqual(await hlText(), ['footer gets a darker tone. See the docs'], 'the highlight follows');
    assert.equal(context.pages().length, 1, 'releasing on a link does not open it');
    assert.equal(await att(2).count(), 1, 'the attachment stays');
    await dragKnob('start', 1, 'details', 'mid');
    assert.equal((await points())[1].quote, 'docs', 'the start never crosses the end: one word stays');
    await dragKnob('start', 1, 'footer', 'start');
    await dragKnob('end', 1, 'tone', 'mid');
    pts = await points();
    assert.deepEqual([pts.length, pts[1].quote], [2, 'footer gets a darker tone'], 'handles move both ends back');
    assert.deepEqual(await hlText(), ['footer gets a darker tone']);
    await page.mouse.move(1000, 10);
    await page.waitForTimeout(700);

    // 5. A double click on a word makes ONE point (the word), not two.
    const banana = await phraseBox(4, 'banana');
    await page.mouse.dblclick((banana.x0 + banana.x1) / 2, banana.y0);
    await page.waitForTimeout(450);
    pts = await points();
    assert.equal(pts.length, 3, 'a double click is one point');
    assert.deepEqual([pts[2].seq, pts[2].quote], [4, 'banana']);

    // 6. A user message works the same way.
    const mine = await phraseBox(0, 'Make the header');
    await page.mouse.click(mine.x0 + 10, mine.y0);
    await page.waitForTimeout(450);
    pts = await points();
    assert.deepEqual([pts[3].seq, pts[3].role, !!pts[3].quote], [0, 'user', false]);
    assert.deepEqual((await badges()).sort(), ['1', '2', '3', '4']);
    assert.deepEqual(await badgesClearOfText(), [], 'no badge over text (all four)');
    assert.equal(await page.locator('[data-chat-seq="0"]').evaluate(el => getComputedStyle(el).outlineStyle), 'solid', 'a whole user message is ringed');
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), 'true', 'the crosshair stays armed');
    await shot('1-chat-points');

    // 7. The hover card names the words.
    await att(3).locator('.chat-composer-pointnote-open').hover();
    await page.locator('.wf-point-hover .chat-point-quote').waitFor();
    assert.equal(await page.locator('.wf-point-hover .chat-point-quote').textContent(), 'banana');
    await page.mouse.move(5, 5);

    // 8. Send: the block spells out the chat lines, then the badges leave.
    await page.locator('.chat-composer-point').click();
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), null, 'disarmed');
    await ta.click();
    await page.keyboard.press('End');
    await page.keyboard.type('explain these');
    await page.keyboard.press('Control+Enter');
    await page.waitForTimeout(500);
    const sent = posts.find(p => /^\/__run\/run1\/(resume|user-message)$/.test(p.path));
    assert.ok(sent, 'message sent: ' + JSON.stringify(posts.map(p => p.path)));
    const text = JSON.parse(sent.body).text;
    assert.ok(text.startsWith('<pointed-targets>\n'), 'block first');
    for (const line of [
      '[1] your reply in this chat (msg 1), starting "Here is the plan. First the header grows to 64px.',
      '\n    my note: "shorter please, and warmer"\n[2] ',
      '[2] your reply in this chat (msg 1), starting "Here is the plan.',
      '    only this part: "footer gets a darker tone"\n',
      '[3] your reply in this chat (msg 4), starting "Second reply, with one word to pick: banana split here."\n    only this part: "banana"\n',
      '[4] my message in this chat (msg 0), starting "Make the header bigger and the footer darker."\n',
      'In the message, [1] [2] [3] [4] point at exactly these parts of the chat.\nA note under a number is what I say about that one, and a file attached to it belongs to that note.\n</pointed-targets>',
    ]) assert.ok(text.includes(line), 'block has: ' + line + '\n---\n' + text);
    await page.waitForTimeout(300);
    assert.deepEqual(await badges(), [], 'sent points leave the transcript');
    assert.equal(await page.locator('.chat-composer-pointnote').count(), 0, 'and the message box');
    assert.equal(await page.evaluate(() => CSS.highlights.has('woven-point')), false, 'and so does the highlight');

    // 9. A sent bubble parses the block back, badges [n], and a chat [n]
    //    jumps to its message.
    const parsed = await page.evaluate((t) => [...__pointsInMessage(t).values()].map(p => [p.n, p.kind, p.seq, p.role, p.quote || null]), text);
    assert.deepEqual(parsed, [[1, 'chat', 1, 'assistant', null], [2, 'chat', 1, 'assistant', 'footer gets a darker tone'], [3, 'chat', 4, 'assistant', 'banana'], [4, 'chat', 0, 'user', null]]);
    await page.evaluate((t) => {
      const host = document.createElement('div');
      host.id = 'sent-host';
      document.querySelector('.chat-body').appendChild(host);
      ReactDOM.createRoot(host).render(html`<${ChatBlock} block=${{ kind: 'user_message', data: { text: t }, key: 'um-x', seq: 99 }} runId="run-elsewhere" answers=${{}} onAnswered=${() => {}} processEnded=${true}/>`);
    }, text);
    assert.equal(await page.evaluate((t) => __pointsInMessage(t).get(1).note, text), 'shorter please, and warmer', 'the note parses back');
    assert.deepEqual(await page.locator('#sent-host .chat-bubble-point').first().waitFor().then(() => page.locator('#sent-host .chat-bubble-point-note').allTextContents()).then(a => a.slice(0, 2)),
      ['shorter please, and warmer', 'footer gets a darker tone'], 'the bubble lists each point with its note, or what it names');
    const sentNum = page.locator('#sent-host .wf-point-num.is-jump', { hasText: '3' }).first();
    await sentNum.waitFor();
    await sentNum.hover();
    await page.locator('.wf-point-hover .chat-point-quote').waitFor();
    assert.equal(await page.locator('.wf-point-hover .chat-point-quote').textContent(), 'banana', 'parsed-back preview');
    await sentNum.click();
    // A point at words flashes those words; a whole message flashes its row.
    assert.equal(await page.evaluate(() => CSS.highlights.has('woven-point-hit') || document.querySelector('[data-chat-seq="4"]').classList.contains('chat-row-hit')), true, 'jumped to the message');

    // 10. "=" arms a one-shot: one point replaces the token and disarms.
    await ta.click();
    await page.keyboard.type('also =');
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), 'true', '"=" arms the transcript');
    const second = await phraseBox(4, 'Second reply');
    await page.mouse.click(second.x0 + 10, second.y0);
    await page.waitForTimeout(450);
    assert.equal(await ta.inputValue(), 'also ', 'the "=" is spent: ' + JSON.stringify(await ta.inputValue()));
    assert.equal(await att(5).count(), 1, 'the point is an attachment');
    assert.equal(await box.locator('.wf-point-num').textContent(), '5', 'with its note box open');
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), null, 'one-shot disarmed');
    await shot('2-one-shot');

    // 11. Parts of a reply: a cell, a code block, an image and an element
    //     inside an HTML preview each get their own point; plain prose in
    //     the same reply still names the whole reply.
    const reply = page.locator('[data-chat-seq="6"]');
    await reply.locator('iframe').waitFor();
    await page.locator('.chat-composer-point').click();
    const cell = reply.locator('td', { hasText: 'Handheld' });
    await cell.hover();
    assert.equal(await cell.evaluate(el => getComputedStyle(el).outlineStyle), 'solid', 'the cell takes the hover ring');
    assert.equal(await reply.evaluate(el => getComputedStyle(el).outlineStyle), 'none', 'the reply lets go of it');
    await cell.click();
    await page.waitForTimeout(450);
    await reply.locator('pre').click();
    await page.waitForTimeout(450);
    await reply.locator('img').click();
    await page.waitForTimeout(450);
    assert.equal(await page.locator('.chat-image-lightbox').count(), 0, 'the image click did not open the lightbox');
    const frame = page.frameLocator('[data-chat-seq="6"] iframe');
    await frame.locator('p').click();
    await page.waitForTimeout(450);
    const prose = await phraseBox(6, 'That is all');
    await page.mouse.click(prose.x0 + 10, prose.y0);
    await page.waitForTimeout(450);
    pts = (await points()).filter(p => p.seq === 6);
    assert.deepEqual(pts.map(p => p.part ? p.part.type : 'whole'), ['cell', 'code', 'image', 'preview-el', 'whole'], JSON.stringify(pts));
    assert.equal(pts[0].part.detail, 'table 1, row 2, column "Look": "Handheld"');
    assert.equal(pts[3].part.selector, 'body > fieldset:nth-child(1) > p:nth-child(2)');
    assert.equal(await frame.locator('p').evaluate(el => getComputedStyle(el).outlineStyle), 'solid', 'the preview outlines its element');
    assert.equal(await cell.evaluate(el => getComputedStyle(el).outlineStyle), 'solid', 'the pointed cell keeps its ring');
    for (const sel of ['pre', 'img']) {
      const o = await reply.locator(sel).evaluate(el => [getComputedStyle(el).outlineStyle, getComputedStyle(el).outlineOffset]);
      assert.deepEqual(o, ['solid', '-2px'], sel + ' ringed inside its own box');
    }
    await page.mouse.move(900, 40);
    assert.deepEqual(await badgesClearOfText(), [], 'no part badge over text');
    const pv = await page.evaluate(() => {
      const f = document.querySelector('[data-chat-seq="6"] iframe');
      const n = window.WovenPoints.list('run1').find(p => p.part && p.part.type === 'preview-el').n;
      const b = [...document.querySelectorAll('.chat-point-layer .wf-point-badge')].find(x => x.querySelector('.wf-point-num').textContent === String(n));
      const r = f.__thPointRects && f.__thPointRects['body > fieldset:nth-child(1) > p:nth-child(2)'];
      return { frameTop: f.getBoundingClientRect().top, elTop: r ? r.top : null, badgeTop: b ? b.querySelector('.wf-point-num').getBoundingClientRect().top : null };
    });
    assert.ok(pv.elTop != null && pv.badgeTop != null && Math.abs(pv.badgeTop - (pv.frameTop + pv.elTop)) < 6, 'preview badge level with its element ' + JSON.stringify(pv));
    await shot('3-parts');
    // Before the send, the image point's chip shows the picture in memory.
    const imgN = pts[2].n;
    await page.waitForFunction((n) => { const e = WF_POINT_SHOTS.get('run1:' + n); return e && e.shot; }, imgN);
    await att(imgN).locator('.chat-composer-pointnote-open').hover();
    await page.locator('.wf-point-hover [data-kind="tile"] img').waitFor();
    assert.ok((await page.locator('.wf-point-hover [data-kind="tile"] img').getAttribute('src')).startsWith('data:image/png'), 'unsent: the picture in memory');
    await page.mouse.move(900, 40);
    await page.locator('.chat-composer-point').click();
    await ta.click();
    await page.keyboard.press('End');
    await page.keyboard.type('fix these');
    await page.keyboard.press('Control+Enter');
    await page.waitForTimeout(500);
    const sent2 = posts.filter(p => /^\/__run\/run1\/(resume|user-message)$/.test(p.path)).pop();
    const text2 = JSON.parse(sent2.body).text;
    // One picture for the message: a tile for the image and one for the
    // preview element; prose, the cell and the code block have none.
    const ups = posts.filter(p => p.path === '/__attachment');
    assert.equal(ups.length, 1, 'one picture uploaded');
    const png = Buffer.from(JSON.parse(ups[0].body).data_uri.split(',')[1], 'base64');
    assert.equal(png.toString('ascii', 1, 4), 'PNG');
    const [pw, ph] = [png.readUInt32BE(16), png.readUInt32BE(20)];
    assert.ok(pw > 300 && ph > 100 && pw <= 1320, 'sheet size ' + pw + 'x' + ph);
    if (shots) fs.writeFileSync(path.join(shots, '4-picture-sheet.png'), png);
    const pictured = (await points()).filter(p => p.seq === 6 && p.part && /^(image|preview-el)$/.test(p.part.type)).map(p => '[' + p.n + ']');
    assert.ok(text2.includes('\nPicture of ' + pictured.join(' ') + ' as I see them (one tile per number, the target outlined in orange): attachments/' + (posts.indexOf(ups[0]) + 1) + '-points.png. It is my own image: Read it once.\n'), 'picture line:\n' + text2);
    assert.ok(!/Picture of[^\n]*\[5\]/.test(text2), 'the whole-message point has no tile');
    // After it, the sent [n] shows its own tile of the uploaded sheet, and a
    // block read back gives the point its picture.
    const sentImg = (await points()).find(p => p.n === imgN);
    assert.ok(sentImg.pictureTile && sentImg.pictureTile.W === pw && sentImg.pictureTile.H === ph, 'tile rect in sheet px ' + JSON.stringify(sentImg.pictureTile));
    await page.evaluate((t) => {
      const host = document.createElement('div');
      host.id = 'sent-host-2';
      document.querySelector('.chat-body').appendChild(host);
      ReactDOM.createRoot(host).render(html`<${ChatBlock} block=${{ kind: 'user_message', data: { text: t }, key: 'um-y', seq: 98 }} runId="run1" answers=${{}} onAnswered=${() => {}} processEnded=${true}/>`);
    }, text2);
    const sentNum2 = page.locator('#sent-host-2 .wf-point-num', { hasText: String(imgN) }).first();
    await sentNum2.hover();
    const tileSvg = page.locator('.wf-point-hover [data-kind="tile"] > svg');
    await tileSvg.waitFor();
    const t0 = sentImg.pictureTile;
    assert.equal(await tileSvg.locator('svg').getAttribute('viewBox'), [t0.x, t0.y, t0.w, t0.h].join(' '), 'the inner svg crops to the tile');
    assert.ok((await tileSvg.locator('image').getAttribute('href')).includes('/attachments/'), 'from the uploaded sheet');
    await shot('5-sent-tile-hover');
    await page.mouse.move(900, 40);
    const back = await page.evaluate(([t, n]) => __pointsInMessage(t).get(n).picture, [text2, imgN]);
    assert.ok(/^attachments\/\d+-points\.png$/.test(back), 'read back: ' + back);
    for (const line of [
      'your reply in this chat (msg 6), starting "Options below. Option Look 1 Pixel 2 Handheld const x = 1; That is all."\n',
      '    only this table cell: table 1, row 2, column "Look": "Handheld"\n',
      '    only this code block: the 1st in the message (js), starting "const x = 1;"\n',
      '    only this image: the 1st in the message, "hero" (/img/a.svg)\n',
      '    only this element of HTML preview 1: <p> "No information has been requested yet."\n    selector in the preview: body > fieldset:nth-child(1) > p:nth-child(2)\n',
    ]) assert.ok(text2.includes(line), 'block has: ' + line + '\n---\n' + text2);
    const parsed2 = await page.evaluate((t) => [...__pointsInMessage(t).values()].filter(p => p.seq === 6).map(p => [p.part ? p.part.label : null, p.part ? p.part.selector || null : null]), text2);
    assert.deepEqual(parsed2, [['table cell', null], ['code block', null], ['image', null], ['element of HTML preview 1', 'body > fieldset:nth-child(1) > p:nth-child(2)'], [null, null]]);
    await page.waitForTimeout(300);
    assert.equal(await frame.locator('p').evaluate(el => getComputedStyle(el).outlineStyle), 'none', 'sent: the preview drops its outline');

    // 12. A new chat's first send moves the thread from "draft" to the
    //     spawned run; the tool stays on with it, and the composer button
    //     says so.
    await page.evaluate(() => window.__harnessSetRun({ runId: null, isNew: true, title: 'New chat' }));
    await page.waitForTimeout(300);
    await page.locator('.chat-composer-point').click();
    const mode = () => page.evaluate(() => { const m = window.WovenPoints.mode(); return [m.armed, m.threadKey]; });
    assert.deepEqual(await mode(), [true, 'draft']);
    await page.evaluate(() => window.WovenPoints.add('draft', { kind: 'node', nodeId: 'n1', nodeTitle: 'About', nodeKind: 'prototype' }));
    await page.waitForTimeout(200);
    await ta.click();
    await page.keyboard.press('End');
    await page.keyboard.type('start here');
    await page.keyboard.press('Control+Enter');
    await page.locator('[data-chat-seq="4"]').waitFor();
    await page.waitForTimeout(300);
    assert.deepEqual(await mode(), [true, 'run2'], 'pointing follows the thread onto the spawned run');
    assert.equal(await page.locator('.chat-composer-point').getAttribute('data-active'), 'true', 'and the button still shows it on');
    assert.equal(await page.locator('.chat-body').getAttribute('data-point-mode'), 'true', 'the transcript is armed too');
    assert.deepEqual(await page.evaluate(() => window.WovenPoints.list('run2').map(p => [p.n, p.sent])), [[1, true]], 'the sent point moved over');
    await page.locator('.chat-composer-point').click();
    assert.deepEqual(await mode(), [false, null], 'one click turns it off');

    // 13. A page element (a same-origin page, as on a canvas node or in the
    //     Preview viewer) is pictured with a margin of its page, outlined.
    const pg = await page.evaluate(async () => {
      const f = document.createElement('iframe');
      f.style.cssText = 'position:fixed;left:640px;top:40px;width:400px;height:300px;border:0';
      f.srcdoc = '<body style="margin:0;background:#fafafa"><h1 style="margin:20px;font:24px sans-serif">Title</h1><button id="b" style="margin:20px;width:120px;height:40px;border:0;background:rgb(34,102,238);color:#fff">Go</button></body>';
      document.body.appendChild(f);
      await new Promise(r => { f.onload = r; });
      const btn = f.contentDocument.getElementById('b');
      const shot = await wfPointShotElement(btn);
      const ownCopy = (await wfPointH2c(f.contentDocument)) !== window.html2canvas && typeof f.contentWindow.html2canvas === 'undefined';
      const b = shot.box;
      const px = Array.from(shot.canvas.getContext('2d').getImageData(Math.round(b.x + b.w / 2), Math.round(b.y + b.h / 4), 1, 1).data.slice(0, 3));
      window.WovenPoints.arm({ threadKey: 'pg' });
      const made = wfPointCommit({ kind: 'element', el: btn, frame: f, page: 'source/demo/index.html' });
      window.WovenPoints.disarm();
      const pic = await wfPointPicture('pg', [made]);
      f.remove();
      return { cw: shot.canvas.width, ch: shot.canvas.height, box: [b.x, b.y, b.w, b.h].map(Math.round), px, pic, ownCopy };
    });
    assert.ok(pg.box[0] > 0 && pg.box[1] > 0 && pg.box[0] + pg.box[2] < pg.cw && pg.box[1] + pg.box[3] < pg.ch, 'the button sits inside its margin ' + JSON.stringify(pg));
    assert.ok(pg.px[2] > 200 && pg.px[0] < 80, 'the button is drawn where its outline goes ' + JSON.stringify(pg.px));
    assert.deepEqual(pg.pic && pg.pic.ns, [1], 'the commit path pictured the new point');
    assert.equal(pg.ownCopy, true, "drawn by the page's own copy of the library, with no global left behind");
    // A diagram in a reply is drawn from its own svg.
    const dg = await page.evaluate(async () => {
      const body = document.querySelector('.chat-body');
      const row = body.querySelector('[data-chat-seq="6"]');
      const d = document.createElement('div');
      d.className = 'md-mermaid';
      d.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80"><rect width="200" height="80" fill="rgb(200,30,30)"/><text x="20" y="40">A</text></svg>';
      row.appendChild(d);
      const part = chatPointPartAt(d.querySelector('rect'), row);
      const shot = await wfPointShotChat(body.getAttribute('data-point-thread'), { seq: 6, part });
      d.remove();
      const c = shot && shot.canvas;
      return { type: part && part.type, size: c ? [c.width, c.height] : null, px: c ? Array.from(c.getContext('2d').getImageData(Math.round(c.width * 0.8), Math.round(c.height / 2), 1, 1).data.slice(0, 3)) : null };
    });
    assert.equal(dg.type, 'diagram');
    assert.ok(dg.px && dg.px[0] > 150 && dg.px[1] < 80, 'the diagram is drawn ' + JSON.stringify(dg));

    // 14. On the canvas: a point opens its note box beside its badge. What
    //     is typed and pasted there belongs to the point, the next press
    //     points again and keeps the note, and the send carries each note
    //     and file with its number.
    await page.evaluate(() => { window.WovenPoints.setActive('run2'); window.__harnessCanvas(true); });
    await page.locator('#canvas-host .workflow-canvas-wrap').waitFor();
    await page.waitForTimeout(400);
    await page.locator('.chat-composer-point').click();
    const sticky = await page.locator('#canvas-host [data-wb-id="wb-s"]').boundingBox();
    await page.mouse.click(sticky.x + sticky.width / 2, sticky.y + sticky.height / 2);
    await box.waitFor();
    const run2 = () => page.evaluate(() => JSON.parse(JSON.stringify(window.WovenPoints.list('run2').filter(p => !p.sent))));
    let cp = await run2();
    assert.deepEqual(cp.map(p => [p.n, p.kind, p.wbId]), [[2, 'wb', 'wb-s']], 'the sticky is pointed');
    const near = async () => {
      const b = await page.locator('#canvas-host .wf-point-badge[data-point-id="' + (await run2()).pop().id + '"] .wf-point-num').boundingBox();
      const n = await box.boundingBox();
      return { dx: Math.round(n.x - (b.x + b.width)), dy: Math.round(n.y - b.y) };
    };
    const at1 = await near();
    assert.ok(at1.dx >= 0 && at1.dx <= 12 && Math.abs(at1.dy) <= 12, 'the box opens beside the badge ' + JSON.stringify(at1));
    assert.equal(await page.evaluate(() => document.activeElement.className), 'wf-point-note-input', 'ready to type');
    await page.keyboard.type('turn this into a card');
    // An image pasted into the note belongs to the point.
    await box.locator('textarea').evaluate((el) => {
      const png = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='), c => c.charCodeAt(0));
      const dt = new DataTransfer();
      dt.items.add(new File([png], 'ref.png', { type: 'image/png' }));
      el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
    });
    await box.locator('.chat-composer-attachment.is-image').waitFor();
    await shot('6-canvas-note-box');
    assert.equal(await page.locator('.chat-composer > .chat-composer-attachments .is-image, .chat-composer-attachments:not(.wf-point-note-atts) .is-image').count(), 0, 'not on the message itself');
    // The next press points at the node; the first note is kept.
    const nodeBox = await page.locator('#canvas-host [data-node-id="n-brief"]').boundingBox();
    await page.mouse.click(nodeBox.x + nodeBox.width / 2, nodeBox.y + nodeBox.height / 2);
    await page.waitForTimeout(300);
    cp = await run2();
    assert.deepEqual(cp.map(p => [p.n, p.kind, p.note || '']), [[2, 'wb', 'turn this into a card'], [3, 'node', '']], JSON.stringify(cp));
    assert.equal(cp[0].atts.images.length, 1, 'the image is on the point');
    assert.equal(await box.locator('.wf-point-num').textContent(), '3', 'the box moved to the new point');
    const at2 = await near();
    assert.ok(at2.dx >= 0 && at2.dx <= 12 && Math.abs(at2.dy) <= 12, 'beside the new badge ' + JSON.stringify(at2));
    assert.equal(await att(2).locator('.chat-composer-pointnote-text').textContent(), 'turn this into a card');
    assert.equal((await att(2).locator('.chat-composer-queue-meta').textContent()).trim(), '1', 'the attachment counts its file');
    // Panning moves the box with its badge.
    await page.keyboard.type('shorter');
    await page.mouse.move(nodeBox.x + 400, nodeBox.y + 300);
    await page.mouse.wheel(0, 60);
    await page.waitForTimeout(500);
    const at3 = await near();
    assert.ok(at3.dx >= 0 && at3.dx <= 12 && Math.abs(at3.dy) <= 12, 'the box follows a pan ' + JSON.stringify(at3));
    await shot('7-canvas-two-points');
    // The box's own Send sends the whole message.
    const before = posts.length;
    await box.locator('textarea').focus();
    await page.keyboard.press('Control+Enter');
    await page.waitForTimeout(900);
    const sent3 = posts.slice(before).filter(p => /^\/__run\/run2\/(resume|user-message)$/.test(p.path)).pop();
    assert.ok(sent3, 'sent from the box: ' + JSON.stringify(posts.slice(before).map(p => p.path)));
    const text3 = JSON.parse(sent3.body).text;
    const imgPath = cp[0].atts.images[0].path;
    for (const line of [
      '[2] whiteboard sticky wb-s: "Idea one"\n    my note: "turn this into a card"\n    attached to it: ' + imgPath + '\n',
      '    my note: "shorter"\n',
      'A note under a number is what I say about that one, and a file attached to it belongs to that note.\n</pointed-targets>',
      'User attached 1 image for vision:\n  \u2022 ' + imgPath + '\n',
    ]) assert.ok(text3.includes(line), 'message has: ' + line + '\n---\n' + text3);
    assert.equal(await box.count(), 0, 'the box closes with the send');
    assert.equal(await page.locator('#canvas-host .wf-point-badge').count(), 0, 'sent badges leave the canvas');
    assert.equal(await page.locator('.chat-composer-pointnote').count(), 0, 'and the message box');

    // 15. The box's side chat button asks about that one point in a side
    //     chat: the note is the question, the point leaves the draft.
    await page.mouse.click(sticky.x + sticky.width / 2, sticky.y + sticky.height / 2);
    await box.waitFor();
    assert.equal(await box.locator('.chat-composer-side').isDisabled(), true, 'nothing to ask yet');
    await page.keyboard.type('why is this grey?');
    const beforeSide = posts.length;
    await box.locator('.chat-composer-side').click();
    await page.waitForTimeout(900);
    // The side chat is created, then asked: the two requests together.
    const sidePosts = posts.slice(beforeSide).filter(p => p.path === '/__run/run2/side');
    assert.ok(sidePosts.length, 'asked in a side chat: ' + JSON.stringify(posts.slice(beforeSide).map(p => p.path)));
    const sideBody = sidePosts.map(p => p.body).join('\n');
    assert.ok(/whiteboard sticky wb-s/.test(sideBody) && /why is this grey\?/.test(sideBody) && !/my note/.test(sideBody), 'the point and the question, said once: ' + sideBody.slice(0, 600));
    assert.equal(await box.count(), 0, 'the box closes');
    assert.equal(await page.locator('.chat-composer-pointnote').count(), 0, 'the point left the draft');
    assert.equal(posts.slice(beforeSide).some(p => /\/(resume|user-message)$/.test(p.path)), false, 'nothing went to the thread');

    // 16. "=" with no chat open: the chat stays closed. A new thread is
    //     started quietly for the notes, a small toast says "Annotating",
    //     and the next press points. The note waits, the toast counts it,
    //     and a click on the toast opens the chat with the note attached.
    await page.evaluate(() => window.__harnessCanvas('own'));
    await page.locator('#canvas-host .workflow-canvas-wrap').waitFor();
    await page.waitForTimeout(400);
    assert.equal(await page.locator('.chat-composer-input').count(), 0, 'no chat yet');
    assert.equal(await page.locator('.wf-point-toast').count(), 0, 'no toast yet');
    await page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
    await page.keyboard.press('=');
    const toast = page.locator('.wf-point-toast');
    await toast.waitFor();
    await page.waitForTimeout(450);
    assert.equal(await toast.locator('.wf-point-toast-words').textContent(), 'Annotating');
    assert.equal(await toast.getAttribute('data-armed'), 'true');
    assert.equal(await page.locator('.workflow-left-chat.is-hidden').count(), 1, 'the chat column stays closed');
    assert.deepEqual(await page.evaluate(() => { const m = window.WovenPoints.mode(); return [m.armed, m.oneShot, m.threadKey]; }), [true, true, 'draft'], 'pointing once, in a new thread');
    await shot('8-annotating-toast');
    const sticky2 = await page.locator('#canvas-host [data-wb-id="wb-s"]').boundingBox();
    await page.mouse.click(sticky2.x + sticky2.width / 2, sticky2.y + sticky2.height / 2);
    await box.waitFor();
    assert.deepEqual(await page.evaluate(() => window.WovenPoints.list('draft').map(p => [p.kind, p.wbId])), [['wb', 'wb-s']], 'the point is in the new thread');
    // A note left without Enter (a press elsewhere) waits, and the toast
    // counts it.
    await page.keyboard.type('rounder');
    await page.mouse.click(sticky2.x + sticky2.width + 260, sticky2.y + sticky2.height + 200);
    await page.waitForTimeout(500);
    assert.equal(await box.count(), 0);
    assert.equal(await page.locator('.workflow-left-chat.is-hidden').count(), 1, 'still closed after the note');
    assert.equal(await toast.locator('.wf-point-toast-words').textContent(), '1 note', 'the toast counts the waiting note');
    assert.equal(await page.locator('#canvas-host .wf-point-badge').count(), 1, 'its badge stays on the canvas');
    await shot('9-note-waiting-toast');
    // "=" again points once more, then off: the toast follows.
    await page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
    await page.keyboard.press('=');
    await page.waitForTimeout(300);
    assert.equal(await toast.locator('.wf-point-toast-words').textContent(), 'Annotating');
    await page.keyboard.press('=');
    await page.waitForTimeout(300);
    assert.equal(await toast.locator('.wf-point-toast-words').textContent(), '1 note');
    // Enter on a written note, with the chat closed, sends the message: no
    // trip to the chat to press Send.
    await page.locator('#canvas-host .wf-point-badge').click();
    await box.waitFor();
    assert.equal(await box.locator('.chat-composer-send').getAttribute('title'), 'Send message  Enter');
    await page.keyboard.type(' corners');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => /my note: \\"rounder corners\\"/.test(window.__spawnArgs || ''), null, { timeout: 8000 })
      .catch(() => assert.fail('Enter started the thread with the note'));
    await page.waitForTimeout(500);
    assert.equal(await box.count(), 0, 'the box closes');
    assert.equal(await page.evaluate(() => window.WovenPoints.list(window.WovenPoints.active()).filter(p => !p.sent).length), 0, 'nothing is left waiting');
    assert.equal(await page.locator('.workflow-left-chat.is-hidden').count(), 1, 'the chat stays closed');
    assert.equal(await toast.locator('.wf-point-toast-words').textContent(), 'Sent', 'the toast says it went');
    await shot('10-direct-send');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - chat points');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
