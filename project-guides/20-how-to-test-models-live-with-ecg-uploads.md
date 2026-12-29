# Guide to Live ECG File Testing on the Website Using Trained Models

*Complete technical guide for uploading ECG files directly on the website ([website/index.html](../website/index.html)) using trained and optimized models (`models/trained_models/`, `models/rhythm_models/`, and `models/optimized_models/`), executing 3-layer live signal analysis (**Beat** `beat`/`beat7` + **4-Class Rhythm** + **Pattern Rules**), automatically comparing all models (`float32` vs. `INT8`), and downloading printable / PNG reports.*

---

## 1. Overall Workflow

`./tools/launch_web.sh` → `http://localhost:8080/index.html` → `Upload ECG File` → `POST /api/analyze (360 Hz Resample + 0.5–40 Hz Bandpass + R-Peak + 3-Layer: Beat + Rhythm + Pattern Rules)` → `Live Waveform, Beat/Rhythm/Pattern Results, All-Model float32 vs INT8 Comparison & Print/PNG Download`

---

## 2. Steps to Launch the Web Server and Run Tests

### Step 1: Start the Live Inference Server
The following command should be executed from the project root directory:

```bash
cd CardioEdgeAI
./tools/launch_web.sh
```

This command first updates the website model data using `optimize_models.py` and `export_web_models.py`, and then launches [tools/web_server.py](../tools/web_server.py) (`GET /api/models`, `POST /api/analyze`).

Subsequently, the following URLs should be opened in a browser:
- **Live ECG File Analyzer and Report Page:** `http://localhost:8080/index.html`
- **Trained & Optimized Model Benchmarks (3-Tab Lab):** `http://localhost:8080/models.html`

> **Important:** Opening `file:///.../website/index.html` directly from the file manager will not connect the browser to the Python backend `/api/analyze`. For live file inference, the server must be started via `./tools/launch_web.sh`, and `http://localhost:8080/index.html` should be accessed.

---

### Step 2: File Upload and 3-Layer Analysis

An ECG file should be uploaded directly in the **Upload ECG recording** panel on [website/index.html](../website/index.html); accordingly, every trained model is executed simultaneously with no extra sample-selection step and without manual model selection:

1. **File Selection (`Dropzone` or `browse files`):**
   - **For WFDB files:** Both `.dat` and `.hea` (or `.mat` and `.hea`) should be selected **together** (`Ctrl + Click`) for upload, or placed inside a single `.zip` archive.
   - **For single files:** A single `.csv`, `.txt`, `.edf`, `.wav`, or `.mat` file is sufficient. *(Note: Uploading `.scp` / `.ecg` binaries prompts instructions to convert them to `CSV` or `WFDB` before uploading.)*
2. **Recording info (Optional):**
   - `Patient ID`, `Age`, `Sex`, and if needed `Sample rate Fs (Hz)` (`auto` default — automatically determined from `.hea`, `.edf`, `.wav`, or 2-column CSV). *(Note: if `Age < 12` is entered, the analyzer appends a pediatric heart-rate threshold notice because the `< 60 / > 100 BPM` rules reflect adult resting limits.)*
3. **Analyze ECG (All Models) and Reset:**
   - Selecting **Analyze ECG (All Models)** executes **all trained models on disk (`models/trained_models/` and `models/rhythm_models/`)** using `NeuroKit2` R-peak detection + signal-quality/short-clip (`< 10 s`) checks and displays analysis across 3 layers:
     - **Beat Layer:** `beat` (`N, S, V`) and/or `beat7` (`N, L [LBBB], R [RBBB], S, V, F, Q`)
     - **Rhythm Layer (`4` classes + Rate Engine):** `SR, AFIB, AFL, OTHER` (prioritizing multi-beat sequence models `9/10` averaged across the recording) plus independent `Bradycardia (< 60 BPM)` / `Tachycardia (> 100 BPM)` Rate Engine
     - **Pattern Rules (`0 KB` ML):** `Ventricular Tachycardia (VT)` (`3+` consecutive `V`), `Bigeminy / Couplet` (`N-V-N-V` or `2+` consecutive `V`), `Sinus Pause / Arrest` (`RR > 2.0 s`), and `PAC Run / SVT Trigger` (`3+` consecutive `S`)
   - Simultaneously, **`Unoptimized (float32)` vs. `Optimized (INT8)`** results for every model are displayed along with `Macro`/`Per-Class` beat distributions, confidence, `ms/beat`, size (`KB`), and `f32 vs INT8 Match %`.
   - Selecting **Reset** (or **New analysis**) clears previous results at any time (while the 3-tab `models.html` page is dedicated to benchmark comparisons).
4. The full waveform should be inspected under **Signal & beats** and **Analysis report**, and **ECG printout report** → **Download PNG** or **Print** can be used to save the report.

---

## 3. Accepted File Formats and Data Structure

The server's [live_analyze.py](../src/evaluation/live_analyze.py) parses uploaded files according to the following formats and rules:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Format</th>
      <th style="text-align: left;">Upload Method</th>
      <th style="text-align: left;">Internal Data Structure &amp; Sample Rate (Fs) Rules</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>WFDB (<code>.dat + .hea</code>)</strong></td>
      <td style="text-align: left;">Select <code>.dat</code> and <code>.hea</code> together (or <code>.zip</code>)</td>
      <td style="text-align: left;">Standard PhysioNet binary signal and header. Automatically extracts <code>Fs</code> from header and selects lead in order: <code>MLII</code>, then <code>II</code> / <code>ML2</code> / <code>ECG</code> / <code>V5</code>, or channel <code>0</code>.</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>WFDB-MAT (<code>.mat + .hea</code>)</strong></td>
      <td style="text-align: left;">Select <code>.mat</code> and <code>.hea</code> together (or <code>.zip</code>)</td>
      <td style="text-align: left;">For CPSC 2018, Chapman, Challenge 2017, etc. Presence of <code>.hea</code> automatically provides exact <code>300 Hz</code> or <code>500 Hz</code> rate and lead scaling.</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Standalone <code>.mat</code></strong></td>
      <td style="text-align: left;">A single <code>.mat</code> file</td>
      <td style="text-align: left;">MATLAB struct (<code>ECG.data</code>) or 1D/2D numeric array (length <code>&gt;= 100</code>). Assumes <code>Lead II</code> and <code>500 Hz</code> for 12-lead arrays; if the sampling rate differs, <code>Fs (Hz)</code> should be specified in the UI.</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.csv</code> / <code>.txt</code></strong></td>
      <td style="text-align: left;">A single <code>.csv</code> or <code>.txt</code> file</td>
      <td style="text-align: left;">• <strong>2 columns (<code>time_s, mV</code>):</strong> Comma, semicolon, tab, or space-separated (skips text headers); <code>Fs</code> is derived from the time column (seconds).<br>• <strong>1 column (mV only) or sample index:</strong> Defaults to <code>360 Hz</code> unless specified in the UI <code>Fs (Hz)</code> input box.</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.edf</code> (European Data Format)</strong></td>
      <td style="text-align: left;">A single <code>.edf</code> file</td>
      <td style="text-align: left;">Standard EDF/EDF+ binary; reads <code>Fs</code> and calibration (<code>phys_min/max</code>) from header (automatically converts <code>µV</code> to <code>mV</code>).</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.wav</code></strong></td>
      <td style="text-align: left;">A single <code>.wav</code> file</td>
      <td style="text-align: left;">Single/multi-channel PCM audio; uses channel <code>0</code> and the sampling rate from the file header.</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.zip</code></strong></td>
      <td style="text-align: left;">A single <code>.zip</code> archive</td>
      <td style="text-align: left;">Can contain any of the above formats or <code>.dat/.mat + .hea</code> pairs (locates files by filename even inside nested folders).</td>
    </tr>
  </tbody>
</table>

### Minimum Requirements for Uploaded Data
- Recording duration must be at least **`1.5` seconds**, and the signal must contain at least **`2` R-peaks** and one complete beat window (`R-0.4s` to `R+0.6s`, i.e., `360` samples @ `360 Hz`).
- Maximum upload file size limit is `16 MB` (raised from `128 MB` — each analysis runs real TF inference, so the cap plus a 2-slot concurrency gate keep the demo server memory-safe; increase only behind a reverse proxy).
- During processing, the server automatically resamples the signal to `360 Hz`, applies a `0.5–40 Hz` bandpass filter, and performs full-recording Z-score normalization—so raw voltages (`mV` or `µV`) can be supplied directly.

---

## 4. Compatibility Across the Nine Supported Datasets

**ECG recordings from all 9 datasets are supported in live testing** (verified with actual files from each dataset). The required file combinations and 2 expected exceptions are listed below:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">Dataset &amp; Folder</th>
      <th style="text-align: left;">Required Paired / Archive Files</th>
      <th style="text-align: left;">Operational Status &amp; Verified Examples</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>1</strong></td>
      <td style="text-align: left;"><strong>MIT-BIH Arrhythmia</strong><br><code>data/raw/mitdb/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>360 Hz, MLII</code>) — e.g., <code>100</code> (NSR) or <code>200</code> (PVC).</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>2</strong></td>
      <td style="text-align: left;"><strong>PTB-XL</strong><br><code>data/raw/ptbxl/records100/</code> or <code>records500/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>100 / 500 Hz</code>, <code>Lead II</code> from 12-lead) — e.g., <code>08037_hr</code>.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>3</strong></td>
      <td style="text-align: left;"><strong>MIT-BIH AFDB</strong><br><code>data/raw/afdb/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>Functional</strong> (<code>250 Hz, ECG1</code>, e.g., <code>04015</code>). <em>Note: Records <code>00735</code> and <code>03665</code> lack <code>.dat</code> files in the original PhysioNet archive; all other <code>.dat</code> records work.</em></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>4</strong></td>
      <td style="text-align: left;"><strong>Chapman-Shaoxing</strong><br><code>data/raw/chapman/WFDBRecords/...</code></td>
      <td style="text-align: left;"><code>JS*.mat</code> + <code>JS*.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>500 Hz, Lead II</code>) — e.g., <code>JS00001</code>.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>5</strong></td>
      <td style="text-align: left;"><strong>SVDB (Supraventricular)</strong><br><code>data/raw/svdb/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>128 Hz → 360 Hz</code>) — e.g., <code>800</code>.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>6</strong></td>
      <td style="text-align: left;"><strong>INCART (St. Petersburg)</strong><br><code>data/raw/incartdb/</code></td>
      <td style="text-align: left;"><code>I*.dat</code> + <code>I*.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>257 Hz, Lead II</code>) — e.g., <code>I01</code>.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>7</strong></td>
      <td style="text-align: left;"><strong>CPSC 2018</strong><br><code>data/raw/cpsc2018/Training_WFDB/</code></td>
      <td style="text-align: left;"><code>A*.mat</code> + <code>A*.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>500 Hz, Lead II</code>) — e.g., <code>A0001</code>.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>8</strong></td>
      <td style="text-align: left;"><strong>PhysioNet Challenge 2017</strong><br><code>data/raw/challenge2017/training2017/</code></td>
      <td style="text-align: left;"><code>A*.mat</code> + <code>A*.hea</code></td>
      <td style="text-align: left;"><strong>Fully functional</strong> (<code>300 Hz, ECG</code>) — e.g., <code>A00001</code>. <em>(If uploading <code>.mat</code> alone, <code>Fs = 300</code> should be specified in the UI.)</em></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>9</strong></td>
      <td style="text-align: left;"><strong>NSTDB (Noise Stress Test)</strong><br><code>data/raw/nstdb/</code></td>
      <td style="text-align: left;"><code>118e*.dat/.hea</code> or <code>119e*.dat/.hea</code></td>
      <td style="text-align: left;"><strong>Functional on noisy ECG recordings</strong> (<code>360 Hz, MLII</code>, e.g., <code>118e00</code>). <em>Exception: <code>bw</code>, <code>em</code>, and <code>ma</code> files contain pure noise only (no ECG beats)—hence they will not yield heartbeat reports.</em></td>
    </tr>
  </tbody>
</table>

---

## 5. Command-Line (CLI) File Testing and Automated Tests

To test a `.csv`/`.txt`/`.wav` file directly from the command line without a web browser, the following command should be executed:

```bash
.venv/bin/python -I src/data/cardiotouch.py --file path/to/recording.csv
```

*(The same script loads the latest INT8 model from `models/optimized_models/` or `models/trained_models/`.)*

To verify the entire live inference and watch-folder pipeline together, the automated test suite should be executed:

```bash
.venv/bin/python -I tests/test_live_pipeline.py
```

---

## 6. Tier 1 Live Post-Processing Guardrails & 150-Record Benchmark

`src/evaluation/live_analyze.py` applies five runtime safety rules on top of the Phase 2 models (`7__phase2` + `rhythm_9__phase2`, float32 default) to suppress false positives:
- **Tighter QRS width estimator (`_estimate_qrs_ms`):** `15%` peak crossing (`±47 ms @ 35%`); `Wide QRS` (`≥ 130 ms`) is capped at `52.0` as a secondary conduction note so it does not hijack `NSR`, `AFIB`, `VT`, `PAC`, or `PVC`.
- **VT rate / confidence / SQI gating:** requires `≥ 100 bpm` (or `≥ 5` clean high-confidence beats), `mean_conf ≥ 0.65`, and clean waveform; slow `< 100 bpm` V runs reclassify as PVC/AIVR.
- **Clinical `PAC`/`PVC` burden threshold:** `≥ 2%` with `≥ 5` beats surfaces as detected (`score ≥ 48.0`).
- **12-feature `CNN + RR + P-wave` AFib fusion** wired into the top headline selector, plus **recording-level SQI damping** (`_assess_signal_quality()` when `SQI < 0.45`).

**Measured on 150 random records (`9` training DBs × `10` + `6` external DBs × `10`):** exact match improved **`69/134 (51.5%) → 89/133 (66.9%)`** (`+20 MATCH, -13 MISMATCH`), with `svdb` `4→10/10`, `nsrdb` `7→10/10`, `edb` `1→5/10`, `VT` headlines `30→13`, and `Wide QRS` hijacks `25→0`. Full breakdown and the remaining `ltafdb` `fusion_afib` trade-off are documented in [Guide 32](32-technical-risks-and-mitigations-summary.md).
