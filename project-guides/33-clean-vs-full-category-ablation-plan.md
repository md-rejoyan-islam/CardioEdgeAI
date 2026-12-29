# 33 — Test Plan: Full vs Clean Arrhythmia Category Ablation

*Purpose: Controlled A/B experiment to measure whether removing ambiguous/single-lead-limited categories (`OTHER`, `Wide QRS`, `LBBB`, `RBBB`) improves **Accuracy**, **Macro-F1**, and **live false-alarm rate** compared to keeping all 16 categories.*

---

## 1. Experiment Setup

| Experiment | Categories Included | Excluded | Total Active |
| :--- | :--- | :--- | :---: |
| **A. Full (Baseline — `phase2`)** | All `16` categories (`Normal`, `PAC`, `PVC`, `Fusion`, `Paced`, `LBBB`, `RBBB`, `AFib`, `AFL`, `SVT/Other`, `Brady`, `Tachy`, `VT`, `Bigeminy/Couplet`, `Sinus Pause`, `Wide QRS`) | None *(note: `L`/`R` alert suppressed in live UI)* | `16` (`12` default live) |
| **B. Clean (Ablation — Focused)** | `Normal (N)`, `PAC (S)`, `PVC (V)`, `AFib`, `AFL`, `Brady`, `Tachy`, `VT`, `Bigeminy/Couplet`, `Sinus Pause` *(+ `Fusion (F)` and `Paced (Q)` in 7-class)* | `SVT / Other (OTHER)`, `Wide QRS`, `LBBB (L)`, `RBBB (R)` | `10` default (`12` with `beat7`) |

---

## 2. Protocol (Fair Apples-to-Apples Comparison)

- **Exact same splits:** patient-disjoint `fit` / `val` / `test` (`master_common.npz` & `master_rhythm.npz`).
- **Exact same training hyperparameters:** `--augment all,shift --stop-on macro_f1 --weights smoothed --loss focal --focal-gamma 2.0`.
- **Same quantization standard:** `CALIBRATION_BEATS = 4000` (Float32 vs INT8 both measured).
- **Same live evaluation:** replay the same `150` random records (`9` training DBs × `10` + `6` external `A:\idm\test-data` DBs × `10`, seed `20261229`).
- **Safety note for Clean Mode:** keep an `Uncertain / Clinician Review` abstention gate (`low confidence < 50%` or `SQI < 0.45`) so unknown rhythms are never forced into `Normal` or `AFib` with fake confidence.

---

## 3. Results Comparison Table (Fill After Running)

| Metric | Experiment A: Full (`phase2` Measured) | Experiment B: Clean (`TBD`) | Delta (`B - A`) |
| :--- | :---: | :---: | :---: |
| **Beat `7__phase2` — Common Acc (F32 / INT8)** | `96.19% / 95.23%` | `TBD` | `TBD` |
| **Beat `7__phase2` — MIT-BIH Acc (F32 / INT8)** | `94.97% / 93.72%` | `TBD` | `TBD` |
| **Beat `7__phase2` — MIT-BIH Macro-F1 (F32 / INT8 / DS2)** | `0.781 / 0.761 / 0.791` | `TBD` | `TBD` |
| **Rhythm `rhythm_8__phase2` — Macro-F1 (F32 / INT8)** | `0.579 / 0.526` | `TBD` | `TBD` |
| **Rhythm `AFIB` AUROC / Debounced FA/h** | `0.9373 / 2.2 FA/h` | `TBD` | `TBD` |
| **Live 150-Record — Normal vs Abnormal Acc** | `74.4%` (`Sens 92.3%`, `Spec 49.1%`) | `TBD` | `TBD` |
| **Live 150-Record — Exact Match Rate** | `66.9%` (`89/133`) | `TBD` | `TBD` |
| **Live 150-Record — Match + Partial Rate** | `77.4%` (`103/133`) | `TBD` | `TBD` |
| **False `VT` Headlines** | `13` *(down from `30`)* | `TBD` | `TBD` |
| **False `Wide QRS` Hijacks** | `0` *(down from `25`)* | `0` *(excluded)* | `0` |

---

## 4. Expected Hypothesis to Verify

- **Expected gain in Clean Mode:** higher `Macro-F1`, lower `FP` rate, and clearer clinical reporting without ambiguous `OTHER` / `Wide QRS` / unvalidated `LBBB`/`RBBB` noise.
- **Risk to watch:** unknown rhythms (not `AFib`, `AFL`, `PAC`, `PVC`, `VT`) could be forced into a known class unless the **`Uncertain / SQI`** gate catches them.
