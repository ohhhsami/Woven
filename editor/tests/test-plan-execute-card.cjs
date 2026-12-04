// The plan card's Execute click (DecisionRequestCard in app.js), with the
// daemon mocked: the threads open BEFORE the answer goes to the planner, and
// the planner's copy (`send`) says what happened. A refusal because an earlier
// split thread only has a leftover background command offers "Stop that
// thread and execute", which stops it and opens the threads.
//
// Regression (sample-portal 2026-10-30): a QA wait loop that never ended kept a
// finished split thread "working"; four Executes were refused while the
// planner, answered first, kept saying "the app opens the threads".
//
// Run: node editor/tests/test-plan-execute-card.cjs
const fs = require("fs");
const path = require("path");
const assert = require("assert");

const src = fs.readFileSync(path.join(__dirname, "..", "app.js"), "utf8");
const topFn = (head) => {
  const start = src.indexOf(head);
  assert.ok(start >= 0, head);
  return src.slice(start, src.indexOf("\n}\n", start) + 3);
};
const innerFn = (head) => {          // `  const x = async (...) => {` ... `\n  };`
  const start = src.indexOf(head);
  assert.ok(start >= 0, head);
  return src.slice(start, src.indexOf("\n  };\n", start) + 5);
};
const code = [
  topFn("function isPlanSplitGate("), topFn("function isPlanExecutePick("),
  topFn("async function postRunReply("), topFn("async function spawnPlanSplitRuns("),
  innerFn("  const runSplitFanOut = async (claimed) => {"),
  innerFn("  const stopBlockerAndExecute = async () => {"),
  innerFn("  const submit = async (overridePicks) => {"),
].join("\n");

function card({ refuseFirst = 0, busy = { busyRunId: "old1", busyTitle: "Quota rules", busyTurnOver: true },
               decision = { id: "plan-next-4", options: [{ value: "execute", label: "Execute the plan" }] } } = {}) {
  const calls = [];
  const state = { warning: null, blocker: null, note: null, answered: null };
  let refusals = refuseFirst;
  const fetch = async (url, opts = {}) => {
    const method = opts.method || "GET";
    calls.push({ method, url: url.split("?")[0], body: opts.body ? JSON.parse(opts.body) : null });
    if (url.includes("/plan-revision?")) return { ok: true, json: async () => ({ path: "snapshot.json" }) };
    if (url.startsWith("/snapshot.json"))
      return { ok: true, text: async () => JSON.stringify({ items: [{ title: "Award date", owns: ["a.html"], brief: "b" }] }) };
    if (url.startsWith("/__run?") && method === "POST") {
      if (refusals > 0) {
        refusals -= 1;
        return { ok: false, status: 409, json: async () => ({ error: '"Quota rules", opened earlier from this plan, finished its turn, but a command it started still runs.', ...busy }) };
      }
      return { ok: true, json: async () => ({ runId: "new1" }) };
    }
    return { ok: true, json: async () => ({}) };
  };
  const scope = {
    apiUrl: (p) => p + "?project=x", fetch, runId: "plan1",
    window: { dispatchEvent() {} }, CustomEvent: function () {},
    held: () => false, splitHeld: () => false, newChatExecution: () => ({}),
    decision, localPicks: [], isAnswered: false, busy: false, key: "decision:" + decision.id, isSinglePick: true,
    setBusy() {}, setError(e) { state.error = e; }, setOrchNote() {},
    setWarning(w) { state.warning = typeof w === "function" ? w(state.warning) : w; },
    setSplitBusy() {}, setSplitRetry() {}, setSplitNote(n) { state.note = n; },
    setSplitBlocker(b) { state.blocker = b; }, loadSplitThreads() {},
    onAnswered(k, v) { state.answered = [k, v]; },
  };
  // splitBlocker is component state: read it live from `state`.
  const names = Object.keys(scope);
  const make = new Function(...names, "state",
    code.replace(/\bsplitBlocker\b(?!\s*=)/g, "state.blocker") +
    "\nreturn { submit, stopBlockerAndExecute };");
  return { ...make(...names.map((n) => scope[n]), state), calls, state };
}

const posts = (calls) => calls.filter((c) => c.method === "POST").map((c) => c.url);

(async () => {
  // 1. Threads open first; the planner hears which ones, the echo stays plain.
  let c = card();
  await c.submit(["execute"]);
  assert.deepStrictEqual(posts(c.calls), ["/__run", "/__run/plan1/user-message", "/__decision/plan-next-4"]);
  assert.strictEqual(c.calls.find(x => x.url === "/__run" && x.body).body.split.card, "plan-next-4");
  let reply = c.calls.find((x) => x.url === "/__run/plan1/user-message").body;
  assert.strictEqual(reply.text, "[decision:plan-next-4] execute - Execute the plan");
  assert.ok(reply.send.startsWith(reply.text + "\n\n[app] Opened 1 split thread, one per item: \"Award date\"."), reply.send);
  assert.deepStrictEqual(c.state.answered, ["decision:plan-next-4", "execute"]);

  // 2. Refused: the planner is told nothing opened, the card offers the stop.
  c = card({ refuseFirst: 1 });
  await c.submit(["execute"]);
  reply = c.calls.find((x) => x.url === "/__run/plan1/user-message").body;
  assert.ok(/\[app\] Could not open the split threads: "Quota rules".* Nothing was built\.$/.test(reply.send), reply.send);
  assert.deepStrictEqual(c.state.blocker, { runId: "old1", title: "Quota rules", turnOver: true });
  assert.ok(c.state.warning.startsWith('Could not start the split threads: "Quota rules"'), c.state.warning);
  assert.deepStrictEqual(c.state.answered, ["decision:plan-next-4", "execute"]);   // the answer still landed

  // 3. "Stop that thread and execute": stop the named thread, then open.
  c.calls.length = 0;
  await c.stopBlockerAndExecute();
  assert.deepStrictEqual(posts(c.calls), ["/__run/old1/stop", "/__run"]);
  assert.strictEqual(c.state.blocker, null);
  assert.ok(/^Opened 1 thread/.test(c.state.note), c.state.note);

  // 4. A thread still mid-turn is named but never offered for a stop.
  c = card({ refuseFirst: 1, busy: { busyRunId: "old1", busyTitle: "Quota rules", busyTurnOver: false } });
  await c.submit(["execute"]);
  assert.strictEqual(c.state.blocker, null);

  // 5. Any other gate answers exactly as before: no fan-out, no `send`.
  c = card({ decision: { id: "art-plate", options: [{ value: "a", label: "Plate A" }] } });
  await c.submit(["a"]);
  assert.deepStrictEqual(posts(c.calls), ["/__run/plan1/user-message", "/__decision/art-plate"]);
  assert.deepStrictEqual(c.calls[0].body, { text: "[decision:art-plate] a - Plate A" });
  console.log("PASS: execute opens first, planner told the outcome, stop-and-execute, mid-turn not offered, other gates unchanged");
})().catch((e) => { console.error("FAIL", e.message || e); process.exit(1); });
