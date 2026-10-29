/* Side chats, against an isolated fixture (a full ChatDrawer, history and
   side chats served by a stub, every POST captured, no daemon). `/side
   <question>` (the "/" menu lists it under Commands; `/btw` still works)
   opens a side chat: a row under the header appears with "Thread" and the
   side chat, named after the question, and the view switches to it. Sends
   in a side chat go to /__run/<id>/side with its id (never /user-message,
   /resume or /enqueue), "Thread" switches back, "+" starts another, and the
   open side chat renames and deletes from its own tab. A failed reply shows
   in the side chat, and a side chat takes the whole message (a picture is
   shown to the model and as a thumbnail). On the thread, the bare icon left of Send (and
   ⌥/Alt+Enter) opens a side chat with what is typed, or a blank one; inside
   a side chat it is not there. A working agent's Stop sits small on the row
   above the box, over Send. Set SHOTS=<dir> to save screenshots (light and
   dark). */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const HISTORY = [
  { seq: 0, type: 'user_message', data: { text: 'Add a pricing table to the landing page.' } },
  { seq: 1, type: 'agent', data: { type: 'text_delta', delta: 'Added a three-tier pricing table under the hero.' } },
];
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');
const posts = [];
const gets = [];
let chats = [];
let nextId = 1;
const answerFor = (q) => q.includes('fail')
  ? { role: 'agent', text: "Gemini's flash model is over its quota or rate limit (429). Wait for it to reset, or pick another Gemini model.", error: true, model: 'flash' }
  : { role: 'agent', text: q.includes('where') ? 'It sits **under the hero**.' : 'It added a **three-tier pricing table**.', model: 'claude-haiku-4-5' };
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      posts.push({ path: u.pathname, search: u.search, body });
      res.setHeader('content-type', 'application/json');
      if (u.pathname === '/__native_file_picker') {
        return res.end(JSON.stringify({ ok: true, files: [
          { path: '/Users/me/Desktop/shot.png', name: 'shot.png', size: 68, rel: null,
            attachment: { path: 'attachments/1-shot.png', mime: 'image/png', size: 68 } }] }));
      }
      if (u.pathname === '/__run/run1/side') {
        const b = JSON.parse(body);
        if (b.op === 'create' && b.question.includes('legacy')) {
          res.statusCode = 400;   // a daemon from before the create op
          return res.end(JSON.stringify({ error: 'unknown op: create' }));
        }
        if (b.op === 'create') {
          const chat = { id: 'c' + nextId++, name: b.question.slice(0, 40), messages: [] };
          chats.push(chat);
          return res.end(JSON.stringify({ chat }));
        }
        if (b.op === 'ask') {
          let chat = b.chatId ? chats.find(c => c.id === b.chatId) : null;
          if (!chat) { chat = { id: 'c' + nextId++, name: b.question.slice(0, 40), messages: [] }; chats.push(chat); }
          chat.messages.push({ role: 'user', text: b.send || b.question });
          // Slow enough that the waiting state is on screen for a moment
          // (a "slow" question long enough to leave it mid-answer).
          return setTimeout(() => { chat.messages.push(answerFor(b.question)); res.end(JSON.stringify({ chat })); },
            b.question.includes('slow') ? 1500 : 400);
        }
        if (b.op === 'rename') { const c = chats.find(x => x.id === b.chatId); c.name = b.name; return res.end(JSON.stringify({ chat: c })); }
        if (b.op === 'delete') { chats = chats.filter(x => x.id !== b.chatId); return res.end('{"ok":true}'); }
      }
      res.end('{"ok":true}');
    });
    return;
  }
  if (u.pathname.startsWith('/attachments/')) { res.setHeader('content-type', 'image/png'); return res.end(PNG); }
  if (u.pathname === '/__run/run1/side') { gets.push(u.pathname); res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ chats })); }
  if (u.pathname === '/__chat') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ events: HISTORY })); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatSideHarness() {
  const [run] = useState(() => ({ runId: 'run1', title: 'Fixture chat', historical: true }));
  const target = html\`<div className="chat-target chat-target-locked"><span className="chat-target-label">Editing</span><span className="chat-target-chip" data-kind="prototype"><span className="chat-target-chip-tag">prototype</span><span className="chat-target-chip-name">prototype</span></span></div>\`;
  return html\`<div style=\${{ display: 'flex', gap: '30px', alignItems: 'flex-start' }}>
    <div style=\${{ width: '460px', height: '900px', display: 'flex', flexDirection: 'column' }}>
      <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true}
        onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${async () => run}/>
    </div>
    <div className="probe" style=\${{ width: '460px', marginTop: '200px' }}>
      <\${ChatComposer} runId="run2" isNew=\${false} disabled=\${true} locked=\${false} runStatus="streaming"
        onStop=\${() => { window.__stopped = (window.__stopped || 0) + 1; }}
        onSide=\${(q, o) => { window.__probeSide = [q, o]; return true; }} side=\${false}
        targetBar=\${target}/>
    </div>
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1000, height: 950 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatSideHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('[data-chat-seq="1"]').waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(200); await page.screenshot({ path: path.join(shots, name + '.png'), clip: { x: 0, y: 0, width: 470, height: 900 } }); } };
    const ta = page.locator('.chat-drawer .chat-composer-input');
    const sideBtn = page.locator('.chat-drawer .chat-composer-side');
    const row = page.locator('.chat-side-tabs');
    const tab = (name) => row.locator('.chat-active-tab', { hasText: name });
    const sidePosts = () => posts.filter(p => p.path === '/__run/run1/side').map(p => JSON.parse(p.body));
    const asks = () => sidePosts().filter(b => b.op === 'ask');
    const toAgent = () => posts.filter(p => /^\/__run\/run1\/(user-message|resume|enqueue)$/.test(p.path) || p.path === '/__run');
    const send = async (text) => { await ta.click(); await page.keyboard.type(text); await page.keyboard.press('Escape'); await page.keyboard.press('Control+Enter'); };

    // 0. The drawer asked for this thread's side chats; none yet, so no row.
    assert.ok(gets.length >= 1, 'side chats listed on open');
    assert.equal(await row.count(), 0, 'no row without side chats');

    // 1. The "/" menu offers /side under Commands.
    await ta.click();
    await page.keyboard.type('/side');
    const item = page.locator('.chat-slash-item', { hasText: 'side' }).first();
    await item.waitFor();
    await item.click();
    assert.match(await ta.inputValue(), /^\/side $/, 'picking it inserts "/side "');

    // 2. A bare /side asks for the question.
    await page.keyboard.press('Control+Enter');
    await page.locator('.chat-drawer .chat-composer-error').waitFor();
    assert.match(await page.locator('.chat-drawer .chat-composer-error').textContent(), /question after \/side/);
    assert.equal(sidePosts().length, 0);

    // 3. A question opens a side chat named after it, and the view switches.
    await page.keyboard.type('what did it just add?');
    await page.keyboard.press('Control+Enter');
    await row.waitFor();
    await page.locator('.chat-side-wait').waitFor();
    // named at once (created before it is asked), with a spinner while it answers
    await tab('what did it just add?').locator('.chat-side-spin').waitFor({ timeout: 3000 });
    await shot('side-waiting');
    await tab('what did it just add?').waitFor();
    await page.locator('.chat-body strong', { hasText: 'three-tier pricing table' }).waitFor();
    // created (and named) first, then asked
    assert.deepEqual(sidePosts().slice(0, 2), [{ op: 'create', question: 'what did it just add?' },
                                               { op: 'ask', chatId: 'c1', question: 'what did it just add?',
                                                 send: 'what did it just add?', images: [] }]);
    assert.equal(await tab('what did it just add?').getAttribute('data-active'), 'true');
    assert.equal(await ta.inputValue(), '', 'composer cleared');
    assert.match(await ta.getAttribute('placeholder'), /^Ask in this side chat/);
    assert.match(await page.locator('.chat-side-intro').textContent(), /answered by claude-haiku-4-5\. The agent does not see it/);
    assert.equal(await page.locator('[data-chat-seq="1"]').count(), 0, 'the thread is not shown in a side chat');
    assert.deepEqual(toAgent(), [], 'nothing reached the agent');

    // 4. A follow-up stays in the same side chat.
    await send('where is it?');
    await page.locator('.chat-body strong', { hasText: 'under the hero' }).waitFor();
    assert.deepEqual(asks()[1], { op: 'ask', chatId: 'c1', question: 'where is it?', send: 'where is it?', images: [] });
    assert.equal(await page.locator('.chat-body .chat-bubble-user').count(), 2, 'both questions in the side chat');
    assert.equal(await tab('').count(), 2, 'Thread + one side chat');
    await shot('side-chat');
    if (shots) {
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await shot('side-chat-dark');
      await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
    }

    // 5. "Thread" switches back; a send there still goes to the agent.
    await tab('Thread').click();
    await page.locator('[data-chat-seq="1"]').waitFor();
    assert.equal(await page.locator('.chat-side-intro').count(), 0);
    await send('thanks');
    await page.waitForTimeout(500);
    assert.equal(toAgent().length, 1, 'a thread send reaches the agent');
    assert.equal(asks().length, 2, 'and not the side chat');
    await shot('thread-with-row');

    // 6. `/btw` from the thread opens a SECOND side chat; "+" starts a blank one.
    await send('/btw is anything waiting on me?');
    await tab('is anything waiting on me?').waitFor();
    assert.equal(asks()[2].chatId, 'c2', 'a new side chat');
    await row.locator('.chat-side-act[aria-label="New side chat"]').click();
    assert.equal(await tab('New side chat').getAttribute('data-active'), 'true');
    assert.equal(await page.locator('.chat-body .chat-bubble-user').count(), 0, 'blank');

    // 7. A failed reply shows inside its side chat.
    await send('please fail');
    await page.locator('.chat-side-err').waitFor();
    assert.match(await page.locator('.chat-side-err').textContent(), /over its quota/);

    // 8. Rename and delete from the open side chat's own tab.
    await tab('what did it just add?').click();
    await row.locator('.chat-side-act[aria-label="Rename side chat"]').click();
    await page.locator('.modal-input').fill('Pricing questions');
    await page.locator('.modal-foot .tbtn-primary').click();
    await tab('Pricing questions').waitFor();
    assert.deepEqual(sidePosts().find(b => b.op === 'rename'), { op: 'rename', chatId: 'c1', name: 'Pricing questions' });
    await row.locator('.chat-side-act[aria-label="Delete side chat"]').click();
    await page.locator('.modal-foot .tbtn-danger').click();
    await page.waitForTimeout(300);
    assert.equal(await tab('Pricing questions').count(), 0, 'deleted');
    assert.equal(await tab('Thread').getAttribute('data-active'), 'true', 'back on the thread');
    const r = await page.evaluate(() => {
      const el = document.querySelector('.chat-side-tabs');
      return { overflowY: el.scrollHeight > el.clientHeight + 1, height: el.getBoundingClientRect().height };
    });
    assert.equal(r.overflowY, false, 'one row');
    assert.ok(r.height < 34, 'compact row: ' + r.height);

    // 9. On the thread, the bare icon left of Send and ⌥/Alt+Enter open side chats.
    assert.equal(await sideBtn.count(), 1, 'side chat button on the thread');
    assert.equal(await sideBtn.getAttribute('title'), 'New side chat  ⌥/Alt+Enter');
    const btnLook = await sideBtn.evaluate(el => {
      const cs = getComputedStyle(el), send = el.parentElement.querySelector('.chat-composer-send').getBoundingClientRect(), r = el.getBoundingClientRect();
      return { border: cs.borderTopStyle, bg: cs.backgroundColor, leftOfSend: r.right <= send.left + 1, sameRow: Math.abs((r.top + r.bottom) / 2 - (send.top + send.bottom) / 2) < 3,
               pad: getComputedStyle(document.querySelector('.chat-drawer .chat-composer-input')).paddingRight };
    });
    assert.deepEqual(btnLook, { border: 'none', bg: 'rgba(0, 0, 0, 0)', leftOfSend: true, sameRow: true, pad: '102px' });   // clears Ramble too
    const before = asks().length;
    const createsBefore = sidePosts().filter(b => b.op !== 'ask').length;
    await ta.click();
    await page.keyboard.type('is it responsive?');
    await page.keyboard.press('Alt+Enter');
    await tab('is it responsive?').waitFor();
    assert.deepEqual(asks()[before], { op: 'ask', chatId: 'c4', question: 'is it responsive?', send: 'is it responsive?', images: [] });
    assert.equal(await ta.inputValue(), '', 'cleared');
    assert.equal(await sideBtn.count(), 0, 'not inside a side chat');
    await page.locator('.chat-body strong').first().waitFor();
    await ta.click();
    await page.keyboard.type('x');
    await page.keyboard.press('Alt+Enter');
    await page.waitForTimeout(300);
    assert.equal(asks().length, before + 1, 'Alt+Enter does nothing inside a side chat');
    await ta.fill('');
    await tab('Thread').click();
    await sideBtn.click();
    assert.equal(await tab('New side chat').getAttribute('data-active'), 'true', 'an empty box opens a blank side chat');
    assert.equal(sidePosts().filter(b => b.op !== 'ask').length, createsBefore + 1, 'one more create, the Alt+Enter one');
    assert.equal(asks().length, before + 1, 'without asking anything');
    await tab('Thread').click();

    // 9b. Leave a new side chat for the thread while it is still answering:
    // it keeps its named tab with a spinner, and the answer lands in it.
    await tab('Thread').click();
    await ta.click();
    await page.keyboard.type('/side a slow question');
    await page.keyboard.press('Escape');
    await page.keyboard.press('Control+Enter');
    await tab('a slow question').waitFor();
    await tab('Thread').click();
    assert.equal(await tab('a slow question').count(), 1, 'still there while it answers');
    assert.equal(await tab('a slow question').locator('.chat-side-spin').count(), 1, 'with its spinner');
    await page.locator('[data-chat-seq="1"]').waitFor();
    await tab('a slow question').locator('.chat-side-spin').waitFor({ state: 'detached', timeout: 5000 });
    await tab('a slow question').click();
    assert.equal(await page.locator('.chat-body .chat-bubble-user').count(), 1, 'its question');
    assert.equal(await page.locator('.chat-body strong').count(), 1, 'and its answer');
    await tab('Thread').click();

    // 9c. A daemon from before the create op: the ask opens the side chat.
    await ta.click();
    await page.keyboard.type('/side a legacy daemon question');
    await page.keyboard.press('Escape');
    await page.keyboard.press('Control+Enter');
    await tab('a legacy daemon question').waitFor();
    assert.equal(asks().slice(-1)[0].chatId, null, 'asked without a chat id');
    await page.locator('.chat-body strong').first().waitFor();
    assert.equal(await page.locator('.chat-side-err').count(), 0, 'no error shown');
    await tab('Thread').click();

    // 9d. Side chats take the whole message: a picture alone opens one, and
    // a picture plus words goes into the open one; the box empties.
    const pills = page.locator('.chat-drawer .chat-composer-attachments .chat-composer-attachment.is-image');
    const attach = async () => {
      await page.locator('.chat-drawer .composer-add-trigger').click();
      await page.locator('.composer-add-menu .perm-item', { hasText: 'Attach files' }).click();
      await pills.first().waitFor();
    };
    await attach();
    await sideBtn.click();
    await tab('Attached image').waitFor();
    let last = asks().slice(-1)[0];
    assert.equal(last.question, '', 'no typed words');
    assert.deepEqual(last.images, ['attachments/1-shot.png'], 'the picture goes to the model');
    assert.match(last.send, /^User attached 1 image for vision:\n {2}• attachments\/1-shot\.png/);
    assert.equal(await pills.count(), 0, 'the box let go of it');
    await page.locator('.chat-body .chat-bubble-user img').first().waitFor();
    await page.locator('.chat-body strong').first().waitFor();
    const imageChat = last.chatId;
    await attach();
    await ta.click();
    await page.keyboard.type('and what about this one?');
    await page.keyboard.press('Control+Enter');
    await page.waitForFunction(() => document.querySelectorAll('.chat-body .chat-bubble-user img').length >= 2);
    last = asks().slice(-1)[0];
    assert.deepEqual([last.chatId, last.question, last.images], [imageChat, 'and what about this one?', ['attachments/1-shot.png']]);
    assert.ok(last.send.endsWith('and what about this one?'), 'words after the packed parts');
    assert.equal(await pills.count(), 0);
    assert.equal(await page.locator('.chat-drawer .chat-composer-error').count(), 0, 'no "text only" error');
    await tab('Thread').click();

    // 10. A working agent's Stop: small, on the editing row, above Send.
    const probe = page.locator('.probe');
    const stop = probe.locator('.chat-composer-top .chat-composer-stop');
    await stop.waitFor();
    const place = await probe.evaluate(el => {
      const s = el.querySelector('.chat-composer-stop').getBoundingClientRect();
      const send = el.querySelector('.chat-composer-send').getBoundingClientRect();
      const box = el.querySelector('.chat-composer-input-wrap').getBoundingClientRect();
      const target = el.querySelector('.chat-composer-top .chat-target').getBoundingClientRect();
      return { inBox: !!el.querySelector('.chat-composer-inbox-actions .chat-composer-stop'),
               overSend: Math.abs((s.left + s.right) / 2 - (send.left + send.right) / 2) < 8,
               aboveBox: s.bottom <= box.top, sameRowAsTarget: Math.abs((s.top + s.bottom) / 2 - (target.top + target.bottom) / 2) < 4,
               small: s.width < send.width };
    });
    assert.deepEqual(place, { inBox: false, overSend: true, aboveBox: true, sameRowAsTarget: true, small: true });
    await stop.click();
    assert.equal(await page.evaluate(() => window.__stopped), 1, 'Stop still stops');
    if (shots) {
      await page.waitForTimeout(200);
      const b = await probe.boundingBox();
      await page.screenshot({ path: path.join(shots, 'composer-working.png'), clip: { x: b.x - 4, y: b.y - 4, width: b.width + 8, height: b.height + 8 } });
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await page.waitForTimeout(200);
      await page.screenshot({ path: path.join(shots, 'composer-working-dark.png'), clip: { x: b.x - 4, y: b.y - 4, width: b.width + 8, height: b.height + 8 } });
      await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
    }

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok: side chats');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
