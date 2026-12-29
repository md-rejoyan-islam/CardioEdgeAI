/* website/models.html — Dedicated Trained Models Benchmark Page
 * Reads benchmark JSONs exported from models/trained_models/ & models/optimized_models/
 * via data/models.json (http://) or window.CARDIOEDGE_MODELS (file:// fallback).
 */
"use strict";

const $ = (id) => document.getElementById(id);

let LAB_DATA = window.CARDIOEDGE_MODELS || { available_tags: [], models: [] };
let MODELS = LAB_DATA.models || [];

function activeStageBlock(m) {
  const stage = $("stageSelect") ? $("stageSelect").value : "after";
  return m[stage] || m.after || m.before || null;
}

function activeTestMetrics(m) {
  const blk = activeStageBlock(m);
  if (!blk || !blk.accuracy) return null;
  const tkey = $("testSetSelect") ? $("testSetSelect").value : "mitbih";
  return blk.accuracy[tkey] || blk.accuracy.mitbih || Object.values(blk.accuracy)[0] || null;
}

function visibleModels() {
  const run = $("runFilter") ? $("runFilter").value : "all";
  return MODELS.filter((m) => run === "all" || m.tag === run);
}

function populateRunFilter() {
  const tags = LAB_DATA.available_tags || [];
  const labelMap = {
    phase2: "Phase 2 (Focal + Oversample + ±20 Shift)",
    plain: "Plain (unaugmented)",
    aug: "Augmented (--augment all)",
    deploy: "Deploy (--deploy + aug)",
    deploynoaug: "Deploy (no aug)",
  };
  const optsHtml = `<option value="all">All runs (${MODELS.length} trained)</option>`
    + tags.map((t) => `<option value="${t}">${labelMap[t] || t}</option>`).join("");
  for (const id of ["runFilter", "optRunFilter", "cmpRunFilter"]) {
    const sel = $(id);
    if (!sel) continue;
    const prev = sel.value;
    sel.innerHTML = optsHtml;
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }
}

function fmtLat(blk) {
  if (!blk || blk.latency_median_ms == null) return "—";
  return blk.latency_median_ms < 1
    ? `${blk.latency_median_ms.toFixed(3)} ms`
    : `${blk.latency_median_ms.toFixed(2)} ms`;
}

function fmtF1(obj) {
  return obj && typeof obj.f1 === "number" ? obj.f1.toFixed(3) : "—";
}

function renderLabSummary(rows) {
  const box = $("labSummary");
  if (!box) return;
  const trained = rows;
  let bestF1 = null, bestName = "—", smallestEdge = null, smallestName = "—", fastest = null, fastName = "—";
  for (const m of trained) {
    const tm = activeTestMetrics(m);
    const blk = activeStageBlock(m);
    if (tm && (bestF1 === null || tm.macro_f1 > bestF1)) {
      bestF1 = tm.macro_f1; bestName = `${m.name} (${m.tag})`;
    }
    if (m.edge_compatible && blk && blk.size_bytes != null && (smallestEdge === null || blk.size_bytes < smallestEdge)) {
      smallestEdge = blk.size_bytes; smallestName = `${blk.size_human} · ${m.name}`;
    }
    if (blk && blk.latency_median_ms != null && (fastest === null || blk.latency_median_ms < fastest)) {
      fastest = blk.latency_median_ms; fastName = `${fmtLat(blk)} · ${m.name}`;
    }
  }
  box.innerHTML = `
    <div class="lab-kpi"><span>Trained runs shown</span><b>${trained.length} / ${rows.length}</b></div>
    <div class="lab-kpi"><span>Best Macro-F1</span><b>${bestF1 !== null ? bestF1.toFixed(3) : "—"}</b><span style="margin-top:2px;text-transform:none">${bestName}</span></div>
    <div class="lab-kpi"><span>Smallest Edge Model</span><b>${smallestEdge !== null ? smallestName.split(" · ")[0] : "—"}</b><span style="margin-top:2px;text-transform:none">${smallestName.split(" · ")[1] || "—"}</span></div>
    <div class="lab-kpi"><span>Fastest Latency</span><b>${fastest !== null ? fastName.split(" · ")[0] : "—"}</b><span style="margin-top:2px;text-transform:none">${fastName.split(" · ")[1] || "—"}</span></div>`;
}

function showModelDetail(m) {
  $("modelDetailName").textContent = `${m.key} · ${m.name} (${m.tag_label}) — ${m.status}`;
  $("modelDetailText").textContent = m.note + (m.source_json ? ` Source: ${m.source_json}` : "");
  const metaBox = $("modelDetailMeta");
  const tkey = $("testSetSelect") ? $("testSetSelect").value : "mitbih";
  const stageRow = (title, blk) => {
    if (!blk) return `<div class="detail-box"><h5>${title}</h5>Not available</div>`;
    const tm = blk.accuracy[tkey] || blk.accuracy.mitbih || {};
    const fmtPC = (c) => c && c.f1 != null ? `P ${c.precision.toFixed(3)} · R ${c.recall.toFixed(3)} · F1 ${c.f1.toFixed(3)}` : "—";
    const ops = blk.operators && blk.operators.length ? `<div class="muted small" style="margin-top:4px">Ops: ${blk.operators.slice(0, 6).join(", ")}${blk.operators.length > 6 ? "…" : ""}</div>` : "";
    return `<div class="detail-box">
      <h5>${title} (${blk.label || "—"})</h5>
      <div>Size: <b>${blk.size_human}</b> · Arena/RAM: <b>${blk.arena_human}</b></div>
      <div>Latency: <b>${fmtLat(blk)}</b>${blk.latency_p95_ms != null ? ` (p95 ${blk.latency_p95_ms.toFixed(3)} ms)` : ""}</div>
      <div>Acc: <b>${tm.acc != null ? tm.acc.toFixed(2) + "%" : "—"}</b> · Macro-F1: <b>${tm.macro_f1 != null ? tm.macro_f1.toFixed(3) : "—"}</b></div>
      <div class="muted small" style="margin-top:4px">N: ${fmtPC(tm.n)}<br>S: ${fmtPC(tm.s)}<br>V: ${fmtPC(tm.v)}</div>
      ${ops}
    </div>`;
  };
  const tr = m.training || {};
  const augList = Object.keys(tr.augmentation || {}).length
    ? Object.entries(tr.augmentation).map(([k, v]) => `${k}: ${v.toLocaleString()}`).join(", ")
      + (tr.snr_db ? ` (SNR ${tr.snr_db.join("–")} dB)` : "")
    : "None";
  const cw = tr.class_weights && Object.keys(tr.class_weights).length
    ? Object.entries(tr.class_weights).map(([k, v]) => `${k} ${Number(v).toFixed(3)}`).join(" · ")
    : "—";

  const activeBlk = activeStageBlock(m);
  const cm = activeBlk && activeBlk.accuracy && (activeBlk.accuracy[tkey] || activeBlk.accuracy.mitbih)?.confusion;
  const cmLabels = ["N", "S", "V"];
  const cmHtml = Array.isArray(cm) && cm.length === 3
    ? `<div class="detail-box wide-box">
        <h5>3×3 Confusion Matrix (${tkey} · ${activeBlk.label || "—"})</h5>
        <div class="table-wrap"><table class="mini-table">
          <thead><tr><th>Actual \\ Pred</th><th>N</th><th>S</th><th>V</th><th>Total</th></tr></thead>
          <tbody>${cm.map((row, r) => {
            const tot = row.reduce((a, b) => a + b, 0);
            return `<tr><th>${cmLabels[r]}</th>${row.map((v, c) =>
              `<td class="${r === c ? "cm-diag" : ""}">${v.toLocaleString()}</td>`).join("")}<td>${tot.toLocaleString()}</td></tr>`;
          }).join("")}</tbody>
        </table></div>
      </div>`
    : "";

  const testNames = { mitbih: "Test A · MIT-BIH", common: "Test B · Common", svdb_incart: "Test C · SVDB+INCART", cpsc_challenge: "Test D · CPSC+CinC17" };
  const allTestsHtml = activeBlk && activeBlk.accuracy
    ? `<div class="detail-box wide-box">
        <h5>Cross-Dataset Generalization (All 4 Test Sets · ${activeBlk.label || "—"})</h5>
        <div class="table-wrap"><table class="mini-table">
          <thead><tr><th>Test Set</th><th>Acc</th><th>Macro-F1</th><th>N-F1</th><th>S-F1</th><th>V-F1</th></tr></thead>
          <tbody>${Object.entries(testNames).map(([tk, label]) => {
            const x = activeBlk.accuracy[tk];
            if (!x) return "";
            return `<tr><td>${label}</td><td>${x.acc.toFixed(2)}%</td><td><b>${x.macro_f1.toFixed(3)}</b></td><td>${fmtF1(x.n)}</td><td>${fmtF1(x.s)}</td><td>${fmtF1(x.v)}</td></tr>`;
          }).join("")}</tbody>
        </table></div>
      </div>`
    : "";

  metaBox.innerHTML =
    stageRow("After optimization", m.after) +
    stageRow("Before optimization", m.before) +
    `<div class="detail-box">
      <h5>Training &amp; Dataset Split</h5>
      <div>Params: <b>${m.parameters != null ? m.parameters.toLocaleString() : "—"}</b> · Keras: <b>${m.keras_size_human || "—"}</b></div>
      <div>Epochs: <b>${tr.epochs_run ?? "—"}</b>${tr.best_epoch ? ` (best ${tr.best_epoch})` : ""} · Time: <b>${tr.seconds != null ? tr.seconds + " s" : "—"}</b></div>
      <div>Beats: <b>fit ${tr.fit_beats ? tr.fit_beats.toLocaleString() : "—"}</b> / <b>val ${tr.val_beats ? tr.val_beats.toLocaleString() : "—"}</b></div>
      <div>Class weights: <b>${cw}</b></div>
      <div>Device: <b>${tr.device || (m.kind === "classical" ? "CPU" : "—")}</b> · TF: <b>${tr.tensorflow || "—"}</b></div>
      <div>Augmentation: <b>${augList}</b></div>
      <div>Saved: <b>${m.saved_files && m.saved_files.length ? m.saved_files.join(", ") : "—"}</b></div>
    </div>` +
    allTestsHtml +
    cmHtml;
  $("modelDetail").hidden = false;
}

function renderModelTable() {
  const hasRealData = MODELS.length > 0;
  if ($("emptyDataNotice")) {
    $("emptyDataNotice").hidden = hasRealData;
  }
  const rows = visibleModels();
  if ($("exportCsvBtn")) $("exportCsvBtn").disabled = !hasRealData || rows.length === 0;
  renderLabSummary(rows);
  if ($("labSubtitle")) {
    const tLabel = $("testSetSelect") ? $("testSetSelect").selectedOptions[0].textContent : "";
    $("labSubtitle").textContent = hasRealData ? `· ${tLabel}` : "· No data in models/trained_models/";
  }
  const tbody = $("modelTable").querySelector("tbody");
  if (!hasRealData) {
    tbody.innerHTML = `<tr><td colspan="11" class="muted">No trained model data found in <code>models/trained_models/</code>.</td></tr>`;
    return;
  }
  if (rows.length === 0) {
    tbody.innerHTML = `<tr><td colspan="11" class="muted">No model data matches the selected filter.</td></tr>`;
    return;
  }
  tbody.innerHTML = rows.map((m) => {
    const blk = activeStageBlock(m);
    const tm = activeTestMetrics(m);
    const badge = m.status === "deployed" ? `<span class="badge ok">deployed</span>`
                : `<span class="badge ok">trained</span>`;
    return `<tr data-uid="${m.uid}" class="${m.status === "deployed" ? "deployed" : ""}">
      <td><span class="key-pill">${m.key}</span>${m.name}</td>
      <td><span class="tag-pill">${m.tag}</span></td>
      <td>${tm ? tm.acc.toFixed(2) + "%" : "—"}</td>
      <td>${tm ? tm.macro_f1.toFixed(3) : "—"}</td>
      <td>${tm ? fmtF1(tm.n) : "—"}</td>
      <td>${tm ? fmtF1(tm.s) : "—"}</td>
      <td>${tm ? fmtF1(tm.v) : "—"}</td>
      <td>${fmtLat(blk)}</td>
      <td>${blk ? blk.size_human : "—"}</td>
      <td>${blk ? blk.arena_human : "—"}</td>
      <td>${badge}</td></tr>`;
  }).join("");
  tbody.querySelectorAll("tr").forEach((tr) =>
    tr.addEventListener("click", () => {
      tbody.querySelectorAll("tr").forEach((r) => r.classList.remove("selected"));
      tr.classList.add("selected");
      const m = rows.find((x) => x.uid === tr.dataset.uid);
      if (m) showModelDetail(m);
    }));
}

function fitText(g, text, maxWidth) {
  if (g.measureText(text).width <= maxWidth) return text;
  let s = text;
  while (s.length > 4 && g.measureText(s + "…").width > maxWidth) s = s.slice(0, -1);
  return s + "…";
}

function renderModelChart() {
  const c = $("modelChart"), dpr = window.devicePixelRatio || 1;
  const rows = [...visibleModels()].map((m) => {
    const tm = activeTestMetrics(m);
    return { m, f1: tm ? tm.macro_f1 : 0 };
  }).sort((a, b) => b.f1 - a.f1);
  const bh = 18, gap = 11, H = Math.max(220, 24 + rows.length * (bh + gap));
  c.style.height = H + "px";
  const W = c.clientWidth || c.parentElement?.clientWidth || 640;
  c.width = W * dpr; c.height = H * dpr;
  const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  if (MODELS.length === 0 || rows.length === 0) {
    g.font = "13px -apple-system, Segoe UI, sans-serif";
    g.fillStyle = "#8fa3c0";
    g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText("No trained model data found in models/trained_models/", W / 2, H / 2);
    return;
  }

  const left = 6, labelW = Math.min(260, Math.max(130, W * 0.34)), barW = Math.max(40, W - labelW - 64);
  rows.forEach(({ m, f1 }, i) => {
    const yTop = 12 + i * (bh + gap);
    g.font = "11.5px -apple-system, Segoe UI, sans-serif";
    g.fillStyle = m.status === "deployed" ? "#2dd4a7" : "#cfe0f5";
    g.textAlign = "left"; g.textBaseline = "middle";
    const label = fitText(g, `${m.key} (${m.tag}) · ${m.name}`, labelW - left - 12);
    g.fillText(label, left, yTop + bh / 2);

    g.fillStyle = m.status === "deployed" ? "#2dd4a7" : (m.tag === "phase2" || m.tag === "aug" ? "#a78bfa" : "#38bdf8");
    const bw = Math.max(4, Math.min(1.0, f1) * barW);
    g.beginPath();
    if (g.roundRect) g.roundRect(labelW, yTop, bw, bh, 5);
    else             g.rect(labelW, yTop, bw, bh);
    g.fill();
    g.fillStyle = "#e6edf7";
    g.fillText(f1.toFixed(3), labelW + bw + 8, yTop + bh / 2);
  });
}

function renderOptimizationReport() {
  const opt = LAB_DATA.optimization;
  const tbody = $("optTable") ? $("optTable").querySelector("tbody") : null;
  const sumBox = $("optSummary");
  if (!tbody || !sumBox) return;
  if ($("tabOptCount")) {
    $("tabOptCount").textContent = opt && opt.items ? `${opt.ready_count ?? 0}/${opt.items.length}` : "0";
  }
  if (!opt || !opt.items || !opt.items.length) {
    if ($("exportOptCsvBtn")) $("exportOptCsvBtn").disabled = true;
    sumBox.innerHTML = `<div class="lab-kpi"><span>Optimization status</span><b>No data</b></div>`;
    tbody.innerHTML = `<tr><td colspan="12" class="muted">No optimized model data found in <code>models/optimized_models/</code>. Run <code>python3 models/optimize.py</code>.</td></tr>`;
    return;
  }

  const run = $("optRunFilter") ? $("optRunFilter").value : ($("runFilter") ? $("runFilter").value : "all");
  const items = opt.items.filter((x) => run === "all" || x.tag === run);
  if ($("exportOptCsvBtn")) $("exportOptCsvBtn").disabled = items.length === 0;
  const ready = items.filter((x) => x.esp32_verdict === "ESP32_READY");
  let bestRatio = null, bestRatioName = "—", smallestReady = null, smallestName = "—", bestReadyF1 = null, bestReadyName = "—";
  for (const x of items) {
    if (x.compression_ratio && (bestRatio === null || x.compression_ratio > bestRatio)) {
      bestRatio = x.compression_ratio; bestRatioName = `${x.name} (${x.tag})`;
    }
    if (x.esp32_verdict === "ESP32_READY") {
      if (x.after_size_bytes != null && (smallestReady === null || x.after_size_bytes < smallestReady)) {
        smallestReady = x.after_size_bytes; smallestName = `${x.after_size_human} · ${x.name}`;
      }
      if (x.after_f1_mitbih != null && (bestReadyF1 === null || x.after_f1_mitbih > bestReadyF1)) {
        bestReadyF1 = x.after_f1_mitbih; bestReadyName = `${x.name} (${x.tag})`;
      }
    }
  }

  sumBox.innerHTML = `
    <div class="lab-kpi"><span>ESP32-S3 Ready</span><b>${ready.length} / ${items.length}</b></div>
    <div class="lab-kpi"><span>Best Compression</span><b>${bestRatio !== null ? bestRatio + "×" : "—"}</b><span style="margin-top:2px;text-transform:none">${bestRatioName}</span></div>
    <div class="lab-kpi"><span>Smallest ESP32 Artifact</span><b>${smallestReady !== null ? smallestName.split(" · ")[0] : "—"}</b><span style="margin-top:2px;text-transform:none">${smallestName.split(" · ")[1] || "—"}</span></div>
    <div class="lab-kpi"><span>Best Ready Macro-F1</span><b>${bestReadyF1 !== null ? bestReadyF1.toFixed(3) : "—"}</b><span style="margin-top:2px;text-transform:none">${bestReadyName}</span></div>`;

  const arenaKB = opt.arena_limit_bytes ? (opt.arena_limit_bytes / 1024).toFixed(1) : null;
  if ($("optFooterNote") && arenaKB) {
    $("optFooterNote").innerHTML = `Arena limit from <code>optimization_summary.json</code>: <b>${arenaKB} KB</b>. Ready C headers are saved in <code>models/optimized_models/headers/&lt;tag&gt;_&lt;key&gt;_model.h</code> and INT8 flatbuffers in <code>models/optimized_models/models/&lt;tag&gt;/&lt;key&gt;/int8.tflite</code>.`;
  }
  const verdictBadge = (v) => {
    if (v === "ESP32_READY") return `<span class="badge ok">ESP32 READY</span>`;
    if (v === "PSRAM_ONLY") return `<span class="badge pending">PSRAM${arenaKB ? " / &gt;" + arenaKB + " KB" : ""}</span>`;
    return `<span class="badge warn">${v.replace("_", " ")}</span>`;
  };

  tbody.innerHTML = items.map((x) => {
    const f1Before = x.before_f1_mitbih != null ? x.before_f1_mitbih.toFixed(3) : "—";
    const f1After = x.after_f1_mitbih != null ? x.after_f1_mitbih.toFixed(3) : "—";
    const delta = x.f1_delta != null
      ? `<span class="${x.f1_delta >= -0.01 ? "delta-pos" : "delta-neg"}">${x.f1_delta >= 0 ? "+" : ""}${x.f1_delta.toFixed(3)}</span>`
      : "—";
    const lat = x.latency_ms != null
      ? (x.latency_ms < 1 ? `${x.latency_ms.toFixed(3)} ms` : `${x.latency_ms.toFixed(2)} ms`)
      : "—";
    const saved = x.saved_header
      ? `<code>${x.saved_tflite.split("/").slice(-3).join("/")}</code><br><code>${x.saved_header.split("/").pop()}</code>`
      : (x.esp32_verdict === "ESP32_READY" ? `<span class="muted small">C-port arrays</span>` : "—");
    return `<tr class="${x.esp32_verdict === "ESP32_READY" ? "deployed" : ""}">
      <td><span class="key-pill">${x.key}</span>${x.name}</td>
      <td><span class="tag-pill">${x.tag}</span></td>
      <td class="muted small">${x.optimization_type}</td>
      <td>${x.before_size_human} → <b>${x.after_size_human}</b></td>
      <td>${x.compression_ratio ? x.compression_ratio + "×" : "—"}</td>
      <td>${x.after_acc_mitbih != null ? x.after_acc_mitbih.toFixed(2) + "%" : "—"}</td>
      <td>${f1Before} → <b>${f1After}</b></td>
      <td>${delta}</td>
      <td>${lat}</td>
      <td>${x.arena_human}</td>
      <td>${verdictBadge(x.esp32_verdict)}</td>
      <td class="small">${saved}</td>
    </tr>`;
  }).join("");
}

function renderCompareChart(rows, tkey) {
  const c = $("cmpChart");
  if (!c) return;
  const dpr = window.devicePixelRatio || 1;
  const items = [...rows].map((m) => {
    const b = m.before?.accuracy?.[tkey];
    const a = m.after?.accuracy?.[tkey];
    return { m, bf1: b?.macro_f1 ?? null, af1: a?.macro_f1 ?? null };
  }).filter((x) => x.bf1 !== null || x.af1 !== null)
    .sort((x, y) => (y.af1 ?? y.bf1 ?? 0) - (x.af1 ?? x.bf1 ?? 0));

  const bh = 13, rowGap = 22;
  const H = Math.max(200, 24 + items.length * (bh * 2 + 4 + rowGap));
  c.style.height = H + "px";
  const W = c.clientWidth || c.parentElement?.clientWidth || 640;
  c.width = W * dpr; c.height = H * dpr;
  const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);

  if (!items.length) {
    g.font = "13px -apple-system, Segoe UI, sans-serif";
    g.fillStyle = "#8fa3c0"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText("No trained vs optimized comparison data available.", W / 2, H / 2);
    return;
  }

  const left = 6;
  const labelW = Math.min(260, Math.max(130, W * 0.34));
  const barW = Math.max(40, W - labelW - 92);
  items.forEach(({ m, bf1, af1 }, i) => {
    const yTop = 12 + i * (bh * 2 + 4 + rowGap);
    g.font = "11.5px -apple-system, Segoe UI, sans-serif";
    g.fillStyle = m.status === "deployed" ? "#2dd4a7" : "#cfe0f5";
    g.textAlign = "left"; g.textBaseline = "middle";
    const label = fitText(g, `${m.key} (${m.tag}) · ${m.name}`, labelW - left - 12);
    g.fillText(label, left, yTop + bh + 2);

    if (bf1 !== null) {
      const bw = Math.max(4, Math.min(1.0, bf1) * barW);
      g.fillStyle = "#38bdf8";
      g.beginPath();
      g.roundRect ? g.roundRect(labelW, yTop, bw, bh, 4) : g.rect(labelW, yTop, bw, bh);
      g.fill();
      g.fillStyle = "#8fa3c0"; g.font = "10.5px -apple-system, Segoe UI, sans-serif";
      g.fillText(`${bf1.toFixed(3)} before`, labelW + bw + 8, yTop + bh / 2);
    }
    if (af1 !== null) {
      const aw = Math.max(4, Math.min(1.0, af1) * barW);
      g.fillStyle = (m.tag === "phase2" || m.tag === "aug") ? "#a78bfa" : "#2dd4a7";
      g.beginPath();
      g.roundRect ? g.roundRect(labelW, yTop + bh + 4, aw, bh, 4) : g.rect(labelW, yTop + bh + 4, aw, bh);
      g.fill();
      g.fillStyle = "#e6edf7"; g.font = "10.5px -apple-system, Segoe UI, sans-serif";
      g.fillText(`${af1.toFixed(3)} after`, labelW + aw + 8, yTop + bh + 4 + bh / 2);
    }
  });
}

function renderComparisonReport() {
  const sumBox = $("cmpSummary");
  const tbody = $("cmpTable") ? $("cmpTable").querySelector("tbody") : null;
  const crossBody = $("cmpCrossTable") ? $("cmpCrossTable").querySelector("tbody") : null;
  if (!sumBox || !tbody) return;

  const run = $("cmpRunFilter") ? $("cmpRunFilter").value : "all";
  const tkey = $("cmpTestSetSelect") ? $("cmpTestSetSelect").value : "mitbih";
  const rows = MODELS.filter((m) => run === "all" || m.tag === run);
  const optMap = new Map(((LAB_DATA.optimization && LAB_DATA.optimization.items) || []).map((x) => [x.uid, x]));

  if ($("tabCompareCount")) $("tabCompareCount").textContent = String(rows.length);
  if ($("exportCmpCsvBtn")) $("exportCmpCsvBtn").disabled = rows.length === 0;
  if ($("cmpChartSubtitle") && $("cmpTestSetSelect")) {
    $("cmpChartSubtitle").textContent = `· ${$("cmpTestSetSelect").selectedOptions[0].textContent}`;
  }

  if (!rows.length) {
    sumBox.innerHTML = `<div class="lab-kpi"><span>Comparison status</span><b>No data</b></div>`;
    tbody.innerHTML = `<tr><td colspan="11" class="muted">No trained/optimized model comparison data found.</td></tr>`;
    if (crossBody) crossBody.innerHTML = "";
    if ($("compare-report") && !$("compare-report").hidden) renderCompareChart([], tkey);
    return;
  }

  let bestReady = null, bestReadyF1 = null;
  const f1Deltas = [], ratios = [], latBefore = [], latAfter = [];
  rows.forEach((m) => {
    const opt = optMap.get(m.uid);
    const bm = m.before?.accuracy?.[tkey];
    const am = m.after?.accuracy?.[tkey];
    if (bm?.macro_f1 != null && am?.macro_f1 != null) f1Deltas.push(am.macro_f1 - bm.macro_f1);
    if (opt?.compression_ratio) ratios.push(opt.compression_ratio);
    if (m.before?.latency_median_ms != null) latBefore.push(m.before.latency_median_ms);
    if (m.after?.latency_median_ms != null) latAfter.push(m.after.latency_median_ms);
    if (opt?.esp32_verdict === "ESP32_READY" && am?.macro_f1 != null && (bestReadyF1 === null || am.macro_f1 > bestReadyF1)) {
      bestReadyF1 = am.macro_f1; bestReady = `${m.key} · ${m.name} (${m.tag})`;
    }
  });

  const avg = (arr) => arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null;
  const meanDelta = avg(f1Deltas);
  const meanRatio = avg(ratios);
  const meanLb = avg(latBefore), meanLa = avg(latAfter);

  sumBox.innerHTML = `
    <div class="lab-kpi"><span>ESP32-S3 Winner</span><b>${bestReadyF1 != null ? bestReadyF1.toFixed(3) : "—"}</b><span style="margin-top:2px;text-transform:none">${bestReady || "—"}</span></div>
    <div class="lab-kpi"><span>Mean Δ Macro-F1</span><b>${meanDelta != null ? (meanDelta >= 0 ? "+" : "") + meanDelta.toFixed(4) : "—"}</b><span style="margin-top:2px;text-transform:none">${rows.length} models compared</span></div>
    <div class="lab-kpi"><span>Avg Compression</span><b>${meanRatio != null ? meanRatio.toFixed(2) + "×" : "—"}</b><span style="margin-top:2px;text-transform:none">Keras/f32 → INT8</span></div>
    <div class="lab-kpi"><span>Avg Latency (Before → After)</span><b>${meanLb != null && meanLa != null ? `${meanLb.toFixed(2)} → ${meanLa.toFixed(2)} ms` : "—"}</b><span style="margin-top:2px;text-transform:none">per beat on host CPU</span></div>`;

  const fmtPair = (v1, v2, fn) => {
    if (v1 == null && v2 == null) return "—";
    if (v1 == null) return fn(v2);
    if (v2 == null) return fn(v1);
    return `${fn(v1)} → <b>${fn(v2)}</b>`;
  };
  const arenaLimitKB = LAB_DATA.optimization?.arena_limit_bytes ? (LAB_DATA.optimization.arena_limit_bytes / 1024).toFixed(1) : null;
  const verdictBadge = (v) => {
    if (!v) return "—";
    if (v === "ESP32_READY") return `<span class="badge ok">ESP32 READY</span>`;
    if (v === "PSRAM_ONLY") return `<span class="badge pending">PSRAM${arenaLimitKB ? " / &gt;" + arenaLimitKB + " KB" : ""}</span>`;
    return `<span class="badge warn">${v.replace("_", " ")}</span>`;
  };

  tbody.innerHTML = rows.map((m) => {
    const opt = optMap.get(m.uid) || {};
    const bm = m.before?.accuracy?.[tkey];
    const am = m.after?.accuracy?.[tkey];
    const dF1 = (bm?.macro_f1 != null && am?.macro_f1 != null) ? (am.macro_f1 - bm.macro_f1) : null;
    const dHtml = dF1 != null
      ? ` <span class="${dF1 >= -0.01 ? "delta-pos" : "delta-neg"}">(${dF1 >= 0 ? "+" : ""}${dF1.toFixed(3)})</span>`
      : "";
    const latStr = fmtPair(m.before?.latency_median_ms, m.after?.latency_median_ms, (x) => x < 1 ? `${x.toFixed(3)} ms` : `${x.toFixed(2)} ms`);
    const szStr = `${opt.before_size_human || m.before?.size_human || "—"} → <b>${opt.after_size_human || m.after?.size_human || "—"}</b>`
                + (opt.compression_ratio ? ` <span class="muted small">(${opt.compression_ratio}×)</span>` : "");
    return `<tr class="${opt.esp32_verdict === "ESP32_READY" ? "deployed" : ""}">
      <td><span class="key-pill">${m.key}</span>${m.name}</td>
      <td><span class="tag-pill">${m.tag}</span></td>
      <td>${fmtPair(bm?.acc, am?.acc, (v) => v.toFixed(2) + "%")}</td>
      <td>${fmtPair(bm?.macro_f1, am?.macro_f1, (v) => v.toFixed(3))}${dHtml}</td>
      <td>${fmtPair(bm?.n?.f1, am?.n?.f1, (v) => v.toFixed(3))}</td>
      <td>${fmtPair(bm?.s?.f1, am?.s?.f1, (v) => v.toFixed(3))}</td>
      <td>${fmtPair(bm?.v?.f1, am?.v?.f1, (v) => v.toFixed(3))}</td>
      <td>${latStr}</td>
      <td>${szStr}</td>
      <td>${opt.arena_human || m.after?.arena_human || "—"}</td>
      <td>${verdictBadge(opt.esp32_verdict)}</td>
    </tr>`;
  }).join("");

  if (crossBody) {
    const testDefs = [
      ["mitbih", "Test A · MIT-BIH DS2"],
      ["common", "Test B · Common (MIT+PTB+Chap)"],
      ["svdb_incart", "Test C · SVDB + INCART"],
      ["cpsc_challenge", "Test D · CPSC + Challenge 2017"],
    ];
    crossBody.innerHTML = testDefs.map(([tk, tlabel]) => {
      const paired = rows.map((m) => ({
        m, b: m.before?.accuracy?.[tk], a: m.after?.accuracy?.[tk],
      })).filter((x) => x.b && x.a);
      if (!paired.length) {
        return `<tr><td>${tlabel}</td><td>0</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>`;
      }
      const avgBA = avg(paired.map((x) => x.b.acc)), avgAA = avg(paired.map((x) => x.a.acc));
      const avgBF = avg(paired.map((x) => x.b.macro_f1)), avgAF = avg(paired.map((x) => x.a.macro_f1));
      const md = avgAF - avgBF;
      const top = [...paired].sort((x, y) => y.a.macro_f1 - x.a.macro_f1)[0];
      return `<tr>
        <td><b>${tlabel}</b></td>
        <td>${paired.length}</td>
        <td>${avgBA.toFixed(2)}% → <b>${avgAA.toFixed(2)}%</b></td>
        <td>${avgBF.toFixed(3)} → <b>${avgAF.toFixed(3)}</b></td>
        <td><span class="${md >= -0.01 ? "delta-pos" : "delta-neg"}">${md >= 0 ? "+" : ""}${md.toFixed(4)}</span></td>
        <td>${top.m.key} · ${top.m.name} (<b>${top.a.macro_f1.toFixed(3)}</b>)</td>
      </tr>`;
    }).join("");
  }

  if ($("compare-report") && !$("compare-report").hidden) {
    renderCompareChart(rows, tkey);
  }
}

function refreshLab() {
  if ($("tabTrainedCount")) $("tabTrainedCount").textContent = String(MODELS.length);
  renderModelTable();
  if ($("trained-lab") && !$("trained-lab").hidden) {
    renderModelChart();
  }
  renderOptimizationReport();
  renderComparisonReport();
}

function switchTab(name, updateHash = true) {
  const valid = ["trained", "optimized", "compare"];
  const active = valid.includes(name) ? name : "trained";
  const mapBtn = { trained: "tabTrainedBtn", optimized: "tabOptimizedBtn", compare: "tabCompareBtn" };
  const mapPanel = { trained: "trained-lab", optimized: "optimized-report", compare: "compare-report" };
  const mapHash = { trained: "#trained-lab", optimized: "#optimized-report", compare: "#compare-report" };

  for (const k of valid) {
    const btn = $(mapBtn[k]), pnl = $(mapPanel[k]);
    const on = k === active;
    if (btn) {
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", String(on));
    }
    if (pnl) pnl.hidden = !on;
  }
  if (active === "trained") {
    requestAnimationFrame(() => renderModelChart());
  } else if (active === "compare") {
    requestAnimationFrame(() => {
      const run = $("cmpRunFilter") ? $("cmpRunFilter").value : "all";
      const tkey = $("cmpTestSetSelect") ? $("cmpTestSetSelect").value : "mitbih";
      renderCompareChart(MODELS.filter((m) => run === "all" || m.tag === run), tkey);
    });
  }
  if (updateHash && history.replaceState) {
    history.replaceState(null, "", mapHash[active]);
  }
}

function exportCompareCsv() {
  const run = $("cmpRunFilter") ? $("cmpRunFilter").value : "all";
  const tkey = $("cmpTestSetSelect") ? $("cmpTestSetSelect").value : "mitbih";
  const rows = MODELS.filter((m) => run === "all" || m.tag === run);
  if (!rows.length) return;
  const optMap = new Map(((LAB_DATA.optimization && LAB_DATA.optimization.items) || []).map((x) => [x.uid, x]));
  const header = ["key", "name", "tag", "test_set", "acc_before", "acc_after", "f1_before", "f1_after", "f1_delta", "n_f1_after", "s_f1_after", "v_f1_after", "lat_before_ms", "lat_after_ms", "size_before", "size_after", "ratio", "arena", "esp32_verdict"];
  const lines = [header.join(",")];
  for (const m of rows) {
    const opt = optMap.get(m.uid) || {};
    const bm = m.before?.accuracy?.[tkey], am = m.after?.accuracy?.[tkey];
    const df = (bm?.macro_f1 != null && am?.macro_f1 != null) ? (am.macro_f1 - bm.macro_f1).toFixed(4) : "";
    lines.push([
      m.key, `"${String(m.name).replace(/"/g, '""')}"`, m.tag, tkey,
      bm?.acc ?? "", am?.acc ?? "", bm?.macro_f1 ?? "", am?.macro_f1 ?? "", df,
      am?.n?.f1 ?? "", am?.s?.f1 ?? "", am?.v?.f1 ?? "",
      m.before?.latency_median_ms ?? "", m.after?.latency_median_ms ?? "",
      `"${opt.before_size_human || m.before?.size_human || ""}"`,
      `"${opt.after_size_human || m.after?.size_human || ""}"`,
      opt.compression_ratio ?? "", `"${opt.arena_human || ""}"`, opt.esp32_verdict || ""
    ].join(","));
  }
  const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `cardioedge_comparison_${run}_${tkey}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function exportOptimizedCsv() {
  const opt = LAB_DATA.optimization;
  if (!opt || !opt.items || !opt.items.length) return;
  const run = $("optRunFilter") ? $("optRunFilter").value : "all";
  const items = opt.items.filter((x) => run === "all" || x.tag === run);
  if (!items.length) return;
  const header = ["key", "name", "tag", "method", "before_size", "after_size", "ratio", "acc_after_pct", "f1_before", "f1_after", "f1_delta", "latency_ms", "arena_ram", "esp32_verdict", "saved_tflite", "saved_header"];
  const lines = [header.join(",")];
  for (const x of items) {
    lines.push([
      x.key, `"${String(x.name).replace(/"/g, '""')}"`, x.tag, `"${x.optimization_type || ""}"`,
      `"${x.before_size_human || ""}"`, `"${x.after_size_human || ""}"`, x.compression_ratio ?? "",
      x.after_acc_mitbih ?? "", x.before_f1_mitbih ?? "", x.after_f1_mitbih ?? "", x.f1_delta ?? "",
      x.latency_ms ?? "", `"${x.arena_human || ""}"`, x.esp32_verdict || "",
      `"${x.saved_tflite || ""}"`, `"${x.saved_header || ""}"`
    ].join(","));
  }
  const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `cardioedge_optimized_${run}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function exportVisibleCsv() {
  const rows = visibleModels();
  if (!rows.length) return;
  const tkey = $("testSetSelect") ? $("testSetSelect").value : "mitbih";
  const stage = $("stageSelect") ? $("stageSelect").value : "after";
  const header = ["key", "name", "tag", "stage", "test_set", "accuracy_pct", "macro_f1", "n_f1", "s_f1", "v_f1", "latency_median_ms", "size", "arena_ram", "parameters", "epochs_run", "best_epoch", "train_seconds"];
  const lines = [header.join(",")];
  for (const m of rows) {
    const blk = activeStageBlock(m) || {};
    const tm = activeTestMetrics(m) || {};
    const tr = m.training || {};
    const vals = [
      m.key, `"${String(m.name).replace(/"/g, '""')}"`, m.tag, stage, tkey,
      tm.acc ?? "", tm.macro_f1 ?? "", tm.n?.f1 ?? "", tm.s?.f1 ?? "", tm.v?.f1 ?? "",
      blk.latency_median_ms ?? "", `"${blk.size_human || ""}"`, `"${blk.arena_human || ""}"`,
      m.parameters ?? "", tr.epochs_run ?? "", tr.best_epoch ?? "", tr.seconds ?? ""
    ];
    lines.push(vals.join(","));
  }
  const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `cardioedge_models_${stage}_${tkey}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

["runFilter", "optRunFilter", "cmpRunFilter", "testSetSelect", "cmpTestSetSelect", "stageSelect"].forEach((id) => {
  if ($(id)) {
    $(id).addEventListener("change", (e) => {
      if (id === "runFilter" || id === "optRunFilter" || id === "cmpRunFilter") {
        ["runFilter", "optRunFilter", "cmpRunFilter"].forEach((oid) => {
          if ($(oid) && oid !== id) $(oid).value = e.target.value;
        });
      }
      if (id === "testSetSelect" && $("cmpTestSetSelect")) $("cmpTestSetSelect").value = e.target.value;
      if (id === "cmpTestSetSelect" && $("testSetSelect")) $("testSetSelect").value = e.target.value;
      refreshLab();
    });
  }
});
if ($("exportCsvBtn")) $("exportCsvBtn").addEventListener("click", exportVisibleCsv);
if ($("exportOptCsvBtn")) $("exportOptCsvBtn").addEventListener("click", exportOptimizedCsv);
if ($("exportCmpCsvBtn")) $("exportCmpCsvBtn").addEventListener("click", exportCompareCsv);
if ($("tabTrainedBtn")) $("tabTrainedBtn").addEventListener("click", () => switchTab("trained"));
if ($("tabOptimizedBtn")) $("tabOptimizedBtn").addEventListener("click", () => switchTab("optimized"));
if ($("tabCompareBtn")) $("tabCompareBtn").addEventListener("click", () => switchTab("compare"));
if (location.hash === "#optimized-report") switchTab("optimized", false);
else if (location.hash === "#compare-report") switchTab("compare", false);
window.addEventListener("hashchange", () => {
  if (location.hash === "#optimized-report") switchTab("optimized", false);
  else if (location.hash === "#compare-report") switchTab("compare", false);
  else if (location.hash === "#trained-lab") switchTab("trained", false);
});

async function loadLabData() {
  try {
    const res = await fetch("data/models.json", { cache: "no-store" });
    if (res.ok) {
      LAB_DATA = await res.json();
      MODELS = LAB_DATA.models || [];
    }
  } catch (_) {
    /* file:// fallback already loaded via js/models-data.js */
  }
  populateRunFilter();
  refreshLab();
}

populateRunFilter();
refreshLab();
loadLabData();
window.addEventListener("resize", () => {
  if ($("trained-lab") && !$("trained-lab").hidden) renderModelChart();
  if ($("compare-report") && !$("compare-report").hidden) {
    const run = $("cmpRunFilter") ? $("cmpRunFilter").value : "all";
    const tkey = $("cmpTestSetSelect") ? $("cmpTestSetSelect").value : "mitbih";
    renderCompareChart(MODELS.filter((m) => run === "all" || m.tag === run), tkey);
  }
});
