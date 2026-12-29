# 34 — Complete Project Evolution (`v1` → `Phase 3`) & Final Default Setup

*Chronological record of **everything done from the beginning**, **why each change was made**, **exact measured Accuracy / Macro-F1 / False-Alarm improvements at every stage**, and the **final Phase 3 defaults** locked into the codebase.*

---

## 1. Accuracy & Macro-F1 Progression Across Phases

| Stage | Key Changes Made | Beat Model Size (INT8) | `Common` (9-DB) Acc | `MIT-BIH` Acc (F32 / INT8) | `MIT-BIH` Macro-F1 (F32 / INT8) | Unseen / Extra Highlight |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`v1` Baseline** | Single DB (`MIT-BIH` only), two-branch CNN, basic preprocessing | `23.8 KB` | — | `94.3%` *(INT8)* | `0.712` *(INT8)* | Single-hospital only |
| **`aug` (9-DB Build)** | Harmonised 9 databases (`2.87M` beats), `--augment all,shift`, `val_macro_f1` early stop | `24.2 KB` (`6`) | `93.43%` *(INT8)* | `93.43%` *(INT8)* | `0.752 / 0.742` | `44` discordant duplicates removed |
| **`Phase 2` (`33/33`)** | Focal Loss (`γ=2.0`), rare oversampling (`2.0×`), `±20`-sample shift, `4,000`-beat INT8 calib, `MAX_DATASET_SHARE=0.50` on `master_rhythm.npz`, added `Model 11` TCN | `22.6 KB` (`7`) + `56.5 KB` (`rhythm_8`) | `96.19% / 95.23%` | `94.97% / 93.72%` | `0.7808 / 0.7605` *(DS2 `0.7914`)* | **`rhythm_8__phase2`:** `AFIB AUROC 0.816→0.937`, FA/h **`11.8→2.2`** |
| **Tier 1 Live Fixes** | Tightened `_estimate_qrs_ms` (`8%→15%`), `Wide QRS` demotion, VT rate/conf/SQI gate, `PAC`/`PVC` `≥2% & ≥5` burden rule, 12-feat `AFib` fusion, `_assess_signal_quality()` | Same models | — | — | — | **150-record live:** `51.5% →` **`66.9%`** exact (`svdb 4→10/10`, `nsrdb 7→10/10`, `VT 30→13`, `Wide QRS 25→0`) |
| **`Phase 3` (FINAL)** | **Cosine LR + 2-ep warmup + AdamW**, **Label Smoothing (`0.05`)**, **Stage-2 Hard-Negative Mining (`1.8×` on `fit`)**, **45 epochs**, **Multi-Teacher Ensemble (`7+8+11`) → `10kd` Distillation** | **`56.6 KB` (`8__phase3`)** + `56.5 KB` (`rhythm_8`) | **`96.00% / 95.32%`** *(cal **`96.46%`**)* | **`94.73% / 93.82%`** | **`0.7822 / 0.7641`** | **`svdb_incart` cal:** **`94.25% / 0.8035`** (`+0.086` F1!), **`V F1 = 0.889`**, **`10kd` `S F1`:** `0.373→0.458` |

---

## 2. What Changed in Each Phase & Why It Helped

### Stage 1 — Multi-Database Harmonisation (`v1 → aug`)
- **Problem:** Models trained only on `MIT-BIH` (`48` records) overfit to one hospital's `360 Hz` Lead II morphology.
- **Fix:** Unified **9 public ECG databases** (`MIT-BIH`, `PTB-XL`, `Chapman-Shaoxing`, `MIT-BIH AF`, `SVDB`, `INCART`, `CPSC 2018`, `Challenge 2017`, `NSTDB`) into `master_common.npz` (`2.87M` beats) and `master_rhythm.npz` (`455K` rows) with patient-disjoint `fit`/`val`/`test` splits and `44` duplicate/discordant records removed.

### Stage 2 — Phase 2 (`33/33` Models, Noise/Shift & Rhythm Breakthrough)
- **Problem:** Extreme class imbalance (`N` dominates `S`/`V`), `SVDB` (`128 Hz`) timing jitter, weak `AFib` (`AUROC 0.816`, `11.8 FA/h`), and `INT8` calibration drift (`2,000` vs `4,000`).
- **Fixes:**
  - **Focal Loss (`γ=2.0`) + rare-class oversampling (`2.0×` beat / `2.5×` beat7)** + `val_macro_f1` early stopping.
  - **`±20`-sample shift augmentation** alongside noise, rate, and polarity augmentation (`--augment all,shift`).
  - **Unified `CALIBRATION_BEATS = 4000`** stratified PTQ calibration.
  - **Balanced `master_rhythm.npz` (`MAX_DATASET_SHARE = 0.50`)** + **Tiny Dilated TCN (`Model 11`)** → **`rhythm_8__phase2` (`56.5 KB` INT8)** jumped `AFIB AUROC` from **`0.8161 → 0.9373`** and cut debounced false alarms from **`11.8 → 2.2 FA/h` (`-81%`)**!
  - **Firmware parity:** upgraded ESP32-S3 to **Causal-MWI v2** R-peak detector (`jitter: 61–86 ms → 6–9 ms`), `GPIO 10` USB safety interlock, and buffered `4 KB` microSD logger (`esp32s3-n8-sd`).

### Stage 3 — Tier 1 Live Post-Processing Fixes (`live_analyze.py`)
- **Problem:** A `150`-record audit (`9` training DBs × `10` + `6` external `A:\idm\test-data` DBs × `10`) showed `Wide QRS` hijacking `25` headlines, noisy/slow runs triggering `30` `VT` headlines, and real `PAC` burdens (`svdb/829`: `63/80`) hidden under `NSR`.
- **Fixes (zero retraining):**
  - `_estimate_qrs_ms()` tightened (`8%→15%` peak crossing, `±47 ms @ 35%`), `Wide QRS` (`≥130 ms`) capped at `52.0` as secondary note (**`25 → 0` hijacks**).
  - `VT` requires **`≥100 bpm`** (or `≥5` clean high-conf beats), `mean_conf ≥ 0.65`, clean waveform (**`30 → 13` headlines**, `vfdb 10/10` retained!).
  - `PAC`/`PVC` clinical burden rule (`≥2%` and `≥5` beats → `score ≥ 48.0`) (**`svdb 4→10/10`**!).
  - Tightened `12`-feature `CNN + RR + P-wave` `fusion_afib` gate (`f_prob ≥ 75%` and `rr_cv ≥ 0.12`) + `_assess_signal_quality()` damping (`SQI < 0.45`).
  - **Result:** `150`-record exact match jumped **`51.5% → 66.9%` (`+20 MATCH`, `-13 MISMATCH`)**; `nsrdb-1.0.0` reached **`10/10 (100%)`**.

### Stage 4 — Phase 3 High-Accuracy Training & Ensemble-KD (FINAL DEFAULTS)
- **Problem:** Single-model `S` (PAC) & unseen-hospital (`svdb_incart`) F1 still limited `Macro-F1`.
- **Fixes (now set as **default** in `src/models/train_common_nn.py` & `src/models/run_phase3.py`):**
  - **`--loss focal --focal-gamma 2.0`**
  - **`--label-smoothing 0.05`** (prevents overconfident `N` bias)
  - **`--lr-schedule cosine`** (`2`-epoch linear warmup + cosine decay + `AdamW`)
  - **`--oversample-rare 2.0`**
  - **`--hnm-boost 1.8`** (Stage-2 Hard-Negative Mining on `fit` errors **only** — zero val/test leakage; *note: use `--hnm-boost 0` for tiny 5.7K-param `Model 7`*)
  - **`--epochs 45`**
  - **Multi-Teacher Ensemble (`7 + 8 + 11`) → `10kd` Student Distillation** (`src/models/train_ensemble_kd.py`)
- **Verified Winners:**
  - **`8__phase3` (`56.6 KB` INT8) — NEW DEPLOYED DEFAULT:** `MIT-BIH` **`94.73% / 0.7822`** (`INT8:` **`93.82% / 0.7641`**), `Common` **`96.00% / 0.7841`** (`cal:` **`96.46%`**), **`svdb_incart` cal:** **`94.25% / 0.8035`**!
  - **`11__phase3` (`46.4 KB` INT8):** best INT8 drop stability (`Common` `0.7561 → 0.7499`, only **`-0.0062`**!), `svdb_incart cal 0.7939`.
  - **`10kd__phase3` (`24.3 KB` INT8):** distilled student jumped **`MIT-BIH` `0.7430 → 0.7638`**, **`S F1` `0.373 → 0.458` (`+0.085`!)**, `val cal` **`97.40% / 0.8418`**.

---

## 3. Final Locked Defaults (Next Training Runs Use Phase 3 Automatically)

- **`src/models/train_common_nn.py` defaults:** `--loss focal --focal-gamma 2.0 --label-smoothing 0.05 --lr-schedule cosine --hnm-boost 1.8 --oversample-rare 2.0 --epochs 45 --stop-on macro_f1 --weights smoothed`.
- **ESP32-S3 defaults (`deploy/esp32/CardioEdgeAI/`):**
  - `model.h` = **`models/trained_models/phase3/8/int8.tflite`** (`57,968` bytes, `8__phase3`)
  - `rhythm_model.h` = **`models/rhythm_models/phase2/8/int8.tflite`** (`57,880` bytes, `rhythm_8__phase2`)
- **Website & API (`tools/optimize_models.py`, `tools/export_web_models.py`, `src/evaluation/live_analyze.py`):** prioritize `phase3` first, then `phase2`.
- **Deployment policy:** `models/calibration/esp32_deployment_policy.json` (`schema_version: 3`).

### One-Command Reproduction
```powershell
# Full Phase 3 training (teachers 7,8,11 -> 10kd Ensemble-KD -> evaluation)
py -3.14 -I src/models/run_phase3.py --out-tag phase3

# Optional: refresh website & optimizer after any new run
py -3.14 tools/optimize_models.py --no-quantize
py -3.14 tools/export_web_models.py
py -3.14 deploy/tflite/export_model_header.py --model models/trained_models/phase3/8/int8.tflite --out deploy/esp32/CardioEdgeAI/model.h
```
