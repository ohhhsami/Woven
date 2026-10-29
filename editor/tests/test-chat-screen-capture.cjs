/* Screen capture in the chat, against an isolated fixture (two ChatDrawers,
   a stub of the daemon's /__screen_capture feed and claim, no daemon). The
   "+" menu has a Screen capture switch; flipping it keeps the menu open,
   lights the "+", persists in the settings blob and starts the feed. A
   screenshot the feed reports is claimed once and lands as an image pill in
   the composer the user last worked in, and only there. A claim another tab
   won (410) attaches nothing; when another tab is the owner this one waits
   before claiming. A feed error shows in the switch row and in the composer.
   Turning the switch off tells the daemon to stop and the feed goes quiet.
   The hint says the capture rides on the Mac's screenshot-to-clipboard
   shortcut and names its keys; its link opens a how-to with a drawn copy of
   the Screenshots settings.
   Set SHOTS=<dir> to save screenshots. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const shots = process.env.SHOTS || '';
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');
const HISTORY = [
  { seq: 0, type: 'user_message', data: { text: 'Make the header bigger.' } },
  { seq: 1, type: 'agent', data: { type: 'text_delta', delta: 'Done, the header is 64px now.' } },
];

// The stub feed: captures the test pushes, held until claimed.
const feed = { seq: 0, held: [], waiters: [], polls: 0, claims: [], stops: 0, error: '', takenElsewhere: new Set(), shortcut: '⌃⇧⌘4', fixedPath: '' };
function push() {
  const c = { id: 'c' + (feed.seq + 1), seq: ++feed.seq, at: Date.now() / 1000, size: PNG.length };
  feed.held.push(c);
  feed.waiters.splice(0).forEach(fn => fn());
  return c;
}
const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  const json = (code, body) => { res.statusCode = code; res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(body)); };
  if (u.pathname === '/__screen_capture') {
    feed.polls++;
    const since = Number(u.searchParams.get('since') || 0);
    const reply = () => json(200, { ok: true, boot: 'b1', seq: feed.seq, captures: feed.held.filter(c => c.seq > since), watching: !feed.error, error: feed.error });
    if (feed.error || feed.held.some(c => c.seq > since)) return reply();
    const t = setTimeout(() => { feed.waiters = feed.waiters.filter(w => w !== go); reply(); }, 800);
    const go = () => { clearTimeout(t); reply(); };
    feed.waiters.push(go);
    return;
  }
  if (u.pathname === '/__screen_capture/shortcut') return json(200, { ok: true, shortcut: feed.shortcut });
  if (req.method !== 'GET') {
    req.resume();
    req.on('end', () => {
      if (u.pathname === '/__screen_capture/claim') {
        const id = u.searchParams.get('id');
        feed.claims.push({ id, at: Date.now() });
        const i = feed.held.findIndex(c => c.id === id);
        if (i < 0 || feed.takenElsewhere.has(id)) return json(410, { error: 'screenshot already taken or expired' });
        feed.held.splice(i, 1);
        return json(200, { ok: true, path: feed.fixedPath || ('attachments/' + id + '-screenshot.png'), mime: 'image/png', size: PNG.length });
      }
      if (u.pathname === '/__screen_capture/stop') { feed.stops++; feed.held = []; }
      json(200, { ok: true });
    });
    return;
  }
  if (u.pathname.startsWith('/attachments/')) { res.setHeader('content-type', 'image/png'); return res.end(PNG); }
  if (u.pathname === '/__chat') return json(200, { events: HISTORY });
  if (u.pathname.startsWith('/__')) return json(200, {});
  res.setHeader('content-type', 'text/html'); res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
});
const HARNESS = `
function ChatCaptureHarness() {
  const [a] = useState(() => ({ runId: 'runA', title: 'Chat A', historical: true }));
  const [b] = useState(() => ({ runId: 'runB', title: 'Chat B', historical: true }));
  const drawer = (run, id) => html\`<div id=\${id} style=\${{ width: '460px', height: '900px', display: 'flex', flexDirection: 'column' }}>
    <\${ChatDrawer} run=\${run} variant="tile" embedded=\${true}
      onClose=\${() => {}} onStop=\${() => {}} onStartNewChat=\${async () => run}/>
  </div>\`;
  return html\`<div style=\${{ display: 'flex', gap: '20px' }}>\${drawer(a, 'chatA')}\${drawer(b, 'chatB')}</div>\`;
}`;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1000, height: 950 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => { errors.push(e.message); console.error(e.message); });
    await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ status: 200, contentType: 'text/css', body: '' }));
    // The switch only exists on a Mac; headless Linux/CI reports another platform.
    await page.addInitScript(() => { Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' }); });
    await page.goto('http://127.0.0.1:' + server.address().port + '/?project=fixture');
    for (const url of ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js']) await page.addScriptTag({ url });
    await page.addStyleTag({ content: fs.readFileSync(path.join(root, 'styles.css'), 'utf8') });
    await page.evaluate(() => { window.EDITOR_DATA = { meta: { project: 'Fixture', prototype: 'demo' }, frames: [], entities: [], tokens: [], primitives: [], library: [] }; });
    for (const name of ['edit-engine.js', 'edit-components.js', 'edit-controls.js', 'context-policy.js', 'kinds/logic_nodes.js', 'points.js', 'caretaker.js']) await page.addScriptTag({ path: path.join(root, name) });
    let app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8');
    const boot = 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);';
    assert.ok(app.includes(boot), 'app.js boot line found');
    app = app.replace(boot, 'createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${ChatCaptureHarness}/><${DialogHost}/><//>`);') + HARNESS;
    await page.addScriptTag({ content: app });
    await page.locator('#chatB [data-chat-seq="1"]').waitFor();
    const shot = async name => { if (shots) { await page.waitForTimeout(200); await page.screenshot({ path: path.join(shots, name + '.png') }); } };
    const pills = id => page.locator(`#${id} .chat-composer-attachments .chat-composer-attachment.is-image`);
    const trigger = id => page.locator(`#${id} .composer-add-trigger`);
    const row = page.locator('.composer-add-menu .composer-capture-row');
    const waitFor = async (fn, what, ms = 4000) => {
      const end = Date.now() + ms;
      while (Date.now() < end) { if (await fn()) return; await page.waitForTimeout(50); }
      console.error('feed', JSON.stringify({ polls: feed.polls, claims: feed.claims.map(c => c.id), held: feed.held.length }));
      assert.fail('timed out waiting for ' + what);
    };

    // 1. Off by default: the row is there, the switch is off, no feed runs.
    await trigger('chatA').click();
    await row.waitFor();
    assert.equal(await row.getAttribute('aria-checked'), 'false');
    assert.equal(await row.locator('.perm-item-label').textContent(), 'Screen capture');
    assert.match(await row.locator('.perm-item-hint').textContent(), /Uses your Mac's screenshot-to-clipboard shortcut, ⌃⇧⌘4\./);
    assert.equal(await row.locator('.composer-capture-how').textContent(), 'Change shortcut');
    assert.equal(await trigger('chatA').getAttribute('data-capture'), 'false');
    await page.waitForTimeout(300);
    assert.equal(feed.polls, 0, 'no feed while the switch is off');

    // 2. On: the menu stays open, the "+" lights in BOTH composers, the
    //    setting persists and the feed starts.
    await row.locator('.perm-item-label').click();
    assert.equal(await row.getAttribute('aria-checked'), 'true');
    assert.ok(await row.isVisible(), 'menu stays open after the switch');
    await shot('menu-on');
    for (const id of ['chatA', 'chatB']) {
      assert.equal(await trigger(id).getAttribute('data-capture'), 'true', id + ' lit');
      assert.match(await trigger(id).getAttribute('title'), / - screen capture on$/);
    }
    assert.equal(await page.evaluate(() => JSON.parse(localStorage.getItem('th.editor.settings.v1')).screenCapture), true);
    await waitFor(() => feed.polls > 0, 'the feed to start');
    await page.keyboard.press('Escape');

    // 3. A screenshot lands as one pill in the composer last worked in (B).
    await page.locator('#chatB .chat-composer-input').click();
    const c1 = push();
    await waitFor(async () => (await pills('chatB').count()) === 1, 'the pill in chat B');
    assert.equal(await pills('chatB').first().locator('.chat-composer-attachment-name').textContent(), 'Screenshot');
    assert.equal(await pills('chatA').count(), 0, 'chat A got nothing');
    assert.deepEqual(feed.claims.map(c => c.id), [c1.id], 'claimed once');
    await shot('pill-b');

    // 4. Working in A moves the next screenshot there.
    await page.locator('#chatA .chat-composer-input').click();
    push();
    await waitFor(async () => (await pills('chatA').count()) === 1, 'the pill in chat A');
    assert.equal(await pills('chatB').count(), 1, 'chat B unchanged');

    // 5. A claim another tab won attaches nothing.
    const c3 = push(); feed.takenElsewhere.add(c3.id);
    await waitFor(() => feed.claims.some(c => c.id === c3.id), 'the lost claim');
    await page.waitForTimeout(200);
    assert.equal(await pills('chatA').count(), 1, 'nothing attached for a lost claim');

    // 6. Another tab is the owner: this one claims only after the grace period.
    await page.evaluate(() => localStorage.setItem('th.screenCapture.owner', 'another-tab'));
    const pushedAt = Date.now();
    const c4 = push();
    await waitFor(async () => (await pills('chatA').count()) === 2, 'the delayed pill', 5000);
    const claimAt = feed.claims.find(c => c.id === c4.id).at;
    assert.ok(claimAt - pushedAt >= 1200, 'waited for the owner tab: ' + (claimAt - pushedAt) + 'ms');
    // Focusing this tab makes it the owner again.
    await page.locator('#chatA .chat-composer-input').click();
    assert.notEqual(await page.evaluate(() => localStorage.getItem('th.screenCapture.owner')), 'another-tab');

    // 6b. The same picture claimed twice (the daemon stores identical bytes
    //     once, so both claims return one path) stays one pill.
    feed.fixedPath = 'attachments/same-screenshot.png';
    const c5 = push();
    await waitFor(async () => (await pills('chatA').count()) === 3, 'the first copy');
    const c6 = push();
    await waitFor(() => feed.claims.some(c => c.id === c6.id), 'the repeat claim');
    await page.waitForTimeout(300);
    assert.equal(await pills('chatA').count(), 3, 'a repeat of the same picture adds no pill');
    feed.fixedPath = '';

    // 7. A feed error shows in the switch row and in the composer.
    feed.error = 'the clipboard watcher stopped';
    feed.waiters.splice(0).forEach(fn => fn());
    await waitFor(async () => /clipboard watcher stopped/.test(await page.locator('#chatA .chat-composer').textContent()), 'the composer error');
    await trigger('chatA').click();
    await row.waitFor();
    assert.equal(await row.locator('.perm-item-hint').getAttribute('data-error'), 'true');
    // An error is a state, not a choice: the switch and the lit "+" stay on.
    assert.equal(await row.getAttribute('aria-checked'), 'true');
    for (const id of ['chatA', 'chatB']) assert.equal(await trigger(id).getAttribute('data-capture'), 'true', id + ' still lit');
    await page.mouse.move(5, 940);   // the click left the pointer on A's "+": hover paints over the tint
    const tint = await trigger('chatA').evaluate(el => getComputedStyle(el).color);
    assert.equal(tint, await trigger('chatB').evaluate(el => getComputedStyle(el).color), 'both "+" share the lit colour: ' + tint);
    assert.match(await row.locator('.perm-item-hint').textContent(), /Screen capture stopped: the clipboard watcher stopped/);
    assert.equal(await row.locator('.perm-item-hint').evaluate(el => getComputedStyle(el).color),
      await page.evaluate(() => { const s = document.createElement('span'); s.style.color = 'var(--danger)'; document.body.appendChild(s); const c = getComputedStyle(s).color; s.remove(); return c; }));
    await shot('error');
    feed.error = '';

    // 8. Off: the daemon is told to stop, the "+" goes dark, the feed goes quiet.
    await row.locator('.perm-item-label').click();
    assert.equal(await row.getAttribute('aria-checked'), 'false');
    await waitFor(() => feed.stops === 1, 'the stop POST');
    assert.equal(await trigger('chatB').getAttribute('data-capture'), 'false');
    await page.waitForTimeout(300);
    const quiet = feed.polls;
    await page.waitForTimeout(1500);
    assert.equal(feed.polls, quiet, 'no polls after the switch is off');
    await page.keyboard.press('Escape');

    // 9. The hint names the keys bound in System Settings, re-read on open,
    //    and says where to turn the shortcut on when it is off.
    feed.shortcut = '⇧⌘2';
    await trigger('chatA').click();
    await waitFor(async () => /shortcut, ⇧⌘2\. Press it anywhere/.test(await row.locator('.perm-item-hint').textContent()), 'the custom shortcut');

    // 10. "Change shortcut" closes the menu, leaves the switch alone and opens
    //     the how-to: steps plus the drawn Screenshots settings, with the
    //     clipboard row outlined and showing the current keys. Done closes it.
    const dialog = page.locator('.modal[role="alertdialog"]');
    await row.locator('.composer-capture-how').click();
    await dialog.waitFor();
    assert.equal(await row.count(), 0, 'menu closed');
    assert.equal(await dialog.locator('.modal-title').textContent(), 'Change the screenshot shortcut');
    assert.match(await dialog.locator('.capture-help-steps').textContent(), /Keyboard Shortcuts….*Screenshots/);
    const ours = dialog.locator('.capture-help-row[data-ours="true"]');
    assert.equal(await ours.locator('.capture-help-label').textContent(), 'Copy picture of selected area to the clipboard');
    assert.equal(await ours.locator('.capture-help-keys').textContent(), '⇧⌘2');
    assert.equal(await ours.locator('.capture-help-check').getAttribute('data-on'), 'true');
    assert.equal(await dialog.locator('.capture-help-row').count(), 5);
    assert.equal(await dialog.locator('.capture-help-side-item[data-on="true"]').textContent(), 'Screenshots');
    const fit = await dialog.evaluate(el => {
      const over = [...el.querySelectorAll('.capture-help-shot *')].filter(n => n.scrollWidth > n.clientWidth + 1);
      const r = el.getBoundingClientRect();
      return { over: over.map(n => n.className), inView: r.right <= innerWidth && r.bottom <= innerHeight };
    });
    assert.deepEqual(fit, { over: [], inView: true }, 'the drawn settings fit the dialog');
    await shot('help');
    await dialog.locator('.modal-foot .tbtn-primary').click();
    await dialog.waitFor({ state: 'detached' });
    assert.equal(await page.evaluate(() => JSON.parse(localStorage.getItem('th.editor.settings.v1')).screenCapture), false, 'the link did not flip the switch');

    // 11. Keyboard: Space on the row flips the switch; Enter on the link opens
    //     the how-to without flipping it.
    await trigger('chatA').click();
    await row.focus();
    await page.keyboard.press(' ');
    assert.equal(await row.getAttribute('aria-checked'), 'true', 'Space flips it on');
    await page.keyboard.press(' ');
    assert.equal(await row.getAttribute('aria-checked'), 'false', 'Space flips it off');
    await row.locator('.composer-capture-how').focus();
    await page.keyboard.press('Enter');
    await dialog.waitFor();
    assert.equal(await page.evaluate(() => JSON.parse(localStorage.getItem('th.editor.settings.v1')).screenCapture), false, 'Enter on the link did not flip it');
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'detached' });

    // 12. Shortcut turned off: the hint says so and the link and the dialog
    //     say how to turn it on, with the row's box shown unticked.
    feed.shortcut = '';
    await trigger('chatA').click();
    await waitFor(async () => /which is turned off/.test(await row.locator('.perm-item-hint').textContent()), 'the turned-off hint');
    assert.equal(await row.locator('.composer-capture-how').textContent(), 'Turn it on');
    await row.locator('.composer-capture-how').click();
    await dialog.waitFor();
    assert.equal(await dialog.locator('.modal-title').textContent(), 'Turn on the screenshot shortcut');
    assert.equal(await ours.locator('.capture-help-check').getAttribute('data-on'), 'false');
    await shot('help-off');
    if (shots) {
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
      await shot('help-off-dark');
      await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'light'));
    }
    await page.keyboard.press('Escape');

    assert.deepEqual(errors, [], 'no page errors');
    console.log('ok - chat screen capture');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
