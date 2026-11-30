const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const app = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");

const start = app.indexOf('  "assistant-interview": (p) =>');
const factories = Function("return ({" + app.slice(start, app.indexOf('  "composer": (p)', start)) + "})")();
assert.equal(Object.keys(factories).length, 6);
for (const factory of Object.values(factories)) {
  assert.equal(factory({}).model, "");
  assert.equal(factory({ model: "chosen-model" }).model, "chosen-model");
}

const from = app.indexOf("  const assistantLlm = useCallback(");
const to = app.indexOf("\n  }, []);", from) + "\n  }, []);".length;
const calls = [];
const llm = Function("useCallback", "_resolveLiveModel", "window", "newChatExecution", "apiUrl", "fetch",
  app.slice(from, to) + "\nreturn assistantLlm;")(
  fn => fn, id => id, { TH_MEDIA: { textModels: [{id: "chosen-model", provider: "openai"}] } },
  () => ({ agentId: "codex", model: "gpt-custom" }), url => url,
  async (url, opts) => {
    calls.push([url, JSON.parse(opts.body)]);
    return { ok: true, json: async () => ({ text: "ok" }) };
  });

(async () => {
  const messages = [{ role: "system", content: "Read the material" }, { role: "user", content: "Summarize" }];
  assert.equal(await llm(messages), "ok");
  assert.deepEqual(calls[0], ["/__assistant/tester", {
    agentId: "codex", model: "gpt-custom", system: "Read the material", prompt: "Summarize"
  }]);
  await llm(messages, {model: "chosen-model"});
  assert.equal(calls[1][0], "/__llm_run");
  assert.equal(calls[1][1].model, "chosen-model");
  assert.equal(calls[1][1].provider, "openai");
  console.log("PASS: canvas assistant defaults and explicit model selection");
})().catch(error => { console.error(error); process.exitCode = 1; });
