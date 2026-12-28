# CardioEdgeAI — Complete Project Workflow (End-to-End Flowchart & Steps)

*Step-by-step end-to-end pipeline of the entire project: from hardware and sensor selection through 9-dataset processing (`beat`, `beat7`, `rhythm`), multi-task training of 13 models, MCU optimization (`TFLM Arena <= 48 KB`), live ECG file upload and 3-layer arrhythmia testing on the web dashboard, full ESP32-S3 firmware (`Beat + Rhythm + SQI + Rate + Pattern Rules + OLED/Wi-Fi`), and final hardware/lab validation.*

---

## 1. End-to-End Project Flowchart

```mermaid
flowchart TD
    S1["1. Select Single-Lead ECG Sensor (AD8232 or MAX30003)"] --> S2["2. MCU, Display & Power Circuit (ESP32-S3 + Battery, Fixed 5V/3.3V, OLED)"]
    S2 --> S3["3. Acquire 9 Raw ECG Datasets (MITDB, PTB-XL, AFDB, Chapman, SVDB, INCART, CPSC2018, CinC2017, NSTDB)"]
    S3 --> S4["4. Common Format & Multi-Task Data (360 Hz, 0.5-40 Hz -> master_common.npz [beat/beat7], master_rhythm.npz [rhythm], NSTDB)"]
    S4 --> S5["5. Model Training (13 Models: 7 Neural + 6 Classical/Benchmark · Plain/Aug -> Laptop / Colab 1-by-1 Save)"]
    S5 --> S6["6. Pre-Optimization Performance & Benchmark Check (Tests A-D Macro-F1, Per-Class F1, Before vs After)"]
    S6 --> S7["7. MCU Optimization & Arena Check (Full-INT8 .tflite, C-Port, _model.h, TFLM Arena <= 48 KB)"]
    S7 --> S8["8. Web Dashboard & Live ECG Upload Test (3-Tab Model Lab + 3-Layer Beat/Rhythm/Pattern Rules + Report)"]
    S8 --> S9["9. Flash Full ESP32-S3 Firmware (Beat + Rhythm _model.h, SQI Gate, Rate Engine, Pattern Rules, OLED & Wi-Fi)"]
    S9 --> S10["10. Live Device Monitoring & Report (OLED + Wi-Fi Webpage, Category Alert, Battery % & Report Download)"]
    S10 --> S11["11. Final Hardware & Lab Validation (On-Board Latency ms, RAM/Flash KB, Power mW & Bionet CardioTouch 3000)"]
```

---

## 2. Step-by-Step Pipeline

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Step</th>
      <th style="text-align: left;">Phase</th>
      <th style="text-align: left;">Key Activities</th>
      <th style="text-align: left;">Input → Output</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>1</strong></td>
      <td style="text-align: left;"><strong>Single-Lead ECG Sensor & Lead Selection</strong></td>
      <td style="text-align: left;">Selection of the <strong><code>AD8232</code></strong> (<code>Analog 0.5–40 Hz</code>, 3-electrode) or <strong><code>MAX30003</code></strong> (<code>18-bit SPI</code>, <code>0.05/0.5 Hz</code>) front-end sensor and Modified Lead II electrode placement according to target diagnostic categories.</td>
      <td style="text-align: left;">Biomedical signal & lead selection</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>2</strong></td>
      <td style="text-align: left;"><strong>MCU, Power & Full Circuit Setup</strong></td>
      <td style="text-align: left;">Hardware integration of the <code>ESP32-S3</code> / equivalent MCU, <code>I2C OLED</code>, <code>Active Buzzer</code>, <code>Push Button</code>, battery % voltage divider, and regulated power chain (<code>LiPo/18650 → TP4056 → SPDT → MT3608 Fixed 5.00V → VIN</code>).</td>
      <td style="text-align: left;">Complete portable hardware platform</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>3</strong></td>
      <td style="text-align: left;"><strong>Acquisition of 9 Raw Datasets</strong></td>
      <td style="text-align: left;">Collection of nine open-source databases (<code>data/raw/</code>): <strong>1.</strong> <code>mitdb</code>, <strong>2.</strong> <code>ptbxl</code>, <strong>3.</strong> <code>afdb</code>, <strong>4.</strong> <code>chapman</code>, <strong>5.</strong> <code>svdb</code>, <strong>6.</strong> <code>incartdb</code>, <strong>7.</strong> <code>challenge2017</code>, <strong>8.</strong> <code>nstdb</code>, <strong>9.</strong> <code>cpsc2018</code>.</td>
      <td style="text-align: left;">Raw <code>.dat/.mat/.hea/.atr/.csv</code> & metadata</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>4</strong></td>
      <td style="text-align: left;"><strong>Common Format & Multi-Task Data Construction</strong></td>
      <td style="text-align: left;">Standardization of all signals to <strong><code>360 Hz</code></strong>, <strong><code>0.5–40 Hz</code> bandpass</strong>, Z-score normalization, and <strong><code>360</code>-sample beat windows + RR features</strong>; construction of 3 tasks (<code>beat</code> 3-class, <code>beat7</code> 7-class, <code>rhythm</code> 4-class balanced excluding discordant duplicates) verified through validation and audit checks.</td>
      <td style="text-align: left;"><code>data/processed/master_common.npz</code>, <code>nstdb_*.npz</code> &amp; <code>data/.cache/colab/master_train.npz</code>, <code>master_rhythm.npz</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>5</strong></td>
      <td style="text-align: left;"><strong>Multi-Task Model Training (13 Models)</strong></td>
      <td style="text-align: left;">Training of 7 Neural (<code>5, 6, 7, 8, 9, 10, 10kd</code>) and 6 Classical/Benchmark (<code>1, 2, 3x, 3l, 4l, 4r</code>) models on local hardware or Google Colab T4 GPU in Plain and <code>--augment all,shift</code> modes across <code>beat</code> / <code>beat7</code> / <code>rhythm</code> tasks (<code>val_macro_f1</code> stopping, <code>.weights.h5</code> export, <code>1-by-1</code> Drive sync, and <code>rhythm_lodo.py</code>).</td>
      <td style="text-align: left;"><code>models/trained_models/</code> (<code>beat</code> / <code>beat7*</code>) & <code>models/rhythm_models/</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>6</strong></td>
      <td style="text-align: left;"><strong>Pre-Optimization Performance Verification</strong></td>
      <td style="text-align: left;">Evaluation of Tests A–D Accuracy, Macro-F1, Per-class F1, and Noise/Polarity robustness across all models to identify optimal Edge and Benchmark candidates.</td>
      <td style="text-align: left;">Trained model benchmarks & candidate selection</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>7</strong></td>
      <td style="text-align: left;"><strong>MCU Optimization & Arena Verification</strong></td>
      <td style="text-align: left;">Conversion of Neural models to <strong>Full-INT8 TFLite</strong> and Arduino C-headers (<code>_model.h</code>) and Classical models to <strong><code>int8</code> C-Ports</strong>; verification of model size, compression ratio, Accuracy delta, and <strong>TFLM RAM Arena (<code><= 48 KB</code>)</strong>.</td>
      <td style="text-align: left;"><code>models/optimized_models/</code> (<code>int8.tflite</code>, <code>_model.h</code>, <code>optimization_summary.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>8</strong></td>
      <td style="text-align: left;"><strong>Web Dashboard & Live ECG Upload Testing</strong></td>
      <td style="text-align: left;">Inspection of 3-tab model comparisons in the browser dashboard (<code>website/</code>) prior to hardware flashing, alongside live ECG file uploads to evaluate <strong>3-layer arrhythmia detection</strong> (<code>Beat7</code> + <code>Rhythm</code> + <code>VT / Bigeminy / Pause / SVT Run</code> rules), <code>float32 vs INT8</code> outputs, and printable reports.</td>
      <td style="text-align: left;">Software-level clinical & model validation</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>9</strong></td>
      <td style="text-align: left;"><strong>Full ESP32-S3 Firmware Deployment</strong></td>
      <td style="text-align: left;">Flashing of the ESP32-S3 via <strong>PlatformIO</strong> (<code>esp32s3-serial</code> / <code>esp32s3-full</code> / <code>esp32s3-dual</code>) or Arduino IDE with selected <code>Beat</code> and <code>Rhythm</code> <code>_model.h</code> headers, <strong><code>LO+/LO- SQI Gate</code></strong>, <strong><code>Rate & HRV Engine</code></strong>, <strong>3-layer pattern rules</strong>, <code>OLED</code>, and <code>Wi-Fi</code> firmware modules.</td>
      <td style="text-align: left;">Operational full on-device <code>ESP32-S3</code> firmware</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>10</strong></td>
      <td style="text-align: left;"><strong>Live Device Monitoring & Reporting</strong></td>
      <td style="text-align: left;">Real-time display of the ECG waveform, BPM, arrhythmia category, and battery % on the device <strong>I2C OLED display</strong> and <strong>Wi-Fi webpage (<code>192.168.4.1</code>)</strong>, accompanied by Buzzer alerts and downloadable <strong>ECG reports</strong>.</td>
      <td style="text-align: left;">Real-time portable ECG monitoring & reporting</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>11</strong></td>
      <td style="text-align: left;"><strong>Final Hardware & Lab Validation</strong></td>
      <td style="text-align: left;">Measurement of <strong>Inference Latency (<code>ms/beat</code>)</strong>, <strong>SRAM/Flash Footprint (<code>KB</code>)</strong>, and <strong>Power Consumption (<code>mW</code>)</strong> on the physical ESP32-S3 board, followed by clinical cross-validation against <code>Bionet CardioTouch 3000</code> (<code>.ekg/.pdf</code>) in the laboratory.</td>
      <td style="text-align: left;">Model benchmark evaluation & clinical validation</td>
    </tr>
  </tbody>
</table>

> **Latest Update (Guide 28):** All software/firmware audit fixes are now applied — `float32` web default + 3-detector consensus + noise-safe pause (`>2.5 s`) + multi-label UI, Phase 2 clean balanced `master_rhythm.npz` + `±20`-sample shift augmentation, ESP32-S3 `N8` (no-PSRAM) build environments, `O(1)` ring buffers, lead-off filter reset, Asystole watchdog (`>3 s`), alarm-fatigue elimination, WPA2 SoftAP, non-root `Dockerfile`, rate limiting, and research prototype disclaimers. See [28-production-audit-fixes-and-hardware-safety.md](28-production-audit-fixes-and-hardware-safety.md) for full details and remaining hardware upgrades.
>
> **Known Risks & How We Solved Them (Start Here for Reviewers):** See [32-technical-risks-and-mitigations-summary.md](32-technical-risks-and-mitigations-summary.md) for a one-page breakdown of data leakage, offline vs ESP32 preprocessing parity (`0.7513 → 0.7397`), class imbalance, rhythm dataset bias (`LODO`), `beat7` experimental status, unified `4,000`-beat INT8 calibration, USB safety interlock, microSD logging, Causal-MWI R-peak upgrade, and single-lead limitations.
