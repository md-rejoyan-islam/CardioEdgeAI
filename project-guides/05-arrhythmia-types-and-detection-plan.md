# Arrhythmia Categories and Single-Lead Sensor Feasibility Guide

*Verified Single-Lead arrhythmia categories, capabilities of the `AD8232` and `MAX30003` sensors, and the 3-layer implementation strategy based on the project's 9 raw ECG datasets (`mitdb`, `ptbxl`, `afdb`, `chapman`, `svdb`, `incartdb`, `cpsc2018`, `challenge2017`, `nstdb`) as well as `master_common.npz` (`2,868,545` beats) + `master_rhythm.npz` (`455,764` 4-class rows: `240,017` fit, `32,007` val, plus test splits) + `nstdb_stress.npz` (`25,578` stressed beats).*

---

## 1. Core 8 Arrhythmia Categories (Core 8 Project Targets)

| # | Category | Level | Detection Method | Brief Description | Dataset Availability & Label Source | AD8232 (`0.5–40 Hz` Analog) | MAX30003 (`18-bit`, `0.05/0.5 Hz` SPI) | Training & Deployment Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Normal Sinus Rhythm (`N`)** | Beat | Beat AI (`Trained`) | Normal, regular P-QRS-T heartbeat | **Yes** — `707,162` beats (`y == 'N'`): `svdb` (`162,246`), `challenge2017` (`164,056`), `incartdb` (`153,596`), `mitdb` (`90,581`), `chapman` (`66,402`), `ptbxl` (`53,775`), `cpsc2018` (`16,506`) | **Yes (Good)** — captures QRS and rhythm clearly | **Yes (Best)** — high 18-bit SNR and clean P-wave | Deployed in `v1` (`mitdb`); trained & INT8-optimized in 8-DB models (`6–9` local; `1..10kd` + `beat7` `--augment all,shift` on Colab) |
| 2 | **PAC / Supraventricular (`S`)** | Beat | Beat AI (`Trained`) | Premature extra beat originating from the atria | **Yes** — `16,934` beats (`y == 'S'`): `svdb` (`12,196`), `mitdb` (`2,780`), `incartdb` (`1,958`) | **Yes (Good)** — detectable via RR-timing and morphology | **Yes (Best)** — P-wave before premature beat is clearer | Deployed in `v1`; trained & INT8-optimized in 8-DB models (`6–9` local; `--augment all,shift` addresses SVDB `128 Hz` / `~17 ms` offset) |
| 3 | **PVC / Ventricular (`V`)** | Beat | Beat AI (`Trained`) | Premature wide-QRS beat originating from the ventricles—highly distinct in Single-Lead | **Yes** — `37,178` beats (`y == 'V'`): `incartdb` (`20,004`), `svdb` (`9,939`), `mitdb` (`7,235`) | **Yes (Very Good)** — wide QRS is clearly visible in Lead II | **Yes (Best)** — clean wide QRS and high dynamic range | Deployed in `v1`; trained & INT8-optimized in 8-DB models (`6–9` local; `beat7` + `--augment all,shift` on Colab) |
| 4 | **Atrial Fibrillation (`AFib`)** | Rhythm | Rhythm AI (`rhythm`, `9/10`) + RR Rule | Rapid, chaotic atrial activity with irregular RR intervals (increases stroke risk) | **Yes** — `637,682` beats (`rhythm_grp == 'AFIB'`): `afdb` (`510,030`), `challenge2017` (`36,791`), `cpsc2018` (`28,001`), `chapman` (`25,498`), `ptbxl` (`20,737`), `mitdb` (`11,481`), `incartdb` (`5,144`) | **Yes (Good)** — captures irregular RR and absent P-wave well | **Yes (Best)** — clean baseline and high motion immunity | Trainable as `AFIB` class in 4-class `rhythm` model (`SR, AFIB, AFL, OTHER`; prioritizing sequence `9/10`) + supported live in the web analyzer |
| 5 | **Atrial Flutter (`AFL`)** | Rhythm | Rhythm AI (`rhythm`, `9/10`) | Rapid rhythm similar to `AFib`, but featuring characteristic sawtooth F-waves | **Yes** — `131,709` beats (`rhythm_grp == 'AFL'`): `chapman` (`117,553`), `afdb` (`11,711`), `mitdb` (`1,381`), `ptbxl` (`1,064`) | **Yes (Moderate)** — `0.5–40 Hz` filter preserves `~250–350 BPM` (`~4–6 Hz`) F-waves | **Yes (Good)** — sawtooth flutter waves remain clear at 18-bit resolution | Trainable as `AFL` class in 4-class `rhythm` model on `master_rhythm.npz` (`43` discordant `Chapman` duplicate pairs excluded) + supported live |
| 6 | **Sinus Bradycardia** | Rate (`0 KB`) | Rate Engine (`< 60 BPM`) | Resting heart rate dropping below `60 BPM` (adult standard) | **Yes** — `145,640` raw beats (`chapman` `137,580`, `ptbxl` `4,773`, `mitdb` `3,287`; mapped to `SR` in 4-class `rhythm_grp` so Rate stays orthogonal) | **Yes (Best)** — R-peaks and long RR intervals are easily measurable | **Yes (Best)** — hardware R-peak and precise RR timing | Detected orthogonally to Rhythm AI by firmware/web `< 60 BPM` Rate Engine (avoids conflicting with `AFIB`/`OTHER`) |
| 7 | **Sinus Tachycardia** | Rate (`0 KB`) | Rate Engine (`> 100 BPM`) | Resting heart rate rising above `100 BPM` (adult standard) | **Yes** — `161,149` raw beats (`chapman` `145,595`, `ptbxl` (`14,194`), `mitdb` (`1,360`); mapped to `SR` in 4-class `rhythm_grp` so Rate stays orthogonal) | **Yes (Best)** — rapid R-peaks and short RR intervals are clearly measurable | **Yes (Best)** — hardware R-peak and precise RR timing | Detected orthogonally to Rhythm AI by firmware/web `> 100 BPM` Rate Engine (`live_analyze.py` emits pediatric notice if `Age < 12`) |
| 8 | **Bundle Branch Block (`LBBB` / `RBBB`)** | Conduction | Beat AI (`beat7`: `L`, `R`) | Widened QRS complex caused by blockage in the heart's electrical conduction pathways | **Yes** — Beat-level `beat_sym`: `L` `8,071` (`mitdb`), `R` `10,428` (`mitdb` `7,255`, `incartdb` `3,173`); Record-level `dx`: `ptbxl` (`LBBB` `7,450`, `RBBB` `18,761`), `chapman` (`3,584` / `8,783`), `cpsc2018` (`4,549` / `33,528`); `dx_super` (`CD`): `56,514` | **Yes (Partial)** — widened QRS is detectable, though separating `LBBB` vs. `RBBB` on Lead II alone is less distinct than `V1` | **Yes (Comparatively Better)** — QRS notches remain clear, though single Lead II still has `L` vs. `R` limitations | In 3-class `beat`, `L/R` remain inside `N`, whereas in **`beat7`, `L` and `R` are trained directly as 2 separate classes** (`mitdb:207` in `val`) |

---

## 2. Additional Trainable Single-Lead Categories (Categories 9–16)

| # | Category | Level | Detection Method | Brief Description | Dataset Availability & Label Source | AD8232 (`0.5–40 Hz` Analog) | MAX30003 (`18-bit`, `0.05/0.5 Hz` SPI) | Training & Deployment Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 9 | **Noisy / Artifact Signal (`~`)** | Signal Quality | Software SQI Gate (`Active`) + Hardware `LO+/LO-` (`Upcoming Stage`) | Motion artifact, muscle noise (EMG), or loose electrode signal | **Yes** — `9,577` beats (`rhythm == '~'` in `challenge2017`) + `nstdb_stress.npz`: `11,130` noisy beats (`25,578` total stressed beats) | **Yes (Good)** — detects `LO+/LO-` and saturating motion noise | **Yes (Best)** — built-in lead-on/off and superior artifact rejection | Clipping/flatline SQI gates (`SIGNAL_POOR` in `CardioEdgeAI.ino` & rail/flatline guard in `live_analyze.py`) are active; physical `LO+/LO-` GPIO wiring and dedicated noise class will be carried out in upcoming stages |
| 10 | **1st-Degree AV Block (`1AVB`)** | Conduction / Rhythm | `0.05 Hz` PR+ST Model (`train_1avb_sttc.py`) | Prolonged PR interval (`> 200 ms`) between P-wave and QRS | **Yes** — `23,261` beats (`dx` `270492004`) + `ptbxl` `1AVB` (10-s record-level `dx`) | **Partial** — weak P-waves may be masked under low SNR during movement | **Yes (Good)** — P-wave and PR interval remain clear in 18-bit ADC | Offline software pipeline implemented (`PTB-XL` `0.05 Hz` vs `0.50 Hz` LightGBM `AUROC 0.9231` / `0.9336` in `models/pipeline_005hz/`); physical `MAX30003` SPI capture will be carried out in upcoming stages |
| 11 | **SVT / Atrial Tachycardia (`SVT` / `AT`)** | Rhythm | Rhythm AI (`OTHER`) + Pattern Rule | Sudden-onset very fast narrow-QRS rhythm originating above the ventricles | **Yes** — `rhythm == 'SVT'` (`16,335`), `AT` (`2,460+`, mapped strictly to `rhythm_grp == 'OTHER'` in `src/data/common.py`) | **Yes (Good)** — rapid narrow QRS and abrupt rate increase are clear | **Yes (Best)** — ectopic P-wave and precise RR timing | Strictly mapped to `OTHER` (separate from Sinus Tachycardia `SR`) in `master_rhythm.npz` + `SVT Run` pattern rule in web analyzer |
| 12 | **Sinus Arrhythmia (`SA` / `SARRH`)** | Rhythm | Firmware HRV Rule / Classifier | Normal beat-to-beat heart rate fluctuation synchronized with respiration | **Yes** — `rhythm` `SA` (`18,307`, + `SA,SB` `5,729`, `SA,SR` `2,280`), `SARRH` (`8,169`) | **Yes (Best)** — relies solely on RR-interval variance | **Yes (Best)** — accurate beat-to-beat RR intervals | Easily separable using RR variability / HRV features |
| 13 | **Paced Beat (`/`, `PACE`)** | Beat / Device | Beat AI (`beat7`: `Q`) | Heartbeat initiated by an artificial pacemaker | **Yes** — `beat_sym == '/'` (`7,023`); `rhythm == 'P'` (`7,970`), `'PACE'` (`3,016`) (under `y == 'Q'`) | **Partial** — `40 Hz` LPF attenuates tiny pacing spikes (`~0.1–2 ms`); only wide paced QRS is visible | **Comparatively Better** — wider bandwidth and 18-bit capture preserve paced morphology better | **Trained separately as `Q` class in `beat7` task** (`mitdb 102/104 → fit`, `107 → val`, `217 → test`) |
| 14 | **Fusion Beat (`F`)** | Beat | Beat AI (`beat7`: `F`) | Hybrid beat formed by simultaneous fusion of a normal beat and a PVC | **Yes** — `beat_sym == 'F'`: `1,044` (`mitdb` `802`, `incartdb` `219`, `svdb` `23`) + `982` `f` (paced-fusion) | **Yes (Moderate)** — captures intermediate QRS shape | **Yes (Good)** — subtle QRS variations are preserved | **Trained directly as `F` class in `beat7` task** (with smoothed `class_weights`) |
| 15 | **ST-T Abnormality (`STTC` / `TWC` / `STDD` / `TWO`)** | Morphology | `0.05 Hz` PR+ST Model (`train_1avb_sttc.py`) | ST-segment depression/elevation or T-wave changes | **Yes** — `dx_super == 'STTC'` (`28,507` single, `58,000+` combined), `164934002` `TWC` (`87,823`), `429622005` `STDD` (`41,378`), `59931005` `TWO` (`35,623`) (10-s record `dx`) | **No (Not Recommended)** — `0.5 Hz` 2-pole analog HPF distorts slow ST-segments | **Yes (in `0.05 Hz` mode)** — ST stays intact under programmable `0.05 Hz` digital HPF | Offline `0.05–40 Hz` vs `0.50–40 Hz` `LightGBM` pipeline verified on `PTB-XL` (`0.05 Hz` `AUROC 0.8935`, `F1 0.8273` vs `0.50 Hz` `AUROC 0.8895`); hardware SPI capture will be carried out in upcoming stages |
| 16 | **Pre-Excitation / WPW (`PREX`)** | Conduction | Rhythm AI (`OTHER`) / Upcoming PR | Short PR and slurred onset of QRS (delta wave) caused by an accessory pathway | **Yes** — `8,845` beats (`rhythm == 'PREX'` in `mitdb`) | **Limited** — subtle delta wave can be blurred by `0.5 Hz` filter and ADC noise | **Comparatively Better** — delta wave is better preserved in 18-bit resolution and `0.05 Hz` mode | Included in `OTHER` group in `rhythm` task; dedicated PR-based detection will be carried out in upcoming stages |

---

## 3. Current 3-Layer Implementation Overview

| Implementation Layer | Included Categories | Technical Approach |
| :--- | :--- | :--- |
| **Layer 1: Beat AI (`beat` 3-class / `beat7` 7-class)** | `#1 N`, `#2 S`, `#3 V` + in `beat7`: **`#8 LBBB (L) / RBBB (R)`**, **`#14 Fusion (F)`**, **`#13 Paced (Q)`** | `360`-sample single-heartbeat morphology (`0.4 s` before + `0.6 s` after) + `4` RR features (`--loss focal`, `--oversample-rare` supported; plus Attention-MIL over `'U'` records in `train_mil.py`) |
| **Layer 2: Rhythm AI (`rhythm` 4-class, prioritizing `9/10`)** | **`#4 AFib`**, **`#5 AFL`**, **`#11 SVT / AT / #16 WPW (`OTHER`)`**, `SR` *(including Brady/Tachy sinus rate)* | 4-class training on balanced 20-beat blocks from `master_rhythm.npz` (`43` discordant `Chapman` duplicates excluded; orthogonal to Brady/Tachy Rate Engine) and recording-level averaged prediction |
| **Layer 3: Deterministic Rules, `SQI` & HRV** | `#6 Brady`, `#7 Tachy`, `#12 Sinus Arrhythmia`, `#9 Noisy (~)` (software SQI), and **`VT` (`>=3 V`), `Bigeminy / Couplet`, `Sinus Pause (RR > 2.0 s)`, `SVT Run`, `Wide QRS (>=120 ms)`** | Zero-AI-cost pattern/threshold/clipping-flatline quality gates in `src/evaluation/live_analyze.py` and `CardioEdgeAI.ino` |
| **Experimental `0.05 Hz` & Upcoming Hardware Integration** | `#10 1AVB` and `#15 STTC` (`MAX30003 @ 0.05 Hz` HPF mode) | Offline `0.05–40 Hz` `LightGBM` software pipeline verified on raw `500 Hz` `PTB-XL` (`src/models/train_1avb_sttc.py`); physical `MAX30003` SPI board integration will be carried out in upcoming stages |

---

## 4. Normal vs Abnormal Classification Flowchart (Parent → Child)

```mermaid
flowchart TD
    ECG["ECG Signal Input"] --> SQI{"Signal Quality (SQI)"}
    SQI -->|"Poor (SQI < 0.45)"| WARN["Low Quality / Uncertain Warning\n(High-severity alerts damped to 42%)"]
    SQI -->|"Good"| SPLIT["Classification (16 Categories)"]

    SPLIT --> NORM["Normal"]
    NORM --> NSR["Normal Sinus Rhythm (N)"]

    SPLIT --> ABN["Abnormal (15 Categories)"]

    ABN --> P1["Parent: Beat Morphology (AI)"]
    P1 --> C1A["PAC / Supraventricular (S) [Active]"]
    P1 --> C1B["PVC / Ventricular (V) [Active]"]
    P1 --> C1C["Fusion Beat (F) [Needs 7-Class]"]
    P1 --> C1D["Paced / Unknown (Q) [Needs 7-Class]"]
    P1 --> C1E["LBBB (L) [Suppressed / Experimental]"]
    P1 --> C1F["RBBB (R) [Suppressed / Experimental]"]

    ABN --> P2["Parent: Rhythm Disorder (AI + Fusion)"]
    P2 --> C2A["Atrial Fibrillation (AFib) [Active]"]
    P2 --> C2B["Atrial Flutter (AFL) [Active]"]
    P2 --> C2C["SVT / Other Rhythm [Active]"]

    ABN --> P3["Parent: Heart Rate (RR Engine)"]
    P3 --> C3A["Sinus Bradycardia (<60 BPM) [Active]"]
    P3 --> C3B["Sinus Tachycardia (>100 BPM) [Active]"]

    ABN --> P4["Parent: Pattern Rules (Sequence)"]
    P4 --> C4A["Ventricular Tachycardia (VT >=100 BPM) [Active]"]
    P4 --> C4B["Ventricular Bigeminy / Couplet [Active]"]
    P4 --> C4C["Sinus Pause / Arrest (>2.5 s) [Active]"]

    ABN --> P5["Parent: Conduction (QRS Rule)"]
    P5 --> C5A["Wide QRS / Conduction Delay (>=130 ms) [Secondary Note]"]
```

- **`[Active]`:** enabled by default on the website (`1` Normal + `11` Abnormal = **`12`**).
- **`[Needs 7-Class]`:** enabled when selecting `beat7_phase2` (`2`: `F`, `Q`).
- **`[Suppressed / Experimental]`:** disabled until retrained and validated on `master_beat7_diverse.npz` (`2`: `LBBB`, `RBBB`).
