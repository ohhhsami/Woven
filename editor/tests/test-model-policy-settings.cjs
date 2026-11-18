/* Settings > Context and cost, against an isolated fixture (the whole section,
   its config served and saved by a stub, no daemon). Three sub-tabs: Models,
   Typed judgment, Context. Models has one card with a runtime switch (strong,
   mid, economy, shown by name), the Model per part list in two balanced
   columns with a legend naming each tier's model (the contract writer
   included), and last an Advanced row that starts closed and follows the
   runtime switch. The judges are named and dim while their check is off. The
   summary model and "Compact at" sit on the Context tab, dimmed while
   automatic compaction is off. Auto needs typed judgment, and an Auto row
   left on while it is off is explained. Nothing overflows and every option
   clears its arrow on a narrow panel. Set SHOTS=<dir> to save screenshots. */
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
  jevJudge: true, summaryModel: 'fast', modelCatalog: [], autoCompact: false, thresholdTokens: 400000,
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
      for (const [k, v] of Object.entries(patch)) config = { ...config, [k]: v && typeof v === 'object' && !Array.isArray(v) ? { ...config[k], ...v } : v };
      res.end(reply());
    });
    return;
  }
  if (u.pathname === '/__compact_config') return res.end(reply());
  if (u.pathname.startsWith('/__')) return res.end('{}');
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const MODELS = [
  { id: 'claude-haiku-4-5', label: 'claude-haiku-4.5', provider: 'anthropic' },
  { id: 'gpt-5.6-luna', label: 'GPT-5.6 Luna', provider: 'openai' },
  { id: 'flash', label: 'Gemini flash', provider: 'gemini' },
];
const HARNESS = `
function ModelPolicyHarness() {
  return html\`<div id="panel" style=\${{ width: window.__panelWidth + 'px', padding: '12px' }}>
    <\${WorkflowContextCostSection} mediaConfig=\${null}/>
  </div>\`;
}`;
async function open(browser, width) {
  const page = await browser.newPage({ viewport: { width: width + 200, height: 1600 } });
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
    try { localStorage.removeItem('th.settings.ctxcost.tab'); } catch {}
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
const selected = (page, sel) => page.locator(sel).evaluate(s => s.options[s.selectedIndex].textContent.trim());
const saved = async (page, check) => { await page.waitForFunction(() => true); await new Promise(r => setTimeout(r, 150)); return check(posts.at(-1)); };
async function noOverflow(page, label) {
  const over = await page.evaluate(() => {
    const panel = document.getElementById('panel').getBoundingClientRect();
    return [...document.querySelectorAll('#panel select, #panel label, #panel button, #panel span')].filter(el => {
      const r = el.getBoundingClientRect(); return r.width > 0 && (r.right > panel.right + 1 || r.left < panel.left - 1);
    }).map(el => el.getAttribute('aria-label') || el.id || el.textContent.trim().slice(0, 30));
  });
  assert.deepEqual(over, [], 'nothing runs past the panel: ' + label);
  const tight = await page.evaluate(() => [...document.querySelectorAll('#panel select')].filter(sel => {
    if (!sel.getBoundingClientRect().width || sel.closest('details:not([open])')) return false;
    const c = document.createElement('canvas').getContext('2d'); const cs = getComputedStyle(sel);
    c.font = cs.fontSize + ' ' + cs.fontFamily;
    const longest = Math.max(...[...sel.options].map(o => c.measureText(o.textContent.trim()).width));
    return longest + parseFloat(cs.paddingLeft) + 24 > sel.clientWidth;      // 24px for the arrow
  }).map(sel => sel.id || sel.getAttribute('aria-label')));
  assert.deepEqual(tight, [], 'option text clears the arrow: ' + label);
}
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const { page, errors } = await open(browser, 760);
    // 1. Three tabs; Models open by default.
    assert.deepEqual(await page.locator('.ctxcost-subtabs [role="tab"]').allTextContents(), ['Models', 'Typed judgment', 'Context']);
    assert.equal(await page.locator('.ctxcost-subtabs [aria-selected="true"]').textContent(), 'Models');
    assert.equal(await page.getByText('Use typed judgment for text checks').count(), 0, 'judge settings stay on their tab');
    // 2. One Models card: a runtime switch, strong / mid / economy by name.
    assert.deepEqual(await page.locator('.model-runtime-switch [role="tab"]').allTextContents(), ['Claude', 'Codex', 'OpenCode', 'Gemini']);
    assert.equal(await selected(page, 'select[aria-label="Claude economy model"]'), 'Claude Haiku 4.5');
    assert.equal(await selected(page, 'select[aria-label="Claude mid model"]'), 'Claude Sonnet 5.5');
    assert.ok((await page.locator('[aria-label="Claude strong model"]').textContent()).trim().length > 0, 'strong model shown');
    const eco = (await options(page, 'select[aria-label="Claude economy model"]')).map(o => o.text);
    assert.ok(eco.includes('Claude Haiku 5.5') && !eco.some(t => /luna|gpt/i.test(t)), 'Claude lists Claude models by name: ' + eco);
    await page.locator('select[aria-label="Claude economy model"]').selectOption('claude-haiku-5-5');
    assert.ok(await saved(page, p => JSON.stringify(p) === JSON.stringify({ economyModels: { claude: 'claude-haiku-5-5' } })));
    await page.locator('select[aria-label="Claude mid model"]').selectOption('');
    assert.ok(await saved(page, p => JSON.stringify(p) === JSON.stringify({ midModels: { claude: '' } })));
    assert.equal(await selected(page, 'select[aria-label="Claude mid model"]'), 'Same as strong');
    await page.locator('.model-runtime-switch [role="tab"]', { hasText: 'Codex' }).click();
    const codex = (await options(page, 'select[aria-label="Codex economy model"]')).map(o => o.text);
    assert.ok(codex.includes('GPT-5.6 Luna') && !codex.some(t => t.startsWith('Claude')), 'Codex lists Codex models: ' + codex);
    // 3. Advanced comes last, starts closed, holds the fields most people never
    //    touch, and its extra models follow the runtime switch.
    const order = await page.evaluate(() => {
      const list = document.querySelector('.model-part-list'), adv = document.querySelector('details.model-advanced');
      return !!(list.compareDocumentPosition(adv) & Node.DOCUMENT_POSITION_FOLLOWING);
    });
    assert.ok(order, 'Advanced comes after Model per part');
    assert.equal(await page.locator('details.model-advanced').getAttribute('open'), null);
    assert.equal(await page.locator('#driver-codex').isVisible(), false);
    await page.locator('details.model-advanced > summary').click();
    assert.equal(await page.locator('#driver-codex').isVisible(), true);
    assert.equal(await page.locator('#helper-limit-claude').isVisible(), true);
    assert.equal(await page.getByText('Extra Codex models').count(), 1, 'extra models follow the runtime switch');
    assert.deepEqual(await page.locator('.model-extra-actions button').allTextContents(), ['Find new', 'Add ID']);
    assert.equal(await page.locator('details.model-advanced select:not([id^="driver-"])').count(), 0, 'no second runtime picker');
    await page.locator('details.model-advanced > summary').click();
    await page.locator('.model-runtime-switch [role="tab"]', { hasText: 'Claude' }).click();
    // 4. Model per part: groups in two balanced columns, a legend naming each
    //    tier's model, the same tier words, the writer row.
    assert.deepEqual(await page.locator('.model-part-list .model-part-group-head').allTextContents(), ['Threads', 'Started from', 'Checks', 'Other']);
    const cols = await page.locator('.model-part-list > div').evaluateAll(es => es.map(e => ({ left: Math.round(e.getBoundingClientRect().left), rows: e.querySelectorAll('select').length })));
    assert.ok(cols.length === 2 && cols[1].left > cols[0].left, 'two columns side by side at 760px: ' + JSON.stringify(cols));
    assert.ok(Math.abs(cols[0].rows - cols[1].rows) <= 3, 'columns hold about as many rows: ' + JSON.stringify(cols));
    assert.ok((await page.locator('#panel').textContent()).includes('Economy: Claude Haiku 5.5.'), 'legend names each tier\'s model');
    assert.ok(!(await page.locator('#panel').textContent()).includes('Same as strong.'), 'legend names a model, not a menu word');
    // Every tab's rows share one label column: the select starts where a Model per part select does.
    const selLeft = async sel => Math.round(await page.locator(sel).evaluate(e => e.getBoundingClientRect().left));
    const colLeft = await selLeft('#model-part-plan');
    assert.equal(await selLeft('select[aria-label="Claude mid model"]'), colLeft, 'Models card lines up with Model per part');
    assert.deepEqual((await options(page, '#model-part-plan')).map(o => o.text), ['Strong', 'Economy', 'Auto']);
    assert.deepEqual((await options(page, '#model-part-visual-verifier')).map(o => o.text), ['Same as thread', 'Economy']);
    assert.equal(await selected(page, '#model-part-canvas'), 'Same as its mode');
    await page.locator('#model-part-plan').selectOption('auto');
    assert.ok(await saved(page, p => JSON.stringify(p) === JSON.stringify({ modelPolicy: { plan: 'auto' } })));
    assert.equal(await selected(page, '#model-part-writer'), 'Economy');
    await page.locator('#model-part-writer').selectOption('default');
    assert.ok(await saved(page, p => JSON.stringify(p) === JSON.stringify({ contractWriterModel: 'inherit' })));
    assert.equal(await selected(page, '#model-part-writer'), 'Orchestrator model');
    await noOverflow(page, '760px');
    if (shots) await page.screenshot({ path: path.join(shots, 'settings-models-760.png'), fullPage: true });
    // 5. Typed judgment: named judges, the visual ones dim while visual checks are off.
    await page.locator('.ctxcost-subtabs [role="tab"]', { hasText: 'Typed judgment' }).click();
    assert.equal(await page.getByText('Use typed judgment for text checks').count(), 1);
    assert.equal(await page.locator('#model-part-plan').count(), 0, 'models leave with their tab');
    const judgeLabels = await page.locator('#panel label.workflow-default-provider-label').allTextContents();
    assert.ok(['Text judge', 'Visual judge', 'Visual mode'].every(l => judgeLabels.includes(l)), 'judges are named: ' + judgeLabels);
    assert.equal(await page.locator('#typed-judge-text').isDisabled(), false, 'text judge on while text checks are on');
    assert.equal(await page.locator('#typed-judge-image').isDisabled(), true, 'visual judge dims while visual checks are off');
    assert.equal(await page.locator('#typed-judge-mode').isDisabled(), true);
    assert.equal(await selLeft('#typed-judge-text'), colLeft, 'judge rows line up with the Models tab');
    await noOverflow(page, '760px, Typed judgment');
    await new Promise(r => setTimeout(r, 300));
    if (shots) await page.screenshot({ path: path.join(shots, 'settings-judge-760.png'), fullPage: true });
    // 6. Context: summary model, then compaction; "Compact at" reads 400k and
    //    dims with the option after it while automatic compaction is off.
    await page.locator('.ctxcost-subtabs [role="tab"]', { hasText: 'Context' }).click();
    assert.equal(await selected(page, '#context-summary-model'), 'Economy');
    await page.locator('#context-summary-model').selectOption('default');
    assert.ok(await saved(page, p => JSON.stringify(p) === JSON.stringify({ summaryModel: 'inherit' })));
    assert.equal(await page.getByText('Compact long conversations automatically').count(), 1);
    assert.equal(await selected(page, '#context-threshold'), '400k tokens');
    assert.equal(await selLeft('#context-threshold'), colLeft, 'Context rows line up with the Models tab');
    assert.equal(await selLeft('#context-summary-model'), colLeft);
    assert.equal(await page.locator('#context-threshold').isDisabled(), true, 'Compact at dims while compaction is off');
    const cont = page.locator('label', { hasText: 'Continue after automatic compaction' }).locator('input');
    assert.equal(await cont.isDisabled(), true);
    await page.locator('label', { hasText: 'Compact long conversations automatically' }).locator('input').click();   // controlled: it turns on with the save reply
    assert.ok(await saved(page, p => p.autoCompact === true));
    assert.equal(await page.locator('#context-threshold').isDisabled(), false, 'Compact at turns on with compaction');
    assert.equal(await cont.isDisabled(), false);
    await noOverflow(page, '760px, Context');
    await new Promise(r => setTimeout(r, 300));
    if (shots) await page.screenshot({ path: path.join(shots, 'settings-context-760.png'), fullPage: true });
    assert.deepEqual(errors, []);
    await page.close();
    // 7. Narrow panel, judge off: Auto cannot be picked, the Auto row is explained, everything fits.
    config = { ...config, jevJudge: false, typedJudgeVisual: false };
    const narrow = await open(browser, 340);
    const auto = (await options(narrow.page, '#model-part-normal')).find(o => o.value === 'auto');
    assert.ok(auto.disabled && auto.text === 'Auto (needs judge)', 'Auto needs typed judgment: ' + JSON.stringify(auto));
    assert.ok((await narrow.page.locator('#panel').textContent()).includes('Auto rows run on the strong model'), 'Auto rows explained while the judge is off');
    await noOverflow(narrow.page, '340px');
    const strongH = await narrow.page.locator('[aria-label="Claude strong model"]').evaluate(e => e.getBoundingClientRect().height);
    assert.ok(strongH < 36, 'the strong model name stays on one line: ' + strongH);   // one line is about 27px, two about 45
    await narrow.page.locator('details.model-advanced > summary').click();
    await noOverflow(narrow.page, '340px, Advanced open');
    await new Promise(r => setTimeout(r, 300));
    if (shots) await narrow.page.screenshot({ path: path.join(shots, 'settings-models-340.png'), fullPage: true });
    assert.deepEqual(narrow.errors, []);
    console.log('PASS test-model-policy-settings');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
