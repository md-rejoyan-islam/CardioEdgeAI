#pragma once
/*
 * CardioEdgeAI — ESP32-S3 SoftAP (192.168.4.1) live web dashboard & report export.
 * Enabled with -DCARDIOEDGE_ENABLE_WIFI=1 (uses built-in WiFi.h & WebServer.h —
 * zero external WebSocket library dependency).
 *
 * Endpoints:
 *   GET  /                 -> Live ECG HTML/Canvas dashboard (Web Audio alert toggle)
 *   GET  /api/telemetry    -> JSON snapshot (BPM, status, counts, battery %, 128-pt wave)
 *   GET  /api/report.csv   -> Downloadable session CSV summary
 *   GET  /api/report.json  -> Downloadable session JSON report
 *   POST /api/reset        -> Reset session counters
 */
#include "config_pins.h"
#include "clinical_engine.h"

namespace cardio {

class WifiDashboard {
 public:
  bool begin(ClinicalEngine* engine);
  void poll(int batPct, float batV);
  bool active() const { return active_; }

 private:
  ClinicalEngine* engine_ = nullptr;
  bool active_ = false;
  int batPct_ = 0;
  float batV_ = 0.0f;
};

}  // namespace cardio

#if CARDIOEDGE_ENABLE_WIFI
#include <WiFi.h>
#include <WebServer.h>

namespace cardio {

static WebServer g_server(80);
static ClinicalEngine* g_ws_engine = nullptr;
static int g_ws_batPct = 0;
static float g_ws_batV = 0.0f;

static const char kDashboardHtml[] PROGMEM = R"rawliteral(
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CardioEdgeAI — Clinical ECG Monitor</title>
<style>
  :root{--bg:#f5f7fa;--surface:#fff;--surface2:#f8fafc;--border:#d9e2ec;--text:#102a43;--muted:#627d98;--navy:#1e3a8a;--teal:#047857;--teal-soft:#ecfdf5;--amber:#b45309;--amber-soft:#fffbeb;--red:#b91c1c;--red-soft:#fef2f2}
  *{box-sizing:border-box}
  body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);margin:0;padding:14px;min-height:100vh}
  .wrap{max-width:1120px;margin:0 auto}
  .topbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:11px 16px;margin-bottom:10px}
  .brand{display:flex;align-items:center;gap:10px}
  .logo{width:36px;height:36px;border-radius:6px;background:#102a43;display:grid;place-items:center}
  .brand h1{margin:0;font-size:1rem;font-weight:700;color:#102a43}.brand small{color:var(--muted);font-size:.73rem;display:block}
  .strip{display:flex;flex-wrap:wrap;align-items:center;gap:7px;font-size:.8rem;font-weight:600}
  .pill{display:inline-flex;align-items:center;gap:6px;background:var(--surface2);border:1px solid var(--border);padding:4px 9px;border-radius:4px}
  .pill.live{background:var(--teal-soft);border-color:#a7f3d0;color:var(--teal)}
  .dot{width:7px;height:7px;border-radius:50%;background:var(--teal);animation:p 1.4s infinite}@keyframes p{0%,100%{opacity:1}50%{opacity:.35}}
  .bat-shell{display:inline-flex;align-items:center;gap:2px;height:14px;padding:2px;border:1.5px solid #334e68;border-radius:2px;position:relative;background:#fff}
  .bat-shell::after{content:'';position:absolute;right:-4px;top:3px;width:2px;height:5px;background:#334e68;border-radius:0 1px 1px 0}
  .blk{width:4px;height:100%;border-radius:1px;background:#d9e2ec}.blk.on{background:var(--teal)}.blk.low{background:var(--amber)}.blk.crit{background:var(--red)}
  .alert{display:none;background:var(--red-soft);border:1px solid #fecaca;border-left:3px solid var(--red);color:var(--red);padding:9px 13px;border-radius:6px;margin-bottom:10px;font-weight:600;font-size:.86rem}
  .ecg-panel{background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:12px 14px;margin-bottom:10px}
  .ecg-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;margin-bottom:8px;font-size:.79rem;color:var(--muted)}
  .ecg-head strong{color:var(--text)}
  .sqi{background:var(--teal-soft);color:var(--teal);border:1px solid #a7f3d0;padding:2px 8px;border-radius:4px;font-weight:600;font-size:.73rem}
  canvas{width:100%;height:210px;background:#fffafa;border:1px solid #f5c2c7;border-radius:4px;display:block}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:9px;margin-bottom:10px}
  .card{background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:12px 14px}
  .lbl{font-size:.7rem;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;font-weight:700}
  .val{font-size:1.5rem;font-weight:800;margin-top:4px;line-height:1.1;color:var(--text)}
  .sub{font-size:.75rem;color:var(--muted);margin-top:5px}
  .bar{height:5px;background:#e2e8f0;border-radius:2px;overflow:hidden;margin-top:7px}.bar>div{height:100%;background:var(--navy);border-radius:2px}
  .dist{background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:12px 14px;margin-bottom:10px}
  .dist-row{display:flex;flex-wrap:wrap;gap:7px;margin-top:8px}
  .chip{flex:1;min-width:68px;background:var(--surface2);border:1px solid var(--border);border-radius:4px;padding:7px 8px;text-align:center}
  .chip b{display:block;font-size:1.1rem;font-weight:800}.chip span{font-size:.7rem;color:var(--muted)}
  .toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:10px 14px}
  .btns{display:flex;flex-wrap:wrap;gap:7px}
  button,a.btn{background:var(--navy);color:#fff;border:1px solid var(--navy);border-radius:4px;padding:7px 12px;cursor:pointer;font-size:.8rem;font-weight:600;text-decoration:none;display:inline-block}
  button.sec,a.sec{background:#fff;border:1px solid var(--border);color:var(--text)}
  .foot{font-size:.72rem;color:var(--muted)}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="brand">
      <div class="logo"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l2.2-5 3.4 10 2.6-6.5 1.8 1.5H21"/></svg></div>
      <div><h1>CardioEdgeAI Clinical Monitor</h1><small>ESP32-S3 Wearable &bull; MLII &bull; 192.168.4.1</small></div>
    </div>
    <div class="strip">
      <span class="pill live"><span class="dot"></span>LIVE</span>
      <span class="pill">&#9201; <span id="session">00:00</span></span>
      <span class="pill"><span class="bat-shell" id="bblk"><span class="blk"></span><span class="blk"></span><span class="blk"></span><span class="blk"></span><span class="blk"></span></span><span id="batTop">--%</span></span>
    </div>
  </div>
  <div id="alertBox" class="alert"></div>
  <div class="ecg-panel">
    <div class="ecg-head"><span><strong>LEAD MLII</strong> &bull; 360 Hz &bull; 0.5&ndash;40 Hz + 50 Hz Notch</span><span class="sqi" id="sqiTxt">SQI: GOOD</span></div>
    <canvas id="ecg" width="960" height="210"></canvas>
  </div>
  <div class="grid">
    <div class="card"><div class="lbl">Heart Rate</div><div class="val" id="bpm" style="color:var(--teal)">--</div><div class="sub" id="bpmRng">Min -- &bull; Max --</div></div>
    <div class="card"><div class="lbl">Clinical Status</div><div class="val" id="status">INIT</div><div class="sub" id="last">Last Beat: -</div></div>
    <div class="card"><div class="lbl">Rhythm AI</div><div class="val" id="rhy">SR</div><div class="bar"><div id="rhyBar" style="width:0%"></div></div><div class="sub" id="rhyConf">Confidence: --%</div></div>
    <div class="card"><div class="lbl">Battery &amp; Power</div><div class="val" id="batPct">--%</div><div class="bar"><div id="batBar" style="width:0%"></div></div><div class="sub" id="batV">-- V &bull; LiPo</div></div>
    <div class="card"><div class="lbl">Pattern Events</div><div class="val" id="pat">0 / 0 / 0</div><div class="sub">VT &bull; Bigeminy &bull; Pause</div></div>
  </div>
  <div class="dist">
    <div class="lbl">Beat Classification Summary (Session)</div>
    <div class="dist-row">
      <div class="chip"><b id="cN">0</b><span>Normal (N)</span></div>
      <div class="chip"><b id="cL">0</b><span>LBBB (L)</span></div>
      <div class="chip"><b id="cR">0</b><span>RBBB (R)</span></div>
      <div class="chip"><b id="cS" style="color:var(--amber)">0</b><span>PAC (S)</span></div>
      <div class="chip"><b id="cV" style="color:var(--red)">0</b><span>PVC (V)</span></div>
      <div class="chip"><b id="cF">0</b><span>Fusion (F)</span></div>
      <div class="chip"><b id="cQ">0</b><span>Paced (Q)</span></div>
    </div>
  </div>
  <div class="toolbar">
    <div class="btns">
      <button id="audioBtn">Enable Audio Alert</button>
      <a class="btn sec" href="/api/report.csv">Export CSV</a>
      <a class="btn sec" href="/api/report.json">Export JSON</a>
      <button class="sec" onclick="fetch('/api/reset',{method:'POST'})">Reset</button>
    </div>
    <div class="foot">CardioEdgeAI Research Prototype &bull; Not for diagnostic use</div>
  </div>
</div>
<script>
let audioOn=false,lastAlert='',ctx=null;
document.getElementById('audioBtn').onclick=()=>{audioOn=!audioOn;document.getElementById('audioBtn').textContent=audioOn?'Disable Audio Alert':'Enable Audio Alert';if(audioOn&&!ctx)ctx=new (window.AudioContext||window.webkitAudioContext)();};
function beep(){if(!audioOn||!ctx)return;const o=ctx.createOscillator(),g=ctx.createGain();o.connect(g);g.connect(ctx.destination);o.frequency.value=880;g.gain.value=.08;o.start();o.stop(ctx.currentTime+.14);}
function setBat(pct,v){const f=Math.max(1,Math.min(5,Math.round(pct/20)));document.querySelectorAll('#bblk .blk').forEach((b,i)=>{b.className='blk';if(i<f)b.classList.add(pct<=15?'crit':pct<=35?'low':'on');});document.getElementById('batTop').textContent=pct+'%';document.getElementById('batPct').textContent=pct+'%';document.getElementById('batBar').style.width=pct+'%';document.getElementById('batV').textContent=v.toFixed(2)+' V \u2022 LiPo';}
function draw(w,lo){const c=document.getElementById('ecg'),x=c.getContext('2d');x.fillStyle='#fffafa';x.fillRect(0,0,c.width,c.height);x.strokeStyle='rgba(244,63,94,.12)';x.lineWidth=1;for(let gx=0;gx<c.width;gx+=12){x.beginPath();x.moveTo(gx,0);x.lineTo(gx,c.height);x.stroke();}for(let gy=0;gy<c.height;gy+=12){x.beginPath();x.moveTo(0,gy);x.lineTo(c.width,gy);x.stroke();}x.strokeStyle='rgba(225,29,72,.24)';for(let gx=0;gx<c.width;gx+=60){x.beginPath();x.moveTo(gx,0);x.lineTo(gx,c.height);x.stroke();}for(let gy=0;gy<c.height;gy+=60){x.beginPath();x.moveTo(0,gy);x.lineTo(c.width,gy);x.stroke();}if(!w||w.length<2)return;let mn=Math.min(...w),mx=Math.max(...w),sp=(mx-mn)||1;x.strokeStyle=lo?'#b45309':'#0f766e';x.lineWidth=2.2;x.beginPath();w.forEach((v,i)=>{const px=i/(w.length-1)*c.width,py=c.height-18-((v-mn)/sp)*(c.height-36);i?x.lineTo(px,py):x.moveTo(px,py);});x.stroke();}
async function poll(){try{const d=await (await fetch('/api/telemetry')).json();const mm=String(Math.floor(d.session_s/60)).padStart(2,'0'),ss=String(d.session_s%60).padStart(2,'0');document.getElementById('session').textContent=mm+':'+ss;document.getElementById('bpm').textContent=d.bpm_mean.toFixed(0)+' BPM';document.getElementById('bpmRng').textContent='Min '+d.bpm_min.toFixed(0)+' \u2022 Max '+d.bpm_max.toFixed(0);document.getElementById('status').textContent=d.status;document.getElementById('last').textContent='Last Beat: '+d.last_label+' ('+Math.round(d.last_conf*100)+'%)';document.getElementById('rhy').textContent=d.rhythm_label;const rc=Math.round(d.rhythm_conf*100);document.getElementById('rhyBar').style.width=rc+'%';document.getElementById('rhyConf').textContent='Confidence: '+rc+'%';setBat(d.bat_pct,d.bat_v);document.getElementById('cN').textContent=d.counts.N;document.getElementById('cL').textContent=d.counts.L;document.getElementById('cR').textContent=d.counts.R;document.getElementById('cS').textContent=d.counts.S;document.getElementById('cV').textContent=d.counts.V;document.getElementById('cF').textContent=d.counts.F;document.getElementById('cQ').textContent=d.counts.Q;document.getElementById('pat').textContent=d.patterns.vt+' / '+d.patterns.bigeminy+' / '+d.patterns.pause;const ab=document.getElementById('alertBox'),sq=document.getElementById('sqiTxt');if(d.lead_off||d.alert){ab.style.display='block';ab.textContent=d.lead_off?'LEAD OFF \u2014 Check electrode pads':d.alert;sq.textContent=d.lead_off?'SQI: POOR':'SQI: ALERT';if(d.alert&&d.alert!==lastAlert)beep();lastAlert=d.alert;}else{ab.style.display='none';sq.textContent='SQI: GOOD';lastAlert='';}draw(d.wave,d.lead_off);}catch(e){}}
setInterval(poll,250);poll();
</script>
</body></html>
)rawliteral";

static String buildTelemetryJson(bool includeWave) {
  const ClinicalSnapshot& s = g_ws_engine->snapshot();
  String out = "{";
  out += "\"session_s\":" + String(s.sessionMs / 1000UL) + ",";
  out += "\"total_beats\":" + String(s.totalBeats) + ",";
  out += "\"bpm_mean\":" + String(s.bpmMean, 1) + ",";
  out += "\"bpm_min\":" + String(s.bpmMin, 1) + ",";
  out += "\"bpm_max\":" + String(s.bpmMax, 1) + ",";
  out += "\"rate_state\":\"" + String(rateStateName(s.rateState)) + "\",";
  out += "\"rhythm_label\":\"" + String(s.rhythmLabel) + "\",";
  out += "\"rhythm_conf\":" + String(s.rhythmConf, 3) + ",";
  out += "\"rhythm_counts\":{\"SR\":" + String(s.rhythmCounts[0]) +
         ",\"AFIB\":" + String(s.rhythmCounts[1]) +
         ",\"AFL\":" + String(s.rhythmCounts[2]) +
         ",\"OTHER\":" + String(s.rhythmCounts[3]) + "},";
  out += "\"status\":\"" + String(s.statusTag) + "\",";
  out += "\"last_label\":\"" + String(s.lastLabel) + "\",";
  out += "\"last_conf\":" + String(s.lastConf, 3) + ",";
  out += "\"lead_off\":" + String(s.leadOff ? "true" : "false") + ",";
  out += "\"alert\":\"" + String(s.alertText) + "\",";
  out += "\"bat_pct\":" + String(g_ws_batPct) + ",";
  out += "\"bat_v\":" + String(g_ws_batV, 2) + ",";
  out += "\"counts\":{\"N\":" + String(s.countN) + ",\"L\":" + String(s.countL) +
         ",\"R\":" + String(s.countR) + ",\"S\":" + String(s.countS) +
         ",\"V\":" + String(s.countV) + ",\"F\":" + String(s.countF) +
         ",\"Q\":" + String(s.countQ) + "},";
  out += "\"patterns\":{\"vt\":" + String(s.countVt) + ",\"bigeminy\":" +
         String(s.countBigeminy) + ",\"pause\":" + String(s.countPause) +
         ",\"svt_run\":" + String(s.countSvtRun) + "}";
  if (includeWave) {
    float wave[kWaveRingLen];
    const int n = g_ws_engine->copyWave(wave, kWaveRingLen);
    out += ",\"wave\":[";
    for (int i = 0; i < n; i++) {
      if (i > 0) out += ",";
      out += String(wave[i], 3);
    }
    out += "]";
  }
  out += "}";
  return out;
}

inline bool WifiDashboard::begin(ClinicalEngine* engine) {
  engine_ = engine;
  g_ws_engine = engine;
  WiFi.mode(WIFI_AP);
  if (kSoftApPass[0] != '\0') active_ = WiFi.softAP(kSoftApSsid, kSoftApPass);
  else active_ = WiFi.softAP(kSoftApSsid);
  if (!active_) return false;

  g_server.on("/", HTTP_GET, []() { g_server.send_P(200, "text/html", kDashboardHtml); });
  g_server.on("/api/telemetry", HTTP_GET, []() {
    g_server.send(200, "application/json", buildTelemetryJson(true));
  });
  g_server.on("/api/report.json", HTTP_GET, []() {
    g_server.sendHeader("Content-Disposition", "attachment; filename=\"cardioedge_report.json\"");
    g_server.send(200, "application/json", buildTelemetryJson(true));
  });
  g_server.on("/api/report.csv", HTTP_GET, []() {
    const ClinicalSnapshot& s = g_ws_engine->snapshot();
    String csv = "session_s,total_beats,bpm_mean,bpm_min,bpm_max,rate_state,rhythm_label,N,L,R,S,V,F,Q,vt,bigeminy,pause,svt_run,bat_pct,bat_v\n";
    csv += String(s.sessionMs / 1000UL) + "," + String(s.totalBeats) + "," +
           String(s.bpmMean, 1) + "," + String(s.bpmMin, 1) + "," + String(s.bpmMax, 1) + "," +
           String(rateStateName(s.rateState)) + "," + String(s.rhythmLabel) + "," +
           String(s.countN) + "," + String(s.countL) + "," + String(s.countR) + "," +
           String(s.countS) + "," + String(s.countV) + "," + String(s.countF) + "," +
           String(s.countQ) + "," + String(s.countVt) + "," + String(s.countBigeminy) + "," +
           String(s.countPause) + "," + String(s.countSvtRun) + "," +
           String(g_ws_batPct) + "," + String(g_ws_batV, 2) + "\n";
    g_server.sendHeader("Content-Disposition", "attachment; filename=\"cardioedge_report.csv\"");
    g_server.send(200, "text/csv", csv);
  });
  g_server.on("/api/reset", HTTP_POST, []() {
    if (g_ws_engine) g_ws_engine->reset(millis());
    g_server.send(200, "application/json", "{\"ok\":true}");
  });
  g_server.begin();
  return true;
}

inline void WifiDashboard::poll(int batPct, float batV) {
  batPct_ = batPct;
  batV_ = batV;
  g_ws_batPct = batPct;
  g_ws_batV = batV;
  if (active_) g_server.handleClient();
}

}  // namespace cardio

#else
namespace cardio {
inline bool WifiDashboard::begin(ClinicalEngine* engine) { engine_ = engine; active_ = false; return false; }
inline void WifiDashboard::poll(int, float) {}
}  // namespace cardio
#endif
