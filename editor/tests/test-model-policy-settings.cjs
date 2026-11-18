/* Settings > Context and cost, against an isolated fixture (the runtime and
   per-part model rows, the config served and saved by a stub, no daemon).
   The economy and mid models are dropdowns of that runtime's own models; the
   Model per part rows come from the daemon's part list, keep it after a save,
   offer Auto only on thread rows and only while typed judgment is on, and a
   surface row reads "Follow mode" on its default. Nothing overflows
   at a narrow and a wide panel. Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const PARTS = JSON.parse(execFileSync('python3', ['-c', 'import json, model_policy; print(json.dumps(model_policy.parts_for_ui()))'], { cwd: root, encoding: 'utf8' }));
let config = {
  jevJudge: true, summaryModel: 'fast', modelCatalog: [],
  economyModels: { claude: 'claude-haiku-4-5', codex: 'gpt-5.6-luna', opencode: 'opencode-default', gemini: 'flash' },
  midModels: { claude: 'claude-sonnet-5-5', codex: '', opencode: '', gemini: 'flash' },
  modelPolicy: {}, helperConcurrency: { claude: 2, codex: 2, opencode: 2, gemini: 2 }, runtimeDrivers: {},
};
const posts = [];
const reply = () => JSON.stringify({ ...config, modelPolicyParts: PARTS });
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  res.setHeader('content-type', 'application/json');
  if (u.pathname === '/__compact_config' && req.method === 'POST') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      const patch = JSON.parse(body); posts.push(patch);
      for (const k of ['economyModels', 'midModels', 'modelPolicy']) if (patch[k]) config = { ...config, [k]: { ...config[k], ...patch[k] } };
      res.end(reply());
    });
    return;
  }
  if (u.pathname === '/__compact_config') return res.end(reply());
  if (u.pathname.startsWith('/__')) return res.end('{}');
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const MODELS = [
  { id: 'claude-opus-5-5', label: 'Claude Opus 5.5', provider: 'anthropic' },
  { id: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5', provider: 'anthropic' },
  { id: 'claude-haiku-5-5', label: 'Claude Haiku 5.5', provider: 'anthropic' },
  { id: 'claude-haiku-4-5', label: 'Claude Haiku 4.5', provider: 'anthropic' },
  { id: 'gpt-5.6-luna', label: 'GPT-5.6 Luna', provider: 'openai', cliOnly: true, runtimeRegistered: true },
  { id: 'flash', label: 'Gemini flash', provider: 'gemini', cliOnly: true, runtimeRegistered: true },
];
const HARNESS = `
function ModelPolicyHarness() {
  const { config, save } = useContextCostConfig();
  return html\`<div id="panel" style=\${{ width: window.__panelWidth + 'px', padding: '12px' }}>
    \${config && html\`<\${RuntimeModelSettings} config=\${config} save=\${save} disabled=\${false}/>
    <\${ModelPolicySettings} config=\${config} save=\${save} disabled=\${false}/>\`}
  </div>\`;
}`;
async function open(browser, width) {
  const page = await browser.newPage({ viewport: { width: width + 200, height: 1400 } });
  const errors = [];
  page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
  await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
  await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
  for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
  await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
  await page.evaluate(([models, w]) => {
    window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] };
    window.TH_MEDIA = { textModels: models };
    window.__panelWidth = w;
  }, [MODELS, width]);
  for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
  let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
  const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
  assert.ok(app.includes(boot), 'app.js boot line found');
  app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ModelPolicyHarness}/><${DialogHost}/><//>`);') + HARNESS;
  await page.addScriptTag({ content: app });
  await page.locator('#model-part-plan').waitFor();
  return { page, errors };
}
const options = (page, sel) => page.locator(sel + ' option').evaluateAll(os => os.map(o => ({ value: o.value, text: o.textContent.trim(), disabled: o.disabled })));
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const { page, errors } = await open(browser, 520);
    // 1. The economy model is a dropdown of that runtime's models.
    const claudeEco = page.locator('select[aria-label="claude economy model"]');
    assert.equal(await claudeEco.inputValue(), 'claude-haiku-4-5');
    const claudeOpts = (await options(page, 'select[aria-label="claude economy model"]')).map(o => o.value);
    assert.ok(claudeOpts.includes('claude-haiku-5-5') && !claudeOpts.includes('gpt-5.6-luna'), 'claude lists only claude models: ' + claudeOpts);
    const codexOpts = (await options(page, 'select[aria-label="codex economy model"]')).map(o => o.value);
    assert.ok(codexOpts.includes('gpt-5.6-luna') && !codexOpts.some(v => v.startsWith('claude-')), 'codex lists only codex models: ' + codexOpts);
    await claudeEco.selectOption('claude-haiku-5-5');
    await page.waitForFunction(() => document.querySelector('select[aria-label="claude economy model"]').value === 'claude-haiku-5-5');
    assert.deepEqual(posts.at(-1), { economyModels: { claude: 'claude-haiku-5-5' } });
    // 2. The mid model per runtime, with "Not set".
    const mid = page.locator('select[aria-label="claude mid model"]');
    assert.equal(await mid.inputValue(), 'claude-sonnet-5-5');
    assert.equal((await options(page, 'select[aria-label="codex mid model"]'))[0].text, 'Not set');
    await mid.selectOption('');
    await page.waitForFunction(() => document.querySelector('select[aria-label="claude mid model"]').value === '');
    assert.deepEqual(posts.at(-1), { midModels: { claude: '' } });
    // 3. Model per part: grouped rows from the daemon, kept after a save.
    const heads = await page.locator('.model-part-group-head').allTextContents();
    assert.deepEqual(heads, ['Chat threads', 'Where the chat starts', 'Background work', 'Checks', 'User tests']);
    assert.equal(await page.locator('#model-part-visual-qa').inputValue(), 'economy');
    assert.equal(await page.locator('#model-part-visual-verifier').inputValue(), 'default');
    assert.ok(!(await options(page, '#model-part-visual-qa')).some(o => o.value === 'auto'), 'checks have no Auto');
    const planOpts = await options(page, '#model-part-plan');
    assert.deepEqual(planOpts.map(o => o.value), ['default', 'economy', 'auto']);
    assert.ok(!planOpts.find(o => o.value === 'auto').disabled, 'Auto enabled while typed judgment is on');
    assert.equal((await options(page, '#model-part-canvas'))[0].text, 'Follow mode');
    await page.locator('#model-part-plan').selectOption('auto');
    await page.waitForFunction(() => document.querySelector('#model-part-plan').value === 'auto');
    assert.deepEqual(posts.at(-1), { modelPolicy: { plan: 'auto' } });
    await page.locator('#model-part-visual-verifier').selectOption('economy');
    await page.waitForFunction(() => document.querySelector('#model-part-visual-verifier').value === 'economy');
    assert.deepEqual(posts.at(-1), { modelPolicy: { 'visual-verifier': 'economy' } });
    assert.equal(await page.locator('#model-part-split').count(), 1, 'rows still there after saves');
    // 4. Nothing runs past the panel.
    const over = await page.evaluate(() => {
      const panel = document.getElementById('panel').getBoundingClientRect();
      return [...document.querySelectorAll('#panel select, #panel label, #panel span')].filter(el => {
        const r = el.getBoundingClientRect(); return r.width > 0 && (r.right > panel.right + 1 || r.left < panel.left - 1);
      }).map(el => el.getAttribute('aria-label') || el.id || el.textContent.trim().slice(0, 30));
    });
    assert.deepEqual(over, [], 'no control runs past a 520px panel');
    if (shots) await page.screenshot({ path: path.join(shots, 'model-policy-520.png'), fullPage: true });
    assert.deepEqual(errors, []);
    await page.close();
    // 5. Typed judgment off: Auto is shown but cannot be picked; narrow panel fits.
    config = { ...config, jevJudge: false, typedJudgeVisual: false };
    const narrow = await open(browser, 340);
    const auto = (await options(narrow.page, '#model-part-normal')).find(o => o.value === 'auto');
    assert.ok(auto.disabled && auto.text === 'Auto (needs judge)', 'Auto needs typed judgment: ' + JSON.stringify(auto));
    // A row left on Auto says what runs instead while the judge is off.
    assert.ok((await narrow.page.locator('#panel').textContent()).includes('rows set to Auto run on the thread model'), 'Auto rows explained while the judge is off');
    const overNarrow = await narrow.page.evaluate(() => {
      const panel = document.getElementById('panel').getBoundingClientRect();
      return [...document.querySelectorAll('#panel select')].filter(el => el.getBoundingClientRect().right > panel.right + 1).length;
    });
    assert.equal(overNarrow, 0, 'no select runs past a 340px panel');
    const tight = await narrow.page.evaluate(() => [...document.querySelectorAll('#panel select[id^="model-part-"]')].filter(sel => {
      const c = document.createElement('canvas').getContext('2d'); const cs = getComputedStyle(sel);
      c.font = cs.fontSize + ' ' + cs.fontFamily;
      const longest = Math.max(...[...sel.options].map(o => c.measureText(o.textContent.trim()).width));
      return longest + parseFloat(cs.paddingLeft) + 24 > sel.clientWidth;     // 24px for the arrow
    }).map(sel => sel.id));
    assert.deepEqual(tight, [], 'option text clears the arrow at 340px: ' + JSON.stringify(tight));
    if (shots) await narrow.page.screenshot({ path: path.join(shots, 'model-policy-340.png'), fullPage: true });
    assert.deepEqual(narrow.errors, []);
    console.log('PASS test-model-policy-settings');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
