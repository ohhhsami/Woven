/* Ramble as a popup from the chat composer, against an isolated fixture (a
   real ChatComposer and RambleHost, the voice module and every POST stubbed,
   no daemon). The wave icon left of Send opens a near full screen popup:
   the Ramble bar (no Done, a close button), the stage, and a prompt column
   on the right. Keys inside the popup reach Ramble's own handlers but never
   the page behind it. The prompt is rewritten from the talk and the board
   (a vision call with a picture of the board, the board as numbered lines),
   stops once edited, and Update brings it back. Esc closes it; the board,
   talk and prompt come back on the next open without a new call. Send to
   chat sends the prompt with a picture of the board through the composer;
   Scratchpad and Add to canvas keep the board with the prompt as a text box
   beside it and start the next ramble clean. ⌥/Alt+R opens it while the
   composer is on screen and closes it from inside. Set SHOTS=<dir> to save
   screenshots (light and dark). */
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
      if (u.pathname === '/__attachment') return res.end(JSON.stringify({ path: 'attachments/ramble-board.jpg', mime: 'image/jpeg', size: 1234 }));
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
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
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
    //     closes it from inside; off the box it opens too.
    const input = page.locator('.chat-composer-input');
    await input.click();
    await page.keyboard.press('Alt+KeyR');
    await pop.waitFor();
    assert.equal(await input.inputValue(), '', 'the shortcut typed nothing');
    await ta.click();
    await page.keyboard.press('Alt+KeyR');
    await pop.waitFor({ state: 'detached' });
    assert.equal(await ta.count(), 0);
    await page.mouse.click(900, 400);
    await page.keyboard.press('Alt+KeyR');
    await pop.waitFor();
    await page.keyboard.press('Escape');
    await pop.waitFor({ state: 'detached' });

    assert.deepEqual(errors, []);
    console.log('ok - ramble popup');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
