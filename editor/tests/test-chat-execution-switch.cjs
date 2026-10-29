/* Exercise the real chat composer against a local stub, with no model calls. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const history = [
  { seq: 0, type: 'user_message', data: { text: 'Review the loan flow.' } },
  { seq: 1, type: 'agent', data: { type: 'status', label: 'starting', model: 'claude-opus-5-5' } },
  { seq: 2, type: 'agent', data: { type: 'text_delta', delta: 'The review is ready.' } },
  { seq: 3, type: 'agent', data: { type: 'status', label: 'done' } },
];
const posts = [];
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://fixture');
  if (req.method === 'POST') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', () => {
      posts.push({ path: url.pathname, body: JSON.parse(body || '{}') });
      res.setHeader('content-type', 'application/json');
      res.end('{"ok":true,"queue":[]}');
    });
    return;
  }
  if (url.pathname === '/__chat') {
    res.setHeader('content-type', 'application/json');
    return res.end(JSON.stringify({ events: history }));
  }
  if (url.pathname === '/__stream') {
    res.setHeader('content-type', 'text/event-stream');
    const events = [
      { id: 4, event: 'status', data: { label: 'model changed', executionProfile: { runtime: 'codex', model: null } } },
      { id: 5, event: 'agent', data: { type: 'status', label: 'starting', model: 'gpt-6-astra' } },
      { id: 6, event: 'agent', data: { type: 'status', label: 'done' } },
      { id: 7, event: 'end', data: { exitCode: 0 } },
    ];
    return res.end(events.map(e => `id: ${e.id}\nevent: ${e.event}\ndata: ${JSON.stringify(e.data)}\n\n`).join(''));
  }
  if (url.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    return res.end('{"queue":[],"runs":[]}');
  }
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const harness = `
function ExecutionSwitchHarness() {
  const [run] = useState(() => ({runId:'run1',title:'Loan review',kind:'freeform',
    agentId:'claude',historical:true,done:true}));
  return html\`<div style=\${{width:'500px',height:'900px',display:'flex',flexDirection:'column'}}>
    <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true} onClose=\${() => {}}/>
  </div>\`;
}`;
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1000, height: 950 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ body: '', contentType: 'text/css' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const file of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, file) });
    let app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot));
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ExecutionSwitchHarness}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app + harness });
    await page.locator('.chat-footer-model').waitFor();
    assert.equal(await page.locator('.chat-footer-model').textContent(), 'claude-opus-5-5');

    // Existing chat, new global choice: the next message carries that choice.
    await page.evaluate(() => saveDefaultProviders({ agent: { provider: 'openai', model: 'codex-default' } }));
    await page.locator('.chat-composer-input').fill('Continue with the correction.');
    await page.getByRole('button', { name: 'Send message', exact: true }).click();
    await page.waitForTimeout(300);
    const sent = posts.find(p => p.path === '/__run/run1/resume');
    assert.ok(sent, 'same chat resumed');
    assert.deepEqual(sent.body.execution, { runtime: 'codex', model: 'codex-default' });
    assert.ok(sent.body.text.includes('Continue with the correction.'));
    await page.waitForFunction(() => document.querySelector('.chat-footer-model')?.textContent === 'gpt-6-astra');

    // While work is active, the queued message remembers the choice at send time.
    await page.evaluate(() => {
      saveDefaultProviders({ agent: { provider: 'gemini', model: 'pro' } });
      const host = document.createElement('div');
      host.id = 'queue-fixture';
      document.body.append(host);
      createRoot(host).render(html`<${ChatComposer} runId="run2" disabled=${true}
        followModelDefault=${true} agentId="claude" runtimeDriver="stream-json"/>`);
    });
    await page.locator('#queue-fixture .chat-composer-input').fill('Handle this next.');
    await page.locator('#queue-fixture').getByRole('button', { name: 'Queue message', exact: true }).click();
    await page.waitForTimeout(200);
    const queued = posts.find(p => p.path === '/__run/run2/enqueue');
    assert.ok(queued, 'busy chat queues its next turn');
    assert.deepEqual(queued.body.execution, { runtime: 'gemini', model: 'pro' });

    // Latest main-chat model wins over old banners and subagent models.
    const current = await page.evaluate(() => chatRunExecution([
      { data: { type: 'status', model: 'claude-opus-5-5' } },
      { data: { label: 'model changed', executionProfile: { runtime: 'codex', model: null } } },
      { data: { type: 'status', model: 'gpt-6-astra' } },
      { data: { type: 'status', model: 'worker-model', sidechain: true } },
      { data: { type: 'status', model: 'stale-model', stale: true } },
    ], { agentId: 'claude' }));
    assert.equal(current.runtime, 'codex');
    assert.equal(current.model, 'gpt-6-astra');
    assert.deepEqual(errors, []);
    console.log('PASS: existing chat sends the selected CLI and displays the latest main-chat model');
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
