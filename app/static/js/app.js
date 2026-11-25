// Lógica del frontend: carga, SSE de progreso, render de gráficas Plotly y chat.
// Regla: el texto que viene del servidor/agente se inserta con textContent, nunca innerHTML.
(function () {
  "use strict";

  const URLS = window.APP_URLS;
  const ACCEPTED = [".xlsx", ".ods"];
  const MAX_BYTES = 30 * 1024 * 1024;
  const $ = (id) => document.getElementById(id);
  const fmt = (n, dec = 0) => Number(n).toLocaleString("es-MX", { minimumFractionDigits: dec, maximumFractionDigits: dec });

  const els = {
    dropzone: $("dropzone"), fileInput: $("file-input"), fileInfo: $("file-info"),
    fileName: $("file-name"), fileMeta: $("file-meta"), analyzeBtn: $("analyze-btn"),
    progress: $("progress"), progressBar: $("progress-bar"), progressFill: $("progress-fill"),
    progressLabel: $("progress-label"), errorMsg: $("error-msg"), statusPill: $("status-pill"),
    downloadExcel: $("download-excel-btn"), openChat: $("open-chat-btn"), noAiBanner: $("no-ai-banner"),
  };

  let selectedFile = null;

  // ── Estados de página (LiverSystemDesign.md → Page states) ──────────────────
  const PILL = {
    inicial: ["Sin archivo", "bg-surface-container text-on-surface-variant"],
    archivo: ["Listo para analizar", "bg-primary-container text-on-primary-container"],
    procesando: ["Procesando", "bg-warning-container text-on-warning-container"],
    completo: ["Análisis completo", "bg-success-container text-on-success-container"],
    error: ["Error", "bg-error-container text-on-error-container"],
  };

  function setState(state) {
    const [text, cls] = PILL[state];
    els.statusPill.textContent = text;
    els.statusPill.className = "px-gutter-sm py-[2px] rounded-full text-label-sm " + cls;

    const processing = state === "procesando";
    els.analyzeBtn.disabled = !selectedFile || processing;
    els.fileInput.disabled = processing;
    els.dropzone.classList.toggle("pointer-events-none", processing);
    els.dropzone.classList.toggle("opacity-60", processing);
    toggleFlex(els.progress, processing);
    if (state !== "error") toggleBlock(els.errorMsg, false);
    if (processing || state === "inicial" || state === "error") setResultsEnabled(false);
  }

  function setResultsEnabled(enabled) {
    els.downloadExcel.setAttribute("aria-disabled", String(!enabled));
    els.downloadExcel.tabIndex = enabled ? 0 : -1;
    els.openChat.disabled = !enabled;
    els.openChat.title = enabled ? "" : "Disponible al terminar el análisis";
  }

  const toggleFlex = (el, show) => { el.classList.toggle("hidden", !show); el.classList.toggle("flex", show); };
  const toggleBlock = (el, show) => el.classList.toggle("hidden", !show);

  function showError(msg) {
    els.errorMsg.textContent = msg;
    toggleBlock(els.errorMsg, true);
    setState("error");
  }

  // ── Selección de archivo ────────────────────────────────────────────────────
  function selectFile(file) {
    if (!file) return;
    const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPTED.includes(ext)) return showError("Formato no soportado. Usa .xlsx u .ods.");
    if (file.size > MAX_BYTES) return showError("El archivo supera el máximo de 30 MB.");
    selectedFile = file;
    els.fileName.textContent = file.name;
    els.fileMeta.textContent = fmt(file.size / (1024 * 1024), 1) + " MB · listo para analizar";
    toggleFlex(els.fileInfo, true);
    setState("archivo");
  }

  els.fileInput.addEventListener("change", () => selectFile(els.fileInput.files[0]));
  ["dragenter", "dragover"].forEach((ev) => els.dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    els.dropzone.classList.add("border-primary", "bg-surface-container-high");
  }));
  ["dragleave", "drop"].forEach((ev) => els.dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    els.dropzone.classList.remove("border-primary", "bg-surface-container-high");
  }));
  els.dropzone.addEventListener("drop", (e) => selectFile(e.dataTransfer.files[0]));

  // ── Análisis + progreso SSE ─────────────────────────────────────────────────
  els.analyzeBtn.addEventListener("click", async () => {
    if (!selectedFile) return;
    setState("procesando");
    updateProgress({ mensaje: "Subiendo archivo…", procesados: 0, total: 0 });
    const body = new FormData();
    body.append("file", selectedFile);
    try {
      const res = await fetch(URLS.upload, { method: "POST", body });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        return showError(data.error || "No se pudo subir el archivo.");
      }
      listenProgress();
    } catch {
      showError("No se pudo conectar con el servidor.");
    }
  });

  function updateProgress(p) {
    const pct = p.total ? (p.procesados / p.total) * 100 : 0;
    els.progressFill.style.width = pct + "%";
    els.progressBar.setAttribute("aria-valuenow", String(Math.round(pct)));
    els.progressLabel.textContent = p.total
      ? `${fmt(p.procesados)} / ${fmt(p.total)} · ${fmt(pct, 1)}% — ${p.mensaje}`
      : p.mensaje;
  }

  function listenProgress() {
    const source = new EventSource(URLS.progress);
    source.onmessage = (e) => {
      const p = JSON.parse(e.data);
      if (p.estado === "error") { source.close(); return showError(p.mensaje); }
      if (p.estado === "sin_analisis") { source.close(); return showError("No se encontró el análisis."); }
      updateProgress(p);
      if (p.estado === "completo") { source.close(); loadResults(); }
    };
    source.onerror = () => { source.close(); showError("Se perdió la conexión durante el análisis."); };
  }

  // ── Resultados ──────────────────────────────────────────────────────────────
  const PLOTLY_CONFIG = {
    displaylogo: false,
    responsive: true,
    modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"],
    toImageButtonOptions: { format: "png", scale: 2 },
  };

  async function loadResults() {
    const res = await fetch(URLS.results);
    if (!res.ok) return false;
    const data = await res.json();

    $("kpi-tickets").textContent = fmt(data.kpis.tickets);
    $("kpi-score").textContent = fmt(data.kpis.score_promedio, 1);
    $("kpi-aw").textContent = fmt(data.kpis.pct_aw_vacio, 1) + "%";
    els.noAiBanner.classList.toggle("hidden", data.modo_ia);
    els.noAiBanner.classList.toggle("flex", !data.modo_ia);

    for (const [id, fig] of Object.entries(data.charts)) {
      const slot = $("chart-" + id);
      if (!slot) continue;
      if (!fig) {
        slot.querySelector(".chart-placeholder").lastChild.textContent = " Sin datos suficientes para esta gráfica";
        continue;
      }
      slot.replaceChildren();
      slot.classList.remove("flex", "items-center", "justify-center");
      Plotly.react(slot, fig.data, fig.layout, PLOTLY_CONFIG);
    }
    renderTable(data.tabla);
    setResultsEnabled(true);
    setState("completo");
    return true;
  }

  function cell(text, cls = "") {
    const td = document.createElement("td");
    td.className = "py-gutter-sm pr-gutter-md align-top " + cls;
    td.textContent = text;
    return td;
  }

  function renderTable(rows) {
    const body = $("top10-body");
    body.replaceChildren();
    for (const r of rows) {
      const tr = document.createElement("tr");
      tr.className = "border-b border-outline-variant";
      tr.append(cell(r.incident, "font-mono text-mono-sm whitespace-nowrap"), cell(r.prioridad, "whitespace-nowrap"),
                cell(r.grupo), cell(r.score + " pts", "text-right tabular-nums whitespace-nowrap"));
      const just = cell("", "pr-0 cursor-pointer");
      const box = document.createElement("div");
      box.className = "line-clamp-2";
      box.title = "Clic para ver completo";
      for (const [label, text] of [["Dispositivo", r.just_dispositivo], ["Síntoma", r.just_sintoma], ["Solución", r.just_solucion]]) {
        const p = document.createElement("p");
        const b = document.createElement("strong");
        b.textContent = label + ": ";
        p.append(b, document.createTextNode(text));
        box.append(p);
      }
      just.append(box);
      just.addEventListener("click", () => box.classList.toggle("line-clamp-2"));
      tr.append(just);
      body.append(tr);
    }
  }

  // ── Chat drawer ─────────────────────────────────────────────────────────────
  const drawer = $("chat-drawer");
  const backdrop = $("chat-backdrop");
  const messages = $("chat-messages");
  const chatInput = $("chat-input");
  const history = [];

  function toggleChat(open) {
    drawer.classList.toggle("translate-x-full", !open);
    drawer.classList.toggle("duration-drawer-enter", open);
    drawer.classList.toggle("ease-drawer-enter", open);
    drawer.classList.toggle("duration-drawer-exit", !open);
    drawer.classList.toggle("ease-drawer-exit", !open);
    drawer.setAttribute("aria-hidden", String(!open));
    drawer.inert = !open;
    backdrop.classList.toggle("hidden", !open);
    if (open) chatInput.focus(); else els.openChat.focus();
  }

  function bubble(text, isUser) {
    const div = document.createElement("div");
    div.className = isUser
      ? "self-end max-w-[85%] bg-primary text-on-primary rounded p-gutter-md text-body-md"
      : "self-start max-w-[85%] bg-surface border border-outline-variant rounded p-gutter-md text-body-md";
    div.textContent = text;
    messages.append(div);
    messages.scrollTop = messages.scrollHeight;
  }

  async function sendQuestion(text) {
    text = text.trim();
    if (!text) return;
    bubble(text, true);
    history.push({ role: "user", text });
    try {
      const res = await fetch(URLS.chat, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pregunta: text, historial: history }),
      });
      const data = await res.json();
      bubble(data.respuesta, false);
      history.push({ role: "agent", text: data.respuesta });
    } catch {
      bubble("No se pudo conectar con el agente.", false);
    }
  }

  els.openChat.addEventListener("click", () => toggleChat(true));
  $("close-chat-btn").addEventListener("click", () => toggleChat(false));
  backdrop.addEventListener("click", () => toggleChat(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && drawer.getAttribute("aria-hidden") === "false") toggleChat(false);
  });
  $("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    sendQuestion(chatInput.value);
    chatInput.value = "";
  });
  document.querySelectorAll("[data-quick-prompt]").forEach((btn) =>
    btn.addEventListener("click", () => sendQuestion(btn.dataset.quickPrompt)));

  // ── Inicio: restaurar el análisis de la sesión si existe ────────────────────
  setState("inicial");
  loadResults();
})();
