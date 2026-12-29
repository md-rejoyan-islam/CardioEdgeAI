# 32 — Known Technical Risks, Problems & How CardioEdgeAI Solves Them

*One-page engineering & scientific transparency sheet answering the core questions any reviewer, thesis examiner, doctor, or engineer will ask: **what could go wrong, why it matters, what we already built to fix it, real measured numbers, and what remains honestly open.***

---

## Quick Status Overview

| # | Technical Issue / Risk | Priority | Status | Primary Evidence / Fix |
| :- | :--- | :---: | :---: | :--- |
| **1** | **Data Leakage & Patient Splitting** (`MIT-BIH` ↔ `SVDB` overlap, multi-record patients) | High | Mitigated + Disclosed | 3 strict splits (`fit` / `val` / `test`), patient-disjoint IDs, `44` discordant duplicate pairs removed; unresolved `SVDB` anonymity disclosed |
| **2** | **Preprocessing Mismatch** (`sosfiltfilt` offline vs causal biquad + `50 Hz` notch + rolling z-score on ESP32) | High | Measured + Upgraded | Dual pipeline (`research` vs `deployment` via [firmware_parity.py](../src/evaluation/firmware_parity.py)); `Model 6` parity `0.7513 → 0.7397` (`Δ -0.0116`); Causal-MWI R-peak upgraded (`jit: 61–86 ms → 7–9 ms`) |
| **3** | **Dataset Imbalance** (`N` dominates `S`/`V`, accuracy hides missed PAC/PVC) | High | Solved + Measured | Smoothed class weights, Focal Loss (`γ=2.0`), rare oversampling, `val_macro_f1` early stopping; per-class **Sens/Spec/Prec/F1/AUROC/FA/h** ([Guide 30](30-threshold-calibration-and-false-alarm-metrics.md)) |
| **4** | **Rhythm Dataset Bias** (`AFDB` dominates `AFIB`, `Chapman` dominates `AFL`) | High | Mitigated + LODO Ready | `MAX_DATASET_SHARE = 0.50` balancing (`slim_master.py`), noise codes removed, `SA/SARRH → SR`; mandatory [rhythm_lodo.py](../src/evaluation/rhythm_lodo.py) evaluation |
| **5** | **`beat7` Low Patient Diversity** (`L`, `R`, `Q` supported by very few MIT-BIH patients) | High | **Marked Experimental** + Diverse Dataset Built | Old `10__beat7_aug` measured `L Sens=0.000`, `R Sens=0.001` on diverse test! Expanded `master_beat7_diverse.npz` (`661` L / `2,302` R / `662` Q pts) ready for retrain |
| **6** | **INT8 Quantization & Calibration Consistency** (`2,000` vs `4,000` docs, PTQ collapse on `rhythm_10kd`) | Medium | **Standardized (`4,000`)** + Audited | All docs & code unified to `CALIBRATION_BEATS = 4000`; full Float32 vs INT8 per-class F1 table ([Guide 31](31-rpeak-quantization-domain-shift-and-single-lead-limits.md)) |
| **7** | **Electrical Isolation & Hardware Safety** (`AD8232` + USB charger hazard) | Critical | Enforced in Firmware + Guide | `GPIO 10` USB VBUS lock (`-e esp32s3-n8-safe`), battery-only protocol, 7-step pre-human checklist ([Guide 23 §6](23-wearable-circuit-power-and-pinout-wiring.md)) |
| **8** | **Offline Logging & Battery/PCB Validation** | Medium | Firmware Ready / Bench Pending | `4 KB` buffered microSD logger (`-e esp32s3-n8-sd`, [Guide 23 §8](23-wearable-circuit-power-and-pinout-wiring.md)) + `HWSTAT` 5-test matrix ([Guide 23 §7](23-wearable-circuit-power-and-pinout-wiring.md)) |

---

## Detailed Problem → Solution Breakdown

### Issue 1 — Data Leakage & Patient Splitting (`High Priority`)
- **What could go wrong:** If beats or multiple recordings from the same patient appear in both training and test sets, accuracy looks artificially high because the model memorizes the patient instead of generalizing. Furthermore, **SVDB does not publish patient IDs**, and MIT-BIH/SVDB originate from related recording programs.
- **Why we did it this way (our safeguards):**
  - Strict **three-way patient-disjoint split** across all 9 databases (`fit` for gradient updates, `val` for early stopping & threshold tuning, `test` touched **only** for final reporting — never to pick best epoch/threshold).
  - Exact `MIT-BIH` de Chazal `DS1 / DS2` split (`val` = `215, 220, 223, 230`; `test` = `DS2`).
  - Automatic duplicate/discordant recording removal (`43` Chapman + `1` CPSC 2018 duplicate pairs excluded).
  - Per-class threshold calibration ([threshold_calibration.py](../src/evaluation/threshold_calibration.py)) fits strictly on **`val`**, then reports unbiased metrics on **`test`**.
- **Honest remaining limit:** Cross-database patient identity cannot be mathematically proven for anonymous datasets (notably `SVDB`), so we explicitly disclose this limitation instead of claiming 100% zero cross-DB overlap.

### Issue 2 — Preprocessing Mismatch: Offline vs ESP32-S3 (`High Priority`)
- **What could go wrong:** Offline training uses `4th`-order Butterworth `0.5–40 Hz` **zero-phase (`sosfiltfilt`)** filtering + full-record z-score (uses future samples). Real-time ESP32-S3 **cannot see the future**—it uses causal biquads (`g_hp → g_lp → g_notch 50 Hz`) + `10 s` causal rolling z-score (`5 s` warm-up).
- **What we built to solve it (two explicit evaluation pipelines):**
  1. **Research Pipeline:** Standardized offline preprocessing across all 9 databases for apples-to-apples architecture comparisons.
  2. **Deployment Pipeline ([firmware_parity.py](../src/evaluation/firmware_parity.py)):** Mirrors the **exact** ESP32 causal biquads, `50 Hz` notch, `10 s` rolling z-score, and identical RR normalization (`max_abs_diff = 0.0`).
- **Measured parity on `49,181` MIT-BIH DS2 beats (`Model 6`, INT8):**
  - Offline: `Acc = 0.9395`, `Macro-F1 = 0.7513` (`N:0.969, S:0.368, V:0.917`)
  - Causal ESP32 (`aligned`): `Acc = 0.9314`, **`Macro-F1 = 0.7397`** (`Δ = -0.0116`, `N:0.964, S:0.361, V:0.895`)
- **Bonus R-peak fix discovered during audit:** Replaced the old 1-sample derivative trigger (`jitter: 61–86 ms`, `Normal F1: 0.737`) with a **Causal Pan-Tompkins-lite MWI detector** (`CardioEdgeAI.ino`), improving `Normal / Motion` F1 to **`1.000` (`jitter: 7–9 ms`)** and `AFib` F1 to **`0.984`** ([Guide 31 §1](31-rpeak-quantization-domain-shift-and-single-lead-limits.md)).
- **Rule for deployment:** Never select an ESP32 model using offline scores alone — verify it through **both** `firmware_parity.py` and the causal INT8 benchmark.

### Issue 3 — Severe Dataset Imbalance (`Needs Attention → Mitigated`)
- **What could go wrong:** Normal (`N`) beats outnumber `S` (PAC) by `~45×` and `V` (PVC) by `~18×`. A lazy model predicting `N` every time scores `~94%` accuracy while missing every single arrhythmia.
- **How we solved it:**
  - **Smoothed class weights** (`--weights smoothed`), **Focal Loss** (`γ = 2.0` in Phase 2), and **rare-class oversampling** (`2.0×` beat, `2.5×` beat7).
  - **Early stopping strictly on `val_macro_f1`** (`--stop-on macro_f1`), **never** accuracy.
  - **Never report accuracy alone:** Every class (`S`, `V`, `AFIB`, `AFL`, `OTHER`) is measured independently for **Precision, Recall (Sensitivity), Specificity, F1, Macro-F1, AUROC, PR-AUC, Confusion Matrix, and False Alarms/Hour (raw vs debounced)** ([Guide 30](30-threshold-calibration-and-false-alarm-metrics.md)).
- **Measured `10__aug` Beat test (`82,063` beats / `19.11 h`):**
  - `S (PAC)`: `AUROC 0.9898`, `Sens 0.879`, `Spec 0.983`, `F1 0.710` (`balanced 0.475 → 0.730`), debounced **`5.3 FA/h`** (down from `71.7`).
  - `V (PVC)`: `AUROC 0.9822`, `Sens 0.844`, `Spec 0.990`, `F1 0.828`, debounced **`5.4 FA/h`** (down from `39.3`).

### Issue 4 — Rhythm Dataset Bias (`High Priority`)
- **What could go wrong:** `AFDB` supplies most `AFIB` beats (`250 Hz` Holter) and `Chapman` supplies most `AFL` beats (`500 Hz` 10-second strips). A model can exploit **hospital/device shortcuts** instead of true arrhythmia physiology.
- **How we proved and mitigated it:**
  - Audited `rhythm_10__aug` **per individual database** ([Guide 31 §3](31-rpeak-quantization-domain-shift-and-single-lead-limits.md)): `PTB-XL 71.6%`, `Chapman 63.3%` (`AFIB` only `6.5%`!), `MIT-BIH 61.2%`, and **`AFDB 13.6%`** (`39,298` beats) — proving real cross-DB shortcut risk!
  - Phase 2 rebuilt `master_rhythm.npz` (`src/data/slim_master.py`): removed pure noise (`~`/`ARTIFACT`) from `OTHER`, mapped `SA/SARRH → SR`, and applied **`MAX_DATASET_SHARE = 0.50`** per class split.
  - Added dedicated **RR-interval AFib biomarkers** (`rr_cv`, `pnn50`, Shannon entropy, `TPR`) so AFib does not rely solely on a single-beat CNN.
- **Mandatory final validation rule:** Run **Leave-One-Database-Out (`LODO`)** via [rhythm_lodo.py](../src/evaluation/rhythm_lodo.py) (`--lodo`) as a **required release check** after Phase 2 training — not just an optional experiment:
  ```powershell
  py -3.14 -I src/evaluation/rhythm_lodo.py --lodo
  ```

### Issue 5 — `beat7` Model Reliability (`High Priority — Marked Experimental`)
- **What could go wrong:** Old `beat7` (`N/L/R/S/V/F/Q`) had only **4 LBBB (`L`) patients**, **8 RBBB (`R`) patients**, and very few paced (`Q`) patients in MIT-BIH.
- **Hard proof we measured:** Evaluating old `10__beat7_aug` on our expanded multi-database `master_beat7_diverse.npz` test cohort (`60,093` beats / `13.59 h`) gave **`L` Sensitivity = `0.000`** and **`R` Sensitivity = `0.001`** ([Guide 30 §2C](30-threshold-calibration-and-false-alarm-metrics.md))!
- **Project policy & mitigation:**
  - **`beat7` is strictly labeled EXPERIMENTAL** — we make **no clinical reliability claims** for 7-class single-lead detection (`L`, `R`, `F`, `Q`) using the old MIT-BIH-heavy weights.
  - Built **`src/data/build_beat7_diverse.py` → `data/processed/master_beat7_diverse.npz`** (`864.6 MB`), expanding clean confounder-free patients to **`661` LBBB**, **`2,302` RBBB**, and **`662` Paced/Q** patients ready for future retraining and independent multi-patient validation.
  - On **single-lead (`Modified Lead II`)**, LBBB/RBBB precordial separation (`V1/V6`), ST/ischemia, and WPW remain fundamentally limited ([Guide 31 §4](31-rpeak-quantization-domain-shift-and-single-lead-limits.md)).

### Issue 6 — INT8 Quantization & Unified Calibration Standard (`Standardized`)
- **Documentation inconsistency FIXED:** Earlier guides (`18`, `21`, `25`, and `train_common_nn.py` docstring) still mentioned `2,000` calibration beats while actual code (`train_common_nn.py:101`) uses **`CALIBRATION_BEATS = 4000`**. All guides and docstrings are now **unified to `4,000` stratified calibration beats** (noting transparently that earlier v1/baseline runs used `2,000`).
- **Model-by-model INT8 evaluation rule:** Small size does **not** guarantee a good TinyML model. Every architecture is benchmarked independently for **Macro-F1, per-class F1 (`N/S/V`, `SR/AFIB/AFL/OTHER`), size (KB), latency (ms), and SRAM arena**:
  - **Best PTQ-stable ESP32 Beat models:** **`6`** (`50.5 → 24.2 KB`, F32 `0.752 →` INT8 `0.742`, `Δ -0.010`) and **`10kd`** (`50.2 → 24.4 KB`, F32 `0.734 →` INT8 `0.730`, **`Δ -0.005`**).
  - **Best PTQ-stable ESP32 Rhythm model:** **`9`** (`105.4 → 66.9 KB`, F32 `0.420 →` INT8 `0.445`, **`Δ +0.025`**).
  - **Severe PTQ collapse (DO NOT deploy INT8 without QAT):** **`rhythm_10kd`** (`0.591 → 0.222`, `AFIB: 0.619 → 0.029`), **`rhythm_5`** (`0.491 → 0.167`), **`rhythm_7`** (`0.485 → 0.166`).
  - Full per-class table lives in [Guide 31 §2](31-rpeak-quantization-domain-shift-and-single-lead-limits.md) and `models/calibration/rpeak_quant_domain_audit.json`.
- **Next step:** Run **Quantization-Aware Training (QAT)** in Python 3.11/3.12 before deploying sequence rhythm models as INT8 on ESP32-S3.

---

## Quick Map to All Detailed Audit Guides

- **Hardware safety, USB interlock, battery validation & microSD logging:** [Guide 23](23-wearable-circuit-power-and-pinout-wiring.md)
- **Full software/firmware/web security audit & Phase 2 prep:** [Guide 28](28-production-audit-fixes-and-hardware-safety.md)
- **65-paper review upgrades (XAI, RR biomarkers, personalization, dilated TCN):** [Guide 29](29-research-backed-upgrades-and-paper-citations.md)
- **Per-class threshold calibration, Sensitivity/Specificity & FA/h:** [Guide 30](30-threshold-calibration-and-false-alarm-metrics.md)
- **R-peak Causal-MWI upgrade, Float32→INT8 table, domain shift & single-lead limits:** [Guide 31](31-rpeak-quantization-domain-shift-and-single-lead-limits.md)

---

## Follow-Up Deep Audit Fixes & Real Measured Breakthroughs

| Audit Item | What We Built / Fixed | Real Measured Result / Policy |
| :--- | :--- | :--- |
| **1. AFib Weak (`29.8%` → SOLVED on `rhythm_8__phase2`!)** | Trained **33/33 `phase2` models** (`MAX_DATASET_SHARE=0.50`, `±20`-sample shift, clean `master_rhythm.npz`) + live 12-feature **CNN + RR + P-wave fusion** | **`rhythm_8__phase2` (`56.5 KB` INT8):** `AFIB` **`AUROC 0.9373`**, `argmax` Sens **`0.583`**, Spec **`0.960`**, **debounced `2.2 FA/h`!** (`hiSens`: `0.904`). `rhythm_9__phase2` (`F32`): **`0.6080` MIT / `0.6405` Common**, `AFDB` `AFIB` recall **`28.4% → 64.0%`** (`AFIB→AFL`: `65.4% → 15.4%`), fusion `AUROC 0.9456` (`6.3 FA/h`). |
| **2. High False Alarm Rate** | Upgraded [clinical_engine.h](../deploy/esp32/CardioEdgeAI/clinical_engine.h) with **`AlertTier`** (`INFO` / `CLINICAL` / `CRITICAL`), **SQI / `lowConf` suppression**, **`10 s` min AFIB/AFL duration**, and **`30 s` duplicate cooldown**; isolated PVC/PAC/couplet = `INFO` (zero buzz) | Episode-level 30 s deduplication cuts AFib FA/h from **`20.1 → 6.1 FA/h`** (`CNN-only → CNN+RR+P-wave`). Note: retrospective beat/window FA/h ≠ real-world wearable notification rate. |
| **3. `beat7` Not Production-Ready** | Hard-suppressed `L` (LBBB) and `R` (RBBB) alert promotion in [live_analyze.py](../src/evaluation/live_analyze.py) (`enable_experimental_bbb = False`) + added 1-command trainer [train_beat7_diverse.py](../src/models/train_beat7_diverse.py) | `L`/`R` raw counts remain visible as debug only until `train_beat7_diverse.py --model 11` passes the automatic `Sens ≥ 0.70 & Spec ≥ 0.90` BBB gate on `master_beat7_diverse.npz`. |
| **4. `AFDB` `13.6%` Root Cause Found** | Computed dataset-wise **4×4 rhythm confusion matrices** (`afib_fusion_episode_audit.json`) | **MAJOR finding:** On `AFDB`, `Chapman`, and `CPSC2018`, true `AFIB` was **not** called `SR`—it was predicted as **`AFL` (`65.4%` AFDB, `74.5%` Chapman, `52.2%` CPSC2018!)** due to `Chapman` AFL dominance. Only `MIT-BIH` confused `AFIB` with `SR` (`46.9%`). Mandatory `LODO` remains the next ML milestone. |
| **5. INT8 Quantization Policy & QAT** | Added [esp32_deployment_policy.json](../models/calibration/esp32_deployment_policy.json) blocking PTQ-collapsed models + [train_qat.py](../src/models/train_qat.py) QAT scaffold (Python 3.11/3.12) | **Phase 2 APPROVED for ESP32 INT8:** `beat` `7__phase2` (`22.6 KB`, `0.7605`), `8__phase2`, `11__phase2`; `rhythm` **`rhythm_8__phase2` (`56.5 KB`, `0.5262`, `AFIB` AUROC `0.9373`)**. **BLOCKED (Float32 web-only):** `rhythm_9__phase2` (`INT8: 0.1923`), `rhythm_10`, `rhythm_7`, `rhythm_5`, `rhythm_6`, `rhythm_10kd`. |
| **6. Hardware Safety Honesty** | Updated [Guide 23 §6](23-wearable-circuit-power-and-pinout-wiring.md) with explicit **WARNING** | **`GPIO 10` USB interlock is software-only — NOT galvanic isolation.** All 6 IEC 60601-1 electrical tests (`leakage`, `barrier`, `applied-part`, `single fault`, `charger fault`, `compliance`) are explicitly marked **`NOT TESTED`**. |

---

## Live Website Pipeline — 150-Record Benchmark & Tier 1 False-Positive Fixes

*Audited on **150 random recordings** (`9` training databases × `10` = `90` + `6` external `A:\\idm\\test-data` databases × `10` = `60`, seed `20261229`) through `src/evaluation/live_analyze.py:analyze_uploaded_ecg` (`7__phase2` + `rhythm_9__phase2`, float32). Multi-hour Holters (`afdb`, `ltafdb`, `nsrdb`: `10 min`; `edb`: `15 min`) were scored strictly against `.atr` labels in the exact same time window; `11/15` datasets used full recordings.*

### What Caused Mismatches & the 5 Tier 1 Fixes Applied (Zero Retraining)

1. **`Wide QRS` Hijacking (`25 → 0` headlines):** `_estimate_qrs_ms()` used an `8%` peak crossing across `±61 ms`, stretching normal beats (`ptbdb/s0464_re`: `100% N`) to `150 ms`. Tightened to `15%` peak crossing (`±47 ms @ 35%`), raised threshold `120 → 130 ms`, and capped `bbb_score` at `52.0` as a secondary conduction note.
2. **Noise/Slow-Rate `VT` False Positives (`30 → 13` headlines):** Any `3+` consecutive `V` beats fired `97% VT` even at `50–85 bpm` or during noise spikes (`cudb` `9/10`, `nstdb` `6/10`, `ltafdb` `11/206`). Added per-run **rate gate** (`≥ 100 bpm`, or `≥ 5` clean high-conf beats), **confidence gate** (`≥ 0.65`), and **waveform noise/clipping SQI gate**; slow `< 100 bpm` runs now reclassify as PVC/AIVR ectopy.
3. **Hidden Real `PAC` / `PVC` Burdens (`svdb`: `4/10 → 10/10`):** On `svdb/829`, `7__phase2` caught `63/80` real PACs (`3.2%`), yet `pac_score = 29.0` fell below `45.0`. Added a clinical burden rule (`≥ 2%` and `≥ 5` beats → `score ≥ 48.0`).
4. **12-Feature `CNN + RR + P-wave` AFib Fusion Wired into Headline:** Connected `_compute_fusion_afib()` into `_score_categories()` so AFib screening informs the top finding instead of sitting unused in `layers["rhythm"]`.
5. **Recording-Level SQI Guard:** Added `_assess_signal_quality()` (clipping, flatline, high-frequency noise, noisy-beat fraction) to warn and damp extreme `VT`/`AFIB`/`AFL` alerts when `SQI < 0.45`.

### Measured Before vs After (`py_compile` OK, `tests/test_common_format.py` `15/15 PASS`)

| Group | BEFORE (Match / Partial / Mismatch / 1-Lead) | AFTER (Match / Partial / Mismatch / 1-Lead) | Exact Match Rate | Δ Match / Δ Mismatch |
| :--- | :---: | :---: | :---: | :---: |
| **Train-9 (90)** | `43 / 14 / 24 / 9` | **`55 / 12 / 13 / 10`** | `53.1% →` **`68.8%`** | **`+12 / -11`** |
| **External-6 (60)** | `26 / 8 / 19 / 7` | **`34 / 2 / 17 / 7`** | `49.1% →` **`64.2%`** | **`+8 / -2`** |
| **GRAND TOTAL (150)** | `69 / 22 / 43 / 16` | **`89 / 14 / 30 / 17`** | `51.5% →` **`66.9%`** | **`+20 / -13` (`+15.4%`)** |

- **Top wins:** `svdb` `4/10 → 10/10`, `nsrdb-1.0.0` `7/10 → 10/10`, `incartdb` `8/10 → 9/10` (`0` mismatch), `edb-1.0.0` `1/10 → 5/10`, `chapman` `5/9 → 7/9`, `vfdb-1.0.0` **`10/10`** retained, `mitdb` **`8/10 MATCH, 2 PARTIAL, 0 MISMATCH`** retained.
- **Honest open trade-off:** Wiring `fusion_afib` with `rr_cv >= 0.08 or pnn50 >= 20.0` increased `Atrial Fibrillation` headlines `7 → 20`, introducing false `AFib` on `ltafdb-1.0.0` (`68`, `11`, `115`, `205`, `206` — even though `206`'s false `VT` was eliminated). **Next tweak:** tighten the promotion gate to `prob_pct >= 75.0 and rr_cv >= 0.12`.
