const API_BASE = ""; // same-origin, backend serves this file too

async function loadPersona() {
  const res = await fetch(`${API_BASE}/api/persona`);
  const data = await res.json();
  const p = data.persona;
  const card = document.getElementById("persona-card");
  card.innerHTML = `
    <h3>${p.name} — ${p.current_role}</h3>
    <div class="meta">${p.location} · ${data.decisions.length} decisions in history</div>
    <ul class="goals">${p.stated_goals.map((g) => `<li>${g}</li>`).join("")}</ul>
  `;
}

function agentCard(step) {
  const div = document.createElement("div");
  div.className = `agent-card ${step.agent}`;
  div.innerHTML = `
    <div class="agent-label">${step.label}</div>
    <div class="agent-output">${step.output}</div>
  `;
  return div;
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
    body: JSON.stringify({ dilemma }),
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
        document.getElementById("final-text").textContent = payload.output;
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
loadPersona();
