/* CardioEdgeAI — 100% real ECG analysis + Model Lab UI.
 *
 * Every analysis run (uploaded file OR real dataset recording from data/raw/)
 * calls POST /api/analyze, preprocesses at 360 Hz, runs every trained INT8/TFLite
 * model from models/trained_models/ & models/optimized_models/, and renders
 * the real ECG trace, beat markers, 8-category clinical report, and verdicts.
 */
"use strict";

/* ════════════════ helpers ════════════════ */
const $ = (id) => document.getElementById(id);

const CATEGORIES = [
  { id: "nsr",              name: "Normal Sinus Rhythm",             level: "Beat" },
  { id: "lbbb",             name: "LBBB (Left Bundle Block)",        level: "Beat" },
  { id: "rbbb",             name: "RBBB (Right Bundle Block)",       level: "Beat" },
  { id: "pac",              name: "PAC / Supraventricular",          level: "Beat" },
  { id: "pvc",              name: "PVC / Ventricular",               level: "Beat" },
  { id: "fusion",           name: "Fusion Beat (F)",                 level: "Beat" },
  { id: "paced",            name: "Paced / Unknown (Q)",             level: "Beat" },
  { id: "afib",             name: "Atrial Fibrillation",             level: "Rhythm" },
  { id: "afl",              name: "Atrial Flutter",                  level: "Rhythm" },
  { id: "brady",            name: "Sinus Bradycardia",               level: "Rate" },
  { id: "tachy",            name: "Sinus Tachycardia",               level: "Rate" },
  { id: "svt_other",        name: "SVT / Other Rhythm",              level: "Rhythm" },
  { id: "vt",               name: "Ventricular Tachycardia (VT)",    level: "Pattern" },
  { id: "bigeminy_couplet", "name": "Ventricular Bigeminy / Couplet", level: "Pattern" },
  { id: "sinus_pause",      name: "Sinus Pause / Arrest",            level: "Pattern" },
  { id: "bbb",              name: "Wide QRS / Conduction Delay",     level: "Conduction" },
];

const BEAT_COLORS = {
  N: "#2dd4a7",
  L: "#60a5fa",
  R: "#22d3ee",
  S: "#f5a524",
  V: "#f87171",
  F: "#c084fc",
  Q: "#94a3b8",
};

function fmtCounts(counts, sup) {
  const c = counts || {};
  const keys = Array.isArray(sup) && sup.length ? sup : ["N", "S", "V"];
  return keys.map((k) => `${k}:${c[k] ?? 0}`).join(" ");
}

const VIEW_SEC = 6;

/* ════════════════ canvas rendering ════════════════ */
const canvas = $("ecgCanvas");
const ctx = canvas.getContext("2d");
let sig = null, beats = null, stripFs = 200, stripSec = 30;
let animStart = 0, drawToken = 0;

const ECG_H = 270;

function sizeCanvas() {
  const dpr = window.devicePixelRatio || 1;
  canvas.width = canvas.clientWidth * dpr;
  canvas.height = ECG_H * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
window.addEventListener("resize", sizeCanvas);

function drawECG(now, token) {
  if (!sig || token !== drawToken) return;
  const W = canvas.clientWidth, H = ECG_H;
  ctx.clearRect(0, 0, W, H);

  const viewLen = Math.min(VIEW_SEC, stripSec);
  const off = stripSec > VIEW_SEC ? ((now - animStart) / 1000) % stripSec : 0;
  const i0 = off * stripFs, span = viewLen * stripFs;

  let sigMin = sig[0] ?? -1, sigMax = sig[0] ?? 1;
  for (let i = 1; i < sig.length; i++) {
    if (sig[i] < sigMin) sigMin = sig[i];
    if (sig[i] > sigMax) sigMax = sig[i];
  }
  const ampSpan = Math.max(sigMax - sigMin, 1e-3);
  const topPad = 42, bottomPad = 18;
  const y = (v) => topPad + ((sigMax - v) / ampSpan) * (H - topPad - bottomPad);

  ctx.beginPath();
  ctx.lineWidth = 2; ctx.lineJoin = "round";
  ctx.strokeStyle = "#34d399";
  ctx.shadowColor = "rgba(52,211,153,.45)"; ctx.shadowBlur = 6;
  for (let px = 0; px <= W; px++) {
    const idx = Math.floor(i0 + (px / W) * span);
    const v = sig[idx % sig.length];
    px === 0 ? ctx.moveTo(px, y(v)) : ctx.lineTo(px, y(v));
  }
  ctx.stroke();
  ctx.shadowBlur = 0;

  if (stripSec > VIEW_SEC) {
    ctx.fillStyle = "rgba(56,189,248,.9)";
    ctx.fillRect(W - 2, 0, 2, H);
    ctx.fillStyle = "rgba(56,189,248,.08)";
    ctx.fillRect(W - 40, 0, 40, H);
  }

  const t0 = off;
  ctx.font = "700 11px ui-monospace, monospace";
  ctx.textAlign = "center";
  for (const b of beats) {
    const tb = stripSec > VIEW_SEC
      ? ((b.t - t0) % stripSec + stripSec) % stripSec
      : b.t;
    if (tb > viewLen) continue;
    const px = (tb / viewLen) * W;
    ctx.fillStyle = BEAT_COLORS[b.cls] || "#2dd4a7";
    ctx.beginPath();
    ctx.arc(px, 26, 3.5, 0, 6.29); ctx.fill();
    if (b.cls !== "N") ctx.fillText(b.cls, px, 15);
  }
  if (stripSec > VIEW_SEC) requestAnimationFrame((t) => drawECG(t, token));
}

/* ════════════════ upload & dataset source handling ════════════════ */
const dropzone = $("dropzone"), fileInput = $("fileInput"), fileName = $("fileName");
let uploadedFiles = [];

function clearError() {
  $("analysisError").hidden = true;
  $("analysisErrorText").textContent = "";
}
function showError(title, msg) {
  $("analysisErrorTitle").textContent = title;
  $("analysisErrorText").textContent = msg;
  $("analysisError").hidden = false;
}
function syncAnalyzeButton() {
  $("analyzeBtn").disabled = uploadedFiles.length === 0;
}

function resetAll() {
  ++drawToken;
  sig = null;
  beats = null;
  currentCase = null;
  uploadedFiles = [];
  if (fileInput) fileInput.value = "";
  if (fileName) fileName.textContent = "";
  ["patientId", "patientAge", "patientSex", "sampleRateInput"].forEach((id) => {
    if ($(id)) $(id).value = "";
  });
  clearError();
  $("signalSection").hidden = true;
  $("report").hidden = true;
  $("progressOverlay").hidden = true;
  document.querySelector(".signal-stats").hidden = true;
  if ($("allModelsReportCard")) $("allModelsReportCard").hidden = true;
  if ($("stageCompareBox")) $("stageCompareBox").hidden = true;
  if ($("secondaryFindings")) { $("secondaryFindings").innerHTML = ""; $("secondaryFindings").hidden = true; }
  if ($("layersGrid")) $("layersGrid").innerHTML = "";
  syncAnalyzeButton();
}

$("resetBtn").addEventListener("click", resetAll);
window.addEventListener("pageshow", () => resetAll());

function acceptFiles(fileList) {
  const arr = [...fileList].filter(Boolean);
  if (!arr.length) return;
  uploadedFiles = arr;
  const totalKb = arr.reduce((s, f) => s + f.size, 0) / 1024;
  const label = arr.length === 1 ? arr[0].name : arr.map((f) => f.name).join(" + ");
  fileName.textContent = `✔ ${label} — ${totalKb.toFixed(1)} KB`;
  clearError();
  syncAnalyzeButton();
}

dropzone.addEventListener("click", () => fileInput.click());
dropzone.addEventListener("keydown", (e) => e.key === "Enter" && fileInput.click());
fileInput.addEventListener("change", () => fileInput.files.length && acceptFiles(fileInput.files));
["dragenter", "dragover"].forEach((ev) =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.remove("drag"); }));
dropzone.addEventListener("drop", (e) => {
  if (e.dataTransfer.files.length) acceptFiles(e.dataTransfer.files);
});

/* ════════════════ real inference & report rendering ════════════════ */
let currentCase = null;

function renderLayersCard(payload) {
  const grid = $("layersGrid");
  const hint = $("layersModeHint");
  const layers = payload.layers;
  if (!grid || !layers) return;

  const beatLayer = layers.beat || {};
  const rhyLayer = layers.rhythm || {};
  const patLayer = layers.patterns || {};
  const sup = beatLayer.supported_classes || ["N", "S", "V"];
  const is7 = Boolean(beatLayer.is_7class);

  if (hint) {
    const beatTag = is7 ? "Beat: 7-class active" : `Beat: ${sup.join("/")} active`;
    const rhyTag = rhyLayer.source === "ai_model"
      ? `Rhythm: ${rhyLayer.model_name}`
      : "Rhythm: RR/HR screening";
    hint.textContent = `${beatTag} · ${rhyTag} · Pattern Rules active`;
  }

  const beatOrder = ["N", "L", "R", "S", "V", "F", "Q"];
  const beatRowsHtml = beatOrder.map((cls) => {
    const info = (beatLayer.classes || {})[cls] || { label: cls, count: 0, pct: 0, supported: sup.includes(cls) };
    const dotColor = BEAT_COLORS[cls] || "#2dd4a7";
    const rightTxt = info.supported
      ? `<b>${info.count}</b> <span class="muted small">(${info.pct.toFixed(1)}%)</span>`
      : `<span class="muted small">— (needs 7-class)</span>`;
    return `<div class="layer-row ${info.supported ? "" : "dimmed"}">
      <span class="layer-name"><i class="dot" style="background:${dotColor}"></i>${info.label}</span>
      <span>${rightTxt}</span>
    </div>`;
  }).join("");

  const rhyOrder = ["SR", "AFIB", "AFL", "OTHER"];
  const rhyLabels = rhyLayer.labels || {};
  const rhyScores = rhyLayer.scores || {};
  const rhyEpisodes = rhyLayer.episodes || {};
  const rhyParox = rhyLayer.paroxysmal || {};
  const rhyRowsHtml = rhyOrder.map((code) => {
    const sc = Number(rhyScores[code] ?? 0);
    const isTop = rhyLayer.primary_code === code;
    const ep = rhyEpisodes[code] || {};
    const epHint = (code !== "SR" && ep.window_pct >= 10)
      ? ` <span class="muted small">(${rhyParox[code] ? "parox. " : ""}${ep.window_pct.toFixed(0)}% win, peak ${ep.peak_prob.toFixed(0)}%)</span>`
      : "";
    return `<div class="layer-row ${isTop ? "active" : ""}">
      <span class="layer-name">${rhyLabels[code] || code}${epHint}</span>
      <span><b>${sc.toFixed(1)}%</b></span>
    </div>`;
  }).join("") + (rhyLayer.rate_status
    ? `<div class="layer-row"><span class="layer-name muted">Rate Engine</span><span><b>${rhyLayer.rate_status}</b></span></div>`
    : "");
  const rrb = rhyLayer.rr_biomarkers || null;
  const rrBioHtml = rrb
    ? `<div class="layer-row" style="border-top:1px dashed var(--line);margin-top:4px;padding-top:6px">
        <span class="layer-name muted">RR Entropy / CV</span>
        <span class="small"><b>H=${rrb.shannon_entropy.toFixed(2)}</b> · CV=${rrb.rr_cv.toFixed(2)} · pNN50=${rrb.pnn50_pct.toFixed(0)}%</span>
      </div>`
    : "";

  const patSpecs = [
    ["Ventricular Tachycardia (VT)", patLayer.vt],
    ["Bigeminy / Couplet", patLayer.bigeminy_couplet],
    ["Sinus Pause / Arrest", patLayer.sinus_pause],
    ["PAC / SVT Run (3+ S)", patLayer.svt_run],
  ];
  const patRowsHtml = patSpecs.map(([title, item]) => {
    const it = item || {};
    const det = Boolean(it.detected);
    const pillCls = det ? "alert" : "clear";
    return `<div class="pattern-item ${det ? "detected" : ""}">
      <div class="pattern-top">
        <b>${title}</b>
        <span class="pat-pill ${pillCls}">${det ? "Detected" : "Clear"}</span>
      </div>
      <p class="muted small">${it.detail || "—"}</p>
    </div>`;
  }).join("");

  const beatBadge = is7 ? `<span class="badge ok">7-class AI</span>` : `<span class="badge pending">3-class AI (${sup.join("/")})</span>`;
  const rhyBadge = rhyLayer.source === "ai_model"
    ? `<span class="badge ok">Rhythm AI</span>`
    : `<span class="badge pending">RR Screening</span>`;

  grid.innerHTML = `
    <div class="layer-box">
      <div class="layer-box-head"><b>1. Beat Model</b>${beatBadge}</div>
      <div class="layer-list">${beatRowsHtml}</div>
    </div>
    <div class="layer-box">
      <div class="layer-box-head"><b>2. Rhythm Model</b>${rhyBadge}</div>
      <div class="layer-list">${rhyRowsHtml}${rrBioHtml}</div>
    </div>
    <div class="layer-box">
      <div class="layer-box-head"><b>3. Pattern Rules</b><span class="badge ok">Active</span></div>
      <div class="pattern-list">${patRowsHtml}</div>
    </div>`;
}

function renderReportFromReal(payload) {
  stripFs = payload.preview_fs || 200;
  stripSec = payload.preview_sec || (payload.signal.length / stripFs);
  sig = Float32Array.from(payload.signal);
  beats = payload.beats;

  animStart = performance.now();
  const token = ++drawToken;
  requestAnimationFrame((t) => drawECG(t, token));
  document.querySelector(".signal-stats").hidden = false;

  const f = payload.finding;
  const st = payload.stats;
  const pm = payload.primary_model;
  const stageBadge = pm.quantized ? "Optimized INT8" : "Unoptimized float32";
  const layerBadge = f.layer ? `<span class="chip">${f.layer}</span>` : "";
  $("findingName").textContent = f.name;
  const beatConfNote = f.beat_mean_conf != null ? ` · Beat avg conf ${f.beat_mean_conf.toFixed(1)}%` : "";
  $("findingLevel").innerHTML =
    `<span class="chip">${f.level}</span>${layerBadge} · <b>${pm.name} (${pm.tag} · ${stageBadge})</b> · ${payload.file_label} [${payload.format}, ${payload.source_fs} Hz]${beatConfNote}`;

  const secBox = $("secondaryFindings");
  const secList = payload.secondary_findings || [];
  if (secBox) {
    if (secList.length) {
      secBox.innerHTML = `<span class="muted small">Also detected:</span> ` +
        secList.map((s) => `<span class="layer-tag">${s.name} · ${s.score.toFixed(0)}%</span>`).join(" ");
      secBox.hidden = false;
    } else {
      secBox.innerHTML = "";
      secBox.hidden = true;
    }
  }

  const C = 2 * Math.PI * 52;
  const arc = $("confidenceArc");
  arc.style.strokeDasharray = C;
  arc.style.strokeDashoffset = C;
  requestAnimationFrame(() => (arc.style.strokeDashoffset = C * (1 - f.confidence / 100)));
  $("confidenceText").textContent = f.confidence.toFixed(1) + "%";

  $("stDuration").textContent = `${payload.duration_s.toFixed(1)} s (${payload.preview_sec} s view)`;
  $("stBeats").textContent = payload.n_beats;
  $("stRate").textContent = st.hr_mean.toFixed(0) + " BPM";
  $("stRr").textContent = `${st.rr_mean_ms.toFixed(0)} ± ${st.rr_sd_ms.toFixed(0)} ms`;

  renderLayersCard(payload);

  const sup = payload.supported_beat_classes || ["N", "S", "V"];
  if ($("beatClassModeBadge")) {
    $("beatClassModeBadge").textContent = `(${sup.length}-class model: ${sup.join(", ")})`;
  }
  for (const row of $("beatDistribution").children) {
    const cls = row.dataset.cls;
    const d = payload.distribution[cls] || { count: 0, pct: 0, supported: sup.includes(cls) };
    const isSup = d.supported !== false && sup.includes(cls);
    row.classList.toggle("dimmed", !isSup);
    row.querySelector(".bar i").style.width = (isSup ? d.pct : 0) + "%";
    row.querySelector("b").textContent = isSup ? `${d.pct.toFixed(1)}% (${d.count})` : "— (3-cls)";
  }
  $("beatDistNote").textContent =
    `Real inference via ${pm.name} (${pm.ms_per_beat} ms/beat, QRS ~${st.qrs_ms.toFixed(0)} ms).` +
    (sup.length < 7 ? " L/R/F/Q populate automatically once a 7-class Beat model is trained." : "");

  $("riskList").innerHTML = payload.risk.map((r, i) => {
    const idxNum = CATEGORIES.findIndex((c) => c.id === r.id);
    const idxLabel = idxNum >= 0 ? idxNum + 1 : i + 1;
    const layerTag = r.layer ? `<span class="layer-tag">${r.layer}</span>` : "";
    const isUnavail = r.status === "needs_7class";
    const pctText = isUnavail ? "7-cls" : `${r.score.toFixed(1)}%`;
    return `
    <div class="risk-row ${i === 0 ? "top" : ""} ${isUnavail ? "dimmed" : ""}">
      <span class="idx">${idxLabel}</span>
      <div><div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:3px">
        <span>${r.name}</span>${layerTag}</div>
      <div class="track"><i></i></div></div>
      <span class="pct">${pctText}</span>
    </div>`;
  }).join("");
  requestAnimationFrame(() =>
    [...$("riskList").querySelectorAll(".risk-row")].forEach((row, i) =>
      (row.querySelector(".track i").style.width = (payload.risk[i].status === "needs_7class" ? 0 : payload.risk[i].score) + "%")));

  $("hrMin").textContent = st.hr_min.toFixed(0) + " BPM";
  $("hrMean").textContent = st.hr_mean.toFixed(0) + " BPM";
  $("hrMax").textContent = st.hr_max.toFixed(0) + " BPM";
  $("rrIrregularity").textContent =
    st.rr_sd_ms > 120 ? `Irregular (SDNN ${st.rr_sd_ms.toFixed(0)} ms)`
                      : `Regular (SDNN ${st.rr_sd_ms.toFixed(0)} ms)`;
  $("interpretationText").textContent = payload.interpretation;

  const cmp = payload.stage_compare || {};
  const cmpBox = $("stageCompareBox");
  if (cmp.before || cmp.after) {
    const fmtPill = (blk, isOpt) => {
      if (!blk) return "";
      const sz = blk.size_kb != null ? ` · ${blk.size_kb} KB` : "";
      const ftxt = blk.finding_name ? `${blk.finding_name} · ` : "";
      return `<div class="stage-pill ${isOpt ? "active" : ""}">
        <b>${blk.label}</b>
        <span>${ftxt}${fmtCounts(blk.counts, blk.supported_classes || sup)}<br>Conf ${blk.mean_conf}% · ${blk.ms_per_beat} ms/beat${sz}</span>
      </div>`;
    };
    const agreeHtml = cmp.agreement_pct != null
      ? `<div class="stage-pill"><b>float32 vs INT8 Match</b><span><b>${cmp.agreement_pct}%</b> exact beat agreement across ${payload.n_beats} beats</span></div>`
      : "";
    cmpBox.innerHTML = fmtPill(cmp.before, false) + fmtPill(cmp.after, true) + agreeHtml;
    cmpBox.hidden = false;
  } else {
    cmpBox.hidden = true;
  }

  const mvList = payload.model_verdicts || [];

  // Render 1D Occlusion XAI Saliency Heatmap + Patient Baseline Summary
  const xaiCard = $("xaiCard");
  const xai = payload.xai || null;
  const pers = payload.personalization || {};
  if (xaiCard && xai && Array.isArray(xai.waveform) && Array.isArray(xai.importance)) {
    xaiCard.hidden = false;
    $("xaiMetaHint").textContent =
      `Beat #${xai.beat_index + 1} @ ${xai.beat_t_s.toFixed(2)} s · Predicted ${xai.beat_cls} (${xai.beat_conf.toFixed(1)}%)` +
      (payload.sveb_calibrated ? " · SVEB-calibrated" : "");
    const xc = $("xaiCanvas");
    const dpr = window.devicePixelRatio || 1;
    const cw = xc.clientWidth || 640;
    const ch = 160;
    xc.width = cw * dpr;
    xc.height = ch * dpr;
    const xctx = xc.getContext("2d");
    xctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    xctx.clearRect(0, 0, cw, ch);

    const w = xai.waveform, imp = xai.importance, n = w.length;
    const mn = Math.min(...w), mx = Math.max(...w), span = Math.max(mx - mn, 1e-3);
    const barW = cw / n;
    for (let i = 0; i < n; i++) {
      const a = Math.max(0, Math.min(1, imp[i] || 0));
      if (a > 0.08) {
        xctx.fillStyle = `rgba(248,113,113,${(0.12 + a * 0.42).toFixed(3)})`;
        xctx.fillRect(i * barW, 0, Math.ceil(barW), ch);
      }
    }
    xctx.beginPath();
    xctx.lineWidth = 2.2;
    xctx.strokeStyle = "#34d399";
    for (let i = 0; i < n; i++) {
      const px = (i / Math.max(1, n - 1)) * cw;
      const py = 18 + ((mx - w[i]) / span) * (ch - 36);
      i === 0 ? xctx.moveTo(px, py) : xctx.lineTo(px, py);
    }
    xctx.stroke();

    const persHtml = pers.available
      ? `<div><b>Patient baseline match:</b> r = ${pers.median_corr.toFixed(3)}</div>
         <div><b>Morphological outliers:</b> ${pers.outlier_count} (${pers.outlier_pct.toFixed(1)}%)</div>`
      : `<div><b>Patient baseline:</b> needs ≥3 normal beats</div>`;
    $("xaiSummary").innerHTML = `
      <div><b>Key decision region:</b> <span style="color:var(--danger)">${xai.top_region}</span></div>
      <div><b>Method:</b> 1D sliding occlusion saliency (ArrhythmiaVision / QRSAN style)</div>
      ${persHtml}
      <div class="muted">Red shading marks waveform regions whose removal most lowers the model's confidence.</div>`;
  } else if (xaiCard) {
    xaiCard.hidden = true;
  }

  const repCard = $("allModelsReportCard");
  const repBody = $("reportModelsTable") ? $("reportModelsTable").querySelector("tbody") : null;
  if (repCard && repBody && mvList.length) {
    const cons = payload.consensus || {};
    $("consensusBadge").textContent = cons.total
      ? `— ${cons.agree}/${cons.total} models agree on ${cons.finding}`
      : "";
    const fmtSide = (blk, mSup) => {
      if (!blk) return "—";
      return `<b>${blk.finding_name}</b><br><span class="muted small">${fmtCounts(blk.counts, blk.supported_classes || mSup)} · ${blk.mean_conf}% conf</span>`;
    };
    repBody.innerHTML = mvList.map((v) => {
      const b = v.before, a = v.after;
      const mSup = v.supported_classes || sup;
      const spd = (b || a)
        ? `${b ? b.ms_per_beat + " ms" : "—"} → <b>${a ? a.ms_per_beat + " ms" : "—"}</b>`
        : "—";
      const sz = (b?.size_kb != null || a?.size_kb != null)
        ? `${b?.size_kb != null ? b.size_kb + " KB" : "—"} → <b>${a?.size_kb != null ? a.size_kb + " KB" : "—"}</b>`
        : "—";
      const matchBadge = v.agreement_pct == null ? "—"
        : `<span class="badge ${v.agreement_pct >= 95 ? "ok" : "pending"}">${v.agreement_pct}%</span>`;
      const tagText = v.tag !== "plain" ? ` (${v.tag})` : "";
      const depBadge = v.is_deployed ? ` <span class="badge ok">deployed</span>` : "";
      return `<tr class="${v.is_deployed ? "deployed" : ""}">
        <td><b>${v.key} · ${v.name}</b>${tagText}${depBadge}</td>
        <td>${fmtSide(b, mSup)}</td>
        <td>${fmtSide(a, mSup)}</td>
        <td>${spd}<br><span class="muted small">${sz}</span></td>
        <td>${matchBadge}</td>
      </tr>`;
    }).join("");
    repCard.hidden = false;
  } else if (repCard) {
    repCard.hidden = true;
  }

  currentCase = {
    mode: "real",
    fileKey: payload.file_label,
    conf: f.confidence,
    cat: { id: f.id, name: f.name, level: f.level },
    interpText: payload.interpretation,
    st: {
      beats: payload.n_beats,
      rrMean: st.rr_mean_ms,
      rrSD: st.rr_sd_ms,
      hrMean: st.hr_mean,
      hrMin: st.hr_min,
      hrMax: st.hr_max,
    },
  };
}

async function runAnalysis() {
  clearError();
  if (!uploadedFiles.length) return;

  const MAX_UPLOAD_BYTES = 100 * 1024 * 1024;
  const totalBytes = uploadedFiles.reduce((sum, f) => sum + (f.size || 0), 0);
  if (totalBytes === 0) {
    showError("Empty file:", "The selected file is 0 bytes. Please choose a valid ECG recording.");
    return;
  }
  if (totalBytes > MAX_UPLOAD_BYTES) {
    const mb = (totalBytes / (1024 * 1024)).toFixed(1);
    showError(
      "File too large:",
      `Total upload size is ${mb} MB (maximum allowed is 100 MB). Please upload a shorter ECG segment (e.g., 10–30 seconds or a few minutes).`
    );
    return;
  }
  const exts = new Set(uploadedFiles.map((f) => (f.name.split(".").pop() || "").toLowerCase()));
  if ((exts.has("dat") || exts.has("mat")) && !exts.has("hea")) {
    showError(
      "Missing header file (.hea):",
      "WFDB .dat/.mat recordings require their matching .hea file. Please select and upload both files together."
    );
    return;
  }

  $("analyzeBtn").disabled = true;
  $("signalSection").hidden = false;
  $("report").hidden = true;
  sizeCanvas();
  const _cv = $("ecgCanvas");
  if (_cv) {
    const _ctx = _cv.getContext("2d");
    if (_ctx) _ctx.clearRect(0, 0, _cv.width, _cv.height);
  }
  if ($("windowRange")) $("windowRange").textContent = "—";
  $("progressOverlay").hidden = false;
  document.querySelector(".signal-stats").hidden = true;

  const steps = [...$("progressSteps").children];
  steps.forEach((li) => (li.className = ""));
  const setStep = (idx) => steps.forEach((li, i) => {
    li.className = i < idx ? "done" : i === idx ? "active" : "";
  });

  setStep(0);
  const fd = new FormData();
  uploadedFiles.forEach((f) => fd.append("files", f, f.name));
  const fsVal = $("sampleRateInput").value.trim();
  if (fsVal) fd.append("fs", fsVal);
  const ageVal = $("patientAge") ? $("patientAge").value.trim() : "";
  if (ageVal) fd.append("age", ageVal);
  const stageVal = $("inferenceStage") ? $("inferenceStage").value : "before";
  fd.append("stage", stageVal);

  let tick = 1;
  const timer = setInterval(() => {
    if (tick < steps.length - 1) setStep(tick++);
  }, 350);

  try {
    const resp = await fetch("/api/analyze", { method: "POST", body: fd });
    const data = await resp.json().catch(() => ({ error: `HTTP ${resp.status}` }));
    clearInterval(timer);
    if (!resp.ok || data.error) {
      throw new Error(data.error || `Server error (${resp.status})`);
    }
    steps.forEach((li) => (li.className = "done"));
    $("progressOverlay").hidden = true;
    renderReportFromReal(data);
    $("report").hidden = false;
    $("report").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    clearInterval(timer);
    $("progressOverlay").hidden = true;
    $("signalSection").hidden = true;
    const hint = err.message.includes("Failed to fetch") || window.location.protocol === "file:"
      ? " Start the live server with ./tools/launch_web.sh and open http://localhost:8080/index.html."
      : "";
    showError("Real ECG analysis failed:", `${err.message}${hint}`);
  } finally {
    syncAnalyzeButton();
  }
}
$("analyzeBtn").addEventListener("click", runAnalysis);

/* ── ECG printout overlay ── */
function openEcgPrintout() {
  if (!currentCase || !sig || !currentCase.st) return;
  drawEcgReport($("ecgReportCanvas"), {
    sig, beats, fs: stripFs, ...currentCase,
    patient: {
      id: $("patientId").value.trim() || "—",
      age: $("patientAge").value || "—",
      sex: $("patientSex").value || "—",
    },
  });
  $("ecgReportOverlay").hidden = false;
  document.body.style.overflow = "hidden";
}
function closeEcgPrintout() {
  $("ecgReportOverlay").hidden = true;
  document.body.style.overflow = "";
}
$("downloadReportBtn").addEventListener("click", openEcgPrintout);
$("reportCloseBtn").addEventListener("click", closeEcgPrintout);
$("ecgReportOverlay").addEventListener("click", (e) => {
  if (e.target === $("ecgReportOverlay")) closeEcgPrintout();
});
$("reportPngBtn").addEventListener("click", () => {
  const a = document.createElement("a");
  a.href = $("ecgReportCanvas").toDataURL("image/png");
  a.download = `ECG_Report_${$("patientId").value.trim() || "case"}_${Date.now()}.png`;
  a.click();
});
$("reportPrintBtn").addEventListener("click", () => {
  document.body.classList.add("printing-report");
  window.print();
  window.addEventListener("afterprint",
    () => document.body.classList.remove("printing-report"), { once: true });
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeEcgPrintout(); });
$("newAnalysisBtn").addEventListener("click", () => {
  resetAll();
  $("analysis").scrollIntoView({ behavior: "smooth" });
});

syncAnalyzeButton();
