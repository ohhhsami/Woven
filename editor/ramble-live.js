/* Ramble live voice - the realtime voice partner behind the editor's Ramble mode.

   Wraps the OpenAI Realtime API over WebRTC:
     1. POST <sessionUrl> (the daemon, /__voice/realtime/session) mints a
        short-lived client secret - the real OpenAI key never reaches the page.
     2. The page opens an RTCPeerConnection with the mic track + the
        "oai-events" data channel and trades SDP with
        https://api.openai.com/v1/realtime/calls using that ephemeral key.
     3. Once the channel opens, session.update pushes instructions, tools and
        turn detection. The model's spoken reply plays from the remote track.

   Tools run IN THE PAGE: every function call the model makes is handed to
   opts.onToolCall(name, args) and its result is returned as a
   function_call_output. A result may carry `image` (a data URL) - it is
   attached as a user input_image right after the output, which is how the
   model "looks" at the canvas.

   UI hooks arrive through opts.onEvent(evt):
     { type: "status", status: "connecting"|"live"|"dropped"|"closed" }
     { type: "user", text, final }        - live caption of what was heard
     { type: "assistant", text, final }   - live caption of the spoken reply
     { type: "listening", on }            - the user is speaking (server VAD)
     { type: "speaking", on }             - the model's audio is playing
     { type: "tool", name, args, phase: "start"|"done"|"error", result }
     { type: "error", message }

   Fail-soft: connect() rejects with a readable Error (no key, mic denied,
   network) and never throws later; a dropped connection surfaces as a
   "dropped" status the caller can recover from by reconnecting. */

const REALTIME_CALLS_URL = 'https://api.openai.com/v1/realtime/calls';
const TRANSCRIBE_MODEL = 'gpt-4o-mini-transcribe';

function safeJson(s) {
  try { return JSON.parse(s); } catch { return null; }
}

// RMS level 0..1 of an analyser's current window (cheap; the caller polls it
// on an interval, never per frame).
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

async function connect(opts) {
  const o = opts || {};
  const emit = (evt) => { try { o.onEvent && o.onEvent(evt); } catch {} };
  emit({ type: 'status', status: 'connecting' });

  // 1. Ephemeral key from the daemon.
  let sess = null;
  try {
    const r = await fetch(o.sessionUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: o.model || undefined, voice: o.voice || undefined }),
    });
    sess = await r.json().catch(() => null);
    if (!r.ok || !sess || !sess.value) {
      const err = new Error((sess && sess.error) || ('Live voice session failed (' + r.status + ')'));
      err.needsKey = !!(sess && sess.needsKey);
      throw err;
    }
  } catch (e) {
    emit({ type: 'status', status: 'closed' });
    throw e;
  }

  // 2. Microphone. Echo cancellation matters: the model's voice plays from the
  // same machine and must not be heard back as the user talking.
  let mic = null;
  const audioBase = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  try {
    mic = await navigator.mediaDevices.getUserMedia({
      audio: o.micDeviceId ? { ...audioBase, deviceId: { exact: o.micDeviceId } } : audioBase,
    });
  } catch (e) {
    // A preferred mic that vanished (unplugged, renamed) falls back to the
    // default one; a denied permission fails both.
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
  // Ramble starts the talk on entry, without a click: if the browser held the
  // audio back, the first key or click lets it play.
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
  const setStatus = (s) => { status = s; emit({ type: 'status', status: s }); };
  const send = (obj) => {
    if (dc.readyState !== 'open') return false;
    try { dc.send(JSON.stringify(obj)); return true; } catch { return false; }
  };

  const sessionConfig = () => ({
    type: 'realtime',
    instructions: o.instructions || '',
    tools: (o.tools || []).map((t) => ({
      type: 'function', name: t.name, description: t.description, parameters: t.parameters,
    })),
    tool_choice: 'auto',
    audio: {
      input: {
        transcription: { model: TRANSCRIBE_MODEL },
        noise_reduction: { type: 'far_field' },
        // Think-out-loud pacing: semantic VAD at LOW eagerness waits for the
        // user to actually finish a thought instead of jumping into pauses.
        turn_detection: { type: 'semantic_vad', eagerness: 'low', create_response: true, interrupt_response: true },
      },
    },
  });

  // ── tool calls ─────────────────────────────────────────────────────────
  // Calls start as soon as their item finishes streaming; response.done waits
  // for every call of that response, then asks for ONE follow-up response.
  const calls = new Map(); // call_id -> Promise<void>
  const runCall = (item) => {
    if (!item || item.type !== 'function_call' || !item.call_id) return null;
    if (calls.has(item.call_id)) return calls.get(item.call_id);
    const name = item.name || '';
    const args = safeJson(item.arguments || '{}') || {};
    emit({ type: 'tool', name, args, phase: 'start' });
    const p = (async () => {
      let result;
      try {
        result = o.onToolCall ? await o.onToolCall(name, args) : { error: 'no tool handler' };
      } catch (e) {
        result = { error: String((e && e.message) || e) };
      }
      const res = (result && typeof result === 'object') ? result : { result };
      const image = res.image || null;
      const out = { ...res };
      delete out.image;
      emit({ type: 'tool', name, args, phase: out.error ? 'error' : 'done', result: out });
      send({
        type: 'conversation.item.create',
        item: { type: 'function_call_output', call_id: item.call_id, output: JSON.stringify(out) },
      });
      if (image) {
        send({
          type: 'conversation.item.create',
          item: {
            type: 'message', role: 'user',
            content: [
              { type: 'input_text', text: res.imageCaption || 'Snapshot of the canvas.' },
              { type: 'input_image', image_url: image },
            ],
          },
        });
      }
    })();
    calls.set(item.call_id, p);
    return p;
  };

  let userPartial = '';
  let asstPartial = '';
  dc.onmessage = (e) => {
    const ev = safeJson(e.data);
    if (!ev || !ev.type) return;
    switch (ev.type) {
      case 'session.created':
        // Configure as soon as the server says hello (onopen may already have
        // sent it; session.update is idempotent).
        send({ type: 'session.update', session: sessionConfig() });
        break;
      case 'session.updated':
        if (status !== 'live') setStatus('live');
        break;
      case 'input_audio_buffer.speech_started':
        userPartial = '';
        emit({ type: 'listening', on: true });
        break;
      case 'input_audio_buffer.speech_stopped':
        emit({ type: 'listening', on: false });
        break;
      case 'conversation.item.input_audio_transcription.delta':
        userPartial += ev.delta || '';
        emit({ type: 'user', text: userPartial, final: false });
        break;
      case 'conversation.item.input_audio_transcription.completed':
        userPartial = '';
        emit({ type: 'user', text: String(ev.transcript || '').trim(), final: true });
        break;
      case 'response.created':
        asstPartial = '';
        break;
      case 'response.output_audio_transcript.delta':
      case 'response.audio_transcript.delta':
        asstPartial += ev.delta || '';
        emit({ type: 'assistant', text: asstPartial, final: false });
        break;
      case 'response.output_audio_transcript.done':
      case 'response.audio_transcript.done':
        emit({ type: 'assistant', text: String(ev.transcript || asstPartial).trim(), final: true });
        asstPartial = '';
        break;
      case 'output_audio_buffer.started':
        emit({ type: 'speaking', on: true });
        break;
      case 'output_audio_buffer.stopped':
      case 'output_audio_buffer.cleared':
        emit({ type: 'speaking', on: false });
        break;
      case 'response.output_item.done':
        runCall(ev.item);
        break;
      case 'response.function_call_arguments.done':
        runCall({ type: 'function_call', call_id: ev.call_id, name: ev.name, arguments: ev.arguments });
        break;
      case 'response.done': {
        const out = (ev.response && ev.response.output) || [];
        const pending = out.map(runCall).filter(Boolean);
        if (pending.length) {
          Promise.all(pending).then(() => {
            for (const it of out) if (it && it.call_id) calls.delete(it.call_id);
            send({ type: 'response.create' });
          });
        }
        break;
      }
      case 'error': {
        const code = (ev.error && ev.error.code) || '';
        // Benign races: our post-tool response.create landing while VAD has
        // already started a reply, or a cancel with nothing to cancel.
        if (code === 'conversation_already_has_active_response' || code === 'response_cancel_not_active') break;
        const msg = (ev.error && (ev.error.message || code)) || 'Realtime error';
        emit({ type: 'error', message: String(msg) });
        break;
      }
      default:
        break;
    }
  };
  dc.onopen = () => { send({ type: 'session.update', session: sessionConfig() }); };
  pc.onconnectionstatechange = () => {
    if (closed) return;
    const st = pc.connectionState;
    if (st === 'failed' || st === 'disconnected' || st === 'closed') setStatus('dropped');
  };

  // 3. SDP exchange straight with OpenAI using the ephemeral key.
  try {
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    const r = await fetch(REALTIME_CALLS_URL, {
      method: 'POST',
      body: offer.sdp,
      headers: { Authorization: 'Bearer ' + sess.value, 'Content-Type': 'application/sdp' },
    });
    const answer = await r.text();
    if (!r.ok) throw new Error('OpenAI rejected the call (' + r.status + '): ' + answer.slice(0, 160));
    await pc.setRemoteDescription({ type: 'answer', sdp: answer });
  } catch (e) {
    closed = true;
    unhook();
    try { pc.close(); } catch {}
    try { mic.getTracks().forEach((t) => t.stop()); } catch {}
    try { ac && ac.close(); } catch {}
    emit({ type: 'status', status: 'closed' });
    throw (e instanceof Error ? e : new Error(String(e)));
  }

  const ctl = {
    model: sess.model,
    micLabel,
    status: () => status,
    setMuted(m) { if (micTrack) micTrack.enabled = !m; },
    // Push fresh instructions (e.g. the prototype list arrived late).
    updateInstructions(text) {
      o.instructions = text;
      send({ type: 'session.update', session: { type: 'realtime', instructions: text } });
    },
    // Typed or programmatic user turn.
    sendText(text) {
      if (!text) return;
      send({ type: 'conversation.item.create', item: { type: 'message', role: 'user', content: [{ type: 'input_text', text }] } });
      send({ type: 'response.create' });
    },
    // Barge-in from the UI (stop talking now).
    interrupt() {
      send({ type: 'response.cancel' });
      send({ type: 'output_audio_buffer.clear' });
    },
    micLevel: () => analyserLevel(micAn, micBuf),
    outLevel: () => analyserLevel(outAn, outBuf),
    close() {
      if (closed) return;
      closed = true;
      unhook();
      try { dc.close(); } catch {}
      try { pc.close(); } catch {}
      try { mic.getTracks().forEach((t) => t.stop()); } catch {}
      try { audioEl.srcObject = null; } catch {}
      try { ac && ac.close(); } catch {}
      setStatus('closed');
    },
  };
  return ctl;
}

export const RambleLive = { connect };
export default RambleLive;
