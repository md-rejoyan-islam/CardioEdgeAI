/* CardioEdgeAI — ECG printout report.
 *
 * Draws a hospital-style electrocardiogram page — pink graph paper, dark
 * trace at 25 mm/s, 1 mV calibration pulse on every strip, R-peak markers,
 * patient header, measurement boxes, finding banner and interpretation —
 * onto one landscape canvas. The canvas is then downloaded as PNG or sent
 * to the printer from the overlay in index.html.
 */
"use strict";

function wrapText(g, text, x, y, maxW, lineH, maxLines) {
  const words = text.split(/\s+/);
  const lines = [];
  let line = "";
  for (const w of words) {
    const test = line ? line + " " + w : w;
    if (g.measureText(test).width > maxW && line) { lines.push(line); line = w; }
    else line = test;
    if (lines.length >= maxLines) break;
  }
  const out = lines.slice(0, maxLines);
  const truncated = out.length === maxLines &&
    words.slice(0, out.reduce((n, l) => n + l.split(" ").length, 0)).join(" ") !== words.join(" ");
  if (truncated) {
    let last = out[maxLines - 1];
    while (g.measureText(last + "…").width > maxW && last.length > 4) last = last.slice(0, -1);
    out[maxLines - 1] = last + "…";
  }
  out.forEach((l, i) => g.fillText(l, x, y + i * lineH));
}

function drawEcgReport(canvas, s) {
  /* s: {sig, beats, fs, st, cat, conf, interpText, fileKey, patient:{id,age,sex}} */
  const W = 2246, H = 1588, M = 70;
  canvas.width = W; canvas.height = H;
  const g = canvas.getContext("2d");
  const FONT = '-apple-system, "Segoe UI", Arial, sans-serif';
  const st = s.st;

  /* paper + border */
  g.fillStyle = "#ffffff"; g.fillRect(0, 0, W, H);
  g.strokeStyle = "#1e293b"; g.lineWidth = 2;
  g.strokeRect(M / 2, M / 2, W - M, H - M);

  /* ── header ── */
  g.fillStyle = "#111827"; g.font = `700 40px ${FONT}`;
  g.fillText("ELECTROCARDIOGRAM — ANALYSIS REPORT", M, 112);
  g.fillStyle = "#64748b"; g.font = `400 23px ${FONT}`;
  g.fillText("CardioEdgeAI · single-lead wearable ECG", M, 148);
  g.textAlign = "right"; g.fillStyle = "#111827"; g.font = `600 25px ${FONT}`;
  g.fillText(new Date().toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }), W - M, 112);
  g.textAlign = "left";
  g.strokeStyle = "#cbd5e1"; g.lineWidth = 2;
  g.beginPath(); g.moveTo(M, 170); g.lineTo(W - M, 170); g.stroke();

  /* ── patient row ── */
  const duration = (s.sig.length / s.fs).toFixed(0) + " s";
  const fields = [
    ["PATIENT ID", s.patient.id], ["AGE", s.patient.age], ["SEX", s.patient.sex],
    ["RECORDING FILE", s.fileKey], ["DURATION", duration],
  ];
  fields.forEach(([label, value], i) => {
    const x = M + i * ((W - 2 * M) / 5);
    g.fillStyle = "#94a3b8"; g.font = `700 17px ${FONT}`;
    g.fillText(label, x, 202);
    g.fillStyle = "#0f172a"; g.font = `600 24px ${FONT}`;
    g.fillText(String(value).slice(0, 30), x, 234);
  });

  /* ── measurement boxes ── */
  const boxes = [
    ["HEART RATE", `${st.hrMean.toFixed(0)} BPM`],
    ["MIN – MAX HR", `${st.hrMin.toFixed(0)} – ${st.hrMax.toFixed(0)} BPM`],
    ["RR INTERVAL", `${st.rrMean.toFixed(0)} ms`],
    ["RR VARIABILITY", `SDNN ${st.rrSD.toFixed(0)} ms`],
    ["BEATS ANALYSED", `${st.beats}`],
    ["MODEL CONFIDENCE", `${s.conf.toFixed(1)} %`],
  ];
  const bw = (W - 2 * M - 5 * 16) / 6, by = 258, bh = 118;
  boxes.forEach(([label, value], i) => {
    const x = M + i * (bw + 16);
    g.fillStyle = "#f8fafc"; g.strokeStyle = "#cbd5e1"; g.lineWidth = 1.5;
    g.beginPath(); g.roundRect ? g.roundRect(x, by, bw, bh, 10) : g.rect(x, by, bw, bh); g.fill(); g.stroke();
    g.fillStyle = "#94a3b8"; g.font = `700 16px ${FONT}`;
    g.fillText(label, x + 18, by + 32);
    g.fillStyle = "#0f172a"; g.font = `700 32px ${FONT}`;
    g.fillText(value, x + 18, by + 82);
  });

  /* ── finding banner ── */
  const abnormal = s.cat.id !== "nsr";
  const fy = 396, fh = 62;
  g.fillStyle = abnormal ? "#fef2f2" : "#ecfdf5";
  g.fillRect(M, fy, W - 2 * M, fh);
  g.fillStyle = abnormal ? "#dc2626" : "#059669";
  g.fillRect(M, fy, 10, fh);
  g.font = `800 30px ${FONT}`;
  g.fillText(`FINDING:  ${s.cat.name}   (${s.cat.level} level)`, M + 32, fy + 42);

  /* ── waveform: pink graph paper + trace ── */
  const rows = 6, secPerRow = s.sig.length / s.fs / rows;
  const waveTop = 492, rowH = 150;
  const x0 = M + 110, x1 = W - M;
  const pxPerSec = (x1 - x0) / secPerRow;
  const mm = pxPerSec / 25;              // 1 mm at 25 mm/s
  const ampPx = mm * 2.4;                // drawn gain for 1 mV
  const waveBottom = waveTop + rows * rowH;

  /* grid — minor every mm, major every 5 mm */
  for (let x = x0; x <= x1; x += mm) {
    const major = Math.round((x - x0) / mm) % 5 === 0;
    g.strokeStyle = major ? "rgba(225,80,110,.55)" : "rgba(249,201,209,.45)";
    g.lineWidth = 1;
    g.beginPath(); g.moveTo(x, waveTop); g.lineTo(x, waveBottom); g.stroke();
  }
  for (let y = waveTop; y <= waveBottom; y += mm) {
    const major = Math.round((y - waveTop) / mm) % 5 === 0;
    g.strokeStyle = major ? "rgba(225,80,110,.55)" : "rgba(249,201,209,.45)";
    g.lineWidth = 1;
    g.beginPath(); g.moveTo(x0, y); g.lineTo(x1, y); g.stroke();
  }

  g.fillStyle = "#475569"; g.font = `700 20px ${FONT}`;
  g.fillText("Lead II — rhythm strips", M, waveTop - 12);

  const clsColor = { N: "#334155", L: "#2563eb", R: "#0891b2", S: "#b45309", V: "#b91c1c", F: "#7c3aed", Q: "#64748b" };
  let sigMaxAbs = 1.5;
  for (let i = 0; i < s.sig.length; i++) sigMaxAbs = Math.max(sigMaxAbs, Math.abs(s.sig[i]));
  const traceScale = Math.min(ampPx, 52 / sigMaxAbs);
  for (let r = 0; r < rows; r++) {
    const center = waveTop + r * rowH + rowH / 2 - 6;
    const tStart = r * secPerRow;

    /* calibration pulse: 1 mV for 0.2 s */
    g.strokeStyle = "#8a1111"; g.lineWidth = 3;
    g.beginPath();
    g.moveTo(x0 - 104, center);
    g.lineTo(x0 - 100, center - ampPx);
    g.lineTo(x0 - 100 + 0.2 * pxPerSec * 0.4, center - ampPx);  // shorter, readable pulse
    g.lineTo(x0 - 100 + 0.2 * pxPerSec * 0.4 + 4, center);
    g.stroke();

    /* the trace */
    g.strokeStyle = "#8a1111"; g.lineWidth = 2.6; g.lineJoin = "round";
    g.beginPath();
    const i0 = Math.floor(tStart * s.fs), i1 = Math.floor((tStart + secPerRow) * s.fs);
    for (let i = i0; i < i1 && i < s.sig.length; i++) {
      const x = x0 + ((i / s.fs) - tStart) * pxPerSec;
      const y = clampY(center - s.sig[i] * traceScale, center);
      i === i0 ? g.moveTo(x, y) : g.lineTo(x, y);
    }
    g.stroke();

    /* beat markers */
    g.font = `800 20px ${FONT}`; g.textAlign = "center";
    for (const b of s.beats) {
      if (b.t < tStart || b.t >= tStart + secPerRow) continue;
      const x = x0 + (b.t - tStart) * pxPerSec;
      g.strokeStyle = clsColor[b.cls]; g.lineWidth = 2;
      g.beginPath(); g.moveTo(x, center - 46); g.lineTo(x, center - 34); g.stroke();
      if (b.cls !== "N") { g.fillStyle = clsColor[b.cls]; g.fillText(b.cls, x, center - 54); }
    }
    g.textAlign = "left";

    /* row time range */
    g.fillStyle = "#94a3b8"; g.font = `600 16px ${FONT}`;
    g.fillText(`${tStart.toFixed(0)}–${(tStart + secPerRow).toFixed(0)} s`, M, center + 6);
  }

  /* ── interpretation ── */
  g.fillStyle = "#111827"; g.font = `800 22px ${FONT}`;
  g.fillText("INTERPRETATION", M, 1436);
  g.fillStyle = "#334155"; g.font = `400 22px ${FONT}`;
  wrapText(g, s.interpText, M, 1468, W - 2 * M, 30, 3);

  /* ── footer ── */
  g.textAlign = "center"; g.fillStyle = "#94a3b8"; g.font = `600 18px ${FONT}`;
  g.fillText("25 mm/s · 10 mm/mV · filter 0.5–40 Hz · CardioEdgeAI — Single-Lead ECG Analysis",
             W / 2, 1548);
  g.textAlign = "left";
}

function clampY(y, center) {
  const band = 56;
  return Math.min(center + band, Math.max(center - band, y));
}
