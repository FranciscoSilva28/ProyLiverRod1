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
    progress: $("progress"),
    progressLabel: $("progress-label"), errorMsg: $("error-msg"), statusPill: $("status-pill"),
    downloadExcel: $("download-excel-btn"), openChat: $("open-chat-btn"), noAiBanner: $("no-ai-banner"),
    loader: $("analysis-loader"), loaderLabel: $("loader-label"), chartsGrid: $("charts-grid"),
    viewTabs: $("view-tabs"), downloadPdf: $("download-pdf-btn"), downloadPdfLabel: $("download-pdf-label"),
    agentePanel: $("agente-panel"), agenteInfo: $("agente-info"), agenteAviso: $("agente-aviso"),
    agenteBtn: $("agente-btn"), agenteBtnLabel: $("agente-btn-label"), agenteTickets: $("agente-tickets"),
  };

  let selectedFile = null;
  let currentVista = "cerrados";  // "cerrados" (con score) | "abiertos" (sin score)
  let agenteActivo = false;      // la pestaña "Análisis con agente" reemplaza a las gráficas
  let agenteTimer = null;
  let lastKpis = null;

  // ── Estados de página (LiverSystemDesign.md → Page states) ──────────────────
  const PILL = {
    inicial: ["Sin archivo", "bg-surface-container text-on-surface-variant"],
    archivo: ["Listo para analizar", "bg-primary-container text-on-primary-container"],
    procesando: ["Procesando", "bg-warning-container text-on-warning-container"],
    completo: ["Análisis completo", "bg-success-container text-on-success-container"],
    error: ["Error", "bg-error-container text-on-error-container"],
  };
  const PILL_BASE = "inline-flex items-center gap-gutter-xs px-gutter-sm py-[2px] rounded-full text-label-sm whitespace-nowrap ";
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function setState(state) {
    const [text, cls] = PILL[state];
    $("status-text").textContent = text;
    els.statusPill.className = PILL_BASE + cls;
    $("status-dot").classList.toggle("animate-pulse-dot", state === "procesando");

    const processing = state === "procesando";
    els.analyzeBtn.disabled = !selectedFile || processing;
    els.fileInput.disabled = processing;
    els.dropzone.classList.toggle("pointer-events-none", processing);
    els.dropzone.classList.toggle("opacity-60", processing);
    toggleFlex(els.progress, processing);
    // Durante el análisis, el logo animado reemplaza a las tarjetas de gráficas
    toggleFlex(els.loader, processing);
    if (state !== "completo") agenteActivo = false;
    if (!agenteActivo) clearTimeout(agenteTimer);
    toggleBlock(els.chartsGrid, !processing && !agenteActivo);
    toggleBlock(els.agentePanel, agenteActivo);
    toggleFlex(els.viewTabs, state === "completo");
    if (state !== "error") toggleBlock(els.errorMsg, false);
    if (processing || state === "inicial" || state === "error") setResultsEnabled(false);
  }

  function setResultsEnabled(enabled) {
    els.downloadExcel.setAttribute("aria-disabled", String(!enabled));
    els.downloadExcel.tabIndex = enabled ? 0 : -1;
    els.downloadPdf.disabled = !enabled;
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
    updateProgress("Subiendo archivo…");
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

  // El análisis estático no reporta avance por ticket: la barra va llena con franjas en movimiento
  function updateProgress(mensaje) {
    els.progressLabel.textContent = mensaje;
    els.loaderLabel.textContent = mensaje;
  }

  function listenProgress() {
    const source = new EventSource(URLS.progress);
    source.onmessage = (e) => {
      const p = JSON.parse(e.data);
      if (p.estado === "error") { source.close(); return showError(p.mensaje); }
      if (p.estado === "sin_analisis") { source.close(); return showError("No se encontró el análisis."); }
      updateProgress(p.mensaje);
      if (p.estado === "completo") { source.close(); lastKpis = null; loadResults("cerrados"); }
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

  async function loadResults(vista = currentVista) {
    const res = await fetch(`${URLS.results}?vista=${encodeURIComponent(vista)}`);
    if (!res.ok) return false;
    const data = await res.json();
    currentVista = data.vista;
    agenteActivo = false;
    // Mostrar las tarjetas ANTES de dibujar: Plotly mide mal dentro de un contenedor oculto
    setResultsEnabled(true);
    setState("completo");
    showVista(data);

    const kpisKey = JSON.stringify(data.kpis);  // al cambiar de vista los KPIs no cambian: no re-animar
    if (kpisKey !== lastKpis) {
      lastKpis = kpisKey;
      countUp($("kpi-tickets"), data.kpis.tickets, 0);
      countUp($("kpi-score"), data.kpis.score_promedio, 1);
      countUp($("kpi-aw"), data.kpis.pct_aw_vacio, 1, "%");
    }
    els.noAiBanner.classList.toggle("hidden", data.modo_ia);
    els.noAiBanner.classList.toggle("flex", !data.modo_ia);

    Object.entries(data.charts).forEach(([id, fig], i) => {
      const slot = $("chart-" + id);
      if (!slot) return;
      if (!fig) {
        Plotly.purge(slot);  // puede haber una gráfica del análisis anterior
        const msg = document.createElement("p");
        msg.className = "text-body-sm text-on-surface-variant text-center px-gutter-md";
        msg.textContent = "Sin datos suficientes para esta gráfica";
        slot.replaceChildren(msg);
        slot.classList.add("flex", "items-center", "justify-center", "bg-surface-container-low");
        return;
      }
      try {
        // Un análisis nuevo reemplaza al anterior: liberar la gráfica previa ANTES de vaciar el
        // contenedor; si solo se vacía, Plotly conserva su estado interno y Plotly.react falla.
        Plotly.purge(slot);
        slot.replaceChildren();
        slot.classList.remove("flex", "items-center", "justify-center", "bg-surface-container-low");
        slot.classList.add("animate-fade-up");
        slot.style.animationDelay = i * 70 + "ms";
        Plotly.newPlot(slot, fig.data, fig.layout, PLOTLY_CONFIG);
      } catch (err) {
        console.error(`No se pudo dibujar la gráfica "${id}"`, err);  // las demás siguen
      }
    });
    renderTable(data.tabla);
    return true;
  }

  // Pestañas + tarjetas de la vista activa (data-vista: "cerrados" | "abiertos" | "ambas")
  function showVista(data) {
    document.querySelectorAll(".view-tab").forEach((tab) => {
      tab.setAttribute("aria-selected", String(tab.dataset.vista === data.vista));
    });
    document.querySelectorAll("[data-conteo]").forEach((el) => {
      el.textContent = "· " + fmt(data.conteos[el.dataset.conteo]);
    });
    els.chartsGrid.querySelectorAll(":scope > [data-vista]").forEach((card) => {
      const v = card.dataset.vista;
      toggleBlock(card, v === "ambas" || v === data.vista);
    });
  }

  document.querySelectorAll(".view-tab").forEach((tab) => tab.addEventListener("click", () => {
    if (tab.dataset.vista === "agente") { if (!agenteActivo) showAgente(); return; }
    if (agenteActivo || tab.dataset.vista !== currentVista) loadResults(tab.dataset.vista);
  }));

  // ── Análisis con agente: arranca solo tras "Analizar"; abrir la pestaña no llama al modelo ──
  const DIMENSIONES = { dispositivo: "Dispositivo", sintoma: "Síntoma", solucion: "Solución" };
  const MOTORES = { gemini: "Gemini (las notas se envían a Google)", ollama: "Ollama (local)" };

  function showAgente() {
    agenteActivo = true;
    setState("completo");
    document.querySelectorAll(".view-tab").forEach((tab) =>
      tab.setAttribute("aria-selected", String(tab.dataset.vista === "agente")));
    toggleFlex(els.noAiBanner, false);
    els.agenteInfo.textContent = "Cargando…";
    els.agenteBtn.disabled = true;
    avisoAgente("");
    els.agenteTickets.replaceChildren();
    loadAgente();
  }

  function avisoAgente(texto) {
    els.agenteAviso.textContent = texto;
    toggleBlock(els.agenteAviso, Boolean(texto));
  }

  async function loadAgente() {
    clearTimeout(agenteTimer);
    let data;
    try {
      const res = await fetch(URLS.agente);
      data = await res.json();
      if (!res.ok) throw new Error(data.error);
    } catch (err) {
      if (!agenteActivo) return;
      els.agenteInfo.textContent = "";
      avisoAgente(err instanceof TypeError ? "No se pudo conectar con el servidor." : err.message);
      return;
    }
    if (!agenteActivo) return;  // se cambió de pestaña mientras respondía
    const evaluando = data.estado === "evaluando";
    els.agenteInfo.textContent = `Tickets por evaluar: ${fmt(data.por_evaluar)}`
      + (data.motor ? ` · Motor: ${MOTORES[data.motor]} · Modelo: ${data.modelo}` : "");
    avisoAgente(data.bloqueo || (evaluando
      ? "Evaluando. Puede tardar unos minutos si el servicio está saturado; puedes usar las otras pestañas mientras tanto."
      : data.mensaje));
    els.agenteBtn.disabled = evaluando || Boolean(data.bloqueo);
    els.agenteBtnLabel.textContent = evaluando ? "Evaluando…"
      : data.tickets.length ? "Evaluar de nuevo" : "Evaluar con el agente";
    els.agenteTickets.replaceChildren(...(evaluando ? [] : data.tickets.map(agenteCard)));
    if (evaluando) agenteTimer = setTimeout(loadAgente, 2000);
  }

  els.agenteBtn.addEventListener("click", async () => {
    els.agenteBtn.disabled = true;
    try {
      const res = await fetch(URLS.agente, { method: "POST" });
      if (!res.ok && res.status !== 409) {  // 409: ya hay una en curso, basta con seguirla
        const data = await res.json().catch(() => ({}));
        avisoAgente(data.error || "No se pudo iniciar la evaluación.");
        return;
      }
      if (agenteActivo) loadAgente();
    } catch {
      avisoAgente("No se pudo conectar con el servidor.");
      els.agenteBtn.disabled = false;
    }
  });

  function elem(tag, cls, text = "") {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  }

  function agenteCard(t) {
    const card = elem("article", "card flex flex-col gap-gutter-md");
    const header = elem("header", "flex flex-wrap items-center justify-between gap-gutter-sm");
    const scores = elem("div", "flex flex-wrap items-center gap-gutter-sm text-label-sm tabular-nums");
    scores.append(
      elem("span", "px-gutter-sm py-[2px] rounded-full bg-surface-container text-on-surface-variant", `Estático: ${t.score_estatico}`),
      t.evaluado
        ? elem("span", "px-gutter-sm py-[2px] rounded-full bg-primary-container text-on-primary-container", `Con agente: ${t.score_total} / 100`)
        : elem("span", "px-gutter-sm py-[2px] rounded-full bg-warning-container text-on-warning-container", "Sin evaluar por el agente"));
    header.append(elem("h3", "font-mono text-mono-sm", t.incident), scores);

    const nota = elem("p", "rounded bg-surface-container-low p-gutter-md text-body-sm whitespace-pre-line break-words",
                      t.resolucion || "Sin nota de resolución válida");
    const grid = elem("div", "grid grid-cols-1 md:grid-cols-3 gap-gutter-md");
    for (const d of t.dimensiones) {
      const box = elem("div", "rounded border border-outline-variant p-gutter-md flex flex-col gap-gutter-xs");
      const titulo = elem("div", "flex items-center justify-between gap-gutter-sm");
      titulo.append(elem("h4", "text-title-sm", DIMENSIONES[d.nombre]),
                    elem("span", "text-label-sm tabular-nums", `${d.score} / ${d.maximo}`));
      box.append(titulo);
      if (t.evaluado) {
        box.append(elem("span", "w-fit px-gutter-sm py-[2px] rounded-full text-label-sm "
          + (d.cumple ? "bg-success-container text-on-success-container" : "bg-error-container text-on-error-container"),
          d.cumple ? "La nota cumple" : "La nota no cumple"));
      }
      box.append(elem("p", "text-body-sm text-on-surface-variant break-words", d.justificacion));
      grid.append(box);
    }
    card.append(header, nota, grid);
    return card;
  }

  function countUp(el, target, decimals, suffix = "") {
    if (reducedMotion) { el.textContent = fmt(target, decimals) + suffix; return; }
    const duration = 700;
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = fmt(target * eased, decimals) + suffix;
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function cell(text, cls = "") {
    const td = document.createElement("td");
    td.className = "py-gutter-sm px-gutter-sm align-top " + cls;
    td.textContent = text;
    return td;
  }

  function scoreBadge(score) {
    const td = cell("", "text-right whitespace-nowrap");
    const span = document.createElement("span");
    span.className = "inline-block px-gutter-sm py-[2px] rounded-full bg-primary-container text-on-primary-container text-label-sm tabular-nums";
    span.textContent = score + " pts";
    td.append(span);
    return td;
  }

  function renderTable(rows) {
    const body = $("top10-body");
    body.replaceChildren();
    for (const r of rows) {
      const tr = document.createElement("tr");
      tr.className = "border-b border-outline-variant hover:bg-surface-container-high transition-colors duration-state-change";
      tr.append(cell(r.incident, "font-mono text-mono-sm whitespace-nowrap"), cell(r.prioridad, "whitespace-nowrap"),
                cell(r.grupo), scoreBadge(r.score));
      const just = cell("", "cursor-pointer");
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

  // ── Reporte PDF: lo genera el servidor (tarda unos segundos) y aquí solo se guarda el archivo ──
  els.downloadPdf.addEventListener("click", async () => {
    els.downloadPdf.disabled = true;
    els.downloadPdfLabel.textContent = "Generando PDF…";
    toggleBlock(els.errorMsg, false);
    try {
      const res = await fetch(URLS.pdf);
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || "No se pudo generar el reporte PDF.");
      }
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "reporte_tickets.pdf";
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (err) {
      // Sin setState("error"): el análisis sigue siendo válido, solo falló la descarga
      els.errorMsg.textContent = err instanceof TypeError ? "No se pudo conectar con el servidor." : err.message;
      toggleBlock(els.errorMsg, true);
    } finally {
      els.downloadPdfLabel.textContent = "Descargar reporte PDF";
      els.downloadPdf.disabled = els.downloadExcel.getAttribute("aria-disabled") === "true";
    }
  });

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
