/* The thread's model menu: a Strong / Mid / Economy pick is staged, and the
   next Send summarises the thread and opens a new one on that tier.
   Real ChatDrawer against a local stub, no model calls. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const history = [
  { seq: 0, type: 'status', data: { label: 'spawned', agentId: 'claude', model: 'claude-opus-5-5',
    modelPolicy: { part: 'normal', choice: 'auto', tier: 'strong', why: 'Auto: open', model: 'claude-opus-5-5' } } },
  { seq: 1, type: 'user_message', data: { text: 'Draw the settings page.' } },
  { seq: 2, type: 'agent', data: { type: 'status', label: 'starting', model: 'claude-opus-5-5' } },
  { seq: 3, type: 'agent', data: { type: 'text_delta', delta: 'Done.' } },
  { seq: 4, type: 'agent', data: { type: 'status', label: 'done' } },
];
const posts = [];
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://fixture');
  res.setHeader('content-type', 'application/json');
  if (req.method === 'POST') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', () => {
      posts.push({ path: url.pathname, body: JSON.parse(body || '{}') });
      if (url.pathname === '/__run/run1/handoff') {
        return res.end(JSON.stringify({ ok: true, summary: 'Settings page drawn.', title: 'Settings',
          context: { agent_id: 'claude', model: 'claude-opus-5-5', tier: 'normal', prototype: 'demo', guards: {} } }));
      }
      if (url.pathname === '/__run') return res.end(JSON.stringify({ runId: 'run2', title: 'next' }));
      res.end('{"ok":true,"queue":[]}');
    });
    return;
  }
  if (url.pathname === '/__chat') return res.end(JSON.stringify({ events: history }));
  if (url.pathname === '/__compact_config') {
    return res.end(JSON.stringify({ midModels: { claude: 'claude-sonnet-5-5' }, economyModels: { claude: 'claude-haiku-5-5' } }));
  }
  if (url.pathname === '/__stream') {
    res.setHeader('content-type', 'text/event-stream');
    return res.end('id: 5\nevent: end\ndata: {"exitCode":0}\n\n');
  }
  if (url.pathname.startsWith('/__')) return res.end('{"queue":[],"runs":[]}');
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const harness = `
function ModelSwitchHarness() {
  const [run] = useState(() => ({runId:'run1',title:'Settings',kind:'freeform',agentId:'claude',done:true}));
  const start = async (prompt, opts) => { window.__started = { prompt, opts }; return triggerRun({ kind: 'freeform', prompt, ...opts }); };
  return html\`<div style=\${{width:'500px',height:'900px',display:'flex',flexDirection:'column'}}>
    <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true} onClose=\${() => {}} onStartNewChat=\${start}/>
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
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ModelSwitchHarness}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app + harness });
    await page.evaluate(() => saveDefaultProviders({ agent: { provider: 'anthropic', model: 'claude-opus-5-5' } }));

    const trigger = page.locator('.chat-model-trigger');
    await trigger.waitFor();
    assert.equal(await trigger.textContent(), 'Claude Opus 5.5');
    await trigger.click();
    const menu = page.locator('.chat-model-menu');
    await menu.waitFor();
    await page.waitForFunction(() => /Claude Haiku 5\.5/.test(document.querySelector('.chat-model-menu')?.textContent || ''));
    assert.match(await menu.locator('[data-active="true"]').textContent(), /Strong \(now\)/);
    assert.match(await menu.textContent(), /Mid.*Claude Sonnet 5\.5/);

    // Pick Economy: staged, nothing sent yet.
    await menu.getByRole('menuitemradio', { name: /Economy/ }).click();
    assert.equal(await trigger.textContent(), 'Claude Opus 5.5 > Economy');
    await page.locator('.chat-guards-note', { hasText: 'Model: Economy' }).waitFor();
    assert.ok(!posts.some(p => /handoff$|^\/__run$/.test(p.path)), 'nothing sent on pick');

    // Undo, then pick again and send.
    await page.getByRole('button', { name: 'Keep this model' }).click();
    assert.equal(await trigger.textContent(), 'Claude Opus 5.5');
    await trigger.click();
    await page.locator('.chat-model-menu').getByRole('menuitemradio', { name: /Economy/ }).click();
    // Effort rides the same menu; its row fits the menu at the menu's width.
    await trigger.click();
    const effortRow = page.locator('.chat-model-menu .chat-effort-choice');
    await effortRow.waitFor();
    assert.equal(await effortRow.getByRole('radio', { checked: true }).textContent(), 'Default');
    const fit = await page.evaluate(() => {
      const m = document.querySelector('.chat-model-menu').getBoundingClientRect();
      const r = document.querySelector('.chat-effort-choice .guards-scope-seg').getBoundingClientRect();
      return r.right <= m.right - 4;
    });
    assert.ok(fit, 'effort row fits inside the menu');
    await effortRow.getByRole('radio', { name: 'High', exact: true }).click();
    assert.equal(await trigger.textContent(), 'Claude Opus 5.5 > Economy, high effort');
    await page.keyboard.press('Escape');
    await page.locator('.chat-guards-note', { hasText: 'Model: Economy, Effort: High' }).waitFor();
    await page.locator('.chat-composer-input').fill('Now add a dark theme toggle.');
    await page.getByRole('button', { name: 'Send message', exact: true }).click();
    await page.waitForFunction(() => !!window.__started);

    const handoff = posts.find(p => p.path === '/__run/run1/handoff');
    assert.ok(handoff, 'thread summarised');
    assert.equal(handoff.body.reason, 'model changed');
    assert.ok(!posts.some(p => p.path === '/__run/run1/resume'), 'old thread not resumed');
    const spawn = posts.find(p => p.path === '/__run');
    assert.ok(spawn, 'new thread started');
    assert.equal(spawn.body.modelTier, 'economy');
    assert.equal(spawn.body.model, undefined);
    assert.equal(spawn.body.agentId, 'claude');
    assert.equal(spawn.body.modelChosen, false);
    assert.equal(spawn.body.effort, 'high');
    assert.ok(spawn.body.prompt.includes('Settings page drawn.'));
    assert.ok(spawn.body.prompt.includes('Now add a dark theme toggle.'));
    const chosen = await page.evaluate(() => [
      chatThreadEffort({ runtime: 'claude', reasoning: 'low' }),
      chatThreadEffort({ runtime: 'claude', reasoning: 'max', reasoningPicked: true }),
      chatThreadEffort({ runtime: 'codex', reasoning: 'low' }),
    ]);
    assert.deepEqual(chosen, ['default', 'max', 'low']);
    assert.deepEqual(errors, []);
    console.log('PASS: model pick stages, then Send hands off to a new thread on the picked tier');
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
