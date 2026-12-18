# Guide to Downloading Models from Colab/Drive, Local Integration, and Viewing Web Reports

*Complete workflow for downloading trained models from Google Colab or Google Drive, storing each model's weights and `.json` results together in the project's `models/trained_models/` and `models/rhythm_models/` directories, and operating the 3-tab model dashboard ([website/models.html](../website/models.html)) and 3-layer live ECG analyzer ([website/index.html](../website/index.html)).*

---

## Overall Flow

`Download .zip or live-*.zip from Colab / Drive` → `Save to CardioEdgeAI/ or ~/Downloads/` → `tools/colab_takeback.sh (merge trained_models/ + rhythm_models/, measure local CPU latency, export optimized_models/ and web data)` → `tools/launch_web.sh` → `http://localhost:8080/models.html` and `http://localhost:8080/`

---

## Step 1: Download Trained Models from Colab / Google Drive

Once training finishes, the monitor cell displays **`ALL DONE`** (or **`PAUSED AT`** if a session cap was set) and **`DEPLOY DONE`** / **`DEPLOY SKIPPED`**, and creates archives according to the selected `TASK`:

- Under default **`beat7+rhythm`** (or `all`) runs, task-prefixed Zips:
  - `cardio_results_beat7_plain.zip`, `cardio_results_beat7_aug.zip`
  - `cardio_results_rhythm_plain.zip`, `cardio_results_rhythm_aug.zip`
  - `cardio_results_<task>_deploy.zip` when `RUN_DEPLOY=True`
- Under single-task runs (e.g., `beat` or `beat7` only): `cardio_results_plain.zip`, `cardio_results_aug.zip`, `cardio_results_deploy.zip`
- **Live Backup (`live/`):** `My Drive/cardio_colab/live/` is updated after every model; even if a session stops midway, the entire `live/` folder can be downloaded as **`live-*.zip`** and used.

### Two Download Channels
1. **From Google Drive:** `My Drive/cardio_colab/` should be opened in a browser to download the required `.zip` archives (or the `live/` folder) directly.
2. **Directly from Google Colab (when Drive is not mounted):** In Colab's left **Files** panel, **`⋮` → Download** should be selected next to each `.zip` file inside `/content/`.

---

## Step 2: Contents of Downloaded Zip Files

Inside every `.zip` or `live-*.zip` file, files are organized by task and model type:

| Model Type & Task | Model Weights / Binary Files (Inside Archive) | Metrics & Report Files |
|---|---|---|
| **Neural (`beat` / `beat7`: `5..10kd`)** | `model.keras`, `model.weights.h5`, `float32.tflite`, `int8.tflite` (`models/trained_models/[beat7/aug/beat7_aug/deploy*]/<key>/`) | `<key>[_<tag>].json` in the same folder (Accuracy, Macro-F1, `N/S/V` or `N/L/R/S/V/F/Q` P/R/F1, `patient_counts`, Confusion Matrix, Size, Arena, Latency) |
| **Classical (`beat` / `beat7`: `1..4r`)** | `model.joblib` (and `model_small.joblib` for `2`) — `models/trained_models/[<tag>/]<key>/` | `<key>[_<tag>].json` in the same folder (`float64` library and simulated `int8` C-port scores and size) |
| **Rhythm (`--task rhythm`: `1..10kd`)** | `.keras` / `.weights.h5` / `.tflite` or `.joblib` (`models/rhythm_models/[aug/deploy*]/<key>/`) | `rhythm_<key>[_<tag>].json` in the same folder (`4` classes: `SR, AFIB, AFL, OTHER` orthogonal to Brady/Tachy Rate Engine) |

---

## Step 3: Unpack and Integrate into Local Directory (`tools/colab_takeback.sh`)

1. The downloaded `.zip` or `live-*.zip` archives should be placed in `~/Downloads/` on the local computer (or copied to the `CardioEdgeAI/` root).
2. Without manually extracting the archives, the following command should be executed from the `CardioEdgeAI/` root:
   ```bash
   cd CardioEdgeAI
   ./tools/colab_takeback.sh
   ```
   *(Note: If a specific archive is to be processed, `./tools/colab_takeback.sh ~/Downloads/live-*.zip` or `cardio_results_beat7_plain.zip` should be specified.)*

### What `colab_takeback.sh` Performs
- Unpacks all matching `cardio_results_*.zip` or `live-*.zip` files found in `./` and `~/Downloads/` into their proper locations.
- Re-runs **INT8 verification and Latency (`ms/beat`)** measurement on the local computer's own CPU for Neural models (so reports reflect local hardware values rather than Colab CPU values).
- Stores `beat`/`beat7` models in **`models/trained_models/[<tag>/]<key>/`** and `rhythm` models in **`models/rhythm_models/[<tag>/]<key>/`** (weights + JSON together).
- Automatically executes `tools/optimize_models.py` and `tools/export_web_models.py` to update `models/optimized_models/` and website data (`website/data/models.json` and `website/js/models-data.js`).

---

## Step 4: View Model Benchmarks (`models.html`) and Live Analyzer (`index.html`) on the Website

The website consists of two distinct yet interconnected pages:
1. **[website/models.html](../website/models.html) (Trained Models Benchmark Lab):** Displays exclusively real data from `models/trained_models/`, `models/rhythm_models/`, and `models/optimized_models/` (with no demo or static rows).
2. **[website/index.html](../website/index.html) (Live ECG Analyzer):** Upon uploading any ECG recording (`.csv`, `.txt`, `.dat+.hea`, `.mat`, `.edf`, `.wav`, `.zip`), `src/evaluation/live_analyze.py` and `website/js/app.js` run all trained `float32` and `INT8` models concurrently across 3 layers (**Beat** + **6-Class Rhythm** + **Pattern Rules**: `VT`, `Bigeminy/Couplet`, `Sinus Pause`, `PAC Run / SVT`) to display comparative results and a complete signal report.

### Launching the Website

```bash
cd CardioEdgeAI
./tools/launch_web.sh
```

Subsequently, the following URLs should be opened in a browser:
- **Trained & Optimized Models Lab:** `http://localhost:8080/models.html`
- **Live ECG File Analyzer:** `http://localhost:8080/index.html`

### Contents of the 3 Tabs in `website/models.html`

| Tab | Key Features & Comparisons |
|---|---|
| **Trained Models** | • **Top Filters:** `Run variant`, `Test set` (`Test A..D`), `Optimization stage` (`After INT8/C-port` vs. `Before float32/float64`)<br>• **KPI Summary Cards & `Macro-F1` Bar Chart:** Real trained runs, highest `Macro-F1`, smallest Edge size (`KB`), and fastest Latency (`ms`)<br>• **Comparison Table & Detail Cards:** `Accuracy`, `Macro-F1`, per-class P/R/F1, Confusion Matrix, training metadata, TFLite operators, saved file list, and CSV export |
| **Optimized Models (ESP32-S3)** | • `Before → After` size, Compression Ratio, `Acc (After)`, `Macro-F1 (Before → After)`, `Δ F1`, Latency, `Arena / RAM`, `ESP32_READY / PC_ONLY` verdict, and exported `.h` / `.tflite` file paths + CSV export for `Full-INT8` and `C-port` models stored in `models/optimized_models/` |
| **Comparison (Trained vs Optimized)** | • Side-by-side bar charts, comparison matrix, and CSV export contrasting **Unoptimized (`float32/float64`) vs. Optimized (`INT8/C-port`)** Size, `Macro-F1`, Latency, and Accuracy for every model |

---

## Essential Checks and Additional Commands

To refresh the optimization summary (`models/optimized_models/reports/optimization_summary.json`), web exports, or an optional Markdown benchmark report after integrating new models, the following commands should be executed:

```bash
.venv/bin/python tools/optimize_models.py
.venv/bin/python tools/export_web_models.py
.venv/bin/python -I src/evaluation/common_report.py --out /tmp/common_models.md
```
