# 30 — Per-Class Threshold Calibration, Sensitivity/Specificity & False Alarm Rate (`Phase 2`)

*Measured on patient-disjoint held-out `val` and `test` splits (`src/evaluation/threshold_calibration.py`) — thresholds are fitted **strictly on `val`** (zero test leakage) and all clinical metrics below are reported on **`test`**.*

---

## 1. Phase 2 Headline Wins (`phase2` vs previous `aug`)

| Model / Task | Key Metric | Old `aug` | **New `phase2`** | Improvement |
| :--- | :--- | :---: | :---: | :---: |
| **`7__phase2`** *(Beat, `22.6 KB` INT8)* | MIT-BIH DS2 `Macro-F1` (`S` / PAC F1) | `0.7782` (`0.455`) | **`0.7914` (`0.550`)** | **`+0.013` F1 (`+0.095` PAC!)** |
| **`rhythm_8__phase2`** *(Rhythm, `56.5 KB` INT8)* | `AFIB` AUROC / `argmax` F1 / debounced FA/h | `0.8161` / `0.305` / `11.8` | **`0.9373` / `0.565` / `2.2 FA/h`!** | **`+0.121` AUC / `-81%` FA/h!** |
| **`rhythm_8__phase2`** *(Rhythm, `56.5 KB` INT8)* | `AFL` AUROC / debounced FA/h | `0.9211` / `31.8` | **`0.9458` / `3.8 FA/h`!** | **`-88%` FA/h!** |
| **`rhythm_8__phase2`** *(Rhythm, `56.5 KB` INT8)* | `SR` AUROC | `0.7265` | **`0.9054`** | **`+0.179` AUC!** |
| **`rhythm_9__phase2`** *(Rhythm F32 desktop)* | `AFDB` true-`AFIB` recall (`AFIB→AFL` error) | `28.4%` (`65.4%`) | **`64.0%` (`15.4%`)!** | **`+35.6%` recall!** |
| **`11__beat7_phase2`** *(TCN Beat7, `46.8 KB` INT8)* | MIT-BIH INT8 Macro-F1 / `L` AUROC | `0.380` / `0.828` | **`0.4304` / `0.965`** | **`+0.050` F1 / `+0.137` AUC!** |

---

## 2. Measured Held-Out `test` Results (`models/calibration/per_class_thresholds.json`)

### A. Primary Beat Model — `7__phase2` (`N / S / V`, `22.6 KB` INT8)
*Patient-disjoint `master_common.npz` — `val`: `40,007` beats (`8.37 h`), `test`: `82,063` beats (`19.11 h`).*

| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 | `high_sensitivity` (thr) → Sens / Spec | `low_false_alarm` (thr) → Sens / Spec / deb FA/h |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`N`** (normal) | `0.9804` | `0.970` | `0.923` | `0.982` | `24.6 → 14.3` | `0.20` → `0.988 / 0.818 / 0.987` | `0.54` → `0.959 / 0.942` | `0.76` → `0.857 / 0.979 / 4.1` |
| **`S` (PAC)** | **`0.9833`** | `0.847` | `0.975` | `0.622` | **`105.5 → 9.2`** | **`0.57` → `0.742 / 0.989 / 0.699`** | **`0.27` → `0.947 / 0.945`** | `0.47` → `0.841 / 0.980 / 7.3` |
| **`V` (PVC)** | **`0.9725`** | `0.822` | `0.990` | `0.807` | **`42.9 → 4.0`!** | `0.41` → `0.846 / 0.987 / 0.805` | **`0.30` → `0.903 / 0.958`** | `0.36` → `0.873 / 0.979 / 7.7` |

### B. Primary ESP32 Rhythm Model — `rhythm_8__phase2` (`SR / AFIB / AFL / OTHER`, `56.5 KB` INT8)
*Patient-disjoint `master_common.npz` (`BRADY`/`TACHY` collapsed into `SR`) — `val`: `40,002` beats (`8.12 h`), `test`: `80,007` beats (`17.19 h`).*

| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 | `high_sensitivity` (thr) → Sens / Spec | `low_false_alarm` (thr) → Sens / Spec / deb FA/h |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`SR`** (normal) | **`0.9054`** | `0.816` | `0.871` | `0.889` | `83.9 → 20.7` | `0.11` → `0.931 / 0.644 / 0.936` | `0.13` → `0.924 / 0.667` | `0.95` → `0.308 / 0.975 / 2.8` |
| **`AFIB`** | **`0.9373`** | **`0.583`** | **`0.960`** | **`0.565`** | **`174.0 → 2.2`!** | **`0.28` → `0.773 / 0.913 / 0.553`** | **`0.14` → `0.904 / 0.808`** | **`0.66` → `0.331 / 0.991 / 0.5`!** |
| **`AFL`** | **`0.9458`** | `0.702` | `0.933` | `0.344` | **`304.4 → 3.8`!** | `0.35` → `0.767 / 0.929 / 0.359` | `0.12` → `0.921 / 0.814` | **`0.65` → `0.278 / 0.992 / 0.5`!** |
| **`OTHER`** | `0.8172` | `0.606` | `0.905` | `0.282` | `425.1 → 20.2` | `0.39` → `0.673 / 0.893 / 0.286` | `0.05` → `0.876 / 0.382` | **`0.84` → `0.063 / 0.994 / 0.6`!** |

### C. Web Float32 Rhythm Model — `rhythm_9__phase2` (`CNN+GRU`, Float32 only — DO NOT flash INT8!)
| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`SR`** | `0.8286` | `0.746` | `0.776` | `0.837` | `145.1 → 16.7` | `0.06` → `0.904 / 0.502 / 0.911` |
| **`AFIB`** | `0.8344` | `0.412` | `0.915` | `0.341` | `364.1 → 17.6` | `0.34` → `0.544 / 0.880 / 0.368` |
| **`AFL`** | `0.9021` | `0.658` | `0.895` | `0.245` | `476.5 → 23.3` | `0.36` → `0.743 / 0.877 / 0.245` |
| **`OTHER`** | `0.8527` | `0.673` | `0.924` | `0.352` | `339.7 → 27.5` | `0.47` → `0.652 / 0.935 / 0.372` |

### D. 7-Class Beat Model — `11__beat7_phase2` (`Tiny Dilated TCN`, `46.8 KB` INT8 — EXPERIMENTAL)
*Evaluated on patient-diverse `master_beat7_diverse.npz` (`val`: `42,510` beats / `9.11 h`, `test`: `60,093` beats / `13.59 h`).*

| Class | AUROC | `argmax` Sens | `argmax` Spec | `argmax` F1 | Raw FA/h → Debounced FA/h | `balanced` (thr) → Sens / Spec / F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`N`** | `0.8236` | `0.982` | `0.501` | `0.931` | `448.8 → 55.5` | `0.38` → `0.990 / 0.494 / 0.934` |
| **`L` (LBBB)** | **`0.9650`** | `0.006` | `1.000` | `0.013` | `0.1 → 0.0` | `0.05` → `0.023 / 1.000 / 0.044` |
| **`R` (RBBB)** | `0.6401` | `0.002` | `0.992` | `0.004` | `34.1 → 2.6` | `0.05` → `0.015 / 0.972 / 0.020` |
| **`S` (PAC)** | **`0.9900`** | `0.892` | `0.982` | `0.647` | `76.4 → 4.9` | `0.73` → `0.599 / 0.997 / 0.693` |
| **`V` (PVC)** | **`0.9940`** | `0.864` | `0.991` | `0.834` | `37.2 → 3.3` | `0.25` → `0.950 / 0.976 / 0.749` |
| **`F` (Fusion)** | `0.9113` | `0.463` | `0.998` | `0.295` | `8.2 → 0.6` | `0.48` → `0.448 / 0.999 / 0.361` |
| **`Q` (Paced)** | **`0.9707`** | `0.738` | `1.000` | `0.843` | `2.1 → 0.0` | `0.67` → `0.654 / 1.000 / 0.789` |

> **Honest BBB note:** Even though `L` AUROC jumped from **`0.828 → 0.965`**, argmax `L`/`R` Sensitivity remains `0.006` / `0.002` because `phase2` trained on `master_common.npz` rather than `master_beat7_diverse.npz`. Live `L`/`R` alerts stay **disabled** (`enable_experimental_bbb = False`) until `train_beat7_diverse.py --model 11` passes `Sens ≥ 0.70 & Spec ≥ 0.90`.

---

## 3. Live API Integration & Re-Run Command

- `src/evaluation/live_analyze.py` loads `models/calibration/per_class_thresholds.json` automatically into `response["calibration"]`.
- **Re-run:** `py -3.14 -I src/evaluation/threshold_calibration.py`
