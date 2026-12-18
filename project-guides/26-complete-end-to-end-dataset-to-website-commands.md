# End-to-End Pipeline Command Guide: Common Dataset Setup to Website Dashboard

*Complete step-by-step command reference for running the CardioEdgeAI pipeline from `data/raw/` common-format preprocessing, dataset verification, model training (`beat` / `beat7` / `rhythm`), INT8 optimization & TFLite Micro arena measurement, all the way to exporting data into `website/` and launching the live ECG dashboard.*

> **Prerequisite:** All commands should be executed from the repository root (`CardioEdgeAI/`) with the virtual environment active (or by invoking `.venv/bin/python` directly). Raw-data scripts use the `-I` isolated flag so local path imports remain deterministic.

---

## Quick Overview (5 Stages)

| Stage | Goal | Main Output | One-Command Shortcut | Full Technical Details |
|---|---|---|---|---|
| **1. Common Dataset** | Convert 9 raw databases to uniform `360 Hz` windows & build slim training files | `master_common.npz`, `master_train.npz`, `master_rhythm.npz`, `nstdb_*.npz` | `bash tools/build_common_all.sh` | [`09` Common Format](09-how-common-dataset-preprocessing-works.md) · [`10` Side Effects](10-dataset-side-effects-and-mitigations.md) · [`11` Imbalance & Domain Shifts](11-dataset-imbalance-domain-shifts-and-training-issues.md) · [`07` Datasets](07-all-9-ecg-datasets-explained.md) · [`08` Raw Files](08-how-to-read-raw-ecg-files-and-labels.md) · [`data/raw/README.md`](../data/raw/README.md) |
| **2. Audit & Validation** | Verify integrity, split disjointness, raw sample match & unit rules | `ALL CHECKS PASSED`, `audit_all_records.json` | Included in `build_common_all.sh` | [`09` Sections 5 & 7](09-how-common-dataset-preprocessing-works.md#5-step-4--data-verification-and-audit-suite) · [`data/README.md`](../data/README.md) |
| **3. Model Training** | Train 13 models across `beat`, `beat7`, and `rhythm` (Plain & Augmented) | `models/trained_models/`, `models/rhythm_models/` | `tools/colab_bundle.sh` + Colab / `tools/train_common_all.sh` | [`13` Training & Deployment](13-how-training-evaluation-and-deployment-work.md) · [`12` Models](12-all-models-and-architectures-compared.md) · [`14` Colab](14-how-to-train-models-on-google-colab.md) · [`15` Drive Sync](15-how-laptop-drive-and-colab-sync-works.md) · [`16` Toggles](16-colab-notebook-cells-and-toggles-guide.md) |
| **4. INT8 Optimization** | Quantize to `INT8`, measure TFLM RAM arena, generate C headers & reports | `models/optimized_models/` | `.venv/bin/python -I tools/optimize_models.py` | [`18` INT8 & TFLM](18-how-int8-quantization-and-esp32-headers-work.md) · [`13` Evaluation](13-how-training-evaluation-and-deployment-work.md) · [`models/README.md`](../models/README.md) |
| **5. Website Sync & Launch** | Populate `website/` benchmarks & open live 3-layer ECG upload analyzer | `website/data/models.json`, `website/js/models-data.js`, `localhost:8080` | `bash tools/launch_web.sh` | [`17` Web Reports](17-how-to-download-results-and-view-web-reports.md) · [`19` Benchmarks & Arrhythmia](19-how-website-shows-benchmarks-and-all-arrhythmia-reports.md) · [`20` Live Upload Testing](20-how-to-test-models-live-with-ecg-uploads.md) · [`website/README.md`](../website/README.md) |

> **Full Architecture Map:** Conceptual end-to-end relationships across hardware, source code, models, and web interfaces are documented in [`00-how-the-whole-project-works.md`](00-how-the-whole-project-works.md) and [`src/README.md`](../src/README.md).

---

## Stage 1 — Building the Common Dataset (`data/raw/` → `data/processed/`)

> **Reference Documentation:** Full specifications for resampling, `0.5–40 Hz` filtering, R-peak detection, Z-score normalization, the labeling schema, and `build_master.py` are provided in [`09-how-common-dataset-preprocessing-works.md`](09-how-common-dataset-preprocessing-works.md); raw databases and labels are detailed in [`07-all-9-ecg-datasets-explained.md`](07-all-9-ecg-datasets-explained.md) and [`08-how-to-read-raw-ecg-files-and-labels.md`](08-how-to-read-raw-ecg-files-and-labels.md); directory layouts are documented in [`data/raw/README.md`](../data/raw/README.md) and [`data/README.md`](../data/README.md).

### Option A: Single-Command Automated Build (Recommended)

```bash
# If archives (.zip) in data/raw/ are NOT extracted yet:
bash tools/build_common_all.sh --extract

# If raw folders already exist inside data/raw/:
bash tools/build_common_all.sh

# Optional flags:
bash tools/build_common_all.sh --workers 2       # Reduce parallel workers if RAM is tight
bash tools/build_common_all.sh --full-audit      # Also run full 2.87M-window reconstruction audit
bash tools/build_common_all.sh --force           # Re-convert every shard from scratch
```

### Option B: Step-by-Step Commands

#### Step 1.1 — Extract Raw Database Archives
Unpacks nested folders and verifies raw directory structure inside `data/raw/<name>/`:
```bash
.venv/bin/python -I src/data/extract_archives.py
# Or extract a single database:
.venv/bin/python -I src/data/extract_archives.py --only svdb
```

#### Step 1.2 — Convert All 8 Beat/Rhythm Databases to Common Format (`360 Hz`, `0.5–40 Hz`, `360` Samples)
Writes resumable per-record shards to `data/.cache/common/<name>/`:
```bash
.venv/bin/python -I src/data/convert_mitdb.py --workers 4
.venv/bin/python -I src/data/convert_svdb.py --workers 4
.venv/bin/python -I src/data/convert_incartdb.py --workers 4
.venv/bin/python -I src/data/convert_ptbxl.py --workers 4
.venv/bin/python -I src/data/convert_chapman.py --workers 4
.venv/bin/python -I src/data/convert_cpsc2018.py --workers 4
.venv/bin/python -I src/data/convert_challenge2017.py --workers 4
.venv/bin/python -I src/data/convert_afdb.py
```

#### Step 1.3 — Build NSTDB Noise Bank and SNR Stress Benchmark
```bash
.venv/bin/python -I src/data/convert_nstdb.py
```
Outputs:
- `data/processed/nstdb_noise.npz` (`bw`, `ma`, `em` noise recordings for training augmentation)
- `data/processed/nstdb_stress.npz` (`118`/`119` SNR stress beats from `-6 dB` to `24 dB`)

#### Step 1.4 — Assemble Master Dataset & Reconcile Duplicate Recordings
```bash
.venv/bin/python -I src/data/build_master.py
.venv/bin/python -I src/data/duplicates.py
```
Outputs `data/processed/master_common.npz` (`2,868,545` beats across `8` databases) and its fast memory-mapped array `data/.cache/common/master_X.npy`.

#### Step 1.5 — Build Slim Task Datasets (`beat`/`beat7` & `rhythm`)
```bash
# Builds BOTH data/.cache/colab/master_train.npz and data/.cache/colab/master_rhythm.npz:
.venv/bin/python -I src/data/slim_master.py --all

# Optional local copy in data/processed/ for offline rhythm runs:
.venv/bin/python -I src/data/slim_master.py --rhythm --rhythm-out data/processed/master_rhythm.npz
```

---

## Stage 2 — Dataset Validation, Independent Audit & Unit Tests

> **Reference Documentation:** **Section 5** of [`09-how-common-dataset-preprocessing-works.md`](09-how-common-dataset-preprocessing-works.md) details each of the 20 validation checks, independent raw-file audits, cross-dataset sanity checks, and `audit_all_records.py` verification.

If the dataset is rebuilt or modified, careful attention must be paid to verification integrity: model training must **not** be initiated until these checks pass cleanly:

```bash
# 1. Internal schema, split disjointness, RR bounds & label consistency (20 checks):
.venv/bin/python -I src/data/validate_master.py

# 2. Independent raw-file verification (without importing converter code):
.venv/bin/python -I src/data/audit_master.py

# 3. Common-format unit tests (15 tests, no raw files required):
.venv/bin/python -I tests/test_common_format.py

# 4. (Optional) Full sample-by-sample reconstruction of all 2,868,545 windows:
.venv/bin/python -I src/data/audit_all_records.py
```

---

## Stage 3 — Model Training (`beat`, `beat7`, and `rhythm`)

> **Reference Documentation:** Model architectures, `--augment all,shift`, `--stop-on macro_f1`, and `beat`/`beat7`/`rhythm` design are documented in [`13-how-training-evaluation-and-deployment-work.md`](13-how-training-evaluation-and-deployment-work.md), [`12-all-models-and-architectures-compared.md`](12-all-models-and-architectures-compared.md), and [`06-beat-beat7-rhythm-and-arrhythmia-detection-guide.md`](06-beat-beat7-rhythm-and-arrhythmia-detection-guide.md); Colab execution details are provided in [`14-how-to-train-models-on-google-colab.md`](14-how-to-train-models-on-google-colab.md), [`15-how-laptop-drive-and-colab-sync-works.md`](15-how-laptop-drive-and-colab-sync-works.md), and [`16-colab-notebook-cells-and-toggles-guide.md`](16-colab-notebook-cells-and-toggles-guide.md).

### Option A: Google Colab GPU Training (Recommended for All 13 Models)

1. **Create the Colab upload bundle (`~1.4 GB` in `data/.cache/colab/`):**
   ```bash
   bash tools/colab_bundle.sh
   # --rebuild should be passed if master_common.npz was regenerated:
   bash tools/colab_bundle.sh --rebuild
   ```
2. **Upload & Train:** `data/.cache/colab/` should be uploaded to Google Drive as `My Drive/cardio_colab/`, [`notebooks/Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb) opened on a **T4 GPU** runtime, `TASK` (`"beat7+rhythm"` or `"all"`) configured, and all cells executed (Colab trains with `--stop-on macro_f1` and `--augment all,shift`, syncing each completed model to Drive `live/`).
3. **Pull Results Back to Laptop (automatically re-times on CPU, optimizes & updates website data):**
   ```bash
   bash tools/colab_takeback.sh ~/Downloads/cardio_results_plain.zip
   bash tools/colab_takeback.sh ~/Downloads/cardio_results_aug.zip --tag aug
   # Or directly from Google Drive live snapshot zip:
   bash tools/colab_takeback.sh ~/Downloads/live-*.zip
   ```

### Option B: Local Laptop/GPU Training

```bash
# 3-class beat / 7-class beat7 / 4-class rhythm (Plain):
bash tools/train_common_all.sh --task beat7

# Augmented run (NSTDB noise + 128 Hz rate + polarity flip + ±6-sample SVDB shift):
bash tools/train_common_all.sh --task beat7 --augment all,shift --tag aug
bash tools/train_common_all.sh --task rhythm --augment all,shift --tag aug

# Model & task unit tests should be run after any model code edits:
.venv/bin/python tests/test_common_models.py
.venv/bin/python tests/test_common_tasks.py
```

---

## Stage 4 — Evaluation, INT8 Optimization & TFLM Arena Check

> **Reference Documentation:** Full-integer `INT8` quantization, `.h` C-header export, and TFLite Micro RAM Arena measurement are explained in [`18-how-int8-quantization-and-esp32-headers-work.md`](18-how-int8-quantization-and-esp32-headers-work.md); robustness and Test C evaluation are covered in [`13-how-training-evaluation-and-deployment-work.md`](13-how-training-evaluation-and-deployment-work.md); generated folder structures are documented in [`models/README.md`](../models/README.md).

```bash
# 1. (First-time setup) Build TFLite Micro benchmark binary & measure real RAM arena:
bash tools/tflm_build.sh
.venv/bin/python src/evaluation/tflm_arena.py

# 2. Generate INT8 .tflite files, Arduino _model.h headers & optimization_summary.json:
.venv/bin/python -I tools/optimize_models.py

# 3. (Optional) Export robustness, per-database Test C & markdown summary reports:
.venv/bin/python -I src/evaluation/noise_robustness.py --tag aug
.venv/bin/python -I src/evaluation/test_c_by_database.py --tag aug
.venv/bin/python -I src/evaluation/common_report.py --out docs/common_report.md
```

---

## Stage 5 — Exporting Data to Website & Running the Web Dashboard

> **Reference Documentation:** Results takeback and report generation are covered in [`17-how-to-download-results-and-view-web-reports.md`](17-how-to-download-results-and-view-web-reports.md), benchmark rendering and 3-layer arrhythmia detection in [`19-how-website-shows-benchmarks-and-all-arrhythmia-reports.md`](19-how-website-shows-benchmarks-and-all-arrhythmia-reports.md), live ECG file upload testing in [`20-how-to-test-models-live-with-ecg-uploads.md`](20-how-to-test-models-live-with-ecg-uploads.md), and directory structure in [`website/README.md`](../website/README.md).

### Option A: Single-Command Refresh & Launch (Recommended)

Refreshes `models/optimized_models/`, updates `website/data/models.json` and `website/js/models-data.js`, and starts the live inference server on port `8080`:

```bash
bash tools/launch_web.sh
# Custom port:
WEB_PORT=8090 bash tools/launch_web.sh
```

### Option B: Step-by-Step Website Commands

```bash
# 1. Export all trained & optimized model metrics into website/data/models.json & website/js/models-data.js:
.venv/bin/python -I tools/export_web_models.py

# 2. Start the CardioEdgeAI local web & live-inference API server:
.venv/bin/python -I tools/web_server.py --port 8080
```

### Accessing the Website Interfaces
Once the server is active, the following endpoints are accessible via a browser:
- **Live ECG Upload & 3-Layer Arrhythmia Analyzer:** `http://localhost:8080/index.html`  
  Supports uploading `.dat`+`.hea`, `.mat`+`.hea`, `.csv`, `.mat`, `.edf`, `.txt`, `.wav`, or `.zip` ECG recordings to evaluate models live across **Software SQI + Rate Engine + Beat (`beat`/`beat7`) + Rhythm (`4`-class) + Pattern Rules (`VT`, `Bigeminy`, `Pause`, `SVT`, `Wide QRS`)**.
- **Model Benchmark & Optimization Dashboard:** `http://localhost:8080/models.html`  
  Compares all 13 trained models across Plain vs. Augmented runs, INT8 vs. Float32 deltas, Flash size, TFLite Micro RAM Arena, and ESP32 readiness.
