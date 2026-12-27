# ECG Raw Databases & Metadata Reference

Canonical inventory of the nine open-access ECG databases stored in `data/raw/`, covering acquisition specifications, annotation formats, clinical metadata schemas, provenance, and downstream role in `data/processed/`.

---

## Summary Matrix

> **Why 9 Datasets Instead of Just 1?**
> Training on a single dataset (e.g., `MIT-BIH` alone, only **47 patients**) causes models to overfit to one hospital's sensors, population, and annotation style—leading to poor accuracy on real-world wearable ECGs. Combining **9 diverse databases** gives:
> 1. **Better Generalization:** Learns across different hospitals, patients (`64,000+`), lead setups, and sampling rates (`128–500 Hz`).
> 2. **More Rare Arrhythmias:** Supplements scarce `PAC (S)`, `PVC (V)`, `AFib`, `AFL`, `LBBB/RBBB` examples (`SVDB`, `INCART`, `AFDB`, `Chapman`, `PTB-XL`, `CPSC 2018`).
> 3. **True Multi-Task Coverage:** Beat morphology (`MIT-BIH`, `SVDB`, `INCART`), long-term rhythm (`AFDB`, `Challenge 2017`), and real-world noise stress-testing (`NSTDB`).
> 4. **Honest External Validation:** Enables patient-wise and cross-database testing (`Test A–D`) instead of over-optimistic single-dataset scores.

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">Database</th>
      <th style="text-align: left;">Directory</th>
      <th style="text-align: left;">Patients</th>
      <th style="text-align: left;">Recordings</th>
      <th style="text-align: center;">Sampling Rate (Hz)</th>
      <th style="text-align: center;">Leads</th>
      <th style="text-align: left;">Raw Format &amp; Annotations</th>
      <th style="text-align: left;">Primary Label Granularity</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">1</td>
      <td style="text-align: left;"><strong>MIT-BIH Arrhythmia Database</strong></td>
      <td style="text-align: left;"><code>mitdb/</code></td>
      <td style="text-align: left;">47</td>
      <td style="text-align: left;">48</td>
      <td style="text-align: center;">360</td>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;"><code>.dat</code>, <code>.hea</code>, <code>.atr</code></td>
      <td style="text-align: left;"><strong>Beat-level</strong>: N, S (PAC), V (PVC), F, Q + L/R (LBBB/RBBB) — primary DS1/DS2 benchmark</td>
    </tr>
    <tr>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;"><strong>PTB-XL</strong></td>
      <td style="text-align: left;"><code>ptbxl/</code></td>
      <td style="text-align: left;">18,869</td>
      <td style="text-align: left;">21,799</td>
      <td style="text-align: center;">500 &amp; 100</td>
      <td style="text-align: center;">12</td>
      <td style="text-align: left;"><code>.dat</code>, <code>.hea</code>, CSV metadata</td>
      <td style="text-align: left;"><strong>Record-level</strong>: NORM, PAC, PVC, AFIB, AFLT, SBRAD, STACH, CLBBB, CRBBB, …</td>
    </tr>
    <tr>
      <td style="text-align: center;">3</td>
      <td style="text-align: left;"><strong>MIT-BIH Atrial Fibrillation</strong></td>
      <td style="text-align: left;"><code>afdb/</code></td>
      <td style="text-align: left;">25</td>
      <td style="text-align: left;">25 local subset (23 with signals; official PhysioNet AFDB has 234)</td>
      <td style="text-align: center;">250</td>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;"><code>.dat</code>, <code>.hea</code>, <code>.qrs</code>, <code>.atr</code></td>
      <td style="text-align: left;"><strong>Rhythm per beat</strong>: AFIB (510,030 beats), AFL (11,711) — long-term AF episodes</td>
    </tr>
    <tr>
      <td style="text-align: center;">4</td>
      <td style="text-align: left;"><strong>Chapman-Shaoxing 12-Lead</strong></td>
      <td style="text-align: left;"><code>chapman/</code></td>
      <td style="text-align: left;">45,152</td>
      <td style="text-align: left;">45,152</td>
      <td style="text-align: center;">500</td>
      <td style="text-align: center;">12</td>
      <td style="text-align: left;"><code>.mat</code>, <code>.hea</code>, SNOMED-CT CSV</td>
      <td style="text-align: left;"><strong>Record-level (SNOMED-CT)</strong>: SR, AFIB, AFL, SB, ST, APB, VPB, LBBB, RBBB, …</td>
    </tr>
    <tr>
      <td style="text-align: center;">5</td>
      <td style="text-align: left;"><strong>MIT-BIH Supraventricular</strong></td>
      <td style="text-align: left;"><code>svdb/</code></td>
      <td style="text-align: left;">Not published</td>
      <td style="text-align: left;">78</td>
      <td style="text-align: center;">128</td>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;"><code>.dat</code>, <code>.hea</code>, <code>.atr</code></td>
      <td style="text-align: left;"><strong>Beat-level</strong>: N, S (PAC), V — supraventricular beat supplement</td>
    </tr>
    <tr>
      <td style="text-align: center;">6</td>
      <td style="text-align: left;"><strong>St Petersburg INCART 12-Lead</strong></td>
      <td style="text-align: left;"><code>incartdb/</code></td>
      <td style="text-align: left;">32</td>
      <td style="text-align: left;">75</td>
      <td style="text-align: center;">257</td>
      <td style="text-align: center;">12</td>
      <td style="text-align: left;"><code>.dat</code>, <code>.hea</code>, <code>.atr</code>, diagnosis TXT</td>
      <td style="text-align: left;"><strong>Beat-level + Patient-level</strong>: cardiologist beat annotations &amp; patient diagnoses</td>
    </tr>
    <tr>
      <td style="text-align: center;">7</td>
      <td style="text-align: left;"><strong>PhysioNet/CinC Challenge 2017</strong></td>
      <td style="text-align: left;"><code>challenge2017/</code></td>
      <td style="text-align: left;">Not published</td>
      <td style="text-align: left;">8,528</td>
      <td style="text-align: center;">300</td>
      <td style="text-align: center;">1</td>
      <td style="text-align: left;"><code>.mat</code>, <code>.hea</code>, <code>REFERENCE-v3.csv</code></td>
      <td style="text-align: left;"><strong>Record-level</strong>: Normal (5,076), AF (758), Other (2,415), Noisy (279)</td>
    </tr>
    <tr>
      <td style="text-align: center;">8</td>
      <td style="text-align: left;"><strong>MIT-BIH Noise Stress Test</strong></td>
      <td style="text-align: left;"><code>nstdb/</code></td>
      <td style="text-align: left;">Derived from <code>mitdb</code> (118, 119)*</td>
      <td style="text-align: left;">15</td>
      <td style="text-align: center;">360</td>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;"><code>.dat</code>, <code>.hea</code>, <code>.atr</code></td>
      <td style="text-align: left;"><strong>Noise &amp; stress material</strong>: 3 ambulatory noise tapes + 12 SNR-mixed stress records</td>
    </tr>
    <tr>
      <td style="text-align: center;">9</td>
      <td style="text-align: left;"><strong>China Physiological Signal Challenge 2018</strong></td>
      <td style="text-align: left;"><code>cpsc2018/</code></td>
      <td style="text-align: left;">Not published</td>
      <td style="text-align: left;">6,877</td>
      <td style="text-align: center;">500</td>
      <td style="text-align: center;">12</td>
      <td style="text-align: left;"><code>.mat</code>, <code>.hea</code> (<code>Training_WFDB/</code>)</td>
      <td style="text-align: left;"><strong>Record-level (SNOMED-CT)</strong>: Normal, AF, I-AVB, LBBB, RBBB, PAC, PVC, STD, STE</td>
    </tr>
  </tbody>
</table>

*\* The 12 stress recordings in `nstdb/` combine real `mitdb` records (`118`, `119`) with real ambulatory electrode/muscle/baseline noise at `0–24 dB` SNR (`-6 dB` also included).*

---

## Project Pipeline Mapping (`data/raw/` → `data/processed/`)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Processed Artifact</th>
      <th style="text-align: left;">Source Raw Databases</th>
      <th style="text-align: left;">Purpose in Pipeline</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>data/processed/master_common.npz</code></td>
      <td style="text-align: left;"><code>mitdb</code>, <code>ptbxl</code>, <code>afdb</code>, <code>chapman</code>, <code>svdb</code>, <code>incartdb</code>, <code>challenge2017</code>, <code>cpsc2018</code></td>
      <td style="text-align: left;">Harmonized single-lead beat windows (<code>360 Hz</code>, <code>2,868,545</code> beats), RR context, and multi-task labels</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/.cache/colab/master_train.npz</code></td>
      <td style="text-align: left;">Labelled beat subset of <code>master_common.npz</code> (<code>src/data/slim_master.py</code>)</td>
      <td style="text-align: left;"><code>770,441</code> labelled beat rows (<code>N, S, V, F, Q</code> + <code>beat_sym</code> <code>L/R</code>) feeding <code>beat</code> (3-class) and <code>beat7</code> (7-class) training</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/.cache/colab/master_rhythm.npz</code> *(also supported under <code>data/processed/</code>)*</td>
      <td style="text-align: left;">Balanced 4-class rhythm blocks from <code>master_common.npz</code> (<code>src/data/slim_master.py --rhythm</code>)</td>
      <td style="text-align: left;"><code>455,764</code> balanced 20-beat block rows across 4 rhythm classes (<code>240,017</code> fit, <code>32,007</code> val, plus test splits; <code>SR, AFIB, AFL, OTHER</code>; <code>SVT</code> mapped to <code>OTHER</code>, Rate orthogonal, and <code>43</code> discordant <code>Chapman</code> duplicate pairs excluded)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/processed/nstdb_noise.npz</code></td>
      <td style="text-align: left;"><code>nstdb</code> (<code>bw</code>, <code>ma</code>, <code>em</code>)</td>
      <td style="text-align: left;">Real ambulatory noise recordings (<code>baseline wander</code>, <code>muscle artifact</code>, <code>electrode motion</code>) for training augmentation</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/processed/nstdb_stress.npz</code></td>
      <td style="text-align: left;"><code>nstdb</code> (<code>118e*</code>, <code>119e*</code>)</td>
      <td style="text-align: left;">SNR stress-testing benchmarks (<code>-6 dB</code> to <code>24 dB</code>)</td>
    </tr>
  </tbody>
</table>

---

## Detailed Database Specifications & Metadata

### 1. MIT-BIH Arrhythmia Database → `mitdb/`

- **Official Source**: <https://physionet.org/content/mitdb/1.0.0/>
- **Patients**: 47 subjects across 48 half-hour recordings (records `201` and `202` originate from two halves of a single patient's tape).
- **Signal Specifications**: 2 leads (`MLII` paired with `V5`, `V1`, `V2`, or `V4`), `360 Hz`, 11-bit resolution (`200 adu/mV`).
- **Labels & Clinical Scope**: Cardiologist beat-by-beat annotations in `.atr` (`N`, `S`/PAC, `V`/PVC, `F`, `Q`, `L`/LBBB, `R`/RBBB, etc.). Serves as the primary DS1/DS2 beat classification benchmark, supplemented by `svdb/` and `incartdb/`.
- **Metadata**:
  - Embedded in WFDB `.hea` header comments: patient age, sex, and anonymized record identifiers (e.g., `# 69 M 1085 1629 x1`), plus active cardiac medications (e.g., `# Aldomet, Inderal`).
- **Collection Site & Period**: Beth Israel Hospital (now Beth Israel Deaconess Medical Center), Boston, USA, 1975–1979.
- **Citation**: Moody, G. B., & Mark, R. G. (2001). *The impact of the MIT-BIH Arrhythmia Database*. IEEE Engineering in Medicine and Biology Magazine.
- **Acquisition / Archive**:
  - Downloaded via `src/data/download_mitbih.py`; local archive retained as `MIT-BIH Arrhythmia (mitdb).zip`.

---

### 2. PTB-XL → `ptbxl/`

- **Official Source**: <https://physionet.org/content/ptb-xl/1.0.3/>
- **Patients**: 18,869 patients across 21,799 10-second recordings.
- **Signal Specifications**: Standard 12 leads (`I, II, III, aVR, aVL, aVF, V1–V6`), provided at both `500 Hz` (`records500/`) and `100 Hz` (`records100/`).
- **Labels & Clinical Scope**: Record-level multi-label SCP-ECG statements (`NORM`, `PAC`, `PVC`, `AFIB`, `AFLT`, `SBRAD`, `STACH`, `CLBBB`, `CRBBB`, etc.), with official patient-grouped 10-fold splits (`strat_fold`).
- **Metadata**:
  - **`ptbxl_database.csv`**: 28 per-record metadata columns covering demographics (`ecg_id`, `patient_id`, `age`, `sex`, `height`, `weight`), acquisition context (`site`, `device`, `recording_date`, `nurse`), diagnostic labels (`report`, `scp_codes`, `heart_axis`, `infarction_stadium1`, `infarction_stadium2`), human validation flags (`validated_by`, `second_opinion`, `initial_autogenerated_report`, `validated_by_human`), signal quality artifacts (`baseline_drift`, `static_noise`, `burst_noise`, `electrodes_problems`, `extra_beats`, `pacemaker`), and split paths (`strat_fold`, `filename_lr`, `filename_hr`).
  - **`scp_statements.csv`**: Ontology mapping every SCP code to `description`, `diagnostic`/`form`/`rhythm` category flags, `diagnostic_class`, `diagnostic_subclass`, `Statement Category`, `SCP-ECG Statement Description`, and cross-standards (`AHA code`, `aECG REFID`, `CDISC Code`, `DICOM Code`).
  - **`RECORDS` & `SHA256SUMS.txt`**: Complete record index and checksum manifest (verified intact). Also includes `LICENSE.txt` and `ptbxl_v102_changelog.txt` / `ptbxl_v103_changelog.txt`.
- **Collection Site & Period**: Clinical sites across Germany using Schiller AG devices, October 1989 – June 1996 (curated at Physikalisch-Technische Bundesanstalt, PTB).
- **Citation**: Wagner, P., et al. (2020). *PTB-XL, a large publicly available electrocardiography dataset*. Scientific Data, 7, 154.
- **Acquisition / Archive**:
  - Retrieved from the mirror [`roisincrtai/ptb-xl-1.0.3`](https://huggingface.co/datasets/roisincrtai/ptb-xl-1.0.3) (87,204 dataset files verified against `SHA256SUMS.txt`); local archive retained as `PTB-XL (ptbxl).zip`.

---

### 3. MIT-BIH Atrial Fibrillation Database → `afdb/`

- **Official Source**: <https://physionet.org/content/afdb/1.0.0/>
- **Patients**: 25 subjects with atrial fibrillation (primarily paroxysmal). Signal files (`.dat`) are distributed for 23 records (`00735` and `03665` are annotation-only without signal `.dat` files).
- **Signal Specifications**: 2 ambulatory ECG leads (`ECG1`, `ECG2`), `250 Hz`, 12-bit resolution, ~10 hours per recording (~234 hours total).
- **Labels & Clinical Scope**: Rhythm episode annotations in `.atr` (`AFIB`, `AFL`, `J`, `N`) and automated QRS detector marks in `.qrs`. Serves as the primary long-term paroxysmal AF rhythm source in `master_common.npz`.
- **Metadata**:
  - Minimal `.hea` header metadata (`record_name`, channel count `2`, sampling frequency `250`, sample count, start time, and channel labels `ECG1`/`ECG2`); patient demographics are not published in the headers.
- **Collection Site & Period**: Beth Israel Hospital, Boston, USA, using ambulatory ECG recorders.
- **Citation**: Moody, G. B., & Mark, R. G. (1983). *A new method for detecting atrial fibrillation using R-R intervals*. Computers in Cardiology, 227–230.
- **Acquisition / Archive**:
  - Synced via PhysioNet S3 (`aws s3 sync --no-sign-request s3://physionet-open/afdb/1.0.0/ data/raw/afdb`); local archive retained as `MIT-BIH AF (afdb).zip`.

---

### 4. Chapman-Shaoxing 12-Lead ECG Database → `chapman/`

- **Official Source**: <https://physionet.org/content/ecg-arrhythmia/1.0.0/> (*A Large Scale 12-lead ECG Database for Arrhythmia Research*)
- **Patients**: 45,152 patients (one 10-second ECG per patient).
- **Signal Specifications**: Standard 12 leads (`I, II, III, aVR, aVL, aVF, V1–V6`), `500 Hz`, 16-bit WFDB `.mat` + `.hea` under `WFDBRecords/`.
- **Labels & Clinical Scope**: Record-level SNOMED-CT rhythm and diagnostic codes (`SR`, `AFIB`, `AFL`, `SB`, `ST`, `APB`, `VPB`, `LBBB`, `RBBB`, etc.)—provides the largest cohort for atrial flutter and sinus bradycardia.
- **Metadata**:
  - **`ConditionNames_SNOMED-CT.csv`**: Lookup table mapping `Acronym Name` and `Full Name` to integer `Snomed_CT` concept identifiers (e.g., `1AVB`, `270492004`).
  - **WFDB `.hea` comments**: Per-record clinical headers (`#Age`, `#Sex`, `#Dx` comma-separated SNOMED-CT codes, `#Rx`, `#Hx`, `#Sx`).
  - **`RECORDS`, `SHA256SUMS.txt`, `LICENSE.txt`**: File manifest, integrity checksums, and license metadata.
- **Collection Site & Period**: Shaoxing People's Hospital and Ningbo First Hospital, Zhejiang, China, under Chapman University (USA).
- **Citation**: Zheng, J., et al. (2020). *A 12-lead electrocardiogram database for arrhythmia research covering more than 10,000 patients*. Scientific Data, 7, 48.
- **Acquisition / Archive**:
  - Synced via PhysioNet S3 (`aws s3 sync --no-sign-request s3://physionet-open/ecg-arrhythmia/1.0.0/ data/raw/chapman`); local archive retained as `Chapman-Shaoxing.zip`.

---

### 5. MIT-BIH Supraventricular Arrhythmia Database → `svdb/`

- **Official Source**: <https://physionet.org/content/svdb/1.0.0/>
- **Patients**: Patient count not published (78 half-hour recordings, records `800–894`).
- **Signal Specifications**: 2 leads (`ECG1`, `ECG2`), `128 Hz`, 10-bit resolution (`200 adu/mV`).
- **Labels & Clinical Scope**: Cardiologist beat-by-beat annotations in `.atr` (`N`, `S`/PAC, `V`/PVC). Specifically curated to enrich the supraventricular (`S`) beat class alongside `mitdb/` and `incartdb/` in `master_common.npz`.
- **Metadata**:
  - Technical `.hea` header specification only (sampling rate `128 Hz`, sample count `230400`, ADC gain `200`, bit depth `10`, leads `ECG1`/`ECG2`). No patient age, sex, or diagnostic comments are embedded in the headers.
  - **Overlap Consideration**: Originates from the same Boston recording program as `mitdb/` with unpublished patient IDs; when combining splits across these databases, particular care must be taken to maintain record and subject overlap checks.
- **Collection Site & Period**: MIT-BIH recording program, Beth Israel Hospital, Boston, USA.
- **Citation**: Greenwald, S. D. (1990) / PhysioNet MIT-BIH Supraventricular Arrhythmia Database (<https://physionet.org/content/svdb/1.0.0/>).
- **Acquisition / Archive**:
  - Retrieved from PhysioNet S3 (`s3://physionet-open/svdb/1.0.0/`); local archive retained as `MIT-BIH Supraventricular (svdb).zip`.

---

### 6. St Petersburg INCART 12-Lead Arrhythmia Database → `incartdb/`

- **Official Source**: <https://physionet.org/content/incartdb/1.0.0/>
- **Patients**: 32 patients across 75 half-hour recordings (`I01–I75`, 2–3 excerpts per Holter tape).
- **Signal Specifications**: Standard 12 leads (`I, II, III, AVR, AVL, AVF, V1–V6`), `257 Hz`, 16-bit WFDB `.dat` + `.hea`.
- **Labels & Clinical Scope**: Cardiologist beat-by-beat annotations in `.atr` paired with patient-level clinical diagnoses—provides multi-patient beat-level supplementation beyond `mitdb/`.
- **Metadata**:
  - **`files-patients-diagnoses.txt`**: Explicit patient-to-record grouping mapping `patient 1` through `patient 32` to their corresponding record IDs (`I01 I02`, etc.) and clinical diagnoses (e.g., *Coronary artery disease, arterial hypertension, Acute MI, Transient ischemic attack*).
  - **WFDB `.hea` comments**: Per-record clinical summary (`#<age>`, `<sex>`, `<diagnoses>`, `# patient N`, plus beat/noise notes such as `# PVCs, noise`).
- **Collection Site & Period**: St. Petersburg Institute of Cardiological Technics (INCART), Russia.
- **Citation**: Tihonenko, V., Khaustov, A., Ivanov, S., Rivin, A., & Yakushev, E. — St Petersburg INCART 12-lead Arrhythmia Database, PhysioNet.
- **Acquisition / Archive**:
  - Retrieved from PhysioNet S3 (`s3://physionet-open/incartdb/1.0.0/`, 231 files).

---

### 7. PhysioNet/CinC Challenge 2017 → `challenge2017/`

- **Official Source**: <https://physionet.org/content/challenge-2017/1.0.0/>
- **Patients**: Patient count not published (8,528 single-lead recordings, `9–61 s` duration, `A00001–A08528`).
- **Signal Specifications**: 1 lead (`ECG`), `300 Hz`, 16-bit `.mat` + `.hea`, recorded with AliveCor **KardiaMobile** consumer devices (`1000/mV` gain).
- **Labels & Clinical Scope**: Standard wearable single-lead AF benchmark with four record-level classes (`N` Normal, `A` AF, `O` Other rhythm, `~` Noisy).
- **Metadata**:
  - **`REFERENCE-v0.csv` to `REFERENCE-v3.csv`**: Comma-separated `record_id,class` label tables across four official relabeling revisions. The pipeline uses the final **`REFERENCE-v3.csv`** (`Normal: 5,076`, `AF: 758`, `Other: 2,415`, `Noisy: 279`), superseding `v2` (`5,050 / 738 / 2,456 / 284` shipped in `REFERENCE.csv`) and `v0` (`5,154 / 771 / 2,557 / 46`).
  - **WFDB `.hea`**: Technical channel info plus recording timestamp/date headers (`12/16-bit`, `300 Hz`, single channel `ECG`); no patient demographics.
- **Collection Site & Period**: Crowdsourced/donated AliveCor KardiaMobile recordings, PhysioNet/Computing in Cardiology Challenge 2017.
- **Citation**: Clifford, G. D., et al. (2017). *AF Classification from a Short Single Lead ECG Recording: the PhysioNet/Computing in Cardiology Challenge 2017*. Computing in Cardiology, 44.
- **Acquisition / Archive**:
  - Training recordings extracted to `challenge2017/training2017/`; full project archive retained as `PhysioNet Challenge 2017 (challenge2017).zip`.

---

### 8. MIT-BIH Noise Stress Test Database → `nstdb/`

- **Official Source**: <https://physionet.org/content/nstdb/1.0.0/>
- **Patients**: No new subjects (the 12 stress recordings are synthesized from `mitdb/` records `118` and `119`).
- **Signal Specifications**: 2 leads (`360 Hz`, half-hour tapes):
  - **3 pure ambulatory noise tapes**: `bw` (baseline wander), `ma` (muscle / EMG artifact), `em` (electrode motion artifact) with channels `noise1`, `noise2`.
  - **12 SNR stress records**: `118e_6..118e24` and `119e_6..119e24` (`-6, 0, 6, 12, 18, 24 dB` SNR, channels `MLII`, `V1`).
- **Labels & Clinical Scope**: Uses `mitdb` `118`/`119` beat annotations (`.atr`) strictly for noise-robustness augmentation (`nstdb_noise.npz`) and SNR stress evaluation (`nstdb_stress.npz`), not as independent patient training subjects.
- **Metadata**:
  - **WFDB `.hea` comments**: Noise mixing provenance per stress record (e.g., `# Created by 'nst' from records 118 and em (SNR = 0 dB)`). Also retains `SHA256SUMS.txt` in the archive.
- **Collection Site & Period**: Beth Israel Hospital / MIT-BIH Noise Stress Test study.
- **Citation**: Moody, G. B., Muldrow, W. K., & Mark, R. G. (1984). *A noise stress test for arrhythmia detectors*. Computers in Cardiology, 381–384.
- **Acquisition / Archive**:
  - Retrieved from PhysioNet; local archive retained as `MIT-BIH Noise Stress Test (nstdb).zip`.

---

### 9. China Physiological Signal Challenge 2018 (CPSC 2018) → `cpsc2018/`

- **Official Source (Canonical Repack)**: <https://physionet.org/content/challenge-2020/1.0.2/> (`training/cpsc_2018`)
- **Patients**: Patient count not published; 6,877 recordings (`A0001–A6877` under `Training_WFDB/`, `3,699` male / `3,178` female per Alday et al., 2021).
- **Signal Specifications**: Standard 12 leads (`I, II, III, aVR, aVL, aVF, V1–V6`), `500 Hz`, `6–144 s` duration, 16-bit WFDB `.mat` + `.hea`.
- **Labels & Clinical Scope**: Multi-label SNOMED-CT diagnosis codes (`RBBB: 1,857`, `AF: 1,221`, `Normal: 918`, `STD: 869`, `I-AVB: 722`, `PVC: 700`, `PAC: 616`, `LBBB: 236`, `STE: 220`).
- **Metadata**:
  - **WFDB `.hea` comments**: Each header under `Training_WFDB/` includes recording date/time plus `#Age`, `#Sex`, `#Dx` (SNOMED-CT integer diagnosis codes), `#Rx`, `#Hx`, and `#Sx` fields.
- **Collection Site & Period**: Multi-center hospital recordings in China.
- **Citation**: Liu, F., et al. (2018). *An Open Access Database for Evaluating the Algorithms of Electrocardiogram Rhythm and Morphology Abnormality Detection*. Journal of Medical Imaging and Health Informatics, 8(7), 1368–1373.
- **Acquisition / Archive**:
  - Retrieved from the PhysioNet-published Kaggle mirror ([`physionet/china-physiological-signal-challenge-in-2018`](https://www.kaggle.com/datasets/physionet/china-physiological-signal-challenge-in-2018)) and extracted to `cpsc2018/Training_WFDB/`; local archive retained as `CPSC 2018 (cpsc2018).zip`.
