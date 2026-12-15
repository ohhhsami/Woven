const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const app = fs.readFileSync(process.env.APP_JS || path.join(__dirname, '../app.js'), 'utf8');
const extractFunction = (name) => {
  const start = app.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, `${name} exists`);
  return app.slice(start, app.indexOf('\n}\n', start) + 2);
};
const buildBlocks = new Function(app.match(/^const TYPED_TASK_NOTICE_RX = .*$/m)[0] + '\n' +
  extractFunction('dropTypedTaskNotices') + '\n' + extractFunction('buildBlocks') + '\nreturn buildBlocks;')();
const blockTokenize = new Function(extractFunction('blockTokenize') + '\nreturn blockTokenize;')();
const agent = data => ({ event: 'agent', data });

const live = buildBlocks([
  agent({ type: 'text_delta', delta: 'A **half-written' }),
  agent({ type: 'thinking_delta', delta: 'thinking _also unfinished' }),
]);
assert.deepEqual(live.filter(b => b.kind === 'text' || b.kind === 'thinking').map(b => b.complete), [false, false]);

const completeMessages = [
  agent({ type: 'text_delta', delta: 'I’ll **check** this.', complete: true }),
  agent({ type: 'text_delta', delta: 'The **result** is ready.', complete: true }),
];
const completeText = blocks => blocks.filter(b => b.kind === 'text').map(b => [b.text, b.complete]);
assert.deepEqual(completeText(buildBlocks(completeMessages)), completeMessages.map(e => [e.data.delta, true]),
  'complete messages format immediately without waiting for the turn to end');
assert.deepEqual(completeText(buildBlocks([...completeMessages,
  agent({ type: 'status', label: 'done', result: completeMessages[1].data.delta }),
])), completeMessages.map(e => [e.data.delta, true]), 'the turn result does not duplicate completed text');

const completedEvents = [
  { event: 'user_message', data: { text: 'go' } },
  agent({ type: 'text_delta', delta: 'A **finished** reply' }),
  agent({ type: 'thinking_delta', delta: 'finished _thinking_' }),
  agent({ type: 'status', label: 'done' }),
];
const completed = buildBlocks(completedEvents);
const cacheLine = 'codex_models_manager::manager: failed to renew cache TTL: trailing characters at line 1545 column 2';
const stderr = text => ({ event: 'stderr', data: { text } });
const cacheLogs = [
  stderr('\x1b[2m2026-12-15T10:59:06.964865Z\x1b[0m \x1b[31mERROR\x1b[0m \x1b[2mcodex_models_manager::manager\x1b[0m\x1b[2m:\x1b[0m failed to renew cache TTL: trailing characters at line 1545 column 2'),
  stderr(cacheLine),
];
const interruptedByCache = [
  agent({ type: 'text_delta', delta: 'One **cont' }),
  ...cacheLogs,
  agent({ type: 'text_delta', delta: 'inuous** reply' }),
];
assert.deepEqual(completeText(buildBlocks(interruptedByCache, 'auto')), [['One **continuous** reply', false]]);
const thinking = agent({ type: 'system', subtype: 'thinking_tokens', tokens: 12 });
assert.deepEqual(buildBlocks([thinking, ...cacheLogs], 'auto').map(b => b.kind), ['thinking_progress']);
assert.deepEqual(buildBlocks([...completedEvents, ...cacheLogs], 'auto'), completed);
assert.deepEqual(buildBlocks(cacheLogs, 'always').map(b => b.data), cacheLogs.map(e => e.data));
const otherErrors = [
  stderr('another_service: failed to renew cache TTL: permission denied'),
  stderr('codex_models_manager::manager: failed to refresh available models: unauthorized'),
  stderr('trailing characters at line 1545 column 2'),
];
assert.deepEqual(buildBlocks([...cacheLogs, ...otherErrors], 'auto').map(b => b.data), otherErrors.map(e => e.data));
const timeout = { event: 'stderr', data: {
  text: '\x1b[31mERROR\x1b[0m codex_models_manager::manager\x1b[2m:\x1b[0m failed to refresh available models: request timed out'
} };
const unavailable = agent({ type: 'status', modelRefresh: 'unavailable', label: 'Model list unavailable' });
assert.deepEqual(buildBlocks([...completedEvents, timeout]), completed);
const afterRetries = buildBlocks([...completedEvents, timeout, unavailable]);
assert.equal(afterRetries[1].data.label, 'Model list unavailable');
assert.deepEqual(afterRetries.slice(2), completed.slice(1));
assert.match(buildBlocks([agent({ type: 'status', label: 'done' }), timeout]).at(-1).data.label, /last turn finished/);
assert.deepEqual(buildBlocks([timeout]), []);
assert.equal(buildBlocks([{ event: 'stderr', data: { text: 'another request timed out' } }])[0].kind, 'stderr');
const genuineFailure = agent({ type: 'status', label: 'error', isError: true });
assert.deepEqual(buildBlocks([genuineFailure, timeout, unavailable]), buildBlocks([genuineFailure]));
assert.deepEqual(completed.filter(b => b.kind === 'text' || b.kind === 'thinking').map(b => b.complete), [true, true]);

const sidechainDone = buildBlocks([
  { event: 'user_message', data: { text: 'go' } },
  agent({ type: 'text_delta', delta: 'Parent reply **pending' }),
  agent({ type: 'status', label: 'done', isError: true, sidechain: true }),
]);
assert.equal(sidechainDone.find(b => b.kind === 'text').complete, false, 'child completion cannot release parent text');

const failedStatus = buildBlocks([
  { event: 'user_message', data: { text: 'go' } },
  agent({ type: 'text_delta', delta: 'Failed reply **pending' }),
  agent({ type: 'status', label: 'done', isError: true }),
  { event: 'end', data: { exitCode: 0 } },
]);
assert.equal(failedStatus.find(b => b.kind === 'text').complete, false, 'an error status retires text before a clean process exit');

const failedEvent = buildBlocks([
  { event: 'user_message', data: { text: 'first turn' } },
  agent({ type: 'text_delta', delta: 'First **failed' }),
  agent({ type: 'error', message: 'provider failure' }),
  { event: 'end', data: { exitCode: 0 } },
  { event: 'user_message', data: { text: 'follow up' } },
  agent({ type: 'text_delta', delta: 'Second **successful**' }),
  agent({ type: 'status', label: 'done' }),
]);
assert.deepEqual(failedEvent.filter(b => b.kind === 'text').map(b => b.complete), [false, true], 'a later success formats only its own follow-up turn');

const cleanExit = buildBlocks([
  { event: 'user_message', data: { text: 'go' } },
  agent({ type: 'text_delta', delta: 'Clean exit **reply**' }),
  { event: 'end', data: { exitCode: 0 } },
]);
assert.equal(cleanExit.find(b => b.kind === 'text').complete, true, 'clean process exit remains a completion signal');

const interrupted = buildBlocks([
  { event: 'user_message', data: { text: 'go' } },
  agent({ type: 'text_delta', delta: 'Readable **interrupted output' }),
  { event: 'end', data: { exitCode: 0, stopReason: 'user-stop' } },
]);
assert.equal(interrupted.find(b => b.kind === 'text').complete, false);
assert.equal(interrupted.find(b => b.kind === 'text').text, 'Readable **interrupted output');

const replayed = buildBlocks(completedEvents);
assert.equal(replayed.find(b => b.kind === 'text').complete, true, 'replayed completed history receives rich rendering');

const malformed = blockTokenize('``` invalid fence syntax\nordinary text');
assert.deepEqual(malformed, [
  { kind: 'paragraph', content: '``` invalid fence syntax' },
  { kind: 'paragraph', content: 'ordinary text' },
], 'invalid fence syntax reaches the paragraph fallback, advances, and preserves following text');

const afterList = blockTokenize('- item\n``` invalid fence syntax\n- next item');
assert.deepEqual(afterList.map(t => t.kind), ['list', 'paragraph', 'list'], 'the list item loop leaves unrecognized lines for the advancing fallback');

console.log('PASS: streaming text stays plain, completed turns format, interrupted and replayed replies behave safely.');
