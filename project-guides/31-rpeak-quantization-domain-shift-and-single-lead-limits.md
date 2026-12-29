# 31 — R-Peak Validation, Quantization Drop, Domain Shift & Single-Lead Limits

*Quantitative audit covering four critical engineering and clinical limitations (`src/evaluation/audit_rpeak_quant_domain.py`, saved in `models/calibration/rpeak_quant_domain_audit.json`).*

---

## 1. R-Peak Detection Validation (ESP32 Causal vs MWI Upgrade vs Offline Consensus)

Wrong R-peaks corrupt **BPM, RR intervals, HRV, and beat/rhythm classification**. Auditing the exact causal detector from `CardioEdgeAI.ino` against MIT-BIH `.atr` expert ground truth (ANSI/AAMI EC57 `150 ms` tolerance) revealed large timing jitter (`61–86 ms`) and false triggers in the old 1-sample derivative detector — so we upgraded `CardioEdgeAI.ino` to a **Causal Pan-Tompkins-lite MWI detector** (`80 ms` squared-derivative moving-window integrator + `spki`/`npki` dual-adaptive threshold + `50 ms` peak-centering lock, `~310 bytes` static RAM).

| Stress Condition (Records) | Old ESP32 Causal F1 (Sens/PPV, Jitter) | **New ESP32 Causal-MWI F1 (Sens/PPV, Jitter)** | Offline 3-Detector Consensus F1 (Sens/PPV, Jitter) |
| :--- | :---: | :---: | :---: |
| **Normal baseline** (`100, 112, 113`) | `0.737` (`0.833/0.660`, `61 ms`) | **`1.000` (`1.000/1.000`, `7 ms`)** | `1.000` (`1.000/1.000`, `5 ms`) |
| **Frequent PVC** (`200, 208, 233`) | `0.949` (`0.967/0.931`, `37 ms`) | **`0.974` (`0.951/0.999`, `9 ms`)** | `1.000` (`1.000/1.000`, `9 ms`) |
| **Low-amp / drift QRS** (`105, 108`) | `0.560` (`0.625/0.507`, `73 ms`) | **`0.956` (`0.958/0.954`, `6 ms`)** | `0.958` (`0.922/0.997`, `6 ms`) |
| **Irregular / AFib** (`201, 202, 221, 222`) | `0.852` (`0.870/0.836`, `72 ms`) | **`0.987` (`0.973/1.000`, `8 ms`)** | `1.000` (`1.000/1.000`, `4 ms`) |
| **Electrode motion `12 dB`** (`100 + NSTDB em`) | `0.710` (`0.733/0.688`, `86 ms`) | **`1.000` (`1.000/1.000`, `7 ms`)** | `1.000` (`1.000/1.000`, `1 ms`) |
| **Electrode motion `6 dB`** (`100 + NSTDB em`) | `0.769` (`0.834/0.713`, `61 ms`) | **`1.000` (`1.000/1.000`, `7 ms`)** | `1.000` (`1.000/1.000`, `2 ms`) |

> **Impact:** Upgrading to **Causal-MWI v2** (`k=0.36`, `300 ms` refractory, `1.35 s` missed-beat decay + `2.5×` spike caps) cuts timing jitter by **`~10×` (`61–86 ms → 6–9 ms`)** and lifts **`low_amp_drift` F1 from `0.560 → 0.956`** — virtually matching offline 3-detector consensus (`0.958`) **entirely on-device on ESP32-S3!**

---

## 2. Quantization Accuracy Drop — `Phase 2` (`Float32 → INT8`, Per-Class F1)

Post-training INT8 quantization (PTQ) with `CALIBRATION_BEATS = 4000` affects architectures very differently. Below are exact measured MIT-BIH test Macro-F1 and per-class F1 deltas across the **`phase2`** neural models:

### A. Beat Models (`trained_models/phase2`, `N / S / V`)

| Model | Size (F32 → INT8) | F32 Macro-F1 | INT8 Macro-F1 | Δ | INT8 Per-Class F1 (`N / S / V`) | ESP32 Deployment Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`7`** *(DS-CNN, **DEPLOYED**)* | `29.4 → 22.6 KB` | **`0.781`** | **`0.760`** | `-0.020` | **`0.969 / 0.472 / 0.840`** | **Deployed ESP32 & Web Beat** (`DS2 F32: 0.7914`) |
| **`8`** *(Tiny ResNet)* | `132.1 → 56.5 KB` | `0.769` | **`0.750`** | `-0.018` | `0.967 / 0.411 / 0.872` | Approved INT8 alternative |
| **`6`** *(Two-Branch CNN)* | `50.5 → 24.0 KB` | `0.748` | `0.732` | `-0.016` | `0.964 / 0.366 / 0.865` | Approved INT8 fallback |
| **`11`** *(Tiny Dilated TCN)* | `89.1 → 46.3 KB` | `0.760` | `0.725` | `-0.036` | `0.962 / 0.380 / 0.832` | Approved INT8 |
| **`10kd`** *(Distilled Student)* | `50.2 → 24.3 KB` | `0.743` | `0.715` | `-0.028` | `0.972 / 0.350 / 0.822` | Approved INT8 |
| **`9`** *(CNN+GRU)* | `105.2 → 66.8 KB` | `0.777` | `0.720` | `-0.057` | `0.966 / 0.312 / 0.881` | Web `float32` preferred |
| **`10`** *(Transformer)* | `101.3 → 79.7 KB` | `0.764` | `0.692` | `-0.072` | `0.932 / 0.303 / 0.841` | Web `float32` preferred |

### B. Rhythm Models (`rhythm_models/phase2`, `SR / AFIB / AFL / OTHER`)

| Model | Size (F32 → INT8) | F32 Macro-F1 | INT8 Macro-F1 | Δ | INT8 Per-Class F1 (`SR / AFIB / AFL / OTHER`) | ESP32 Deployment Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`8`** *(Tiny ResNet, **DEPLOYED**)* | `132.2 → 56.5 KB` | `0.579` | **`0.526`** | **`-0.053`** | **`0.687 / 0.563 / 0.318 / 0.537`** | **Deployed ESP32 INT8 Rhythm** (`AFIB AUC: 0.9373`, `2.2 FA/h`!) |
| **`11`** *(Tiny Dilated TCN)* | `89.3 → 46.4 KB` | `0.563` | `0.450` | `-0.113` | `0.447 / 0.487 / 0.483 / 0.383` | Conditional INT8 (`Common F32: 0.622`) |
| **`10kd`** *(Distilled Student)* | `50.3 → 24.4 KB` | `0.565` | `0.367` | `-0.198` | `0.549 / 0.260 / 0.145 / 0.515` | **BLOCKED — requires QAT** |
| **`6` / `5`** | `~50 → 23–24 KB` | `0.482–0.513` | `0.271–0.283` | `-0.21 to -0.23` | `AFL`/`OTHER` drop | **BLOCKED — requires QAT** |
| **`9`** *(CNN+GRU)* | `105.4 → 66.9 KB` | **`0.608`** | `0.192` | **`-0.416`** | `0.667 / 0.002 / 0.101 / 0.000` | **Web `float32` ONLY** (`Common F32: 0.6405`) |
| **`7` / `10`** | `~30–101 → 23–80 KB` | `0.497–0.504` | `0.133–0.060` | **`-0.36 to -0.44`** | Severe collapse | **BLOCKED — requires QAT** |

**Mitigation status:**
- **Done:** Web/server defaults to `float32.tflite`; ESP32 flashed/compiled headers use **`phase2/7` (`22.6 KB`)** + **`phase2/8` (`56.5 KB`)**; `CALIBRATION_BEATS = 4000` applied across all 33 Phase 2 models; `esp32_deployment_policy.json` enforces approved vs blocked INT8 list.
- **Next (V2):** Run **Quantization-Aware Training (QAT)** via `src/models/train_qat.py` in Python 3.11/3.12 for `rhythm_9` / `rhythm_10kd` / `rhythm_11`.

---

## 3. Dataset Domain Shift & Resampling Loss

### A. Does Resampling `128 Hz → 360 Hz` Destroy QRS Energy?
Measured roundtrip `360 Hz → 128 Hz → 360 Hz` on MIT-BIH `100, 200, 209`:
- **Mean waveform correlation:** **`0.99945`**
- **Energy loss inside our `0.5–40 Hz` diagnostic band:** **`< 0.4%`** (`0.5–15 Hz: -0.25%`, `15–25 Hz: -0.36%`, `25–40 Hz: -0.25%`)
- **Energy loss above `40 Hz` (`40–64 Hz`):** **`10.23%`** (irreversible high-frequency loss — e.g. ultra-sharp pacemaker spikes / fine notching above Nyquist/2)

> **Key insight:** Inside `0.5–40 Hz`, upsampling `128 Hz` barely loses spectral energy. **The larger domain shift comes from lead placement, hospital gain/noise floor, centering offsets (`SVDB: -16`, `EDB: +16–17` samples), and annotation protocol differences.**

### B. Measured Per-Database Held-Out `test` Breakdown (`Phase 2`)

| Database | Native `Fs` | Beat `7__phase2` Acc (Recall) | Rhythm `rhythm_9__phase2` Acc (Recall) |
| :--- | :---: | :--- | :--- |
| **`SVDB`** | `128 Hz` | `0.726` (`N:0.793, S:0.391, V:0.512`) | — |
| **`AFDB`** | `250 Hz` | — | **`0.366`** (`AFIB:0.366`, up from `0.136`! Full confusion: **`64.0%`** AFIB recall!) |
| **`INCART`** | `257 Hz` | `0.945` (`N:0.997, S:0.964, V:0.541`) | — |
| **`Challenge2017`** | `300 Hz` | `0.987` (`N:0.987`) | `0.378` (`SR:0.024, AFIB:0.498, OTHER:0.877`) |
| **`MIT-BIH`** | `360 Hz` | **`0.983`** (`N:0.993, S:0.290, V:0.938`) | `0.598` (`SR:0.690, AFIB:0.490, OTHER:0.476`) |
| **`PTB-XL`** | `500 Hz` | `1.000` (`N:1.000`) | `0.686` (`SR:0.720, AFIB:0.644, AFL:1.000`) |
| **`Chapman`** | `500 Hz` | `0.999` (`N:0.999`) | **`0.665`** (`SR:0.749, AFIB:0.191, AFL:0.637`) |
| **`CPSC2018`** | `500 Hz` | `0.998` (`N:0.998`) | **`0.657`** (`SR:0.907, AFIB:0.513`) |

> **Honest finding:** Phase 2 substantially improved cross-database `AFIB` recall (`AFDB`: `13.6% → 36.6%` / `64.0%` on balanced slice; `Chapman`: `6.5% → 19.1%`; `CPSC2018`: `36.3% → 51.3%`; `PTB-XL`: `53.5% → 64.4%`). Mandatory `rhythm_lodo.py --lodo` remains recommended to prove full database independence.

---

## 4. Single-Lead (Modified Lead II) Clinical Limitations

CardioEdgeAI uses **one ECG lead (`Modified Lead II`)** for low-cost wearable ergonomics. Users and clinicians must clearly distinguish what **1 lead** can vs cannot detect:

| Capability | Modified Lead II (Current) | Needs Multi-Lead (12-Lead) |
| :--- | :---: | :---: |
| Heart rate, Brady/Tachy, RR variability, AFib timing clues | ✅ Suitable for screening | — |
| Frequent PVCs (`V`), PACs (`S`), Bigeminy, Couplets, VT runs, Pauses | ✅ Suitable for screening | — |
| **ST-elevation / depression / Acute Myocardial Ischemia (MI)** | ❌ Cannot localize territories | ✅ **Requires 12-lead** |
| **LBBB vs RBBB vs Fascicular blocks** | ⚠️ Limited (needs `V1`, `V6`, `aVL`) | ✅ **Requires precordial leads** |
| **Subtle P-wave axis / Atrial Flutter sawtooth morphology** | ⚠️ May be obscured in single axis | ✅ **Better across `II/III/aVF/V1`** |
| **WPW delta waves / Pre-excitation localization** | ⚠️ Often missed / mimics VT or BBB | ✅ **Requires 12-lead** |
| **Ventricular Hypertrophy (LVH/RVH) & Electrical Axis** | ❌ Not possible from 1 lead | ✅ **Requires 12-lead** |

**Hardware upgrade path (V2):**
- **3-lead wearable (`I, II, III, aVR/aVL/aVF`):** Upgrade `AD8232` → **`TI ADS1293`** (SPI, 24-bit, 3 simultaneous channels).
- **Full clinical 12-lead:** Upgrade to **`TI ADS1298`** (SPI, 24-bit, 8 simultaneous channels → full 12-lead reconstruction).
- **1-lead clinical analog upgrade:** **`MAX30003`** or **`ADS1292R`** (much lower noise + hardware R-peak detection + lead-off impedance).
