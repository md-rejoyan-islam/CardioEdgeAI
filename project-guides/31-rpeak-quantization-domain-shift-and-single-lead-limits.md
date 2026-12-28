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

## 2. Quantization Accuracy Drop (`Float32 → INT8`, Per-Class F1)

Post-training INT8 quantization (PTQ) affects architectures very differently. Below are exact measured MIT-BIH test Macro-F1 and per-class F1 deltas across the neural `aug` models:

### A. Beat Models (`trained_models/aug`, `N / S / V`)

| Model | Size (F32 → INT8) | F32 Macro-F1 | INT8 Macro-F1 | Δ | INT8 Per-Class F1 (`N / S / V`) | ESP32 Deployment Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`6`** | `50.5 → 24.2 KB` | `0.752` | **`0.742`** | `-0.010` | `0.964 / 0.345 / 0.917` | **Recommended INT8 Beat** |
| **`10kd`** | `50.2 → 24.4 KB` | `0.734` | **`0.730`** | **`-0.005`** | `0.966 / 0.357 / 0.866` | **Recommended INT8 Beat** |
| **`7`** | `29.4 → 22.8 KB` | `0.731` | `0.711` | `-0.020` | `0.959 / 0.355 / 0.820` | Good fallback |
| **`10`** (Transformer) | `101.3 → 80.9 KB` | `0.768` | `0.653` | **`-0.115`** | `0.951 / 0.268 / 0.740` | Web `float32` only (severe attention PTQ drop) |
| **`9`** (CNN+GRU) | `105.2 → 66.8 KB` | `0.706` | `0.542` | **`-0.164`** | `0.959 / 0.184 / 0.482` | Web `float32` only (severe RNN PTQ drop) |

### B. Rhythm Models (`rhythm_models/aug`, `SR / AFIB / AFL / OTHER`)

| Model | Size (F32 → INT8) | F32 Macro-F1 | INT8 Macro-F1 | Δ | INT8 Per-Class F1 (`SR / AFIB / AFL / OTHER`) | ESP32 Deployment Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`9`** (CNN+GRU) | `105.4 → 66.9 KB` | `0.420` | **`0.445`** | **`+0.025`** | `0.476 / 0.488 / 0.320 / 0.496` | **Best PTQ-stable INT8 Rhythm** |
| **`10`** (Transformer) | `101.4 → 80.2 KB` | `0.517` | `0.446` | `-0.071` | `0.535 / 0.699 / 0.208 / 0.342` | Moderate drop (`AFL`/`OTHER` hurt) |
| **`8`** | `132.2 → 56.7 KB` | `0.577` | `0.428` | `-0.149` | `0.625 / 0.464 / 0.519 / 0.102` | `OTHER` collapses (`0.634 → 0.102`) |
| **`10kd`** | `50.3 → 24.4 KB` | **`0.591`** | **`0.222`** | **`-0.368`** | `0.372 / 0.029 / 0.159 / 0.330` | **DO NOT deploy INT8** (`AFIB: 0.619 → 0.029`!) |
| **`5` / `7`** | `~30–50 → 23 KB` | `0.485–0.491` | `0.166–0.167` | **`-0.32`** | `AFIB` / `OTHER` collapse | **DO NOT deploy INT8** |

**Mitigation status:**
- **Done:** Web/server defaults to `float32.tflite`; Phase 2 raised representative INT8 calibration from `2,000 → 4,000` stratified beats (`train_common_nn.py`); `Model 11` (pure 4D dilated TCN) added for PTQ-friendly edge inference.
- **Next (V2):** Run **Quantization-Aware Training (QAT)** in Python 3.11/3.12 (`tensorflow-model-optimization` / PyTorch QAT) for `rhythm_10kd` and `rhythm_10`, and validate INT8 clinical sensitivity/specificity independently via `threshold_calibration.py`.

---

## 3. Dataset Domain Shift & Resampling Loss

### A. Does Resampling `128 Hz → 360 Hz` Destroy QRS Energy?
Measured roundtrip `360 Hz → 128 Hz → 360 Hz` on MIT-BIH `100, 200, 209`:
- **Mean waveform correlation:** **`0.99945`**
- **Energy loss inside our `0.5–40 Hz` diagnostic band:** **`< 0.4%`** (`0.5–15 Hz: -0.25%`, `15–25 Hz: -0.36%`, `25–40 Hz: -0.25%`)
- **Energy loss above `40 Hz` (`40–64 Hz`):** **`10.23%`** (irreversible high-frequency loss — e.g. ultra-sharp pacemaker spikes / fine notching above Nyquist/2)

> **Key insight:** Inside `0.5–40 Hz`, upsampling `128 Hz` barely loses spectral energy. **The larger domain shift comes from lead placement, hospital gain/noise floor, centering offsets (`SVDB: -16`, `EDB: +16–17` samples), and annotation protocol differences.**

### B. Measured Per-Database Held-Out `test` Breakdown

| Database | Native `Fs` | Beat `10__aug` Acc (Recall) | Rhythm `rhythm_10__aug` Acc (Recall) |
| :--- | :---: | :--- | :--- |
| **`SVDB`** | `128 Hz` | **`0.834`** (`N:0.918, S:0.392, V:0.588`) | — |
| **`AFDB`** | `250 Hz` | — | **`0.136`** (`AFIB:0.136` on `39,298` beats!) |
| **`INCART`** | `257 Hz` | `0.959` (`N:0.998, S:0.967, V:0.661`) | — |
| **`Challenge2017`** | `300 Hz` | `0.983` (`N:0.983`) | `0.445` (`SR:0.190, AFIB:0.491, OTHER:0.820`) |
| **`MIT-BIH`** | `360 Hz` | **`0.973`** (`N:0.979, S:0.505, V:0.950`) | `0.612` (`SR:0.765, AFIB:0.474, OTHER:0.391`) |
| **`PTB-XL`** | `500 Hz` | `1.000` (`N:1.000`) | **`0.716`** (`SR:0.753, AFIB:0.535, AFL:0.913`) |
| **`Chapman`** | `500 Hz` | `0.999` (`N:0.999`) | `0.633` (`SR:0.648, AFIB:0.065, AFL:0.768`) |
| **`CPSC2018`** | `500 Hz` | `0.999` (`N:0.999`) | `0.562` (`SR:0.907, AFIB:0.363`) |

> **Honest finding:** `rhythm_10__aug` handles `500 Hz` `PTB-XL` reasonably (`71.6%`) but severely drops on `250 Hz` Holter `AFDB` (`13.6%`) and `Chapman` `AFIB` (`6.5%`) — proving why **per-dataset `MAX_DATASET_SHARE = 0.50` balancing** and **`±55.6 ms` shift augmentation** in Phase 2 + cross-database validation are essential.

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
