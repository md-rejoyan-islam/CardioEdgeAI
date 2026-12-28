# Technical Glossary and Foundational Concepts Guide (`CardioEdgeAI`)

*A self-contained technical handbook covering the medical terminology, DSP transforms, dataset rules, ML/DL architectures, TinyML quantization steps, ESP32-S3 hardware details, and evaluation metrics underlying the `CardioEdgeAI` project.*

---

## System Architecture Overview

Architecturally, **`CardioEdgeAI`** is an end-to-end portable ECG arrhythmia screening system:
1. **Acquire:** Three electrodes on the body feed a single-lead ECG front-end sensor (`AD8232` or `MAX30003`) connected to an **`ESP32-S3`** microcontroller.
2. **Preprocess & Segment:** Signals are standardized to `360 Hz`, filtered (`0.5–40 Hz` + `50 Hz` mains notch), normalized (`Z-score`), and sliced into **`360`-sample beat windows** around each detected `R-Peak` plus `4` `RR` timing features.
3. **Detect (3 Layers) & Display:** Compact **`INT8 TinyML`** models and deterministic rules detect beat abnormalities, cardiac rhythms, and dangerous multi-beat patterns—verified both on an interactive web lab (`website/`) and on ESP32-S3 firmware (`deploy/esp32/`).

---

## 1. Medical & ECG Fundamentals

* **ECG / EKG (Electrocardiogram):** Recording of the heart's millivolt-level (`~1 mV`) electrical activity over time.
* **`P-QRS-T` Waveform:**
  * **`P-wave`:** Atrial depolarization (contraction of the upper chambers; disappears/fibrillates in `AFib`).
  * **`QRS Complex`:** Rapid ventricular depolarization (main tall spike; widens in `PVC`, `LBBB`, and `RBBB`).
  * **`T-wave`:** Ventricular repolarization (recovery).
* **`R-Peak` & `RR Interval`:** The sharpest peak of the QRS complex (`R`) and the time interval between consecutive `R` peaks. Four RR features are computed per beat: **`pre-RR`**, **`post-RR`**, **`local mean RR`**, and **`pre-RR / local RR ratio`**.
* **`BPM` (Beats Per Minute):** Heart rate computed as $\text{BPM} = \frac{60}{\text{RR (seconds)}}$. Normal resting rate is `60–100 BPM`.
* **`Single-Lead (Modified Lead II / MLII)` vs. `12-Lead`:** Standard hospital ECG uses 10 electrodes for 12 angles; `CardioEdgeAI` uses **3 electrodes (`RA/LA/RL`)** for `Modified Lead II` where QRS, P-waves, and major arrhythmias are clearest. *(If clinical `LBBB/RBBB` confirmation is required, precordial chest leads `V1–V6` must be inspected; accordingly, single-lead `beat7` is intended strictly for screening.)*

### Arrhythmia Categories in `CardioEdgeAI`

| Code / Category | Full Name | Meaning | Detection Layer |
|---|---|---|---|
| **`N` / `SR`** | Normal Sinus Beat / Rhythm | Regular `P-QRS-T`, `60–100 BPM` | `beat`, `beat7`, `rhythm` AI |
| **`S` (`PAC`)** | Premature Atrial Contraction | Early narrow-QRS beat originating in atria (`short pre-RR`) | `beat`, `beat7` AI |
| **`V` (`PVC`)** | Premature Ventricular Contraction | Early wide/distorted QRS beat from ventricles | `beat`, `beat7` AI |
| **`L` (`LBBB`)** | Left Bundle Branch Block | Left conduction delay widening QRS | `beat7` AI / `Wide QRS` rule |
| **`R` (`RBBB`)** | Right Bundle Branch Block | Right conduction delay widening QRS | `beat7` AI / `Wide QRS` rule |
| **`F` (`Fusion`)** | Fusion Beat | Hybrid QRS combining normal and ventricular impulses | `beat7` AI |
| **`Q` (`Paced`)** | Paced / Unknown Beat | Artificial pacemaker or unclassified beat | `beat7` AI |
| **`AFIB`** | Atrial Fibrillation | Absent P-waves + irregularly irregular `RR` intervals | `rhythm` AI + `RR` rule |
| **`AFL`** | Atrial Flutter | Rapid `~250–350 BPM` sawtooth F-waves | `rhythm` AI |
| **`BRADY`** | Sinus Bradycardia | Heart rate **`< 60 BPM`** | `rhythm` AI + HR threshold |
| **`TACHY`** | Sinus Tachycardia | Resting heart rate **`> 100 BPM`** | `rhythm` AI + HR threshold |
| **`OTHER` (`SVT`/`WPW`)** | SVT / Pre-Excitation | Sudden rapid narrow-QRS tachycardia or delta-wave pre-excitation | `rhythm` AI + `3+ S` rule |
| **`VT`** | Ventricular Tachycardia | **`>= 3` consecutive `V` beats** | Layer-3 pattern rule |
| **`Bigeminy / Couplet`** | Ventricular Bigeminy / Couplet | Alternating `N-V-N-V` (`4+` beats) or `2` consecutive `V` beats | Layer-3 pattern rule |
| **`Sinus Pause`** | Sinus Pause / Arrest | Inter-beat interval **`RR > 2.0 s`** (`2000 ms`) | Layer-3 pattern rule |
| **`SA` (`SARRH`)** | Sinus Arrhythmia | Normal respiration-linked beat-to-beat HRV variation | `HRV` rule |
| **`~` (Noisy)** | Artifact / Noise | Motion, EMG muscle noise, or loose lead signal | `SQI` gate / `LO+/LO-` |
| **`1AVB` / `STTC`** | 1st-Deg AV Block / ST-T Change | Prolonged `PR > 200 ms` or ST shift | Outside `0.5 Hz` `AD8232` scope (will be addressed in upcoming phases with `MAX30003`) |

---

## 2. Hardware & Embedded Terminology

* **`Ag/AgCl Electrodes` (`RA/LA/RL`):** Disposable adhesive gel electrodes.
* **`AD8232` vs. `MAX30003`:** `AD8232` is an analog `0.5–40 Hz` ECG front-end with **`LO+/LO-` lead-off detection**; `MAX30003` is a `18-bit` SPI digital ECG front-end supporting `0.05 Hz` high-pass mode for ST-segment fidelity.
* **`ESP32-S3` (`MCU`, `SRAM`, `Flash`, `GPIO4`, `ADC`):** Dual-core MCU with `512 KB SRAM` and Wi-Fi/BLE. Reads `AD8232 OUT` via `12-bit ADC` on `GPIO4` at `360 Hz`, runs biquad filters + TFLite Micro INT8 inference, and streams verdicts over `Serial (115200 baud)` (with `I2C OLED`, buzzer, and `Wi-Fi SoftAP` integration to be completed in upcoming phases).
* **`50 Hz` Mains Hum:** Local AC grid interference rejected by a `50 Hz` biquad notch filter (`-39 dB` measured chain attenuation).
* **`Bionet CardioTouch 3000`:** Hospital 12-lead ECG machine used for lab cross-validation against exported Lead II waveforms (clinical validation will be completed in upcoming phases).

---

## 3. Digital Signal Processing (DSP) Terms

* **`Sampling Rate (`360 Hz`)` & `Resampling`:** All 9 databases (`128–500 Hz`) are resampled to a unified `360 Hz`.
* **`Bandpass Filter (`0.5–40 Hz`)`:** `0.5 Hz` high-pass removes baseline wander; `40 Hz` low-pass attenuates muscle/EMG noise. Implemented via `4th-order Butterworth` zero-phase offline and cascading `Biquad IIR` filters (`g_hp`, `g_lp`, `g_notch`) on ESP32.
* **`Per-Record Z-Score`:** Subtracting the recording mean and dividing by standard deviation ($z = (x - \mu)/\sigma$). On ESP32, computed over a rolling `10 s` buffer (`3,600` floats = `14.4 KB`).
* **`R-Peak Detection` & `Refractory Period`:** `NeuroKit2` / 3-detector consensus (`combine_peaks`) for database building, `NeuroKit2` (`method="neurokit"`) in `live_analyze.py`, and `Derivative + Adaptive Threshold` with a `250 ms` refractory lock on ESP32 (sampled at exact `360 Hz` via `micros()` after a `5 s` warm-up + `ADC` clipping guard).
* **`Beat Window (`360` samples)`:** `144` samples (`0.4 s`) before R-peak + `216` samples (`0.6 s`) after R-peak.

---

## 4. Datasets, Splits & Augmentation

* **9 Databases:** `mitdb`, `ptbxl`, `chapman`, `afdb`, `svdb`, `incartdb`, `cpsc2018`, `challenge2017`, `nstdb` (`~2.87M` beats in `master_common.npz`, slimmed to `master_train.npz` and balanced `master_rhythm.npz`).
* **`Patient-Wise Split` & `Data Leakage`:** Ensuring records/copies from the same patient never appear in both training (`fit`) and evaluation (`val` / `Tests A–D`), verified with `duplicates.py`, `validate_master.py`, `audit_master.py`, and `audit_all_records.py`.
* **4 Test Sets:** `Test A` (`MIT-BIH DS2+`), `Test B` (`Common 4-DB`), `Test C` (`SVDB + INCART` unseen hospitals), `Test D` (`CPSC 2018 + Challenge 2017` unseen hospital & handheld device).
* **`Augmentation` (`fit` only):** `Polarity` inversion, `128 Hz` rate simulation, and `NSTDB noise` at random `SNR (dB)`.

---

## 5. AI Tasks, Models & 3-Layer Detection

* **3 Tasks (`--task`):** `beat` (`3`-class `N/S/V`), `beat7` (`7`-class `N/L/R/S/V/F/Q`), `rhythm` (`4`-class `SR/AFIB/AFL/OTHER`, orthogonal to the `< 60` / `> 100 BPM` Rate Engine).
* **6 Classical Models (`35` handcrafted features):** `1` Logistic Regression, `2` Random Forest, `3x` XGBoost, `3l` LightGBM, `4l` Linear SVM, `4r` RBF SVM.
* **7 Neural Models (`Conv2D (1, k)` pattern for TFLite INT8):** `5` 1D-CNN (Morphology-Only), `6` Two-Branch 1D-CNN + RR (`~24 KB`), `7` Depthwise-Separable CNN + RR, `8` Tiny ResNet-1D + RR, `9` 1D-CNN + Unrolled GRU (`5`-beat sequence), `10` Tiny Transformer (`5`-beat teacher), `10kd` Distilled Student.
* **Training Terms:** `Epoch` (`<= 25`), `Batch Size` (`256`), `Class Weights` (compensating minority `S/V/F/Q` classes), `Early Stopping`, `Knowledge Distillation` (`KL` + cross-entropy at `T = 4`).
* **3-Layer Live Engine (`live_analyze.py`):** Combines Layer 1 (`Beat AI`) + Layer 2 (`Rhythm AI` + HR) + Layer 3 (`0 KB` deterministic rules for `VT`, `Bigeminy/Couplet`, `Sinus Pause`, `PAC Run`, `Wide QRS`).

---

## 6. TinyML Optimization & Metrics

* **`float32` vs. `INT8 PTQ`:** Converts `32-bit` floats into `8-bit` integers (`-128..127`) using `4,000` stratified calibration beats (`CALIBRATION_BEATS = 4000`; earlier v1 runs used `2,000`) — shrinking neural models ~`4–9x` into `.tflite` and C-arrays (`_model.h` / `model.h`), and classical models into `int8` C-ports.
* **`Tensor Arena (RAM Arena)` & `ESP32_READY`:** Runtime activation buffer measured by `tflm_arena.py` against TFLite Micro (`<= 48 KB` budget).
* **Key Metrics:** **`Macro-F1`** (unweighted average F1 across all classes — primary metric because ECG classes are heavily imbalanced), `Precision`, `Recall`, `Confusion Matrix`, `Compression Ratio`, `Inference Latency (ms/beat)`, `SQI`, and `HRV`.
