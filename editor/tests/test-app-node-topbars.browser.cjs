/* Audit every registered tool's floating top bar against the shared core bounds. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.resolve(__dirname, '../..');
const output = process.env.WOVEN_QA_OUTPUT || '/tmp/woven-topbar-audit';
const app = fs.readFileSync(path.join(root, 'editor/app.js'), 'utf8');
const registry = app.slice(app.indexOf('const APP_NODE_TOOLS = {'), app.indexOf('// Normalize a resolved asset input', app.indexOf('const APP_NODE_TOOLS = {')));
const tools = [...registry.matchAll(/tool:\s*"([^"]+)"/g)].map(match => match[1]);
const floating = tools.filter(tool => /data-float-panel="top"/.test(fs.readFileSync(path.join(root, tool), 'utf8')));
assert.equal(floating.length, 8, 'Review newly added floating top bars in this audit');
const server = http.createServer((req, res) => {
  const pathname = new URL(req.url, 'http://fixture').pathname;
  if (pathname === '/fixture') { res.setHeader('Content-Type', 'text/html'); return res.end('<!doctype html><body style="margin:0"><div id="host"></div></body>'); }
  const file = path.resolve(root, '.' + pathname);
  if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end(); }
  const ext = path.extname(file);
  res.setHeader('Content-Type', { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript' }[ext] || 'application/octet-stream');
  // Isolate layout from GPU, audio permissions, imports and asset generation.
  // The actual CSS and DOM remain intact. Hosted interaction suites test engines.
  const content = fs.readFileSync(file);
  res.end(ext === '.html' ? content.toString().replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '') : content);
});
(async () => {
  fs.mkdirSync(output, { recursive: true });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1200 }, reducedMotion: 'reduce' });
    for (const tool of floating) {
      await page.goto(base + '/fixture');
      await page.evaluate(url => {
        const frame = document.createElement('iframe'); frame.id = 'editor';
        frame.style.cssText = 'position:absolute;left:100px;top:100px;width:1500px;height:800px;border:0';
        frame.src = url; document.getElementById('host').append(frame);
      }, base + tool);
      const frame = page.frameLocator('#editor');
      await frame.locator('[data-float-panel="top"]').waitFor({ state: 'attached' });
      for (const width of [320, 560, 900]) {
        await page.locator('#editor').evaluate((el, width) => el.style.width = (width + 650) + 'px', width);
        const layout = await frame.locator('body').evaluate((body, width) => {
          body.classList.add('detached-panels', 'wn-hosted-outputs');
          const left = document.querySelector('[data-float-panel="left"]');
          const right = document.querySelector('[data-float-panel="right"]');
          const top = document.querySelector('[data-float-panel="top"]');
          const panelL = left ? left.offsetWidth + 8 : 0, panelR = right ? right.offsetWidth + 8 : 0;
          body.style.setProperty('--panel-l', panelL + 'px'); body.style.setProperty('--panel-r', panelR + 'px');
          // Match the host's iframe sizing contract.
          window.frameElement.style.width = (width + panelL + panelR) + 'px';
          body.style.setProperty('--panel-t', (top.offsetHeight + 38) + 'px');
          const core = document.getElementById('coreCanvas').getBoundingClientRect(), bar = top.getBoundingClientRect();
          return { core: { left: core.left, right: core.right, width: core.width }, bar: { left: bar.left, right: bar.right, width: bar.width }, panelL, panelR };
        }, width);
        assert.ok(Math.abs(layout.core.width - width) <= 1, tool + ' core width at ' + width);
        assert.ok(Math.abs(layout.bar.left - layout.core.left) <= 1, tool + ' toolbar left stays above middle node');
        assert.ok(Math.abs(layout.bar.right - layout.core.right) <= 1, tool + ' toolbar right stays above middle node');
        assert.ok(layout.bar.width < width + layout.panelL + layout.panelR, tool + ' toolbar excludes side panels');
        if (width === 560) await page.screenshot({ path: path.join(output, tool.split('/').at(-2) + '.png') });
      }
      console.log('PASS ' + tool.split('/').at(-2) + ': centered toolbar at 320, 560 and 900 px');
    }
    console.log('AUDIT: ' + tools.length + ' registered iframe app tools; ' + floating.length + ' floating top bars; ' + (tools.length - floating.length) + ' have internal controls or vertical tool rails. Native Vector, Composer and Formatted text use node-local toolbars; 3D editor has a vertical rail.');
  } finally { await browser.close(); server.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; server.close(); });
