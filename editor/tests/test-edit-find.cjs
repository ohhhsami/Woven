/* Find & replace logic of the Layers panel's Find tab (edit-controls.js). */
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const context = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'edit-controls.js'), 'utf8') +
  '\n;globalThis.api={wovenFindInSource,wovenFindApply,wovenRecordApply,wovenFindPattern,wovenFindLiteral,wovenFindRefs,wovenFindPagesFor,wovenFindInHead,wovenFindContext,wovenFindTagAt};', context);
const { wovenFindInSource, wovenFindApply, wovenRecordApply, wovenFindLiteral, wovenFindRefs, wovenFindPagesFor, wovenFindInHead, wovenFindContext, wovenFindTagAt } = context.api;
// Arrays built inside the vm context belong to another realm; compare plain copies.
const plain = v => JSON.parse(JSON.stringify(v));

// 1. A data.js record: the hit is a field, the record carries its siblings,
//    its path and a short list of literals it owns.
const data = `/* data.js */
(function () {
  const contact = { name: "Riley Chen", initials: "RC", agency: 'Sample Office' };
  const programmes = [
    {
      id: "pg-excel",
      name: "Programming Made Easy",
      price: 1500, active: true,
      schedule: ["Day 1: 10:00 AM", "Day 2: 11:00 AM"],
      runs: [{ id: "run-1", trainer: "Dana Kim Reyes" }, { id: "run-2", trainer: "Dana Kim Reyes" }],
    },
  ];
  // Dana Kim Reyes in a comment is not text a screen shows
  const re = /Dana "Kim"/g;
  window.DEMO = { contact, programmes, greeting: \`Hello \${contact.name}, welcome\` };
})();
`;
let found = wovenFindInSource('source/demo/data.js', data, 'riley chen', false);
assert.equal(found.hits.length, 1);
assert.equal(found.records.length, 1);
let rec = found.records[0];
assert.equal(rec.data, true);
assert.equal(rec.where, 'contact');
assert.equal(rec.title, 'Riley Chen');
assert.deepEqual(plain(rec.fields.map(f => f.key)), ['name', 'initials', 'agency']);
assert.equal(rec.fields.find(f => f.hit).key, 'name');

found = wovenFindInSource('source/demo/data.js', data, 'Dana Kim Reyes', true);
assert.equal(found.hits.length, 2, 'two runs, the comment is skipped');
assert.equal(found.records.length, 2, 'each run is its own record');
assert.deepEqual(plain(found.records.map(r => r.where)), ['programmes[0].runs[0]', 'programmes[0].runs[1]']);

found = wovenFindInSource('source/demo/data.js', data, 'Day 2', true);
rec = found.records[0];
assert.equal(rec.where, 'programmes[0]', 'a list of literals shows as part of its owning record');
assert.ok(rec.fields.some(f => f.key === 'schedule[1]' && f.hit));
assert.ok(rec.fields.some(f => f.key === 'price' && f.type === 'number'));
assert.ok(rec.fields.some(f => f.key === 'active' && f.type === 'boolean'));

// Template literal parts are searchable, but not records.
found = wovenFindInSource('source/demo/data.js', data, 'welcome', true);
assert.equal(found.hits.length, 1);
assert.equal(found.records.length, 0);

// 2. Editing a record rewrites only its literals, in their own quotes.
found = wovenFindInSource('source/demo/data.js', data, 'Riley Chen', true);
rec = found.records[0];
const name = rec.fields.find(f => f.key === 'name'), agency = rec.fields.find(f => f.key === 'agency');
let next = wovenRecordApply(data, rec, { [name.id]: 'Riley "Lee" Chen', [agency.id]: "Sample's Office" });
assert.ok(next.includes('name: "Riley \\"Lee\\" Chen"'));
assert.ok(next.includes("agency: 'Sample\\'s Office'"));
assert.equal(next.length - data.length, ('"Riley \\"Lee\\" Chen"'.length - '"Riley Chen"'.length) + ("'Sample\\'s Office'".length - "'Sample Office'".length));
assert.throws(() => wovenRecordApply(data.replace('Riley Chen', 'Riley Chenn'), rec, { [name.id]: 'X' }), /changed/);
assert.throws(() => wovenFindLiteral({ type: 'number', key: 'price' }, 'abc'), /number/);
assert.equal(wovenFindLiteral({ type: 'number', key: 'price' }, ' 1750 '), '1750');

// 3. Markup: entities, wrapped whitespace, text attributes, inline scripts.
const page = `<!doctype html><html><head><title>Tom &amp; Jerry</title>
<style>.tom-jerry::after { content: "Tom & Jerry"; }</style></head>
<body class="tom">
  <h1 data-th-id="x">Tom &amp;
     Jerry</h1>
  <img src="tom.png" alt="Tom &amp; Jerry">
  <!-- Tom & Jerry -->
  <button title='Tom & Jerry'>Go</button>
  <script>const cast = [{ name: "Tom & Jerry", role: "lead" }];</script>
  <script type="text/plain">Tom & Jerry</script>
</body></html>`;
found = wovenFindInSource('source/demo/index.html', page, 'Tom & Jerry', true);
assert.deepEqual(plain(found.hits.map(h => h.kind)), ['markup', 'markup', 'markup', 'markup', 'string'],
  'title, h1, alt, title attr, script data; never style, comments or plain scripts');
assert.equal(found.records.length, 1);
assert.equal(found.records[0].data, false, 'index.html is not a data file');
assert.equal(found.records[0].where, 'cast[0]');
next = wovenFindApply(page, found.hits, 'Bert & "Ernie"');
assert.ok(next.includes('<title>Bert &amp; "Ernie"</title>'));
assert.ok(next.includes('alt="Bert &amp; &quot;Ernie&quot;"'));
assert.ok(next.includes(`title='Bert &amp; "Ernie"'`));
assert.ok(next.includes('name: "Bert & \\"Ernie\\""'));
assert.ok(next.includes('content: "Tom & Jerry"') && next.includes('<!-- Tom & Jerry -->') && next.includes('<script type="text/plain">Tom & Jerry'));
assert.ok(next.includes('class="tom"'), 'attributes that are code are never rewritten');
assert.throws(() => wovenFindApply(page.replace('<title>', '<title> '), found.hits, 'x'), /changed/);

// 4. Escaped strings re-encode; untouched escapes elsewhere stay as they were.
const js = "const a = 'Don\\'t stop \\u2013 now';\nconst b = 'plain stop';\n";
found = wovenFindInSource('source/demo/app.js', js, 'stop', true);
assert.equal(found.hits.length, 2);
next = wovenFindApply(js, found.hits, 'go');
assert.equal(next, "const a = 'Don\\'t go \\u2013 now';\nconst b = 'plain go';\n", 'only the matched span changes; other escapes stay as written');
found = wovenFindInSource('source/demo/app.js', js, "Don't stop " + String.fromCharCode(0x2013), true);
assert.equal(found.hits.length, 1, 'a hit can span escapes');
assert.equal(wovenFindApply(js, found.hits, 'Keep going,'), "const a = 'Keep going, now';\nconst b = 'plain stop';\n");
found = wovenFindInSource('source/demo/app.js', js, 'stop', true);
next = wovenFindApply(js, [found.hits[1]], "it's");
assert.ok(next.includes("const b = 'plain it\\'s';"), 'only the chosen hit is written, in its own quotes');

// 5. Case: off by default in the panel, honoured when on.
assert.equal(wovenFindInSource('source/demo/app.js', "x = 'SUBMIT'", 'Submit', false).hits.length, 1);
assert.equal(wovenFindInSource('source/demo/app.js', "x = 'SUBMIT'", 'Submit', true).hits.length, 0);

// 6. JSON files are data.
found = wovenFindInSource('source/demo/users.json', '{"users":[{"name":"Ada","role":"admin"}]}', 'Ada', true);
assert.equal(found.records[0].data, true);
assert.equal(found.records[0].where, 'users[0]');

// 7. Which screen shows a hit: files a page or script names (script src,
//    imports, fetches), resolved against the scanned set.
const known = new Set(['source/p/a.html', 'source/p/b.html', 'source/p/c.html', 'source/p/nav.js', 'source/p/lib/data.js', 'source/p/rows.json', 'source/p/unused.js']);
assert.deepEqual(plain(wovenFindRefs('source/p/a.html', '<script src="nav.js?v=2"></script><script src="https://cdn.x/nav.js"></script>', known)), ['source/p/nav.js']);
assert.deepEqual(plain(wovenFindRefs('source/p/nav.js', "import d from './lib/data.js'; fetch('/source/p/rows.json'); const x = 'missing.js';", known)), ['source/p/lib/data.js', 'source/p/rows.json']);
const refs = {
  'source/p/a.html': ['source/p/nav.js'],
  'source/p/c.html': ['source/p/nav.js', 'source/p/lib/data.js'],
  'source/p/b.html': ['source/p/nav.js'],
  'source/p/nav.js': ['source/p/lib/data.js', 'source/p/rows.json'],
};
assert.deepEqual(plain(wovenFindPagesFor('source/p/nav.js', refs)), ['source/p/a.html', 'source/p/b.html', 'source/p/c.html']);
assert.deepEqual(plain(wovenFindPagesFor('source/p/lib/data.js', refs)), ['source/p/c.html', 'source/p/a.html', 'source/p/b.html'], 'direct loaders before pages that load it through a script');
assert.deepEqual(plain(wovenFindPagesFor('source/p/unused.js', refs)), []);
const titled = '<!doctype html><html><head><title>Portal - Under review</title></head><body><h1>Under review</h1><p>Under review</p></body></html>';
found = wovenFindInSource('source/p/a.html', titled, 'Under review', true);
assert.equal(found.hits.length, 3);
assert.deepEqual(plain(found.hits.map(h => wovenFindInHead(titled, h))), [true, false, false], 'the title is in the head, not on screen');
assert.equal(wovenFindContext(found.hits[1]), wovenFindContext(found.hits[2]), 'identical text is told apart by source order');

// 8. The source element a markup hit sits in tells same-text hits apart on screen.
const crumbs = '<body><nav class="crumbs"><a href="/">Home</a><br/><span class="sep">/</span><span class="current">Under review</span></nav>\n<div id="t" class="title page">Under review<img alt="Under review"></div></body>';
found = wovenFindInSource('source/p/a.html', crumbs, 'Under review', true);
assert.deepEqual(plain(found.hits.map(h => wovenFindTagAt(crumbs, h))), [
  { tag: 'span', classes: ['current'], id: '' },
  { tag: 'div', classes: ['title', 'page'], id: 't' },
  { tag: 'img', classes: [], id: '' },
]);

console.log('edit-find: ok');
