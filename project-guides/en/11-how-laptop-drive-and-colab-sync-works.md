# Current Colab Synchronization Architecture (Local Computer ↔ Google Drive ↔ Google Colab)

*Technical architecture detailing how source code, multi-task datasets (`beat`, `beat7`, `rhythm`), and trained models are linked and exchanged among the local computer (`CardioEdgeAI/`), Google Drive (`My Drive/cardio_colab/`), and the Google Colab runtime (`/content/CardioEdgeAI/`).*

---

## Overall Synchronization Flow

```text
[ Local Computer: CardioEdgeAI/ ]
        │
        ├── tools/colab_bundle.sh ──► code.zip + master_train.npz + master_rhythm.npz + nstdb_*.npz
        │                                       │
        ▼                                       ▼
[ Google Drive: My Drive/cardio_colab/ ] ◄──────┘  (or fallback: Colab /content/)
        │                                       ▲
        │ (Cells 3–4: unpack, copy, and         │ (live/ auto-sync after each model
        │  sha256 check in /content/CardioEdgeAI/) │  and result .zip creation per task)
        ▼                                       │
[ Google Colab GPU: /content/CardioEdgeAI/ ] ───┘
        │
        ▼  (Download .zip or live-*.zip → tools/colab_takeback.sh)
[ Local Computer: models/trained_models/, models/rhythm_models/, models/optimized_models/ ]
```

---

## 3 Core Synchronization Links

### 1. Outbound Code & Data Link (`tools/colab_bundle.sh` → `My Drive/cardio_colab/`)

- Running `tools/colab_bundle.sh` on the local computer zips `src/`, `tools/`, `tests/`, `requirements.txt`, `README.md`, `docs/DATASETS.md`, and `notebooks/Train_Common_Colab.ipynb` into `code.zip` and prepares 4 data files in `data/.cache/colab/` (`~1.4 GB`):
  - `master_train.npz` (`~771 MB`, `770,441` rows: `N, S, V, F, Q` and `beat_sym` `L/R`)
  - `master_rhythm.npz` (`~525 MB`, `546,348` rows: `SR, AFIB, AFL, BRADY, TACHY, OTHER`)
  - `nstdb_noise.npz` (`~14 MB`) and `nstdb_stress.npz` (`~54 MB`)
- **Cell 3** of the Colab notebook mounts Google Drive and sets up the required files from **`/content/drive/MyDrive/cardio_colab/`** into `/content/CardioEdgeAI/` based on the selected `TASK` (`beat7+rhythm`, `all`, `beat`, `beat7`, or `rhythm`) — unpacking `code.zip` and copying `.npz` files to `data/processed/` (`master_train.npz` → `master_common.npz`, and `master_rhythm.npz` when `rhythm` is required).
- **Fallback and Code Refresh:**
  - If Google Drive fails to mount in the browser, Cell 3 automatically loads files from Colab's **`/content/`** (Files → Upload to session storage).
  - If `/content/code.zip` is present during **Cell 4**, it unpacks into `/content/CardioEdgeAI/`, updates any older `code.zip` on Drive with the newer copy, and verifies the integrity of `master_common.npz` by comparing `sha256` hashes.

### 2. Live Save Link During Training (`live/`)

- During the notebook's background sessions (`run.sh` and `deploy.sh`), each task and each model (all 13 models: Neural `6, 7, 8, 5, 10, 10kd, 9` and Classical `1, 4l, 3l, 3x, 4r, 2`) runs in a **separate process** to keep the `12.7 GB` RAM clean.
- Immediately after each model completes, `tools/optimize_models.py --no-web` runs and `save_live()` (`rsync -rt --size-only --inplace` + `command sync`) directly synchronizes **3 folders** into Drive's `live/` directory:
  - **`/content/drive/MyDrive/cardio_colab/live/trained_models/[<tag>/]<key>/`** (`beat` and `beat7` weights + `<key>[_<tag>].json`)
  - **`/content/drive/MyDrive/cardio_colab/live/rhythm_models/[<tag>/]<key>/`** (`rhythm` weights + `rhythm_<key>[_<tag>].json`)
  - **`/content/drive/MyDrive/cardio_colab/live/optimized_models/`** (`headers/`, `models/`, `reports/optimization_summary.json`)
- If the Colab runtime disconnects or pauses at `MAX_MODELS_PER_SESSION`, reconnecting and running the notebook restores prior results from `live/`, skips completed models, and resumes training from the remaining ones.

### 3. Inbound Result Link Back to the Local Computer (`tools/colab_takeback.sh`)

- After each task and mode finishes, the notebook creates output archives and saves them to **`/content/`** and **`My Drive/cardio_colab/`**:
  - Under default `beat7+rhythm` (or `all`) runs, with task prefixes: `cardio_results_beat7_plain.zip`, `cardio_results_beat7_aug.zip`, `cardio_results_rhythm_plain.zip`, `cardio_results_rhythm_aug.zip` (and `*_deploy.zip` if `RUN_DEPLOY` is enabled)
  - Under single-task runs, without prefixes: `cardio_results_plain.zip`, `cardio_results_aug.zip`, `cardio_results_deploy.zip`
  - Or at any time, Drive's `live/` folder can be downloaded as `live-*.zip`.
- Downloading these Zip files to the local computer and running `tools/colab_takeback.sh` integrates the files into `models/trained_models/`, `models/rhythm_models/`, and `models/optimized_models/`, executes final INT8 verification and local CPU latency re-measurement, and updates the benchmark data for `website/`.

---

## File Location Mapping

| Component | Local Computer (`CardioEdgeAI/`) | Google Drive (`My Drive/cardio_colab/`) | Colab Session (`/content/`) |
|---|---|---|---|
| **Code & Scripts** | `src/`, `tools/`, `tests/`, `notebooks/` | `code.zip` | `/content/CardioEdgeAI/` (unpacked) |
| **Training Data** | `master_common.npz` (`2.7 GB`) → `master_train.npz` (`~771 MB`) & `master_rhythm.npz` (`~525 MB`) in `data/.cache/colab/` | `master_train.npz`, `master_rhythm.npz`, `nstdb_noise.npz`, `nstdb_stress.npz` | `/content/CardioEdgeAI/data/processed/` (`master_common.npz`, `master_rhythm.npz`, `nstdb_*.npz`) |
| **Live Backup in Progress** | — | `live/trained_models/`, `live/rhythm_models/`, `live/optimized_models/` | `/content/run.log`, `/content/deploy.log` |
| **Final Result Zips** | Unpacked via `tools/colab_takeback.sh` into `models/trained_models/`, `models/rhythm_models/`, `models/optimized_models/` | `cardio_results_[<task>_]plain/aug/deploy.zip` & `live/` | `/content/cardio_results_*.zip` |

*(Note: The current synchronization system relies exclusively on `code.zip` and `My Drive/cardio_colab/`; `git pull` is not used directly inside the Colab runtime.)*
