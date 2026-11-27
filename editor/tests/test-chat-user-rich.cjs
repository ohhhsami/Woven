/* A sent message with block markdown (an agent reply copied and sent back,
   a list, a table) renders through the reply's own Markdown, so it reads the
   way the agent laid it out: same headings, lists, tables and code blocks, in
   a light bubble the reply's styles read on. Plain typed text keeps the
   inline accent bubble, and point numbers still badge inside block content.
   Set SHOTS=<dir> to save screenshots (light and dark). */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  if (req.method !== 'GET' || u.pathname.startsWith('/__')) { res.setHeader('content-type', 'application/json'); return res.end('{}'); }
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const REPLY = '## Next steps\n\nThe header needs **two** fixes:\n\n- Move the `logo` left\n- Drop the second nav row\n\n'
  + '| Part | State |\n| --- | --- |\n| Header | open |\n| Footer | done |\n\n```css\n.topbar { gap: 8px; }\n```\n\n> Check the footer after.';
const POINTED = '<pointed-targets>\n[1] canvas node n1 ("Hero", frame)\n</pointed-targets>\n\n';
const HARNESS = `
function ChatTestHarness() {
  const reply = ${JSON.stringify(REPLY)};
  return html\`<div className="chat-body" style=\${{ width: '460px', display: 'flex', flexDirection: 'column', gap: '8px', padding: '8px' }}>
    <\${ChatBlock} block=\${{ kind: 'text', text: reply, key: 't1', seq: 1 }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
    <\${ChatBlock} block=\${{ kind: 'text', text: '## Streaming **reply**', key: 't2', seq: 5, complete: false }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
    <\${ChatBlock} block=\${{ kind: 'text', text: '## Completed **reply**', key: 't3', seq: 6, complete: true }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
    <\${ChatBlock} block=\${{ kind: 'user_message', data: { text: reply }, seq: 2 }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
    <\${ChatBlock} block=\${{ kind: 'user_message', data: { text: 'Looks **good**, ship it.\\nThen tell me.' }, seq: 3 }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
    <\${ChatBlock} block=\${{ kind: 'user_message', data: { text: ${JSON.stringify(POINTED)} + 'Fix these:\\n- the header [1]\\n- the footer' }, seq: 4 }} runId="run1" answers=\${{}} onAnswered=\${() => {}} processEnded=\${false}/>
  </div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 900, height: 1000 } }); const errors = [];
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
    await page.locator('.chat-bubble-user').nth(2).waitFor();

    const r = await page.evaluate(() => {
      const reply = document.querySelector('.chat-text > .md');
      const [pasted, plain, pointed] = document.querySelectorAll('.chat-bubble-user');
      const streaming = document.querySelector('[data-chat-seq="5"]');
      const completed = document.querySelector('[data-chat-seq="6"]');
      const shape = (el) => el ? [...el.children].map(c => c.tagName + (c.className ? '.' + String(c.className).split(' ')[0] : '')) : [];
      const cs = (el) => el ? getComputedStyle(el) : null;
      const bodyBg = getComputedStyle(document.body).backgroundColor;
      return {
        replyShape: shape(reply),
        pastedShape: shape(pasted.querySelector(':scope > .md')),
        pastedRich: pasted.classList.contains('is-rich'),
        replyColor: cs(reply).color,
        pastedColor: cs(pasted.querySelector('.md')).color,
        pastedBg: cs(pasted).backgroundColor,
        pastedWidth: pasted.getBoundingClientRect().width,
        bodyWidth: document.querySelector('.chat-body').getBoundingClientRect().width,
        replyCode: cs(reply.querySelector('.md-code')).color,
        pastedCode: cs(pasted.querySelector('.md-code')).color,
        replyTh: cs(reply.querySelector('.md-table th')).backgroundColor,
        pastedTh: cs(pasted.querySelector('.md-table th')).backgroundColor,
        plainRich: plain.classList.contains('is-rich'),
        plainInline: !!plain.querySelector(':scope > .md-inline') && !plain.querySelector('.md'),
        plainBg: cs(plain).backgroundColor,
        plainText: plain.innerText,
        pointedRich: pointed.classList.contains('is-rich'),
        pointedBadge: !!pointed.querySelector('li .wf-point-num'),
        pointedRaw: pointed.innerText.includes('[1]') && !pointed.querySelector('.wf-point-num'),
        pointedPreamble: pointed.innerText.includes('pointed-targets'),
        bodyBg,
        streamingIsLiteral: !!streaming.querySelector('.chat-plain-text') && !streaming.querySelector('.md'),
        completedIsRich: !!completed.querySelector('.md-h'),
      };
    });
    console.log(JSON.stringify(r, null, 1));
    assert.ok(r.pastedRich, 'pasted reply bubble is rich');
    assert.deepEqual(r.pastedShape, r.replyShape, 'pasted reply renders the same blocks as the reply');
    assert.ok(r.replyShape.includes('H2.md-h') && r.replyShape.includes('UL.md-list') && r.replyShape.includes('DIV.md-table-wrap') && r.replyShape.includes('PRE.md-pre'), 'reply has heading, list, table, code');
    assert.equal(r.pastedColor, r.replyColor, 'text color matches the reply');
    assert.equal(r.pastedCode, r.replyCode, 'inline code matches the reply');
    assert.equal(r.pastedTh, r.replyTh, 'table header matches the reply');
    assert.notEqual(r.pastedBg, r.plainBg, 'rich bubble drops the solid accent fill');
    assert.ok(r.pastedWidth > r.bodyWidth * 0.8, 'a table takes the row like a reply');
    assert.ok(!r.plainRich && r.plainInline, 'plain typed text keeps the inline bubble');
    assert.ok(r.plainText.includes('good') && r.plainText.includes('\n'), 'plain text keeps its line break');
    assert.ok(r.pointedRich && r.pointedBadge && !r.pointedRaw, 'point number badges inside a list item');
    assert.ok(!r.pointedPreamble, 'pointed-targets block stays hidden');
    assert.ok(r.streamingIsLiteral, 'streaming assistant text is shown as ordinary text');
    assert.ok(r.completedIsRich, 'completed assistant text receives Markdown rendering');
    if (shots) {
      await page.waitForTimeout(300);
      await page.locator('.chat-body').screenshot({ path: path.join(shots, 'rich-light.png') });
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await page.waitForTimeout(300);
      await page.locator('.chat-body').screenshot({ path: path.join(shots, 'rich-dark.png') });
    }
    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - sent messages with block markdown render like the reply');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
