/* A turn that ends on a CLI usage limit offers the other signed-in CLIs, and
   a pick resends the thread on that CLI. Local stub daemon, no model calls. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const LIMIT = "You've hit your session limit · resets 5:20pm (Asia/Singapore)";
const history = [
  { seq: 0, type: 'user_message', data: { text: 'Fix the header spacing.' } },
  { seq: 1, type: 'agent', data: { type: 'status', label: 'starting', model: 'claude-opus-5-5' } },
  { seq: 2, type: 'agent', data: { type: 'status', label: 'rate limit · five_hour rejected · resets in ~24m' } },
  { seq: 3, type: 'agent', data: { type: 'text_delta', delta: LIMIT } },
  { seq: 4, type: 'agent', data: { type: 'status', label: 'done', subtype: 'success', isError: true, result: LIMIT } },
  { seq: 5, type: 'status', data: { label: 'turn failed - usage limit reached', detail: LIMIT } },
];
const agents = [
  { id: 'claude', available: true, loggedIn: true },
  { id: 'codex', available: true, loggedIn: true },
  { id: 'opencode', available: true, loggedIn: false },
  { id: 'gemini', available: true, loggedIn: null },
];
const usage = [
  { id: 'claude:x', runtime: 'claude', windows: [{ key: 'session', usedPct: 100 }] },
  { id: 'codex:x', runtime: 'codex', windows: [{ key: 'session', usedPct: 100 }] },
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
  res.setHeader('content-type', 'application/json');
  if (url.pathname === '/__chat') return res.end(JSON.stringify({ events: history }));
  if (url.pathname === '/__agents') return res.end(JSON.stringify({ available: agents, default: 'claude' }));
  if (url.pathname === '/__usage') return res.end(JSON.stringify({ rows: usage }));
  if (url.pathname === '/__stream') {
    res.setHeader('content-type', 'text/event-stream');
    // Only a tail opened after the switch carries the new turn.
    const events = !posts.some(p => p.path.startsWith('/__run/run1/')) ? [] : [
      { id: 6, event: 'user_message', data: { text: 'Continue where the last turn stopped.' } },
      { id: 7, event: 'status', data: { label: 'model changed', executionProfile: { runtime: 'gemini', model: null } } },
      { id: 8, event: 'agent', data: { type: 'status', label: 'starting', model: 'gemini-3-pro' } },
      { id: 9, event: 'agent', data: { type: 'text_delta', delta: 'Picking up the header fix.' } },
      { id: 10, event: 'agent', data: { type: 'status', label: 'done', result: 'Picking up the header fix.' } },
      { id: 11, event: 'end', data: { exitCode: 0 } },
    ];
    return res.end(events.map(e => `id: ${e.id}\nevent: ${e.event}\ndata: ${JSON.stringify(e.data)}\n\n`).join(''));
  }
  if (url.pathname.startsWith('/__')) return res.end('{"queue":[],"runs":[]}');
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const harness = `
function UsageLimitHarness() {
  const [run] = useState(() => ({runId:'run1',title:'Header fix',kind:'freeform',
    agentId:'claude',done:true}));
  return html\`<div style=\${{width:'480px',height:'900px',display:'flex',flexDirection:'column'}}>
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
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${UsageLimitHarness}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app + harness });
    await page.evaluate(() => saveDefaultProviders({ agent: { provider: 'anthropic', model: 'sonnet' } }));

    // The card names the CLI that ran out and quotes its own words.
    const card = page.locator('.chat-phase-limit');
    await card.waitFor();
    assert.equal(await card.locator('.chat-phase-head').textContent(), 'Claude hit its usage limit');
    assert.ok((await card.textContent()).includes(LIMIT));

    // Signed-in CLIs only (opencode is signed out), the one with room first.
    await card.locator('.chat-phase-actions button').nth(1).waitFor();
    const labels = (await card.locator('.chat-phase-actions button').allTextContents()).map(s => s.trim());
    assert.deepEqual(labels, ['Continue with Gemini', 'Continue with Codex (also at its limit)']);
    assert.equal(await card.locator('.chat-phase-actions button').first().getAttribute('data-variant'), null);
    await card.screenshot({ path: process.env.SHOT || path.join(require('node:os').tmpdir(), 'usage-limit-card.png') });

    // A pick resends the thread on that CLI and moves the Chat/agent default.
    await card.getByRole('button', { name: 'Continue with Gemini' }).click();
    await page.waitForFunction(() => !document.querySelector('.chat-phase-limit'));
    const sent = posts.find(p => p.path === '/__run/run1/resume' || p.path === '/__run/run1/user-message');
    assert.ok(sent, 'thread resent');
    assert.deepEqual(sent.body.execution, { runtime: 'gemini', model: null });
    assert.ok(sent.body.text.startsWith('Continue where the last turn stopped.'));
    assert.deepEqual(await page.evaluate(() => getDefaultForCapability('agent')), { provider: 'gemini', model: '' });
    await page.waitForFunction(() => document.querySelector('.chat-footer-model')?.textContent === 'gemini-3-pro');

    // On Auto the daemon owns delivery. Hydrating two drawers cannot submit a retry.
    const paused = 'No signed-in CLI has capacity for this turn.';
    history.push({ seq: 6, type: 'status', data: { label: 'Auto routing', quotaTurn: 0,
      runtime: 'claude', limit: LIMIT, detail: paused } });
    posts.length = 0;
    const choice = await page.evaluate(() => {
      saveDefaultProviders({ agent: null });
      for (const id of ['auto-a', 'auto-b']) {
        const host = document.createElement('div');
        host.id = id;
        document.body.appendChild(host);
        createRoot(host).render(html`<${ChatDrawer} run=${{ runId: 'run-auto', title: 'Auto', kind: 'freeform', agentId: 'claude', done: true }}
          variant="tile" embedded=${true} onClose=${() => {}}/>`);
      }
      return newChatExecution();
    });
    assert.equal(choice.agentId, 'auto');
    assert.equal(choice.model, undefined);
    for (const id of ['auto-a', 'auto-b']) {
      const autoCard = page.locator('#' + id + ' .chat-phase-limit');
      await autoCard.getByText(paused, { exact: true }).waitFor();
      assert.equal(await autoCard.getByRole('button').count(), 0);
    }
    assert.equal(posts.filter(p => p.path.startsWith('/__run/')).length, 0);
    assert.equal(await page.evaluate(() => getDefaultForCapability('agent')), null);
    await page.evaluate(() => triggerRun({ kind: 'freeform', prompt: 'New Auto chat' }));
    assert.equal(posts.find(p => p.path === '/__run').body.agentId, 'auto');
    const previews = await page.evaluate(() => ['claude', 'codex', null].map(runtime =>
      _pickAutoForCapability('agent', [], { auto_chat_runtime: runtime, claude_cli_available: true,
        providers: { openai: { has_key: true } } })?.provider || null));
    assert.deepEqual(previews, ['anthropic', 'openai', null]);

    // Only an exhausted allowance the turn ended on counts. Warnings, retries,
    // throttles, prose about limits and limits that have since reset do not.
    const cases = await page.evaluate(() => {
      const u = { event: 'user_message', data: {} };
      const A = (data) => ({ event: 'agent', data });
      const hour = 3600 * 1000, now = Date.now();
      return {
        warning: turnUsageLimit([u, A({ type: 'status', label: 'rate limit · five_hour allowed_warning · resets in ~25m' }),
          A({ type: 'status', label: 'done', result: 'Header fixed.' })]),
        prose: turnUsageLimit([u, A({ type: 'text_delta', delta: 'Back off when you have hit your rate limit.' }),
          A({ type: 'status', label: 'done', result: 'The API says quota exceeded when you hit it too often.' })]),
        retriedThrough: turnUsageLimit([u, A({ type: 'error', message: "You've hit your usage limit." }),
          A({ type: 'tool_use', name: 'Edit' }), A({ type: 'status', label: 'done', result: 'Done.' })]),
        codexRetry: turnUsageLimit([u, A({ type: 'status', label: 'warning: Reconnecting... 429 Too Many Requests' }),
          A({ type: 'status', label: 'error', isError: true, result: { message: 'stream disconnected before completion' } })]),
        claudeThrottle: turnUsageLimit([u, A({ type: 'status', label: 'done', subtype: 'success', isError: true,
          result: 'API Error: Server is temporarily limiting requests (not your usage limit) · Rate limited' })]),
        apiRateLimit: turnUsageLimit([u, A({ type: 'status', label: 'error', isError: true,
          result: 'API Error: 429 {"type":"error","error":{"type":"rate_limit_error"}}' })]),
        perMinute: turnUsageLimit([u, A({ type: 'error', message: "Quota exceeded for quota metric 'Generate Content API requests per minute'" })]),
        staleSession: turnUsageLimit([u, { ...A({ type: 'status', label: 'done', isError: true, result: "You've hit your session limit · resets 5pm" }), ts: (now - 6 * hour) / 1000 }], now),
        freshSession: turnUsageLimit([u, { ...A({ type: 'status', label: 'done', isError: true, result: "You've hit your session limit · resets 5pm" }), ts: (now - 2 * hour) / 1000 }], now),
        weeklyNextDay: turnUsageLimit([u, { ...A({ type: 'status', label: 'done', isError: true, result: "You've hit your weekly limit · resets Sep 20 at 4am" }), ts: (now - 30 * hour) / 1000 }], now),
        codexExec: turnUsageLimit([u, A({ type: 'text_delta', delta: "ERROR: You've hit your usage limit. Try again at 3:05 PM.\n" })]),
        codexAppServer: turnUsageLimit([u, A({ type: 'status', label: 'error', isError: true,
          result: { message: "You've hit your usage limit. Try again at 3:05 PM.", codexErrorInfo: 'usageLimitExceeded' } })]),
        opencodeObject: turnUsageLimit([u, A({ type: 'status', label: 'error', isError: true,
          result: { name: 'APIError', data: { message: 'Usage limit reached for 5 hour. Your limit will reset at 18:00' } } })]),
      };
    });
    assert.deepEqual(cases, {
      warning: null, prose: null, retriedThrough: null, codexRetry: null,
      claudeThrottle: null, apiRateLimit: null, perMinute: null, staleSession: null,
      freshSession: "You've hit your session limit · resets 5pm",
      weeklyNextDay: "You've hit your weekly limit · resets Sep 20 at 4am",
      codexExec: "You've hit your usage limit. Try again at 3:05 PM.",
      codexAppServer: "You've hit your usage limit. Try again at 3:05 PM.",
      opencodeObject: 'Usage limit reached for 5 hour. Your limit will reset at 18:00',
    });
    assert.deepEqual(errors, []);
    console.log('PASS: a usage-limited turn offers the other signed-in CLIs and resends on the pick');
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
