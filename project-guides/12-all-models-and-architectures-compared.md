# Single-Lead ECG Model Architecture and Selection Guide

*Technical catalog, input-output specifications, memory footprint, and training standards for all models and complementary algorithms used in `ESP32-S3` (On-Device Edge) and `Laptop / Google Colab` (Benchmark and SOTA Upper-Bound) environments for Single-Lead ECG (`Lead II / MLII / ECG1`, 1 channel, `360 Hz`) signals.*

---

## Quick Summary (Easy Guide — At a Glance)

Think of `CardioEdgeAI` as a **3-step team** working together on a tiny `ESP32-S3` chip:
- **Beat AI (checks every single heartbeat):** Pick **`Model 6`** (`23.5 KB`) or **`Model 10kd`** (`24.2 KB`) — both use the ECG wave + 4 RR timing numbers and fit easily in RAM (`13.2 KB`).
- **Rhythm AI (checks overall heart rhythm over 5 beats):** Pick **`Model 9`** (`66.2 KB`, 5-beat GRU) to catch `AFib` / `AFL` / `OTHER`.
- **Simple Rules (`0 KB` extra AI):** Automatically detect `Brady (<60 BPM)`, `Tachy (>100 BPM)`, `VT (3+ V beats)`, `Bigeminy`, `Sinus Pause (RR > 2 s)`, and `Lead-Off / Noise`.
- **Numbering Key:** `1–4r` = Classical ML (`LogReg, RF, XGB, LGB, SVM`) · `5–10` = Neural Networks (`CNN, ResNet, GRU, Transformer`) · `10kd` = Tiny student distilled from Transformer `10`.
- **PC-Only Benchmarks (`3x, 3l, 2-full, 4r, 10`):** Too heavy for `ESP32-S3`; used only on Laptop/Colab for accuracy comparison and teaching `10kd`.

---

## Layered System Architecture

No single tiny model can accurately detect all cardiac anomalies, because some abnormalities manifest in **single-beat morphology**, some in **consecutive RR time intervals**, and some in **multi-beat continuous rhythms and patterns**. Accordingly, the project's models and algorithms are organized into three functional layers:

1. **ESP32-S3 On-Device Beat Models (`9` candidates):** Compact `INT8` and `C-port` models built to classify every single heartbeat (`beat`: `N, S, V` and `beat7`: `N, L [LBBB], R [RBBB], S, V, F, Q`); after comparative evaluation, the best candidate is deployed in the final firmware.
2. **ESP32-S3 On-Device Complementary & Rhythm Layer (`4` modules):** Signal quality validation (`#9 Noisy`), heart-rate limits and HRV (`#6 Bradycardia`, `#7 Tachycardia`, `#12 Sinus Arrhythmia`), **`4-class` Rhythm model** (`SR, AFIB, AFL, OTHER` — prioritizing multi-beat sequence models `9, 10` on `master_rhythm.npz`), and **Multi-Beat Pattern Rules** (`VT`, `Bigeminy/Couplet`, `Sinus Pause/Arrest`, `SVT Run`).
3. **Laptop / Colab Benchmarks (`5`) and Optional SOTA (`5`):** High-capacity reference benchmarks (supported on `beat`, `beat7`, and `rhythm` tasks), against whose Accuracy and Macro-F1 the efficiency of `ESP32-S3` models is measured.

---

## 1. ESP32-S3 (On-Device) Beat and Rhythm-Capable Models — 9 Candidates

These models are designed for single-heartbeat (`beat` 3-class `N/S/V` and `beat7` 7-class `N/L/R/S/V/F/Q`) and `--task rhythm` (4-class rhythm `SR/AFIB/AFL/OTHER`; Brady/Tachy come from the deterministic Rate Engine) classification (`[window, rr]` or `35`-feature vector).

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Key</th>
      <th style="text-align: left;">Model Name</th>
      <th style="text-align: left;">Selection Purpose</th>
      <th style="text-align: left;">Practical Use Case</th>
      <th style="text-align: left;">Architecture, Size &amp; Arena (Verified)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><code>6</code></td>
      <td style="text-align: left;"><strong>Two-Branch 1D-CNN + RR</strong></td>
      <td style="text-align: left;">Processes single-beat morphology and RR timing intervals in two parallel branches</td>
      <td style="text-align: left;">Primary production candidate: balanced performance across both <code>PVC (V)</code> and timing-dependent <code>PAC (S)</code></td>
      <td style="text-align: left;">Input: <code>(360, 1)</code> + <code>(4 RR)</code> · INT8 Flash: <strong><code>23.5 KB</code></strong> (float32 <code>49.9 KB</code>) · TFLM Arena: <strong><code>13.2 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>93.43%</code>, Macro-F1 <code>0.7389</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>10kd</code></td>
      <td style="text-align: left;"><strong>Distilled Student (CNN + RR)</strong></td>
      <td style="text-align: left;">Transfers knowledge from the heavy <code>Transformer (10)</code> teacher model's logits into a compact model via Knowledge Distillation</td>
      <td style="text-align: left;">Achieves the sequence-teacher model's superior decision boundary within tight Flash/RAM constraints</td>
      <td style="text-align: left;"><code>Two-Branch</code> architecture identical to <code>Model 6</code> · <strong><code>24.2 KB</code></strong> INT8 Flash · TFLM Arena: <strong><code>13.2 KB</code></strong> (verified in <code>tflm.json</code>; directly deployable on <code>ESP32</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>7</code></td>
      <td style="text-align: left;"><strong>Depthwise-Separable 1D-CNN + RR</strong></td>
      <td style="text-align: left;">Significantly reduces FLOPs and parameter count compared to standard convolution</td>
      <td style="text-align: left;">Suitable for minimum Flash and low-power microcontroller comparisons</td>
      <td style="text-align: left;"><code>DepthwiseConv2D + 1x1 Pointwise</code> (~<code>5.7k</code> parameters) · INT8 Flash: <strong><code>22.4 KB</code></strong> · TFLM Arena: <strong><code>17.1 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>90.79%</code>, Macro-F1 <code>0.7279</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>8</code></td>
      <td style="text-align: left;"><strong>Tiny ResNet-1D + RR</strong></td>
      <td style="text-align: left;">Evaluates deeper feature-learning capacity using Residual Skip Connections</td>
      <td style="text-align: left;">Separating complex and subtle QRS variations sourced from multi-database datasets</td>
      <td style="text-align: left;">3 Residual Blocks (~<code>31.9k</code> parameters) · INT8 Flash: <strong><code>54.7 KB</code></strong> · TFLM Arena: <strong><code>19.3 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>92.78%</code>, Macro-F1 <code>0.7089</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>9</code></td>
      <td style="text-align: left;"><strong>1D-CNN + Unrolled GRU (5-Beat)</strong></td>
      <td style="text-align: left;">Integrates sequential rhythm context of the preceding 4 beats with the current beat</td>
      <td style="text-align: left;">Evaluates the benefit of sequential rhythm-change-dependent <code>PAC / PVC</code> detection</td>
      <td style="text-align: left;">5-beat input (<code>w0..w4, rr</code>) + unrolled GRU · INT8 Flash: <strong><code>66.2 KB</code></strong> · TFLM Arena: <strong><code>43.9 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>89.31%</code>, Macro-F1 <code>0.5840</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>5</code></td>
      <td style="text-align: left;"><strong>1D-CNN (Morphology-Only)</strong></td>
      <td style="text-align: left;">Ablation Study: measures the impact on classification when RR timing is omitted</td>
      <td style="text-align: left;">Demonstrates that while <code>V</code> can be captured from waveform alone, <code>S (PAC)</code> F1 drops sharply without RR</td>
      <td style="text-align: left;"><code>(360, 1)</code> window only · INT8 Flash: <strong><code>23.2 KB</code></strong> · TFLM Arena: <strong><code>12.7 KB</code></strong> (comparative ablation baseline)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>1</code></td>
      <td style="text-align: left;"><strong>Logistic Regression (<code>int8</code> C-port)</strong></td>
      <td style="text-align: left;">Determines the performance floor achievable by a minimal linear model without deep learning</td>
      <td style="text-align: left;">Lowest memory-footprint reference baseline without requiring the TFLite Micro runtime</td>
      <td style="text-align: left;">35 features → C-array: <strong><code>413 B</code> Flash</strong>, <strong><code>239 B</code> Arena</strong>, common macro-F1 <code>0.752</code>, port check <code>1.0000</code> (<code>ESP32_READY</code>; report: <code>models/trained_models/1/1.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>4l</code></td>
      <td style="text-align: left;"><strong>Linear SVM (<code>int8</code> C-port)</strong></td>
      <td style="text-align: left;">Comparative evaluation of linear margin-based feature classification</td>
      <td style="text-align: left;">Used as a pure C-array linear baseline under <code>1 KB</code></td>
      <td style="text-align: left;">35 features → C-array: <strong><code>413 B</code> Flash</strong>, <strong><code>239 B</code> Arena</strong>, common macro-F1 <code>0.734</code>, port check <code>1.0000</code> (<code>ESP32_READY</code>; report: <code>models/trained_models/4l/4l.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>2-MCU</code></td>
      <td style="text-align: left;"><strong>Random Forest (<code>int8</code> C-port)</strong></td>
      <td style="text-align: left;">Verifies MCU deployment of a tree-based ensemble at constrained depth (<code>100</code> trees / int8 grid)</td>
      <td style="text-align: left;">On-device trade-off comparison between Classical Trees and TinyML Neural Networks</td>
      <td style="text-align: left;">35 features · C-port size <strong><code>3.07 MB</code></strong> (plain, locally verified — <code>3,219,604 B</code>, port check <code>0.9998</code>, common macro-F1 <code>0.709</code>, report: <code>models/trained_models/2/2.json</code>) / <strong><code>3.36 MB</code></strong> (aug, Colab), Arena <code>239 B</code> (exceeds <code>3 MB Huge APP</code>; requires custom <code>16 MB</code> Flash partition on <code>N16R8</code>, whereas <code>6/7/10kd</code> fit in <code>~22–24 KB</code>)</td>
    </tr>
  </tbody>
</table>

---

## 2. ESP32-S3 (On-Device) Complementary Modules and Models — 4

Because noise, heart-rate bounds, multi-beat patterns, and `AFib / AFL / Brady / Tachy` rhythms are not captured solely by single-`beat` classes (`N/S/V`), the following four modules operate alongside `beat7` (`N, L, R, S, V, F, Q` — including `LBBB/RBBB`):

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Module / Model</th>
      <th style="text-align: left;">Technical Purpose</th>
      <th style="text-align: left;">Target Categories</th>
      <th style="text-align: left;">Implementation Method &amp; Device Load</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>1. Signal Quality Gate (<code>SQI</code>)</strong></td>
      <td style="text-align: left;">Prevents false Beat-model alarms caused by motion artifacts or disconnected electrodes</td>
      <td style="text-align: left;"><code>#9 Noisy / Artifact (~)</code></td>
      <td style="text-align: left;"><strong>Rule-based (<code>0 KB</code> ML):</strong> <strong>Active:</strong> ADC rail clipping &amp; flat-line (<code>SIGNAL_POOR</code> in <code>CardioEdgeAI.ino</code>; 5%-rail/flatline guard in <code>live_analyze.py</code>) · <strong>Next Step:</strong> hardware <code>LO+/LO-</code> pins &amp; HF noise gate</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>2. Rate &amp; HRV Engine</strong></td>
      <td style="text-align: left;">Measures heart rate and RR variability using exact mathematical formulas</td>
      <td style="text-align: left;"><code>#6 Bradycardia (&lt; 60 bpm)</code>, <code>#7 Tachycardia (&gt; 100 bpm)</code> (adult standard; pediatric notice if <code>Age &lt; 12</code>), <code>#12 Sinus Arrhythmia</code></td>
      <td style="text-align: left;"><strong>Deterministic Math (<code>0 KB</code> ML):</strong> Computes mean BPM and <code>SDNN / RMSSD</code> from consecutive R-peaks (active in <code>live_analyze.py</code>; on-device firmware rule next step)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>3. 4-Class Rhythm Model (<code>--task rhythm</code>)</strong></td>
      <td style="text-align: left;">Classifies rhythms from multi-beat irregular cadences and atrial waves orthogonally to HR rate</td>
      <td style="text-align: left;"><code>SR</code>, <code>#4 AFib</code>, <code>#5 AFL</code>, <code>SVT / Other</code></td>
      <td style="text-align: left;">Prioritizes multi-beat sequence models (<code>9</code> CNN+GRU, <code>10</code> Transformer) trained on discordant-filtered <code>master_rhythm.npz</code> (<code>360 Hz</code> 20-beat blocks); <code>models/rhythm_models/</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>4. Multi-Beat Pattern Rules</strong></td>
      <td style="text-align: left;">Detects immediately hazardous rhythm patterns by combining consecutive beats and RR intervals</td>
      <td style="text-align: left;"><code>VT</code> (<code>3+ V</code>), <code>Bigeminy / Couplet</code> (<code>N-V-N-V</code> / <code>2+ V</code>), <code>Sinus Pause</code> (<code>RR &gt; 2.0s</code>), <code>SVT Trigger</code> (<code>3+ S</code>), <code>Wide QRS (&gt;= 120 ms)</code></td>
      <td style="text-align: left;"><strong>Rule-based (<code>0 KB</code> ML):</strong> Diagnostic rules over Beat sequence, QRS width, and RR gaps (active in <code>src/evaluation/live_analyze.py</code>; device logic next step)</td>
    </tr>
  </tbody>
</table>

---

## 3. Laptop / Colab Benchmark-Only Models — 5

The models below are not deployed on the `ESP32-S3` due to excessive memory consumption, large numbers of Support Vectors, or TFLite Micro operator limitations; they serve as heavy benchmark standards on PC:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Key</th>
      <th style="text-align: left;">Model Name</th>
      <th style="text-align: left;">Research Purpose</th>
      <th style="text-align: left;">Benchmark Role</th>
      <th style="text-align: left;">Reason Unsuitable for ESP32</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><code>3x</code></td>
      <td style="text-align: left;"><strong>XGBoost (<code>300</code> trees)</strong></td>
      <td style="text-align: left;">Measures peak Gradient Boosted Tree capability on imbalanced tabular data</td>
      <td style="text-align: left;">Primary Classical ML benchmark and feature-importance analysis over 35 features</td>
      <td style="text-align: left;">File size <code>3.87 MB</code> (simulated int8 <code>658,002 B = 642.6 KB</code>, port check <code>1.0000</code>, common macro-F1 <code>0.721</code>; report: <code>models/trained_models/3x/3x.json</code>) and no TFLM support (<code>PC_ONLY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>3l</code></td>
      <td style="text-align: left;"><strong>LightGBM (<code>300</code> trees)</strong></td>
      <td style="text-align: left;">Evaluates histogram-based boosting efficiency on large <code>500k+</code> beat datasets</td>
      <td style="text-align: left;">Top Classical Tree benchmark parallel to <code>XGBoost</code></td>
      <td style="text-align: left;">File size <code>3.04 MB</code> (simulated int8 <code>245,984 B = 240.2 KB</code>, port check <code>1.0000</code>, common macro-F1 <code>0.718</code>; report: <code>models/trained_models/3l/3l.json</code>); outside MCU SRAM/architecture bounds (<code>PC_ONLY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>2</code></td>
      <td style="text-align: left;"><strong>Random Forest (Full <code>300</code> trees)</strong></td>
      <td style="text-align: left;">Evaluates full 300-tree ensemble voting capacity without depth constraints</td>
      <td style="text-align: left;">Standard Classical Ensemble reference benchmark</td>
      <td style="text-align: left;">Full <code>joblib</code> model is too large (only the limited-tree C-port is used on ESP32)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>4r</code></td>
      <td style="text-align: left;"><strong>RBF SVM (<code>SVC</code>)</strong></td>
      <td style="text-align: left;">Evaluates <code>beat</code> (<code>N/S/V</code>), <code>beat7</code>, and <code>rhythm</code> class separability via nonlinear kernel boundaries</td>
      <td style="text-align: left;">Boundary comparison between kernel-based classical and neural models (<code>20,000</code> stratified beats)</td>
      <td style="text-align: left;">Massive Support Vector count (<code>O(n²)</code> compute and <code>120,676 B = 117.8 KB</code> C-port, port check <code>1.0000</code>, common macro-F1 <code>0.714</code>; report: <code>models/trained_models/4r/4r.json</code>); unsuitable for real-time MCU (<code>PC_ONLY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>10</code></td>
      <td style="text-align: left;"><strong>Tiny Transformer (5-Beat Teacher)</strong></td>
      <td style="text-align: left;">Learns long-range dependencies across 5 beats using Self-Attention</td>
      <td style="text-align: left;">High-capacity Sequence Benchmark and Teacher for the <code>10kd</code> Student model</td>
      <td style="text-align: left;"><code>BATCH_MATMUL</code> Attention is slow and memory-expensive on MCU; distilled <code>10kd</code> is deployed instead</td>
    </tr>
  </tbody>
</table>

---

## 4. Input-Output Contract, Feature Set, and Codebase Mapping

### 4.1 Input Specifications: Neural vs. Classical Models

- **Neural Networks (`src/models/candidates.py`, `src/models/train_common_nn.py`):**
  - Because TFLite's INT8 quantizer cannot calibrate graphs starting with `Conv1D`, every convolution is built as **`Conv2D` with `(1, k)` kernel** and `(batch, 1, time, 1)` shape, and sequence layers (`9`, `10`) are written as custom unrolled layers.
  - **On-Device Input/Output (`6, 7, 8, 10kd`):** Logical inputs `window_int8 [1, 360, 1]` (Z-scored beat) and `rr_int8 [1, 4]` (`pre-RR`, `post-RR`, `local mean RR`, `ratio`), bound dynamically by tensor `bytes` (`360` vs. `4`) in `CardioEdgeAI.ino` because `TFLiteConverter` INT8 export places `rr` at `input(0)` and `window` at `input(1)` (while `export_model_header.py` validates both shapes), plus task-dependent `output(0)`:
    - `--task beat`: `[1, 3]` (`N, S, V`)
    - `--task beat7`: `[1, 7]` (`N, L, R, S, V, F, Q`)
    - `--task rhythm`: `[1, 4]` (`SR, AFIB, AFL, OTHER` — sequence models `9, 10` prioritized)
  - **Sequence Input (`9, 10`):** `[w0..w4, rr]` — where `w4` is the current beat to be classified and `w0..w3` are the preceding 4 beats (applicable to all 3 tasks).
- **Classical Models (`src/features/classical.py`, `src/models/train_common_classical.py`):**
  - **35 Hand-Crafted Features:** 5 RR/HRV features (`pre-RR`, `post-RR`, `local mean RR`, `ratio`, `post - pre`) + morphology and statistical features (QRS/T amplitudes, locations, widths, slopes, areas, and downsamples); supported on all three tasks: `--task beat`, `--task beat7`, and `--task rhythm`. *(Note: When `post-RR` is used during real-time streaming, particular care must be taken regarding the resulting 1-beat inference latency.)*

### 4.2 Unified Training and Evaluation Standards Across All Models

- **Signal Path:** Single-Lead (`Lead II / MLII / ECG1`), `360 Hz`, `0.5–40 Hz` band-pass, Z-score normalization.
- **Patient-Wise Splitting & Duplicate Control:** `fit / val / test` split by `patient_id`, with `339` duplicate recording groups (`683` records) isolated to the same split.
- **Imbalance, Early Stopping & Augmentation (`SEED = 42`):**
  - `beat`: Fixed formula weights (`N 0.046`, `S 0.585`, `V 0.24`)
  - `beat7`: Smoothed inverse-frequency weights (`^0.65`, clipped to `0.25..15.0`) + `val_macro_f1` early stopping (for stable gradients on rare `F/Q` classes)
  - `rhythm`: Balanced inverse-frequency weights (clipped to `0.25..5.0`) + `val_macro_f1` early stopping
  - Augmentation: `--augment all,shift` (`NSTDB noise + 128 Hz rate + polarity flip + ±6-sample / ~±16.7 ms temporal shift`) for real-world robustness and SVDB beat-offset tolerance.
- **Evaluation Sets & Metrics:** 4 test sets (`Test A: MIT-BIH`, `Test B: +PTB-XL/Chapman`, `Test C: SVDB/INCART`, `Test D: CPSC/Challenge`) and unified metrics: `Macro-F1`, `Per-Class P/R/F1`, `Size`, `RAM Arena`, and `Latency (ms)`.

---

## 5. Dataset Dependencies and Implementation Stages

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Dataset / Artifact</th>
      <th style="text-align: left;">Associated Models &amp; Modules</th>
      <th style="text-align: left;">Readiness Status</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>data/processed/master_common.npz</code> (<code>2,868,545</code> beats)</td>
      <td style="text-align: left;">• <strong>13 Beat models</strong> (<code>1..10kd</code>, <code>beat</code> and <code>beat7</code>)<br>• <strong>Rate &amp; HRV Engine</strong> (<code>r</code>, <code>rhythm_grp</code>)<br>• <strong>Multi-Beat Pattern Rules</strong> (<code>VT / Bigeminy / Pause / SVT</code>)</td>
      <td style="text-align: left;">Ready &amp; verified (Colab bundle's <code>master_train.npz</code> contains <code>770,441</code> rows: <code>N, S, V, F, Q</code> + <code>beat_sym</code> <code>L/R</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>nstdb_noise.npz</code> and <code>nstdb_stress.npz</code></td>
      <td style="text-align: left;">• <code>--augment all,shift</code> noise, rate, polarity &amp; SVDB-offset augmentation<br>• <code>noise_robustness.py</code> SNR stress testing</td>
      <td style="text-align: left;">Ready &amp; verified (<code>data/processed/</code> and Colab bundle)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/raw/challenge2017/</code> + <code>nstdb_noise.npz</code></td>
      <td style="text-align: left;">• <strong>Signal Quality Gate (<code>SQI</code>)</strong> offline validation (<code>~</code> 279 noisy vs. <code>N</code> records)</td>
      <td style="text-align: left;">Raw data ready (offline gate verifiable)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/.cache/colab/master_rhythm.npz</code> (also supported at <code>data/processed/master_rhythm.npz</code>; <code>360 Hz</code> 20-beat blocks)</td>
      <td style="text-align: left;">• <strong>4-Class Rhythm model</strong> (<code>9, 10</code> sequence prioritized, <code>--task rhythm</code>: <code>SR, AFIB, AFL, OTHER</code>)<br>• Recording-averaged rhythm prediction on web and device (orthogonal to Brady/Tachy rate)</td>
      <td style="text-align: left;">Ready &amp; verified (<code>src/data/slim_master.py --rhythm</code> and Colab bundle)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>0.05–40 Hz</code> pre-processed strip</td>
      <td style="text-align: left;">• <code>#15 STTC</code> (for <code>MAX30003</code> <code>0.05 Hz</code> HPF mode only; unsuitable for <code>AD8232</code>)</td>
      <td style="text-align: left;">Future expansion (outside current pipeline)</td>
    </tr>
  </tbody>
</table>

### Training and Deployment Pipeline Sequence

1. **Step 1 (`beat` / `beat7` / `rhythm` 13-Model Training):** All 13 models (`1..10kd`) should be trained in `plain` and `--augment all,shift` modes on Google Colab T4 GPU (`notebooks/Train_Common_Colab.ipynb`, running `beat7 + rhythm` with `--stop-on macro_f1` and Drive `live/` sync after every model) or locally (`tools/train_common_all.sh`), and evaluated via `tools/colab_takeback.sh`, `noise_robustness.py`, `test_c_by_database.py`, and `common_report.py`; accordingly, both the Colab notebook and local runner scripts automate this sweep.
2. **Step 2 (Optimization & Task Packaging):** `INT8` `.tflite`, C-port, and `model.h` headers for Beat and Rhythm (`models/rhythm_models/`) models should be generated using `tools/optimize_models.py` and `deploy/tflite/export_model_header.py`, and RAM Arena verified in `tflm_arena.py` (`models/optimized_models/reports/optimization_summary.json`).
3. **Step 3 (Web 3-Layer Live Analysis & Comparison):** Software SQI (rail-clipping/flatline + `Age < 12` pediatric notice) + Beat (`beat`/`beat7`) + Rhythm (`6`-class) + Pattern Rules (`VT`, `Bigeminy/Couplet`, `Sinus Pause`, `SVT Trigger`, `Wide QRS >= 120 ms`) are executed in `src/evaluation/live_analyze.py` and `website/js/app.js` for live comparison across all models, with reports inspected in `website/models.html` (3-tab: Trained / Optimized / Comparison).
4. **Step 4 (`ESP32-S3` Firmware & SQI/Rate Gate):** `CardioEdgeAI.ino` currently runs `model.h`, `50 Hz` notch filter (`g_notch`), and software `SIGNAL_POOR` (clipping & flatline); hardware `LO+/LO-` pins, on-device `Rate & HRV Engine` / Pattern Rules, and a rolling-buffer Polarity Guard will be integrated and validated in the next hardware phase.

---

## 6. Additional Optional SOTA Models — 5 (Upper-Bound Benchmark)

Alongside the core model set, the following 5 heavy SOTA architectures are intended solely for PC/GPU benchmarking to establish the highest theoretical performance ceiling of Single-Lead ECG:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Key</th>
      <th style="text-align: left;">SOTA Model Name</th>
      <th style="text-align: left;">Architectural Rationale</th>
      <th style="text-align: left;">Primary Use Case</th>
      <th style="text-align: left;">MCU Limitations</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><code>S1</code></td>
      <td style="text-align: left;"><strong>Deep ResNet-1D (<code>18/34</code> Layer + SE)</strong></td>
      <td style="text-align: left;">Detects subtle waveform distortions via deep residual blocks and Squeeze-and-Excitation attention</td>
      <td style="text-align: left;">Strong Deep Learning upper bound for both Beat and <code>10-s</code> Rhythm tasks</td>
      <td style="text-align: left;"><code>0.5M–3M+</code> parameters (<code>2–12 MB</code>) and high activation RAM</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S2</code></td>
      <td style="text-align: left;"><strong>InceptionTime-1D</strong></td>
      <td style="text-align: left;">Parallel multi-scale feature extraction across multiple kernel sizes (<code>k = 5, 11, 21, 41</code>) within the same block</td>
      <td style="text-align: left;">High Macro-F1 across tiny P-waves (<code>PAC</code>), wide QRS (<code>PVC/BBB</code>), and F-waves (<code>AFL</code>)</td>
      <td style="text-align: left;">High FLOPs and RAM demand due to parallel convolution branches</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S3</code></td>
      <td style="text-align: left;"><strong>CNN + BiGRU / BiLSTM + Attention</strong></td>
      <td style="text-align: left;">Jointly analyzes both past and future (bidirectional) signal context</td>
      <td style="text-align: left;">Establishes maximum Recall on difficult <code>PAC (S)</code> beats and offline rhythm evaluations</td>
      <td style="text-align: left;">Being bidirectional, it is unsuitable for causal real-time streaming</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S4</code></td>
      <td style="text-align: left;"><strong>Full-Width 1D-Transformer / PatchTST</strong></td>
      <td style="text-align: left;">Analyzes global patterns across an entire 10-second strip using <code>4–8</code> Transformer layers</td>
      <td style="text-align: left;">Maximum accuracy on long <code>5–10 s</code> strips (<code>AFib / AFL / SVT / BBB</code>)</td>
      <td style="text-align: left;"><code>O(L²)</code> Attention memory and several million parameters</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S5</code></td>
      <td style="text-align: left;"><strong>Multi-Model Ensemble (Soft-Voting)</strong></td>
      <td style="text-align: left;">Combines predictions from <code>XGBoost + Deep ResNet-1D + InceptionTime</code> to reduce variance</td>
      <td style="text-align: left;">Determines the highest theoretical ceiling for comparison against Edge models</td>
      <td style="text-align: left;">Running multiple heavy models simultaneously on an MCU is impossible</td>
    </tr>
  </tbody>
</table>
