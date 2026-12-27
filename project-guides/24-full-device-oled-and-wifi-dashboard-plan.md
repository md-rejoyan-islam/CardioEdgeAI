# Complete Device Firmware, OLED Display, and Wi-Fi Web Dashboard Guide

*Software architecture for upgrading from basic serial inference ([`CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)) to a complete standalone portable device—incorporating `LO+/LO- SQI Gate`, `Rate & HRV Engine`, `I2C OLED` 2-screen interface, `Buzzer` alerts, `Battery %`, and an `ESP32-S3 SoftAP (192.168.4.1)` live web dashboard with report download.*

---

## 1. Current Firmware vs. Finished Device Modules

Core real-time serial inference and the modular wearable firmware stack (`config_pins.h`, `battery_lut.h`, `clinical_engine.h`, `oled_ui.h`, `wifi_dashboard.h`, `platformio.ini`) are implemented and host-verified in [`deploy/esp32/CardioEdgeAI/`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) (unit-tested via [`tests/test_firmware_modules.py`](../tests/test_firmware_modules.py)); physical PCB flashing and volunteer hardware testing will be completed in the upcoming hardware phase.

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Firmware Module</th>
      <th style="text-align: left;">Implemented File</th>
      <th style="text-align: left;">Status &amp; Behavior</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>ECG Signal &amp; Filter</strong></td>
      <td style="text-align: left;"><code>CardioEdgeAI.ino</code></td>
      <td style="text-align: left;">Implemented (<code>360 Hz</code> ADC <code>GPIO 4</code>, <code>0.5–40 Hz + 50 Hz</code> Notch, <code>10 s</code> Z-score, clipping/flatline guard)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>AI Beat &amp; Rhythm Dual Inference</strong></td>
      <td style="text-align: left;"><code>CardioEdgeAI.ino</code> + <code>clinical_engine.h</code> + <code>export_model_header.py</code></td>
      <td style="text-align: left;">Implemented for <code>beat</code> (<code>3</code>-class) / <code>beat7</code> (<code>7</code>-class) + optional 4-class <code>rhythm</code> (<code>CARDIOEDGE_ENABLE_RHYTHM_MODEL=1</code>, PSRAM arena, 1- or 5-beat context) + <code>VT, Couplet, Bigeminy, Pause, SVT</code> rules (awaits trained <code>rhythm_model.h</code> from Colab)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>SQI Gate</code> &amp; <code>LO+/LO-</code></strong></td>
      <td style="text-align: left;"><code>config_pins.h</code> + <code>CardioEdgeAI.ino</code></td>
      <td style="text-align: left;">Implemented (<code>GPIO 6/7</code> <code>LO+/LO-</code> via <code>CARDIOEDGE_USE_LEADOFF_PINS</code>, flat-line &amp; clipping rejection)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Rate Engine</strong></td>
      <td style="text-align: left;"><code>clinical_engine.h</code></td>
      <td style="text-align: left;">Implemented (16-beat RR ring, mean/min/max <code>BPM</code>, Bradycardia <code>&lt;60</code> &amp; Tachycardia <code>&gt;100</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>I2C OLED Display &amp; Buzzer</strong></td>
      <td style="text-align: left;"><code>oled_ui.h</code> + <code>CardioEdgeAI.ino</code></td>
      <td style="text-align: left;">Implemented behind <code>CARDIOEDGE_ENABLE_OLED=1</code> (2-screen UI, inverted alert flash, non-blocking <code>GPIO 15</code> Buzzer, debounced <code>GPIO 16/17</code> buttons)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Battery % Monitoring</strong></td>
      <td style="text-align: left;"><code>battery_lut.h</code></td>
      <td style="text-align: left;">Implemented (11-point LiPo LUT <code>3.20–4.20V</code> with piecewise linear interpolation &amp; EMA smoothing on <code>GPIO 5</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Wi-Fi Web Dashboard &amp; Reports</strong></td>
      <td style="text-align: left;"><code>wifi_dashboard.h</code></td>
      <td style="text-align: left;">Implemented behind <code>CARDIOEDGE_ENABLE_WIFI=1</code> (<code>SoftAP 192.168.4.1</code>, live Canvas waveform, Web Audio alert toggle, <code>/api/telemetry</code>, <code>/api/report.csv</code>, <code>/api/report.json</code>, <code>/api/reset</code>)</td>
    </tr>
  </tbody>
</table>

---

## 2. Internal Execution Flow of Complete Firmware (Execution Loop)

On the dual-core architecture of the `ESP32-S3`, real-time tasks are partitioned on a **timer/dual-core** basis so that signal sampling is never disrupted by Wi-Fi or OLED rendering:

```text
[ Core 1: Hard Real-Time (360 Hz) ]
  1. GPIO 4 ADC Read + 0.5-40 Hz HP/LP + 50 Hz Notch
  2. GPIO 6/7 (LO+/LO-) + Flat-line / Saturation -> SQI Flag
  3. Rolling 10s Z-Score & R-Peak Detector -> RR Intervals -> BPM / Brady / Tachy
  4. Clean Beat Window (360) + 4 RR Features -> INT8 TFLM Inference (beat/beat7 + rhythm + Pattern Rules)
  5. GPIO 5 Battery ADC (averaged every 2–5 seconds)

[ Core 0: UI & Connectivity (20–30 Hz Refresh) ]
  1. Push Button (GPIO 16/17) Read: Screen 1 / Screen 2 & Session Reset
  2. I2C OLED (GPIO 8/9, 0x3C) Update + Active Buzzer (GPIO 15) Trigger
  3. Wi-Fi SoftAP (192.168.4.1) WebSocket broadcast of live ECG packets & session summary
```

---

## 3. On-Device OLED Display (`128×64 px`) Interface Design

Using Push Button (`GPIO 16`), two display modes and emergency alerts are shown on the `128×64` monochrome OLED screen:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Display Mode</th>
      <th style="text-align: left;">Pixel Layout &amp; Displayed Information</th>
      <th style="text-align: left;">Operational Role</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>Screen 1: Live ECG &amp; Alerts</strong><br><em>(Default Running Mode)</em></td>
      <td style="text-align: left;">• <strong>Top 14 px (Status Bar):</strong> Live heart rate on left (<code>HR: 74</code>), current status in middle (<code>NORM</code> / <code>PAC!</code> / <code>PVC!</code> / <code>BRADY</code> / <code>TACHY</code>), battery % (<code>87%</code>) &amp; Wi-Fi icon on right.<br>• <strong>Middle 38 px:</strong> <code>360 Hz</code> filtered live scrolling ECG waveform.<br>• <strong>Bottom 12 px:</strong> Last beat result &amp; counters (<code>Last: PVC 94% | N:42 S:1 V:2</code>).</td>
      <td style="text-align: left;">Observe real-time waveform, BPM, battery %, and classification directly on the device without a phone or browser</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Screen 2: Session Summary</strong><br><em>(On Button Press)</em></td>
      <td style="text-align: left;">• Recording duration &amp; total beats: <code>Time: 02:15 | Beats: 162</code><br>• Per-class counts: <code>Normal (N): 155</code> · <code>PAC (S): 3</code> · <code>PVC (V): 4</code><br>• Rhythm &amp; power summary: <code>Bat: 87% (4.05V) | IP: 192.168.4.1</code></td>
      <td style="text-align: left;">View full session summary and Wi-Fi connection address on the compact screen</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Emergency Alert Flash</strong><br><em>(Inverted Box + Buzzer)</em></td>
      <td style="text-align: left;">• If <code>LO+/LO-</code> goes HIGH, pause graph and show in large text: <code>! LEAD OFF — CHECK PADS !</code><br>• If <code>PVC</code>, <code>AFib</code>, or <code>Tachycardia</code> is detected, show black text on white background for 2 seconds: <code>! ALERT: PVC DETECTED !</code> + <code>GPIO 15</code> Active Buzzer beep.</td>
      <td style="text-align: left;">Provide immediate visual and audible warning upon abnormal or high-risk beats</td>
    </tr>
  </tbody>
</table>

---

## 4. Wi-Fi SoftAP (`192.168.4.1`) Live Web Dashboard and Report Download

### 4.1 Connection Method (Without Internet)
1. On boot, the `ESP32-S3` creates its own Wi-Fi Access Point (e.g., SSID: `CardioEdge-Monitor`, default IP: **`192.168.4.1`**).
2. A mobile phone or local computer should be connected to that Wi-Fi network, after which opening `http://192.168.4.1` in a browser provides direct access to the live dashboard.

### 4.2 Core Web Dashboard Features
- **Live Waveform and Telemetry:** Smooth scrolling ECG graph via WebSocket (`50–60 Hz` display-downsampled buffer), live BPM, detected arrhythmia category, and battery % (`0–100%`).
- **Audio Alert Toggle:** Coordinated alerts using the browser's Web Audio API and the on-board Buzzer.
- **Report Download:** At the end of a session, a **CSV / JSON or printable PDF report download** button containing patient name/ID, session duration, mean/min/max BPM, per-category beat counts, and sample waveforms. *(Saved `.csv` / `.txt` logs can also be uploaded to [`website/index.html`](../website/index.html) on a PC for post-hoc analysis.)*

---

## 5. Required Arduino / PlatformIO Libraries for Complete Firmware

When OLED and Wi-Fi dashboard support are integrated into [`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) in upcoming phases, the following libraries should be added to `platformio.ini` (`lib_deps`) or installed via the Arduino Library Manager:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Library</th>
      <th style="text-align: left;">Purpose</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>TensorFlowLite_ESP32</code></td>
      <td style="text-align: left;"><code>INT8</code> beat (<code>beat</code>/<code>beat7</code>) and rhythm (<code>--task rhythm</code>) model inference</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Adafruit SSD1306</code> + <code>Adafruit GFX Library</code> <em>(or <code>U8g2</code>)</em></td>
      <td style="text-align: left;">Waveform and text rendering on the <code>128×64</code> I2C OLED</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>WiFi.h</code> (ESP32 built-in) + <code>ESPAsyncWebServer</code> / <code>WebSocketsServer</code></td>
      <td style="text-align: left;"><code>192.168.4.1</code> SoftAP web page hosting and low-latency live WebSocket streaming</td>
    </tr>
  </tbody>
</table>

*(Memory & Partition Consideration: On the `ESP32-S3 N16R8`, selecting `Huge APP (3MB No OTA/1MB SPIFFS)` accommodates lightweight INT8 Neural models (`6`: `23.5 KB`, `7`: `22.4 KB`, `10kd`) alongside `Wi-Fi + WebServer + OLED + TFLM`; however, if the Classical `2-MCU` C-port (`3.05–3.36 MB`) is deployed, careful attention must be paid to Flash capacity because it exceeds the `3 MB Huge APP` slot and requires a custom `16 MB` Flash partition table. Similarly, if dual-model execution (`beat/beat7` + `rhythm`) is enabled, careful attention must be paid to internal SRAM limits: either a single `~48 KB` `tensor_arena` should be shared across sequential invokes, or the second interpreter's arena and ring buffers should be allocated in the `N16R8`'s `8 MB Octal PSRAM` via `ps_malloc` so that internal `512 KB SRAM` remains available for `Wi-Fi + WebServer`.)*
