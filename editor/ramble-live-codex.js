/* Ramble live voice on the user's ChatGPT plan, through Codex - the third
   engine next to ramble-live.js (OpenAI Realtime, API key) and
   ramble-live-gemini.js (Gemini Live). Same connect() contract.

   How it differs: Codex's voice protocol (realtime v3) gives the voice model
   no tools. It hears the user, speaks, and hands every request to Codex
   ("delegation"). Codex runs a turn on a throwaway thread whose tools are
   Ramble's board tools, so a tool call reaches the page through the daemon:
     1. The page makes the WebRTC offer (mic track + "oai-events" channel) and
        POSTs it to <sessionUrl> (/__voice/codex/session) with the worker and
        voice instructions and the tool list. The daemon starts Codex, which
        opens the call on the ChatGPT plan and returns the SDP answer.
     2. Audio and the data channel then run straight between the page and
        OpenAI. The channel carries captions only (v3 events).
     3. GET /__voice/codex/events long-polls Codex's tool calls; each runs
        through opts.onToolCall and the result goes back with POST
        /__voice/codex/tool_result. A result `image` (data URL) is passed to
        Codex as an image, which is how it looks at the canvas.

   Slower than the API engines by design: a board action waits for a Codex
   turn (about 3s) instead of a direct tool call. updateInstructions() only
   reaches the Codex thread; the voice model's instructions are fixed when
   the call opens (v3 rejects later changes).

   UI hooks through opts.onEvent(evt), as in ramble-live.js:
     status / user / assistant / listening / speaking / tool / error. */

const VOICE_PROMPT = [
  "You are the voice of Woven's Ramble whiteboard partner. The user thinks out loud while sketching on an endless canvas.",
  "A board assistant does all the work on the canvas: diagrams, notes, pictures, picture sequences, prototypes, web pages, moving and removing things, and looking at the screen. You cannot see or change the board yourself.",
  "Hand every request that should add to, change or inspect the board to the assistant, also when the user only implies it (thinking out loud about a flow, a story or an idea worth putting down). Pass the user's words on as you heard them.",
  "Speak briefly: a few words of acknowledgement, then let the assistant's result speak. Never say something is done before the assistant reports it. Never invent what is on the board.",
  "Never read code, URLs, ids or diagram source aloud. Reply in the language the user speaks.",
].join("\n");

const WORKER_HEADER = [
  "You are the hands of a live voice partner on a whiteboard. A voice model talks with the user and passes you each request as a <realtime_delegation> with the request and the recent transcript.",
  "Act on the board at once with your tools. Never ask questions back, never write files or run commands: you have only the board tools.",
  "Your final message is spoken to the user by the voice model: one short plain sentence saying what changed on the board, no ids, code or URLs.",
  "",
  "The rules the voice partner follows (apply them to what you put on the board):",
  "",
].join("\n");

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

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function connect(opts) {
  const o = opts || {};
  const emit = (evt) => { try { o.onEvent && o.onEvent(evt); } catch {} };
  emit({ type: 'status', status: 'connecting' });

  const base = new URL(o.sessionUrl, location.href);
  const routeUrl = (op, params) => {
    const u = new URL(base.toString());
    u.pathname = u.pathname.replace(/session$/, op);
    for (const [k, v] of Object.entries(params || {})) u.searchParams.set(k, String(v));
    return u.toString();
  };
  const post = (op, body) => fetch(routeUrl(op), {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });

  // 1. Microphone (echo cancellation keeps the partner's own voice out).
  let mic = null;
  const audioBase = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  try {
    mic = await navigator.mediaDevices.getUserMedia({
      audio: o.micDeviceId ? { ...audioBase, deviceId: { exact: o.micDeviceId } } : audioBase,
    });
  } catch (e) {
    if (o.micDeviceId) {
      try { mic = await navigator.mediaDevices.getUserMedia({ audio: audioBase }); } catch {}
    }
    if (!mic) {
      emit({ type: 'status', status: 'closed' });
      throw new Error('Microphone unavailable - allow mic access for this site');
    }
  }
  const micTrack = mic.getAudioTracks()[0];
  const micLabel = (micTrack && micTrack.label) || '';

  const pc = new RTCPeerConnection();
  const audioEl = document.createElement('audio');
  audioEl.autoplay = true;
  let ac = null, micAn = null, outAn = null;
  const micBuf = new Uint8Array(512), outBuf = new Uint8Array(512);
  try {
    ac = new (window.AudioContext || window.webkitAudioContext)();
    micAn = ac.createAnalyser();
    micAn.fftSize = 512;
    ac.createMediaStreamSource(mic).connect(micAn);
  } catch {}
  const unlock = () => {
    try { if (ac && ac.state === 'suspended') ac.resume().catch(() => {}); } catch {}
    try { if (audioEl.srcObject && audioEl.paused) audioEl.play().catch(() => {}); } catch {}
  };
  const unhook = () => {
    window.removeEventListener('pointerdown', unlock, true);
    window.removeEventListener('keydown', unlock, true);
  };
  window.addEventListener('pointerdown', unlock, true);
  window.addEventListener('keydown', unlock, true);
  pc.ontrack = (e) => {
    const stream = e.streams && e.streams[0];
    if (!stream) return;
    audioEl.srcObject = stream;
    try { audioEl.play().catch(() => {}); } catch {}
    try {
      if (ac && !outAn) {
        outAn = ac.createAnalyser();
        outAn.fftSize = 512;
        ac.createMediaStreamSource(stream).connect(outAn);
      }
    } catch {}
  };
  pc.addTrack(micTrack, mic);
  const dc = pc.createDataChannel('oai-events');

  let closed = false;
  let status = 'connecting';
  let sessionId = null;
  let sessModel = null;
  const setStatus = (s) => { if (status === s) return; status = s; emit({ type: 'status', status: s }); };
  const teardown = () => {
    unhook();
    try { dc.close(); } catch {}
    try { pc.close(); } catch {}
    try { mic.getTracks().forEach((t) => t.stop()); } catch {}
    try { audioEl.srcObject = null; } catch {}
    try { ac && ac.close(); } catch {}
  };
  const drop = () => {
    if (closed) return;
    closed = true;
    teardown();
    if (sessionId) post('stop', { id: sessionId }).catch(() => {});
    setStatus('dropped');
  };

  // ── captions from the data channel (v3 events) ─────────────────────────
  let userPartial = '';
  let asstPartial = '';
  dc.onmessage = (e) => {
    const ev = safeJson(e.data);
    if (!ev || !ev.type) return;
    switch (ev.type) {
      case 'session.started':
      case 'session.updated':
        if (!closed) setStatus('live');
        break;
      case 'input_transcript.added':
        userPartial += (ev.item && ev.item.text) || '';
        emit({ type: 'user', text: userPartial.trim(), final: false });
        break;
      case 'output_transcript.added':
        asstPartial += (ev.item && ev.item.text) || '';
        emit({ type: 'assistant', text: asstPartial.trim(), final: false });
        break;
      case 'turn.created': {
        const t = ev.turn || {};
        if (t.role === 'user') emit({ type: 'listening', on: true });
        else if (t.role === 'assistant') emit({ type: 'speaking', on: true });
        break;
      }
      case 'turn.done': {
        const t = ev.turn || {};
        if (t.role === 'user') {
          emit({ type: 'user', text: String(t.transcript || userPartial).trim(), final: true });
          emit({ type: 'listening', on: false });
          userPartial = '';
        } else if (t.role === 'assistant') {
          emit({ type: 'assistant', text: String(t.transcript || asstPartial).trim(), final: true });
          emit({ type: 'speaking', on: false });
          asstPartial = '';
        }
        break;
      }
      case 'error': {
        const msg = (ev.error && (ev.error.message || ev.error.code)) || 'Codex voice error';
        emit({ type: 'error', message: String(msg) });
        break;
      }
      default:
        break;
    }
  };
  pc.onconnectionstatechange = () => {
    const st = pc.connectionState;
    if (st === 'failed' || st === 'disconnected' || st === 'closed') drop();
  };

  // 2. Offer -> daemon -> Codex -> answer.
  try {
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    const tools = (o.tools || []).map((t) => ({
      name: t.name, description: t.description, inputSchema: t.parameters || { type: 'object', properties: {} },
    }));
    const r = await post('session', {
      sdp: offer.sdp,
      instructions: WORKER_HEADER + (o.instructions || ''),
      voicePrompt: VOICE_PROMPT,
      tools,
      model: o.model || undefined,
    });
    const j = await r.json().catch(() => null);
    if (!r.ok || !j || !j.sdp) {
      const err = new Error((j && j.error) || ('ChatGPT plan voice failed (' + r.status + ')'));
      err.needsKey = !!(j && j.needsKey);
      throw err;
    }
    sessionId = j.id;
    sessModel = j.model || null;
    await pc.setRemoteDescription({ type: 'answer', sdp: j.sdp });
  } catch (e) {
    closed = true;
    teardown();
    if (sessionId) post('stop', { id: sessionId }).catch(() => {});
    emit({ type: 'status', status: 'closed' });
    throw (e instanceof Error ? e : new Error(String(e)));
  }

  // 3. Tool calls from Codex, over long-polls.
  const runTool = async (ev) => {
    const name = ev.name || '';
    const args = ev.args || {};
    emit({ type: 'tool', name, args, phase: 'start' });
    let result;
    try {
      result = o.onToolCall ? await o.onToolCall(name, args) : { error: 'no tool handler' };
    } catch (err) {
      result = { error: String((err && err.message) || err) };
    }
    const res = (result && typeof result === 'object') ? result : { result };
    const shown = { ...res };
    delete shown.image;
    emit({ type: 'tool', name, args, phase: shown.error ? 'error' : 'done', result: shown });
    if (closed) return;
    try { await post('tool_result', { id: sessionId, callId: ev.callId, result: res }); } catch {}
  };
  (async () => {
    let since = 0;
    let fails = 0;
    while (!closed) {
      let j = null;
      try {
        const r = await fetch(routeUrl('events', { id: sessionId, since }));
        j = await r.json().catch(() => null);
        if (r.status === 404) { drop(); return; }
        if (!r.ok || !j) throw new Error('poll ' + r.status);
        fails = 0;
      } catch {
        if (++fails >= 4) { drop(); return; }
        await sleep(800 * fails);
        continue;
      }
      since = j.next || since;
      for (const ev of j.events || []) {
        if (ev.type === 'tool') runTool(ev);
        else if (ev.type === 'error') emit({ type: 'error', message: ev.message || 'Codex voice error' });
      }
      if (j.closed) { drop(); return; }
    }
  })();

  const ctl = {
    model: sessModel || 'codex',
    micLabel,
    status: () => status,
    setMuted(m) { if (micTrack) micTrack.enabled = !m; },
    updateInstructions(text) {
      if (closed || !sessionId || !text) return;
      post('context', { id: sessionId, text: 'Updated board context (newer than your instructions):\n' + text }).catch(() => {});
    },
    // v3 takes no typed turns or barge-in events from the page: speaking is
    // the only input, and the user interrupts by talking.
    sendText() {},
    interrupt() {},
    micLevel: () => analyserLevel(micAn, micBuf),
    outLevel: () => analyserLevel(outAn, outBuf),
    close() {
      if (closed) return;
      closed = true;
      teardown();
      if (sessionId) post('stop', { id: sessionId }).catch(() => {});
      setStatus('closed');
    },
  };
  return ctl;
}

export const RambleLiveCodex = { connect };
export default RambleLiveCodex;
