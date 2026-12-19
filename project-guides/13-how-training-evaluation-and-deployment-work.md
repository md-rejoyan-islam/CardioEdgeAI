# Post-Dataset Processing, Model Training, and Deployment Pipeline

*Technical guide for executing the four stages following preparation of the unified common dataset (`master_common.npz` → `master_train.npz` and `master_rhythm.npz`): (1) 13-model comparative training and robustness evaluation for Beat (`beat` / `beat7`) and Rhythm (`rhythm`), (2) deployment model optimization and 50 Hz filter alignment, (3) 3-layer web live analysis + `SQI` / `Rate` and pattern rules, and (4) multi-task `Rhythm` (4 classes + Rate Engine) and `LBBB/RBBB` (`beat7`).*

---

## Overall Pipeline Architecture

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Process</th>
      <th style="text-align: left;">Stage Name</th>
      <th style="text-align: left;">Purpose (Rationale)</th>
      <th style="text-align: left;">Target Categories</th>
      <th style="text-align: left;">Final Output</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>1</strong></td>
      <td style="text-align: left;"><strong>13-Model Comparison and Robustness (<code>beat</code> / <code>beat7</code>)</strong></td>
      <td style="text-align: left;">Train 13 models (7 Neural + 6 Classical) on the same data in Plain and Augmented modes to select the optimal architecture</td>
      <td style="text-align: left;"><code>beat</code> (<code>N, S, V</code>) and <code>beat7</code> (<code>N, L, R, S, V, F, Q</code>)</td>
      <td style="text-align: left;"><code>models/trained_models/</code>, benchmark JSONs, and web reports</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>2</strong></td>
      <td style="text-align: left;"><strong>Device Model Optimization and 50 Hz Filter</strong></td>
      <td style="text-align: left;"><code>macro-F1</code> early stopping, <code>INT8</code> quantization, <code>optimization_summary.json</code>, and offline/firmware filter alignment</td>
      <td style="text-align: left;"><code>beat</code>, <code>beat7</code>, and <code>rhythm</code> deploy models</td>
      <td style="text-align: left;"><code>models/optimized_models/</code>, <code>model.h</code>, Arena report, and <code>CardioEdgeAI.ino</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>3</strong></td>
      <td style="text-align: left;"><strong>Rule-Based SQI, Rate &amp; Pattern Rules + Web Test</strong></td>
      <td style="text-align: left;">Noise rejection, BPM calculation, and running Beat + Rhythm + Pattern Rules (<code>VT, Bigeminy, Pause, SVT</code>) jointly on web and firmware</td>
      <td style="text-align: left;"><code>#9 Noisy</code>, <code>#6 Brady</code>, <code>#7 Tachy</code>, <code>VT/Bigeminy/Pause</code></td>
      <td style="text-align: left;"><code>src/evaluation/live_analyze.py</code>, <code>website/</code> 3-layer UI, and device logic</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>4</strong></td>
      <td style="text-align: left;"><strong>4-Class Rhythm (<code>--task rhythm</code>) and <code>LBBB/RBBB</code> (<code>beat7</code>)</strong></td>
      <td style="text-align: left;">Classify <code>SR/AFIB/AFL/OTHER</code> orthogonally to BPM rate via multi-beat sequence models (<code>9, 10</code>) + LODO check, and <code>L/R/F/Q</code> in <code>beat7</code></td>
      <td style="text-align: left;"><code>SR, AFIB, AFL, OTHER</code> + <code>LBBB, RBBB</code></td>
      <td style="text-align: left;"><code>master_rhythm.npz</code>, <code>models/rhythm_models/</code>, and <code>beat7</code> models</td>
    </tr>
  </tbody>
</table>

### Execution Sequence and Common Criteria

- **Execution Sequence:** Process 1 → Process 2 and Process 4 (executable together as `beat7 + rhythm` or as separate tasks in [`Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb)) → Process 3 (web 3-layer live analysis and `ESP32-S3` firmware integration).
- **Uniform Split and Class Weights (`SEED = 42`, `patient_id` split):**
  - `--task beat`: Default `--weights smoothed` (`^0.65`, clipped to `0.25..15.0`) computes class weights from the ACTIVE 8-database `fit` counts, so the loss share follows the actual training distribution; `--weights v1` keeps the legacy `V1_COUNTS` anchor (`N 0.046`, `S 0.585`, `V 0.24`) for reproducing old runs; `--loss ce|focal` (`--focal-gamma`) and `--oversample-rare` are supported for `S (PAC)` / rare-class ablation (`train_common_nn.py`); both Process 1 and Process 2 now validate on `MIT-BIH + SVDB val` (`28,411` beats) and default to `--stop-on macro_f1`.
  - **Weakly-Supervised `'U'` & `0.05 Hz` Pipelines:** [`src/models/train_mil.py`](../src/models/train_mil.py) trains a `7,973`-param Attention-MIL model on `16`-beat `'U'`/`'N'` bags from `PTB-XL`/`Chapman`/`CPSC 2018` (`models/mil_models/`), and [`src/models/train_1avb_sttc.py`](../src/models/train_1avb_sttc.py) + [`src/data/preprocess_005hz.py`](../src/data/preprocess_005hz.py) benchmark `MAX30003`-mode `0.05–40 Hz` vs `AD8232`-mode `0.50–40 Hz` detection for `1AVB` and `STTC` (`models/pipeline_005hz/`).
  - `--task beat7`: Smoothed inverse-frequency weights (`^0.65`, clipped to `0.25..15.0`), `val_macro_f1`-based early stopping, and per-class unique `patient_counts` logging (exposing sparse `Q`/`L`/`R` patient support for single-lead screening claims)
  - `--task rhythm`: Balanced inverse-frequency weights (clipped to `0.25..5.0`) and `val_macro_f1`-based early stopping
- **Model Quantization and Latency:** Every neural network deployable to an MCU is converted to `Full-INT8` format, and model inference latency is measured on the local computer and within the `tflm_arena.py` environment.

---

## Process 1 — 13-Model Comparison (`beat` / `beat7` / `rhythm`) and Robustness Evaluation

### 1.1 Objectives and Scope
For comparative benchmarking of architectures, a total of **13 models** — 7 Neural models (`5, 6, 7, 8, 9, 10, 10kd`) and 6 Classical baselines (`1, 2, 3x, 3l, 4l, 4r`) — are trained and evaluated on the same dataset in two modes: **(a) Plain** and **(b) Augmentation (`--augment all,shift`: NSTDB noise + 128 Hz rate + polarity flip + `±6`-sample / `~±16.7 ms` SVDB temporal shift)**. Both the Neural (`train_common_nn.py`, supporting `--stop-on auto|macro_f1|accuracy`) and Classical (`train_common_classical.py`) scripts support `--task beat|beat7|rhythm`.

### 1.2 Step-by-Step Execution Procedure

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Step</th>
      <th style="text-align: left;">Activity</th>
      <th style="text-align: left;">Command / Method</th>
      <th style="text-align: left;">Generated Files</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">1a</td>
      <td style="text-align: left;">Neural and Classical Training (Plain / per task)</td>
      <td style="text-align: left;"><code>tools/train_common_all.sh --only 5,6,7,8,9,10,10kd [--task beat|beat7|rhythm]</code><br><code>tools/train_common_all.sh --only 1,2,3x,3l,4l,4r [--task beat|beat7|rhythm]</code></td>
      <td style="text-align: left;"><code>models/trained_models/</code> (<code>beat/beat7</code>) or <code>models/rhythm_models/</code> (<code>rhythm</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">1b</td>
      <td style="text-align: left;">Neural and Classical Training (Augmented)</td>
      <td style="text-align: left;"><code>tools/train_common_all.sh --only 5,6,7,8,9,10,10kd --augment all,shift --tag aug</code><br><code>tools/train_common_all.sh --only 1,2,3x,3l,4l,4r --augment all,shift --tag aug</code></td>
      <td style="text-align: left;"><code>models/trained_models/aug/</code> and <code>models/rhythm_models/aug/</code> (models and JSON)</td>
    </tr>
    <tr>
      <td style="text-align: center;">1c</td>
      <td style="text-align: left;">Noise, Polarity, and Cross-Database Evaluation</td>
      <td style="text-align: left;"><code>python -I src/evaluation/noise_robustness.py [--tag aug]</code><br><code>python -I src/evaluation/test_c_by_database.py --tag aug</code><br><code>python -I src/evaluation/common_report.py --out &lt;report.md&gt;</code></td>
      <td style="text-align: left;"><code>robustness[_aug].json</code>, <code>test_c_by_database[_aug].json</code>, exported Markdown report</td>
    </tr>
    <tr>
      <td style="text-align: center;">1d</td>
      <td style="text-align: left;">TFLite Micro Actual RAM Arena Measurement</td>
      <td style="text-align: left;"><code>tools/tflm_build.sh</code> (once)<br><code>python src/evaluation/tflm_arena.py --binary &lt;path&gt; --version &lt;commit&gt;</code></td>
      <td style="text-align: left;"><code>models/optimized_models/reports/tflm.json</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">1e</td>
      <td style="text-align: left;">Web Report Export and Live UI (3-Tab / 3-Layer)</td>
      <td style="text-align: left;"><code>python tools/optimize_models.py</code><br><code>python tools/export_web_models.py</code><br><code>bash tools/launch_web.sh</code></td>
      <td style="text-align: left;"><code>models/optimized_models/</code> and <code>website/models.html</code> (Trained / Optimized / Comparison) + <code>index.html</code> live analyzer</td>
    </tr>
  </tbody>
</table>

### 1.3 GPU Training on Google Colab and Result Retrieval

For executing training on a Google Colab T4 GPU environment instead of the local computer, [`notebooks/Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb) is used. It passes `--stop-on macro_f1` and `--augment all,shift` (on augmented runs), and includes `#@param` configurations for running `beat`, `beat7`, `rhythm`, and combined `beat7 + rhythm` across all 13 models, `MAX_MODELS_PER_SESSION`, and automatic synchronization to Google Drive's `live/` directory after each model finishes:

```bash
# 1. Create code and slim dataset bundle (code.zip + master_train.npz + master_rhythm.npz + NSTDB)
tools/colab_bundle.sh

# 2. Integrate archives or live-*.zip from Colab into local project and update web reports
tools/colab_takeback.sh ~/Downloads/cardio_results_plain.zip
tools/colab_takeback.sh ~/Downloads/live-*.zip
```

*(Note: `train_common_all.sh` and Colab's `live/` sync automatically skip already completed models and resume from the remaining ones; the `--force` flag is used for retraining, and execution logs are stored in `data/.cache/train_logs/`.)*

### 1.4 Verification Criteria (Process 1 Verification)

- Task-appropriate weights on the `class weights:` line in the training log should be verified (e.g., `V ≈ 0.24` in `beat`; if erroneously `~0.0002`, particular care must be taken as the model will fail to learn `V`; `^0.65` in `beat7` and balanced weights in `rhythm`).
- It should be verified that `INT8` metrics are present in the `after` section of each JSON and remain close to `float32`.
- After modifying model or task code, `python -m pytest tests/test_common_models.py tests/test_common_tasks.py tests/test_live_pipeline.py` should be executed and verified to pass.
- It should be confirmed that the inverted-polarity `macro-F1` of `--tag aug` models in the `noise_robustness` test improves significantly over the Plain models.

---

## Process 2 — Final Device Beat Model and Offline-to-Firmware Parity

### 2.1 Validation and Early-Stopping Alignment
Originally, Process 1 `EarlyStopping` monitored `val_accuracy` on only 4 `MIT-BIH` records (`10,250` beats, `170` `S` beats = `1.7%`), causing premature stops on majority `N` beats. Both Process 1 (`train_common_nn.py` default `--stop-on macro_f1`) and Process 2 (`--deploy` / `--tag deploy`) now validate on the expanded `MIT-BIH + SVDB val` (`28,411` beats) and optimize `val_macro_f1`, while keeping `--tag deploy` separate for augmented/firmware candidate selection (`test_c_by_database.py` verifies `SVDB` vs `INCART` `S`-F1 separately):

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Component</th>
      <th style="text-align: left;">Code Module and Method</th>
      <th style="text-align: left;">Implementation Details</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>Expanded <code>val</code> Set</strong></td>
      <td style="text-align: left;"><code>src/models/common_data.py</code> — <code>masks()</code></td>
      <td style="text-align: left;"><code>MIT-BIH</code> (4 records) + <code>SVDB val</code> (7 records) totaling <code>28,411</code> beats (<code>N 25,998</code>, <code>S 1,013</code>, <code>V 1,400</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Macro-F1 EarlyStopping</strong></td>
      <td style="text-align: left;"><code>src/models/train_common_nn.py</code> — <code>--stop-on</code>, <code>callbacks()</code>, <code>fit()</code></td>
      <td style="text-align: left;">Select <code>best_epoch</code> based on validation <code>macro-F1</code> instead of <code>val_accuracy</code> (default for <code>beat7</code>, <code>rhythm</code>, <code>--deploy</code>, or <code>--stop-on macro_f1</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Separate Deploy Tag</strong></td>
      <td style="text-align: left;"><code>--tag deploy</code></td>
      <td style="text-align: left;">Output: <code>models/trained_models/deploy/&lt;model&gt;/</code> (model and <code>&lt;model&gt;_deploy.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Unit Tests</strong></td>
      <td style="text-align: left;"><code>tests/test_common_models.py</code> and <code>test_common_tasks.py</code></td>
      <td style="text-align: left;">Verify <code>beat</code>, <code>beat7</code>, <code>rhythm</code> splits and <code>macro-F1</code> metric</td>
    </tr>
  </tbody>
</table>

### 2.2 Offline vs. Firmware Filter, 10 s Rolling Z-Score & RR Parity Verification
The dataset's 4th-order zero-phase band-pass filter attenuates `50 Hz` mains noise by `-18.6 dB`, whereas the initial causal biquad achieved `-5.7 dB` (`g_notch` is active in `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`), and `src/evaluation/firmware_parity.py` verifies end-to-end preprocessing parity on `49,181` post-warmup `Test A` (`MIT-BIH DS2`) beats (`models/optimized_models/reports/firmware_parity.json`):

1. The frequency response (`0.5–40 Hz` and `50 Hz`) of the dataset filter versus the firmware filter should be measured using `src/evaluation/frequency_response.py`.
2. `python -I src/evaluation/firmware_parity.py --models 6,7,8` should be executed to measure `INT8` Macro-F1 under exact causal biquads (`g_hp -> g_lp -> g_notch`) + `10 s` causal rolling Z-score + `5 s` warm-up + exact `rr_ratio = (pre / local - 1.0) / 0.3` parity (`max_abs_diff = 0.0`): on `plain/int8` Model `6`, causal QRS-aligned firmware preprocessing drops Macro-F1 by only `-0.0116` (`0.7513` → `0.7397`).
3. `INT8` sensitivity to injected `50 Hz` hum should be verified via `src/evaluation/mains_hum.py`, and `--tag deploy` trained with `--augment all,shift` (or `mains` when necessary).

### 2.3 Firmware Header Export and Arena Verification

```bash
python deploy/tflite/export_model_header.py --model models/trained_models/deploy/<model>/int8.tflite
# Or from the optimization pipeline:
python tools/optimize_models.py
cp models/optimized_models/headers/<selected>_model.h deploy/esp32/CardioEdgeAI/model.h
```

Subsequently, `tflm_arena.py` is run to verify that the model's actual tensor arena fits within the `kTensorArenaSize` (`48 KB`) limit in `CardioEdgeAI.ino`.

---

## Process 3 — Rule-Based SQI, Rate & Pattern Rules + Web 3-Layer Live Analysis

In this stage, interpretable mathematical rules (Rate / SQI / Pattern Rules) are integrated into the web analyzer (`src/evaluation/live_analyze.py`) and firmware (`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`) without requiring any additional ML models:

### 3.1 Signal Quality Gate (`SQI` — Firmware and Signal Checks)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">SQI Rule</th>
      <th style="text-align: left;">Monitored Signal / Hardware Pin</th>
      <th style="text-align: left;">Detected Fault</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>Lead-off Check</strong> <em>(Next Step)</em></td>
      <td style="text-align: left;"><code>AD8232</code> digital <code>LO+</code> / <code>LO-</code> pins</td>
      <td style="text-align: left;">Electrode detached from skin or loose contact</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Flat-line Check</strong> <em>(Active)</em></td>
      <td style="text-align: left;">Standard Deviation / rolling variance check (<code>sd &lt; 1e-4f</code> -> <code>SIGNAL_POOR</code> in <code>CardioEdgeAI.ino</code>; flatline guard in <code>live_analyze.py</code>)</td>
      <td style="text-align: left;">Sensor disconnected or zero input</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>ADC Saturation</strong> <em>(Active)</em></td>
      <td style="text-align: left;">Rail clipping thresholds (<code>&gt;36/360</code> samples at <code>&lt;=15 mV</code> / <code>&gt;=3285 mV</code> in <code>CardioEdgeAI.ino</code>; <code>&gt;5%</code> rail warning in <code>live_analyze.py</code>)</td>
      <td style="text-align: left;">Amplifier overload or clipping</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Spectral / Mains Noise</strong> <em>(50 Hz Notch Active; Spectral Gate Next Step)</em></td>
      <td style="text-align: left;"><code>50 Hz</code> notch (<code>g_notch</code> active in <code>CardioEdgeAI.ino</code>); HF/total spectral power ratio gate (next step)</td>
      <td style="text-align: left;">Motion artifact, EMG, and mains noise</td>
    </tr>
  </tbody>
</table>

- **Offline Benchmark:** Measure True Positive and False Rejection rates across varying SNR levels using raw `~` (`Noisy`, `279` records) versus `N` (`5,076` records) from `data/raw/challenge2017/`, and by adding `nstdb_noise.npz` to clean records. *(Limitation: `LO+/LO-` hardware pins can only be verified on hardware boards.)*

### 3.2 Rate Engine and Multi-Beat Pattern Rules (`0 KB` ML)
- **Mean BPM and HR Thresholds:** Compute mean BPM from consecutive RR intervals: `< 60 bpm` → Bradycardia, `> 100 bpm` → Tachycardia (adult resting thresholds; `live_analyze.py` emits a pediatric notice if `Age < 12`, consistent with the `r` column and `rhythm_grp` labels of `master_common.npz`: `BRADY 145,640`, `TACHY 161,149`, `SR 1,165,858`).
- **Web 3-Layer Pattern Rules ([`src/evaluation/live_analyze.py`](../src/evaluation/live_analyze.py) and `website/js/app.js`):**
  - `3+` consecutive `V` beats → **Ventricular Tachycardia (`VT`)**
  - Alternating `N-V-N-V` (`4+` beats) or `2+` consecutive `V` beats → **Ventricular Bigeminy / Couplet**
  - `RR > 2.0 s` → **Sinus Pause / Arrest**
  - `3+` consecutive `S` beats → **PAC Run / SVT Trigger**
  - **Wide QRS (`>= 120 ms`)** → Intraventricular conduction / bundle branch or ventricular widening flag
- **Limitations:** `Chapman`/`PTB-XL` labels are `10`-second record-level, and the offline accuracy of the device's native `CardioEdgeAI.ino` R-detector can be evaluated using `src/evaluation/r_detector_eval.py`.

---

## Process 4 — 4-Class Rhythm Model (`--task rhythm`) and `LBBB/RBBB` (`--task beat7`)

### 4.1 Dataset Sources and Caveats

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Rhythm / Conduction Group</th>
      <th style="text-align: center;">Beat Count</th>
      <th style="text-align: left;">Sources</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>AFIB</code></td>
      <td style="text-align: center;"><code>637,682</code></td>
      <td style="text-align: left;"><code>AFDB</code> (<code>510,030</code> — 23 records), <code>Challenge 2017</code> (<code>36,791</code>), <code>CPSC 2018</code> (<code>28,001</code>), <code>Chapman</code> (<code>25,498</code>), <code>PTB-XL</code> (<code>20,737</code>), <code>MIT-BIH</code> (<code>11,481</code>), <code>INCART</code> (<code>5,144</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>AFL</code></td>
      <td style="text-align: center;"><code>131,709</code></td>
      <td style="text-align: left;"><code>Chapman</code> (<code>117,553</code>), <code>AFDB</code> (<code>11,711</code>), <code>MIT-BIH</code> (<code>1,381</code>), <code>PTB-XL</code> (<code>1,064</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>SR</code></td>
      <td style="text-align: center;"><code>1,165,858</code></td>
      <td style="text-align: left;"><code>AFDB</code>, <code>Challenge 2017</code>, <code>PTB-XL</code>, <code>Chapman</code>, <code>MIT-BIH</code>, <code>CPSC 2018</code>, <code>SVDB</code></td>
    </tr>
  </tbody>
</table>

- **Database Shortcut Mitigation (`rhythm_lodo.py`):** Because `AFDB` dominates `AFIB` and `Chapman` dominates `AFL`, automated Leave-One-Database-Out & per-DB evaluation is run via `python -I src/evaluation/rhythm_lodo.py --lodo` in addition to `patient_id` splitting.
- **Duplicates and Granularity:** `slim_master.py --rhythm` excludes discordant duplicate pairs (`43` in `Chapman`, `1` in `CPSC 2018`, logged in `meta['excluded_discordant_records']`), and `SVT` is mapped cleanly to `OTHER` (orthogonal to Rate Engine Brady/Tachy).

### 4.2 Implemented Sub-Stages (4a – 4c)

1. **4a — Balanced Rhythm Dataset (`data/.cache/colab/master_rhythm.npz`, also supported at `data/processed/master_rhythm.npz`):** Constructed via `src/data/slim_master.py --rhythm` across 4 rhythm classes (`SR, AFIB, AFL, OTHER` — excluding discordant duplicates, with `has_context`) in 20-beat blocks (`360 Hz`, `360`-sample beat + `4` RR features) and included in the Colab bundle.
2. **4b — `--task rhythm` Training & Recording-Averaged Prediction:** Prioritizes multi-beat sequence networks (`9` CNN+GRU, `10` Transformer) and multi-class rhythm evaluation (`src/evaluation/rhythm_lodo.py`) over `1.0 s` single-beat CNNs (`models/rhythm_models/`); during inference, rhythm probabilities are averaged across the recording (`live_analyze.py`) orthogonally to Brady/Tachy rate.
3. **4c — `LBBB`, `RBBB`, `Fusion (F)`, and `Paced (Q)` via `--task beat7`:** Instead of a separate strip model, `src/models/common_data.py` partitions `MIT-BIH` paced/LBBB records (`BEAT7_FIT_RECORDS = ("mitdb:102", "mitdb:104")`, `BEAT7_VAL_RECORDS = ("mitdb:107", "mitdb:207")`, `BEAT7_TEST_RECORDS = ("mitdb:217",)` alongside existing `DS1/DS2` `L/R/F`) into `fit/val/test` by patient to train the 7-class `beat7` (`N, L, R, S, V, F, Q`) models (and can be further expanded in the future with record-level `PTB-XL/Chapman/CPSC` `LBBB 1,012` / `RBBB 3,047` data).

---

## Planned Next Steps: Deployment and Validation

- **On-Device Hardware Evaluation:** In the next phase, the selected `model.h` will be flashed onto `ESP32-S3` to measure real-time Inference Latency (`ms/beat`), SRAM/Flash Footprint, and Power Consumption (`mW`).
- **Clinical Reference Testing:** Offline and on-device model performance will be validated on recordings collected from `Bionet CardioTouch 3000` (`machine/data-collection/`).
- **Future Hardware/Model Extensions:** Physical `ESP32-S3` + `MAX30003` (`0.05 Hz` SPI) capture and `WPW` PR-interval screening will be carried out in the subsequent phase (`1AVB` + `STTC` offline `0.05 Hz` software pipeline is already implemented in [`src/models/train_1avb_sttc.py`](../src/models/train_1avb_sttc.py)).

---

## Troubleshooting

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Issue / Symptom</th>
      <th style="text-align: left;">Remediation</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;">Model fails to detect class <code>V</code> (<code>V ≈ 0.0002</code>)</td>
      <td style="text-align: left;"><code>V1_COUNTS</code> in <code>src/models/common_data.py</code> and the <code>class weights:</code> log should be checked; <code>python tests/test_common_models.py</code> and <code>test_common_format.py</code> should be executed before retraining</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>after</code> (<code>INT8</code>) missing or errored in result JSON</td>
      <td style="text-align: left;"><code>python -I src/models/train_common_nn.py --quantize --bench --models &lt;model&gt;</code> or <code>python tools/optimize_models.py</code> should be executed</td>
    </tr>
    <tr>
      <td style="text-align: left;">Training or Colab session disconnected mid-run</td>
      <td style="text-align: left;">The same command should be re-run while preserving the <code>live/</code> directory or completed JSON files to resume training from the remaining models</td>
    </tr>
    <tr>
      <td style="text-align: left;">Colab (<code>TF 2.21</code>) ↔ Local <code>.venv</code> (<code>Python 3.14.4</code>, <code>tensorflow==2.22.0-rc0</code>) <code>.keras</code> mismatch</td>
      <td style="text-align: left;">Exported <code>.tflite</code>, <code>model.weights.h5</code>, and result JSON files should be relied upon rather than deserializing <code>.keras</code> graphs across versions; <code>train_common_nn.py</code> saves <code>model.weights.h5</code> alongside <code>model.keras</code> and <code>load_keras_or_weights()</code> rebuilds weights cleanly</td>
    </tr>
  </tbody>
</table>
