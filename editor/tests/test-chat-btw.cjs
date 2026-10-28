/* `/btw` side questions, against an isolated fixture (a full ChatDrawer,
   history served by a stub, every POST captured, no daemon). The "/" menu
   lists /btw under Commands; sending `/btw <question>` posts ONLY to
   /__run/<id>/btw (never /user-message, /resume or /enqueue), clears the box
   and shows the answer above it, outside the transcript; the X dismisses it.
   A bare `/btw` asks for the question, and attachments stay for the next
   real message. Set SHOTS=<dir> to save screenshots (light and dark). */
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
const ANSWER = 'It added a **three-tier pricing table** under the hero.\n\n- Nothing is waiting on you.';
const posts = [];
let btwStatus = 200;
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      posts.push({ path: u.pathname, search: u.search, body });
      res.setHeader('content-type', 'application/json');
      if (u.pathname === '/__run/run1/btw') {
        // Slow enough that the waiting state is on screen for a moment.
        return setTimeout(() => {
          res.statusCode = btwStatus;
          res.end(JSON.stringify(btwStatus === 200
            ? { answer: ANSWER, runtime: 'claude', model: 'claude-haiku-4-5' }
            : { error: 'could not answer: codex exited 1' }));
        }, 400);
      }
      res.end('{"ok":true}');
    });
    return;
  }
  if (u.pathname === '/__chat') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify({ events: HISTORY })); }
  if (u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatBtwHarness() {
  const [run] = useState(() => ({ runId: 'run1', title: 'Fixture chat', historical: true }));
  return html\`<div style=\${{ width: '460px', height: '900px', display: 'flex', flexDirection: 'column' }}>
    <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true}
      onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${async () => run}/>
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
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatBtwHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('[data-chat-seq="1"]').waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(200); await page.screenshot({ path: path.join(shots, name + '.png'), clip: { x: 0, y: 0, width: 480, height: 900 } }); } };
    const ta = page.locator('.chat-composer-input');
    const card = page.locator('.chat-btw');
    const toAgent = () => posts.filter(p => /^\/__run\/run1\/(user-message|resume|enqueue)$/.test(p.path) || p.path === '/__run');

    // 1. The "/" menu offers /btw under Commands.
    await ta.click();
    await page.keyboard.type('/btw');
    const item = page.locator('.chat-slash-item', { hasText: 'btw' }).first();
    await item.waitFor();
    await shot('picker');
    await item.click();
    assert.match(await ta.inputValue(), /^\/btw $/, 'picking it inserts "/btw "');

    // 2. A bare /btw asks for the question and sends nothing.
    await page.keyboard.press('Control+Enter');
    await page.locator('.chat-composer-error').waitFor();
    assert.match(await page.locator('.chat-composer-error').textContent(), /question after \/btw/);
    assert.deepEqual(toAgent().concat(posts.filter(p => p.path.endsWith('/btw'))), [], 'nothing posted: ' + posts.map(p => p.path).join(', '));

    // 3. A question goes to /btw only, the box clears, the answer shows above it.
    await page.keyboard.type('what did it just add?');
    await page.keyboard.press('Control+Enter');
    await card.locator('.chat-btw-wait').waitFor();
    await shot('waiting');
    assert.equal(await ta.inputValue(), '', 'composer cleared');
    await card.locator('.chat-btw-body .md').waitFor();
    const btwPosts = posts.filter(p => p.path === '/__run/run1/btw');
    assert.equal(btwPosts.length, 1, 'one /btw post');
    assert.deepEqual(JSON.parse(btwPosts[0].body), { question: 'what did it just add?' });
    assert.match(btwPosts[0].search, /project=fixture/, 'project rides on the query');
    assert.deepEqual(toAgent(), [], 'nothing reached the agent');
    const r = await page.evaluate(() => {
      const c = document.querySelector('.chat-btw');
      const body = document.querySelector('.chat-body');
      return {
        inTranscript: !!body.contains(c),
        q: c.querySelector('.chat-btw-q').textContent,
        strong: c.querySelector('.chat-btw-body strong')?.textContent,
        foot: c.querySelector('.chat-btw-foot').textContent,
        userBubbles: body.querySelectorAll('.chat-bubble-user').length,
        cardBottom: c.getBoundingClientRect().bottom,
        composerTop: document.querySelector('.chat-composer-input').getBoundingClientRect().top,
        overflowX: c.scrollWidth > c.clientWidth + 1,
      };
    });
    assert.equal(r.inTranscript, false, 'the answer is not part of the transcript');
    assert.equal(r.q, 'what did it just add?');
    assert.equal(r.strong, 'three-tier pricing table', 'answer renders as markdown');
    assert.match(r.foot, /by claude-haiku-4-5\. The agent does not see it\./);
    assert.equal(r.userBubbles, 1, 'no new user message in the thread');
    assert.ok(r.cardBottom <= r.composerTop, 'card sits above the message box');
    assert.equal(r.overflowX, false, 'no sideways overflow');
    await shot('answer');
    if (shots) {
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await shot('answer-dark');
      await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
    }

    // 4. The X dismisses it.
    await card.locator('.chat-btw-x').click();
    assert.equal(await card.count(), 0, 'dismissed');

    // 5. A failed call says so in the card, still nothing reaches the agent.
    btwStatus = 502;
    await ta.click();
    await page.keyboard.type('/btw is anything waiting on me?');
    await page.keyboard.press('Escape');
    await page.keyboard.press('Control+Enter');
    await card.locator('.chat-btw-err').waitFor();
    assert.match(await card.locator('.chat-btw-err').textContent(), /codex exited 1/);
    assert.deepEqual(toAgent(), [], 'still nothing reached the agent');

    // 6. An ordinary message still goes to the thread.
    await page.keyboard.type('thanks');
    await page.keyboard.press('Control+Enter');
    await page.waitForTimeout(500);
    assert.equal(toAgent().length, 1, 'a normal send still reaches the agent');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok: /btw side questions');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
