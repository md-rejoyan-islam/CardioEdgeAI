# Dataset Imbalance, Domain-Shift, and Training Considerations Across the 9 Databases

*Detailed technical record of the class and patient imbalances across CardioEdgeAI's 9 ECG databases (`mitdb`, `ptbxl`, `afdb`, `chapman`, `svdb`, `incartdb`, `cpsc2018`, `challenge2017`, `nstdb`), the **6 non-count domain-shift & signal issues** that occur under naive conversion/training, the mitigations implemented in the codebase, and the planned next steps for future scope.*

---

## 1. Observed Beat & Unique-Patient Imbalance (`beat`, `beat7`, `rhythm`)

Exact split counts and unique patient counts (`pts`) measured from [`common_data.py`](../src/models/common_data.py) and `patient_counts()`:

### 1.1 Beat Tasks (`beat` 3-Class & `beat7` 7-Class)

| Class | `beat` (`fit` / `val` / `mitbih test`) | `beat7` (`fit` / `val` / `mitbih test`) | Unique Patients (`beat7` `fit / val / test`) | Primary Imbalance / Risk |
|---|---|---|---|---|
| **`N` (Normal)** | `474,512` / `25,998` / `44,653` | `467,039` / `35,311` / `36,818` | `11,196` / `13` / `21` *(+ `common 2,312`, `cpsc 1,066`)* | Dominates **~90%+** of all labelled beat rows. |
| **`V` (PVC)** | `26,195` / `1,400` / `3,434` *(+ `svdb_incart 5,596`)* | `25,991` / `2,200` / `3,377` *(+ `svdb_incart 5,596`)* | `85` / `14` / `17` *(+ `svdb_incart 19`)* | Strong patient diversity across 3 hospitals. |
| **`S` (PAC)** | `10,577` / `1,013` / `1,835` *(+ `svdb_incart 3,477`)* | `10,471` / `1,146` / `1,835` *(+ `svdb_incart 3,477`)* | `78` / `13` / `16` *(+ `svdb_incart 17`)* | **`~72%` (`12,196`) originate from `128 Hz SVDB`** with `~17 ms` annotation offset. |
| **`L` (LBBB)** | *(merged in `N`)* | `2,490` / `1,457` / `4,116` *(+ `0 svdb_incart`)* | **`1 pt` / `1 pt` / `2 pts`** *(4 MIT-BIH patients total)* | `~8k` beats, but only **4 unique patients** (`PTB-XL/Chapman` lack beat labels). |
| **`R` (RBBB)** | *(merged in `N`)* | `3,703` / `3,250` / `3,465` *(+ `0 svdb_incart`)* | **`3 pts` / `2 pts` / `3 pts`** | `incartdb` `test` has **`0`** `R` beats (fall in `fit/val`); single Lead II limit. |
| **`F` (Fusion)** | *(excluded)* | `533` / `41` / `388` *(+ `svdb_incart 82`)* | `23 pts` / `3 pts` / `7 pts` | **`~876 : 1` sparser than `N`** (`533` `fit` beats). |
| **`Q` (Paced/Unknown)** | *(excluded)* | `4,185` / `2,090` / `1,805` *(+ `svdb_incart 39`)* | `22 pts` / `3 pts` / **`3 pts`** *(only `1` paced `/` `test` patient: `mitdb:217`)* | Only **1 paced `/` patient (`mitdb:217`)** in `test`. |

### 1.2 Rhythm & Rule-Based Categories

* **`rhythm` (`4`-Class `SR, AFIB, AFL, OTHER`):** Balanced caps give `fit: 60,000–60,012`, `val: 8,000–8,004`, `common test: 10,538–16,000` per class (`455,764` rows loaded; **`AFL = 0` in `cpsc_challenge`** and **`0` rhythm test rows in `svdb_incart`**). In raw `master_common.npz`, `~80%` of `AFIB` comes from `AFDB` (`250 Hz`, `ECG1`) and `~89%` of `AFL` from `Chapman` (`500 Hz`).
* **`1AVB` (`23,261` beats) & `STTC` (`58,000+` beats):** Available only as 10-second **record-level** tags without beat-level PR markers, while `0.5 Hz` analog/digital high-pass filtering distorts ST segments.

---

## 2. Failure Modes Caused by Naive Imbalanced Training

1. **Majority Collapse (`Accuracy Trap`):** Under unweighted loss (`N` vs `F` `876:1`), predicting all `N` yields `~90%+` accuracy while minority `S/F/Q` recall collapses near zero.
2. **Premature `val_accuracy` Early Stopping:** Stopping on legacy `MIT-BIH val_accuracy` (`10,250` beats, only `170` `S`) caused sequence models like `Model 9` to halt at epoch `1` (`0.584` on Test A).
3. **`SVDB 128 Hz` & `AFDB/Chapman` Database Shortcuts:** Models learn database bandwidth/smoothness (`"smooth = S"`, `"ECG1 250 Hz = AFIB"`) rather than physiology.
4. **Rate–Rhythm Softmax Competition & `SVT` Conflict:** Legacy `6`-class rhythm merged `SVT -> TACHY` and forced `AFIB` with RVR (`>100 BPM`) to compete against `TACHY`, while `1.0 s` single-beat CNNs lacked multi-beat irregularity context.
5. **Single-Patient Memorization (`L`, `Q`):** With only `4` patients for `L` and `1` `/` test patient for `Q`, unguarded training risks patient-specific template memorization.

---

## 3. Six Additional Non-Count Dataset Issues Across the 9 Databases

Even when sample counts are equalized, combining 9 heterogeneous ECG archives introduces **6 structural domain-shift and signal considerations** that must be accounted for during preprocessing and training:

| # | Issue | Root Cause Across the 9 Databases | Training / Evaluation Impact |
|---|---|---|---|
| **1** | **Heterogeneous Sampling Rates & Anti-Aliasing Smoothness** | Native rates span `128 Hz` (`svdb`), `250 Hz` (`afdb`), `257 Hz` (`incartdb`), `300 Hz` (`challenge2017`), `360 Hz` (`mitdb`), and `500 Hz` (`ptbxl/chapman/cpsc`). Upsampling `128 Hz` cannot restore true high-frequency QRS energy. | Creates systematic spectral sharpness differences across hospitals unless normalized by `--augment rate`. |
| **2** | **Lead Placement & Axis Mismatch** | `mitdb` uses `MLII` (except **`V5`** fallback on `102/104`), `svdb/afdb` use ambulatory **`ECG1`**, `incart/ptbxl/chapman/cpsc` use **`Lead II`**, and **`challenge2017` is handheld AliveCor `Lead I`**. | QRS polarity, R/S ratio, and P-wave visibility shift across `Lead I`, `V5`, and `Lead II`, degrading cross-database transfer (`Test C`/`D`). |
| **3** | **R-Peak Definition & Annotation Offset Jitter** | `mitdb/svdb/incart` use human `.atr` (`annot`, with **`SVDB` median `-17 ms` early**), `afdb` uses automated **`.qrs` (`auto`)**, `ptbxl/chapman/cpsc/challenge` use **3-detector consensus (`detected`)**, and ESP32 uses a causal derivative detector. | Uncentered beat windows shift QRS morphology inside the 360-sample frame unless trained with `--augment shift`. |
| **4** | **Annotation Granularity Mismatch (`Beat` vs `Segment` vs `Record`)** | Only 3 databases (`mitdb/svdb/incart`) have beat-level labels; `afdb` has segment rhythms (`y = 'U'`); the other 4 databases carry only 10-second record diagnoses. | Co-occurring `PVC/PAC/LBBB/RBBB` beats inside abnormal 10-s records stay `'U'` to prevent noisy label leakage into `beat/beat7`. |
| **5** | **Co-Occurring Arrhythmias vs Single-Label Softmax** | Real recordings exhibit overlapping states (`AFIB + RVR >100 BPM`, `AFIB + PVC`, `LBBB + AFIB`, `AFIB + AFL`). | Single-label softmax forces mutually exclusive outputs; mixed `AFIB+AFL` labels resolve via deterministic priority `_RHYTHM_PRIORITY = ("AFIB", "AFL", "OTHER", "SR")`. |
| **6** | **Record Length Z-Score Sensitivity & Discordant Duplicates** | `ptbxl/chapman/cpsc` are short **`6–10 s`** snapshots while `mitdb/svdb/afdb` are **`30 min–10 hr`** Holter tapes; additionally, `Chapman/CPSC/Challenge` contained `339` duplicate groups (`683` records) with **`43 + 1` conflicting `AFIB`/`AFL` pairs**. | A couple of large PVCs inside a `10 s` strip skew per-record $\mu$ and $\sigma$ far more than in a `30 min` Holter tape, shifting Z-scored amplitude; discordant duplicates corrupt rhythm training unless stripped. |

---

## 4. Mitigations Implemented in the Codebase

| # | Target Problem | Implemented Fix | Files / Flags |
|---|---|---|---|
| **1** | **Class Imbalance (`N` vs `S/V/F/Q`)** | `beat` supports `--weights v1` (preserving minority `S/V` share) and `--weights smoothed` (`n_c^-0.65`), **`--loss ce|focal`** (`sparse_focal_loss`), and **`--oversample-rare`** (`rare_oversample_rows()` inside `fit` only); `beat7` uses `^0.65` clipped `[0.25, 15.0]`; `rhythm` uses balanced `[0.25, 5.0]`. | [`common_data.py`](../src/models/common_data.py#L225-L301), [`train_common_nn.py`](../src/models/train_common_nn.py#L316-L331) |
| **2** | **Early Stopping & Validation Alignment** | Process 1 (`beat`) and all tasks default to **`--stop-on macro_f1`** and validate on **`MIT-BIH + SVDB val` (`28,411` beats)**. | [`common_data.py`](../src/models/common_data.py#L208-L216), [`train_common_nn.py`](../src/models/train_common_nn.py#L412-L420) |
| **3** | **`128 Hz`, Polarity, Noise & R-Peak Jitter** | Added `--augment all,shift` (`rate` `128 Hz`, `12–24 dB NSTDB noise`, `polarity`, `±6` sample / `±16.7 ms` `shift`) and `test_c_by_database.py` per-hospital breakdown. | [`augment.py`](../src/models/augment.py), [`test_c_by_database.py`](../src/evaluation/test_c_by_database.py) |
| **4** | **Rhythm Shortcuts, Discordant Duplicates & Rate Overlap** | `slim_rhythm()` balances blocks across `(split, rhythm_grp, dataset)` (`60k/8k/16k` caps), excludes `88` discordant duplicate records (`43 Chapman + 1 CPSC`), enforces **`4`-class (`SR, AFIB, AFL, OTHER`)** orthogonally to the Rate Engine, maps `SVT -> OTHER`, prioritizes `9/10` sequence models, and runs **`rhythm_lodo.py --lodo`**. | [`common.py`](../src/data/common.py), [`slim_master.py`](../src/data/slim_master.py), [`rhythm_lodo.py`](../src/evaluation/rhythm_lodo.py), [`live_analyze.py`](../src/evaluation/live_analyze.py) |
| **5** | **Duplicate Leakage & Patient Transparency** | [`duplicates.py`](../src/data/duplicates.py) locks all `339` duplicate groups to identical `patient_id` and `split`; [`patient_counts()`](../src/models/common_data.py#L239-L259) logs unique patients per class/split in every result JSON. | [`duplicates.py`](../src/data/duplicates.py), [`common_data.py`](../src/models/common_data.py#L239-L259) |
| **6** | **Offline-to-Firmware Parity & Input Swap** | [`firmware_parity.py`](../src/evaluation/firmware_parity.py) benchmarks causal biquad + `50 Hz` notch + `10 s` rolling Z-score + `RR` parity on `49,181` DS2 beats (`Model 6`: `0.7513 -> 0.7397`); `CardioEdgeAI.ino` binds inputs dynamically by tensor `bytes`. | [`firmware_parity.py`](../src/evaluation/firmware_parity.py), [`CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L99-L116) |
| **7** | **Unused `'U'` Beats in Record-Level Databases (`PTB-XL/Chapman/CPSC`)** | Weakly-Supervised Gated-Attention MIL (`7,973` params) trained on `16`-beat `'U'`/`'N'` bags (`fit=11,853`, `val=1,918`, `test=3,404`): test **`macro-AUROC 0.8811`**, `macro-F1 0.5982` (`LBBB AUROC 0.9487`, `RBBB 0.8505`, `PAC 0.8360`, `PVC 0.8894`). | [`train_mil.py`](../src/models/train_mil.py), [`mil_report.json`](../models/mil_models/mil_report.json) |
| **8** | **`1AVB (PR > 200 ms)` & `MAX30003`-Mode (`0.05 Hz`) `STTC`** | Patient-disjoint `0.05–40 Hz` vs `0.50–40 Hz` PR+ST `LightGBM` software pipeline across `2,590` raw `500 Hz` `PTB-XL` strips: `1AVB AUROC 0.9231` (`0.05 Hz`) / `0.9336` (`0.50 Hz`), `STTC AUROC 0.8935` (`0.05 Hz`) / `0.8895` (`0.50 Hz`). | [`preprocess_005hz.py`](../src/data/preprocess_005hz.py), [`train_1avb_sttc.py`](../src/models/train_1avb_sttc.py), [`1avb_sttc_report.json`](../models/pipeline_005hz/1avb_sttc_report.json) |

---

## 5. Planned Next Steps & Future Scope

1. **Full 52-Run Colab `beat7 + rhythm` (`Plain + Aug`) Execution:** Currently `4` plain 3-class `beat` INT8 models (`6–9`) reside on local disk (`--weights smoothed --loss focal --oversample-rare` local `Model 6` `pac_focal` ablation initialized); executing the full updated Colab T4 GPU sweep via the `data/.cache/colab/code.zip` bundle (per-machine, regenerated by `tools/colab_bundle.sh` — not committed) and integrating results with [`tools/colab_takeback.sh`](../tools/colab_takeback.sh) will be carried out in the next phase.
2. **Inherent Patient Scarcity in `beat7` (`L`: `4 pts`, `Q` `/`: `1` test patient):** When interpreting `beat7` `L/R/Q` metrics without newly ingested external beat-annotated hospital `LBBB`/`Paced` datasets, particular care must be taken to present them strictly as single-lead screening (partially complemented by weakly-supervised `Attention-MIL` over `11,853` `'U'`/`'N'` fit strips in [`train_mil.py`](../src/models/train_mil.py)); further external beat-annotated datasets may be integrated in future work.
3. **`S` (PAC) Inter-Patient Ablation Verification & `Lead I ↔ Lead II` Adaptation:** CLI support for `--weights smoothed`, `--loss focal` (`sparse_focal_loss`), and `--oversample-rare` (`rare_oversample_rows`) is implemented and unit-tested ([`test_new_pipelines`](../tests/test_common_tasks.py)); collecting full 25-epoch `pac_focal` and `beat7+rhythm` Colab scores as well as explicit `Lead I` domain adaptation will be completed in the next phase.
4. **Robust Z-Score Scaling on Short `10 s` Strips:** Using `median / IQR` normalization instead of `mean / std` to avoid amplitude skew from isolated large `PVC` beats on short clips will be evaluated in the next phase.
5. **Physical Hardware (`ESP32-S3 + AD8232 / MAX30003 @ 0.05 Hz`) & Live Clinical Agreement:** While the offline `0.05 Hz` `1AVB + STTC` software pipeline is verified on `PTB-XL` ([`train_1avb_sttc.py`](../src/models/train_1avb_sttc.py)), physical `ESP32-S3 + AD8232`/`MAX30003` PCB validation (`LO+/LO-`, OLED, Wi-Fi, Buzzer, `mW`) and live human `CardioTouch 3000` clinical agreement trials will be carried out in the next hardware phase.
