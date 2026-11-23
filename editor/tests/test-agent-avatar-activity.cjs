/* The working avatar shows what its thread does: a set of drawings per kind
   of work that take turns, and one small avatar per live subagent that trails
   it and plays the set of its agent kind.
   Real workflow surface, no daemon: /__runs is scripted. */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tools/node_modules/playwright');
const root = path.join(__dirname, '..');
const revision = html => crypto.createHash('sha256').update(html).digest('hex').slice(0, 16);
const doc = body => '<!doctype html><html><head><style>body{font:16px Arial;margin:24px}.panel{display:none}.panel.on{display:block}</style></head><body>' + body + '</body></html>';
const files = new Map([
  ['source/sample/index.html', doc('<h1 id="home">Home</h1>')],
]);
const data = { meta: { project: 'Avatar activity fixture', prototype: 'sample', sourceRoot: '../source/sample/', sourceEntry: 'index.html' }, frames: [], arrows: [], entities: [], tokens: [], primitives: [], library: [] };
let runs = [];
const bootstrap = `
function AvatarFixture() {
  const [data,setData]=useState({pan:{x:300,y:420},zoom:0.5,nodes:[
    {id:'proto-one',kind:'prototype',prototype:'sample',x:0,y:0,w:720,h:450},
    {id:'note-one',kind:'prompt',title:'Note',text:'In the way',x:780,y:0,w:300,h:200}],edges:[],wb:[]});
  const selected=useRef(null), deleted=useRef(new Set()), deletedWb=useRef(new Set());
  window.fixtureData=data; window.fixtureSetData=setData;
  return html\`<\${WorkflowSurface} data=\${data} setData=\${setData} selectionRef=\${selected} deletedIdsRef=\${deleted} deletedWbIdsRef=\${deletedWb} history=\${[]} openKinds=\${[]} />\`;
}
createRoot(document.getElementById('root')).render(html\`<\${React.Fragment}><\${AvatarFixture}/><\${DialogHost}/><//>\`);
`;
const app = fs.readFileSync(process.env.APP_JS || path.join(root, 'app.js'), 'utf8').replace('createRoot(document.getElementById("root")).render(html`<${React.Fragment}><${Root}/><${DialogHost}/><//>`);', bootstrap);
const scripts = ['points.js', 'context-policy.js', 'edit-engine.js', 'proto-steps.js', 'edit-components.js', 'edit-controls.js'];
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://fixture');
  res.setHeader('cache-control', 'no-store');
  if (url.pathname.startsWith('/__')) {
    res.setHeader('content-type', 'application/json');
    if (url.pathname === '/__runs') return res.end(JSON.stringify({ runs }));
    if (url.pathname === '/__edit_source') {
      const html = files.get(url.searchParams.get('path'));
      if (html == null) { res.statusCode = 404; return res.end('{"error":"Missing fixture source"}'); }
      return res.end(JSON.stringify({ html, version: revision(html) }));
    }
    if (url.pathname === '/__edit_components') return res.end('{"definitions":[],"version":"v1"}');
    if (url.pathname === '/__projects') return res.end('{"projects":[]}');
    return res.end('{}');
  }
  let file = url.pathname.slice(1);
  if (file.endsWith('/')) file += 'index.html';
  if (file.startsWith('source/') && !files.has(file)) { res.statusCode = 404; return res.end('missing'); }
  if (files.has(file) && file.endsWith('.js')) { res.setHeader('content-type', 'text/javascript'); return res.end(files.get(file)); }
  if (files.has(file)) { const html = files.get(file); res.setHeader('content-type', 'text/html'); return res.end(html.replace('<head>', '<head><meta name="woven-source-revision" content="' + revision(html) + '">')); }
  if (url.pathname === '/editor/app.js') { res.setHeader('content-type', 'text/javascript'); return res.end(app); }
  if (url.pathname === '/editor/kinds/logic_nodes.js') { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, 'kinds', 'logic_nodes.js'))); }
  if (url.pathname === '/editor/tools/_shared/interaction.js') { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, 'tools', '_shared', 'interaction.js'))); }
  if (url.pathname === '/editor/styles.css') { res.setHeader('content-type', 'text/css'); return res.end(fs.readFileSync(path.join(root, 'styles.css'))); }
  if (scripts.some(s => url.pathname === '/editor/' + s)) { res.setHeader('content-type', 'text/javascript'); return res.end(fs.readFileSync(path.join(root, path.basename(url.pathname)))); }
  res.setHeader('content-type', 'text/html');
  res.end('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/editor/styles.css"></head><body><div id="root"></div><script>localStorage.setItem("th-workflow-wb-mode","0");window.EDITOR_DATA=' + JSON.stringify(data) + ';</script>'
    + ['https://unpkg.com/react@18.3.1/umd/react.development.js', 'https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js', 'https://unpkg.com/htm@3.1.1/dist/htm.umd.js',
      '/editor/tools/_shared/interaction.js', ...scripts.map(s => '/editor/' + s), '/editor/kinds/logic_nodes.js', '/editor/app.js'].map(src => '<script src="' + src + '"></script>').join('') + '</body></html>');
});
const run = (over) => Object.assign({ runId: 'run-1', project: 'fixture', title: 'Build the home page', done: false, turnDone: false, turnsCompleted: 0, touchedPaths: [], updatedScreens: [] }, over);
const SHOT = process.env.AVATAR_SHOT || '';
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  const open = async (opts) => {
    const page = await browser.newPage(Object.assign({ viewport: { width: 1500, height: 900 } }, opts));
    page.on('pageerror', e => { errors.push(e.message); console.error(e.stack); });
    await page.goto('http://127.0.0.1:' + server.address().port + '/editor/index.html?project=fixture&prototype=sample');
    await page.locator('.workflow-node[data-node-id="proto-one"]').waitFor();
    return page;
  };
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const touched = ['source/sample/index.html'];
  const sub = (id, type, kind, act) => ({ id, type, kind, act: act || '' });
  try {
    const page = await open();

    // 1. Every drawing of every set draws something, inside the face, at any time.
    const sets = await page.evaluate(() => {
      const out = { kinds: Object.keys(AAB_ANIMS), bad: [] };
      const cv = document.createElement('canvas'); cv.width = 80; cv.height = 80;
      const c = cv.getContext('2d');
      for (const kind of out.kinds) AAB_ANIMS[kind].forEach((draw, i) => {
        if (AAB_ANIMS[kind].length < 2) out.bad.push(kind + ': one drawing only');
        let ink = 0, outside = 0;
        for (const t of [0, 0.37, 1.1, 2.45, 3.9, 7.3, 12.6]) {
          c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, 80, 80);
          c.save(); c.translate(40, 40); c.scale(2, 2);
          c.fillStyle = c.strokeStyle = '#fff'; c.lineWidth = 2; c.lineCap = c.lineJoin = 'round';
          try { draw(c, t); } catch (e) { out.bad.push(kind + '[' + i + '] threw ' + e.message); }
          c.restore();
          const px = c.getImageData(0, 0, 80, 80).data;
          for (let y = 0; y < 80; y++) for (let x = 0; x < 80; x++) {
            if (px[(y * 80 + x) * 4 + 3] < 40) continue;
            ink++;
            if (Math.hypot(x - 39.5, y - 39.5) > 14.6 * 2) outside++;
          }
        }
        if (!ink) out.bad.push(kind + '[' + i + '] draws nothing');
        if (outside > 12) out.bad.push(kind + '[' + i + '] draws outside the face: ' + outside);
      });
      return out;
    });
    assert.deepEqual(sets.bad, [], 'the sets');
    for (const kind of ['think', 'talk', 'read', 'search', 'write', 'shell', 'web', 'look', 'delegate', 'plan',
      'ds', 'judge', 'research', 'orchestrate', 'image', 'vector', 'motion', 'three-d', 'sound', 'build', 'other']) {
      assert.ok(sets.kinds.includes(kind), 'a set for ' + kind);
    }

    // 2. The avatar's face follows the kind of work of its thread.
    const floater = '.workflow-agent-badge .aab-floater';
    runs = [run({ touchedPaths: touched, activity: { kind: 'shell', subs: [] } })];
    await page.waitForFunction((s) => { const f = document.querySelector(s); return f && f.dataset.kind === 'shell'; }, floater, { timeout: 8000 });
    assert.equal(await page.locator('.aab-mini').count(), 0, 'no subagent, no small avatar');
    const faceInk = () => page.evaluate(() => {
      const cv = document.querySelector('.workflow-agent-badge .aab-canvas');
      const px = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
      let n = 0; for (let i = 3; i < px.length; i += 4) if (px[i] > 40) n++;
      return n;
    });
    assert.ok(await faceInk() > 20, 'the face is drawn');
    if (SHOT) await page.screenshot({ path: SHOT + '-shell.png', clip: { x: 200, y: 250, width: 700, height: 500 } });

    // 3. Subagents: one small avatar each, trailing the avatar, each with its set.
    runs = [run({ touchedPaths: touched, activity: { kind: 'delegate', subs: [
      sub('a1', 'visual-verifier', 'look'), sub('a2', 'general-purpose', 'other', 'shell'), sub('a3', 'something-new', 'other')] } })];
    await page.waitForFunction(() => document.querySelectorAll('.aab-mini').length === 3, null, { timeout: 8000 });
    await wait(1600);
    const minis = await page.evaluate(() => {
      const mid = (el) => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
      const zoom = window.fixtureData.zoom;
      const main = mid(document.querySelector('.workflow-agent-badge .aab-floater'));
      return [...document.querySelectorAll('.aab-mini')].map(el => {
        const cv = el.querySelector('canvas'), px = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
        let ink = 0; for (let i = 3; i < px.length; i += 4) if (px[i] > 40) ink++;
        const m = mid(el);
        return { kind: el.dataset.kind, agent: el.dataset.agent, ink, opacity: getComputedStyle(el).opacity,
          far: Math.round(Math.hypot(m[0] - main[0], m[1] - main[1]) / zoom) };
      });
    });
    assert.deepEqual(minis.map(m => m.kind), ['look', 'shell', 'other'], 'agent kind, else its tool, else the default');
    assert.ok(minis.every(m => m.ink > 8 && m.opacity === '1'), 'each is drawn: ' + JSON.stringify(minis));
    assert.ok(minis[0].far > 25 && minis[0].far < 70, 'the first keeps its gap from the avatar: ' + JSON.stringify(minis));
    assert.ok(minis.every(m => m.far < 150) && minis[2].far > minis[0].far, 'they trail the avatar in a chain: ' + JSON.stringify(minis));
    assert.equal(await page.locator(floater).getAttribute('data-kind'), 'delegate');
    if (SHOT) await page.screenshot({ path: SHOT + '-subs.png', clip: { x: 200, y: 250, width: 700, height: 500 } });

    // 4. A subagent that is done leaves; the others stay.
    runs = [run({ touchedPaths: touched, activity: { kind: 'think', subs: [sub('a2', 'general-purpose', 'other', 'read')] } })];
    await page.waitForFunction(() => document.querySelectorAll('.aab-mini').length === 1, null, { timeout: 8000 });
    assert.equal(await page.locator('.aab-mini').getAttribute('data-kind'), 'read', 'it shows the tool it runs now');
    await page.waitForFunction((s) => document.querySelector(s).dataset.kind === 'think', floater, { timeout: 8000 });

    // 5. A kind the canvas has no set for, or a daemon that reports none: the avatar's own cycle.
    runs = [run({ touchedPaths: touched, activity: { kind: 'not-a-kind', subs: [] } })];
    await page.waitForFunction((s) => document.querySelector(s).dataset.kind === 'not-a-kind', floater, { timeout: 8000 });
    assert.ok(await faceInk() > 10, 'still drawn');
    runs = [run({ touchedPaths: touched })];
    await page.waitForFunction((s) => document.querySelector(s).dataset.kind === '', floater, { timeout: 8000 });
    assert.equal(await page.locator('.aab-mini').count(), 0);

    // 5b. A hovered or selected node is taller (its bar above, its strip
    //     below): the edit outline takes that whole box, and goes back when
    //     the pointer leaves and the node is deselected.
    const outline = () => page.evaluate(() => {
      const o = document.querySelector('.workflow-agent-edit').getBoundingClientRect();
      const n = document.querySelector('.workflow-node[data-node-id="proto-one"]').getBoundingClientRect();
      const bar = document.querySelector('.workflow-node[data-node-id="proto-one"] > .workflow-node-bar').getBoundingClientRect();
      return { above: Math.round(n.top - o.top), below: Math.round(o.bottom - n.bottom), bar: Math.round(bar.height), barTop: Math.round(n.top - bar.top) };
    });
    await page.mouse.move(5, 5);
    await wait(300);
    const rest = await outline();
    assert.ok(rest.above <= 3 && rest.below <= 3, 'at rest the outline is the node box: ' + JSON.stringify(rest));
    await page.locator('.workflow-node[data-node-id="proto-one"]').hover({ position: { x: 200, y: 120 } });
    await wait(400);
    const hovered = await outline();
    assert.ok(hovered.barTop > 10 && Math.abs(hovered.above - hovered.barTop) <= 3, 'hovered: the outline covers the bar above the node: ' + JSON.stringify(hovered));
    await page.mouse.move(5, 5);
    await wait(400);
    const left = await outline();
    assert.ok(left.above <= 3, 'pointer gone: back to the node box: ' + JSON.stringify(left));
    await page.locator('.workflow-node[data-node-id="proto-one"]').click({ position: { x: 200, y: 120 } });
    await page.waitForFunction(() => document.querySelector('.workflow-node[data-node-id="proto-one"]').dataset.selected === 'true');
    await wait(400);
    const picked = await outline();
    assert.ok(picked.barTop > 10 && Math.abs(picked.above - picked.barTop) <= 3, 'selected: the outline covers the bar above the node: ' + JSON.stringify(picked));
    if (SHOT) await page.screenshot({ path: SHOT + '-selected.png', clip: { x: 200, y: 250, width: 700, height: 500 } });
    await page.keyboard.press('Escape');
    await page.mouse.move(5, 5);
    await wait(400);
    const back = await outline();
    assert.ok(back.above <= 3, 'deselected: back to the node box: ' + JSON.stringify(back));

    // 5c. Follow mode: a click on the diamond makes the view follow the avatar;
    //     a second click, a wheel move, Escape and the turn's end stop it.
    const mid = () => page.evaluate(() => {
      const f = document.querySelector('.workflow-agent-badge .aab-floater').getBoundingClientRect();
      const w = document.querySelector('.workflow-canvas-wrap').getBoundingClientRect();
      return { x: f.left + f.width / 2, y: f.top + f.height / 2, dx: f.left + f.width / 2 - (w.left + w.width / 2), dy: f.top + f.height / 2 - (w.top + w.height / 2), ww: w.width, wh: w.height };
    });
    const following = () => page.evaluate(() => !!document.querySelector('.aab-floater.is-following'));
    const clickAvatar = async (want) => {
      for (let i = 0; i < 6 && await following() !== want; i++) { const m = await mid(); await page.mouse.click(m.x, m.y); await wait(120); }
      assert.equal(await following(), want, 'a click on the diamond turns follow mode ' + (want ? 'on' : 'off'));
    };
    const view = () => page.evaluate(() => document.querySelector('.workflow-canvas').style.transform);
    const far = await mid();
    assert.ok(Math.hypot(far.dx, far.dy) > 150, 'the avatar starts away from the middle: ' + JSON.stringify(far));
    const view0 = await view();
    await clickAvatar(true);
    assert.equal(await page.locator('.aab-hit').getAttribute('aria-pressed'), 'true');
    assert.equal(await page.locator('.workflow-node[data-selected="true"]').count(), 0, 'the click selects no node');
    await wait(2500);
    assert.notEqual(await view(), view0, 'the view moved');
    for (let i = 0; i < 12; i++) {
      const m = await mid();
      assert.ok(Math.abs(m.dx) < m.ww * 0.18 + 40 && Math.abs(m.dy) < m.wh * 0.18 + 40, 'the avatar stays in the middle part of the view: ' + JSON.stringify(m));
      await wait(400);
    }
    assert.ok(await following(), 'it still follows');
    if (SHOT) await page.screenshot({ path: SHOT + '-follow.png' });
    await clickAvatar(false);
    await wait(900);
    const settled = await page.evaluate(() => { const t = document.querySelector('.workflow-canvas').style.transform.match(/translate\(([-\d.]+)px, ([-\d.]+)px\)/); return { dom: [Math.round(+t[1]), Math.round(+t[2])], state: [Math.round(window.fixtureData.pan.x), Math.round(window.fixtureData.pan.y)] }; });
    assert.deepEqual(settled.state, settled.dom, 'the board keeps the view it was left at');
    await clickAvatar(true);
    await page.mouse.move(60, 400);
    await page.mouse.wheel(0, 40);
    await page.waitForFunction(() => !document.querySelector('.aab-floater.is-following'), null, { timeout: 3000 });
    await clickAvatar(true);
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.querySelector('.aab-floater.is-following'), null, { timeout: 3000 });
    await clickAvatar(true);
    runs = [run({ touchedPaths: touched, turnDone: true, turnsCompleted: 1 })];
    await page.waitForFunction(() => !document.querySelector('.aab-floater.is-following'), null, { timeout: 8000 });
    await wait(3600);   // the farewell ends before the next thread

    // 6. The turn ends: the small avatars leave with it.
    runs = [run({ touchedPaths: touched, activity: { kind: 'delegate', subs: [sub('a1', 'ds-guardian', 'ds')] } })];
    await page.waitForFunction(() => document.querySelectorAll('.aab-mini').length === 1, null, { timeout: 8000 });
    runs = [run({ touchedPaths: touched, turnDone: true, turnsCompleted: 1 })];
    await page.waitForFunction(() => document.querySelectorAll('.aab-mini').length === 0, null, { timeout: 8000 });
    await page.close();

    // 7. Reduced motion: no frame loop; the small avatars are parked and drawn once.
    runs = [run({ touchedPaths: touched, activity: { kind: 'delegate', subs: [sub('a1', 'visual-qa', 'look'), sub('a2', 'craft-lens', 'judge')] } })];
    const still = await open({ reducedMotion: 'reduce' });
    await still.waitForFunction(() => document.querySelectorAll('.aab-mini').length === 2, null, { timeout: 8000 });
    await wait(300);
    const parked = await still.evaluate(() => [...document.querySelectorAll('.aab-mini')].map(el => {
      const cv = el.querySelector('canvas'), px = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
      let ink = 0; for (let i = 3; i < px.length; i += 4) if (px[i] > 40) ink++;
      return { ink, opacity: getComputedStyle(el).opacity, x: Math.round(el.getBoundingClientRect().left) };
    }));
    assert.ok(parked.every(m => m.ink > 8 && m.opacity === '1') && parked[1].x > parked[0].x, 'parked in a row, drawn: ' + JSON.stringify(parked));

    assert.deepEqual(errors, [], 'no page errors');
    console.log('agent avatar activity: ok');
  } finally {
    await browser.close(); server.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
