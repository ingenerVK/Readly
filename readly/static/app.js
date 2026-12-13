"use strict";

const $ = (id) => document.getElementById(id);
const USER_KEY = "readly-user";
const userId = localStorage.getItem(USER_KEY) || (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
localStorage.setItem(USER_KEY, userId);

const state = {
  gender: "female",
  engine: "",
  voiceId: "",
  engines: [],
  voices: [],
  presets: [],
  jobId: null,
  pollTimer: null,
};
const SLIDERS = ["speed", "timbre", "softness", "artistry"];

async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json", "X-User-Id": userId, ...(opts.headers || {}) },
  });
  if (!res.ok) {
    let msg = `Помилка ${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch (_) { /* no body */ }
    throw new Error(typeof msg === "string" ? msg : "Некоректні дані.");
  }
  const type = res.headers.get("content-type") || "";
  return type.includes("json") ? res.json() : res.blob();
}

function settings() {
  return {
    gender: state.gender,
    voice_id: state.voiceId,
    speed: parseFloat($("speed").value),
    timbre: parseInt($("timbre").value, 10),
    softness: parseInt($("softness").value, 10),
    artistry: parseInt($("artistry").value, 10),
  };
}

function showWarnings(list, error) {
  const ul = $("warnings");
  ul.innerHTML = "";
  for (const w of list || []) {
    const li = document.createElement("li");
    li.textContent = w;
    ul.appendChild(li);
  }
  if (error) {
    const li = document.createElement("li");
    li.className = "error";
    li.textContent = error;
    ul.appendChild(li);
  }
}

function currentEngine() { return state.engines.find((e) => e.id === state.engine); }

/* ---------- Системи і голоси ---------- */
async function loadEngines() {
  state.engines = await api("/api/engines");
  const sel = $("engine");
  sel.innerHTML = "";
  for (const e of state.engines) {
    const o = document.createElement("option");
    o.value = e.id;
    o.textContent = e.title + (e.available ? "" : " (недоступна)");
    o.disabled = !e.available;
    sel.appendChild(o);
  }
  const first = state.engines.find((e) => e.available) || state.engines[0];
  state.engine = first ? first.id : "";
  sel.value = state.engine;
  applyCapabilities();
}

function applyCapabilities() {
  const eng = currentEngine();
  if (!eng) return;
  $("engine-note").textContent = eng.available
    ? (eng.open_source ? "Відкрита система на власному сервері: текст нікуди не передається." : "")
    : eng.unavailable_reason;
  for (const key of SLIDERS) {
    const cap = eng.capabilities[key];
    const box = document.querySelector(`.slider[data-key="${key}"]`);
    const input = $(key);
    input.disabled = !cap.enabled;
    box.classList.toggle("off", !cap.enabled);
    box.querySelector(".why").textContent = cap.enabled
      ? (cap.how === "postprocess" ? "Виконується обробкою звуку." : "")
      : cap.reason; // Н-5
  }
}

async function loadVoices(preferVoice) {
  state.voices = await api(`/api/voices?engine=${encodeURIComponent(state.engine)}&gender=${state.gender}`);
  if (preferVoice && state.voices.some((v) => v.id === preferVoice)) state.voiceId = preferVoice;
  else if (!state.voices.some((v) => v.id === state.voiceId)) state.voiceId = state.voices[0] ? state.voices[0].id : "";
  renderVoices();
}

function renderVoices() {
  const box = $("voices");
  box.innerHTML = "";
  if (!state.voices.length) {
    box.textContent = "У цій системі немає голосів обраної статі.";
    return;
  }
  for (const v of state.voices) {
    const row = document.createElement("div");
    row.className = "voice" + (v.id === state.voiceId ? " selected" : "");
    row.tabIndex = 0;
    row.setAttribute("role", "radio");
    row.setAttribute("aria-checked", v.id === state.voiceId);
    const info = document.createElement("div");
    info.className = "info";
    info.innerHTML = `<div class="vname"></div><div class="desc"></div><div class="vid"></div>`;
    info.querySelector(".vname").textContent = v.name;
    info.querySelector(".desc").textContent = v.description;
    info.querySelector(".vid").textContent = "ID: " + v.id;
    const play = document.createElement("button");
    play.type = "button";
    play.className = "secondary";
    play.textContent = "▶ Зразок";
    play.addEventListener("click", (ev) => { ev.stopPropagation(); playSample(v, play); });
    row.append(info, play);
    const choose = () => { state.voiceId = v.id; renderVoices(); };
    row.addEventListener("click", choose);
    row.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); choose(); } });
    box.appendChild(row);
  }
}

async function playSample(v, btn) {
  btn.disabled = true;
  btn.textContent = "…";
  try {
    const blob = await api(`/api/voices/${encodeURIComponent(state.engine)}/${encodeURIComponent(v.id)}/sample`);
    const p = $("sample-player");
    p.src = URL.createObjectURL(blob);
    await p.play();
  } catch (e) {
    showWarnings([], e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Зразок";
  }
}

async function setGender(g) {
  state.gender = g;
  document.querySelectorAll(".segmented button").forEach((b) => {
    const on = b.dataset.gender === g;
    b.classList.toggle("active", on);
    b.setAttribute("aria-checked", on);
  });
  state.voiceId = "";
  await loadVoices();
}

async function switchEngine(newEngine) {
  // Г-5: стать зберігається, пропонується найближчий голос тієї самої статі.
  const old = state.engine;
  const oldVoice = state.voiceId;
  state.engine = newEngine;
  $("engine").value = newEngine;
  applyCapabilities();
  let prefer = "";
  try {
    const q = new URLSearchParams({ target: newEngine, gender: state.gender, engine: old, voice: oldVoice });
    prefer = (await api(`/api/voices/similar?${q}`)).id;
  } catch (_) { /* немає схожого */ }
  await loadVoices(prefer);
  scheduleEstimate();
}

/* ---------- Повзунки і набори ---------- */
function updateOutputs() {
  $("speed-out").textContent = parseFloat($("speed").value).toFixed(2).replace(".", ",") + "×";
  for (const k of ["timbre", "softness", "artistry"]) $(`${k}-out`).textContent = $(k).value;
}

async function loadPresets(select) {
  state.presets = await api("/api/presets");
  const sel = $("preset");
  sel.innerHTML = '<option value="">— обрати —</option>';
  for (const p of state.presets) {
    const o = document.createElement("option");
    o.value = p.name;
    o.textContent = p.name + (p.builtin ? " (готовий)" : "");
    sel.appendChild(o);
  }
  sel.value = select || "";
  $("preset-delete").disabled = true;
}

async function applyPreset(name) {
  const p = state.presets.find((x) => x.name === name);
  $("preset-delete").disabled = !p || p.builtin;
  if (!p) return;
  const s = p.settings;
  for (const k of SLIDERS) if (s[k] !== undefined) $(k).value = s[k];
  updateOutputs();
  if (!p.builtin) {
    if (s.engine && s.engine !== state.engine && state.engines.some((e) => e.id === s.engine && e.available)) {
      state.engine = s.engine;
      $("engine").value = s.engine;
      applyCapabilities();
    }
    if (s.gender) await setGender(s.gender);
    await loadVoices(s.voice_id);
  }
}

/* ---------- Текст ---------- */
let estimateTimer = null;
function scheduleEstimate() {
  clearTimeout(estimateTimer);
  estimateTimer = setTimeout(estimate, 500);
}

async function estimate() {
  const text = $("text").value;
  if (!text.trim()) {
    $("estimate").textContent = "0 знаків";
    showWarnings([]);
    return;
  }
  try {
    const r = await api("/api/estimate", { method: "POST", body: JSON.stringify({ text, engine: state.engine, settings: settings() }) });
    const cost = r.cost_usd > 0 ? `, орієнтовно ${r.cost_usd.toFixed(2)} $` : ", безкоштовно";
    $("estimate").textContent = `${r.source_chars.toLocaleString("uk-UA")} знаків (до озвучення ${r.chars.toLocaleString("uk-UA")})${cost}`;
    showWarnings(r.warnings);
  } catch (e) {
    showWarnings([], e.message);
  }
}

function selectedText() {
  const t = $("text");
  return t.value.substring(t.selectionStart, t.selectionEnd).trim();
}

async function preview() {
  const text = selectedText() || $("text").value.trim().slice(0, 300);
  if (!text) return showWarnings([], "Введіть текст.");
  $("preview").disabled = true;
  try {
    const blob = await api("/api/preview", { method: "POST", body: JSON.stringify({ text, engine: state.engine, settings: settings() }) });
    const p = $("sample-player");
    p.src = URL.createObjectURL(blob);
    await p.play();
  } catch (e) {
    showWarnings([], e.message);
  } finally {
    $("preview").disabled = false;
  }
}

async function run(engineOverride, voiceOverride) {
  const text = $("text").value;
  if (!text.trim()) return showWarnings([], "Введіть текст.");
  if (engineOverride) {
    state.engine = engineOverride;
    $("engine").value = engineOverride;
    applyCapabilities();
    await loadVoices(voiceOverride);
  }
  $("result").hidden = true;
  $("fallbacks").innerHTML = "";
  $("run").disabled = true;
  try {
    const job = await api("/api/jobs", { method: "POST", body: JSON.stringify({ text, engine: state.engine, settings: settings() }) });
    state.jobId = job.id;
    $("job").hidden = false;
    $("cancel").hidden = false;
    renderJob(job);
    poll();
  } catch (e) {
    showWarnings([], e.message);
    $("run").disabled = false;
  }
}

function poll() {
  clearTimeout(state.pollTimer);
  state.pollTimer = setTimeout(async () => {
    try {
      const job = await api(`/api/jobs/${state.jobId}`);
      renderJob(job);
      if (job.status === "queued" || job.status === "running") poll();
    } catch (e) {
      showWarnings([], e.message);
      $("run").disabled = false;
    }
  }, 700);
}

const STATUS = { queued: "У черзі…", running: "Озвучення…", done: "Готово", failed: "Не вдалося", cancelled: "Скасовано" };

function renderJob(job) {
  $("bar").style.width = Math.round(job.progress * 100) + "%";
  let line = `${STATUS[job.status] || job.status}: ${job.done} з ${job.total} частин`;
  if (job.status === "done") line = `Готово, тривалість ${Math.round(job.duration)} с`;
  $("job-status").textContent = line;
  const finished = !["queued", "running"].includes(job.status);
  $("cancel").hidden = finished;
  $("run").disabled = !finished;
  if (job.status === "done") {
    const base = `/api/jobs/${job.id}/audio`;
    const q = `?user=${encodeURIComponent(userId)}`;
    $("player").src = `${base}.mp3${q}`;
    $("dl-mp3").href = `${base}.mp3${q}`;
    $("dl-wav").href = `${base}.wav${q}`;
    $("result").hidden = false;
    showWarnings(job.warnings);
  }
  if (job.status === "failed") {
    showWarnings(job.warnings, job.error);
    renderFallbacks(job.fallbacks);
  }
}

function renderFallbacks(list) {
  const box = $("fallbacks");
  box.innerHTML = "";
  if (!list || !list.length) return;
  const p = document.createElement("p");
  p.className = "hint";
  p.textContent = "Можна перейти на запасну систему. Голос зміниться, стать залишиться та сама.";
  box.appendChild(p);
  for (const f of list) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "secondary";
    b.textContent = `Озвучити через ${f.title} (голос ${f.voice.name})`;
    b.addEventListener("click", () => run(f.engine, f.voice.id));
    box.appendChild(b);
  }
}

/* ---------- Словник ---------- */
async function loadDict(items) {
  const data = items || await api("/api/dictionary");
  const ul = $("dict");
  ul.innerHTML = "";
  for (const [plain, stressed] of Object.entries(data)) {
    const li = document.createElement("li");
    const span = document.createElement("span");
    span.textContent = stressed;
    const del = document.createElement("button");
    del.type = "button";
    del.className = "secondary";
    del.textContent = "✕";
    del.title = "Видалити";
    del.addEventListener("click", async () => loadDict(await api(`/api/dictionary/${encodeURIComponent(plain)}`, { method: "DELETE" })));
    li.append(span, del);
    ul.appendChild(li);
  }
}

/* ---------- Події ---------- */
document.querySelectorAll(".segmented button").forEach((b) => b.addEventListener("click", () => setGender(b.dataset.gender)));
$("engine").addEventListener("change", (e) => switchEngine(e.target.value));
SLIDERS.forEach((k) => $(k).addEventListener("input", updateOutputs));
$("preset").addEventListener("change", (e) => applyPreset(e.target.value));
$("preset-save").addEventListener("click", async () => {
  const name = prompt("Назва набору:");
  if (!name) return;
  try {
    await api("/api/presets", { method: "POST", body: JSON.stringify({ name, engine: state.engine, settings: settings() }) });
    await loadPresets(name);
  } catch (e) { showWarnings([], e.message); }
});
$("preset-delete").addEventListener("click", async () => {
  const name = $("preset").value;
  if (!name) return;
  await api(`/api/presets/${encodeURIComponent(name)}`, { method: "DELETE" });
  await loadPresets();
});
$("text").addEventListener("input", scheduleEstimate);
$("file").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Не вдалося прочитати файл.");
    $("text").value = data.text;
    scheduleEstimate();
  } catch (err) { showWarnings([], err.message); }
  e.target.value = "";
});
$("preview").addEventListener("click", preview);
$("run").addEventListener("click", () => run());
$("cancel").addEventListener("click", async () => {
  if (state.jobId) renderJob(await api(`/api/jobs/${state.jobId}/cancel`, { method: "POST" }));
  poll();
});
$("dict-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const w = $("dict-word").value.trim();
  if (!w) return;
  try {
    await loadDict(await api("/api/dictionary", { method: "POST", body: JSON.stringify({ word: w }) }));
    $("dict-word").value = "";
    scheduleEstimate();
  } catch (err) { showWarnings([], err.message); }
});

(async function init() {
  updateOutputs();
  try {
    await loadEngines();
    await loadVoices();
    await loadPresets();
    await loadDict();
  } catch (e) {
    showWarnings([], "Не вдалося зʼєднатися із сервером: " + e.message);
  }
})();
