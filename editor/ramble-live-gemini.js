/* Ramble live voice on the Gemini Live API - the Google twin of ramble-live.js.

   Same contract as ramble-live.js (connect(opts) -> ctl, the same onEvent
   events and onToolCall hook), so RambleView swaps providers without caring
   which one is talking. The wire is different:
     1. POST <sessionUrl> (the daemon, /__voice/gemini/session) mints a
        single-use ephemeral token from the Gemini key saved in Woven - the
        real key never reaches the page.
     2. The page opens a WebSocket straight to Google
        (BidiGenerateContentConstrained?access_token=...), sends `setup` with
        instructions, tools, voice and VAD, and waits for setupComplete.
     3. Mic audio is captured by an AudioWorklet, downsampled to 16 kHz PCM16
        and streamed as realtimeInput.audio. The reply arrives as 24 kHz PCM16
        chunks that are scheduled back to back on an AudioContext.

   Tools run IN THE PAGE: a toolCall's functions go to opts.onToolCall and the
   results return as one toolResponse. A result's `image` (a data URL) is sent
   first as a realtimeInput video frame, which is the documented way to show
   the Live model a picture mid-session, so it is in context when the model
   resumes after the response.

   Sessions outlive one socket: the server sends goAway before its ~10 minute
   connection limit, and sessionResumptionUpdate handles let a new socket pick
   the same conversation up. contextWindowCompression lifts the 15 minute
   audio session cap. Wire facts: ai.google.dev/api/live (checked 2026-10). */

const LIVE_WS = 'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.%V.GenerativeService.BidiGenerateContentConstrained';
const DEFAULT_MODEL = 'gemini-3.8-live';

function safeJson(s) {
  try { return JSON.parse(s); } catch { return null; }
}

function analyserLevel(an, buf) {
  if (!an) return 0;
  an.getByteTimeDomainData(buf);
  let sum = 0;
  for (let i = 0; i < buf.length; i++) {
    const v = (buf[i] - 128) / 128;
    sum += v * v;
  }
  return Math.min(1, Math.sqrt(sum / buf.length) * 3);
}

function bytesToBase64(bytes) {
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}

function base64ToInt16(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Int16Array(bytes.buffer, 0, bytes.length >> 1);
}

// JSON Schema (the OpenAI-style tool parameters RambleView declares) -> the
// Gemini Schema subset: upper-case types, a key whitelist, and a nullable flag
// for ["x","null"] unions. Unknown keys would close the socket with 1007.
const SCHEMA_KEYS = ['description', 'enum', 'format', 'minimum', 'maximum', 'minItems', 'maxItems',
  'minLength', 'maxLength', 'pattern', 'required', 'nullable', 'title'];
function toGeminiSchema(s) {
  if (!s || typeof s !== 'object') return s;
  const out = {};
  let type = s.type;
  if (Array.isArray(type)) {
    if (type.includes('null')) out.nullable = true;
    type = type.find((t) => t !== 'null');
  }
  if (type) out.type = String(type).toUpperCase();
  for (const k of SCHEMA_KEYS) if (s[k] !== undefined) out[k] = s[k];
  if (s.properties) {
    out.properties = {};
    for (const [k, v] of Object.entries(s.properties)) out.properties[k] = toGeminiSchema(v);
  }
  if (s.items) out.items = toGeminiSchema(s.items);
  if (Array.isArray(s.anyOf)) out.anyOf = s.anyOf.map(toGeminiSchema);
  return out;
}

// Mic capture worklet: downsample whatever rate the context runs at to
// 16 kHz (box filter, fine for speech) and post ~32 ms Int16 chunks.
const CAPTURE_WORKLET = `
class WovenPcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.acc = 0; this.n = 0; this.pos = 0;
    this.buf = new Int16Array(512); this.fill = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.acc += ch[i]; this.n++; this.pos++;
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio;
        const v = Math.max(-1, Math.min(1, this.acc / this.n));
        this.acc = 0; this.n = 0;
        this.buf[this.fill++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        if (this.fill === this.buf.length) { this.port.postMessage(this.buf.slice(0)); this.fill = 0; }
      }
    }
    return true;
  }
}
registerProcessor('woven-pcm16', WovenPcm16);
`;

async function mintToken(o, body) {
  const r = await fetch(o.sessionUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const sess = await r.json().catch(() => null);
  if (!r.ok || !sess || !sess.value) {
    const err = new Error((sess && sess.error) || ('Live voice session failed (' + r.status + ')'));
    err.needsKey = !!(sess && sess.needsKey);
    throw err;
  }
  return sess;
}

async function connect(opts) {
  const o = opts || {};
  const emit = (evt) => { try { o.onEvent && o.onEvent(evt); } catch {} };
  emit({ type: 'status', status: 'connecting' });
  const fail = (e) => {
    emit({ type: 'status', status: 'closed' });
    throw (e instanceof Error ? e : new Error(String(e)));
  };

  // 1. Microphone first: the token must open its socket within the server's
  // new-session window, so a slow permission prompt must not eat into it.
  let mic = null;
  const audioBase = { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  try {
    mic = await navigator.mediaDevices.getUserMedia({
      audio: o.micDeviceId ? { ...audioBase, deviceId: { exact: o.micDeviceId } } : audioBase,
    });
  } catch {
    if (o.micDeviceId) {
      try { mic = await navigator.mediaDevices.getUserMedia({ audio: audioBase }); } catch {}
    }
    if (!mic) fail(new Error('Microphone unavailable - allow mic access for this site'));
  }
  const micTrack = mic.getAudioTracks()[0];
  const micLabel = (micTrack && micTrack.label) || '';
  let unhook = () => {};
  const stopMic = () => { unhook(); try { mic.getTracks().forEach((t) => t.stop()); } catch {} };

  // 2. Ephemeral token from the daemon.
  let sess;
  try {
    sess = await mintToken(o, { model: o.model || undefined, voice: o.voice || undefined });
  } catch (e) {
    stopMic();
    fail(e);
  }
  const model = sess.model || o.model || DEFAULT_MODEL;
  const voice = sess.voice || o.voice || '';
  // The extended-thinking model rejects BLOCKING functions; the others wait
  // for our result before speaking again, which is what the drawing tools want.
  const blocking = !/extended-thinking/.test(model);

  // 3. Audio graph: one context for capture and playback.
  let ac;
  try {
    ac = new (window.AudioContext || window.webkitAudioContext)();
    // Not awaited: without a click a held-back context's resume() waits for
    // one (Ramble starts the talk on entry); the first key or click resumes.
    if (ac.state === 'suspended') ac.resume().catch(() => {});
  } catch (e) {
    stopMic();
    fail(new Error('Audio is unavailable in this browser'));
  }
  const unlock = () => { try { if (ac.state === 'suspended') ac.resume().catch(() => {}); } catch {} };
  window.addEventListener('pointerdown', unlock, true);
  window.addEventListener('keydown', unlock, true);
  unhook = () => {
    window.removeEventListener('pointerdown', unlock, true);
    window.removeEventListener('keydown', unlock, true);
  };
  const micAn = ac.createAnalyser();
  micAn.fftSize = 512;
  const outAn = ac.createAnalyser();
  outAn.fftSize = 512;
  const outGain = ac.createGain();
  outGain.connect(outAn);
  outAn.connect(ac.destination);
  const micBuf = new Uint8Array(512), outBuf = new Uint8Array(512);
  const src = ac.createMediaStreamSource(mic);
  src.connect(micAn);
  let worklet = null;
  try {
    const url = URL.createObjectURL(new Blob([CAPTURE_WORKLET], { type: 'application/javascript' }));
    await ac.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    worklet = new AudioWorkletNode(ac, 'woven-pcm16');
    src.connect(worklet);
    // A worklet only runs while connected toward the destination; route it
    // through a muted gain so nothing of the mic is heard.
    const sink = ac.createGain();
    sink.gain.value = 0;
    worklet.connect(sink);
    sink.connect(ac.destination);
  } catch (e) {
    stopMic();
    try { ac.close(); } catch {}
    fail(new Error('Could not start audio capture: ' + ((e && e.message) || e)));
  }

  // ── playback ────────────────────────────────────────────────────────────
  const playing = new Set();
  let playHead = 0;
  let speaking = false;
  let dropAudio = false;    // after a local interrupt, until the turn ends
  const setSpeaking = (on) => {
    if (speaking === on) return;
    speaking = on;
    emit({ type: 'speaking', on });
  };
  const flushPlayback = () => {
    for (const node of playing) { try { node.stop(); } catch {} }
    playing.clear();
    playHead = 0;
    setSpeaking(false);
  };
  const playPcm = (b64) => {
    if (dropAudio) return;
    const pcm = base64ToInt16(b64);
    if (!pcm.length) return;
    const buf = ac.createBuffer(1, pcm.length, 24000);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
    const node = ac.createBufferSource();
    node.buffer = buf;
    node.connect(outGain);
    const at = Math.max(ac.currentTime + 0.02, playHead);
    node.start(at);
    playHead = at + buf.duration;
    playing.add(node);
    node.onended = () => {
      playing.delete(node);
      if (!playing.size) setSpeaking(false);
    };
    setSpeaking(true);
  };

  // ── socket ──────────────────────────────────────────────────────────────
  let ws = null;
  let closed = false;
  let status = 'connecting';
  let ready = false;
  let muted = false;
  let streamEnded = false;
  let resumeHandle = null;
  let reconnecting = false;
  const setStatus = (s) => { status = s; emit({ type: 'status', status: s }); };
  const send = (obj) => {
    if (!ws || ws.readyState !== 1 || !ready) return false;
    try { ws.send(JSON.stringify(obj)); return true; } catch { return false; }
  };

  const setupMessage = () => {
    const decls = (o.tools || []).map((t) => {
      const d = { name: t.name, description: t.description || '' };
      if (t.parameters) d.parameters = toGeminiSchema(t.parameters);
      if (blocking) d.behavior = 'BLOCKING';
      return d;
    });
    const setup = {
      model: 'models/' + model,
      generationConfig: {
        responseModalities: ['AUDIO'],
        mediaResolution: 'MEDIA_RESOLUTION_LOW',
      },
      systemInstruction: { parts: [{ text: o.instructions || '' }] },
      // Think-out-loud pacing, like the OpenAI path's low-eagerness semantic
      // VAD: low sensitivity at both ends and a long trailing silence.
      realtimeInputConfig: {
        automaticActivityDetection: {
          startOfSpeechSensitivity: 'START_SENSITIVITY_LOW',
          endOfSpeechSensitivity: 'END_SENSITIVITY_LOW',
          silenceDurationMs: 900,
        },
      },
      inputAudioTranscription: {},
      outputAudioTranscription: {},
      contextWindowCompression: { slidingWindow: {} },
      sessionResumption: resumeHandle ? { handle: resumeHandle } : {},
    };
    if (voice) setup.generationConfig.speechConfig = { voiceConfig: { prebuiltVoiceConfig: { voiceName: voice } } };
    if (decls.length) setup.tools = [{ functionDeclarations: decls }];
    return { setup };
  };

  // ── tool calls ──────────────────────────────────────────────────────────
  const cancelled = new Set();
  const runCalls = async (calls) => {
    const responses = [];
    const images = [];
    await Promise.all(calls.map(async (c) => {
      const name = c.name || '';
      const args = (c.args && typeof c.args === 'object') ? c.args : {};
      emit({ type: 'tool', name, args, phase: 'start' });
      let result;
      try {
        result = o.onToolCall ? await o.onToolCall(name, args) : { error: 'no tool handler' };
      } catch (e) {
        result = { error: String((e && e.message) || e) };
      }
      const res = (result && typeof result === 'object') ? result : { result };
      const out = { ...res };
      delete out.image;
      emit({ type: 'tool', name, args, phase: out.error ? 'error' : 'done', result: out });
      if (cancelled.has(c.id)) return;
      if (res.image) {
        images.push(res.image);
        out.image_note = 'The snapshot was just sent to you as a video frame; look at it.';
      }
      const fr = { id: c.id, name, response: out };
      if (!blocking) fr.scheduling = 'WHEN_IDLE';
      responses.push(fr);
    }));
    for (const url of images) {
      const m = /^data:([^;,]+);base64,(.*)$/.exec(url || '');
      if (m) send({ realtimeInput: { video: { data: m[2], mimeType: m[1] } } });
    }
    if (responses.length) send({ toolResponse: { functionResponses: responses } });
    for (const c of calls) cancelled.delete(c.id);
  };

  // ── server messages ─────────────────────────────────────────────────────
  let userPartial = '';
  let asstPartial = '';
  let listening = false;
  const setListening = (on) => {
    if (listening === on) return;
    listening = on;
    emit({ type: 'listening', on });
  };
  const finishUser = () => {
    if (userPartial.trim()) emit({ type: 'user', text: userPartial.trim(), final: true });
    userPartial = '';
    setListening(false);
  };
  const finishAssistant = () => {
    if (asstPartial.trim()) emit({ type: 'assistant', text: asstPartial.trim(), final: true });
    asstPartial = '';
  };
  const decoder = new TextDecoder();
  let onReady = null;

  const handle = (msg) => {
    if (!msg || typeof msg !== 'object') return;
    if (msg.setupComplete) {
      ready = true;
      if (onReady) { onReady(); onReady = null; }
      if (status !== 'live') setStatus('live');
      return;
    }
    if (msg.sessionResumptionUpdate) {
      const u = msg.sessionResumptionUpdate;
      if (u.resumable && u.newHandle) resumeHandle = u.newHandle;
    }
    if (msg.goAway) {
      reconnect();
      return;
    }
    if (msg.toolCallCancellation) {
      for (const id of msg.toolCallCancellation.ids || []) cancelled.add(id);
    }
    if (msg.toolCall) {
      finishUser();
      const calls = (msg.toolCall.functionCalls || []).filter((c) => c && c.id);
      if (calls.length) runCalls(calls);
    }
    const sc = msg.serverContent;
    if (!sc) return;
    if (sc.inputTranscription && sc.inputTranscription.text) {
      userPartial += sc.inputTranscription.text;
      setListening(true);
      emit({ type: 'user', text: userPartial, final: false });
    }
    if (sc.interrupted) {
      // The user barged in: drop what is queued and let their turn run.
      flushPlayback();
      finishAssistant();
    }
    const parts = (sc.modelTurn && sc.modelTurn.parts) || [];
    for (const p of parts) {
      const d = p && p.inlineData;
      if (d && d.data && /^audio\//.test(d.mimeType || '')) {
        if (userPartial) finishUser();
        playPcm(d.data);
      }
    }
    if (sc.outputTranscription && sc.outputTranscription.text) {
      if (userPartial) finishUser();
      asstPartial += sc.outputTranscription.text;
      emit({ type: 'assistant', text: asstPartial, final: false });
    }
    if (sc.turnComplete) {
      finishUser();
      finishAssistant();
      dropAudio = false;
    }
  };

  const openSocket = (token, apiVersion) => new Promise((resolve, reject) => {
    const url = LIVE_WS.replace('%V', apiVersion || 'v1beta') + '?access_token=' + encodeURIComponent(token);
    const sock = new WebSocket(url);
    sock.binaryType = 'arraybuffer';
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      try { sock.close(); } catch {}
      reject(new Error('Gemini Live did not answer the setup in time'));
    }, 15000);
    onReady = () => { if (!settled) { settled = true; clearTimeout(timer); resolve(sock); } };
    sock.onopen = () => {
      try { sock.send(JSON.stringify(setupMessage())); } catch {}
    };
    sock.onmessage = (e) => {
      if (sock !== ws) return;
      const text = typeof e.data === 'string' ? e.data : decoder.decode(e.data);
      handle(safeJson(text));
    };
    sock.onclose = (e) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        // Auth and argument errors arrive as a 1007 close right after the
        // upgrade, never as an HTTP error, so the close reason is the message.
        reject(new Error('Gemini Live closed the connection' + (e && e.reason ? ': ' + e.reason : ' (' + (e && e.code) + ')')));
        return;
      }
      if (sock !== ws || closed || reconnecting) return;
      ready = false;
      flushPlayback();
      if (e && e.reason && e.code !== 1000) emit({ type: 'error', message: e.reason });
      setStatus('dropped');
    };
    ws = sock;
  });

  // goAway: the server is about to end this socket. Resume the same session
  // on a fresh one; with no handle yet, report a drop the UI can recover from.
  const reconnect = async () => {
    if (reconnecting || closed) return;
    if (!resumeHandle) return;
    reconnecting = true;
    const old = ws;
    ready = false;
    try {
      const next = await mintToken(o, { model, voice: voice || undefined });
      await openSocket(next.value, next.apiVersion);
      try { old && old.close(1000); } catch {}
    } catch (e) {
      try { old && old.close(1000); } catch {}
      if (!closed) {
        emit({ type: 'error', message: String((e && e.message) || e) });
        setStatus('dropped');
      }
    } finally {
      reconnecting = false;
    }
  };

  try {
    await openSocket(sess.value, sess.apiVersion);
  } catch (e) {
    closed = true;
    stopMic();
    try { ac.close(); } catch {}
    fail(e);
  }

  worklet.port.onmessage = (e) => {
    if (closed || !ready) return;
    if (muted) {
      // Tell the server the stream paused so its VAD closes the turn
      // instead of waiting on silence that never comes.
      if (!streamEnded) streamEnded = send({ realtimeInput: { audioStreamEnd: true } });
      return;
    }
    streamEnded = false;
    const pcm = e.data;
    send({ realtimeInput: { audio: { data: bytesToBase64(new Uint8Array(pcm.buffer)), mimeType: 'audio/pcm;rate=16000' } } });
  };

  const ctl = {
    model,
    micLabel,
    status: () => status,
    setMuted(m) { muted = !!m; },
    // Live has no supported mid-session system-instruction swap, so a late
    // context change (the prototype list arriving) rides as a silent user
    // turn: turnComplete:false adds it to context without asking for a reply.
    updateInstructions(text) {
      o.instructions = text;
      send({ clientContent: { turns: [{ role: 'user', parts: [{ text: '[Updated context - no reply needed]\n' + text }] }], turnComplete: false } });
    },
    sendText(text) {
      if (!text) return;
      send({ clientContent: { turns: [{ role: 'user', parts: [{ text }] }], turnComplete: true } });
    },
    // Barge-in from the UI: silence what is queued and mute the rest of the
    // current reply (there is no cancel message while server VAD is on).
    interrupt() {
      flushPlayback();
      dropAudio = true;
    },
    micLevel: () => analyserLevel(micAn, micBuf),
    outLevel: () => analyserLevel(outAn, outBuf),
    close() {
      if (closed) return;
      closed = true;
      try { ws && ws.close(1000); } catch {}
      try { worklet && worklet.disconnect(); } catch {}
      flushPlayback();
      stopMic();
      try { ac.close(); } catch {}
      setStatus('closed');
    },
  };
  return ctl;
}

export const RambleLiveGemini = { connect, toGeminiSchema };
export default RambleLiveGemini;
