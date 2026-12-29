<div align="center">

# CardioEdgeAI

**A low-cost, real-time wearable ECG arrhythmia detector built on quantized TinyML**

*Thesis — Design and Implementation of a Low-Cost, Real-Time Wearable ECG Arrhythmia Detection System Using Quantized TinyML*

[![License: MIT](https://img.shields.io/badge/License-MIT-007EC7.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](requirements.txt)
[![TensorFlow 2.22](https://img.shields.io/badge/TensorFlow-2.22-FF6F00?logo=tensorflow&logoColor=white)](requirements.txt)
[![Model](https://img.shields.io/badge/Model-56.6KB_INT8_(8__phase3)_|_56.5KB_(rhythm__8)-success)](models/optimized_models/README.md)
[![Accuracy](https://img.shields.io/badge/Common_Acc-96.00%25_(F32)_|_95.32%25_(INT8)-brightgreen)](models/optimized_models/reports/optimization_summary.json)
[![Macro-F1](https://img.shields.io/badge/Macro--F1-0.782_(MIT)_|_0.804_(svdb__cal)-blue)](project-guides/34-phase1-to-phase3-evolution-and-final-setup.md)
[![Dataset](https://img.shields.io/badge/Common_dataset-2.87M_beats_·_9_DBs-blueviolet)](project-guides/07-all-9-ecg-datasets-explained.md)
[![Web Dashboard](https://img.shields.io/badge/Web_Dashboard-Live_Upload_&_Lab-teal)](website/README.md)
[![Docs](https://img.shields.io/badge/docs-passing-brightgreen)](tests/check_docs.py)
[![Tests](https://img.shields.io/badge/tests-passing-brightgreen)](tests/test_common_tasks.py)

*A Phase 3 INT8 TinyML beat (`8__phase3`, `56.6 KB`) and rhythm (`rhythm_8__phase2`, `56.5 KB`, `AFIB` AUROC `0.9373`) arrhythmia pipeline, benchmarked across 9 public ECG databases (`Common Acc 96.00%`, `svdb_incart cal F1 0.8035`) with a live multi-format web analysis & model lab.*

</div>

---

## Table of contents

1. [Status at a glance](#status-at-a-glance)
2. [Scope: three objectives](#scope-three-objectives)
3. [Problem statement](#problem-statement)
4. [How the pipeline works](#how-the-pipeline-works)
5. [Results at a glance](#results-at-a-glance)
6. [Model architecture & 13-model suite](#model-architecture--13-model-suite)
7. [Common multi-task dataset](#common-multi-task-dataset)
8. [Dataset & evaluation protocol](#dataset--evaluation-protocol)
9. [Arrhythmia categories & 3-layer detection](#arrhythmia-categories--3-layer-detection)
10. [Live web dashboard & upload lab](#live-web-dashboard--upload-lab)
11. [Key research findings](#key-research-findings)
12. [Colab notebooks](#colab-notebooks)
13. [Repository structure](#repository-structure)
14. [Full reproduction guide](#full-reproduction-guide)
15. [Deployment (ESP32-S3 + TFLite Micro)](#deployment-esp32-s3--tflite-micro)
16. [Wearable hardware architecture](#wearable-hardware-architecture)
17. [Reference lab equipment](#reference-lab-equipment)
18. [Live acquisition from the CardioTouch 3000](#live-acquisition-from-the-cardiotouch-3000)
19. [Planned Next Steps & Operational Considerations](#planned-next-steps--operational-considerations)
20. [Ethics & safety](#ethics--safety)
21. [References](#references)
22. [Project documentation](#project-documentation)

---

## Status at a glance

Every metric reported in this repository is directly measured from saved artifacts or clearly designated as an upcoming phase.

| Stage | Status |
|---|---|
| v1 Beat classifier N / S / V (MIT-BIH → two-branch CNN → full-INT8 → TFLite Micro `model.h`) | Completed, measured (`23.8 KB`, `94.3%` Acc, `0.712` Macro-F1) |
| 9-database common format (`master_common.npz`: `2,868,545` beats · `master_rhythm.npz`: `455,764` 4-class rows · `nstdb_noise/stress.npz`) | Completed, validated (`20/20`), audited (`25/25` + `2,868,545` windows), `43` discordant `Chapman` (`+1` `CPSC 2018`) duplicate pairs excluded |
| Multi-task training (`beat` 3-class, `beat7` 7-class, `rhythm` 4-class + **`Phase 3` final**) | Completed (**`33/33` `phase2` + `4` `phase3` beat models `7, 8, 11, 10kd`!** New #1 beat: **`8__phase3`** `56.6 KB`, `MIT-BIH` **`0.7822` F32 / `0.7641` INT8**, `Common` **`96.00%` / `0.7841`** (`cal 96.46%`), **`svdb_incart` cal `94.25% / 0.8035`**, `V F1 0.889`! Best `rhythm`: **`rhythm_8__phase2`** `56.5 KB`, `AFIB` AUROC `0.9373`, `2.2 FA/h`! Full evolution: [Guide 34](project-guides/34-phase1-to-phase3-evolution-and-final-setup.md)) |
| MCU optimization & TFLM arena tooling (`tools/optimize_models.py` → `models/optimized_models/`) | Completed (`31 ESP32-ready / 37 runs` verified and exported to `website/`) |
| Live ECG upload & benchmark web dashboard (`website/` + `Dockerfile` on Dokploy) | Completed & deployed live (`http://127.0.0.1:8080` + Dokploy; Tier 1 FP guards improved 150-record exact match **`51.5% → 66.9%`**, `svdb 10/10`, `nsrdb 10/10`, `vfdb 10/10`, `Wide QRS` hijacks `25 → 0`, `VT` `30 → 13`) |
| ESP32-S3 dual-model firmware (`deploy/esp32/CardioEdgeAI/`) | Completed (`esp32s3-n8-sd`: `model.h` = **`phase3/8`** `56.6 KB`, `rhythm_model.h` = **`phase2/8`** `56.5 KB`, Causal-MWI v2 R-peak, USB safety interlock, buffered microSD logger) |
| Wearable sensor/OLED assembly & CardioTouch 3000 clinical validation | Planned — BOM, wiring schematics, and `clinical_validate.py` / `esp32_serial_bench.py` tools ready; physical `AD8232 + OLED + battery` wiring and volunteer recordings next |

### Research-Backed Upgrades (from 65-Paper Review)

Based on a full audit of all 65 papers in `research/ALL_PAPERS/`, CardioEdgeAI incorporates:
- **1D Occlusion Explainable AI (XAI)** heatmap highlighting P-wave / QRS / ST-T regions on `#xaiCanvas` (*ArrhythmiaVision 2025*, *CLARITY-AI 2.0 2026*, *QRSAN 2026*).
- **Dedicated RR-Interval AFib Biomarkers** (`CV`, `pNN50%`, Shannon entropy `H`, Turning Point Ratio `TPR`) inside the Rhythm layer (*MDPI Sensors 2025 MAX30003*, *ESWA 2023*).
- **Patient-Specific Baseline Morphology Template** (`src/evaluation/personalize.py`) flagging true morphological outliers via Pearson correlation & MAD-scaled distance (*P081 2022*, *ArrythML 2026*).
- **SVEB-Aware Post-Hoc Calibration Tool** (`src/evaluation/sveb_calibration.py`) with automatic held-out DS2 safety guard (*P085 2026*).
- **Tiny Dilated TCN + RR Candidate (`Model 11`, `19,347` params)** in `src/models/candidates.py` — pure 4D dilated `Conv2D` for TFLM/INT8 stability (*ECG-TCN 2021*, *Nature SciReports 2026*).

See [project-guides/29-research-backed-upgrades-and-paper-citations.md](project-guides/29-research-backed-upgrades-and-paper-citations.md) (and [29-bn](project-guides/29-research-backed-upgrades-and-paper-citations-bn.md)) for full rationale, citations, measured DS2 results, and future V2 hardware/QAT items.

## Scope: three objectives

1. **Train quantized TinyML models across harmonised multi-hospital ECG databases.** Compact INT8 neural networks and embedded C-port baselines trained across MIT-BIH Arrhythmia, PTB-XL, Chapman-Shaoxing, MIT-BIH AF, SVDB, INCART, CPSC 2018, Challenge 2017, and NSTDB.
2. **Detect beat, conduction, rhythm, and rate arrhythmias via a 3-layer architecture.** Combine beat-level morphology (`N, LBBB, RBBB, PAC, PVC, Fusion, Paced`), multi-beat rhythm classification (`SR, AFIB, AFL, OTHER` orthogonal to deterministic `<60` / `>100 BPM` Brady/Tachy Rate Engine), and clinical pattern rules (`VT`, `Bigeminy / Couplet`, `Sinus Pause`, `SVT Run`).
3. **Deliver live monitoring on edge hardware and in the browser.** Run on-device inference on an ESP32-S3 + AD8232 wearable without cloud dependency, alongside a local web dashboard (`website/`) for live multi-format recording analysis and before/after quantization benchmarking.

| | Consumer ECG devices & smartwatch apps typically… | CardioEdgeAI targets… |
|---|---|---|
| Analysis | Phone app or cloud server | On microcontroller (`ESP32-S3`) or local offline web analyzer — zero cloud dependency |
| Findings | Single short-strip rhythm verdict | Per-beat (`N/L/R/S/V/F/Q`) + rhythm (`SR/AFIB/AFL/OTHER`) + orthogonal Rate (`Brady/Normal/Tachy`) + episode rules |
| Reporting | Vendor-locked app | Any browser via local dashboard (`website/`) or ESP32 Wi-Fi + on-device OLED |
| Environment | Standard clinical conditions | `50 Hz` mains awareness, rolling normalisation, noise/polarity augmentation (`NSTDB`) |
| Cost | Commercial subscription / device | `~৳2,500–3,200` core electronics BOM |
| Source | Proprietary | Open source, MIT |

## Problem statement

Cardiac arrhythmias are often intermittent, so effective screening requires **continuous ECG monitoring**. Cloud deep learning is too heavy and power-hungry for battery-powered wearables with ~512 KB SRAM, while local environmental factors (50 Hz mains interference, sweat/heat loosening electrodes, motion noise, sensor domain shifts) degrade naive models.

> *How small and accurate can a multi-database arrhythmia detector be after INT8 quantization, and how can beat morphology, multi-beat rhythm, and deterministic rules work together cleanly on low-cost hardware and a live web dashboard?*

## How the pipeline works

```
Single-lead ECG (resampled / processed to 360 Hz)
        │
        ▼
Preprocessing ──── 4th-order zero-phase 0.5–40 Hz Butterworth bandpass + z-score normalization
        │
        ▼
Beat & RR layer ── R-peak detection + 360-sample windows (0.4 s pre / 0.6 s post) + 4 RR features
        │
        ├──► Layer 1: Beat Model (`beat` 3-class or `beat7` 7-class: N, L, R, S, V, F, Q)
        │
        ├──► Layer 2: Rhythm Model (`rhythm` 4-class: SR, AFIB, AFL, OTHER, prioritizing sequence 9/10) + Rate (<60 / >100 BPM)
        │
        └──► Layer 3: Pattern Rules (VT >=3 V, Bigeminy/Couplet, Sinus Pause RR>2.5 s, SVT Run)
        │
        ▼
Output ─────────── Quantized TFLite INT8 / C headers (`models/optimized_models/`)
                   ESP32-S3 TFLite Micro (`deploy/esp32/`) & Web Report (`website/`)
```

## Results at a glance

### A. 9-Database Common Dataset — Final Measured Optimization Summary (`Phase 3` + `Phase 2`)

Measured via [`tools/optimize_models.py`](tools/optimize_models.py) ([`optimization_summary.json`](models/optimized_models/reports/optimization_summary.json), **`31 ESP32-ready / 37 runs`**) and [`phase3_ensemble_audit.json`](models/calibration/phase3_ensemble_audit.json):

| Model Run | Architecture | Keras / Float32 | **INT8 Size** | Comp. | `MIT-BIH` Acc (F32 → INT8) | `MIT-BIH` Macro-F1 (F32 → INT8) | `Common` F32 / `svdb_incart` cal | Arena | Verdict |
|---|---|---:|---:|---:|---|---|---|---|---|
| **`8__phase3`** ★ | **Tiny ResNet-1D + RR (deployed `model.h`)** | `253.2 KB` / `132.3 KB` | **`56.6 KB`** | `4.47×` | **`94.73%` → `93.82%`** | **`0.7822` → `0.7641`** | **`96.00%` / `0.8035`** | `5.6 KB` | `ESP32_READY` |
| **`11__phase3`** | Tiny Dilated TCN + RR *(most INT8-stable)* | `216.2 KB` / `89.2 KB` | **`46.4 KB`** | `4.66×` | `94.27%` → **`94.04%`** | `0.7537` → `0.7473` | `95.67%` / `0.7939` | `36.7 KB` | `ESP32_READY` |
| **`10kd__phase3`** | Ensemble-KD Student (`7+8+11 → CNN + RR`) | `50.8 KB` / `50.8 KB` | **`24.3 KB`** | `2.09×` | `94.75%` → `93.61%` | `0.7638` → `0.7348` | `96.03%` / `0.7707` | — | `ESP32_READY` |
| **`7__phase2`** | Depthwise-separable 1D-CNN + RR *(ultra-tiny)* | `121.7 KB` / `29.4 KB` | **`22.6 KB`** | `5.39×` | **`94.97%`** → `93.72%` | `0.7808` → `0.7605` | **`96.19%`** / `0.7388` | `5.6 KB` | `ESP32_READY` |
| **`rhythm_8__phase2`** ★ | **Tiny ResNet-1D Rhythm (deployed `rhythm_model.h`)** | — | **`56.5 KB`** | — | — | `0.5793` → `0.5262` | **`AFIB` AUROC `0.9373`, `2.2 FA/h`** | — | `ESP32_READY` |
| **`11__beat7_phase2`** | Tiny Dilated TCN 7-class *(EXPERIMENTAL)* | `216.7 KB` / `89.6 KB` | `46.8 KB` | `4.63×` | `79.14%` → `77.79%` | `0.4401` → `0.4304` | `L` AUROC `0.9650` | `47.9 KB` | `EXPERIMENTAL` |

> **Full live 150-record Tier 1 benchmark (`9` train DBs × `10` + `6` external `A:\idm\test-data` DBs × `10`):** Exact match **`51.5% → 66.9%`** (`+20 MATCH`, `-13 MISMATCH`), Binary Normal vs Abnormal **`74.4%`** (`Abnormal Sens 92.3%`), `svdb` **`10/10`**, `nsrdb-1.0.0` **`10/10`**, `vfdb-1.0.0` **`10/10`**, `Wide QRS` hijacks **`25 → 0`**, false `VT` **`30 → 13`**. Full evolution & comparisons: [`project-guides/34-phase1-to-phase3-evolution-and-final-setup.md`](project-guides/34-phase1-to-phase3-evolution-and-final-setup.md).

*(Note: `7__phase3` overfit slightly under `HNM 1.8×` on `5.7K` params (`0.7269 → 0.6762`), so `7__phase2` is kept for the `22.6 KB` ultra-tiny slot while **`8__phase3`** is the deployed primary ESP32-S3 & Web model.)*

### B. v1 MIT-BIH Baseline Benchmark (`50,026` DS2 + non-DS test beats)

| # | Model | Params | Size | Acc | Macro-F1 | N F1 | S F1 | V F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Logistic Regression (RR + morphology) | — | ~2.9 KB | 84.3 % | 0.603 | 0.914 | 0.240 | 0.655 |
| 2 | Random Forest (RR + morphology) | — | ~27 MB | 94.3 % | 0.650 | 0.971 | 0.100 | 0.880 |
| 3 | 1D CNN, morphology only *(ablation)* | 11,443 | — | 81.1 % | 0.522 | 0.888 | 0.042 | 0.634 |
| 4 | 1D CNN + RR branch (`float32`) | 11,571 | 211 KB | 94.4 % | 0.706 | 0.971 | 0.295 | 0.851 |
| 5 | v2 float (S-oversampling, not deployed) | 11,571 | 211 KB | 93.7 % | **0.718** | 0.966 | **0.389** | 0.800 |
| 6 | **v1 TFLite full-INT8 — deployed in `model.h`** | 11,571 | **23.8 KB** | **94.3 %** | 0.712 | 0.970 | 0.320 | 0.847 |

> Detailed architecture and benchmark tables: [`project-guides/12-all-models-and-architectures-compared.md`](project-guides/12-all-models-and-architectures-compared.md).

## Model architecture & 13-model suite

### Primary ESP32-S3 architecture (`Model 6`: Two-Branch 1D-CNN + RR)

TFLite's INT8 quantizer cannot calibrate `Conv1D`-first graphs, so every convolutional network in [`src/models/candidates.py`](src/models/candidates.py) uses `Conv2D` with `(1, k)` kernels on `(batch, 1, time, 1)`:

```
beat window (360 × 1)
  → Reshape(1, 360, 1)
  → Conv2D(16, (1,7)) → BN → ReLU → MaxPool(1,2)
  → Conv2D(32, (1,5)) → BN → ReLU → MaxPool(1,2)
  → Conv2D(64, (1,3)) → BN → ReLU → GlobalAvgPool   (64 features)
                                                      \
4 RR-timing scalars ────────────────────────────────→ concat → Dense(32)
                                                     → Dropout(0.3)
                                                     → Dense(N_CLASSES, softmax)
```

### Full 13-model comparison & multi-task benchmark suite (`1..10kd`)

All 13 architectures support multi-task execution across `beat` (`3`-class), `beat7` (`7`-class), and `rhythm` (`6`-class) in [`src/models/train_common_nn.py`](src/models/train_common_nn.py), [`src/models/train_common_classical.py`](src/models/train_common_classical.py), and [`notebooks/Train_Common_Colab.ipynb`](notebooks/Train_Common_Colab.ipynb):

| Key | Model | Family | Target Environment | Role |
|---|---|---|---|---|
| `6` | Two-Branch 1D-CNN + RR | Neural (CNN + RR) | ESP32-S3 (`ESP32_READY`) | Primary edge candidate |
| `7` | Depthwise-Separable 1D-CNN + RR | Neural (MobileNet-1D) | ESP32-S3 (`ESP32_READY`) | Lowest FLOPs / smallest neural |
| `8` | Tiny ResNet-1D + RR | Neural (ResNet-1D) | ESP32-S3 (`ESP32_READY`) | Residual skip-connection morphology |
| `9` | 1D-CNN + Unrolled GRU (`5`-beat) | Neural (CNN + RNN) | ESP32-S3 (`43.9 KB` arena) | Sequential 5-beat context |
| `5` | 1D-CNN (Morphology-Only) | Neural (CNN) | Ablation baseline | Proves necessity of RR branch for `S` |
| `10` | Tiny Transformer (`5`-beat) | Neural (Attention) | **Laptop / Colab Benchmark** | Teacher for `10kd` & attention ceiling |
| `10kd` | Distilled Student (CNN + RR) | Neural (KD) | ESP32-S3 candidate | Compact CNN distilled from `10` |
| `1` | Logistic Regression | Classical (`int8` C-port) | ESP32-S3 / PC | Minimal `< 1 KB` linear baseline |
| `4l` | Linear SVM | Classical (`int8` C-port) | ESP32-S3 / PC | Hyperplane linear baseline |
| `2` | Random Forest (`300` + `100` MCU) | Classical Ensemble | **Laptop / Colab Benchmark** + `2-MCU` | Full 300-tree ceiling + depth-capped port |
| `3x` | XGBoost (`300` trees) | Gradient Boosting | **Laptop / Colab Benchmark** | High-capacity tabular tree benchmark |
| `3l` | LightGBM (`300` trees) | Gradient Boosting | **Laptop / Colab Benchmark** | Fast histogram GBDT benchmark |
| `4r` | RBF SVM (`SVC`, `20k` stratified) | Kernel SVM | **Laptop / Colab Benchmark** | Non-linear kernel baseline |

## Common multi-task dataset

Nine public databases processed through one deterministic signal path (`360 Hz`, 4th-order zero-phase `0.5–40 Hz` Butterworth bandpass, per-record z-score normalization, `0.4 s` pre / `0.6 s` post R-peak windows):

- **`data/processed/master_common.npz`** — **2,868,545 beats** across 8 databases (`N`, `S`, `V`, `F`, `Q`, `U`) with provenance (`label_src`, `peak_src`, `beat_sym`, `rhythm_grp`, `dx`, `patient_id`, `split`).
- **`data/processed/master_train.npz`** — Colab beat bundle (**770,441 labelled rows**: `N, S, V, F, Q`, with `beat_sym` `L`/`R` preserved for 7-class extraction).
- **`data/.cache/colab/master_rhythm.npz`** *(also supported under `data/processed/`)* — Balanced 20-beat block 4-class rhythm bundle (**336,036 rows** across `SR, AFIB, AFL, OTHER` with discordant `Chapman`/`CPSC 2018` duplicate pairs excluded).
- **`data/processed/nstdb_noise.npz` & `nstdb_stress.npz`** — MIT-BIH Noise Stress Test Database (`25,578` stressed beats + noise bank for `--augment all,shift` and SNR robustness testing).

| Database | Beats | N | S | V | F | Q | U | fit / val / test |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| MIT-BIH Arrhythmia | 109,436 | 90,581 | 2,780 | 7,235 | 802 | 8,038 | 0 | 40,727 / 10,265 / 58,444 |
| PTB-XL | 242,785 | 53,775 | – | – | – | – | 189,010 | 169,573 / 24,247 / 48,965 |
| Chapman-Shaoxing | 548,056 | 66,402 | – | – | – | – | 481,654 | 384,449 / 54,150 / 109,457 |
| MIT-BIH Atrial Fibrillation *(25-rec local subset of the official 234 — supplementary)* | 1,130,164 | – | – | – | – | – | 1,130,164 | 806,399 / 105,763 / 218,002 |
| SVDB | 184,483 | 162,246 | 12,196 | 9,939 | 23 | 79 | 0 | 130,747 / 18,174 / 35,562 |
| INCART | 175,783 | 153,596 | 1,958 | 20,004 | 219 | 6 | 0 | 131,668 / 13,062 / 31,053 |
| CPSC 2018 | 137,706 | 16,506 | – | – | – | – | 121,200 | 97,200 / 13,710 / 26,796 |
| Challenge 2017 | 340,132 | 164,056 | – | – | – | – | 176,076 | 237,671 / 34,520 / 67,941 |
| **All** | **2,868,545** | **707,162** | **16,934** | **37,178** | **1,044** | **8,123** | **2,098,104** | 1,998,434 / 273,891 / 596,220 |

**Integrity & verification:**
- `src/data/validate_master.py` passes **20 / 20** checks (schema, finite windows, provenance, duplicate grouping of `339` groups / `683` records, and bit-exact MIT-BIH v1 match).
- `src/data/audit_master.py` independently verifies raw checksums & rebuilds signals/labels (**25 / 25** checks pass).
- `src/data/audit_all_records.py` rebuilds **2,868,545** windows directly from raw files.

> Full dataset specification & download instructions: [`project-guides/07-all-9-ecg-datasets-explained.md`](project-guides/07-all-9-ecg-datasets-explained.md) · [`project-guides/09-how-common-dataset-preprocessing-works.md`](project-guides/09-how-common-dataset-preprocessing-works.md)

## Dataset & evaluation protocol

- **Patient-wise splitting:** Same patient's beats never cross splits (except the documented MIT-BIH `201/202` split kept for standard DS1/DS2 literature comparability; `duplicates.py` locks all byte-identical copies across Chapman, CPSC 2018, and Challenge 2017 to one split).
- **4 standardized evaluation test sets (`common_data.TESTS`):**
  - **Test A (`mitbih`)**: MIT-BIH test set (DS2 + `102/104/107/217`, or `beat7` override keeping `217` in test while `102/104` go to fit & `107/207` go to val so `Q` and `L` appear in all 3 splits).
  - **Test B (`common`)**: Test A + confirmed-normal PTB-XL & Chapman test beats.
  - **Test C (`svdb_incart`)**: Expert-labelled SVDB & INCART test beats (cross-hospital generalization).
  - **Test D (`cpsc_challenge`)**: CPSC 2018 & Challenge 2017 test beats.
- **Primary metrics:** Macro-F1 (class-balanced priority), accuracy, per-class Precision/Recall/F1, confusion matrices, `.tflite` / C-port byte size, TFLM SRAM arena, and median/p95 inference latency.

## Arrhythmia categories & 3-layer detection

CardioEdgeAI detects clinically relevant arrhythmias across **3 coordinated layers** (implemented in [`src/evaluation/live_analyze.py`](src/evaluation/live_analyze.py) and `website/`):

| Layer | Task / Engine | Classes / Patterns Detected |
|---|---|---|
| **1. Beat Model** | `beat` (3-class) or `beat7` (7-class) | `N` (Normal), `L` (LBBB), `R` (RBBB), `S` (PAC / Supraventricular), `V` (PVC / Ventricular), `F` (Fusion), `Q` (Paced / Unknown) |
| **2. Rhythm Model & Rate Engine** | `rhythm` (4-class balanced, prioritizing sequence `9`/`10`) + orthogonal `HR` rules | `SR` (Sinus Rhythm), `AFIB` (Atrial Fibrillation), `AFL` (Atrial Flutter), `OTHER` (`SVT` / `WPW` / etc.); Rate Engine reports `BRADY` (`< 60 BPM`) and `TACHY` (`> 100 BPM`) independently |
| **3. Pattern Rules** | Deterministic sequence & RR rules | `Ventricular Tachycardia (VT)` (`>= 3` consecutive `V`), `Bigeminy` / `Couplet`, `Sinus Pause / Arrest` (`RR > 2.0 s`), `SVT Run` |

> Full 16-category clinical breakdown and single-lead feasibility: [`project-guides/05-arrhythmia-types-and-detection-plan.md`](project-guides/05-arrhythmia-types-and-detection-plan.md).

## Live web dashboard & upload lab

To start the interactive dashboard and Python inference backend locally, execute the launch script from the repository root:

```bash
./tools/launch_web.sh
```

`launch_web.sh` runs `tools/optimize_models.py`, refreshes `website/data/models.json` & `website/js/models-data.js` via `tools/export_web_models.py`, and serves `http://localhost:8080`:

- **`index.html` (Live ECG Analyzer):** Accepts real ECG recordings and runs inference across all trained `float32` and `INT8` models (`POST /api/analyze`), displaying the ECG trace with R-peak/class markers, 3-layer arrhythmia evaluation, and a printable ECG report.
- **`models.html` (Model Benchmark Lab):** Three dedicated tabs populated directly from `models/trained_models/` and `models/optimized_models/`:
  1. **Trained Models** — Cross-dataset Macro-F1, accuracy, confusion matrix, and training metadata across Tests A–D.
  2. **Optimized Models (ESP32-S3)** — Full-INT8 size, compression ratio, TFLM arena usage vs 48 KB limit, and `.h` / `.tflite` artifacts.
  3. **Comparison (Trained vs Optimized)** — Side-by-side float vs INT8 accuracy/size retention.

**Accepted upload formats (`index.html`):** `.dat` + `.hea` (WFDB), `.mat` + `.hea`, `.csv`, `.mat`, `.edf`, `.txt`, `.wav`, and `.zip` archives.

> Usage and format guide: [`website/README.md`](website/README.md) · [`project-guides/20-how-to-test-models-live-with-ecg-uploads.md`](project-guides/20-how-to-test-models-live-with-ecg-uploads.md).

## Key research findings

| # | Finding | Evidence |
|---|---|---|
| 1 | **Morphology alone cannot detect S beats inter-patient** — supraventricular ectopy is defined by *premature timing*. Adding 4 compact RR scalars tripled S-F1 (`0.10 → 0.30`). | [`project-guides/12-all-models-and-architectures-compared.md`](project-guides/12-all-models-and-architectures-compared.md) |
| 2 | **Standard textbook R-detector defaults miss beats after bandpass filtering**: Pan-Tompkins scored `F1 = 0.63` on filtered signals (~1/3 beats missed); NeuroKit achieved `0.93`. | [`src/evaluation/r_detector_eval.py`](src/evaluation/r_detector_eval.py) |
| 3 | **Oversampling improves float accuracy at the expense of quantization stability** — v2 reached `0.718` float but degraded under INT8 PTQ across tested calibration sets. | [`src/models/cnn_v2.py`](src/models/cnn_v2.py) |
| 4 | **TFLite cannot integer-quantize `Conv1D`-first graphs** (`conv.cc input->dims->size != 4`); using `Conv2D((1,k))` resolves INT8 calibration cleanly. | [`project-guides/18-how-int8-quantization-and-esp32-headers-work.md`](project-guides/18-how-int8-quantization-and-esp32-headers-work.md) |
| 5 | **Quantization acted as a mild regularizer** — INT8 marginally outperformed float on both v1 and common-DB Model 6 (`0.7381 → 0.7389` Macro-F1). | [`models/optimized_models/reports/optimization_summary.json`](models/optimized_models/reports/optimization_summary.json) |
| 6 | **Single-detector heuristics are insufficient for database ground-truthing.** On 10-s strips `neurokit` loses fast SVT rhythms (`0.75` sensitivity `> 167 bpm`), whereas a 3-detector consensus reaches `F1 = 0.9948`. | [`src/evaluation/peak_detector_eval.py`](src/evaluation/peak_detector_eval.py) |
| 7 | **A record-level diagnosis is not a beat label.** "PVC" on a 10-s record does not locate individual ectopic beats; accordingly, only confirmed-normal records contribute `N` beats, keeping others as `U` with diagnosis metadata (exploited weakly via Attention-MIL in `train_mil.py`). | [`src/data/convert_ptbxl.py`](src/data/convert_ptbxl.py) |
| 8 | **The common format maintains cross-database consistency.** A baseline trained on MIT-BIH DS1 alone classifies `97.7%` of PTB-XL's and `95.6%` of Chapman's confirmed-normal test beats as `N`. | [`src/evaluation/cross_dataset_sanity.py`](src/evaluation/cross_dataset_sanity.py) |

## Colab notebooks

Interactive previews and full GPU multi-task training notebook (packaged with [`tools/colab_bundle.sh`](tools/colab_bundle.sh)):

| Notebook | Contents |
|---|---|
| [MIT-BIH Preview](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/MIT_BIH_Preview_Colab.ipynb) | Raw ECG, filtering, R-peaks, N/S/V beat windows, patient table |
| [Datasets Preview](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Datasets_Preview_Colab.ipynb) | AFDB episodes, PTB-XL 12-lead ECGs + diagnoses, Chapman-Shaoxing |
| [Arrhythmia Graphs](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Arrhythmia_Types_Colab.ipynb) | ECG graphs of 19 arrhythmia types (self-contained) |
| [Train Models](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Train_Common_Colab.ipynb) | **Multi-task 13-model trainer** (`beat7+rhythm`, `all`, `beat`, `beat7`, `rhythm`): runs all `7` Neural + `6` Classical/Benchmark models (`1..10kd`) plain & augmented in isolated per-model processes, executes `tools/optimize_models.py`, syncs incrementally 1-by-1 to Drive `live/`, and integrates locally via `tools/colab_takeback.sh` |

## Repository structure

```
CardioEdgeAI/
├── data/                   # raw PhysioNet DBs, master_common.npz, master_rhythm.npz, nstdb_*.npz (git-ignored)
├── src/
│   ├── config.py           # constants: 360 Hz, bandpass, AAMI maps, DS1/DS2 splits, seed
│   ├── data/               # 9 DB converters, build/slim/validate/audit master, 0.05 Hz preprocessing, cardiotouch adapter
│   ├── features/           # 35 handcrafted RR + morphology features
│   ├── models/             # candidates (5..10kd), common_data (beat/beat7/rhythm), train_common_nn/classical, train_mil, train_1avb_sttc
│   └── evaluation/         # common_bench, common_report, live_analyze, noise_robustness, tflm_arena, mixing_checks
├── models/
│   ├── optimize.py         # quick entrypoint -> tools/optimize_models.py
│   ├── trained_models/     # per-model checkpoints & benchmark JSONs (plain/aug/beat7*/deploy)
│   ├── mil_models/         # Attention-MIL model & multi-label 'U'-strip report
│   ├── pipeline_005hz/     # MAX30003-mode (0.05 Hz) vs AD8232 (0.50 Hz) 1AVB/STTC benchmark models
│   └── optimized_models/   # Full-INT8 .tflite, C headers (*_model.h), optimization_summary.json
├── deploy/
│   ├── tflite/             # model.h exporter + latency benchmark
│   └── esp32/              # ESP32-S3 TFLite Micro firmware (CardioEdgeAI.ino + model.h)
├── website/                # Live ECG upload analyzer (index.html) & 3-tab Model Lab (models.html)
├── tools/                  # launch_web.sh, web_server.py, optimize_models.py, export_web_models.py,
│                           # build_common_all.sh, colab_bundle.sh, colab_takeback.sh, train_common_all.sh, tflm_arena.cc, drive_sync.sh
├── tests/                  # test_common_format.py, test_common_models.py, test_common_tasks.py,
│                           # test_live_pipeline.py, check_docs.py
├── notebooks/              # Colab previews + Train_Common_Colab.ipynb
├── machine/                # lab CardioTouch 3000 photos, manuals, electrode & acquisition protocol
├── docs/                   # PHASE1–7, RESULTS, DATASETS, COMMON_MODELS, LIVE_DEMO, thesis docx plans
├── project-guides/         # Step-by-step project workflow, models, Colab, hardware & live testing guides
├── requirements.txt        # pinned dependencies (Python 3.14 · TensorFlow 2.22.0)
└── CITATION.cff · LICENSE (MIT)
```

## Full reproduction guide

```bash
git clone https://github.com/md-rejoyan-islam/CardioEdgeAI.git
cd CardioEdgeAI
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
```

<details>
<summary>A — Quick v1 MIT-BIH N / S / V pipeline</summary>

```bash
python src/data/download_mitbih.py            # ~85 MB PhysioNet fetch
python src/data/preprocess.py                 # builds mitbih_nsv.npz
python src/features/classical.py              # LR + RF baselines
python src/models/cnn.py                      # v1 CNN (94.4% float)
python src/models/quantize.py                 # 23.8 KB INT8 + evaluation
python deploy/tflite/export_model_header.py   # regenerates ESP32 model.h
python tests/test_live_pipeline.py            # end-to-end live-path check
```

</details>

<details>
<summary>B — 9-database common format, Colab training & MCU optimization</summary>

```bash
# 1) Build all common datasets from data/raw/ (full step-by-step & failure recovery guide: data/raw/README.md)
./tools/build_common_all.sh --extract

# 2) Build Colab bundle (code.zip, master_train.npz, master_rhythm.npz, nstdb_*.npz)
bash tools/colab_bundle.sh
# Upload data/.cache/colab/ to Google Drive My Drive/cardio_colab/ and execute notebooks/Train_Common_Colab.ipynb

# 3) Local training & unit verification
python tests/test_common_format.py
python tests/test_common_models.py
python tests/test_common_tasks.py
tools/train_common_all.sh --only 6,7,8,9,10,10kd
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r

# 4) Retrieve Colab archives, optimize for ESP32-S3, and generate benchmark reports
bash tools/colab_takeback.sh cardio_results_plain.zip
python -I tools/optimize_models.py
python -I src/evaluation/common_report.py
```

</details>

<details>
<summary>C — Web dashboard & live ECG file testing</summary>

```bash
./tools/launch_web.sh
# Serves backend on http://localhost:8080/index.html and http://localhost:8080/models.html
```

</details>

## Deployment (ESP32-S3 + TFLite Micro)

| Hardware | Connection |
|---|---|
| ESP32-S3 DevKitC (`N16R8`) | USB → PC (bench test) or `5.00 V` regulated battery rail |
| AD8232 front end | `OUT` → `GPIO 4` (ADC1), `3V3`, `GND`; electrodes `RA/LA/RL` |

Firmware compilation requires Arduino IDE with the **esp32** board package and **TensorFlowLite_ESP32**. After flashing [`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) with the generated `_model.h` headers from `models/optimized_models/headers/`, real-time beat classifications stream over the Serial Monitor at `115200` baud.

> Firmware configuration and bring-up documentation: [`deploy/esp32/README.md`](deploy/esp32/README.md) · [`project-guides/22-how-to-flash-esp32-firmware-and-run-tests.md`](project-guides/22-how-to-flash-esp32-firmware-and-run-tests.md).

## Wearable hardware architecture

The wearable hardware assembly is documented below and will be physically constructed and tested in the hardware integration phase:

```
3.7 V LiPo ─► TP4056 ─► SPDT switch ─► MT3608 (5.00 V) ─► ESP32-S3 5V pin
                                                               │ (3.3 V LDO)
                                                    AD8232 ────┴─► OUT → GPIO 4
```

| Part | Choice | Indicative Price |
|---|---|---|
| MCU Board | ESP32-S3 N16R8 DevKit (512 KB SRAM, 8 MB PSRAM, 16 MB Flash, Wi-Fi) | `৳940–945` |
| ECG Front End | AD8232 kit (3 electrodes `RA/LA/RL`, leads-off detection) | `৳750–1,315` |
| Battery + Power | 3.7 V 1,500 mAh LiPo + TP4056 Type-C + SPDT + MT3608 + 100 µF cap | `~৳793–969` |
| **Core Electronics Total** | | **`≈ ৳2,500–3,200`** |

When powering or testing the wearable unit with electrodes placed on a human subject, battery-only isolated operation must be strictly maintained, and any USB/AC charger connection must remain physically disconnected.

> Detailed parts list, pinout schematics, OLED, and Wi-Fi UI specifications: [`project-guides/03-hardware-parts-sensors-and-cost-guide.md`](project-guides/03-hardware-parts-sensors-and-cost-guide.md) · [`project-guides/23-wearable-circuit-power-and-pinout-wiring.md`](project-guides/23-wearable-circuit-power-and-pinout-wiring.md) · [`project-guides/24-full-device-oled-and-wifi-dashboard-plan.md`](project-guides/24-full-device-oled-and-wifi-dashboard-plan.md).

## Reference lab equipment

External clinical reference data is acquired using the **Bionet CardioTouch 3000**: lab equipment photos, signal chain details, electrode placement guidelines, and recording protocols are documented in [`machine/README.md`](machine/README.md), [`machine/electrodes/README.md`](machine/electrodes/README.md), and [`machine/data-collection/README.md`](machine/data-collection/README.md).

## Live acquisition from the CardioTouch 3000

Detailed protocol: [`machine/data-collection/README.md`](machine/data-collection/README.md) · [`project-guides/20-how-to-test-models-live-with-ecg-uploads.md`](project-guides/20-how-to-test-models-live-with-ecg-uploads.md).

| Path | Mechanism | Status |
|---|---|---|
| **A — watch folder** | LAN → BMS-Plus → export CSV → auto-classified in ~1 s (`tools/watch_folder.py`) | Verified end-to-end with synthetic export |
| **B — web file upload** | Direct CSV/MAT/DAT/EDF upload in `website/index.html` (`POST /api/analyze`) | Verified end-to-end |
| **C — RS-232 capture** | `tools/serial_capture.py` logs raw serial frames | Logger implemented; hardware capture planned |
| **D — continuous wearable** | AD8232 + ESP32-S3 firmware | Firmware implemented; board validation planned next |

## Planned Next Steps & Operational Considerations

- **Full Colab `beat7+rhythm` training sweep:** Four common-DB plain models (`6, 7, 8, 9`) have been benchmarked locally; the complete 52-run `beat7 + rhythm` plain and augmented Colab sweep will be executed in the upcoming training phase and unpacked into `models/trained_models/` and `models/optimized_models/`.
- **`S` (PAC) & `beat7` rare-class generalization:** To mitigate inter-patient PAC recall limits and sparse `beat7` `Q` patient representation (`1` test patient), smoothed class weights, Focal Loss (`--loss focal`), rare-patient oversampling (`--oversample-rare`), `--augment all,shift`, and `Attention-MIL` (`train_mil.py`) have been implemented; full Colab sweep benchmarks and `Lead I ↔ Lead II` adaptation will be evaluated in subsequent iterations.
- **Physical ESP32-S3 hardware & CardioTouch 3000 clinical validation:** On-board latency, power consumption (`mW`), `50 Hz` mains rejection under real sensor operation, and clinical agreement against `Bionet CardioTouch 3000` recordings will be measured during the hardware and volunteer data-collection phase.
- **Low-frequency `STTC` & `1AVB` hardware support:** While the offline `0.05 Hz` `1AVB` and `STTC` software pipeline (`src/models/train_1avb_sttc.py`) is verified on wideband `PTB-XL`, deployment with `0.05 Hz` digital HPF requires migrating the analog `AD8232` (`0.5 Hz` HPF) front-end to a `MAX30003` SPI sensor in future hardware revisions.

## Ethics & safety

> Human ECG recordings for clinical validation should be acquired solely under clinician or technician supervision with documented informed consent and full anonymization prior to repository storage. Battery-only isolated power must be strictly enforced whenever electrodes contact human skin, as CardioEdgeAI is an academic research prototype and not a certified medical device.

## References

Supported by a curated index of 85 related papers: Moody & Mark (2001, *MIT-BIH*), de Chazal et al. (2004, *DS1/DS2 & AAMI*), Jacob et al. (2018, *Integer Quantization*), David et al. (2021, *TensorFlow Lite Micro*), Goldberger et al. (*PhysioNet*), Wagner et al. (*PTB-XL*), Moody & Mark (*AFDB*), Zheng et al. (*Chapman-Shaoxing*), Makowski et al. (*NeuroKit2*).

## Project documentation

| Document | Contents |
|---|---|
| [`docs/CardioEdgeAI_Thesis_Master_Plan_BN.docx`](docs/CardioEdgeAI_Thesis_Master_Plan_BN.docx) | Thesis master plan (Bengali, 15 chapters) |
| [`project-guides/00-how-the-whole-project-works.md`](project-guides/00-how-the-whole-project-works.md) | Complete workflow, flowchart & step-by-step documentation index (`00`–`26`) |
| [`project-guides/02-market-ecg-devices-comparison.md`](project-guides/02-market-ecg-devices-comparison.md) | Market comparison of commercial portable/wearable ECG devices vs CardioEdgeAI |
| [`project-guides/06-beat-beat7-rhythm-and-arrhythmia-detection-guide.md`](project-guides/06-beat-beat7-rhythm-and-arrhythmia-detection-guide.md) | Complete `beat`, `beat7`, `rhythm` & 3-layer arrhythmia detection guide |
| [`project-guides/10-dataset-side-effects-and-mitigations.md`](project-guides/10-dataset-side-effects-and-mitigations.md) | Dataset side effects across the 9 databases (`SVDB 128 Hz`, `val_accuracy` alignment, record labels) & mitigations |
| [`project-guides/11-dataset-imbalance-domain-shifts-and-training-issues.md`](project-guides/11-dataset-imbalance-domain-shifts-and-training-issues.md) | Dataset imbalance, 6 non-count domain-shift/signal issues, implemented mitigations & upcoming work |
| [`project-guides/12-all-models-and-architectures-compared.md`](project-guides/12-all-models-and-architectures-compared.md) | Detailed model comparison (`1..10kd`, complementary modules & `S1–S5`) |
| [`project-guides/16-colab-notebook-cells-and-toggles-guide.md`](project-guides/16-colab-notebook-cells-and-toggles-guide.md) | Colab notebook internals, toggles & resume workflow |
| [`project-guides/18-how-int8-quantization-and-esp32-headers-work.md`](project-guides/18-how-int8-quantization-and-esp32-headers-work.md) | INT8 quantization, TFLM arena & C-header pipeline |
| [`project-guides/19-how-website-shows-benchmarks-and-all-arrhythmia-reports.md`](project-guides/19-how-website-shows-benchmarks-and-all-arrhythmia-reports.md) | Web 3-tab benchmarks, live report inspection & 3-layer arrhythmia detection note |
| [`project-guides/20-how-to-test-models-live-with-ecg-uploads.md`](project-guides/20-how-to-test-models-live-with-ecg-uploads.md) | Step-by-step web live upload & dataset testing guide |
| [`project-guides/25-complete-beginner-glossary-and-concepts-guide.md`](project-guides/25-complete-beginner-glossary-and-concepts-guide.md) | Technical reference glossary covering DSP, ML, TinyML & hardware concepts |
| [`project-guides/26-complete-end-to-end-dataset-to-website-commands.md`](project-guides/26-complete-end-to-end-dataset-to-website-commands.md) | Complete end-to-end CLI command guide from raw dataset common format to website launch |
| [`project-guides/28-production-audit-fixes-and-hardware-safety.md`](project-guides/28-production-audit-fixes-and-hardware-safety.md) | Production audit fixes, security hardening, USB safety interlock & Phase 2 prep |
| [`project-guides/29-research-backed-upgrades-and-paper-citations.md`](project-guides/29-research-backed-upgrades-and-paper-citations.md) | 65-paper review upgrades (XAI occlusion, RR AFib biomarkers, personalization, dilated TCN `Model 11`) |
| [`project-guides/30-threshold-calibration-and-false-alarm-metrics.md`](project-guides/30-threshold-calibration-and-false-alarm-metrics.md) | Per-class threshold calibration (`balanced` / `high_sensitivity` / `low_false_alarm`), Sensitivity/Specificity & FA/h |
| [`project-guides/31-rpeak-quantization-domain-shift-and-single-lead-limits.md`](project-guides/31-rpeak-quantization-domain-shift-and-single-lead-limits.md) | R-peak MWI validation, Float32→INT8 per-class F1 drop, domain shift & single-lead limits |
| [`project-guides/32-technical-risks-and-mitigations-summary.md`](project-guides/32-technical-risks-and-mitigations-summary.md) | **One-page summary:** known risks (leakage, parity, imbalance, bias, `beat7`, `4,000`-beat INT8 calib) & how we solved them |
| [`project-guides/33-clean-vs-full-category-ablation-plan.md`](project-guides/33-clean-vs-full-category-ablation-plan.md) | Test plan: Full (`16`) vs Clean (`10`/`12`) arrhythmia category ablation comparison |
| [`project-guides/34-phase1-to-phase3-evolution-and-final-setup.md`](project-guides/34-phase1-to-phase3-evolution-and-final-setup.md) | **Complete evolution (`v1` → `Phase 3`):** every change, Accuracy/Macro-F1 progression & final locked defaults |
| [`website/README.md`](website/README.md) | Web dashboard & supported ECG formats documentation |
| [`machine/README.md`](machine/README.md) | Lab CardioTouch 3000 machine & protocol |
| [`deploy/README.md`](deploy/README.md) | Deployment directory guide (TFLite header export, benchmark & ESP32 firmware) |
| [`deploy/esp32/README.md`](deploy/esp32/README.md) | ESP32-S3 firmware setup, BOM & memory budget |

---

<div align="center">

**License:** [MIT](LICENSE) · **Cite:** [`CITATION.cff`](CITATION.cff)

*Thesis project — Design and Implementation of a Low-Cost, Real-Time Wearable ECG Arrhythmia Detection System Using Quantized TinyML*

</div>
