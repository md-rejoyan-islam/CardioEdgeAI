# Colab Notebook (`Train_Common_Colab.ipynb`) Internal Operation Guide

*Detailed technical documentation explaining the code inside every cell of [Train_Common_Colab.ipynb](../notebooks/Train_Common_Colab.ipynb), `TASK` selection, configuration toggles (`Cell 3a`), background training logic, `save_live()` backup, and archive packaging.*

---

## Core Engineering Design of the Notebook

Rather than executing training directly inside cells like a conventional Colab notebook, this notebook implements 5 engineering safeguards:

1. **Detached Background Sessions (`run.sh` and `deploy.sh`):** To prevent training from stopping immediately if the browser tab is closed, the launcher cells use `subprocess.Popen(..., start_new_session=True)` and `trap '' INT TERM` to run jobs in an independent Linux session.
2. **Multi-Task and Per-Process Execution (`TASK`):** Each task in the selected `TASK` (`beat7+rhythm`, `all`, `beat`, `beat7`, or `rhythm`) and each individual model runs in an isolated subprocess so that the free Colab instance's `12.7 GB` RAM is completely reclaimed after every model.
3. **Interactive ON / OFF Toggles and Session Cap (`Cell 3a` → `/content/colab_toggles.env`):** Without editing source code, `Plain`, `Augmentation`, `Deploy`, `Neural`, or `Classical` models (all 13 models) and `MAX_MODELS_PER_SESSION` can be configured via form controls.
4. **1-by-1 Live Sync After Each Model (`save_live()` → `live/`):** Immediately upon each model's completion, `rsync` and `sync` flush `live/trained_models/`, `live/rhythm_models/`, and `live/optimized_models/` to Drive; upon reconnection, completed `.json` files are detected so training resumes from the remaining models.
5. **Memory, INT8, and Auto-Exit Monitor Safeguards:** Sequence models (`9, 10`) stream batch-by-batch, `common_bench.convert` aligns TFLite input ordering (`rr`, `window`) during INT8 quantization, and the monitor cell automatically exits once tasks finish to conserve idle GPU quota.

---

## Cell-by-Cell Operation (13 Cells Total: 4 Markdown + 9 Code Cells)

| Cell # | Type / Title | How the Internal Code Works | Generated or Verified Output |
|---|---|---|---|
| **Cell 0** | Markdown (`Intro`) | Overview of notebook purpose, introduction to the 13 models (`7 Neural + 6 Classical`), default `TASK = "beat7+rhythm"`, and disconnect recovery instructions. | — |
| **Cell 1** | Code (`Dependencies & GPU`) | Runs `%pip install -q wfdb neurokit2 xgboost lightgbm`, then prints `tensorflow` and `tf.config.list_physical_devices("GPU")` to confirm `T4 GPU` availability. | TensorFlow and GPU status |
| **Cell 2** | Markdown (`## 1. The code and the data`) | Heading for Section 1. | — |
| **Cell 3** | Code (`Load Bundle` + `TASK`) | Sets the `TASK` dropdown (`"beat7+rhythm"`, `"all"`, `"beat"`, `"beat7"`, `"rhythm"`). Fetches `code.zip`, `master_train.npz`, `nstdb_noise.npz`, `nstdb_stress.npz` (and `master_rhythm.npz` if `rhythm` is needed) from Drive (`My Drive/cardio_colab/`) or fallback `/content/` and sets up `/content/CardioEdgeAI/` (`master_train.npz` → `master_common.npz`). | `/content/CardioEdgeAI/` and `data/processed/*` |
| **Cell 4** | Code (`Verify & SHA-256`) | If `/content/code.zip` is found, unpacks it into `/content/CardioEdgeAI/` and updates the older `code.zip` on Drive. Then compares **`sha256` hashes** of `master_common.npz` against the original `master_train.npz` to verify integrity (`OK — the same file as on Drive`). | SHA-256 integrity report |
| **Cell 5** | Markdown (`## 2. What Colab will train on`) | Heading for Section 2. | — |
| **Cell 6** | Code (`Dataset Check`) | Runs `common_data.load_beats()` for each task in the selected `TASK` list (`beat`, `beat7`, `rhythm`) to verify total row counts, class distributions (`print_counts`), and task-specific `class_weights`. | Per-task counts and `class weights` |
| **Cell 7** | Markdown (`## 3. Configure Toggles & Train`) | Overview of the 13 models, storage paths (`trained_models/` vs. `rhythm_models/`), and `beat7` (`--tag beat7`) tag isolation rules. | — |
| **Cell 8** | Code (`#@title 3a. Training Toggles`) | Validates `#@param` form inputs (`RUN_*`, model lists, `DEPLOY_MODELS`, `MAX_MODELS_PER_SESSION`, `CLASSICAL_JOBS`) and writes them to `/content/colab_toggles.env`. | `/content/colab_toggles.env` |
| **Cell 9** | Code (`Launcher — run.sh`) | Reads `/content/colab_toggles.env` and generates `/content/run.sh`, launching it in a detached session (log `/content/run.log`, PID `/content/run.pid`). Restores from `live/` first, then iterates over each `CUR_TASK` in a single-model loop running Neural and Classical (`1..4r` supporting `--task $CUR_TASK`), runs `save_live()` and `optimize_models.py --no-web` after every model, exits cleanly with `PAUSED AT` if capped, or packages task Zips and writes `ALL DONE`. | `/content/run.sh`, `run.log`, `cardio_results_[<task>_]plain/aug.zip` |
| **Cell 10** | Code (`Deploy Queue — deploy.sh`) | Launches `/content/deploy.sh` in a separate session. Exits immediately with `DEPLOY SKIPPED` if both `RUN_DEPLOY` and `RUN_DEPLOY_NOAUG` are `False`. When enabled, waits for `run.pid` to finish, runs `--smoke --deploy` checks across tasks, trains `DEPLOY_MODELS` (`6,7,8`), creates `cardio_results_[<task>_]deploy.zip`, and writes `DEPLOY DONE`. | `/content/deploy.sh`, `deploy.log`, `cardio_results_[<task>_]deploy.zip` |
| **Cell 11** | Code (`Live Monitor`) | Displays UTC timestamp, active `ps` processes, key lines from `run.log` and `deploy.log`, and completed JSON results every 10 seconds. Automatically exits the loop once both `run.sh` and `deploy.sh` finish (or hit `PAUSED AT`). | Live status display (Auto-Exit) |
| **Cell 12** | Markdown (`## Back on the laptop`) | Instructions for running `tools/colab_takeback.sh` and evaluation scripts on the local computer after downloading results. | — |

---

## `Cell 8` (`3a. Training Toggles`): All Toggles and Model Codes

### Toggle Variables

| Toggle Variable | Default Value | Function and Effect |
|---|---|---|
| `RUN_PLAIN_NN` / `PLAIN_NN_MODELS` | `True` / `"6,7,8,5,10,10kd,9"` | Trains selected Neural models on unaugmented data in fastest-to-slowest order. |
| `RUN_PLAIN_CLASSICAL` / `PLAIN_CLASSICAL_MODELS` | `True` / `"1,4l,3l,3x,4r,2"` | Trains selected Classical ML models (`--task beat|beat7|rhythm`) on `35` unaugmented features in fastest-to-slowest order. |
| `RUN_AUG_NN` / `AUG_NN_MODELS` | `True` / `"6,7,8,5,10,10kd,9"` | Trains Neural models in `--augment all,shift --tag aug` mode (`NSTDB noise + 128 Hz + polarity flip + ±6-sample SVDB shift`). |
| `RUN_AUG_CLASSICAL` / `AUG_CLASSICAL_MODELS` | `True` / `"1,4l,3l,3x,4r,2"` | Trains Classical ML models on the same `--augment all,shift --tag aug` data. |
| `RUN_DEPLOY` / `DEPLOY_MODELS` | `False` / `"6,7,8"` | Trains deployment models (`_deploy`) for the device with expanded validation, `val_macro_f1` early stopping, and `--augment all,shift`. |
| `RUN_DEPLOY_NOAUG` | `False` | Trains with the same `--deploy` settings without augmentation (`--tag deploynoaug`) for comparison. |
| `MAX_MODELS_PER_SESSION` | `0` | When `> 0`, safely pauses and prints `PAUSED AT` after the specified number of models in a session (`0` = unlimited). |
| `CLASSICAL_JOBS` | `2` | Number of CPU threads in `train_common_classical.py` (set to `2` to protect free Colab's `12.7 GB` RAM). |

*(Note: The default order `"1,4l,3l,3x,4r,2"` for `PLAIN_CLASSICAL_MODELS` and `"6,7,8,5,10,10kd,9"` for `NN_MODELS` is arranged so that relatively fast and primary models are saved to `live/` early in the session.)*

### Model Code Reference (`1..10kd`)

- **Classical (`1..4r`, supported on all three tasks):** `1` = Logistic Regression (`int8` C-port), `4l` = Linear SVM (`int8` C-port), `3l` = LightGBM (`300` trees), `3x` = XGBoost (`300` trees), `4r` = RBF SVM (`20,000` stratified/balanced subset), `2` = Random Forest (`300` trees Full + `100` trees `2-MCU` C-port).
- **Neural (`5..10kd`, supported on all three tasks):** `6` = Two-Branch 1D-CNN + RR, `7` = Depthwise-Separable 1D-CNN + RR, `8` = Tiny ResNet-1D + RR, `5` = 1D-CNN Morphology-Only, `10` = Tiny Transformer (`5`-beat Teacher), `10kd` = Distilled Student (learns from `10`; requires `10` to be trained beforehand), `9` = 1D-CNN + Unrolled GRU (`5`-beat).

---

## Archive Packaging and Restoration on the Local Computer

| Zip Produced by Task Mode | Packaged Contents | Command to Apply on Local Computer |
|---|---|---|
| **`cardio_results_beat7_plain.zip` / `aug.zip`** *(or `cardio_results_plain.zip` / `aug.zip` for single task)* | `models/trained_models/` + `models/optimized_models/` (`beat` or `beat7` weights, `.json`, and `.h` headers) | `tools/colab_takeback.sh ~/Downloads/cardio_results_*.zip` |
| **`cardio_results_rhythm_plain.zip` / `aug.zip`** | `models/rhythm_models/` + `models/optimized_models/` (`rhythm` 4-class weights and `rhythm_*.json`) | `tools/colab_takeback.sh ~/Downloads/cardio_results_rhythm_*.zip` |
| **`cardio_results_[<task>_]deploy.zip`** *(if `RUN_DEPLOY` is enabled)* | `models/trained_models/*deploy*` or `models/rhythm_models/*deploy*` + `models/optimized_models/` | `tools/colab_takeback.sh` |
| **`live-*.zip`** *(when downloading Drive `live/` folder)* | Latest 1-by-1 synced `trained_models/`, `rhythm_models/`, and `optimized_models/` | `tools/colab_takeback.sh ~/Downloads/live-*.zip` |

`tools/colab_takeback.sh` merges the files into the appropriate project directories and, if Neural models are present in the zip, re-runs INT8 verification and latency measurement on the local computer's CPU (otherwise it safely unpacks Classical and Rhythm results and completes the `website/` export).

> **Colab ↔ Local Environment Mismatch Note:** The local `.venv` runs `Python 3.14.4` with `tensorflow==2.22.0-rc0`, whereas Google Colab uses an earlier `Python` + `TensorFlow 2.21` stack. Accordingly, `.weights.h5`, `.tflite`, and result `.json` artifacts should be exchanged across machines rather than `.keras` graphs (`train_common_nn.py` saves `model.weights.h5` alongside `model.keras`, and `load_keras_or_weights()` is implemented to rebuild architectures safely during local `--quantize`).
