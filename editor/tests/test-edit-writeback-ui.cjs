/* Edit mode, real UI: a save writes an edit of plain markup into the page,
   keeps an edit of script-rendered markup as a replay op, tells the user so,
   and the agent button hands the kept edits to an agent.
   SHOTS=<dir> also writes screenshots. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';

let source = '<!doctype html><html><head><style>body{font:16px Arial;margin:0;padding:40px;background:#f4f4f2}'
  + '.box{width:220px;padding:10px;margin-top:12px;background:#fff}</style></head>'
  + '<body><h1 id="title">Orders</h1><div class="box" id="box">Box text</div><div id="app"></div>'
  + '<script>var late=document.createElement("div");late.className="box";late.id="late";late.textContent="Rendered late";document.getElementById("app").append(late);</script>'
  + '</body></html>';
const hash = (value = source) => crypto.createHash('sha256').update(value).digest('hex').slice(0, 16);
const saves = [];
const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://fixture');
  const body = async () => { let d = ''; for await (const b of req) d += b; return JSON.parse(d); };
  if (u.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (u.pathname === '/__edit_source') return res.end(JSON.stringify({ html: source, version: hash() }));
    if (u.pathname === '/__edit_components') return res.end(JSON.stringify({ definitions: [], version: 'initial' }));
    if (u.pathname === '/__html_save') { const b = await body(); saves.push(b); source = b.html; return res.end(JSON.stringify({ ok: true, version: hash() })); }
    return res.end('{}');
  }
  res.setHeader('content-type', 'text/html');
  if (u.pathname === '/source/demo/index.html') return res.end(source.replace('<head>', '<head><meta name="woven-source-revision" content="' + hash() + '">'));
  res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.on('pageerror', e => console.error(e.message));
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, name) });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; window.__prompts = []; });
    let app = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
    const mount = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(mount), 'the app mount line is where the harness expects it');
    app = app.replace(mount, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ZoomOverlay} filePath="source/demo/index.html" branch="demo" data=${{nodes:[],edges:[]}} setData=${()=>{}} onClose=${()=>{}} onStartChatWithPrompt=${async (p) => { window.__prompts.push(p); }}/><${DialogHost}/><//>`);');
    await page.addScriptTag({ content: app });
    await page.waitForFunction(() => document.querySelector('.zoom-overlay iframe')?.contentDocument?.querySelector('meta[name="woven-authoring"]'));
    const frame = page.frameLocator('.zoom-overlay iframe').first();
    const panel = page.locator('.zoom-inspector-panel');
    const shot = async name => { if (shots) await page.screenshot({ path: path.join(shots, name + '.png') }); };
    const commit = async (label, value) => { const f = panel.getByLabel(label, { exact: true }); await f.fill(value); await f.press('Enter'); };
    const clean = () => page.waitForFunction(() => !WovenEdit.state(document.querySelector('.zoom-overlay iframe').contentDocument).dirty);
    const agent = page.locator('.zoom-tool[aria-label="Save + agent"], .zoom-tool[aria-label="Commit with agent"]');

    // 1. An edit of plain markup: the save writes it into the page.
    await frame.locator('#box').click();
    await panel.waitFor();
    await commit('Padding', '24px');
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await clean();
    await page.waitForFunction(() => /^Saved/.test(document.querySelector('.zoom-toast')?.innerText || ''));
    assert.ok(source.includes('<div class="box" id="box" style="padding: 24px;">Box text</div>'), 'the style is on the element in the file');
    assert.ok(!source.includes('data-th-patch'), 'no replay block is written');
    assert.equal((await page.locator('.zoom-toast').innerText()).trim(), 'Saved 1 file.');
    assert.equal(await agent.getAttribute('data-disabled'), 'true', 'nothing is held: the agent button stays off');
    await shot('1-written');

    // 2. An edit of markup a script renders: the save keeps it as a replay op
    //    and says what to do about it.
    await page.keyboard.press('Escape');
    await frame.locator('#late').click();
    await commit('Padding', '32px');
    const lastOp = await page.evaluate(() => WovenEdit.state(document.querySelector('.zoom-overlay iframe').contentDocument).history.at(-1).op);
    assert.equal(lastOp.selector, '#late', 'the second edit is on the script-rendered element');
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await clean();
    await page.waitForFunction(() => /replays on load/.test(document.querySelector('.zoom-toast')?.innerText || ''));
    const toast = (await page.locator('.zoom-toast').innerText()).trim();
    assert.equal(toast, 'Saved 1 file. 1 edit replays on load and can flash. When the design is final, ask the AI to commit it.');
    assert.ok(source.includes('woven-held-edits') && source.includes('data-th-patch'), 'the kept edit is in the replay block, with its note');
    assert.ok(source.includes('style="padding: 24px;"'), 'the first edit stays in the markup');
    assert.equal(await agent.getAttribute('aria-label'), 'Commit with agent');
    assert.equal(await agent.getAttribute('data-disabled'), 'false');
    assert.equal((await agent.locator('.zoom-tool-badge').innerText()).trim(), '1', 'the button counts the kept edits');
    await agent.hover();
    await shot('2-held');

    // 3. The button hands only the kept edit to an agent.
    await agent.click();
    await page.waitForFunction(() => window.__prompts.length === 1);
    const prompt = await page.evaluate(() => window.__prompts[0]);
    assert.ok(prompt.includes('`source/demo/index.html`') && prompt.includes('"padding":"32px"'), 'the brief lists the kept edit');
    assert.ok(!prompt.includes('24px'), 'an edit already in the markup is not in the brief');

    console.log('edit write-back ui: ok');
  } finally { await browser.close(); server.close(); }
})().catch(err => { console.error(err); process.exit(1); });
