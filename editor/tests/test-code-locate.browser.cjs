/* Code panel locate: picking an element with the source panel open lands on the
   line that renders THAT element. Fixture files are in memory; no daemon. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.resolve(__dirname, '../..');

// A page whose short cell text also appears in prose above the table, whose
// rows repeat the same "-" and "Edit", with a container a script fills, and a
// stylesheet listed before that script.
const PAGE = `<!doctype html>
<html><head><link rel="stylesheet" href="codes.css"></head>
<body>
<main id="main">
  <p class="lede">Codes ABC and DEF replace the old flat list. Edit them below.</p>
  <table class="table"><tbody id="liveRows"></tbody></table>
  <table class="table">
    <tbody>
      <tr><td>A1</td><td class="cell-key">ABC</td><td>-</td><td><a class="link" href="#">Edit</a></td></tr>
      <tr><td>A1</td><td class="cell-key">DEF</td><td>-</td><td><a class="link" href="#">Edit</a></td></tr>
      <tr><td>B2</td><td class="cell-key">GHI &amp; co</td><td>-</td><td><a class="link" href="#">Edit</a></td></tr>
    </tbody>
  </table>
  <svg viewBox="0 0 10 10"><path d="M0 0"/><circle class="dot" r="1"/></svg>
</main>
<script src="rows.js"></script>
</body></html>
`;
const ROWS = `const ROWS = [{ level: "A1", code: "XYZ" }];
const body = document.getElementById("liveRows");
for (const r of ROWS) {
  const tr = document.createElement("tr");
  tr.innerHTML = '<td>' + r.level + '</td><td class="cell-key">' + r.code + '</td><td>-</td><td><a class="link" href="#">Edit</a></td>';
  body.appendChild(tr);
}
// A stray link ahead of the tables: the live page now holds more matching
// elements than the source, so no whole-document count can line up.
const extra = document.createElement("a");
extra.className = "link"; extra.href = "#"; extra.textContent = "Edit";
document.getElementById("main").prepend(extra);
`;
const FILES = {
  'source/sample/index.html': '<!doctype html><p>Hub: ABC, DEF, GHI.</p><a href="codes.html">Codes</a>\n',
  'source/sample/codes.html': PAGE,
  'source/sample/codes.css': '.cell-key { font-weight: 600; }\n.link { color: teal; }\n',
  'source/sample/rows.js': ROWS,
};
const lineOf = (file, needle) => FILES[file].slice(0, FILES[file].indexOf(needle)).split('\n').length;

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://fixture');
  const rel = decodeURIComponent(url.pathname).replace(/^\//, '');
  if (url.pathname === '/fixture') return res.end('<!doctype html><div id="root"></div>');
  if (url.pathname === '/__list_files') {
    res.setHeader('Content-Type', 'application/json');
    return res.end(JSON.stringify({ files: Object.keys(FILES).map(p => ({ path: p })) }));
  }
  if (url.pathname.startsWith('/__')) { res.setHeader('Content-Type', 'application/json'); return res.end('{}'); }
  if (FILES[rel] != null) {
    res.setHeader('Content-Type', rel.endsWith('.js') ? 'text/javascript' : rel.endsWith('.css') ? 'text/css' : 'text/html');
    return res.end(FILES[rel]);
  }
  const file = path.resolve(root, '.' + url.pathname);
  if (!file.startsWith(root + '/') || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end(); }
  res.setHeader('Content-Type', ({ '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html' })[path.extname(file)] || 'application/octet-stream');
  res.end(fs.readFileSync(file));
});

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(base + '/fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ path: path.join(root, 'editor/styles.css') });
    for (const name of ['tools/_shared/node-controls.js', 'tools/_shared/interaction.js', 'edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js']) await page.addScriptTag({ path: path.join(root, 'editor', name) });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'sample' }, frames: [], entities: [], tokens: [], primitives: [] }; });
    let app = fs.readFileSync(path.join(root, 'editor/app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line still matches the harness');
    app = app.replace(boot, 'window.fixtureRoot = createRoot(document.getElementById("root"));');
    app += `
    function LocateFixture() {
      const [focus, setFocus] = useState(null);
      window.setLocate = setFocus;
      const node = useMemo(() => ({ id: 'proto', kind: 'prototype', prototype: 'sample', x: 0, y: 0, w: 400, h: 600 }), []);
      return html\`<div style=\${{ position: 'relative', width: '1200px', height: '800px' }}>
        <\${WorkflowCodePanel} node=\${node} zoom=\${1} focus=\${focus} onClose=\${() => {}}/>
      </div>\`;
    }
    fixtureRoot.render(html\`<\${LocateFixture}/>\`);
    `;
    await page.addScriptTag({ content: app });

    // The page under test, live, in a same-origin frame: rows.js has run.
    await page.evaluate(async () => {
      const f = document.createElement('iframe');
      f.style.cssText = 'position:fixed;left:0;top:0;width:600px;height:400px;opacity:0';
      document.body.appendChild(f);
      await new Promise(r => { f.onload = r; f.src = '/source/sample/codes.html'; });
      window.pageDoc = f.contentDocument;
    });

    // 1. Helpers against the page's own source.
    const helper = await page.evaluate((src) => {
      const d = window.pageDoc;
      const at = (el) => {
        const hit = thSourceNeedles(el).map(n => thLocateNeedle(src, n)).find(Boolean);
        if (!hit) return null;
        return hit.scripted ? hit : src.slice(0, hit.i).split('\n').length;
      };
      const tds = [...d.querySelectorAll('td')];
      const links = [...d.querySelectorAll('a.link')];
      return {
        def: at(tds.find(t => t.textContent === 'DEF')),
        ghi: at(tds.find(t => t.textContent === 'GHI & co')),
        dash3: at(tds.filter(t => t.textContent === '-').at(-1)),
        a12: at(tds.filter(t => t.textContent === 'A1')[2]),
        editDef: at(links.find(a => a.closest('tr') && a.closest('tr').textContent.includes('DEF'))),
        dot: at(d.querySelector('circle.dot')),
        live: at(tds.find(t => t.textContent === 'XYZ')),
        refs: thPageRefs('source/sample/codes.html', src),
      };
    }, PAGE);
    const P = 'source/sample/codes.html';
    assert.equal(helper.def, lineOf(P, '>DEF<'), 'a cell lands on its row, not the prose that names the same code first');
    assert.equal(helper.ghi, lineOf(P, '>GHI &amp; co<'), 'entity-encoded text still matches');
    assert.equal(helper.dash3, lineOf(P, '>GHI &amp; co<'), 'a repeated "-" lands on its own row');
    assert.equal(helper.a12, lineOf(P, '>DEF<'), 'the second static "A1" is the DEF row (the script row is not in this file)');
    assert.equal(helper.editDef, lineOf(P, '>DEF<'), 'a repeated link lands on its own row even though the live page holds extra copies');
    assert.equal(helper.dot, lineOf(P, '<circle'), 'an element after a self-closing svg child still resolves');
    assert.deepEqual(helper.live, { scripted: 'id="liveRows"' }, 'a script-filled container is reported, not matched to a static row');
    assert.deepEqual(helper.refs, ['source/sample/codes.css', 'source/sample/rows.js']);

    // 2. The mounted panel: right tab, highlight band on the right line.
    // Polls until the panel shows `want` (a previous pick's band stays up
    // while the next search runs), then returns what it last saw.
    const band = async (want) => {
      let seen = null;
      for (let t = 0; t < 50; t++) {
        seen = await page.evaluate(() => {
          const ta = document.querySelector('.workflow-code-panel-editor');
          const b = document.querySelector('.workflow-code-panel-hit');
          const tab = document.querySelector('.workflow-code-panel-tab.is-active');
          if (!ta || !b || b.style.display !== 'block' || !tab) return null;
          const cs = getComputedStyle(ta);
          const lineH = parseFloat(cs.lineHeight) || 18;
          return {
            tab: tab.textContent,
            line: Math.round((parseFloat(b.style.top) - (parseFloat(cs.paddingTop) || 0) + ta.scrollTop) / lineH) + 1,
          };
        });
        if (seen && seen.tab === want.tab && seen.line === want.line) return seen;
        await page.waitForTimeout(100);
      }
      return seen;
    };
    await page.waitForSelector('.workflow-code-panel-tab');
    const pick = (test, token) => page.evaluate(({ test, token }) => {
      const d = window.pageDoc;
      const el = eval(test);
      window.setLocate({ token, nodeId: 'proto', path: 'source/sample/codes.html', needles: thSourceNeedles(el) });
    }, { test, token });

    let want = { tab: 'codes.html', line: lineOf(P, '>DEF<') };
    await pick(`[...d.querySelectorAll('td')].find(t => t.textContent === 'DEF')`, 1);
    assert.deepEqual(await band(want), want, 'panel opens the page tab on the picked row');

    await page.evaluate(() => { document.querySelector('.workflow-code-panel-tab').click(); });   // index.html, as in the report
    want = { tab: 'codes.html', line: lineOf(P, '>GHI &amp; co<') };
    await pick(`[...d.querySelectorAll('td')].find(t => t.textContent === 'GHI & co')`, 2);
    assert.deepEqual(await band(want), want, 'an open index.html tab does not win over the page on show');

    want = { tab: 'rows.js', line: lineOf('source/sample/rows.js', '"XYZ"') };
    await pick(`[...d.querySelectorAll('td')].find(t => t.textContent === 'XYZ')`, 3);
    assert.deepEqual(await band(want), want, 'script-rendered text lands in the script, ahead of a class name in the stylesheet');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('code locate: ok');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(err => { console.error(err); process.exit(1); });
