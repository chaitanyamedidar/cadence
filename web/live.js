// The voice call. The browser streams the microphone to a voice service over a WebSocket, plays the
// audio that comes back, and forwards the agent's tool calls to our server, which owns the record.
// Two services speak different message formats; each has a small adapter in ENGINES below.
const $ = (id) => document.getElementById(id);
const LABEL = { yes: "yes", no: "no", unclear: "unclear", not_asked: "not asked yet" };

let ws = null, callId = null, active = false, ending = false, engine = null;
let micRate = 16000, outRate = 24000, cutoffEvent = 0;
let micCtx = null, micStream = null, playCtx = null, nextTime = 0, sources = [];
let patientBuf = "", agentBuf = "";
let queue = Promise.resolve();   // server calls run one after another, so the transcript stays in order
let ticker = null;

// ---------- small helpers ----------
function setState(kind, text) { const el = $("state"); el.className = "state " + kind; el.textContent = text; }

function addMsg(role, text) {
  const div = document.createElement("div");
  div.className = "msg " + role;
  div.textContent = text;
  $("log").appendChild(div);
  $("log").scrollTop = $("log").scrollHeight;
}

function renderItems(items, other) {
  $("items").replaceChildren(...items.map((i) => {
    const li = document.createElement("li");
    const b = document.createElement("span");
    b.className = "badge " + i.status;
    b.textContent = LABEL[i.status] + (i.numbers.length ? " · " + i.numbers.join("/") : "");
    li.append(b, document.createTextNode(i.label));
    if (i.quote) { const q = document.createElement("q"); q.textContent = i.quote; li.appendChild(q); }
    return li;
  }));
  $("other").replaceChildren(...(other || []).map((m) => { const li = document.createElement("li"); li.textContent = m; return li; }));
}

async function api(path, body) {
  const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail || ""; } catch (_) {}
    throw new Error(detail || `${path} returned ${res.status}`);
  }
  return res.json();
}

const later = (fn) => { queue = queue.then(fn).catch((e) => console.error(e)); return queue; };
const send = (obj) => { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj)); };

function toBase64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

// ---------- microphone: 16-bit PCM, about 10 chunks a second ----------
const WORKLET = `
class Pcm extends AudioWorkletProcessor {
  constructor() { super(); this.parts = []; this.n = 0; }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch) {
      this.parts.push(new Float32Array(ch)); this.n += ch.length;
      if (this.n >= sampleRate / 10) {
        const out = new Float32Array(this.n); let o = 0;
        for (const p of this.parts) { out.set(p, o); o += p.length; }
        this.port.postMessage(out, [out.buffer]); this.parts = []; this.n = 0;
      }
    }
    return true;
  }
}
registerProcessor("pcm", Pcm);`;

async function startMic() {
  micStream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  micCtx = new AudioContext({ sampleRate: micRate });
  await micCtx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" })));
  const node = new AudioWorkletNode(micCtx, "pcm");
  node.port.onmessage = (e) => {
    if (!ws || ws.readyState !== WebSocket.OPEN || ending) return;
    const f = e.data, pcm = new Int16Array(f.length);
    for (let i = 0; i < f.length; i++) { const v = Math.max(-1, Math.min(1, f[i])); pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff; }
    send(engine.micMessage(toBase64(new Uint8Array(pcm.buffer))));
  };
  micCtx.createMediaStreamSource(micStream).connect(node);
}

const micFailed = () => finish("error", "Microphone unavailable. Allow the microphone and start again.", "mic_unavailable");

// ---------- speaker: queue the chunks back to back; drop them all if the patient interrupts ----------
function playChunk(b64) {
  const bin = atob(b64), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const pcm = new Int16Array(bytes.buffer, 0, bytes.length >> 1);
  if (!pcm.length) return;
  const buf = playCtx.createBuffer(1, pcm.length, outRate), ch = buf.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
  const src = playCtx.createBufferSource();
  src.buffer = buf; src.connect(playCtx.destination);
  nextTime = Math.max(nextTime, playCtx.currentTime + 0.03);
  src.start(nextTime); nextTime += buf.duration;
  sources.push(src);
  src.onended = () => { sources = sources.filter((s) => s !== src); };
}

function stopPlayback() {
  for (const s of sources) { try { s.stop(); } catch (_) {} }
  sources = []; nextTime = 0;
}

const isSpeaking = () => playCtx && nextTime > playCtx.currentTime + 0.05;

// ---------- transcript and tool calls: the same for both services ----------
function saveLine(role, text) {
  text = (text || "").trim();
  if (!text) return;
  addMsg(role, text);
  later(() => api("/api/live/transcript", { call_id: callId, role, text }));
}
function flushPatient() { const t = patientBuf; patientBuf = ""; $("interim").textContent = ""; saveLine("patient", t); }
function flushAgent() { const t = agentBuf; agentBuf = ""; saveLine("agent", t); }

// Runs the tool on our server, then tells the voice service the result via reply(result).
function runTool(name, args, reply) {
  later(async () => {
    const out = await api("/api/live/tool", { call_id: callId, name, args: args || {} });
    renderItems(out.items, out.other_mentions);
    reply(out.result);
    if (out.ended_reason) ending = true;   // let the goodbye finish playing, then close
  });
}

// ---------- the two voice services ----------
const ENGINES = {
  elevenlabs: {
    startPath: "/api/eleven/start",
    onOpen: (start) => send(start.init),   // the greeting is a fixed first message; it arrives as an agent_response
    micMessage: (b64) => ({ user_audio_chunk: b64 }),
    onMessage(msg) {
      switch (msg.type) {
        case "conversation_initiation_metadata": {
          const m = msg.conversation_initiation_metadata_event;
          outRate = Number((m.agent_output_audio_format || "").replace("pcm_", "")) || 16000;
          micRate = Number((m.user_input_audio_format || "").replace("pcm_", "")) || 16000;
          startMic().catch(micFailed);
          break;
        }
        case "ping": send({ type: "pong", event_id: msg.ping_event.event_id }); break;
        // ElevenLabs sends speech faster than it plays, so after an interruption more audio of the
        // old reply can still arrive. Each chunk carries an event id: drop everything up to the
        // interrupted one, otherwise the agent keeps talking over the patient.
        case "audio": if (msg.audio_event.event_id > cutoffEvent) playChunk(msg.audio_event.audio_base_64); break;
        case "interruption": cutoffEvent = msg.interruption_event.event_id; stopPlayback(); break;
        case "user_transcript": saveLine("patient", msg.user_transcription_event.user_transcript); break;
        case "agent_response": saveLine("agent", msg.agent_response_event.agent_response); break;
        case "client_tool_call": {
          const c = msg.client_tool_call;
          runTool(c.tool_name, c.parameters, (result) =>
            send({ type: "client_tool_result", tool_call_id: c.tool_call_id, result: JSON.stringify(result), is_error: false }));
          break;
        }
        case "client_error": console.error("voice service error", msg.error_event); break;
      }
    },
  },
  gemini: {
    startPath: "/api/live/start",
    onOpen: (start) => send(start.setup),
    micMessage: (b64) => ({ realtimeInput: { audio: { data: b64, mimeType: `audio/pcm;rate=${micRate}` } } }),
    onMessage(msg, start) {
      if (msg.setupComplete) {
        micRate = 16000; outRate = 24000;
        startMic().then(() => send({ realtimeInput: { text: start.kickoff } })).catch(micFailed);
        return;
      }
      if (msg.toolCall) {
        flushPatient();   // the patient's words must be saved before the tool call they caused
        for (const fc of msg.toolCall.functionCalls) {
          runTool(fc.name, fc.args, (result) =>
            send({ toolResponse: { functionResponses: [{ id: fc.id, name: fc.name, response: { result } }] } }));
        }
        return;
      }
      const sc = msg.serverContent;
      if (!sc) return;
      if (sc.inputTranscription && sc.inputTranscription.text) {
        patientBuf += sc.inputTranscription.text;
        $("interim").textContent = patientBuf;
      }
      if (sc.interrupted) { stopPlayback(); flushAgent(); }
      const parts = (sc.modelTurn && sc.modelTurn.parts) || [];
      if (parts.length || (sc.outputTranscription && sc.outputTranscription.text)) flushPatient();
      for (const p of parts) if (p.inlineData && p.inlineData.data) playChunk(p.inlineData.data);
      if (sc.outputTranscription && sc.outputTranscription.text) agentBuf += sc.outputTranscription.text;
      if (sc.turnComplete) flushAgent();
    },
  },
};

// ---------- start and stop ----------
function cleanup() {
  clearInterval(ticker);
  if (micStream) micStream.getTracks().forEach((t) => t.stop());
  if (micCtx) micCtx.close();
  if (ws && ws.readyState <= WebSocket.OPEN) ws.close();
  stopPlayback();
  micStream = micCtx = ws = null;
}

function finish(kind, text, reportReason) {
  if (!active) return;
  active = false;
  flushPatient(); flushAgent();
  if (reportReason && callId) later(() => api("/api/live/end", { call_id: callId, reason: reportReason }));
  // Last in the queue, so the whole transcript is saved first. A second model checks the record.
  if (callId && reportReason !== "mic_unavailable") later(() => api(`/api/audit/${callId}`, {}));
  cleanup();
  setState(kind, text);
  $("start").hidden = false; $("stop").hidden = true; $("lang").disabled = $("engine").disabled = false;
}

$("start").onclick = async () => {
  $("log").replaceChildren(); $("support").hidden = true;
  active = true; ending = false; callId = null; cutoffEvent = 0; patientBuf = agentBuf = ""; queue = Promise.resolve();
  engine = ENGINES[$("engine").value];
  $("start").hidden = true; $("stop").hidden = false; $("lang").disabled = $("engine").disabled = true;
  setState("thinking", "Connecting…");
  try {
    // Created inside the click so the browser allows sound to play.
    playCtx = playCtx || new AudioContext();
    await playCtx.resume();
    const start = await api(engine.startPath, { patient_id: "demo", language: $("lang").value });
    callId = start.call_id;
    renderItems(start.items, []);
    ws = new WebSocket(start.ws_url);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => engine.onOpen(start);
    ws.onmessage = (e) => {
      const text = typeof e.data === "string" ? e.data : new TextDecoder().decode(e.data);
      engine.onMessage(JSON.parse(text), start);
    };
    ws.onerror = () => finish("error", "The voice connection failed. What was said so far has been saved.", "connection_lost");
    ws.onclose = (e) => {
      if (!active || ending) return;
      const why = /quota/i.test(e.reason || "") ? "The voice quota is used up for now. Try again later."
        : `The voice connection closed (${e.code}${e.reason ? ": " + e.reason : ""}).`;
      finish("error", why + " What was said so far has been saved.", "connection_lost");
    };
    let endingSince = 0;
    ticker = setInterval(() => {
      if (!active) return;
      if (ending) {
        endingSince = endingSince || Date.now();
        // Wait for the goodbye to arrive and finish playing, but never more than 20 seconds.
        const waited = Date.now() - endingSince;
        if ((waited > 2500 && !isSpeaking()) || waited > 20000) finish("ended", "Call ended. The record has been saved.");
        return;
      }
      if (ws && ws.readyState === WebSocket.OPEN && micCtx) setState(isSpeaking() ? "speaking" : "listening", isSpeaking() ? "Speaking… (you can interrupt)" : "Listening…");
    }, 200);
  } catch (e) {
    finish("error", "Could not start the call. (" + e.message + ")");
  }
};

$("stop").onclick = () => finish("ended", "Call ended by you. What was said so far has been saved.", "user_ended");
