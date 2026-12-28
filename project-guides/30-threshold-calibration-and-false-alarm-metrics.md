# 30 — Per-Class Threshold Calibration, Sensitivity/Specificity & False Alarm Rate

*Measured on patient-disjoint held-out `val` and `test` splits (`src/evaluation/threshold_calibration.py`) — thresholds are fitted **strictly on `val`** (zero test leakage) and all clinical metrics below are reported on **`test`**.*

---

## 1. Why Single Global `argmax` Is Not Enough

A single global `argmax` (or one shared confidence cutoff) treats benign ectopy and life-threatening arrhythmias identically:
- **Too sensitive (False Positives):** Repeated false alarms cause alarm fatigue and unnecessary patient panic.
- **Too conservative (False Negatives):** Missing true `AFIB`, `VT`, or frequent `PVC` delays clinical care.

Therefore, every arrhythmia class now gets:
1. **3 val-calibrated operating thresholds:**
   - **`balanced`** — maximizes `F1` on `val` (general screening default).
   - **`high_sensitivity`** — lowest threshold reaching **`Sensitivity ≥ 90%`** on `val` (reduces missed events).
   - **`low_false_alarm`** — lowest threshold keeping **`Specificity ≥ 98%`** on `val` (minimizes alarm fatigue).
2. **Two False Alarm Rate metrics (`FA/h`):**
   - **Raw `FA/h`:** Every false-positive beat/window divided by evaluated recording hours.
   - **Debounced `FA/h`:** Realistic wearable alert logic — persistence (`2` consecutive beats for `S`/`V`/`F`, `6` for `AFIB`/`AFL`, `4` for `OTHER`, `3` for `L`/`R`/`Q`) + **`10 s` refractory cooldown** (matching `kRhythmBuzzCooldownMs = 10000UL` in `config_pins.h`).

---

## 2. Measured Held-Out `test` Results (`models/calibration/per_class_thresholds.json`)

### A. Primary Beat Model — `10__aug` (`N / S / V`)
*Evaluated on patient-disjoint `master_common.npz` — `val`: `40,007` beats (`8.37 h`), `test`: `82,063` beats (`19.11 h`).*

| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 | `high_sensitivity` (thr) → Sens / Spec | `low_false_alarm` (thr) → Sens / Spec / deb FA/h |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`N`** (normal) | `0.9861` | `0.979` | `0.937` | `0.987` | `20.1 → 11.6` | `0.32` → `0.984 / 0.912 / 0.988` | `0.85` → `0.943 / 0.973` | `0.95` → `0.887 / 0.984 / 4.3` |
| **`S` (PAC)** | **`0.9898`** | `0.879` | `0.983` | `0.710` | **`71.7 → 5.3` (`-92.6%`)** | **`0.475` → `0.872 / 0.985 / 0.730`** | **`0.22` → `0.946 / 0.967`** | `0.305` → `0.930 / 0.974 / 9.9` |
| **`V` (PVC)** | **`0.9822`** | `0.844` | `0.990` | `0.828` | **`39.3 → 5.4` (`-86.3%`)** | `0.34` → `0.867 / 0.987 / 0.810` | **`0.13` → `0.923 / 0.968`** | `0.28` → `0.880 / 0.983 / 10.2` |

> **Key takeaway:** Persistence + `10 s` cooldown alone cuts beat-level false alarms by **86%–93%** (`~5.3–5.4 FA/h`), while `high_sensitivity` reaches **`> 92%–94%` recall** on both `S` and `V`.

### B. Primary Rhythm Model — `rhythm_10__aug` (`SR / AFIB / AFL / OTHER`)
*Evaluated on patient-disjoint `master_common.npz` (`BRADY`/`TACHY` collapsed into `SR`) — `val`: `40,002` beats (`8.12 h`), `test`: `80,007` beats (`17.19 h`).*

| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 | `high_sensitivity` (thr) → Sens / Spec | `low_false_alarm` (thr) → Sens / Spec / deb FA/h |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`SR`** (normal) | `0.7265` | `0.645` | `0.739` | `0.765` | `169.2 → 19.9` | `0.07` → `0.895 / 0.489 / 0.905` | `0.14` → `0.860 / 0.552` | `0.95` → `0.036 / 0.969 / 5.6` |
| **`AFIB`** | `0.8161` | **`0.298`** | `0.945` | `0.305` | `237.6 → 11.8` | **`0.27` → `0.492 / 0.894 / 0.359`** | **`0.095` → `0.753 / 0.703`** | `0.525` → `0.254 / 0.959 / 9.4` |
| **`AFL`** | **`0.9211`** | `0.750` | `0.864` | `0.229` | **`613.7 → 31.8`** | `0.41` → `0.747 / 0.894 / 0.272` | `0.18` → `0.898 / 0.770` | **`0.695` → `0.231 / 0.992 / 1.1`** |
| **`OTHER`** | `0.8245` | `0.684` | `0.836` | `0.215` | **`738.1 → 56.1`** | `0.515` → `0.522 / 0.932 / 0.301` | `0.05` → `0.987 / 0.114` | **`0.785` → `0.127 / 0.993 / 1.8`** |

> **Honest clinical limitation:** Current `rhythm_10__aug` misses **`70.2%`** of `AFIB` beats under naive `argmax` (`Sens=0.298`). Using the calibrated **`balanced` (`0.27`)** or **`high_sensitivity` (`0.095`)** threshold dramatically improves `AFIB` screening sensitivity (`0.492` / `0.753`), while **`low_false_alarm`** cuts `AFL` / `OTHER` debounced false alarms down to **`1.1–1.8 FA/h`**. **Conclusion:** Do **not** rely on single-beat `rhythm_10__aug` alone for clinical `AFIB` diagnosis — pair it with the **RR-interval AFib biomarkers** (`rr_cv`, `pnn50`, entropy) and re-run this calibration once `phase2` finishes.

### C. 7-Class Beat Model — `10__beat7_aug` (`N / L / R / S / V / F / Q`)
*Evaluated on patient-diverse `master_beat7_diverse.npz` (`val`: `42,510` beats / `9.11 h`, `test`: `60,093` beats / `13.59 h`).*

| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`N`** | `0.8118` | `0.981` | `0.464` | `0.926` | `482.0 → 54.5` | `0.64` → `0.973 / 0.486 / 0.925` |
| **`L` (LBBB)** | `0.8280` | **`0.000`** | `1.000` | **`0.001`** | `0.0 → 0.0` | `0.05` → `0.006 / 1.000 / 0.013` |
| **`R` (RBBB)** | `0.6522` | **`0.001`** | `1.000` | **`0.003`** | `1.6 → 0.2` | `0.05` → `0.003 / 0.998 / 0.006` |
| **`S` (PAC)** | **`0.9953`** | `0.938` | `0.979` | `0.636` | `89.2 → 6.8` | `0.62` → `0.905 / 0.986 / 0.693` |
| **`V` (PVC)** | **`0.9946`** | `0.821` | `0.997` | `0.867` | `12.9 → 1.3` | **`0.29` → `0.893 / 0.995 / 0.887`** |
| **`F` (Fusion)** | `0.9343` | `0.224` | `1.000` | `0.280` | `1.8 → 0.0` | `0.19` → `0.358 / 0.998 / 0.236` |
| **`Q` (Paced)** | **`0.9801`** | `0.822` | `0.996` | `0.856` | `16.0 → 2.0` | `0.74` → `0.678 / 0.998 / 0.779` |

> **Proof of why diverse patient data matters (Problem #2):** Old `10__beat7_aug` trained on only **4 LBBB / 8 RBBB MIT-BIH patients** achieves **`Sens = 0.000` (LBBB)** and **`Sens = 0.001` (RBBB)** on the diverse multi-database cohort (`661` L / `2,302` R patients)! Retraining `beat7` on `data/processed/master_beat7_diverse.npz` is **mandatory** before enabling clinical `L`/`R` alerts.

---

## 3. Live API Integration & How to Re-Run

- `src/evaluation/live_analyze.py` loads `models/calibration/per_class_thresholds.json` and exposes per-class thresholds, measured test Sensitivity/Specificity/F1/FA/h, and `balanced` / `high_sens` alert flags inside `response["calibration"]`.
- **Re-run after `phase2` or `beat7_diverse` retraining:**
  ```powershell
  py -3.14 -I src/evaluation/threshold_calibration.py
  ```
- **Clinical disclaimer:** These metrics measure retrospective public-dataset performance only and do **not** replace prospective clinical validation against a certified 12-lead ECG (IEC 60601-2-47 / ANSI/AAMI EC57).
