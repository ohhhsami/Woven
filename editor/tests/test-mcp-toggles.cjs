/* MCP server toggles + the orchestrator "still loaded" note, against a local
   stub (no daemon, no model calls). MCP_FIXTURE=<json {mcp, orchestrators}>
   swaps in real endpoint output; SHOT_DIR=<dir> saves screenshots;
   APP_JS / STYLES_CSS test another copy of those files. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');

const fixture = process.env.MCP_FIXTURE ? JSON.parse(fs.readFileSync(process.env.MCP_FIXTURE, 'utf8')) : {
  mcp: {
    scope: 'project', disabledIds: ['claude_ai_Mail'],
    servers: [
      { id: 'claude_preview', label: 'Woven preview', wired: true, enabled: true,
        purpose: 'Drive a headless preview of the prototype: screenshots, clicks, console and network reads for visual checks.' },
      { id: 'chrome', label: 'Chrome DevTools', wired: true, enabled: true, purpose: 'Real browser for pages behind a login.' },
      { id: 'figma', label: 'Figma', wired: false, enabled: true, purpose: 'Design files.' },
    ],
    account: [
      { id: 'claude_ai_Mail', label: 'Mail', source: 'claude.ai', enabled: false },
      { id: 'claude_ai_Calendar', label: 'Calendar', source: 'claude.ai', enabled: true },
      { id: 'tracker', label: 'tracker', source: 'user', enabled: true },
    ],
  },
  orchestrators: { orchestrators: [
    { id: 'visual-orchestrator', label: 'Visual', tagline: 'Fills image slots', enabled: false,
      keptFor: ['Game experience'], dispatches: {} },
    { id: 'game-experience-orchestrator', label: 'Game experience', tagline: 'Games', enabled: true, dispatches: {} },
  ] },
};
const woven = fixture.mcp.servers.filter(s => s.wired);
const account = fixture.mcp.account;
const kept = fixture.orchestrators.orchestrators.find(o => !o.enabled && o.keptFor && o.keptFor.length);

const posts = [];
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://fixture');
  res.setHeader('content-type', 'application/json');
  if (req.method === 'POST') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', () => {
      posts.push({ path: url.pathname, query: url.search, body: JSON.parse(body || '{}') });
      res.end(url.pathname === '/__projects/new' ? '{"ok":true,"id":"sample-portal"}' : '{"ok":true}');
    });
    return;
  }
  if (url.pathname === '/__mcp_catalog') return res.end(JSON.stringify(fixture.mcp));
  if (url.pathname === '/__orchestrators') return res.end(JSON.stringify(fixture.orchestrators));
  if (url.pathname === '/__global_ds') return res.end('{"items":[]}');
  if (url.pathname.startsWith('/__')) return res.end('{}');
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});

const harness = `
function McpToggleHarness() {
  return html\`<div>
    <div id="toggles" style=\${{width:'var(--w)'}}><\${McpToggleList}/></div>
    <div id="card" style=\${{width:'var(--w)'}}>\${window.__keptCard
      ? html\`<\${OrchestratorCard} orchestrator=\${window.__keptCard} busy=\${false} onToggle=\${() => {}}/>\` : null}</div>
  </div>\`;
}`;

async function overflow(page, sel) {
  return page.evaluate((s) => [...document.querySelectorAll(s + ' *')]
    .filter(el => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX === 'visible'
      && el.clientWidth > 0 && !['nowrap'].includes(getComputedStyle(el).whiteSpace))
    .map(el => el.className || el.tagName), sel);
}

(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1100, height: 1000 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ body: '', contentType: 'text/css' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(process.env.STYLES_CSS || path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate((card) => {
      window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] };
      window.__keptCard = card || null;
    }, kept);
    for (const file of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, file) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot));
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${McpToggleHarness}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app + harness });

    // Two groups: Woven's wired servers (unwired catalog rows have no tools to
    // switch) and the user's own account servers.
    await page.locator('#toggles .onboarding-orch-row').first().waitFor();
    const groups = await page.locator('#toggles .mcp-toggle-group .orchestrator-section-title').allTextContents();
    assert.deepEqual(groups, account.length ? ['Woven', 'From your Claude account'] : ['Woven']);
    assert.equal(await page.locator('#toggles .onboarding-orch-row').count(), woven.length + account.length);
    const offRow = account.find(s => s.enabled === false);
    if (offRow) {
      assert.equal(await page.locator(`#toggles [aria-label="${offRow.label} - off"]`).getAttribute('aria-checked'), 'false');
    }

    // Switching one off posts the project-scoped toggle and flips at once.
    const first = woven[0];
    await page.locator(`#toggles [aria-label="${first.label} - on"]`).click();
    await page.waitForTimeout(150);
    const toggled = posts.find(p => p.path === '/__mcp_catalog/toggle');
    assert.ok(toggled, 'toggle posted');
    assert.equal(toggled.query, '?project=fixture');
    assert.deepEqual(toggled.body, { id: first.id, enabled: false });
    assert.equal(await page.locator(`#toggles [aria-label="${first.label} - off"]`).getAttribute('aria-checked'), 'false');

    // An off orchestrator an on one still dispatches says so.
    if (kept) {
      assert.equal((await page.locator('#card .orchestrator-card-kept').textContent()).trim(),
        'Still loaded for ' + kept.keptFor.join(', '));
    }

    // Layout: nothing spills sideways at a narrow and a wide panel width.
    for (const w of [360, 760]) {
      await page.evaluate((v) => document.documentElement.style.setProperty('--w', v + 'px'), w);
      await page.waitForTimeout(50);
      assert.deepEqual(await overflow(page, '#toggles'), [], 'no overflow at ' + w + 'px');
      if (process.env.SHOT_DIR) await page.locator('#toggles').screenshot({ path: path.join(process.env.SHOT_DIR, `toggles-${w}.png`) });
    }
    if (process.env.SHOT_DIR && kept) await page.locator('#card').screenshot({ path: path.join(process.env.SHOT_DIR, 'kept-card.png') });

    // New-project form: the MCP field starts from the workspace default and
    // the create POST carries the pick.
    await page.evaluate(() => {
      const host = document.createElement('div');
      host.id = 'wizard-host';
      document.body.append(host);
      createRoot(host).render(html`<${NewProjectWizard} workspaceProjects=${[]} onClose=${() => {}} onCreated=${() => {}}/>`);
    });
    const field = page.locator('[role="group"][aria-label="MCP servers"]');
    await field.waitFor();
    const allOn = [...woven, ...account].every(s => s.enabled !== false);
    const chips = await field.locator('.newproj-orch-chip').allTextContents();
    assert.equal(chips.length, allOn ? 1 : [...woven, ...account].filter(s => s.enabled !== false).length);
    if (process.env.SHOT_DIR) await page.locator('.newproj-card, form').first().screenshot({ path: path.join(process.env.SHOT_DIR, 'wizard.png') });
    // Keep exactly one server: clear the field, then add the first Woven one.
    while (await field.locator('.newproj-orch-chip-x').count()) await field.locator('.newproj-orch-chip-x').first().click();
    await field.locator('input[aria-label="Add MCP server"]').click();
    await page.locator('.newproj-orch-menu .newproj-orch-opt', { hasText: woven[0].label }).first().click();
    await field.locator('input[aria-label="Add MCP server"]').press('Escape');
    assert.deepEqual(await field.locator('.newproj-orch-chip').allTextContents(), [woven[0].label]);
    await page.locator('input').first().fill('sample portal');
    await page.locator('button[type="submit"]').click();
    await page.waitForTimeout(200);
    const created = posts.find(p => p.path === '/__projects/new');
    assert.ok(created, 'project created');
    assert.deepEqual(created.body.mcp, [woven[0].id]);
    assert.ok('orchestrators' in created.body);

    assert.deepEqual(errors, []);
    console.log('PASS: MCP toggles post per project, the new-project form sends its MCP pick, kept orchestrators say why');
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
