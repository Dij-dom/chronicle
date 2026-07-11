const API_BASE = ""; // same-origin, backend serves this file too
const DEMO_PHONE_NUMBER = "0000000000"; // must match store.py's DEMO_PHONE_NUMBER
const PHONE_STORAGE_KEY = "chronicle_phone";

function getActivePhone() {
  return localStorage.getItem(PHONE_STORAGE_KEY);
}

function setActivePhone(phone) {
  localStorage.setItem(PHONE_STORAGE_KEY, phone);
}

function clearActivePhone() {
  localStorage.removeItem(PHONE_STORAGE_KEY);
}

function showScreen(name) {
  document.getElementById("login-screen").classList.toggle("hidden", name !== "login");
  document.getElementById("app-screen").classList.toggle("hidden", name !== "app");
}

// Agent output is model-generated prose that should already be plain text
// (system prompts forbid markdown), but this escapes HTML first regardless
// -- both as an XSS guard and to safely catch any stray **bold**/### that
// leaks through, then renders citation tags like [journal_2022] as evidence
// chips. IDs are filename-based slugs, not the old "d1"/"d2" counter, so the
// citation pattern matches any bracketed identifier-looking token.
function formatAgentOutput(raw) {
  const escaped = raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  return escaped
    .replace(/^#{1,6}\s*(.+)$/gm, "<strong>$1</strong>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([a-zA-Z0-9_-]{2,60})\]/g, '<span class="cite-tag">$1</span>')
    .split(/\n{2,}/)
    .map((para) => `<p>${para.trim()}</p>`)
    .join("");
}

// ---------- Login screen ----------

async function enterApp(phone) {
  setActivePhone(phone);
  document.getElementById("onboarding-card").classList.add("hidden");
  document.getElementById("login-error").classList.add("hidden");
  showScreen("app");
  await loadPersona();
  await initDriveButton(false);
  await checkPendingLoop();
}

// ---------- Outcome feedback loop ----------
// Every recommendation Chronicle gives is persisted server-side. On login,
// check whether any are still unresolved and, if so, prompt for what
// actually happened -- closing the loop turns Chronicle's own advice into
// new grounding data for future dilemmas, not just a one-off answer.

let currentLoopId = null;

async function checkPendingLoop() {
  const phone = getActivePhone();
  const res = await fetch(`${API_BASE}/api/recommendations/pending?phone_number=${encodeURIComponent(phone)}`);
  if (!res.ok) return;
  const data = await res.json();
  const card = document.getElementById("loop-card");

  if (!data.pending || data.pending.length === 0) {
    card.classList.add("hidden");
    currentLoopId = null;
    return;
  }

  const rec = data.pending[0]; // most recent unresolved recommendation
  currentLoopId = rec.id;
  document.getElementById("loop-dilemma").textContent = `You asked: "${rec.dilemma}"`;
  document.getElementById("loop-recommendation").textContent = `Chronicle said: "${rec.recommendation.slice(0, 180)}${rec.recommendation.length > 180 ? "…" : ""}"`;
  card.classList.remove("hidden");
}

document.getElementById("loop-submit-btn").addEventListener("click", async () => {
  if (!currentLoopId) return;
  const what_you_did = document.getElementById("loop-what-you-did").value.trim();
  const what_happened = document.getElementById("loop-what-happened").value.trim();
  const satisfaction = document.getElementById("loop-satisfaction").value;
  const reflection = document.getElementById("loop-reflection").value.trim();

  if (!what_you_did || !what_happened) {
    alert("What you did and what happened are both required to close the loop.");
    return;
  }

  const res = await fetch(`${API_BASE}/api/recommendations/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      phone_number: getActivePhone(),
      recommendation_id: currentLoopId,
      what_you_did,
      what_happened,
      satisfaction,
      reflection,
    }),
  });

  if (!res.ok) {
    alert("Couldn't close the loop -- try again.");
    return;
  }

  document.getElementById("loop-what-you-did").value = "";
  document.getElementById("loop-what-happened").value = "";
  document.getElementById("loop-reflection").value = "";
  await loadPersona();
  await checkPendingLoop(); // shows the next pending one, if any, or hides the card
});

// ---------- General feedback ----------
// Always available, not tied to a specific past recommendation -- a direct
// channel for telling Chronicle anything. Goes through the same extraction
// pipeline as document upload, so it inherits the same dedupe-aware growth.

document.getElementById("feedback-btn").addEventListener("click", () => {
  document.getElementById("feedback-card").classList.toggle("hidden");
});

document.getElementById("feedback-submit-btn").addEventListener("click", async () => {
  const textField = document.getElementById("feedback-text");
  const text = textField.value.trim();
  const resultBox = document.getElementById("feedback-result");
  if (!text) return;

  resultBox.innerHTML = `<div class="loading">Sending…</div>`;

  const res = await fetch(`${API_BASE}/api/feedback/submit`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone_number: getActivePhone(), text }),
  });
  const data = await res.json();

  if (!data.added || data.added.length === 0) {
    resultBox.innerHTML = `<div class="ingest-empty">${data.message || "Noted -- nothing new to add."}</div>`;
  } else {
    resultBox.innerHTML = data.added
      .map((d) => `<div class="ingest-added"><span class="cite-tag">${d.id}</span> ${d.situation}</div>`)
      .join("");
    await loadPersona();
  }
  textField.value = "";
});

document.getElementById("login-continue-btn").addEventListener("click", async () => {
  const phone = document.getElementById("login-phone").value.trim();
  const errBox = document.getElementById("login-error");
  errBox.classList.add("hidden");
  if (!phone) return;

  const res = await fetch(`${API_BASE}/api/persona?phone_number=${encodeURIComponent(phone)}`);
  if (res.ok) {
    await enterApp(phone);
    return;
  }

  // No profile yet for this number -- reveal onboarding in place, pre-fill the number.
  document.getElementById("onboarding-card").classList.remove("hidden");
});

document.getElementById("login-demo-btn").addEventListener("click", async () => {
  await enterApp(DEMO_PHONE_NUMBER);
});

document.getElementById("ob-submit-btn").addEventListener("click", async () => {
  const phone_number = document.getElementById("login-phone").value.trim();
  const user_name = document.getElementById("ob-user-name").value.trim();
  const agent_name = document.getElementById("ob-agent-name").value.trim();
  const age = document.getElementById("ob-age").value;
  const gender = document.getElementById("ob-gender").value;
  const long_term_goal = document.getElementById("ob-goal").value.trim();

  if (!phone_number || !user_name || !long_term_goal) {
    alert("Phone number, name, and long-term goal are required.");
    return;
  }

  const res = await fetch(`${API_BASE}/api/onboarding/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      phone_number,
      user_name,
      agent_name,
      age: age ? parseInt(age, 10) : null,
      gender,
      long_term_goal,
    }),
  });

  if (!res.ok) {
    alert("Couldn't create profile — check all fields are filled in.");
    return;
  }

  await enterApp(phone_number);
});

document.getElementById("switch-user-btn").addEventListener("click", () => {
  clearActivePhone();
  document.getElementById("login-phone").value = "";
  document.getElementById("onboarding-card").classList.add("hidden");
  resetTraceUI();
  showScreen("login");
});

// ---------- Drive ----------

async function initDriveButton(autoSync) {
  const btn = document.getElementById("drive-btn");
  const phone = getActivePhone();
  const res = await fetch(`${API_BASE}/api/auth/google/status?phone_number=${encodeURIComponent(phone)}`);
  const status = await res.json();

  if (!status.configured) {
    btn.disabled = true;
    btn.title = "Connect Google Drive — OAuth credentials not set up yet";
    return;
  }

  if (!status.connected) {
    btn.disabled = false;
    btn.textContent = "📁 Connect Google Drive";
    btn.title = "Connect Google Drive";
    btn.onclick = () => {
      window.location.href = `${API_BASE}/api/auth/google/login?phone_number=${encodeURIComponent(getActivePhone())}`;
    };
    return;
  }

  btn.textContent = "🔄 Sync Drive";
  btn.disabled = false;
  btn.title = "Pull new documents from your connected Drive";
  btn.onclick = syncDriveAll;

  if (autoSync) syncDriveAll();
}

async function syncDriveAll() {
  const resultBox = document.getElementById("ingest-result");
  resultBox.innerHTML = `<div class="loading">Reading your Drive — this can take a bit for several files…</div>`;

  try {
    const res = await fetch(
      `${API_BASE}/api/drive/sync-all?phone_number=${encodeURIComponent(getActivePhone())}`,
      { method: "POST" }
    );
    const data = await res.json();

    const parts = [];
    if (data.added && data.added.length > 0) {
      parts.push(
        ...data.added.map(
          (d) => `<div class="ingest-added"><span class="cite-tag">${d.id}</span> ${d.situation}</div>`
        )
      );
    }
    if (data.failed && data.failed.length > 0) {
      parts.push(
        `<div class="ingest-empty">Couldn't process: ${data.failed.map((f) => f.name).join(", ")}</div>`
      );
    }
    if (parts.length === 0) {
      parts.push(`<div class="ingest-empty">Drive is already fully synced — nothing new to add.</div>`);
    }
    resultBox.innerHTML = parts.join("");

    await loadPersona();
  } catch (err) {
    resultBox.innerHTML = `<div class="ingest-empty">Drive sync failed: ${err.message}</div>`;
  }
}

// ---------- Persona ----------

async function loadPersona() {
  const phone = getActivePhone();
  const res = await fetch(`${API_BASE}/api/persona?phone_number=${encodeURIComponent(phone)}`);
  if (!res.ok) return;
  const data = await res.json();
  const p = data.persona;
  const card = document.getElementById("persona-card");

  const titleBits = [p.name, p.current_role].filter(Boolean).join(" — ");
  const metaBits = [p.location, `${data.decisions.length} decision${data.decisions.length === 1 ? "" : "s"} in history`]
    .filter(Boolean)
    .join(" · ");
  const goals = p.stated_goals && p.stated_goals.length
    ? `<ul class="goals">${p.stated_goals.map((g) => `<li>${g}</li>`).join("")}</ul>`
    : `<p class="ingest-empty">No goals stated yet.</p>`;

  card.innerHTML = `
    <h3>${titleBits || p.name}</h3>
    <div class="meta">${metaBits}</div>
    ${goals}
  `;

  const agentName = p.agent_name || "Chronicle";
  document.getElementById("app-agent-name").textContent = agentName;
  document.getElementById("app-greeting").textContent = `Hi ${p.name} — you're talking to ${agentName}.`;
}

// ---------- Document upload ----------

async function uploadDocument(file) {
  const resultBox = document.getElementById("ingest-result");
  resultBox.innerHTML = `<div class="loading">Reading ${file.name}…</div>`;

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch(
      `${API_BASE}/api/ingest/upload?phone_number=${encodeURIComponent(getActivePhone())}`,
      { method: "POST", body: formData }
    );
    const data = await res.json();

    if (!data.added || data.added.length === 0) {
      resultBox.innerHTML = `<div class="ingest-empty">No identifiable decision found in ${file.name}.</div>`;
      return;
    }

    resultBox.innerHTML = data.added
      .map(
        (d) => `
      <div class="ingest-added">
        <span class="cite-tag">${d.id}</span> added from ${file.name}: ${d.situation}
      </div>`
      )
      .join("");

    await loadPersona();
  } catch (err) {
    resultBox.innerHTML = `<div class="ingest-empty">Couldn't process ${file.name}: ${err.message}</div>`;
  }
}

// ---------- Dilemma / agent trace ----------

function agentCard(step) {
  const div = document.createElement("div");
  div.className = `agent-card ${step.agent}`;
  div.innerHTML = `
    <div class="agent-label">${step.label}</div>
    <div class="agent-output">${formatAgentOutput(step.output)}</div>
  `;
  return div;
}

function resetTraceUI() {
  document.getElementById("trace").innerHTML = "";
  document.getElementById("final-card").classList.add("hidden");
  document.getElementById("ingest-result").innerHTML = "";
}

async function submitDilemma() {
  const dilemma = document.getElementById("dilemma").value.trim();
  if (!dilemma) return;

  const btn = document.getElementById("submit-btn");
  btn.disabled = true;
  btn.textContent = "Chronicle is reasoning…";

  const trace = document.getElementById("trace");
  trace.innerHTML = "";
  const finalCard = document.getElementById("final-card");
  finalCard.classList.add("hidden");

  const res = await fetch(`${API_BASE}/api/decide/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone_number: getActivePhone(), dilemma }),
  });

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });

    const events = buf.split("\n\n");
    buf = events.pop(); // keep incomplete tail

    for (const evt of events) {
      const line = evt.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      const payload = JSON.parse(line.slice(6));
      if (!payload.agent) continue;

      if (payload.agent === "final") {
        document.getElementById("final-text").innerHTML = formatAgentOutput(payload.output);
        const citeBox = document.getElementById("citations");
        citeBox.innerHTML = (payload.citations || [])
          .map((c) => `<span class="citation-pill">evidence: ${c}</span>`)
          .join("");
        finalCard.classList.remove("hidden");
      } else {
        trace.appendChild(agentCard(payload));
      }
    }
  }

  btn.disabled = false;
  btn.textContent = "Ask Chronicle";
}

document.getElementById("submit-btn").addEventListener("click", submitDilemma);
document.getElementById("file-upload").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (file) uploadDocument(file);
  e.target.value = ""; // allow re-selecting the same file later
});

// ---------- Voice capture ----------
// Records audio in the browser (MediaRecorder), then sends it to the backend
// for transcription via Gemini's multimodal audio understanding -- real
// Gemini usage, not a browser-native speech API standing in for it. Batch
// record-then-transcribe, not a live streaming connection.

const micBtn = document.getElementById("mic-btn");
const micStatus = document.getElementById("mic-status");
const dilemmaField = document.getElementById("dilemma");

let mediaRecorder = null;
let audioChunks = [];
let recording = false;

// Chrome's MediaRecorder only outputs compressed WebM/Opus, which Gemini's
// audio understanding doesn't reliably decode (no error, just garbage
// transcription) -- decode it back to raw PCM and re-encode as a plain WAV
// file before sending, which is a format Gemini handles correctly.
function audioBufferToWavBlob(audioBuffer) {
  const numChannels = 1;
  const sampleRate = audioBuffer.sampleRate;
  const samples = audioBuffer.getChannelData(0);
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);

  const writeString = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };

  writeString(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, numChannels, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * numChannels * 2, true);
  view.setUint16(32, numChannels * 2, true);
  view.setUint16(34, 16, true);
  writeString(36, "data");
  view.setUint32(40, samples.length * 2, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i++, offset += 2) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }

  return new Blob([buffer], { type: "audio/wav" });
}

async function startRecording() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  audioChunks = [];
  mediaRecorder = new MediaRecorder(stream);
  mediaRecorder.ondataavailable = (e) => audioChunks.push(e.data);
  mediaRecorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    const rawBlob = new Blob(audioChunks, { type: mediaRecorder.mimeType || "audio/webm" });

    micStatus.textContent = "🎤 Processing…";
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    const arrayBuffer = await rawBlob.arrayBuffer();
    const decoded = await audioCtx.decodeAudioData(arrayBuffer);
    const wavBlob = audioBufferToWavBlob(decoded);

    await transcribeAndInsert(wavBlob);
  };
  mediaRecorder.start();
  recording = true;
  micBtn.classList.add("listening");
  micStatus.textContent = "🎤 Listening… click again to stop";
  micStatus.classList.remove("hidden");
}

function stopRecording() {
  recording = false;
  micBtn.classList.remove("listening");
  if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
}

async function transcribeAndInsert(blob) {
  micStatus.textContent = "🎤 Transcribing…";
  try {
    const formData = new FormData();
    formData.append("file", blob, "dilemma.wav");
    const res = await fetch(`${API_BASE}/api/voice/transcribe`, { method: "POST", body: formData });
    const data = await res.json();
    const existing = dilemmaField.value.trim();
    dilemmaField.value = existing ? `${existing} ${data.text}` : data.text;
  } catch (err) {
    micStatus.textContent = `🎤 Transcription failed: ${err.message}`;
    setTimeout(() => micStatus.classList.add("hidden"), 3000);
    return;
  }
  micStatus.classList.add("hidden");
}

if (!navigator.mediaDevices || !window.MediaRecorder) {
  micBtn.disabled = true;
  micBtn.title = "Voice capture needs a browser with microphone support (Chrome recommended)";
} else {
  micBtn.addEventListener("click", () => {
    if (recording) stopRecording();
    else startRecording();
  });
}

// ---------- Boot ----------

(async function boot() {
  // Drive OAuth redirects back with ?phone_number=... since Google only gives us
  // state+code, not our own app state -- restore the active user from that.
  const urlParams = new URLSearchParams(window.location.search);
  const justConnected = urlParams.get("drive_connected") === "1";
  if (justConnected) {
    const returnedPhone = urlParams.get("phone_number");
    if (returnedPhone) setActivePhone(returnedPhone);
    window.history.replaceState({}, "", window.location.pathname);
  }

  const activePhone = getActivePhone();
  if (activePhone) {
    const res = await fetch(`${API_BASE}/api/persona?phone_number=${encodeURIComponent(activePhone)}`);
    if (res.ok) {
      showScreen("app");
      await loadPersona();
      await initDriveButton(justConnected);
      await checkPendingLoop();
      return;
    }
  }
  showScreen("login");
})();
