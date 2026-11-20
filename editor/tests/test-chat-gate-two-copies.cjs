/* A gate card on screen twice, against an isolated fixture: a reply opened
   wide renders its cards a second time, and both copies are one gate. While
   the plan gate's Execute is still opening threads from the wide copy, a
   click on the copy in the thread does nothing: the threads open once and
   the answer is sent once. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const posts = [];
const json = (res, body) => { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(body)); };
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET') {
    posts.push(u.pathname);
    // Opening a thread is slow: the window the second click lands in.
    if (u.pathname === '/__run') return setTimeout(() => json(res, { runId: 'split' + posts.length }), 500);
    return json(res, { ok: true });
  }
  if (u.pathname === '/plan-splits/run1.json') return json(res, { items: [
    { title: 'Item one', brief: 'Build item one', owns: ['a.html'] },
    { title: 'Item two', brief: 'Build item two', owns: ['b.html'] }] });
  if (u.pathname === '/__runs') return json(res, { runs: [] });
  if (u.pathname.startsWith('/__')) return json(res, {});
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const REPLY = 'The plan is ready.\n\n<decision-request id="plan-next-1" prompt="Run this plan?">'
  + '<option value="execute">Execute</option></decision-request>';
const HARNESS = `
function ChatTestHarness() {
  const [answers, setAnswers] = useState({});
  return html\`<div className="chat-body" style=\${{ width: '420px', height: '860px' }}>
    <\${ChatBlock} block=\${{ kind: 'text', text: ${JSON.stringify(REPLY)}, key: 't1' }} runId="run1" answers=\${answers}
      onAnswered=\${(id, v) => setAnswers(a => ({ ...a, [id]: v }))} processEnded=\${false}/>
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } }); const errors = [];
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
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatTestHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });

    const inThread = page.locator('.chat-body > .chat-text > .chat-decision-card .chat-decision-opt');
    const inReader = page.locator('.chat-reader .chat-decision-opt');
    await inThread.waitFor();
    await page.locator('.chat-body [data-msg-act="expand"]').click({ force: true });
    await inReader.waitFor();

    // Execute in the wide copy, then at once in the thread's copy.
    await inReader.click();
    await page.keyboard.press('Escape');
    await page.locator('.chat-reader').waitFor({ state: 'detached' });
    assert.equal(await inThread.getAttribute('aria-disabled'), 'true', 'the thread copy is busy while the wide copy sends');
    await inThread.click({ force: true });
    await page.locator('.chat-body .chat-decision-card.is-answered').waitFor();
    await page.waitForTimeout(1500);

    const opened = posts.filter(p => p === '/__run').length;
    const answered = posts.filter(p => p === '/__run/run1/user-message').length;
    assert.equal(opened, 2, `one thread per plan item, opened once (got ${opened})`);
    assert.equal(answered, 1, `the answer is sent once (got ${answered})`);
    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - a gate card shown twice answers once');
  } finally { await browser.close(); server.close(); }
})().catch(e => { console.error(e); process.exit(1); });
