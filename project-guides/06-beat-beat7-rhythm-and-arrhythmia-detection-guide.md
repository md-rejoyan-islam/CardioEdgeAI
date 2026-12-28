# `beat`, `beat7`, `rhythm`, and Complete Arrhythmia Detection Guide

*A single consolidated technical reference explaining what **`beat`**, **`beat7`**, and **`rhythm`** mean in `CardioEdgeAI`, what inputs each model takes and where artifacts are saved, and how every arrhythmia category in the project is detected across the 3-layer detection architecture.*

---

## 1. The Three Model Tasks (`--task`): `beat`, `beat7`, and `rhythm`

Under [`src/models/common_data.py`](../src/models/common_data.py#L49-L80), the same preprocessing pipeline and model architectures are trained across **three distinct tasks**:

| Task (`--task`) | Classes | Class List & Meaning | Primary Data Source | Output Model Directory |
|---|---|---|---|---|
| **`beat`** *(Default)* | **3** | `N` (Normal), `S` (PAC / Supraventricular), `V` (PVC / Ventricular) | `master_common.npz` / `master_train.npz` | `models/trained_models/<key>/` *(or `aug/`, `deploy/`)* |
| **`beat7`** | **7** | `N`, **`L` (LBBB)**, **`R` (RBBB)**, `S`, `V`, **`F` (Fusion)**, **`Q` (Paced / Unknown)** | `master_common.npz` / `master_train.npz` *(splits L, R out of N and keeps F, Q)* | `models/trained_models/beat7/<key>/` *(or `beat7_<tag>/`)* |
| **`rhythm`** | **4** | `SR` (Sinus Rhythm / Brady / Tachy merged), `AFIB` (Atrial Fibrillation), `AFL` (Atrial Flutter), `OTHER` (`SVT / AT / WPW / Other`) | `master_rhythm.npz` *(455,764 4-class rows: 240,017 fit, 32,007 val, plus test splits)* | `models/rhythm_models/<key>/` *(or `aug/`, `deploy/`)* |

### 1.1 Input Representation and Decision Scope per Task

* **Beat AI (`beat` and `beat7`):**
  * Identifies **each individual heartbeat** in a recording (for example, out of 12 beats in a 10 s strip, labeling exactly which beats are `N`, `V`, `S`, `L`, `R`, `F`, or `Q`).
  * **Input:** A **`360`-sample window** centered around each R-peak (`0.4 s` / `144` samples before R + `0.6 s` / `216` samples after R @ `360 Hz`, `0.5–40 Hz` bandpass, per-record Z-score) plus **`4` RR features** (`pre-RR`, `post-RR`, `local mean RR`, ratio). Sequence models (`9: CNN+GRU`, `10: Tiny Transformer`) read `5` consecutive beats (`CONTEXT = 5`).
* **Rhythm AI (`rhythm`):**
  * Classifies **the overall cardiac rhythm across the recording** (`SR, AFIB, AFL, OTHER` orthogonally to the `< 60` / `> 100 BPM` Rate Engine) rather than isolated beat shape.
  * **Why a separate AI is required (prioritizing multi-beat `9/10`):** In **Atrial Fibrillation (`AFIB`)**, individual QRS shapes often resemble normal `N` beats—so Beat AI alone may label them `N`. Because a `1.0 s` window cannot reliably capture irregular RR or sawtooth F-waves alone, [`live_analyze.py`](../src/evaluation/live_analyze.py) prioritizes multi-beat sequence models (`9`, `10` over `5` beats + RR context) trained on `master_rhythm.npz` and aggregates probabilities across the recording alongside the independent `Rate Engine`.

### 1.2 Why Keep 3-Class `beat` Alongside `beat7`?

Even though `beat7` (`N, L, R, S, V, F, Q`) covers the beat-level scope of 3-class `beat`, keeping both tasks in the codebase serves clear scientific and engineering purposes:

1. **Direct Literature Comparison (`AAMI N/S/V` & `MIT-BIH DS1/DS2`):**
   Standard ECG literature and the `v1` baseline report on **3-class AAMI `N / S / V`** under the fixed **`MIT-BIH DS1/DS2`** split (whereas `beat7` reassigns 4 MIT-BIH records so `L`, `R`, and `Q` appear across train, validation, and test sets). Keeping the `beat` models (`6, 7, 8, 9` plus the classical `1..4r` models trainable locally in ~2 minutes) enables exact apples-to-apples comparison against standard `AAMI N/S/V` / `DS1-DS2` benchmarks.
   > **What is the AAMI Standard (`AAMI EC57`)?**
   > The *Association for the Advancement of Medical Instrumentation (AAMI)* defines a universal standard for evaluating ECG arrhythmia detectors so that different papers and devices can be compared fairly. It groups all raw PhysioNet beat annotations into **5 standard classes**: **`N`** (Normal, incl. `LBBB/RBBB` & escape beats), **`S`** (Supraventricular ectopic / `PAC`), **`V`** (Ventricular ectopic / `PVC`), **`F`** (Fusion of normal and ventricular), and **`Q`** (Paced / Unclassifiable). Our 3-class `beat` task uses the core `N / S / V` subset, while `beat7` adds `L, R, F, Q`.
2. **Optional Lightweight `beat + rhythm` Deployment on ESP32-S3:**
   When deploying to constrained microcontrollers, classifying 3 broad beat groups (`N, S, V`) instead of 7 classes can offer steadier `S`/`V` F1 or tighter flash/RAM footprints—retaining both task pipelines allows empirical benchmarking and selection of the optimal hardware trade-off.
3. **Practical Training Strategy (`beat7+rhythm` vs `all`):**
   During Colab runs, setting **`TASK = "beat7+rhythm"`** trains full 7-class Beat (`beat7`) and 4-class orthogonal Rhythm (`rhythm`: `SR, AFIB, AFL, OTHER` with multi-beat sequence models `9, 10`) efficiently within GPU session limits, while preserving the existing 3-class `beat` models on disk maintains compatibility for both deployment and literature evaluation.

---

## 2. Complete 3-Layer Arrhythmia Detection Architecture

```mermaid
flowchart TD
    IN["Raw ECG Signal (File Upload / Sensor)"] --> PRE["Preprocessing: Resample 360 Hz -> 0.5-40 Hz Bandpass -> Z-score -> NeuroKit2 / Device R-Peak"]
    PRE --> WIN["Per-Beat 360-Sample Window + 4 RR Features (pre, post, local, ratio)"]

    WIN --> L1["Layer 1: Beat AI (beat7 7-class / beat 3-class)"]
    WIN --> L2["Layer 2: Multi-Beat Rhythm AI (rhythm 4-class) + Rate Engine (BPM/RR)"]
    L1 --> L3["Layer 3: Deterministic Pattern, Conduction & SQI Rules (0 KB AI)"]
    PRE --> L3

    L1 -->|"N, L, R, S, V, F, Q"| OUT["Unified Clinical-Style Report (16+ Categories)"]
    L2 -->|"SR, AFIB, AFL, OTHER + Brady/Tachy Rate"| OUT
    L3 -->|"VT, Bigeminy/Couplet, Sinus Pause, PAC/SVT Run, Wide QRS, HRV, SQI"| OUT
```

### Why All Three Layers Work Together
1. **Layer 1 (`Beat AI`)** pinpoints beat-level events (`PVC`, `PAC`, `LBBB`, `RBBB`, `Fusion`, `Paced`).
2. **Layer 2 (`Rhythm AI` + `Rate Engine`)** resolves multi-beat rhythm states (`AFIB`, `AFL`, `SR`, `OTHER [incl. SVT]`) orthogonally to rate (`Bradycardia <60 BPM` / `Tachycardia >100 BPM`, so e.g. AFib with rapid ventricular response reports both without Softmax conflict).
3. **Layer 3 (`Pattern & Conduction Rules`)** detects hazardous multi-beat sequences (`VT`, `Bigeminy`, `Couplet`, `Sinus Pause`, `SVT Run`) and QRS width at **`0 KB`** extra model cost.

---

## 3. Master Detection Table (How Every Category Is Detected)

Based on [`src/evaluation/live_analyze.py`](../src/evaluation/live_analyze.py#L67-L84) and [`05-arrhythmia-types-and-detection-plan.md`](05-arrhythmia-types-and-detection-plan.md):

### 3.1 Layer 1 — Detected by Beat AI (7 Categories)

| # | Category | Code | How It Is Detected | Task / Fallback |
|---|---|---|---|---|
| 1 | **Normal Sinus Rhythm** | `N` | Normal P-QRS-T morphology and regular RR spacing | `beat` and `beat7` |
| 2 | **PAC / Supraventricular** | `S` | Narrow QRS occurring early (`short pre-RR` + compensatory `post-RR`) | `beat` and `beat7` |
| 3 | **PVC / Ventricular** | `V` | Wide/bizarre ventricular QRS morphology and premature RR timing | `beat` and `beat7` |
| 4 | **Left Bundle Branch Block** | `L` | LBBB QRS morphology separated from `N` (`Lead II` screening) | **`beat7`** *(fallback: `N` + `Wide QRS` rule)* |
| 5 | **Right Bundle Branch Block** | `R` | RBBB QRS morphology separated from `N` (`Lead II` screening) | **`beat7`** *(fallback: `N` + `Wide QRS` rule)* |
| 6 | **Fusion Beat** | `F` | Hybrid QRS morphology intermediate between `N` and `V` | **`beat7`** *(absent in 3-class `beat`)* |
| 7 | **Paced / Unknown Beat** | `Q` | Paced QRS / pacemaker beat morphology | **`beat7`** *(absent in 3-class `beat`)* |

### 3.2 Layer 2 — Detected by Rhythm AI & Heart Rate (6 Categories)

| # | Category | Code | How It Is Detected | Model / Rule Combination |
|---|---|---|---|---|
| 8 | **Sinus Rhythm** | `SR` | `rhythm` model `SR` class + normal `60–100 BPM` rate | `rhythm` AI / avg HR |
| 9 | **Atrial Fibrillation** | `AFIB` | Recording-mean `AFIB` probability + irregular `RR` variance check | `rhythm` AI + RR irregularity rule |
| 10 | **Atrial Flutter** | `AFL` | `rhythm` model `AFL` class (`~4–6 Hz` sawtooth F-waves retained within `0.5–40 Hz`) | `rhythm` AI |
| 11 | **Sinus Bradycardia** | `BRADY` | Deterministic Rate Engine **`< 60 BPM`** (orthogonal to `rhythm` AI) | `0 KB` Rate threshold |
| 12 | **Sinus Tachycardia** | `TACHY` | Deterministic Rate Engine **`> 100 BPM`** (orthogonal to `rhythm` AI) | `0 KB` Rate threshold |
| 13 | **SVT / WPW / Other Rhythm** | `OTHER` | `rhythm` model `OTHER` class (`SVT`, `AT`, `PREX`) + Layer-3 `3+ S` run rule | `4`-class `rhythm` AI + `PAC Run` rule |

### 3.3 Layer 3 — Detected by Deterministic Pattern, Conduction, HRV & SQI Rules (`0 KB` AI)

| # | Category | Level | Exact Trigger Condition (`live_analyze.py` / Guide `05`) |
|---|---|---|---|
| 14 | **Ventricular Tachycardia (`VT`)** | Pattern | **`>= 3` consecutive `V` beats** (`run_len >= 3`) from Layer 1 |
| 15 | **Ventricular Bigeminy / Couplet** | Pattern | Alternating **`N/L/R - V - N/L/R - V`** (`>= 4` beats) = **Bigeminy**; **`2` consecutive `V` beats** = **V Couplet** |
| 16 | **Sinus Pause / Arrest** | Pattern | Any inter-beat interval **`RR > 2.0 seconds`** (`2000 ms`) |
| 17 | **PAC Run / SVT Trigger** | Pattern | **`>= 3` consecutive `S` beats** (`run_len >= 3`) |
| 18 | **Wide QRS / Conduction Delay** | Conduction | QRS duration estimation (`_estimate_qrs_ms`) + `L` / `R` / `V` conduction flags |
| 19 | **Sinus Arrhythmia (`SA` / `SARRH`)** | HRV | Beat-to-beat `RR` interval variability / HRV metrics (Guide `05` `#12`) |
| 20 | **Noisy / Artifact Signal (`~`)** | SQI | Hardware `LO+/LO-` lead-off check & Signal Quality Index gate (Guide `05` `#9`) |

### 3.4 Out-of-Scope Categories Under Default `0.5–40 Hz` Pipeline (Guide `05`)

| # | Category | Reason Excluded from Default `AD8232` / `0.5–40 Hz` Pipeline | Future / Hardware Requirement |
|---|---|---|---|
| 21 | **1st-Degree AV Block (`1AVB`)** | Requires dedicated `P-wave` / `PR > 200 ms` sequence detection | Dedicated PR classifier (will be carried out in upcoming stages) |
| 22 | **ST-T Abnormality (`STTC` / `TWC` / `STDD`)** | `AD8232`'s `0.5 Hz` analog HPF distorts slow ST segments | Retraining with `MAX30003` (`0.05 Hz` HPF mode) in upcoming stages |

---

## 4. Training & Live Testing Workflow

```bash
# 1) Combined beat7 + rhythm training on Google Colab (Recommended):
# Configure TASK = "beat7+rhythm" in notebooks/Train_Common_Colab.ipynb and execute all cells,
# then unpack the downloaded archive into the local workspace:
./tools/colab_takeback.sh

# 2) Alternative local per-task training:
.venv/bin/python -I src/models/train_common_classical.py --task beat7 --models 1,2,3x,3l,4l,4r
.venv/bin/python -I src/models/train_common_nn.py --task beat7 --models 6,7
.venv/bin/python -I src/models/train_common_nn.py --task rhythm --models 6,7

# 3) Model optimization and live ECG dashboard launch:
./tools/launch_web.sh
# Dashboard URL: http://localhost:8080/index.html
```

> **Fallback behavior:** When `beat7` and `rhythm` models are present on disk, all 7 beat classes and 4 rhythm classes (`SR, AFIB, AFL, OTHER` + orthogonal Rate Engine `BRADY/TACHY`) are predicted directly by AI; when only 3-class `beat` (`N/S/V`) models exist, [`live_analyze.py`](../src/evaluation/live_analyze.py) falls back to `N/S/V` + `Wide QRS` + `RR/HR` + Layer-3 pattern rules.

---

## Solving Low Patient Diversity in `beat7` (`LBBB`, `RBBB`, `Paced`)

Using **only** expert beat-level annotations (`MIT-BIH`, `INCART`, `SVDB`), `beat7` suffers from severe patient scarcity (`LBBB`: `4` patients, `RBBB`: `8` patients, `Paced`: `4` major patients / only `1` in test: `mitdb:217`). Models trained only on those few people risk memorizing individual patient shapes instead of learning generalizable pathology.

### Why Our Approach Is Best
- ❌ **Simple oversampling (`--oversample-rare`)**: repeats the same 4 people — does **not** add new heart morphologies.
- ⚠️ **Synthetic GAN / SMOTE waveforms**: risks generating unphysiological artifacts.
- ✅ **Clean Multi-Hospital Real-Data Expansion ([build_beat7_diverse.py](../src/data/build_beat7_diverse.py)):** Harvests **3,580 clean, mutually-exclusive, confounder-free `LBBB`, `RBBB`, and `PACED` patients** already present inside `master_common.npz` (`PTB-XL`, `Chapman`, `CPSC 2018`, excluding any record with ectopic `PVC`/`PAC`/`VEB`/`SVEB` co-diagnoses or conflicting conduction labels), strictly preserving patient-wise `fit` / `val` / `test` splits:

| Class | Before (Expert Beat-Only) | After (`master_beat7_diverse.npz`) | Gain |
| :--- | :---: | :---: | :--- |
| **`LBBB (L)`** | `4` patients (`0` in val) | **`661` unique patients** (`+10,511` clean beats) | **~165×** more patients |
| **`RBBB (R)`** | `8` patients | **`2,302` unique patients** (`+37,500` clean beats) | **~288×** more patients |
| **`Paced (Q)`** | `4` major patients (`1` in test) | **`633` unique patients** (`+6,868` clean beats) | **~158×** more patients |

> **Scientific note:** Always keep reporting **MIT-BIH expert-beat Test A** separately alongside the expanded multi-hospital test set, and keep **`beat` (3-class N/S/V)** unchanged for v1/DS2 comparability. Rebuild anytime with: `py -3.14 -I src/data/build_beat7_diverse.py`.
