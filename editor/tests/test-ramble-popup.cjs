/* Ramble as a popup from the chat composer, against an isolated fixture (a
   real ChatComposer and RambleHost, the voice module and every POST stubbed,
   no daemon). The wave icon left of Send opens a near full screen popup:
   the Ramble bar (no Done, a close button), the stage, and a prompt column
   on the right. Keys inside the popup reach Ramble's own handlers but never
   the page behind it. The prompt is rewritten from the talk and the board
   (a vision call with a picture of the board, the board as numbered lines),
   stops once edited, and Update brings it back. Esc closes it; the board,
   talk and prompt come back on the next open without a new call. Send to
   chat sends the prompt with a picture of the board through the composer,
   plus the diagrams' Mermaid source as a file chip when the board has any;
   Scratchpad and Add to canvas keep the board with the prompt as a text box
   beside it and start the next ramble clean. ⌥/Alt+R opens it while the
   composer is on screen and minimises it from inside: hidden, with the board
   and the talk carrying on, the keys back with the page and the wave icon lit
   until the icon or ⌥/Alt+R (from anywhere) brings it back. The board picture
   draws diagrams from their rendered svg. Set SHOTS=<dir> to save screenshots
   (light and dark) and the board picture. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const posts = [];
let llmCalls = 0;
const LIVE_STUB = `export const RambleLive = { connect: async (o) => {
  window.__rl = o;
  window.__rlConnects = (window.__rlConnects || 0) + 1;
  return { close() { window.__rlClosed = (window.__rlClosed || 0) + 1; }, setMuted(m) { window.__rlMuted = m; },
    micLevel() { return 0; }, outLevel() { return 0; }, updateInstructions() {} };
} };`;
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      posts.push({ path: u.pathname, body });
      res.setHeader('content-type', 'application/json');
      if (u.pathname === '/__llm_run') {
        llmCalls++;
        const b = JSON.parse(body);
        const text = b.prompt.includes('CURRENT MESSAGE:\nMy own words')
          ? 'My own words, now with the payment step.'
          : 'Build a three-step sign-up flow.\n- Steps as in the sign-up note: email, then plan, then payment.';
        return setTimeout(() => res.end(JSON.stringify({ ok: true, text })), 150);
      }
      if (u.pathname === '/__attachment') { const n = JSON.parse(body).name; return res.end(JSON.stringify({ path: 'attachments/' + n, mime: n.endsWith('.md') ? 'text/markdown' : 'image/jpeg', size: 1234 })); }
      if (u.pathname === '/__scratch') return res.end(JSON.stringify({ pad: { id: 's1', name: JSON.parse(body).name } }));
      res.end('{"ok":true}');
    });
    return;
  }
  if (u.pathname === '/ramble-live.js') { res.setHeader('content-type', 'text/javascript'); return res.end(LIVE_STUB); }
  if (u.pathname === '/__workflow') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ nodes: [], wb: [] })); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function RamblePopupHarness() {
  return html\`<div style=\${{ width: '460px', height: '700px', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end' }}>
    <\${ChatComposer} runId="run1" isNew=\${false} disabled=\${false} locked=\${false} runStatus="done"/>
  </div>
  <\${RambleHost}/>\`;
}`;
const wait = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture&rambledebug=1');
    await page.evaluate(() => { localStorage.clear(); localStorage.setItem('th.ramble.start', 'voice'); });
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js', 'https://unpkg.com/mermaid@11/dist/mermaid.min.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['tools/_shared/interaction.js', 'edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    // The boot line carries other top-level hosts too; swap the whole line.
    const boot = (app.match(/^createRoot\(document\.getElementById\("root"\)\)\.render\(.*\);$/m) || [''])[0];
    assert.ok(boot && boot.includes('<${Root}/>'), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${RamblePopupHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    // Stands in for the editor's and the canvas's window shortcuts.
    await page.evaluate(() => { window.__behind = []; window.addEventListener('keydown', (e) => window.__behind.push(e.key)); });
    const shot = async name => { if (shots) { await page.waitForTimeout(250); await page.screenshot({ path: path.join(shots, name + '.png') }); } };
    const btn = page.locator('.chat-composer-ramble');
    const pop = page.locator('.ramble-scrim .ramble-view');
    const ta = page.locator('.ramble-prompt-text');
    const state = page.locator('.ramble-prompt-state');
    const action = (name) => page.locator('.ramble-prompt-actions button', { hasText: name });
    const llmPosts = () => posts.filter(p => p.path === '/__llm_run').map(p => JSON.parse(p.body));
    const tool = (name, args) => page.evaluate(([n, a]) => window.__ramble.tool(n, a), [name, args]);
    const say = (type, text) => page.evaluate(([t, x]) => window.__rl.onEvent({ type: t, text: x, final: true }), [type, text]);

    // 1. The wave icon sits left of Send, in the box; the gutter clears both.
    await btn.waitFor();
    const look = await btn.evaluate(el => {
      const send = el.parentElement.querySelector('.chat-composer-send').getBoundingClientRect(), r = el.getBoundingClientRect();
      return { title: el.title, label: el.getAttribute('aria-label'), text: el.textContent.trim(), leftOfSend: r.right <= send.left + 1,
               sameRow: Math.abs((r.top + r.bottom) / 2 - (send.top + send.bottom) / 2) < 3,
               pad: getComputedStyle(document.querySelector('.chat-composer-input')).paddingRight };
    });
    assert.deepEqual(look, { title: 'Ramble  ⌥/Alt+R', label: 'Ramble', text: '', leftOfSend: true, sameRow: true, pad: '72px' });
    if (shots) { await page.locator('.chat-composer-input').fill('A long message that runs right up to the icons so the gutter shows'); await page.locator('.chat-composer').screenshot({ path: path.join(shots, 'composer.png') }); await page.locator('.chat-composer-input').fill(''); await page.evaluate(() => { window.__behind = []; }); }

    // 2. It opens the popup: the Ramble bar without Done, a close button, the
    //    stage and the prompt column; the talk starts, muted; focus is inside.
    await btn.click();
    await pop.waitFor();
    await page.waitForFunction(() => window.__rlConnects === 1);
    assert.equal(await page.evaluate(() => window.__rlMuted), true, 'live talk starts muted');
    const lay = await pop.evaluate(el => {
      const r = el.getBoundingClientRect(), col = el.querySelector('.ramble-prompt').getBoundingClientRect(), stage = el.querySelector('.ramble-body').getBoundingClientRect();
      return { inset: [Math.round(r.left), Math.round(r.top), Math.round(innerWidth - r.right), Math.round(innerHeight - r.bottom)],
               colW: Math.round(col.width), colRight: Math.round(r.right - col.right), stageLeftOfCol: stage.right <= col.left + 1,
               focusInside: el.contains(document.activeElement), done: !!el.querySelector('.ramble-done-btn'),
               close: !!el.querySelector('.ramble-close-btn'), z: getComputedStyle(el.parentElement).zIndex };
    });
    assert.deepEqual(lay, { inset: [20, 20, 20, 20], colW: 360, colRight: 1, stageLeftOfCol: true, focusInside: true, done: false, close: true, z: '9650' });
    assert.match(await ta.getAttribute('placeholder'), /^Talk it through or draw/);
    assert.equal(await action('Send to chat').isDisabled(), true, 'nothing to send yet');
    assert.equal(await action('Add to canvas').isDisabled(), true, 'nothing to keep yet');

    // 3. Keys reach Ramble (its drawing key) but not the page behind it.
    await page.keyboard.down('c');
    await page.locator('.ramble-palette-opt[data-tool="rect"][data-held="true"]').waitFor({ state: 'attached' });
    await page.keyboard.up('c');
    await page.keyboard.press('d');
    assert.deepEqual(await page.evaluate(() => window.__behind), [], 'no key reached the page behind');

    // 4. Talk and board -> the prompt, from a picture of the board and its lines.
    await tool('add_note', { text: 'Sign-up: email, then plan, then payment' });
    await say('user', "Let's build a sign-up flow with three steps.");
    await say('assistant', 'I put the three steps on a note.');
    await page.waitForFunction(() => document.querySelector('.ramble-prompt-text').value.startsWith('Build a three-step'), null, { timeout: 8000 });
    const first = llmPosts()[0];
    assert.equal(llmPosts().length, 1, 'one call for the burst of changes');
    assert.equal(first.skill, 'describe');
    assert.match(first.input_data_uri, /^data:image\/jpeg;base64,/);
    assert.match(first.prompt, /TALK \(oldest first\):\nPerson: Let's build a sign-up flow with three steps\.\nPartner: I put the three steps on a note\./);
    assert.match(first.prompt, /BOARD:\n#1 sticky note "Sign-up: email, then plan, then payment"/);
    assert.ok(!first.prompt.includes('\n\nCURRENT MESSAGE:\n'), 'nothing to update the first time');
    assert.equal(await state.textContent(), 'Live');
    assert.equal(await action('Send to chat').isDisabled(), false);
    await shot('ramble-popup-light');

    // 5. Editing stops the rewrites; Update rewrites from the edited text.
    await ta.fill('My own words');
    assert.equal(await state.textContent(), 'Edited');
    await tool('add_note', { text: 'Payment: card only' });
    await wait(3200);
    assert.equal(llmPosts().length, 1, 'no rewrite over an edit');
    await page.locator('.ramble-prompt-head button[aria-label="Update from the board"]').click();
    await page.waitForFunction(() => document.querySelector('.ramble-prompt-text').value === 'My own words, now with the payment step.');
    assert.match(llmPosts()[1].prompt, /CURRENT MESSAGE:\nMy own words$/);
    assert.match(llmPosts()[1].prompt, /#2 sticky note "Payment: card only"/);
    assert.equal(await state.textContent(), 'Live');

    // 6. Esc closes it and ends the talk; it all comes back without a call.
    await pop.click({ position: { x: 300, y: 300 } });
    await page.keyboard.press('Escape');
    await pop.waitFor({ state: 'detached' });
    assert.equal(await page.evaluate(() => window.__rlClosed), 1, 'talk ended');
    const draft = await page.evaluate(() => JSON.parse(localStorage.getItem('th.ramble.draft.fixture')));
    assert.equal(draft.items.length, 2);
    assert.equal(draft.talk.length, 2);
    assert.equal(draft.prompt, 'My own words, now with the payment step.');
    await btn.click();
    await pop.waitFor();
    assert.equal(await ta.inputValue(), 'My own words, now with the payment step.');
    await wait(3200);
    assert.equal(llmPosts().length, 2, 'an unchanged board is not rewritten on open');

    // 7. Send to chat: the prompt plus a picture of the board, sent by the composer.
    if (shots) {
      await page.emulateMedia({ colorScheme: 'dark' });
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await shot('ramble-popup-dark');
      await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
      await page.emulateMedia({ colorScheme: 'light' });
    }
    await action('Send to chat').click();
    await pop.waitFor({ state: 'detached' });
    await page.waitForFunction(() => document.querySelector('.chat-composer-input').value === '');
    const att = posts.find(p => p.path === '/__attachment');
    assert.match(JSON.parse(att.body).data_uri, /^data:image\/jpeg;base64,/);
    const sent = posts.find(p => /^\/__run\/run1\/(user-message|resume)$/.test(p.path));
    assert.ok(sent, 'the composer sent it');
    assert.ok(sent.body.includes('My own words, now with the payment step.'), 'prompt sent');
    assert.ok(sent.body.includes('attachments/ramble-board.jpg'), 'board picture attached');
    assert.ok(!posts.some(p => p.path === '/__attachment' && JSON.parse(p.body).name === 'ramble-diagrams.md'), 'no diagram file without diagrams');

    // 8. The board stays after a send. Scratchpad keeps it, with the prompt.
    await btn.click();
    await pop.waitFor();
    assert.equal(await page.evaluate(() => window.__ramble.items.length), 2, 'board kept after sending');
    await action('Scratchpad').click();
    await pop.waitFor({ state: 'detached' });
    const pad = JSON.parse(posts.find(p => p.path === '/__scratch/s1').body);
    assert.deepEqual(pad.wb.map(w => w.type), ['sticky', 'sticky', 'textbox']);
    assert.equal(pad.wb[2].text, 'My own words, now with the payment step.');
    assert.ok(pad.wb[2].x > pad.wb[0].x + pad.wb[0].w, 'the prompt sits right of the board');
    assert.match(JSON.parse(posts.find(p => p.path === '/__scratch').body).name, /^Ramble /);

    // 9. The next ramble starts clean; Add to canvas makes a section.
    await btn.click();
    await pop.waitFor();
    assert.equal(await ta.inputValue(), '');
    assert.equal(await page.evaluate(() => window.__ramble.items.length), 0);
    await tool('add_note', { text: 'Home: a hero and three cards' });
    await ta.fill('A home page with a hero and three cards.');
    await action('Add to canvas').click();
    await pop.waitFor({ state: 'detached' });
    const nodes = JSON.parse(posts.find(p => p.path === '/__workflow/nodes/add').body).addNodes;
    const wb = JSON.parse(posts.find(p => p.path === '/__workflow/wb').body).add;
    assert.equal(nodes[0].kind, 'section');
    assert.match(nodes[0].title, /^Ramble /);
    assert.deepEqual(wb.map(w => [w.type, w.sec && w.sec.sectionId === nodes[0].id]), [['sticky', true], ['textbox', true]]);
    assert.equal(wb[1].text, 'A home page with a hero and three cards.');
    assert.ok(wb.every(w => w.x + (w.w || 0) <= nodes[0].x + nodes[0].w && w.y + (w.h || 0) <= nodes[0].y + nodes[0].h), 'inside the section');
    assert.equal(new URL(page.url()).searchParams.get('view'), 'workflow', 'lands on the canvas');

    // 10. ⌥/Alt+R opens it from the message box (typing nothing there) and
    //     minimises it from inside.
    const scrim = page.locator('.ramble-scrim');
    const input = page.locator('.chat-composer-input');
    const connects = await page.evaluate(() => window.__rlConnects);
    const closed = await page.evaluate(() => window.__rlClosed);
    await input.click();
    await page.keyboard.press('Alt+KeyR');
    await pop.waitFor();
    assert.equal(await input.inputValue(), '', 'the shortcut typed nothing');
    await page.waitForFunction((n) => window.__rlConnects === n + 1, connects);
    await ta.click();
    await page.keyboard.press('Alt+KeyR');
    await pop.waitFor({ state: 'hidden' });
    assert.equal(await ta.inputValue(), '', 'the shortcut typed nothing in the prompt');

    // 11. Minimised: hidden but kept, the talk still on, the wave icon lit;
    //     keys go to the page and none of Ramble's fire.
    const parked = () => btn.evaluate(el => ({ parked: el.dataset.parked, talk: el.dataset.talk, title: el.title, label: el.getAttribute('aria-label') }));
    // The icon follows in an effect, a frame after the popup changes.
    const waitParked = (v) => page.waitForFunction((v) => document.querySelector('.chat-composer-ramble').dataset.parked === v, v);
    assert.equal(await scrim.evaluate(el => getComputedStyle(el).visibility), 'hidden');
    assert.equal(await page.evaluate(() => window.__rlClosed), closed, 'the talk carries on');
    await waitParked('true');
    assert.deepEqual(await parked(), { parked: 'true', talk: 'muted', title: 'Ramble - minimised, muted  ⌥/Alt+R', label: 'Show Ramble' });
    const gestures = await page.locator('.ramble-draw-switch').getAttribute('aria-checked');
    await page.evaluate(() => { window.__behind = []; });
    await page.mouse.click(900, 400);
    await page.keyboard.press('d');
    await page.keyboard.press('Space');
    await page.keyboard.down('z');
    await page.keyboard.up('z');
    assert.deepEqual(await page.evaluate(() => window.__behind), ['d', ' ', 'z'], 'keys reach the page behind');
    assert.equal(await page.locator('.ramble-draw-switch').getAttribute('aria-checked'), gestures, 'D left the gestures alone');
    assert.equal(await page.evaluate(() => window.__rlMuted), true, 'Space left the mic alone');
    assert.equal(await page.locator('.ramble-palette-opt[data-held="true"]').count(), 0, 'Z drew nothing');
    // The partner keeps building the hidden board.
    await tool('add_note', { text: 'Added while minimised' });
    // ⌥/Alt+R off the composer brings it back, focus inside.
    await page.keyboard.press('Alt+KeyR');
    await pop.waitFor();
    assert.equal(await pop.evaluate(el => el.contains(document.activeElement)), true, 'focus back inside');
    await waitParked('false');
    assert.equal(await page.evaluate(() => window.__ramble.items.length), 1, 'the note made while minimised is on the board');
    // Mic on, then the bar's minimise button; the icon shows the live mic and brings it back.
    await page.keyboard.press('Space');
    await page.waitForFunction(() => window.__rlMuted === false);
    await page.locator('.ramble-bar button[aria-label="Minimise"]').click();
    await pop.waitFor({ state: 'hidden' });
    await waitParked('true');
    assert.deepEqual(await parked(), { parked: 'true', talk: 'live', title: 'Ramble - minimised, mic on  ⌥/Alt+R', label: 'Show Ramble' });
    if (shots) await page.locator('.chat-composer').screenshot({ path: path.join(shots, 'composer-minimised.png') });
    await btn.click();
    await pop.waitFor();
    await waitParked('false');
    await page.keyboard.press('Escape');
    await pop.waitFor({ state: 'detached' });
    await page.waitForFunction(() => document.querySelector('.chat-composer-ramble').dataset.talk === 'off');

    // 12. The board picture draws a diagram from its rendered svg, and a long
    //     note's box fits its text.
    await btn.click();
    await pop.waitFor();
    await tool('add_diagram', { mermaid: 'flowchart LR\n  A[Recommended] -->|Consolidate| B{More info needed?}\n  B -->|No| C[Offered]\n  B -->|Yes| D[Pending info]' });
    await page.locator('.ramble-mermaid-stage svg').waitFor();
    const long = 'Screens needed: a review page for the officer with a decision (offer, award, return, decline), the history and the comments, and a status page for the applicant.';
    await tool('add_note', { text: long, style: 'box' });
    const fit = await page.evaluate((t) => {
      const it = window.__ramble.items.find(x => x.kind === 'wb' && x.wb.text === t);
      const body = document.querySelector('[data-wb-id="' + it.wb.id + '"] .workflow-wb-textbody');
      return { box: it.wb.h, text: body.scrollHeight };
    }, long);
    assert.ok(fit.text <= fit.box - 18, 'the box fits its text (' + fit.text + ' in ' + fit.box + ')');
    const pics = await page.evaluate(async () => (await rambleDiagramPictures(window.__ramble.items)).size);
    assert.equal(pics, 1, 'the diagram has a picture');
    await ta.fill('Build the review flow.');
    const nAtt = posts.filter(p => p.path === '/__attachment').length;
    await action('Send to chat').click();
    await pop.waitFor({ state: 'detached' });
    const pic = JSON.parse(posts.filter(p => p.path === '/__attachment')[nAtt].body).data_uri;
    assert.match(pic, /^data:image\/jpeg;base64,/);
    // The diagram's source rides along as a Markdown file the agent reads.
    const mdPost = posts.filter(p => p.path === '/__attachment').slice(nAtt).find(p => JSON.parse(p.body).name === 'ramble-diagrams.md');
    assert.ok(mdPost, 'diagram source uploaded');
    const md = Buffer.from(JSON.parse(mdPost.body).data_uri.replace(/^data:text\/markdown;base64,/, ''), 'base64').toString('utf8');
    assert.match(md, /```mermaid\nflowchart LR\n  A\[Recommended\] -->\|Consolidate\| B\{More info needed\?\}/);
    const sent2 = posts.filter(p => /^\/__run\/run1\/(user-message|resume)$/.test(p.path)).pop();
    assert.ok(sent2.body.includes('Build the review flow.'), 'prompt sent');
    assert.ok(sent2.body.includes('ramble-diagrams.md \u2192 attachments/ramble-diagrams.md (Mermaid source of the diagrams in the board picture)'), 'diagram source named with its path');
    if (shots) fs.writeFileSync(path.join(shots, 'board-picture.jpg'), Buffer.from(pic.split(',')[1], 'base64'));

    assert.deepEqual(errors, []);
    console.log('ok - ramble popup');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
