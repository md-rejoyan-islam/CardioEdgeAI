# Model Training and Result Retrieval Guide Using Google Drive and Google Colab

*End-to-end technical procedure for training 13 models (`beat`, `beat7`, and `rhythm`) in a Google Colab T4 GPU environment using the common dataset prepared on the local computer (`master_common.npz` → `master_train.npz` and `master_rhythm.npz`), downloading the results, and verifying latency and optimization on the local computer.*

---

## End-to-End Workflow Overview

`Create bundle on local computer (colab_bundle.sh)` → `Upload to Google Drive (My Drive/cardio_colab/)` → `Train on Colab T4 GPU (Train_Common_Colab.ipynb)` → `Download results or live/ Zip` → `Integrate on local computer, measure latency, and export web reports (colab_takeback.sh)`

---

## Step 1: Create the Upload Bundle from the Local Computer

The original `master_common.npz` file is `2.7 GB` (`2,868,545` beats). For fast training in the Colab environment, the `tools/colab_bundle.sh` script uses `src/data/slim_master.py` to prepare the required slimmed datasets (`master_train.npz` and `master_rhythm.npz`), the NSTDB noise bank, and the latest source code in a single directory.

The following command should be executed from the `CardioEdgeAI/` directory:

```bash
tools/colab_bundle.sh
# If the dataset needs to be rebuilt from scratch:
tools/colab_bundle.sh --rebuild
```

This command prepares the following **5 essential files** (along with the latest notebook copy) totaling **`~1.4 GB`** inside `data/.cache/colab/`:

| File | Size | Description |
|---|---|---|
| `master_train.npz` | `~771 MB` | Labeled `770,441` rows from `master_common.npz` (`N, S, V, F, Q` and `beat_sym` `L/R`) — for `beat` and `beat7` tasks |
| `master_rhythm.npz` | `~412 MB` | Balanced 20-beat blocks (`336,036` rows) across 4 rhythm classes (`SR, AFIB, AFL, OTHER`; discordant `Chapman` duplicates excluded) — for `rhythm` task |
| `code.zip` | `~293 KB` | Latest `src/`, `tools/`, `tests/`, `requirements.txt`, `README.md`, and `notebooks/Train_Common_Colab.ipynb` |
| `nstdb_noise.npz` | `~14 MB` | NSTDB noise bank for `--augment all,shift` mode |
| `nstdb_stress.npz` | `~54 MB` | NSTDB stress beats for robustness evaluation |

*Note: If any modifications are made to the source code or notebook, `tools/colab_bundle.sh` should be re-executed to update `code.zip` prior to uploading to Colab.*

---

## Step 2: Upload Files to Google Drive and Colab

### 2.1 Google Drive Method (Recommended)

1. A folder named **`cardio_colab`** should be created in the root directory of Google Drive (`My Drive/cardio_colab/`).
2. The **5 files** from `data/.cache/colab/` — **`code.zip`**, **`master_train.npz`**, **`master_rhythm.npz`**, **`nstdb_noise.npz`**, and **`nstdb_stress.npz`** — should be uploaded into the `My Drive/cardio_colab/` folder.
   *(If running only the single `beat` task, `master_rhythm.npz` is not required; however, all 5 files are mandatory for the default `beat7+rhythm` or `all` tasks.)*

### 2.2 Alternative Method (If Drive Mounting Fails)

If Colab fails to mount Google Drive due to browser security settings (`credential propagation was unsuccessful`), the 5 files can be uploaded directly using **Files → Upload to session storage** (`/content/`) on the left sidebar of Colab. Accordingly, when Drive is unavailable, the notebook's first loader cell is implemented to read the files automatically from `/content/`.

---

## Step 3: Notebook Setup and Training on Google Colab

1. **[notebooks/Train_Common_Colab.ipynb](../notebooks/Train_Common_Colab.ipynb)** from the repository should be uploaded or opened in Google Colab.
2. The desired task should be selected from **Cell 3 (`TASK`)** (default: **`beat7+rhythm`**; options: `"all"`, `"beat"`, `"beat7"`, `"rhythm"`).
3. **Cell 8 (`3a. Training Toggles`)** should be reviewed as required; accordingly, by default all 13 models (7 Neural: `6, 7, 8, 5, 10, 10kd, 9` and 6 Classical: `1, 4l, 3l, 3x, 4r, 2`) are enabled in both Plain and Augmented modes, while `RUN_DEPLOY` and `RUN_DEPLOY_NOAUG` are disabled as optional toggles. If long training runs are to be split across multiple sessions, `MAX_MODELS_PER_SESSION` should be configured accordingly.
4. From the menu, **Runtime → Change runtime type → T4 GPU** should be selected, followed by executing **Runtime → Run all**.

### Internal Stages of the Notebook

| Cell / Stage | Technical Operations | Verification Criteria |
|---|---|---|
| **Setup & Data Verification** | Install `wfdb`, `neurokit2`; unpack `code.zip`, verify data integrity via `sha256`, and restore prior `live/` results | `OK — the same file as on Drive`; `master_train.npz` and `master_rhythm.npz` loaded properly according to selected `TASK` |
| **Training Queue (`run.sh`)** | Run each task (`beat7`, `rhythm`, etc.) and each model in a separate process to keep Colab's `12.7 GB` RAM safe; flush via `save_live()` (`rsync` + `sync`) to Drive `live/` immediately after each model finishes | Prints `END ...` after each model and `ALL DONE` at completion (or `PAUSED AT` if session cap is set), and creates result Zips |
| **Deploy Queue (`deploy.sh`)** | When `RUN_DEPLOY` or `RUN_DEPLOY_NOAUG` is enabled, train `DEPLOY_MODELS` (`6, 7, 8`) in `--deploy` mode (`MIT-BIH + SVDB` validation and `val_macro_f1` early stopping) | Prints `DEPLOY DONE` (or `DEPLOY SKIPPED` if toggles are off) |
| **Monitor Cell (`Cell 11`)** | Displays key lines from `run.log` and `deploy.log` plus completed JSON results every 10 seconds; exits automatically once training and deployment finish | Stops automatically upon completion to avoid wasting idle GPU quota |

### Recovery Procedure After Session Disconnection

Every model (along with `trained_models/` or `rhythm_models/`, JSON files, and optimized artifacts) is saved to `My Drive/cardio_colab/live/` immediately upon completion. If the Colab runtime disconnects for any reason or pauses after reaching `MAX_MODELS_PER_SESSION`, running **Runtime → Connect → Run all** again skips already completed models and resumes strictly from the remaining models.

---

## Step 4: Download Trained Models and Results

Once training finishes, task-specific result Zip files and `live/` backups are generated in `My Drive/cardio_colab/` (or `/content/`) according to the selected `TASK`:

| Downloadable Zip / Folder | Saved Contents |
|---|---|
| **`cardio_results_beat7_plain.zip` / `aug.zip`** | Plain and Aug models (`models/trained_models/`) and JSON reports for `beat7` (`N, L, R, S, V, F, Q`) under the default `beat7+rhythm` (or `all`) run |
| **`cardio_results_rhythm_plain.zip` / `aug.zip`** | Plain and Aug models (`models/rhythm_models/`) and `rhythm_*.json` reports for `rhythm` (`6` classes) under the default `beat7+rhythm` (or `all`) run |
| **`cardio_results_<task>_deploy.zip`** | Deploy models and metrics (`*deploy*.json`) from `--deploy` runs when `RUN_DEPLOY=True` |
| **`My Drive/cardio_colab/live/` (`live-*.zip`)** | Latest complete models and results synced 1-by-1 in real time (usable even if the run stopped midway) |

*(Note: When running a single task such as `TASK="beat"` or `TASK="beat7"` only, the Zip filenames omit the `<task>_` prefix — i.e., they are saved as `cardio_results_plain.zip`, `cardio_results_aug.zip`, etc.)*

- **When using Drive:** The required `.zip` files (or the entire `live/` folder as `live-*.zip`) should be downloaded from `My Drive/cardio_colab/` to the local computer.
- **When using Session Storage:** **`⋮` → Download** should be selected next to the `.zip` files inside `/content/` from Colab's left **Files** panel.

---

## Step 5: Restore on Local Computer, Measure Latency, and Verify via Web Dashboard

Because Colab's CPU and TensorFlow versions differ from local hardware, final report Inference Latency is always measured on the local computer, and required `INT8` quantization is verified locally.

The downloaded `.zip` files should be placed in `~/Downloads/` or `CardioEdgeAI/`, and the following commands should be executed:

```bash
# Standard integration method (integrates all live-* and cardio_results_* archives in ./ and ~/Downloads/ in order):
tools/colab_takeback.sh

# Or targeting specific archives:
tools/colab_takeback.sh ~/Downloads/live-*.zip
tools/colab_takeback.sh ~/Downloads/cardio_results_beat7_plain.zip
tools/colab_takeback.sh ~/Downloads/cardio_results_rhythm_plain.zip
```

Subsequently, optimization, robustness evaluation, and web dashboard verification should be executed:

```bash
.venv/bin/python tools/optimize_models.py
.venv/bin/python tools/export_web_models.py
.venv/bin/python -I src/evaluation/noise_robustness.py [--tag aug]
.venv/bin/python -I src/evaluation/test_c_by_database.py [--tag aug]
.venv/bin/python -I src/evaluation/common_report.py
bash tools/launch_web.sh
```

The final comparative metrics will be available in `models/optimized_models/reports/optimization_summary.json`, task-specific trained models in `models/trained_models/` and `models/rhythm_models/`, optimized `INT8` and header artifacts in `models/optimized_models/`, and interactive reports on the web live analyzer (`http://localhost:8080/`).
