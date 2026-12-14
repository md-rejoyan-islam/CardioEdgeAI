<div align="center">

# ❤️ CardioEdgeAI

**A low-cost, real-time wearable ECG arrhythmia detector built on quantized TinyML**

*Thesis — Design and Implementation of a Low-Cost, Real-Time Wearable ECG Arrhythmia Detection System Using Quantized TinyML*

[![License: MIT](https://img.shields.io/badge/License-MIT-007EC7.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](requirements.txt)
[![TensorFlow 2.22](https://img.shields.io/badge/TensorFlow-2.22-FF6F00?logo=tensorflow&logoColor=white)](requirements.txt)
[![Model](https://img.shields.io/badge/Model-23.8KB_INT8-success)](models/)
[![Accuracy](https://img.shields.io/badge/DS2_accuracy-94.3%25-brightgreen)](docs/RESULTS.md)
[![Macro-F1](https://img.shields.io/badge/Macro--F1-0.712-blue)](docs/RESULTS.md)
[![Dataset](https://img.shields.io/badge/Common_dataset-2.03M_beats-blueviolet)](docs/DATASETS.md)
[![Docs](https://img.shields.io/badge/docs-passing-brightgreen)](tests/check_docs.py)
[![Tests](https://img.shields.io/badge/e2e_tests-passing-brightgreen)](tests/test_live_pipeline.py)

*A 94 %-accurate N / S / V beat classifier in 23.8 KB of INT8, designed to run beat-by-beat on an ESP32-S3 — no cloud, no subscription, no PC.*

</div>

---

## 📖 Table of contents

1. ✅ [Status at a glance](#-status-at-a-glance)
2. 🧭 [Scope: three objectives](#-scope-three-objectives)
3. ❓ [Problem](#-problem)
4. ⚙️ [How it works](#%EF%B8%8F-how-it-works)
5. 🏆 [Results at a glance](#-results-at-a-glance)
6. 🧠 [Model architecture](#-model-architecture)
7. 📊 [Model comparison & roadmap](#-model-comparison--roadmap)
8. 📦 [Common beat-level dataset](#-common-beat-level-dataset)
9. 🗂️ [Dataset & evaluation protocol](#%EF%B8%8F-dataset--evaluation-protocol)
10. 🎯 [Eight arrhythmia categories](#-eight-arrhythmia-categories)
11. 🔍 [Key research findings](#-key-research-findings)
12. 📓 [Colab notebooks](#-colab-notebooks)
13. 📁 [Repository structure](#-repository-structure)
14. 🔁 [Full reproduction guide](#-full-reproduction-guide)
15. 🚀 [Deployment (ESP32-S3 + TFLite Micro)](#-deployment-esp32-s3--tflite-micro)
16. 🔌 [Wearable hardware plan](#-wearable-hardware-plan)
17. 🫀 [The lab machine](#-the-lab-machine)
18. 🔴 [Live data from the CardioTouch 3000](#-live-data-from-the-cardiotouch-3000)
19. ⚠️ [Limitations & future work](#%EF%B8%8F-limitations--future-work)
20. 🗺️ [Next steps — the four-stage pipeline](#-next-steps--the-four-stage-pipeline)
21. 🛡️ [Ethics & safety](#-ethics--safety)
22. 📚 [References](#-references)
23. 📁 [Project documentation](#-project-documentation)

---

## ✅ Status at a glance

Part of this roadmap is built and measured, part of it is still a plan. Every number in this README is either **measured in this repository** or explicitly marked as a target.

| Stage | Status |
|---|---|
| Beat classifier N / S / V — MIT-BIH → two-branch CNN → full-INT8 → TFLite Micro | ✅ done, measured |
| Common beat-level dataset — every beat of eight public databases in one file (2,868,545 beats) | ✅ built, validated, audited |
| ESP32-S3 firmware running on real hardware | 🟡 firmware written, bring-up pending |
| N / S / V on the common dataset — the six networks and six classical baselines, plain and with augmentation | 🟡 two networks retrained plain (models 6, 7); the rest not yet — the plan is in [Next steps](#-next-steps--the-four-stage-pipeline) |
| Rhythm, rate and conduction detectors (AFib, flutter, bradycardia, tachycardia, LBBB / RBBB) | 📝 labels ready, four-stage pipeline designed ([Next steps](#-next-steps--the-four-stage-pipeline)) — not built |
| Wearable hardware: battery, charger, boost converter | 📝 planned, bill of materials ready |
| Live web dashboard and OLED display, 50 Hz notch, battery gauge, sound alert | 📝 planned |
| Validation on recordings from the lab machine | 🟡 tooling and protocol ready, no recordings yet |

✅ done · 🟡 partly done · 📝 planned

## 🧭 Scope: three objectives

1. **Train a quantized TinyML model on public databases.** A model that fits in a few tens of kilobytes, trained on the open ECG databases MIT-BIH Arrhythmia, PTB-XL, MIT-BIH Atrial Fibrillation and Chapman-Shaoxing, all brought into one common beat-level format.
2. **Detect more than "normal or abnormal".** Beat-level PAC and PVC, rhythm- and rate-level AFib, atrial flutter, bradycardia and tachycardia, and conduction blocks — a TinyML model combined with RR-interval logic.
3. **Report live from a wearable of our own.** ECG front end + microcontroller + battery: live waveform, heart rate and a named alert, with no clinical machine, cloud or monthly fee in the loop.

| | Consumer ECG devices and smartwatch apps typically… | This project targets… |
|---|---|---|
| Analysis | a phone app or a cloud service | entirely on the microcontroller — nothing leaves the device |
| Findings | a verdict on a short rhythm strip | a class for every beat (N / S / V), plus rhythm, rate and conduction categories |
| Reporting | the device's own screen, or one phone OS | any phone or laptop browser, over the board's own Wi-Fi |
| Environment | hardware tuned for the market it was built for | 50 Hz mains rejection and rolling normalisation, for hot and humid use |
| Cost | — | about ৳2,500–3,200 for the core electronics (bill of materials below) |
| Source | closed | open source, MIT |

A device-by-device comparison (KardiaMobile, Apple Watch, Galaxy Watch, Teton myECGai, Contec PM10, Wellue) is in the thesis plan, chapter 01 — see [Project documentation](#-project-documentation).

## ❓ Problem

Cardiac arrhythmias are often intermittent, so reliable screening needs **continuous, long-term ECG monitoring**. Cloud-based deep learning is too large and power-hungry for wearable and edge hardware, which has only a few hundred KB of RAM and a battery that must last days. A wearable built for Bangladesh adds its own conditions: a 50 Hz mains grid, heat and sweat that loosen electrodes, and motion artefacts.

The question this project answers:

> *How small and fast can an accurate arrhythmia detector become — what accuracy survives INT8 quantization on real hardware — and can a device built from a few thousand taka report beat- and rhythm-level findings live, without a cloud?*

## ⚙️ How it works

```
ECG signal (single lead, 360 Hz)
        │
        ▼
Preprocessing ──── zero-phase 0.5–40 Hz Butterworth bandpass
                   per-record z-score normalization
        │
        ▼
Beat windows ───── R-peak centred: 0.4 s before / 0.6 s after = 360 samples
        │
        ▼
Two-branch model ─ morphology CNN  +  4 RR-timing features
        │
        ▼
INT8 quantization ─ full-integer, stratified calibration
        │
        ▼
Edge deploy ─────── TFLite Micro on ESP32-S3 · Serial output per beat
```

The same signal path is used for training, for the common dataset and in the firmware.

| Step | Stage | Status |
|---|---|---|
| 1 | **Databases** — MIT-BIH Arrhythmia · PTB-XL · MIT-BIH AF · Chapman-Shaoxing | ✅ |
| 2 | **One common format** — single lead, 360 Hz, same filter, R-peak windows, label provenance | ✅ |
| 3 | **TinyML** — beat N / S / V → full-INT8 23.8 KB → `model.h` | ✅ beat classes · 📝 rhythm, rate, conduction |
| 4 | **Wearable hardware** — battery → charger → boost → ESP32-S3, with the AD8232 front end | 📝 |
| 5 | **Live report** — beat class + RR logic → browser dashboard and OLED | 📝 |
| 6 | **Evaluation** — accuracy, latency, memory, power, comparison with the lab machine | 🟡 accuracy and laptop latency measured |

## 🏆 Results at a glance

Test set: **50,026 N / S / V beats from 26 MIT-BIH recordings** — the 22 recordings of the inter-patient DS2 set, plus records 102, 104, 107 and 217, which belong to neither DS1 nor DS2 (733 beats). None of these recordings was used for training or early stopping. Primary metric: macro-F1, because the classes are ~90 / 3 / 7 % imbalanced.

| # | Model | Params | Size | Acc | Macro-F1 | N F1 | S F1 | V F1 |
|---|---|---|---|---|---|---|---|---|
| 1 | 📐 Logistic Regression (RR + morphology) | — | ~2.9 KB | 84.3 % | 0.603 | 0.914 | 0.240 | 0.655 |
| 2 | 🌲 Random Forest (RR + morphology) | — | ~27 MB | 94.3 % | 0.650 | 0.971 | 0.100 | 0.880 |
| 3 | 🚫 1D CNN, morphology only *(rejected)* | 11,443 | — | 81.1 % | 0.522 | 0.888 | 0.042 | 0.634 |
| 4 | 🧠 1D CNN + RR branch (float32) | 11,571 | 211 KB | 94.4 % | 0.706 | 0.971 | 0.295 | 0.851 |
| 5 | 🧪 v2 float (S-oversampling, not deployed) | 11,571 | 211 KB | 93.7 % | **0.718** | 0.966 | **0.389** | 0.800 |
| 6 | 🏁 **v1, TFLite full-INT8 — deployed** | 11,571 | **23.8 KB** | **94.3 %** | 0.712 | 0.970 | 0.320 | 0.847 |

- 🗜️ INT8 quantization: **8.9× smaller** than the Keras training artifact (211 KB → 23.8 KB), within 0.1 point of the float model (macro-F1 0.706 → 0.712)
- 🎯 The deployed model recalls **98.0 %** of normal, **25.6 %** of supraventricular and **82.1 %** of ventricular beats — S is the hard class, as it is throughout the inter-patient literature
- ⚡ Laptop-replay latency: **0.02 ms/beat** (p95 0.04 ms, ~54,600 beats/s — real time needs 1–2)
- 🎯 Inference-time R-peak detector (NeuroKit): **F1 0.934** against the expert annotations of all 48 MIT-BIH records (50 ms tolerance)

> 📊 Every number, table and ablation: [`docs/RESULTS.md`](docs/RESULTS.md)

## 🧠 Model architecture

**11,571 parameters** (v1, deployed). The morphology branch uses `Conv2D` with `(1, k)` kernels on a `(batch, 1, time, 1)` tensor — mathematically identical to Conv1D, but required because TFLite's integer quantizer cannot calibrate a graph whose first op is Conv1D.

```
beat window (360 × 1)
  → Reshape(1, 360, 1)
  → Conv2D(16, (1,7)) → BN → ReLU → MaxPool(1,2)
  → Conv2D(32, (1,5)) → BN → ReLU → MaxPool(1,2)
  → Conv2D(64, (1,3)) → BN → ReLU → GlobalAvgPool   (64 features)
                                                      \
4 RR-timing scalars ────────────────────────────────→ concat → Dense(32)
                                                     → Dropout(0.3)
                                                     → Dense(3, softmax)
```

RR features (computed identically on the ESP32, fixed physiological normalization mean 0.8 s / std 0.3 s): pre-RR, post-RR, local mean of the 5 preceding RRs, pre/local ratio. Post-RR costs one beat of latency — a documented trade-off for the strongest S-class feature.

<details>
<summary>🔧 Training configuration</summary>

Adam 1e-3 · batch 256 · ≤ 25 epochs · early stopping (patience 8) on four patient-separated validation records (215/220/223/230) · class weights {N:0.6, S:8, V:2} · seed 42 — re-runs are bit-identical.

</details>

## 📊 Model comparison & roadmap

Four model families have been run on the test set; the rest of the roadmap is being filled in on the common dataset, and the rhythm classes get a model of their own (stage 4 of [Next steps](#-next-steps--the-four-stage-pipeline)).

| # | Model | Role | Size | Result on the test set | Status |
|---|---|---|---|---|---|
| 1 | 📐 Logistic Regression | the fastest baseline | ~2.9 KB | Acc 84.3 % · macro-F1 0.603 | ✅ `src/features/classical.py` |
| 2 | 🌲 Random Forest | the classical ceiling | ~27 MB — far too big for a microcontroller | Acc 94.3 % · macro-F1 0.650 | ✅ `src/features/classical.py` |
| 3 | 🚫 1D CNN, morphology only | ablation | 11,443 params | Acc 81.1 % · macro-F1 0.522 | ✅ rejected |
| 4 | 🧠 **Two-branch 1D-CNN + RR** — deployed | beat N / S / V | 11,571 params · 23.8 KB INT8 | Acc 94.3 % · macro-F1 0.712 | ✅ `src/models/cnn.py` |
| 5 | 🧪 Two-branch CNN, S-oversampled (v2) | ablation | 11,571 params | Acc 93.7 % · macro-F1 0.718 float, lost under INT8 | ✅ not deployed · `src/models/cnn_v2.py` |
| 6 | XGBoost / LightGBM | classical reference on the common dataset | MB-scale | — | 📝 |
| 7 | SVM | small-data reference | — | — | 📝 |
| 8 | Depthwise-separable 1D CNN (MobileNet-style) | the same job with fewer operations, for cheaper MCUs | ~10–25 KB INT8 (target) | — | 📝 |
| 9 | Tiny ResNet-1D | a deeper beat network, compared with the others on the common dataset | ~60–300 KB (target) | — | 📝 |
| 10 | CNN + GRU / LSTM · Transformer + knowledge distillation | sequence models that read five beats at a time — a candidate for the beat stage and for rhythm | student < 30 KB (target) | — | 📝 |
| — | Strip model: SR / AFib / AFL | stage 4 of the pipeline — a rhythm verdict on a 5–10 s piece of the signal | ~20–30 KB INT8 (target) | — | 📝 planned, [Next steps](#-next-steps--the-four-stage-pipeline) |

Sizes of the planned models are targets, not measurements.

<details>
<summary>📏 Rules every model in this project follows</summary>

- **Patient-wise split, always.** The same patient's beats never end up in both training and test (DS1 / DS2, or `patient_id` groups).
- **Class imbalance handled explicitly.** N ≈ 90 %, S ≈ 3 %, V ≈ 7 % in MIT-BIH: class weights {N: 0.6, S: 8, V: 2}, focal loss (γ = 2) or controlled oversampling — and the INT8 model is re-checked afterwards, because oversampling that helps float can break quantization.
- **Reproducible.** Seed 42; validation records 215 / 220 / 223 / 230 are held out for early stopping.
- **INT8 rules.** `Conv2D((1, k))` on a `(batch, 1, 360, 1)` tensor; 2,000 stratified calibration beats with the minority classes capped at 25 %; quantization-aware training if post-training quantization loses accuracy.
- **Reported metrics.** Macro-F1 as the primary metric, per-class precision / recall / F1 — and on hardware: model size (KB), tensor arena (KB), latency (ms/beat), power (mW).

</details>

## 📦 Common beat-level dataset

Eight public databases, one row per heartbeat, **2,868,545 rows (2.7 GB), in a single file**: `data/processed/master_common.npz`. Every beat of every record that has a signal is in it, and every label says where it came from.

| Setting | Value |
|---|---|
| Lead | one per database: MIT-BIH MLII wherever the record has it (46 of 48 records), PTB-XL / Chapman / CPSC 2018 / INCART lead II, SVDB and AFDB ECG1, Challenge 2017 the handheld recorder's single lead |
| Sampling rate | 360 Hz (500, 300, 257, 250 and 128 Hz records are resampled) |
| Band-pass | 4th-order zero-phase Butterworth, 0.5–40 Hz — identical to the training pipeline |
| Normalisation | z-score over the whole filtered record |
| Beat window | 144 samples (0.4 s) before and 216 (0.6 s) after the R peak |
| RR features | pre-RR, post-RR, mean of the 5 preceding RRs, pre/local ratio — scaled with mean 0.8 s and std 0.3 s |

| Database | Beats | N | S | V | F | Q | U | fit / val / test |
|---|---|---|---|---|---|---|---|---|
| MIT-BIH Arrhythmia | 109,436 | 90,581 | 2,780 | 7,235 | 802 | 8,038 | 0 | 40,727 / 10,265 / 58,444 |
| PTB-XL | 242,785 | 53,775 | – | – | – | – | 189,010 | 169,573 / 24,247 / 48,965 |
| Chapman-Shaoxing | 548,056 | 66,402 | – | – | – | – | 481,654 | 384,449 / 54,150 / 109,457 |
| MIT-BIH Atrial Fibrillation | 1,130,164 | – | – | – | – | – | 1,130,164 | 806,399 / 105,763 / 218,002 |
| SVDB | 184,483 | 162,246 | 12,196 | 9,939 | 23 | 79 | 0 | 130,747 / 18,174 / 35,562 |
| INCART | 175,783 | 153,596 | 1,958 | 20,004 | 219 | 6 | 0 | 131,668 / 13,062 / 31,053 |
| CPSC 2018 | 137,706 | 16,506 | – | – | – | – | 121,200 | 97,200 / 13,710 / 26,796 |
| Challenge 2017 | 340,132 | 164,056 | – | – | – | – | 176,076 | 237,671 / 34,520 / 67,941 |
| **All** | **2,868,545** | **707,162** | **16,934** | **37,178** | **1,044** | **8,123** | **2,098,104** | 1,998,434 / 273,891 / 596,220 |

The MIT-BIH, SVDB and INCART counts include their F and Q beats, which the N / S / V models leave out.

- **One row = one beat.** `X` is the 360-sample window, `r` the R-peak position, `y` the class `N / S / V / F / Q`, or `U` for *no trustworthy beat label*.
- **Every label has a provenance.** `label_src` (expert beat annotation · confirmed-normal record · none), `peak_src` (expert annotation · the database's automated markers · found on the signal), `beat_sym` (the original symbol), `rhythm` / `rhythm_grp` (harmonised to `SR / AFIB / AFL / BRADY / TACHY / OTHER`), `dx` (diagnosis codes), `dataset` / `record` / `patient_id`, and `split` with its `fit / val / test` masks.
- **Three databases are labelled beat by beat** — MIT-BIH, SVDB and INCART — and they hold all of the `S`, `V`, `F` and `Q` beats: the S class grew from 2,780 to 16,934 beats and V from 7,235 to 37,178. The other five state a diagnosis or a label for the whole record: a record that says "PVC" does not say *which* beats are ectopic. So only records that state nothing but *normal ECG* **and** whose detected beats form a normal rhythm contribute `N` beats — 5,111 PTB-XL records (53,775 beats), 5,834 Chapman records (66,402), 913 CPSC 2018 records (16,506) and 4,419 Challenge 2017 records (164,056). The rhythm rule: every RR interval inside 0.33–2.0 s, under 120 bpm on average, and at most one beat in ten that the inference-time detector does not confirm. Everything else is kept as `U` with its diagnosis, ready for rhythm-level work.
- **AFDB** marks beat positions with its own automated markers and carries the expert rhythm annotation (AFIB / AFL / …) resolved per beat. Its lead is undocumented, so it is a source of rhythms and RR intervals, not of morphology.
- **Splits are patient-wise.** MIT-BIH reproduces the v1 masks (DS1 → fit, four DS1 records → val, everything outside DS1 → test). PTB-XL uses the database's own `strat_fold` (1–7 / 8 / 9–10). INCART is split per patient (the 32 patients named in its headers). Chapman, AFDB, SVDB, CPSC 2018 and Challenge 2017 have no official split and are stratified 70 / 10 / 20 % by rhythm, beat class or reference label, one record being one patient. A recording that a database ships under two names — Chapman has 87, CPSC 2018 250, Challenge 2017 2, with byte-identical signal files — is one patient: its copies share a patient id and a split (`src/data/duplicates.py`).

The **Kaggle ECG Heartbeat** CSVs are deliberately not part of it: they are pre-segmented beats derived from MIT-BIH itself, with no R-peak index (so no RR features) and no patient ID (so a leakage risk if mixed into DS1 / DS2).

**R peaks.** MIT-BIH, SVDB and INCART come with beat positions; the record-level databases do not, so the peaks are found on the signal. The inference-time detector cannot simply be reused for that — on 10-second recordings it loses the fast rhythms — so the converters use a rule of three detectors (`common.combine_peaks`), scored on MIT-BIH cut into 10-second pieces against the expert annotations (EC57, 150 ms):

| Detector | Sensitivity | Precision | F1 |
|---|---|---|---|
| `neurokit` — the inference-time detector | 0.9762 | 0.9921 | 0.9841 |
| `pantompkins1985` | 0.9592 | 0.9255 | 0.9420 |
| `khamis2016` | 0.9976 | 0.9901 | 0.9939 |
| **`common.combine_peaks` — used** | **0.9964** | **0.9932** | **0.9948** |

**Checks.** `validate_master.py` passes its 20 checks on the current build (schema, finite windows, label provenance, one known R-peak source per database, every record present, physiologic RR intervals, every confirmed-normal record passing the rhythm rule, recordings shipped twice being one patient in one split, and the MIT-BIH N / S / V rows reproducing `mitbih_nsv.npz` beat for beat). An independent audit, `audit_master.py`, rebuilds signals and labels from the raw files without using the builder's code, and hashes every signal file to compare it with the publisher's checksums: **25 of 25 checks pass.** A third script, `audit_all_records.py`, rebuilds **every window of every record** from the raw files — 2,868,545 windows, all identical — and measures each record; it is what caught two damaged Chapman headers (JS01052, JS23074) whose beats had been cut from lead I instead of lead II. For the first, four-database build it caught three faults (record 114 read from the wrong lead, and 109 "normal" records whose beats were not a normal rhythm), which were fixed and the dataset rebuilt. Before SVDB, INCART, CPSC 2018 and Challenge 2017 were mixed in they were checked for patient overlap with MIT-BIH, lead polarity, annotation centring and detector agreement (`src/evaluation/mixing_checks.py`). A behavioural check: the v1 logistic-regression baseline, trained on MIT-BIH DS1 alone, calls **97.7 %** of PTB-XL's, **95.6 %** of Chapman's and **95.4 %** of CPSC 2018's confirmed-normal test beats `N` — databases it has never seen.

```python
from src.data import common

master = common.load_master(mmap_x=True)                                   # windows stay on disk
beats  = common.select(master, splits=("fit", "val"))                      # N / S / V beats
rhythm = common.select(master, datasets=("afdb", "chapman"), classes=None) # keeps U
```

**Noise.** The MIT-BIH Noise Stress Test Database is kept out of the master; it is turned into a noise bank and 25,578 stressed beats (`data/processed/nstdb_noise.npz`, `nstdb_stress.npz`) for noise augmentation and robustness tests.

**Models.** The thirteen models compared in this repository were trained on the first, four-database build of this file. On the eight-database build, models 6 and 7 are retrained (plain); the rest follow the plan in [Next steps](#-next-steps--the-four-stage-pipeline).

Full description — columns, rhythm-group table, split details, download commands: 📄 [`docs/DATASETS.md`](docs/DATASETS.md)

## 🗂️ Dataset & evaluation protocol

The v1 model is trained and tested on MIT-BIH alone:

| Set | Beats | N | S | V |
|---|---|---|---|---|
| 🏋️ DS1 fit (training) | 40,320 | 36,397 | 773 | 3,150 |
| 🛑 DS1 val (early stopping) | 10,250 | 9,442 | 170 | 638 |
| 🧪 Test | 50,026 | 44,742 | 1,837 | 3,447 |
| **Σ Total** | **100,596** | **90,581** | **2,780** | **7,235** |

- **Task** — beat classification into AAMI groups **N / S / V** (F and Q excluded in v1, reported as out of scope)
- **Inter-patient split** (standard DS1 / DS2) — DS1 trains and provides the validation records, DS2 tests. The test set also holds the four records that belong to neither set (102, 104, 107, 217 — 733 beats), as in every phase of this project
- **One documented exception** — MIT-BIH records 201 and 202 are two halves of one patient's tape, and the standard split puts them on opposite sides ("This record was taken from the same analog tape as record 201", says record 202's header). It is kept as it is so the DS2 numbers stay comparable with the literature; dropping record 202 gives a strictly patient-wise score, and `meta['patient_overlap']` in the common dataset records the case
- **Metrics** — accuracy, macro-F1 (primary), per-class P/R/F1, confusion matrices (`docs/results.json`)
- **Source** — [MIT-BIH Arrhythmia Database](https://physionet.org/content/mitdb/1.0.0/): 48 half-hour records, 360 Hz, cardiologist beat annotations

## 🎯 Eight arrhythmia categories

Three are detected by the deployed model today. The other five have their labels in the common dataset and are the next models to build.

| # | Category | Level | Where its labels are | Status |
|---|---|---|---|---|
| 1 | **N** — normal beat | beat | MIT-BIH beat annotation · every beat of a confirmed-normal PTB-XL (5,111 records) or Chapman (5,834 records) record | ✅ deployed — F1 0.970 |
| 2 | **S** — PAC / supraventricular | beat | MIT-BIH `S` (2,780 beats, the only beat-level source) · record-level: PTB-XL `PAC` (398 records) and `SVARR` (157), Chapman APB (1,312 records) | ✅ deployed — F1 0.320 |
| 3 | **V** — PVC / ventricular | beat | MIT-BIH `V` (7,235 beats) · record-level: PTB-XL `PVC` (1,143 records), Chapman VPB (294 records) | ✅ deployed — F1 0.847 |
| 4 | **Atrial fibrillation** | rhythm | AFDB, annotated beat by beat (510,030 beats in AFIB) · PTB-XL `AFIB` (1,514 records) · Chapman `164889003` (1,780 records) | 📝 labels ready, detector not built |
| 5 | **Atrial flutter** | rhythm | AFDB (11,711 beats) · PTB-XL `AFLT` (73 records) · Chapman `164890007` (8,060 records) | 📝 labels ready |
| 6 | **Sinus bradycardia** | rate | PTB-XL `SBRAD` (637 records) · Chapman SB `426177001` (16,559 records) | 📝 labels ready |
| 7 | **Sinus tachycardia** | rate | PTB-XL `STACH` (826 records) · Chapman ST `427084000` (7,255 records) | 📝 labels ready |
| 8 | **LBBB / RBBB** — bundle branch block | conduction | MIT-BIH beat symbols `L` (8,071 beats) and `R` (7,255) · PTB-XL `CLBBB` (536 records) and `CRBBB` (541) · Chapman `164909002` (240 records) and `59118001` (649) | 📝 labels ready |

Also in the databases, for a later extension: fusion beats (MIT-BIH `F`, Chapman VFW), first-degree AV block (PTB-XL `1AVB`, Chapman `270492004`), supraventricular tachycardia (Chapman SVT) and paced beats (MIT-BIH `/`, PTB-XL `PACE`).

## 🔍 Key research findings

| # | Finding | Evidence |
|---|---|---|
| 1️⃣ | **Morphology alone cannot detect S beats inter-patient** — supraventricular ectopy is defined by *premature timing*. Adding 4 cheap RR scalars tripled S-F1 (0.10 → 0.30) | `docs/PHASE4.md` |
| 2️⃣ | **The textbook R-detector default is a trap**: Pan-Tompkins scored F1 = 0.63 on filtered signals (missed ~⅓ of beats); NeuroKit's scored 0.93 — the largest end-to-end accuracy fix | `src/evaluation/r_detector_eval.py` |
| 3️⃣ | **Oversampling buys float accuracy and sells quantization robustness** — v2 hit 0.718 float but collapsed under INT8 PTQ under *every* calibration strategy | `docs/RESULTS.md` |
| 4️⃣ | **TFLite cannot integer-quantize Conv1D-first graphs** (`conv.cc input->dims->size != 4`) — the `Conv2D((1,k))` pattern fixes it for free | `docs/PHASE5.md` |
| 5️⃣ | **Quantization acted as a mild regularizer** — INT8 marginally outperformed float on the deployed model | `docs/RESULTS.md` |
| 6️⃣ | **The inference-time R detector is the wrong tool for labelling a database.** On 10-second pieces `neurokit` finds no peak at all in fast SVT rhythms (sensitivity 0.75 above 167 bpm; 65 Chapman records came out empty). A rule of three detectors reaches F1 0.995 and is what the converters use | `src/evaluation/peak_detector_eval.py` |
| 7️⃣ | **A record-level diagnosis is not a beat label.** "PVC" on a 10-second record does not say which beats are ectopic — so only records that state nothing but *normal ECG* contribute `N` beats, and everything else is kept unlabelled with its diagnosis | `src/data/convert_ptbxl.py` |
| 8️⃣ | **The common format converts what it claims.** A baseline trained on MIT-BIH DS1 alone calls 97.7 % of PTB-XL's and 95.6 % of Chapman's confirmed-normal test beats `N` — databases it has never seen | `src/evaluation/cross_dataset_sanity.py` |

## 📓 Colab notebooks

Interactive previews — each link opens directly in Google Colab (no setup needed) — and one notebook that trains the project's networks on a GPU (it needs the upload folder `tools/colab_bundle.sh` makes):

| Notebook | Contents |
|---|---|
| [![Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/MIT_BIH_Preview_Colab.ipynb) [MIT-BIH Preview](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/MIT_BIH_Preview_Colab.ipynb) | Raw ECG, filtering, R-peaks, N/S/V beat windows, patient table |
| [![Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Datasets_Preview_Colab.ipynb) [Datasets Preview](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Datasets_Preview_Colab.ipynb) | afdb AF episodes, PTB-XL 12-lead ECGs + diagnoses, Chapman-Shaoxing |
| [![Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Arrhythmia_Types_Colab.ipynb) [Arrhythmia Graphs](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Arrhythmia_Types_Colab.ipynb) | ECG graphs of 19 arrhythmia types (self-contained, runs in seconds) |
| [![Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Train_Common_Colab.ipynb) [Train Models](https://colab.research.google.com/github/md-rejoyan-islam/CardioEdgeAI/blob/main/notebooks/Train_Common_Colab.ipynb) | The six networks chosen for the project, trained on the common dataset with the laptop's code and recipe; `tools/colab_takeback.sh` brings the results back and times them again on the laptop |

## 📁 Repository structure

```
CardioEdgeAI/
├── 📂 data/                # raw PhysioNet databases + processed beats + common dataset (git-ignored)
├── 📂 src/
│   ├── ⚙️ config.py        # all constants: rates, windows, AAMI map, splits, seed
│   ├── 📂 data/            # download · common format (convert_*, build, validate) · preprocess · cardiotouch adapter
│   ├── 📂 features/        # classical baselines (RR + morphology features)
│   ├── 📂 models/          # v1 CNN · v2 ablation · INT8 quantization
│   └── 📂 evaluation/      # metrics/reports · R-peak detector studies · cross-dataset sanity
├── 📂 deploy/
│   ├── 📂 tflite/          # model.h exporter + latency benchmark
│   └── 📂 esp32/           # TFLite Micro firmware + generated model.h
├── 📂 machine/             # the lab ECG machine (photos · manuals · electrodes · protocol)
├── 📂 tools/               # watch-folder classifier · RS-232 capture · training runner · Colab bundle
├── 📂 tests/               # e2e live-pipeline test · common-format unit tests · docs checker
├── 📂 notebooks/           # self-contained Colab previews · GPU training notebook
├── 📂 docs/                # phase reports · results · datasets · thesis plan (Bengali) · figures
├── 📄 requirements.txt     # pinned (Python 3.14 · TF 2.22.0rc0)
├── 📄 CITATION.cff · LICENSE (MIT)
```

## 🔁 Full reproduction guide

> 💡 Environment: Python 3.14+, CPU-only. The N / S / V pipeline needs only MIT-BIH (~90 MB) and about 2 GB of disk; training the CNN takes **~3 minutes** on a modern laptop. Building the common dataset additionally needs the other seven databases (about 19 GB with the archives) and writes a 2.7 GB master file. Training its six networks takes half an hour to an hour per beat network on this laptop, and many times that for the two sequence models — `notebooks/Train_Common_Colab.ipynb` trains them on a GPU.

```bash
git clone https://github.com/md-rejoyan-islam/CardioEdgeAI.git
cd CardioEdgeAI
py -m venv .venv && .venv\Scripts\activate    # or your usual python
pip install -r requirements.txt
```

Pinned in `requirements.txt`: wfdb 4.3.1 · neurokit2 0.2.13 · numpy 2.5.2 · scipy 1.18.1 · scikit-learn 1.9.1 · TensorFlow 2.22.0rc0.

<details>
<summary>🫀 A — The N / S / V model (each step prints its own results)</summary>

```bash
py src/data/download_mitbih.py            # 1️⃣  ~85 MB PhysioNet fetch
py src/data/visualize.py                  # 2️⃣  signal-quality figures
py src/data/preprocess.py                 # 3️⃣  builds the beat dataset
py src/features/classical.py              # 4️⃣  LR + RF baselines
py src/models/cnn.py                      # 5️⃣  v1 model (94.4 % float)
py src/models/cnn_v2.py                   # 6️⃣  ablation model (0.718, float)
py src/evaluation/r_detector_eval.py      # 7️⃣  detector comparison (~10 min)
py src/models/quantize.py                 # 8️⃣  23.8 KB INT8 + interpreter eval
py deploy/tflite/export_model_header.py   # 9️⃣  regenerates ESP32 model.h
py deploy/tflite/benchmark.py             # 🔟  latency benchmark
py tests/test_live_pipeline.py            # ✅  full live-path test (must pass)
```

</details>

<details>
<summary>📦 B — The common beat-level dataset (download commands are in <a href="docs/DATASETS.md">docs/DATASETS.md</a>)</summary>

```bash
py src/data/extract_archives.py             # 1️⃣  downloaded zips -> data/raw/<database>
py src/data/convert_mitdb.py --workers 4    # 2️⃣  eight converters, each resumable
py src/data/convert_ptbxl.py                #      parts -> data/.cache/
py src/data/convert_chapman.py
py src/data/convert_afdb.py
py src/data/convert_svdb.py --workers 4
py src/data/convert_incartdb.py --workers 4
py src/data/convert_cpsc2018.py
py src/data/convert_challenge2017.py
py src/data/convert_nstdb.py                #      noise bank + stressed beats
py src/data/build_master.py                 # 3️⃣  -> data/processed/master_common.npz
py -I src/data/duplicates.py                #      recordings shipped twice: one patient, one split
py src/data/validate_master.py              # 4️⃣  20 checks, exits 1 on a failure
py src/data/audit_master.py                 #      the independent audit, 25 checks
py src/data/audit_all_records.py            #      every window of every record, rebuilt
py src/evaluation/cross_dataset_sanity.py   # 5️⃣  the v1 baseline on the new databases
py src/evaluation/peak_detector_eval.py     # 6️⃣  R-peak rule vs expert annotations
py tests/test_common_format.py              # ✅  unit tests, needs no database
py tests/test_common_models.py              #      the int8 ports, the RBF sample and the sequence models' batches
tools/train_common_all.sh --only 6,7,8,9,10,10kd     # 9️⃣  the six networks chosen for the project (hours; resumes)
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r      #      then the classical baselines (about half an hour)
tools/train_common_all.sh --only 6,7,8,9,10,10kd --augment all --tag aug     # again, with noise / rate / polarity augmentation
tools/colab_takeback.sh cardio_results_plain.zip     #      or a run from the Colab notebook: unpacked, timed again here
py -I src/evaluation/common_report.py      # 🔟  -> docs/COMMON_MODELS.md
py -I src/evaluation/noise_robustness.py  #      noise, reversed polarity, stressed beats
py -I src/evaluation/test_c_by_database.py --tag aug  #      test C split: SVDB against INCART
```

</details>

Classify any exported recording directly:

```bash
py src/data/cardiotouch.py --file recording.csv       # .csv / .txt / .wav
py src/data/cardiotouch.py --file x.csv --fs 1000     # no time column
```

## 🚀 Deployment (ESP32-S3 + TFLite Micro)

| 🧰 Hardware | Connection |
|---|---|
| ESP32-S3 DevKitC | USB → PC |
| AD8232 front end | OUT → GPIO4, 3V3, GND; electrodes RA/LA/RL |

Software: Arduino IDE + **esp32** board package + **TensorFlowLite_ESP32** library. Upload `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`, open Serial Monitor @ 115200 — every detected beat prints `BEAT <N|S|V> conf=… rr_pre=… rr_post=…`.

<details>
<summary>📊 Memory budget & firmware pipeline</summary>

- 23.8 KB model (flash) + 48 KB tensor arena + 14.4 KB rolling buffer ≪ **512 KB** ESP32-S3 SRAM
- Firmware mirrors training exactly: same biquads, 10 s rolling z-score, fixed RR normalization, round-to-nearest int8 (verified equal to the Python eval path)
- Previous beat is classified on each new R peak (post-RR needs the next beat): one-beat latency at 1–2 classifications/s

</details>

The firmware today is the bench version: it prints every beat on Serial. The battery supply, the 50 Hz notch, the Wi-Fi dashboard, the OLED display and the leads-off check are the next step — see [Wearable hardware plan](#-wearable-hardware-plan).

Full details: 📄 [`docs/PHASE6.md`](docs/PHASE6.md) · 📄 [`deploy/esp32/README.md`](deploy/esp32/README.md)

## 🔌 Wearable hardware plan

📝 **Planned — not built yet.** This is the design the bench setup grows into, with the parts list and the measurement protocol for the thesis.

### Target build

```
3.7 V LiPo ─► TP4056 ─► SPDT switch ─► MT3608 ─► 5 V pin of the ESP32-S3
              charger +                  fixed             │ onboard regulator → 3.3 V
              protection                5.00 V             │
                                               AD8232 ─────┴─── 3.3 V rail · OUT → GPIO 4
```

The boost stage holds the supply at 5.00 V while the battery runs down from 4.2 V to 3.2 V, so the ADC reference does not move with the state of charge.

| Part | Choice | Indicative price |
|---|---|---|
| Board | **ESP32-S3 N16R8 DevKit** — 512 KB SRAM, 8 MB PSRAM, 16 MB flash, Wi-Fi | ৳940–945 |
| ECG front end | **AD8232 kit** — 3 electrodes (RA / LA / RL), leads-off output | ৳750–1,315 |
| Battery | 3.7 V 1,500 mAh LiPo (or an 18650 cell + holder) | ৳696–820 |
| Charger and protection | TP4056 Type-C module | ৳32–40 |
| Power switch | SPDT slide switch | ৳10–20 |
| Boost converter | MT3608 + 100 µF capacitor | ৳55–89 |
| **Core electronics** | | **≈ ৳2,500–3,200** |

On top of that, roughly ৳1,100–1,700 buys the lab kit: Ag/AgCl electrodes and alcohol pads, a breadboard and jumper wires, a soldering set and a multimeter, a buzzer and two push buttons. Prices are the ones surveyed from Bangladeshi retailers for the thesis plan — indicative, check before buying.

- **Sensor pin** — AD8232 `OUT` → **GPIO 4**, an ADC1 pin. ADC2 cannot be used while Wi-Fi is on.
- **Before first power-up** — set the MT3608 to **5.00 V with a multimeter**, with the board still disconnected.
- **Battery gauge** (planned) — the 5 V rail says nothing about the battery, so the charge is read through a 2 × 100 kΩ divider from the raw battery line into an ADC1 pin.
- **On a person, battery only** — never charge the device or connect USB while the electrodes are on a body.

<details>
<summary>🗄️ Alternative boards, sensors and displays</summary>

| Board | SRAM / flash | Wi-Fi | Price | Why consider it |
|---|---|---|---|---|
| **ESP32-S3 N16R8 DevKit** | 512 KB + 8 MB PSRAM / 16 MB | yes | ৳940–945 | the choice — room for the model, the signal buffers and the dashboard |
| ESP32-WROOM-32 (38-pin NodeMCU) | 520 KB / 4 MB | yes | ৳519 | the cheapest Wi-Fi board that runs the model |
| ESP32-C3 SuperMini | 400 KB / 4 MB | yes | ৳520–539 | smallest and cheap, but single-core RISC-V |
| Seeed XIAO ESP32-S3 | 512 KB + 8 MB PSRAM / 8 MB | yes | ৳2,298–2,500 | thumb-sized, with LiPo charger pads on board |
| STM32F411 Black Pill | 128 KB / 512 KB | no | ৳710 | Cortex-M4F — a low-power ARM comparison for the thesis |
| Raspberry Pi Pico (RP2040) | 264 KB / 2 MB | no | ৳500–950 | quiet ADC, two cores |
| Raspberry Pi Pico W | 264 KB / 2 MB | yes | ৳1,400–1,550 | the Pico with Wi-Fi |
| Raspberry Pi 4 | 2–8 GB | yes | ৳20,000–34,500 | not a wearable part: no ADC, amperes of current |

| Sensor | Output | Price | Note |
|---|---|---|---|
| **AD8232 kit** | analogue | ৳750–1,315 | used in this project |
| SparkFun AD8232 | analogue | ৳2,180 | original PCB, 3.5 mm electrode jack |
| DFRobot Gravity (AD8232) | analogue | ৳3,900 | shielded board, plug-in cable |
| MAX30003 | SPI, 18-bit | ৳4,000–5,500 | medical grade, imported; R detector on chip |
| ADS1292R | SPI, 24-bit, 2 channels | ৳4,500–6,000 | medical grade, imported; respiration too |

| Display | Price | Note |
|---|---|---|
| 0.96" / 1.3" OLED (SSD1306, SH1106) | ৳250–450 | planned — heart rate, category, battery and the waveform on the device (see below) |
| 1.8" / 2.4" colour TFT (ST7735, ILI9341) | ৳450–850 | optional: both OLED screens fit on one larger colour screen |
| **Wi-Fi web dashboard** | ৳0 | **planned** — the full report in any browser (see below) |

</details>

### Live signals in Bangladesh

| Condition | What it does to the signal | Countermeasure |
|---|---|---|
| Heat and sweat | pads loosen, the baseline wanders | alcohol prep and Ag/AgCl pads; the 0.5 Hz high-pass |
| 50 Hz mains | hum couples into the electrodes | battery-only operation; a 50 Hz notch in the firmware (planned) |
| Motion and muscle noise | false R peaks | the 40 Hz low-pass; sit still for 30–60 s; leads-off detection (planned) |
| A different front end (lab machine vs AD8232) | sensor domain shift | the same filter and rolling z-score in training and firmware; checked against the lab machine |

### Display: web dashboard and OLED (planned)

Both are planned. The board opens its own Wi-Fi network, and any phone or laptop opens `http://192.168.4.1` in its browser — no internet, no app, no particular phone OS. A small OLED on the device itself shows the essentials when no browser is open.

On the browser:

| # | Feature | What it shows |
|---|---|---|
| 1 | Named alert | the category that was found and its confidence — PAC, PVC, bradycardia, AFib … — with running counters |
| 2 | Live waveform | the filtered ECG, scrolling |
| 3 | BPM, RR interval, inference time | heart rate over the last beats, and the on-board latency |
| 4 | Battery | charge % and voltage |
| 5 | Sound alert | a buzzer on the device and a tone in the browser |
| 6 | Leads-off warning | a red banner when a pad comes loose |
| 7 | Report download | the session summary and a per-beat log as CSV / PDF |

On the OLED (128 × 64), two screens switched by a push button:

| Screen | What it shows |
|---|---|
| 1 — live ECG and alert (default) | a status bar with heart rate, the current category and the battery; the scrolling waveform; the last beat's class and the running counters |
| 2 — session summary | recording time and total beats, the count per category, battery voltage and the dashboard address |
| Alert | a lead-off message replaces the graph when a pad comes loose; a dangerous category flashes an inverted box for two seconds and sounds the buzzer |

### How long to record (planned protocol)

| Purpose | Duration | Why |
|---|---|---|
| Warm-up | the first 10–15 s of every session | the firmware's 10 s rolling z-score buffer has to fill before the readings mean anything — these seconds are not counted |
| Quick check, live demo | 30–60 s | enough clean beats for the waveform, a stable heart rate, the beat classes and a report |
| Lab validation against the machine | 1–2 min per person | more beats make the heart-rate and false-alarm comparison statistically meaningful |
| Hunting intermittent PAC / PVC / AFib | 5–15 min | ectopic beats often turn up only a few times a minute, or less |

### Hardware benchmarking protocol

| Metric | Measured so far | Target on the ESP32-S3 (to be measured) |
|---|---|---|
| Model in flash | 23.8 KB (24,352 bytes) | < 250 KB |
| Tensor arena (SRAM) | 48 KB reserved, ~40 KB needed | < 100 KB |
| Rolling 10 s signal buffer | 14.4 KB | no heap exhaustion |
| Inference latency | laptop CPU: 0.02 ms/beat (p95 0.04) | < 10 ms/beat expected at 240 MHz — far below the 600–1000 ms between beats |
| Power | — | current in three modes (idle / ADC, TinyML, Wi-Fi) with a multimeter or INA219, then the battery hours |
| PC ↔ MCU parity | firmware arithmetic checked equal to the Python path offline | ≥ 99 % identical classes on a replayed MIT-BIH record |
| On-board R-peak detector | — | scored on its own, separately from the Python detector |

Bring-up order: check 5.00 V ± 0.05 at the board and 3.3 V at the sensor on battery power → log latency and memory for at least 200 beats from a test signal, with no electrodes attached → profile the current with and without a browser connected → only then record on a person.

## 🫀 The lab machine

The external-validation data source — 📷 photos of the actual unit, its signal chain, ⚡ electrode physics & 12-lead placement, and the complete record-and-export protocol live in [`machine/`](machine/README.md) (includes a 🇧🇩 Bengali practical guide).

| Folder | Contents |
|---|---|
| [`machine/images/`](machine/images/) | Lab-unit photos (HEIC → JPG) |
| [`machine/manuals/`](machine/manuals/) | Practical guide (Bengali docx) |
| [`machine/electrodes/`](machine/electrodes/) | Electrode physics + 12-lead placement |
| [`machine/data-collection/`](machine/data-collection/) | Recording & export protocol |

## 🔴 Live data from the CardioTouch 3000

📄 Full guide: [`docs/LIVE_DEMO.md`](docs/LIVE_DEMO.md)

| Path | What | Status |
|---|---|---|
| **A — watch folder** 📁 | LAN → BMS-Plus → export CSV → auto-classified in ~1 s | ✅ **tested end-to-end** with a synthetic export |
| **B — RS-232 capture** 🔌 | `tools/serial_capture.py` logs raw bytes for protocol discovery | 🟡 logger ready |
| **C — continuous wearable** ⌚ | AD8232 + ESP32 firmware | 🟡 firmware written, board bring-up pending |

```bash
py tools/watch_folder.py --folder "C:/BMS-Plus/Exports"
```

### Two-step validation plan

| Step | What happens | What it proves |
|---|---|---|
| **1 — software only** | Volunteers are recorded on the lab machine under code IDs (SUBJ01, SUBJ02 …), keeping the waveform export and the PDF report. Lead II is decoded, brought to the common 360 Hz format and run through the float32 and INT8 models. | whether the model itself copes with local people and this machine — before any hardware is involved |
| **2 — live, with hardware** | The same people, with the ESP32-S3 + AD8232 on battery next to the machine. | the wearable in real conditions, its BPM and classes set against the machine's |

Machine settings for those recordings: AC filter 50 Hz (or off on battery), baseline on, low-pass 150 Hz or off; save on, auto-delete off. A pilot with 1–2 people comes first, then 20–30 volunteers. Without beat-by-beat cardiologist annotation the comparison is agreement on normal rhythms and the false-alarm rate — not a sensitivity for PAC / PVC / AFib.

Status: the protocol is written; `src/data/cardiotouch.py` reads CSV / text / WAV exports and **detects, but does not yet decode**, the machine's native SCP-ECG files; no recording has been collected.

## ⚠️ Limitations & future work

- **S remains the hard class** (deployed F1 0.32 @ precision 0.43, recall 0.26) — consistent with the inter-patient literature. Routes: QAT for the oversampled v2 (float F1 0.39), focal tuning, per-patient calibration
- **Only the beat classes exist as a model.** AFib, flutter, bradycardia, tachycardia and bundle branch block have labels in the common dataset, but no detector yet; of the models trained on the common dataset, only 6 and 7 are retrained on the eight-database build so far — the rest and the four-stage pipeline are in [Next steps](#-next-steps--the-four-stage-pipeline)
- **Only MIT-BIH is labelled beat by beat.** It is the sole source of S and V; PTB-XL and Chapman contribute confirmed-normal beats and record-level labels
- **One patient sits on both sides of the standard split** (records 201 / 202); a strictly patient-wise score has to drop record 202
- **On-board ESP32 latency and energy are not measured** — no board has been available so far; the laptop numbers leave 3–4 orders of magnitude of headroom
- **The firmware's derivative R detector is not the Python detector** and is not scored yet; it has no 50 Hz notch, leads-off detection or Wi-Fi yet
- **PTB-XL and Chapman R peaks are detected, not annotated** — the rule was measured on MIT-BIH (F1 0.995), not on those databases
- **AFDB's lead is undocumented** and its beat markers are automated: use it for rhythms and RR intervals, not morphology
- **CardioTouch external validation has zero recordings yet** — tooling and protocol are ready, the lab session produces the data

## 🗺️ Next steps — the four-stage pipeline

The eight categories of the scope ([above](#-eight-arrhythmia-categories)) are not one sixteen-class model. They are found at three different levels, so the device runs four stages, each with the right tool for its level:

```
ECG (single lead, 360 Hz)
   │
   ▼
1. Signal quality gate ──── rules, no model: lead-off, flat line, saturation, noise
   │                          a bad strip is reported as such, not classified
   ▼
2. Rate engine ──────────── rules, no model: heart rate from the RR intervals
   │                          bradycardia (< 60 bpm) · tachycardia (> 100 bpm)
   ▼
3. Beat model ──────────── the INT8 network of this repository: N / S / V per beat
   │
   ▼
4. Rhythm model ────────── a small INT8 network on a 5–10 s strip: SR / AFib / AFL
                              needs a few beats of context, not one
   │
   ▼
finding per beat + finding per strip → web dashboard / OLED
```

**Where it comes from.** The starting point was an architecture proposal read against the data and the firmware of this repository (2026-12-14). Its frame — four stages, each tool at its own level — held; several of its specifics did not, and the plan below is the corrected version. What was checked:

| Claim of the proposal | What the data says | Consequence |
|---|---|---|
| Widen the validation set with the unused `val` beats of the other databases | True that they are unused (61,361 labelled beats), but 96.5 % of them are `N` — and early stopping watches `val_accuracy`, not macro-F1 | Widening alone would stop on a set where calling everything `N` scores 96 %; the validation set has to change *together with* the metric (step 2) |
| Add LBBB / RBBB, paced and fusion beats to the beat model | `L` comes from 4 patients, `R` from 8; all 7,023 paced beats sit in the MIT-BIH **test** split — none to train on; WPW from 5 records | Not beat-level classes now. Paced beats would be a class with no training data; BBB goes to the strip model instead, on the record-level diagnoses (1,012 LBBB and 3,047 RBBB records) — step 4 |
| A learned signal-quality classifier on the Challenge 2017 `~` records and the stressed beats | The stressed beats all come from two MIT-BIH records; in heavy noise the peak detector finds no beat to classify | A rule gate first (lead-off, flat line, saturation, noise ratio) — it works where there is no beat, and needs no model |
| Rebuild every database with a 10 s rolling z-score and causal filters | Only 12 records have flattened beats, none of them labelled; PTB-XL and Chapman are 10 s records already | Not worth a 2.7 GB rebuild. The real gap is narrower: mains noise |
| Add a 50 Hz notch | True: the dataset's filter cuts 50 Hz by 18.6 dB, the firmware's biquads by 5.7 dB | Do it in the firmware — and, if the board shows hum, in training as augmentation |
| `< 80 KB` flash, `< 20 KB` RAM for all stages | One model's arena alone is budgeted at 48 KB in the firmware | Flash is fine; RAM has to be measured with two models resident |

**The order.** Four steps; each one leaves a measured result, so the work stops at any point with something to report.

| Step | What | Why this, why now | State |
|---|---|---|---|
| **1** | Finish the N / S / V comparison on the common dataset: the six networks and six classical baselines, plain and with `--augment all`; the noise, polarity and rate robustness that goes with it | It is the thesis's chapter 7 table. On the four-database build, reversed electrodes took model 6 from macro-F1 0.729 to 0.485; this run measures whether augmentation closes that gap | 🟡 models 6 and 7 trained plain, on the laptop; the rest not yet |
| **2** | A deployment variant of the beat model: validation on MIT-BIH **and** SVDB (843 `S` and 762 `V` beats more), early stopping on **macro-F1**; a 50 Hz notch in the firmware, and mains-noise augmentation if the board shows hum | Model 6 stopped at epoch 1, on a validation set of 170 `S` beats watched by accuracy; whether a wider set and macro-F1 change that is what this step measures | 📝 not started |
| **3** | The rule stages in the firmware: the signal-quality gate and the rate engine, each validated offline — the gate on the Challenge 2017 `~` records, the rate rules on `rhythm_grp` | Two categories cost no model at all, and this step depends on no other | 📝 not started |
| **4** | A rhythm model for SR / AFib / AFL — first on RR intervals alone, then on a downsampled 5–10 s strip — and, after it, bundle branch block from the record-level diagnoses | AFib and flutter are not visible in one beat; this is what puts AFDB, Chapman, PTB-XL, CPSC 2018 and Challenge 2017 to use | 📝 not started |

**Kept for later, on purpose.** Paced beats (no training data in the split), WPW (5 records), first-degree AV block and ST-T changes (record-level diagnoses; ST needs the 0.05 Hz high-pass of the MAX30003, not the AD8232's 0.5 Hz). They are listed as future work, not promised.

The commands of step 1 are in [Full reproduction guide, B](#-full-reproduction-guide).

## 🛡️ Ethics & safety

> ⚕️ Human ECG recordings for external validation are collected **under technician/clinician supervision, with informed consent, anonymized before touching this repository** (consent log kept offline). The AD8232 rig must run on battery/isolated power near a person — never on a charger or USB while electrodes are attached. **This is a research prototype, not a medical device.**

## 📚 References

A curated index of **85 related papers (46 full-text PDFs)** supports this project — LiteNet, ECG-TCN, TinyML arrhythmia classifiers, and the compression literature (Deep Compression, QAT, MCUNet, TFLite Micro). Key anchors:

- Moody & Mark (2001) — *The MIT-BIH Arrhythmia Database*
- de Chazal et al. (2004) — *Automatic classification of heartbeats using ECG morphology and heartbeat interval features* (DS1/DS2 protocol, AAMI grouping)
- Jacob et al. (2018) — *Quantization and training of neural networks for efficient integer-arithmetic-only inference*
- David et al. (2021) — *TensorFlow Lite Micro*

Databases and detectors used by the common format:

- Goldberger et al. (2000) — *PhysioBank, PhysioToolkit, and PhysioNet*
- Wagner et al. (2020) — *PTB-XL, a large publicly available electrocardiography dataset*
- Moody & Mark (1983) — *A new method for detecting atrial fibrillation using R-R intervals* (MIT-BIH Atrial Fibrillation Database)
- Zheng et al. (2020) — *A 12-lead electrocardiogram database for arrhythmia research covering more than 10,000 patients* (Chapman-Shaoxing)
- Pan & Tompkins (1985) — *A real-time QRS detection algorithm* · Khamis et al. (2016) — *QRS detection algorithm for telehealth electrocardiogram recordings* · Makowski et al. (2021) — *NeuroKit2*

## 📁 Project documentation

| 📄 Document | Contents |
|---|---|
| [`docs/PHASE1.md`](docs/PHASE1.md) | 1️⃣ Environment, dataset download, exploration figures |
| [`docs/PHASE2.md`](docs/PHASE2.md) | 2️⃣ Preprocessing pipeline & design decisions |
| [`docs/PHASE3.md`](docs/PHASE3.md) | 3️⃣ Classical baselines (logistic regression, random forest) |
| [`docs/PHASE4.md`](docs/PHASE4.md) | 4️⃣ CNN v1, the RR-branch finding, v2 addendum |
| [`docs/PHASE5.md`](docs/PHASE5.md) | 5️⃣ INT8 quantization + the Conv1D quantizer bug |
| [`docs/PHASE6.md`](docs/PHASE6.md) | 6️⃣ ESP32 firmware, benchmark, bring-up checklist |
| [`docs/PHASE7.md`](docs/PHASE7.md) | 7️⃣ CardioTouch validation protocol & analysis plan |
| [`docs/RESULTS.md`](docs/RESULTS.md) | 📊 Consolidated results, ablations, detector study |
| [`docs/DATASETS.md`](docs/DATASETS.md) | 📦 Databases, download commands, and the common beat-level dataset in full |
| [`docs/LIVE_DEMO.md`](docs/LIVE_DEMO.md) | 🔴 Live-data paths A/B/C, verified status |
| [`docs/CardioEdgeAI_Thesis_Master_Plan_BN.docx`](docs/CardioEdgeAI_Thesis_Master_Plan_BN.docx) | 🇧🇩 Thesis master plan (Bengali, 15 chapters): market analysis, the databases, common format, the eight categories, model comparison, hardware & bill of materials, benchmarking, lab validation, web dashboard, OLED display, recording duration |
| [`machine/README.md`](machine/README.md) | 🫀 The lab ECG machine documentation |
| [`deploy/esp32/README.md`](deploy/esp32/README.md) | 🚀 Firmware: bill of materials, software setup, memory budget, safety |

---

<div align="center">

**📄 License:** [MIT](LICENSE) · **📄 Cite:** [`CITATION.cff`](CITATION.cff)

*Thesis project — Design and Implementation of a Low-Cost, Real-Time Wearable ECG Arrhythmia Detection System Using Quantized TinyML*

</div>
