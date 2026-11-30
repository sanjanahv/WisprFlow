const $ = (selector) => document.querySelector(selector);
const files = $("#files");
const output = $("#output");
const form = $("#command");
const input = $("#text");
const mic = $("#mic");
const cancelRecording = $("#cancel-recording");
const timer = $("#timer");
const waveform = $("#waveform");
const preview = $("#preview");
let lastOperation = null;
let recorder = null;
let chunks = [];
let busy = false;
let cancelled = false;
let recordStarted = 0;
let timerId = null;
let audioContext = null;
let animationId = null;
let capabilities = null;
let speechDetectedAt = 0;
let silenceSince = 0;

const escapeHtml = (value) => String(value ?? "").replace(/[&<>'"]/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
})[char]);
const isImage = (name) => /\.(png|jpe?g)$/i.test(name);
const icon = (name) => isImage(name) ? "⌑" : /\.pdf$/i.test(name) ? "PDF" : /\.docx$/i.test(name) ? "DOC" : "TXT";

function setStage(stage, detail) {
  form.dataset.state = stage;
  form.setAttribute("aria-busy", String(["processing", "transcribing"].includes(stage)));
  $("#state-label").textContent = {
    idle: "Ready", listening: "Listening", transcribing: "Transcribing", processing: "Working",
    confirmation: "Confirm once", completed: "Done", error: "Needs attention", cancelled: "Cancelled"
  }[stage] || stage;
  $("#state").textContent = detail || "";
  mic.setAttribute("aria-pressed", String(stage === "listening"));
}

function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  setTimeout(() => element.classList.remove("show"), 2600);
}

async function json(url, options = {}) {
  const response = await fetch(url, {headers: {"Content-Type": "application/json", ...(options.headers || {})}, ...options});
  if (!response.ok) {
    let data;
    try { data = await response.json(); } catch { data = {detail: response.statusText}; }
    throw Error(data.detail || "Request failed");
  }
  return response.json();
}

function thumbnail(file, className = "result-thumb") {
  return isImage(file.name)
    ? `<img class="${className}" src="/api/files/${encodeURI(file.id)}/content" alt="" loading="lazy">`
    : `<span class="${className}" aria-hidden="true">${icon(file.name)}</span>`;
}

async function refresh() {
  const data = await json("/api/files");
  const personal = capabilities?.runtime_mode === "personal";
  $("#count").textContent = `${data.files.length} ${personal ? "authorized files" : "sample files"}`;
  files.setAttribute("aria-busy", "false");
  files.innerHTML = data.files.map((file) => `<article class="file"><button type="button" data-preview="${escapeHtml(file.id)}" data-name="${escapeHtml(file.name)}">${isImage(file.name) ? `<div class="file-preview"><img src="/api/files/${encodeURI(file.id)}/content" alt="" loading="lazy"></div>` : `<div class="file-preview" aria-hidden="true">${icon(file.name)}</div>`}<div class="file-body"><strong>${escapeHtml(file.name)}</strong><small>${escapeHtml(file.folder)} · ${Math.max(1, Math.round(file.size / 1024))} KB</small></div></button></article>`).join("");
  bindPreviews();
}

function bindPreviews() {
  document.querySelectorAll("[data-preview]").forEach((button) => {
    button.onclick = () => openPreview(button.dataset.preview, button.dataset.name);
  });
}

function openPreview(id, name) {
  const url = `/api/files/${encodeURI(id)}/content`;
  $("#preview-content").innerHTML = isImage(name)
    ? `<img src="${url}" alt="${escapeHtml(name)}">`
    : `<iframe title="Preview of ${escapeHtml(name)}" src="${url}"></iframe>`;
  preview.showModal();
}

$("#close-preview").onclick = () => preview.close();
preview.addEventListener("click", (event) => { if (event.target === preview) preview.close(); });

let currentTTSAudio = null;

async function speak(message, lang = "en-IN") {
  if (!message || recorder?.state === "recording" || localStorage.getItem("flowfiles-muted") === "yes") return;
  if (currentTTSAudio) {
    currentTTSAudio.pause();
    currentTTSAudio = null;
  }
  window.speechSynthesis?.cancel();

  // Sarvam is authoritative when configured; never silently switch providers.
  try {
    const res = await fetch("/api/voice/speak", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: message.slice(0, 300), language_code: lang})
    });
    if (res.ok) {
      const data = await res.json();
      if (data.audio_base64) {
        currentTTSAudio = new Audio(`data:audio/wav;base64,${data.audio_base64}`);
        currentTTSAudio.play().catch(() => {});
        return;
      }
    }
    toast("Sarvam voice unavailable; spoken feedback is muted.");
  } catch (err) {
    toast("Sarvam voice unavailable; spoken feedback is muted.");
  }
}

function show(data) {
  output.innerHTML = `<div class="notice"><span class="state-dot"></span><strong>${escapeHtml(data.message)}</strong></div>`;
  if (data.type === "results") {
    output.innerHTML = `<div class="output-head"><h2>Best matches</h2><span>${data.results.length} ranked results</span></div>` +
      data.results.map((result, index) => `<article class="result">${thumbnail(result)}<div><b>${index + 1} · ${escapeHtml(result.folder)}</b><strong>${escapeHtml(result.name)}</strong><p>${escapeHtml(result.snippet)}</p></div><button class="preview-action" data-preview="${escapeHtml(result.id)}" data-name="${escapeHtml(result.name)}">Preview</button></article>`).join("");
    bindPreviews();
    setStage("completed", `Found ${data.results.length} matches. Say “open the second one” to continue.`);
  }
  if (data.type === "preview" && data.file) {
    openPreview(data.file.id, data.file.name);
    setStage("completed", "Preview opened.");
  }
  if (data.type === "plan") {
    output.innerHTML = `<article class="plan"><span class="plan-kicker">ONE APPROVAL · ${data.files.length} FILES</span><h3>${escapeHtml(data.message)}</h3><ul>${data.files.map((file) => { const evidence = file.evidence || {}; const details = [evidence.vendor, evidence.date, evidence.invoice_number].filter(Boolean).join(" · "); return `<li><span>${escapeHtml(file.id)}</span><small class="plan-target">→ ${escapeHtml(file.target || data.destination)}${details ? ` · ${escapeHtml(details)}` : ""}</small></li>`; }).join("")}</ul><div class="actions"><button id="confirm">Confirm move</button><button class="secondary" id="cancel">Cancel</button></div></article>`;
    $("#confirm").onclick = () => confirmPlan(data.plan_id);
    $("#cancel").onclick = () => cancelPlan(data.plan_id);
    setStage("confirmation", "Review the exact files, then confirm once or say cancel.");
  }
  if (data.type === "completed") {
    setStage("completed", data.message);
    toast(data.message);
    if (data.operation_id) {
      lastOperation = data.operation_id;
      output.innerHTML += '<button class="undo" id="undo">↶ Undo operation</button>';
      $("#undo").onclick = undo;
    }
  }
  if (data.type === "cancelled") setStage("cancelled", data.message);
  if (["clarification", "error"].includes(data.type)) setStage("error", data.message);
  if (["results", "plan", "completed", "cancelled", "error", "clarification"].includes(data.type)) {
    speak(data.type === "results" ? `Found ${data.results.length} files.` : data.message);
  }
}

async function run(text) {
  if (busy) return;
  busy = true;
  setStage("processing", "Understanding and searching file content…");
  try {
    const data = await json("/api/commands", {method: "POST", body: JSON.stringify({text})});
    show(data);
    await refresh();
  } catch (error) {
    show({type: "error", message: error.message});
  } finally {
    busy = false;
    form.setAttribute("aria-busy", "false");
  }
}

async function confirmPlan(id) {
  if (busy) return;
  busy = true;
  setStage("processing", "Verifying files and applying the approved plan…");
  try {
    show(await json(`/api/plans/${id}/confirm`, {method: "POST", body: JSON.stringify({idempotency_key: crypto.randomUUID()})}));
    await refresh();
  } catch (error) {
    show({type: "error", message: error.message});
  } finally { busy = false; }
}

async function cancelPlan(id) {
  try { show(await json(`/api/plans/${id}/cancel`, {method: "POST", body: "{}"})); }
  catch (error) { show({type: "error", message: error.message}); }
}

async function undo() {
  if (busy) return;
  busy = true;
  setStage("processing", "Restoring the last operation…");
  try {
    show(await json(`/api/operations/${lastOperation}/undo`, {method: "POST"}));
    lastOperation = null;
    await refresh();
  } catch (error) {
    show({type: "error", message: error.message});
  } finally { busy = false; }
}

form.onsubmit = (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (text && !busy) {
    input.value = "";
    run(text);
  }
};

function drawWave(stream) {
  audioContext = new AudioContext();
  const analyser = audioContext.createAnalyser();
  const source = audioContext.createMediaStreamSource(stream);
  const data = new Uint8Array(64);
  const context = waveform.getContext("2d");
  analyser.fftSize = 128;
  source.connect(analyser);
  const draw = () => {
    analyser.getByteTimeDomainData(data);
    let energy = 0;
    data.forEach((value) => { const centered = (value - 128) / 128; energy += centered * centered; });
    const level = Math.sqrt(energy / data.length);
    if (level > 0.025) { speechDetectedAt ||= performance.now(); silenceSince = 0; }
    else if (speechDetectedAt && !silenceSince) silenceSince = performance.now();
    context.clearRect(0, 0, waveform.width, waveform.height);
    context.strokeStyle = "#aab7ff";
    context.lineWidth = 2;
    context.beginPath();
    data.forEach((value, index) => {
      const x = index / (data.length - 1) * waveform.width;
      const y = value / 255 * waveform.height;
      index ? context.lineTo(x, y) : context.moveTo(x, y);
    });
    context.stroke();
    animationId = requestAnimationFrame(draw);
  };
  draw();
}

function stopVisuals() {
  clearInterval(timerId);
  cancelAnimationFrame(animationId);
  timer.textContent = "";
  audioContext?.close();
  audioContext = null;
}

async function startRecording() {
  if (busy) return;
  if (recorder?.state === "recording") { recorder.stop(); return; }
  try {
    let cloudConsent = localStorage.getItem("flowfiles-cloud-voice-consent") === "yes";
    if (capabilities?.cloud_consent_required && !cloudConsent) {
      cloudConsent = confirm("Use Sarvam cloud speech recognition? This recording will be sent to Sarvam. Choose Cancel to keep it local.");
      if (cloudConsent) localStorage.setItem("flowfiles-cloud-voice-consent", "yes");
    }
    setStage("processing", "Requesting microphone permission…");
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find(MediaRecorder.isTypeSupported);
    recorder = new MediaRecorder(stream, type ? {mimeType: type} : undefined);
    chunks = [];
    cancelled = false;
    let stopHandled = false;
    speechDetectedAt = 0;
    silenceSince = 0;
    recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
    recorder.onstop = async () => {
      if (stopHandled) return;
      stopHandled = true;
      stopVisuals();
      stream.getTracks().forEach((track) => track.stop());
      if (cancelled) { setStage("cancelled", "Recording cancelled. No command was sent."); return; }
      setStage("transcribing", cloudConsent ? "Transcribing with Sarvam…" : "Transcribing locally…");
      const body = new FormData();
      body.append("audio", new Blob(chunks, {type: recorder.mimeType}), "speech.webm");
      try {
        const response = await fetch("/api/voice/transcribe", {method: "POST", headers: {"X-Voice-Cloud-Consent": String(cloudConsent)}, body});
        const data = await response.json();
        if (!response.ok) throw Error(data.detail || "Transcription failed");
        input.value = data.text;
        toast(`Heard: "${data.text}"`);
        setStage("processing", `Heard: “${data.text}”`);
        await run(data.text);
      } catch (error) {
        show({type: "error", message: `Voice unavailable: ${error.message}. Typed input is ready.`});
        input.focus();
      }
    };
    recorder.start(250);
    recordStarted = performance.now();
    drawWave(stream);
    setStage("listening", "Speak naturally. Press the square when finished.");
    timerId = setInterval(() => {
      const seconds = Math.floor((performance.now() - recordStarted) / 1000);
      timer.textContent = `0:${String(seconds).padStart(2, "0")}`;
      const quietFor = silenceSince ? performance.now() - silenceSince : 0;
      if (seconds >= 30 || (speechDetectedAt && seconds >= 1 && quietFor >= 1200) || (!speechDetectedAt && seconds >= 4)) recorder.stop();
    }, 250);
  } catch (error) {
    show({type: "error", message: `Microphone unavailable: ${error.message}`});
    input.focus();
  }
}

mic.onclick = startRecording;
cancelRecording.onclick = () => {
  if (recorder?.state === "recording") { cancelled = true; recorder.stop(); }
};
document.addEventListener("keydown", (event) => {
  if (event.ctrlKey && event.shiftKey && event.code === "Space") { event.preventDefault(); startRecording(); }
  if (event.key === "Escape") {
    if (recorder?.state === "recording") { cancelled = true; recorder.stop(); }
    else if (preview.open) preview.close();
  }
});

async function updateCapabilities() {
  try {
    capabilities = await json("/api/capabilities");
    const personal = capabilities.runtime_mode === "personal";
    $("#runtime-mode").textContent = capabilities.workspace_label;
    $("#privacy-title").textContent = personal ? "Private local workspace" : "Safe sample workspace";
    $("#privacy-detail").textContent = capabilities.privacy_label + (capabilities.authorized_folder ? ` · ${capabilities.authorized_folder}` : "");
    $("#workspace-eyebrow").textContent = personal ? "AUTHORIZED FOLDER FILES" : "SYNTHETIC DEMO FILES";
    $("#count").textContent = `${personal ? "Authorized" : "Sample"} files`;
    const capability = $("#capability");
    const progressData = capabilities.index_progress || {};
    const ready = capabilities.voice_ready && capabilities.index_model_state === "ready";
    capability.classList.toggle("ready", ready);
    capability.innerHTML = `<i></i>${ready ? `Ready · ${escapeHtml(capabilities.voice_provider)}` : `Voice ${escapeHtml(capabilities.local_model_state)} · index ${escapeHtml(capabilities.index_model_state)}`}`;
    const progress = $("#index-progress");
    progress.hidden = progressData.state !== "indexing";
    if (!progress.hidden) {
      $("#index-stage").textContent = progressData.stage || "files";
      $("#index-count").textContent = `${progressData.processed || 0} / ${progressData.total || 0}`;
    }
    if (capabilities.local_model_state === "warming" || capabilities.index_model_state === "warming" || progressData.state === "indexing") {
      setTimeout(updateCapabilities, 900);
    }
  } catch {
    $("#capability").innerHTML = "<i></i>Local status unavailable";
  }
}

Promise.all([refresh(), updateCapabilities()])
  .then(() => setStage("idle", "Press the mic or Ctrl + Shift + Space"))
  .catch((error) => show({type: "error", message: error.message}));
