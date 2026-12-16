# Post-Dataset Processing, Model Training, and Deployment Pipeline

*Technical guide for executing the four stages following preparation of the unified common dataset (`master_common.npz` → `master_train.npz` and `master_rhythm.npz`): (1) 13-model comparative training and robustness evaluation for Beat (`beat` / `beat7`) and Rhythm (`rhythm`), (2) deployment model optimization and 50 Hz filter alignment, (3) 3-layer web live analysis + `SQI` / `Rate` and pattern rules, and (4) multi-task `Rhythm` (`6` classes) and `LBBB/RBBB` (`beat7`).*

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
      <td style="text-align: left;"><strong>6-Class Rhythm (<code>--task rhythm</code>) and <code>LBBB/RBBB</code> (<code>beat7</code>)</strong></td>
      <td style="text-align: left;">Classify <code>AFib/AFL/Brady/Tachy/Other</code> using 20-beat blocks and recording-averaged predictions, and <code>L/R/F/Q</code> in <code>beat7</code></td>
      <td style="text-align: left;"><code>SR, AFIB, AFL, BRADY, TACHY, OTHER</code> + <code>LBBB, RBBB</code></td>
      <td style="text-align: left;"><code>master_rhythm.npz</code>, <code>models/rhythm_models/</code>, and <code>beat7</code> models</td>
    </tr>
  </tbody>
</table>

### Execution Sequence and Common Criteria

- **Execution Sequence:** Process 1 → Process 2 and Process 4 (executable together as `beat7 + rhythm` or as separate tasks in [`Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb)) → Process 3 (web 3-layer live analysis and `ESP32-S3` firmware integration).
- **Uniform Split and Class Weights (`SEED = 42`, `patient_id` split):**
  - `--task beat`: Fixed formula weights (`N 0.046`, `S 0.585`, `V 0.24`)
  - `--task beat7`: Smoothed inverse-frequency weights (`^0.65`, clipped to `0.25..15.0`) and `val_macro_f1`-based early stopping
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

- Verify task-appropriate weights on the `class weights:` line in the training log (e.g., `V ≈ 0.24` in `beat`; if erroneously `~0.0002`, the model fails to learn `V`; `^0.65` in `beat7` and balanced weights in `rhythm`).
- Verify that `INT8` metrics are present in the `after` section of each JSON and remain close to `float32`.
- Pass `python -m pytest tests/test_common_models.py tests/test_common_tasks.py tests/test_live_pipeline.py` after modifying model or task code.
- Confirm that the inverted-polarity `macro-F1` of `--tag aug` models in the `noise_robustness` test improves significantly over the Plain models.

---

## Process 2 — Final Device Beat Model and 50 Hz Filter Alignment

### 2.1 Rationale for Divergence from Process 1
In baseline training, `EarlyStopping` monitors `val_accuracy`, and the validation set contains only 4 `MIT-BIH` records (`10,250` beats, of which only `170` are `S` beats = `1.7%`). Consequently, training can terminate at an early epoch due to the majority `N` beats. In Process 2, while keeping comparative results unchanged, the following two improvements are evaluated under a separate `--tag deploy` flag:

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

### 2.2 Offline vs. Firmware 50 Hz Filter Verification
The dataset's 4th-order zero-phase band-pass filter attenuates `50 Hz` mains noise by `-18.6 dB`, whereas the initial causal biquad achieved `-5.7 dB` (`g_notch` is already integrated into `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`):

1. Measure the frequency response (`0.5–40 Hz` and `50 Hz`) of the dataset filter versus the firmware filter using `src/evaluation/frequency_response.py`.
2. Verify `INT8` model accuracy by injecting `50 Hz` hum at varying amplitudes into `Test A` beats using `src/evaluation/mains_hum.py`.
3. If accuracy degrades noticeably, add `mains` (`50 Hz` and harmonics) augmentation to `src/models/augment.py` and retrain the `--tag deploy` model.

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

## Process 4 — 6-Class Rhythm Model (`--task rhythm`) and `LBBB/RBBB` (`--task beat7`)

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

- **Database Shortcut Mitigation:** Because `80%` of `AFIB` originates from `AFDB` and `89%` of `AFL` originates from `Chapman`, **Leave-One-Database-Out** cross-database evaluation is mandatory in addition to `patient_id` splitting.
- **Duplicates and Granularity:** Account for `43` discordant duplicate pairs in `Chapman` (`AFIB` vs `AFL`) and the distinction between `AFDB`/`MIT-BIH` (segment-level) versus the remaining databases (`10 s` record-level).

### 4.2 Implemented Sub-Stages (4a – 4c)

1. **4a — Balanced Rhythm Dataset (`data/.cache/colab/master_rhythm.npz`, also supported at `data/processed/master_rhythm.npz`):** Constructed via `src/data/slim_master.py --rhythm` containing `546,348` rows (`360 Hz`, `360`-sample beat + `4` RR features, with `has_context`) in 20-beat blocks across 6 rhythm classes (`SR, AFIB, AFL, BRADY, TACHY, OTHER`) and included in the Colab bundle.
2. **4b — `--task rhythm` Training Across 13 Models and Recording-Averaged Prediction:** Both Neural (`train_common_nn.py --task rhythm`) and Classical (`train_common_classical.py --task rhythm`) pipelines train 6-class rhythm models (`models/rhythm_models/`) using the same `1..10kd` architectures; during inference, the final rhythm is determined by averaging probabilities across all beats in a recording (`live_analyze.py` and `optimize_models.py`).
3. **4c — `LBBB`, `RBBB`, `Fusion (F)`, and `Paced (Q)` via `--task beat7`:** Instead of a separate strip model, `src/models/common_data.py` partitions `MIT-BIH` paced/LBBB records (`BEAT7_FIT_RECORDS = ("mitdb:102", "mitdb:104")`, `BEAT7_VAL_RECORDS = ("mitdb:107", "mitdb:207")`, `BEAT7_TEST_RECORDS = ("mitdb:217",)` alongside existing `DS1/DS2` `L/R/F`) into `fit/val/test` by patient to train the 7-class `beat7` (`N, L, R, S, V, F, Q`) models (and can be further expanded in the future with record-level `PTB-XL/Chapman/CPSC` `LBBB 1,012` / `RBBB 3,047` data).

---

## Next Deployment and Validation Areas

- **On-Device Hardware Evaluation:** Flash the selected `model.h` onto `ESP32-S3` and measure real-time Inference Latency (`ms/beat`), SRAM/Flash Footprint, and Power Consumption (`mW`).
- **Clinical Reference Testing:** Validate offline and on-device model performance on recordings collected from `Bionet CardioTouch 3000` (`machine/data-collection/`).
- **Future Extensions:** `WPW`, `1AVB`, and `ST-T` changes (`MAX30003 @ 0.05 Hz` mode).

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
      <td style="text-align: left;">Check <code>V1_COUNTS</code> in <code>src/models/common_data.py</code> and the <code>class weights:</code> log; run <code>python tests/test_common_models.py</code> and <code>test_common_format.py</code> and retrain</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>after</code> (<code>INT8</code>) missing or errored in result JSON</td>
      <td style="text-align: left;">Execute <code>python -I src/models/train_common_nn.py --quantize --bench --models &lt;model&gt;</code> or <code>python tools/optimize_models.py</code></td>
    </tr>
    <tr>
      <td style="text-align: left;">Training or Colab session disconnected mid-run</td>
      <td style="text-align: left;">Re-run the same command while preserving the <code>live/</code> directory or completed JSON files to resume training from the remaining models</td>
    </tr>
  </tbody>
</table>
