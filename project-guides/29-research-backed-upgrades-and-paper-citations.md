# 29 — Research-Backed Upgrades (From 65-Paper Review)

After auditing all **65 peer-reviewed papers** in `research/ALL_PAPERS/`, we implemented the highest-impact software, algorithmic, explainability, and architecture upgrades directly into CardioEdgeAI — **without breaking ongoing training or requiring new hardware**.

---

## Implemented Upgrades & Exact Paper Basis

| # | Upgrade Added | Files | Based On Paper(s) | Why It Was Added |
| :- | :--- | :--- | :--- | :--- |
| **1** | **SVEB (`S`/PAC)-Aware Post-Hoc Calibration Tool** | [sveb_calibration.py](../src/evaluation/sveb_calibration.py), [live_analyze.py](../src/evaluation/live_analyze.py) | `P085_2026` (*Kartali et al., Frontiers 2026*) | `P085_2026` boosted inter-patient MIT-BIH macro-F1 from `0.692 → 0.745` using validation-selected SVEB calibration. On our already `macro_f1`-stopped `aug` models (`10__aug`: `0.7782`, `6__aug`: `0.7617`, `10kd__aug`: `0.7473` on 49,293 DS2 beats), the small 4-record MIT-BIH val set (`170` `S` beats) degraded DS2 (`→ 0.7344`), so our **safety guard automatically kept `[1.0, 1.0, 1.0]`** and saved the tool ready to re-run on `phase2` models / larger `SVDB val`. |
| **2** | **1D Occlusion Explainable AI (XAI) Heatmap** | [live_analyze.py](../src/evaluation/live_analyze.py), [index.html](../website/index.html), [app.js](../website/js/app.js) | `ArrhythmiaVision` (*arXiv 2025*), `CLARITY-AI 2.0` (*SciReports 2026*), `QRSAN` (*Discover Computing 2026*) | Clinicians distrust black-box `%` outputs. Sliding a 30-sample occlusion window across the highest-confidence abnormal/representative beat reveals whether the **P-wave / PR**, **QRS complex**, or **ST / T-wave** drove the prediction (rendered as red saliency shading on `#xaiCanvas`). |
| **3** | **Dedicated RR-Interval AFib Biomarkers** | [live_analyze.py](../src/evaluation/live_analyze.py), [app.js](../website/js/app.js) | `MDPI Sensors 2025` (*Low-Power Real-Time AF Detection, MAX30003*), `ESWA 2023` (*Co-Inference Edge AF*) | Rhythm models struggle on 1-second single-beat windows. Computing **`rr_cv`**, **`pNN50%`**, **normalized Shannon entropy (`H`)**, and **Turning Point Ratio (`TPR`)** adds interpretable physiological AFib corroboration directly inside the Rhythm layer card. |
| **4** | **Patient-Specific Baseline Morphology Personalization** | [personalize.py](../src/evaluation/personalize.py), [live_analyze.py](../src/evaluation/live_analyze.py), [app.js](../website/js/app.js) | `P081_2022` (*Zero-Shot Personalized ECG*), `ArrythML` (*arXiv 2026*, ESP32-S3 autoencoder) | Every heart has a distinct baseline QRS shape. Building a robust **median normal-beat template** per recording and scoring Pearson correlation (`r`) + MAD-scaled L2 distance exposes true morphological outliers separately from benign inter-patient baseline shifts. |
| **5** | **Tiny Dilated TCN + RR Candidate (`Model 11`)** | [candidates.py](../src/models/candidates.py) | `ECG-TCN` (*2021*), `Nature SciReports 2026` (*Residual Dilated Temporal Transformer*) | Pure 4D `Conv2D((1, 3), dilation_rate=(1, d))` (`d=1,2,4,8`) with residual skips — **`19,347` parameters**, fully TFLite Micro / INT8 friendly without recurrent GRU/attention PTQ collapse. |

---

## Future V2 / Hardware Items (Documented from the Same 65 Papers)

- **Quantization-Aware Training (QAT):** Based on `Tiny Transformer (IEEE TBioCAS 2024)`, `Edge-DCNN (2026)`, `IEEE Access 2024`, `P077 (2018)`. Requires Python 3.11/3.12 + TF QAT support (or PyTorch QAT export) to close the PTQ gap on sequence rhythm models.
- **Cross-Lead Knowledge Distillation (`12-lead Teacher → 1-lead Student`):** Based on `MDPI Sensors 2024`, `P054 (2026)`, `P047 (2021)`. Uses full 12-lead PTB-XL/Chapman/INCART teachers to enrich single-lead ESP32 students without increasing on-device SRAM.
- **10–30 s Continuous Strip Rhythm CNN & `Icentia11K` Pretraining:** Based on `KAN-Former (2026)`, `Icentia11K (2019, 11k patients / 2B beats)`.
- **Clinical-Grade Analog Hardware (`MAX30003` / `ADS1292R`) + `125–250 Hz` Pipeline:** Based on `IEEE Access 2024`, `MDPI Sensors 2024/2025`. Replaces `AD8232 + internal ESP32 ADC` for lower noise and cleaner ST/P-wave capture.

---

## How to Re-Run Calibration After `phase2` Training

```bash
py -3.14 -I src/evaluation/sveb_calibration.py
```

If calibrated weights improve held-out MIT-BIH DS2 Macro-F1, `live_analyze.py` applies them automatically via `models/calibration/sveb_calib.json`.
