// Gemini Live client (ramble-live-gemini.js) against fake browser APIs: no
// network, no mic. Run: node editor/tests/test-ramble-live-gemini.cjs
const assert = require("assert");
const path = require("path");
const { pathToFileURL } = require("url");

const sockets = [];
const fetches = [];
let worklet = null;

class FakeSocket {
  constructor(url) {
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    sockets.push(this);
    setTimeout(() => { this.readyState = 1; this.onopen && this.onopen(); }, 0);
  }
  send(text) { this.sent.push(JSON.parse(text)); }
  close(code) { this.readyState = 3; this.closedWith = code; }
  serve(obj) { this.onmessage && this.onmessage({ data: new TextEncoder().encode(JSON.stringify(obj)).buffer }); }
  drop(code, reason) { this.readyState = 3; this.onclose && this.onclose({ code, reason }); }
}

class FakeNode {
  constructor() { this.port = {}; this.gain = { value: 1 }; }
  connect() {} disconnect() {}
  getByteTimeDomainData(buf) { buf.fill(128); }
  start() {} stop() { this.stopped = true; }
}
class FakeAudioContext {
  constructor() { this.state = "running"; this.currentTime = 0; this.destination = new FakeNode();
    this.audioWorklet = { addModule: async () => {} }; }
  createAnalyser() { return new FakeNode(); }
  createGain() { return new FakeNode(); }
  createMediaStreamSource() { return new FakeNode(); }
  createBuffer(_ch, n, rate) { const data = new Float32Array(n); return { duration: n / rate, getChannelData: () => data }; }
  createBufferSource() { const n = new FakeNode(); FakeAudioContext.sources.push(n); return n; }
  resume() { return Promise.resolve(); }
  close() { this.closed = true; }
}
FakeAudioContext.sources = [];

globalThis.WebSocket = FakeSocket;
globalThis.AudioContext = FakeAudioContext;
globalThis.AudioWorkletNode = class extends FakeNode { constructor() { super(); worklet = this; } };
globalThis.window = globalThis;
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { mediaDevices: {
  getUserMedia: async () => ({ getAudioTracks: () => [{ label: "Mac mic", enabled: true }], getTracks: () => [{ stop() {} }] }),
} } });
globalThis.fetch = async (url, init) => {
  fetches.push({ url, body: JSON.parse(init.body) });
  return { ok: true, status: 200, json: async () => ({ ok: true, value: "auth_tokens/t" + fetches.length,
    apiVersion: "v1beta", model: "gemini-3.8-live", voice: "Kore" }) };
};

const tick = () => new Promise((r) => setTimeout(r, 5));

(async () => {
  const mod = await import(pathToFileURL(path.join(__dirname, "..", "ramble-live-gemini.js")).href);
  const RL = mod.RambleLiveGemini;

  // Schema conversion for the Gemini Schema subset.
  const g = RL.toGeminiSchema({ type: "object", additionalProperties: false, required: ["a"], properties: {
    a: { type: "string", enum: ["x", "y"] }, b: { type: ["number", "null"], minimum: 0 },
    c: { type: "array", minItems: 2, items: { type: "object", properties: { t: { type: "string" } } } } } });
  assert.deepStrictEqual(g, { type: "OBJECT", required: ["a"], properties: {
    a: { type: "STRING", enum: ["x", "y"] }, b: { nullable: true, type: "NUMBER", minimum: 0 },
    c: { type: "ARRAY", minItems: 2, items: { type: "OBJECT", properties: { t: { type: "STRING" } } } } } });

  const events = [];
  const toolCalls = [];
  const pending = RL.connect({
    sessionUrl: "/__voice/gemini/session",
    instructions: "be a partner",
    tools: [{ name: "look_at_canvas", description: "look", parameters: { type: "object", properties: {} } },
            { name: "add_note", description: "note", parameters: { type: "object", properties: { text: { type: "string" } }, required: ["text"] } }],
    onEvent: (e) => events.push(e),
    onToolCall: async (name, args) => {
      toolCalls.push([name, args]);
      return name === "look_at_canvas" ? { ok: true, labels: { 1: "n1" }, image: "data:image/jpeg;base64,QUJD" } : { ok: true, id: "n2" };
    },
  });
  await tick();
  const ws = sockets[0];
  assert.ok(ws.url.includes("v1beta.GenerativeService.BidiGenerateContentConstrained?access_token=auth_tokens%2Ft1"));
  const setup = ws.sent[0].setup;
  assert.strictEqual(setup.model, "models/gemini-3.8-live");
  assert.deepStrictEqual(setup.generationConfig.responseModalities, ["AUDIO"]);
  assert.strictEqual(setup.generationConfig.speechConfig.voiceConfig.prebuiltVoiceConfig.voiceName, "Kore");
  assert.strictEqual(setup.systemInstruction.parts[0].text, "be a partner");
  assert.strictEqual(setup.tools[0].functionDeclarations[1].parameters.type, "OBJECT");
  assert.strictEqual(setup.tools[0].functionDeclarations[0].behavior, "BLOCKING");
  assert.deepStrictEqual(setup.inputAudioTranscription, {});
  assert.ok(setup.contextWindowCompression && setup.sessionResumption);

  // Mic audio is wired only once setupComplete arrives.
  assert.strictEqual(typeof worklet.port.onmessage, "undefined");
  assert.strictEqual(ws.sent.length, 1);
  ws.serve({ setupComplete: {} });
  const ctl = await pending;
  assert.strictEqual(ctl.status(), "live");
  worklet.port.onmessage({ data: new Int16Array([1, 2, 3]) });
  const audio = ws.sent[1].realtimeInput.audio;
  assert.strictEqual(audio.mimeType, "audio/pcm;rate=16000");
  assert.strictEqual(audio.data, Buffer.from(new Int16Array([1, 2, 3]).buffer).toString("base64"));

  // Muting sends one audioStreamEnd, then nothing.
  ctl.setMuted(true);
  worklet.port.onmessage({ data: new Int16Array([4]) });
  worklet.port.onmessage({ data: new Int16Array([5]) });
  assert.deepStrictEqual(ws.sent.slice(2), [{ realtimeInput: { audioStreamEnd: true } }]);
  ctl.setMuted(false);

  // Transcripts and audio.
  ws.serve({ serverContent: { inputTranscription: { text: "draw a " } } });
  ws.serve({ serverContent: { inputTranscription: { text: "flow" } } });
  const pcm = Buffer.from(new Int16Array([100, -100, 0, 50]).buffer).toString("base64");
  ws.serve({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: pcm } }] },
                              outputTranscription: { text: "Sure" } } });
  ws.serve({ serverContent: { turnComplete: true } });
  assert.deepStrictEqual(events.filter(e => e.type === "user" && e.final), [{ type: "user", text: "draw a flow", final: true }]);
  assert.deepStrictEqual(events.filter(e => e.type === "assistant" && e.final), [{ type: "assistant", text: "Sure", final: true }]);
  assert.ok(events.some(e => e.type === "speaking" && e.on));
  assert.strictEqual(FakeAudioContext.sources.length, 1);

  // Barge-in flushes queued audio.
  ws.serve({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: pcm } }] } } });
  ws.serve({ serverContent: { interrupted: true } });
  assert.ok(FakeAudioContext.sources[1].stopped);
  assert.deepStrictEqual(events.filter(e => e.type === "speaking").slice(-1), [{ type: "speaking", on: false }]);

  // Tool calls: the image goes first as a video frame, then ONE toolResponse.
  const before = ws.sent.length;
  ws.serve({ toolCall: { functionCalls: [{ id: "c1", name: "look_at_canvas", args: {} },
                                         { id: "c2", name: "add_note", args: { text: "hi" } }] } });
  await tick();
  const after = ws.sent.slice(before);
  assert.deepStrictEqual(after[0], { realtimeInput: { video: { data: "QUJD", mimeType: "image/jpeg" } } });
  const resp = after[1].toolResponse.functionResponses;
  assert.deepStrictEqual(resp.map(r => [r.id, r.name]).sort(), [["c1", "look_at_canvas"], ["c2", "add_note"]]);
  assert.strictEqual(resp.find(r => r.id === "c1").response.image, undefined);
  assert.deepStrictEqual(toolCalls.map(c => c[0]).sort(), ["add_note", "look_at_canvas"]);

  // A cancelled call gets no response.
  const before2 = ws.sent.length;
  ws.serve({ toolCall: { functionCalls: [{ id: "c3", name: "add_note", args: { text: "x" } }] } });
  ws.serve({ toolCallCancellation: { ids: ["c3"] } });
  await tick();
  assert.strictEqual(ws.sent.length, before2);

  // goAway resumes the same session on a fresh socket and token.
  ws.serve({ sessionResumptionUpdate: { newHandle: "h-1", resumable: true } });
  ws.serve({ goAway: { timeLeft: "5s" } });
  await tick();
  const ws2 = sockets[1];
  assert.ok(ws2, "a second socket opened");
  assert.strictEqual(ws2.sent[0].setup.sessionResumption.handle, "h-1");
  assert.strictEqual(fetches[1].body.model, "gemini-3.8-live");
  ws2.serve({ setupComplete: {} });
  await tick();
  assert.strictEqual(ws.closedWith, 1000);
  ws.drop(1000, "");                    // the old socket closing is not a drop
  assert.strictEqual(ctl.status(), "live");

  // A server-side close after setup is a recoverable drop.
  ws2.drop(1011, "Internal error");
  assert.strictEqual(ctl.status(), "dropped");
  assert.ok(events.some(e => e.type === "error" && e.message === "Internal error"));
  ctl.close();
  assert.strictEqual(ctl.status(), "closed");

  // Bad auth closes with 1007 right after the upgrade: connect rejects with the reason.
  const failing = RL.connect({ sessionUrl: "/s", tools: [], onEvent: () => {} });
  await tick();
  sockets[sockets.length - 1].drop(1007, "Missing or malformed auth token");
  await assert.rejects(failing, /Missing or malformed auth token/);

  // The extended-thinking model takes no BLOCKING functions.
  globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => ({ value: "auth_tokens/x", model: "gemini-3.8-live-extended-thinking" }) });
  const et = RL.connect({ sessionUrl: "/s", tools: [{ name: "f", description: "", parameters: { type: "object", properties: {} } }], onEvent: () => {} });
  await tick();
  const ws3 = sockets[sockets.length - 1];
  assert.strictEqual(ws3.sent[0].setup.tools[0].functionDeclarations[0].behavior, undefined);
  ws3.serve({ setupComplete: {} });
  (await et).close();

  console.log("PASS: setup shape, mic gating + mute, transcripts, barge-in, tool/image ordering, cancellation, goAway resume, drops, auth close, extended-thinking");
})().catch((e) => { console.error("FAIL:", e && e.stack || e); process.exit(1); });
