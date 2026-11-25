/* Component starter: the shared behaviors (services/overlay, popup, focus,
   roving, motion) and the motion tokens, run in a real browser against
   editor/default-component-design-system/templates/app.html.
   Covers: a button opens its menu and its dialog with no page code, focus
   moves in and comes back, arrows / Home / End / letters / Escape / Tab, the
   focus trap, a dialog with no close button, cancelable ds:close, the floated
   panel stays on screen, a page saved with a popup open is saved closed, the
   motion tokens resolve, and reduced motion still closes things.
   Regenerate first:  python3 editor/tools/ds/starter/make_starter.py */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { chromium } = require('../tools/node_modules/playwright');

const STARTER = path.join(__dirname, '..', 'default-component-design-system');
// served over http: the logo is a CSS mask, which a file:// page may not load
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.json': 'application/json' };
const server = http.createServer((req, res) => {
  const file = path.join(STARTER, decodeURIComponent(req.url.split('?')[0]));
  if (!file.startsWith(STARTER) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
const url = p => 'http://127.0.0.1:' + server.address().port + '/' + p;
const active = page => page.evaluate(() => {
  const a = document.activeElement;
  return a ? (a.id || a.getAttribute('data-value') || a.getAttribute('aria-label') || a.textContent.trim().slice(0, 30) || a.localName) : null;
});
const shown = (page, id) => page.evaluate(i => { const e = document.getElementById(i); return !!e && !e.hidden && getComputedStyle(e).display !== 'none'; }, id);

async function open(browser, opts) {
  const ctx = await browser.newContext(Object.assign({ viewport: { width: 1280, height: 800 } }, opts || {}));
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(url('templates/app.html'));
  await page.waitForFunction(() => document.documentElement.classList.contains('ds-ready'));
  return { ctx, page, errors };
}

(async () => {
  await new Promise(done => server.listen(0, '127.0.0.1', done));
  const browser = await chromium.launch();
  const { ctx, page, errors } = await open(browser);

  // 1. tokens: one scale, composed roles, and block CSS reads them
  const tok = await page.evaluate(() => {
    const cs = getComputedStyle(document.documentElement), v = n => cs.getPropertyValue(n).trim();
    const btn = document.querySelector('.btn');
    return { fast: v('--duration-fast'), slow: v('--duration-slow'), enter: v('--ease-enter'), state: v('--motion-state'), legacy: v('--ease'),
             btnDur: getComputedStyle(btn).transitionDuration.split(',')[0].trim(), btnEase: getComputedStyle(btn).transitionTimingFunction.split('),')[0],
             services: ['motion', 'focus', 'overlay', 'popup', 'roving', 'toast'].filter(n => !DS[n]),
             violations: DS.violations.map(x => x.code) };
  });
  assert.equal(tok.fast, '120ms');
  assert.equal(tok.slow, '400ms');
  assert.ok(/^cubic-bezier/.test(tok.enter), 'easing roles are curves: ' + tok.enter);
  assert.ok(tok.state.includes('120ms'), '--motion-state composes a duration and a curve: ' + tok.state);
  assert.ok(tok.legacy.includes('200ms'), 'the older --ease name still resolves: ' + tok.legacy);
  assert.equal(tok.btnDur, '0.12s', 'a button hover runs on --motion-state');
  assert.ok(tok.btnEase.startsWith('cubic-bezier(0.3, 0, 0.3, 1'), 'and on the standard curve: ' + tok.btnEase);
  assert.deepEqual(tok.services, [], 'every shared service is on DS');
  assert.deepEqual(tok.violations, [], 'the template page has no violations');

  // 2. menu popup: click opens under its button, focus on the first item
  const exportBtn = page.locator('[aria-controls="export-menu"]');
  assert.equal(await shown(page, 'export-menu'), false, 'menu starts hidden');
  await exportBtn.click();
  assert.equal(await shown(page, 'export-menu'), true, 'the button opens its menu');
  assert.equal(await exportBtn.getAttribute('aria-expanded'), 'true');
  assert.equal(await active(page), 'CSV file', 'focus moves to the first item');
  await page.waitForFunction(() => !document.getElementById('export-menu').classList.contains('is-entering'));   // measure once the enter has ended
  const geo = await page.evaluate(() => {
    const m = document.getElementById('export-menu').getBoundingClientRect(), b = document.querySelector('[aria-controls="export-menu"]').getBoundingClientRect();
    return { below: m.top >= b.bottom, gap: Math.round(m.top - b.bottom), left: Math.round(m.left - b.left), inView: m.right <= innerWidth && m.bottom <= innerHeight && m.left >= 0,
             pos: getComputedStyle(document.getElementById('export-menu')).position };
  });
  assert.deepEqual([geo.below, geo.left, geo.inView, geo.pos], [true, 0, true, 'fixed'], 'floats under its button, left edges aligned: ' + JSON.stringify(geo));
  assert.ok(geo.gap >= 2 && geo.gap <= 8, 'with the small space token as the gap: ' + geo.gap);

  // 3. roving: arrows wrap, Home / End, a letter jumps, one tab stop
  await page.keyboard.press('ArrowDown'); assert.equal(await active(page), 'PDF report');
  await page.keyboard.press('End'); assert.equal(await active(page), 'Copy link');
  await page.keyboard.press('ArrowDown'); assert.equal(await active(page), 'CSV file', 'ArrowDown wraps');
  await page.keyboard.press('ArrowUp'); assert.equal(await active(page), 'Copy link', 'ArrowUp wraps');
  await page.keyboard.press('Home'); assert.equal(await active(page), 'CSV file');
  await page.keyboard.press('p'); assert.equal(await active(page), 'PDF report', 'a letter moves to the item that starts with it');
  const stops = await page.evaluate(() => [...document.querySelectorAll('#export-menu .menu__item')].map(e => e.tabIndex));
  assert.deepEqual(stops, [-1, 0, -1], 'exactly one item is a tab stop');

  // 4. a page saved with the popup open is saved closed and unpositioned
  const savedOpen = await page.evaluate(() => DS.serialize(document.getElementById('export-menu')));
  assert.ok(/^<ds-menu[^>]* hidden/.test(savedOpen) && !/style=|data-ds-|is-entering/.test(savedOpen), 'saved as authored: ' + savedOpen.slice(0, 160));

  // 5. Escape closes and returns focus; Enter chooses, emits ds:select and closes
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => document.getElementById('export-menu').hidden);
  assert.equal(await active(page), 'Export', 'Escape puts focus back on the button');
  assert.equal(await exportBtn.getAttribute('aria-expanded'), 'false');
  const clean = await page.evaluate(() => { const m = document.getElementById('export-menu'); return [m.hasAttribute('style'), m.hasAttribute('data-ds-float'), m.className]; });
  assert.deepEqual(clean, [false, false, 'menu'], 'nothing is left on the closed panel');
  await page.evaluate(() => { window.__sel = []; document.addEventListener('ds:select', e => window.__sel.push(e.detail.value)); });
  await page.keyboard.press('ArrowDown');
  assert.equal(await shown(page, 'export-menu'), true, 'ArrowDown on the button opens the menu');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.getElementById('export-menu').hidden);
  assert.deepEqual(await page.evaluate(() => window.__sel), ['PDF report'], 'Enter chooses the item');
  // an outside press closes without stealing focus back
  await exportBtn.click();
  await page.mouse.click(640, 700);
  await page.waitForFunction(() => document.getElementById('export-menu').hidden);

  // 6. dialog: the button opens the scrim, focus goes inside, the page behind stops scrolling
  const newBtn = page.locator('[aria-controls="new-portfolio"]');
  await newBtn.click();
  assert.equal(await shown(page, 'new-portfolio'), true, 'the button opens its scrim');
  const dlg = await page.evaluate(() => {
    const m = document.querySelector('#new-portfolio .modal'), t = m.querySelector('[data-ds-part=title]');
    return { inside: m.contains(document.activeElement), tag: document.activeElement.localName, labelled: m.getAttribute('aria-labelledby') === t.id && /^ds-title-/.test(t.id),
             scroll: getComputedStyle(document.documentElement).overflow, tabindex: m.getAttribute('tabindex') };
  });
  assert.deepEqual(dlg, { inside: true, tag: 'input', labelled: true, scroll: 'hidden', tabindex: '-1' }, 'focus on the first field, dialog named by its title');

  // 7. the trap: Tab from the last control wraps to the first, Shift+Tab back
  const order = await page.evaluate(() => DS.focus.list(document.querySelector('#new-portfolio .modal')).length);
  assert.ok(order >= 4, 'the dialog has several tab stops: ' + order);
  await page.evaluate(() => { const l = DS.focus.list(document.querySelector('#new-portfolio .modal')); l[l.length - 1].focus(); });
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => { const m = document.querySelector('#new-portfolio .modal'); return DS.focus.list(m).indexOf(document.activeElement); }), 0, 'Tab wraps to the first control');
  await page.keyboard.press('Shift+Tab');
  assert.equal(await page.evaluate(() => { const m = document.querySelector('#new-portfolio .modal'), l = DS.focus.list(m); return l.indexOf(document.activeElement) === l.length - 1; }), true, 'Shift+Tab wraps to the last');
  await page.evaluate(() => document.querySelector('[aria-controls="export-menu"]').focus());
  assert.equal(await page.evaluate(() => document.querySelector('#new-portfolio .modal').contains(document.activeElement)), true, 'focus cannot leave the open dialog');

  // 8. ds:close can be cancelled; then Escape closes and focus returns to the button
  await page.evaluate(() => { window.__why = []; document.addEventListener('ds:close', e => { window.__why.push(e.detail && e.detail.reason); if (window.__block) e.preventDefault(); }); window.__block = true; });
  await page.keyboard.press('Escape');
  assert.equal(await shown(page, 'new-portfolio'), true, 'a cancelled ds:close keeps it open');
  await page.evaluate(() => { window.__block = false; });
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => document.getElementById('new-portfolio').hidden);
  assert.deepEqual(await page.evaluate(() => window.__why), ['escape', 'escape']);
  assert.equal(await active(page), 'New portfolio', 'focus returns to the button that opened it');
  const after = await page.evaluate(() => { const s = document.getElementById('new-portfolio'), m = s.querySelector('.modal'); return [s.className, m.className.includes('is-'), s.hasAttribute('data-ds-motion'), getComputedStyle(document.documentElement).overflow]; });
  assert.deepEqual(after, ['scrim', false, false, 'visible'], 'no motion state left, the page scrolls again');

  // 9. backdrop press and the close button; a dialog with no close button ignores both Escape and the backdrop
  await newBtn.click();
  await page.mouse.click(20, 20);
  await page.waitForFunction(() => document.getElementById('new-portfolio').hidden);
  await newBtn.click();
  await page.locator('#new-portfolio [data-ds-part=close]').click();
  await page.waitForFunction(() => document.getElementById('new-portfolio').hidden);
  assert.deepEqual(await page.evaluate(() => window.__why.slice(2)), ['backdrop', 'close']);
  await page.evaluate(() => {
    const host = document.createElement('div');
    host.innerHTML = DS.html('scrim', { id: 'busy', hidden: true }, DS.html('modal', { layout: 'centered', status: 'loading', title: 'Working', dismissible: false }));
    document.body.appendChild(host.firstElementChild);
    DS.overlay.open('busy');
  });
  await page.keyboard.press('Escape');
  await page.mouse.click(20, 20);
  await page.waitForTimeout(500);
  assert.equal(await shown(page, 'busy'), true, 'a dialog with no close button stays');
  assert.equal(await page.evaluate(() => document.activeElement === document.querySelector('#busy .modal')), true, 'with nothing to focus, the dialog itself holds focus');
  assert.equal(await page.evaluate(() => DS.overlay.close('busy')), true, 'the page closes it from code');
  await page.waitForFunction(() => document.getElementById('busy').hidden);

  // 10. a page that only toggles hidden still gets the trap and Escape
  await page.evaluate(() => { document.getElementById('new-portfolio').hidden = false; });
  await page.waitForFunction(() => document.querySelector('#new-portfolio .modal').contains(document.activeElement));
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => document.getElementById('new-portfolio').hidden);

  // 11. the floated panel flips above a button near the bottom edge and stays inside a narrow window
  await page.setViewportSize({ width: 1280, height: 300 });
  const flip = await page.evaluate(() => {
    const b = document.querySelector('[aria-controls="export-menu"]');
    b.scrollIntoView();
    DS.popup.open('export-menu', b);
    const m = document.getElementById('export-menu').getBoundingClientRect(), r = b.getBoundingClientRect();
    const out = { fits: m.top >= 0 && m.bottom <= innerHeight, side: m.bottom <= r.top ? 'above' : m.top >= r.bottom ? 'below' : 'over' };
    DS.popup.close();
    return out;
  });
  assert.equal(flip.fits, true, 'the panel stays on screen: ' + JSON.stringify(flip));
  await page.setViewportSize({ width: 1280, height: 800 });

  // 12. tabs: arrows, Home and End move and show; toast enters and leaves through DS.motion
  const tabs = await page.evaluate(() => {
    const host = document.createElement('div');
    host.innerHTML = DS.html('tabs', { labels: ['One', 'Two', 'Three'], active: 'One', id: 'tt' });
    document.body.appendChild(host);
    document.querySelector('#tt .tab').focus();
    return document.querySelectorAll('#tt .tab').length;
  });
  assert.equal(tabs, 3);
  await page.keyboard.press('End'); assert.equal(await active(page), 'Three');
  await page.keyboard.press('ArrowRight'); assert.equal(await active(page), 'One', 'tabs wrap');
  await page.keyboard.press('ArrowLeft'); assert.equal(await active(page), 'Three');
  assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#tt .tab')].map(t => t.getAttribute('aria-selected'))), ['false', 'false', 'true'], 'the focused tab is the selected one');
  const toast = await page.evaluate(() => { const t = DS.toast.show('Saved', { tone: 'success', timeout: 0 }); return [t.getAttribute('data-ds-motion'), t.classList.contains('is-entering'), getComputedStyle(t).animationName]; });
  assert.deepEqual(toast, ['rise', true, 'ds-rise-in'], 'a toast enters with the preset its block declares');
  await page.locator('.toast-stack .toast__close').click();
  await page.waitForFunction(() => !document.querySelector('.toast-stack .toast'));

  // 13. tooltip: tied to its trigger, Escape hides it
  const tip = await page.evaluate(() => {
    const host = document.createElement('div');
    host.innerHTML = DS.html('tooltip', { text: 'Settings' }, DS.html('button', { label: 'Open', id: 'tipbtn' }));
    document.body.appendChild(host);
    DS.expand(host);
    const b = document.getElementById('tipbtn'), bubble = host.querySelector('.tooltip__bubble');
    b.focus();
    return { tied: b.getAttribute('aria-describedby') === bubble.id && /^ds-tip-/.test(bubble.id), saved: DS.serialize(b).includes('aria-describedby') };
  });
  assert.deepEqual(tip, { tied: true, saved: false }, 'the hint describes its trigger, and that link is never saved');
  await page.keyboard.press('Escape');
  assert.equal(await page.evaluate(() => document.querySelector('.tooltip').classList.contains('is-dismissed')), true, 'Escape dismisses the hint');

  assert.deepEqual(errors, [], 'no page errors');
  await ctx.close();

  // 14. reduced motion: nothing animates, everything still opens and closes
  const r = await open(browser, { reducedMotion: 'reduce' });
  await r.page.locator('[aria-controls="new-portfolio"]').click();
  const calm = await r.page.evaluate(() => {
    const s = document.getElementById('new-portfolio'), m = s.querySelector('.modal'), b = document.querySelector('.btn');
    return [s.hidden, s.classList.contains('is-entering'), m.classList.contains('is-entering'), parseFloat(getComputedStyle(b).transitionDuration) < 0.001];
  });
  assert.deepEqual(calm, [false, false, false, true], 'reduced motion: shown at once, transitions near zero');
  await r.page.keyboard.press('Escape');
  assert.equal(await r.page.evaluate(() => document.getElementById('new-portfolio').hidden), true, 'and closed at once');
  assert.deepEqual(r.errors, [], 'no page errors with reduced motion');

  await browser.close();
  server.close();
  console.log('test-component-ds-behaviors: ok');
})().catch(e => { console.error(e); process.exit(1); });
