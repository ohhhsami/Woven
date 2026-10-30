const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../tools/_shared/interaction.js'), 'utf8');
const win = new EventTarget();
win.Set = Set; win.module = { exports: {} }; win.window = win;
vm.runInNewContext(source, win);
const I = win.WovenInteraction;
const plain = value => JSON.parse(JSON.stringify(value));
const anchor = { x: 5, y: 10, inX: 2, inY: 8, outX: 9, outY: 12, radius: 14, mirror: false, extra: 'keep' };
assert.deepEqual(plain(I.translateAnchor(anchor, 2, -3)), { ...anchor, x: 7, y: 7, inX: 4, inY: 5, outX: 11, outY: 9 });
assert.equal(I.clone({ missing: undefined }).hasOwnProperty('missing'), true);
let doc = { x: 1 }, restored = 0;
const history = I.history(() => doc, value => { doc = value; restored++; });
assert.equal(history.push(doc), false);
const before = doc; doc = { x: 2 }; history.push(before);
assert.equal(history.size, 1); history.undo(); assert.equal(doc.x, 1);
history.redo(); assert.equal(doc.x, 2); assert.equal(restored, 2);
const target = new EventTarget(); target.ownerDocument = { defaultView: win };
target.setPointerCapture = () => {}; target.releasePointerCapture = () => {};
function event(type, extra = {}) {
  const e = new Event(type, { cancelable: true });
  Object.assign(e, { pointerId: 3, clientX: 1, clientY: 1, ...extra });
  return e;
}
const start = () => ({ currentTarget: target, pointerId: 3, clientX: 0, clientY: 0 });
for (const ending of ['pointercancel', 'lostpointercapture', 'blur', 'Escape']) {
  let value = 0, commits = 0;
  I.gesture(start(), { move: e => { value = e.clientX; }, commit: () => commits++, cancel: () => { value = 0; } });
  win.dispatchEvent(event('pointermove', { clientX: 12 })); assert.equal(value, 12);
  if (ending === 'lostpointercapture') target.dispatchEvent(event(ending));
  else win.dispatchEvent(event(ending === 'Escape' ? 'keydown' : ending, { key: 'Escape' }));
  win.dispatchEvent(event('pointerup')); assert.equal(value, 0); assert.equal(commits, 0);
}
let previews = 0, commits = 0, alt = false;
I.gesture(start(), { move: e => { previews++; alt = e.altKey; }, commit: () => commits++ });
win.dispatchEvent(event('pointermove', { pointerId: 4 })); assert.equal(previews, 0);
win.dispatchEvent(event('pointermove', { clientX: 5 }));
win.dispatchEvent(event('keydown', { key: 'Alt', altKey: true })); assert.equal(alt, true);
win.dispatchEvent(event('pointerup')); win.dispatchEvent(event('pointerup')); assert.equal(commits, 1);
let cancelled = 0;
I.claim({ surface: 'main', nodeId: 'a' });
I.gesture(start(), { cancel: () => cancelled++ });
I.claim({ surface: 'scratch', nodeId: 'b' }); assert.equal(cancelled, 1);
const commands = I.commands([{ label: 'Delete', shortcut: 'Delete', match: e => e.key === 'Delete', enabled: () => false, run: () => assert.fail('disabled command ran') }]);
const del = event('keydown', { key: 'Delete' }); commands.dispatch(del); assert.equal(del.defaultPrevented, true);
console.log('PASS: metadata, history, cancellation, pointer identity, live modifiers, ownership and disabled commands');
