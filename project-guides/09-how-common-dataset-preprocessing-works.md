# Common Data Format — Technical Specification and Pipeline Guide

*This process was designed to bring 9 raw ECG databases with different sampling rates, leads, and annotations into a uniform Single-Lead (`360 Hz`, `0.5–40 Hz`, `360`-sample beat window) format for joint model training and execution on an ESP32. This document provides the sequential steps from raw data to constructing `master_common.npz` and `NSTDB` files, data verification, augmentation, and training execution.*

*Note: All project scripts must be executed from the repository root (`CardioEdgeAI/`) with `.venv` activated; scripts that read raw data use the `python -I` flag.*

---

## Purpose and Workflow of the Common Data Format

### Background and Purpose
Because the nine raw ECG databases were collected from different sources and instruments, fundamental differences exist in their structure—such as different sampling rates (`128 Hz`, `250 Hz`, `257 Hz`, `300 Hz`, `360 Hz`, `500 Hz`), different lead counts (`1`-lead, `2`-lead, and `12`-lead), different voltage resolutions, and different annotation levels (per-beat `.atr`, rhythm segments, and record-level `SCP`/`SNOMED-CT` codes). It is not possible to train a single model directly or run it on a microcontroller with such heterogeneous data. The common format was created to bring all databases into a single mathematical and structural standard.

### Key Benefits of the Unified Format
1. **Unified Model Training and Evaluation:** Since signals from all databases are converted to a single **`360 Hz`**, **`0.5–40 Hz` band-pass**, Z-score, and **`360`-sample beat window**, multi-database training and cross-dataset benchmarking are possible within the same pipeline.
2. **Hardware and Firmware Compatibility (`ESP32-S3 + Single-Lead`):** Because both offline conversion and on-device firmware (`CardioEdgeAI.ino`) follow the identical `360 Hz` and `0.5–40 Hz` signal path, trained `INT8` models operate accurately and directly on hardware.
3. **Label Accuracy and Prevention of Data Leakage:** Per-beat (`y`, `beat_sym`), rhythm (`rhythm_grp`), and record-level (`dx`) information are stored in separate columns, and patient-based, duplicate-reconciled `fit / val / test` splits are enforced.
4. **Memory-Efficient Access:** With memory-mapped buffer (`mmap_x=True`) support, `2,868,545` beats can be filtered and read rapidly without loading the entire `~2.7 GB` dataset into RAM.

### Brief Processing and Verification Workflow
1. **Archive Extraction:** Extracting and organizing raw files from each archive into `data/raw/<name>/` using `python src/data/extract_archives.py`.
2. **Unified Conversion:** Via each database's `python -I src/data/convert_<name>.py` script: lead selection (`Lead II` / single lead) → `360 Hz` resampling → `0.5–40 Hz` filtering → R-peak detection → Z-score normalization → `360`-sample (`144 + 216`) window slicing and labeling (`data/.cache/common/<name>/`).
3. **Master, Slim-Task, and NSTDB Assembly:** Combining all parts via `python src/data/build_master.py` and `python -I src/data/duplicates.py` to build `data/processed/master_common.npz` (`8` databases) with patient-based `fit / val / test` splits; creating `data/.cache/colab/master_train.npz` (`beat` / `beat7`) via `python -I src/data/slim_master.py` and `data/.cache/colab/master_rhythm.npz` (`4`-class rhythm: `SR, AFIB, AFL, OTHER`, also supported under `data/processed/`) via `--rhythm`; and building `nstdb_noise.npz` and `nstdb_stress.npz` via `python -I src/data/convert_nstdb.py`.
4. **Validation and Independent Audit:** Verifying the complete accuracy of every window, label, and split using `validate_master.py`, `audit_master.py`, and `audit_all_records.py` (only after which model training and optimization steps are executed).

### Preprocessing Workflow Flowchart

```mermaid
flowchart TD
    A["1. Raw Archives (9 ECG Databases: 128–500 Hz, 1/2/12-Lead)"] --> B["extract_archives.py -> data/raw/<name>/"]
    B --> C["2. Per-DB Conversion (convert_<name>.py)"]
    C --> C1["Lead II / Single-Lead Selection -> Resample to 360 Hz"]
    C1 --> C2["0.5–40 Hz Bandpass Filter -> R-Peak Detection -> Z-Score"]
    C2 --> C3["360-Sample Windows (144 pre + 216 post) + RR Features -> data/.cache/common/"]
    C3 --> D["3. Assembly (build_master.py + duplicates.py)"]
    D --> E["data/processed/master_common.npz (2,868,545 beats, patient-wise splits)"]
    E --> F1["slim_master.py -> master_train.npz (beat / beat7)"]
    E --> F2["slim_master.py --rhythm -> master_rhythm.npz (4-class: SR/AFIB/AFL/OTHER)"]
    B --> F3["convert_nstdb.py -> nstdb_noise.npz & nstdb_stress.npz"]
    F1 --> G["4. Validation & Audit (validate_master.py, audit_master.py, audit_all_records.py)"]
    F2 --> G
    F3 --> G
    G --> H["Ready for Model Training (train_common_nn.py / train_common_classical.py)"]
```

---

## 0. Complete Pipeline Summary

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Step</th>
      <th style="text-align: left;">Phase</th>
      <th style="text-align: left;">Execution Command</th>
      <th style="text-align: left;">Process Description</th>
      <th style="text-align: left;">Why Needed (Purpose)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">1</td>
      <td style="text-align: left;">Raw Data Organization and Extraction</td>
      <td style="text-align: left;"><code>python src/data/extract_archives.py</code></td>
      <td style="text-align: left;">Extract and organize files from archives into <code>data/raw/&lt;name&gt;/</code></td>
      <td style="text-align: left;">Obtain all databases in a clean, proper directory structure for subsequent conversion</td>
    </tr>
    <tr>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;">Database-Specific Conversion</td>
      <td style="text-align: left;"><code>python -I src/data/convert_&lt;name&gt;.py</code></td>
      <td style="text-align: left;">Lead selection, <code>360 Hz</code> resampling, <code>0.5–40 Hz</code> filter, R-peak detection, Z-score, and <code>360</code>-sample window slicing</td>
      <td style="text-align: left;">Convert raw data of varying formats, sampling rates, and leads into a uniform structure (<code>data/.cache/common/&lt;name&gt;/</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">3</td>
      <td style="text-align: left;">Master Dataset Assembly</td>
      <td style="text-align: left;"><code>python src/data/build_master.py</code></td>
      <td style="text-align: left;">Merge all database parts to build <code>master_common.npz</code> with patient-based <code>fit / val / test</code> splits</td>
      <td style="text-align: left;">Run all model training on a single memory-mapped file and prevent Data Leakage</td>
    </tr>
    <tr>
      <td style="text-align: center;">3a</td>
      <td style="text-align: left;">Duplicate and Split Reconciliation</td>
      <td style="text-align: left;"><code>python -I src/data/duplicates.py</code></td>
      <td style="text-align: left;">Identify copies of the same recording via byte checksum and keep them in the same <code>patient_id</code> and split</td>
      <td style="text-align: left;">Prevent copies of the same signal from splitting across train and test sets and distorting model evaluation</td>
    </tr>
    <tr>
      <td style="text-align: center;">4</td>
      <td style="text-align: left;">Internal Schema and Consistency Check</td>
      <td style="text-align: left;"><code>python src/data/validate_master.py</code></td>
      <td style="text-align: left;">Check master file columns, <code>finite</code> values, <code>y</code>/<code>label_src</code>/<code>rhythm</code> consistency, and RR ranges</td>
      <td style="text-align: left;">Detect any internal structural or label inconsistencies in the dataset before starting training</td>
    </tr>
    <tr>
      <td style="text-align: center;">5</td>
      <td style="text-align: left;">Independent Audit Against Raw Records</td>
      <td style="text-align: left;"><code>python -I src/data/audit_master.py</code></td>
      <td style="text-align: left;">Re-read raw files using separate code without converter code to verify windows, labels, leads, and checksums</td>
      <td style="text-align: left;">Ensure exact match with raw data while avoiding potential conversion code bugs or data corruption</td>
    </tr>
    <tr>
      <td style="text-align: center;">5a</td>
      <td style="text-align: left;">Full Window Reconstruction Audit</td>
      <td style="text-align: left;"><code>python -I src/data/audit_all_records.py</code></td>
      <td style="text-align: left;">Reconstruct every window of all records from raw files to verify rate, lead, flat lines, and R-peak centering</td>
      <td style="text-align: left;">Comprehensively verify that no record has edge errors in headers, signals, or R-peak positions</td>
    </tr>
    <tr>
      <td style="text-align: center;">6</td>
      <td style="text-align: left;">Cross-Dataset Sanity Check</td>
      <td style="text-align: left;"><code>python -I src/evaluation/cross_dataset_sanity.py</code></td>
      <td style="text-align: left;">Test <code>N</code>-beat behavior of new databases using the baseline (<code>MIT-BIH v1</code>) model</td>
      <td style="text-align: left;">Verify whether leads, polarity, and scale are consistent across data from different hospitals and devices</td>
    </tr>
    <tr>
      <td style="text-align: center;">7</td>
      <td style="text-align: left;">Codebase Unit Tests</td>
      <td style="text-align: left;"><code>python tests/test_common_format.py</code></td>
      <td style="text-align: left;">Test windowing, labeling, peaks, class weights, and splitting logic without raw data</td>
      <td style="text-align: left;">Keep core mathematical rules intact when modifying pipeline code or configuration</td>
    </tr>
    <tr>
      <td style="text-align: center;">8</td>
      <td style="text-align: left;">NSTDB Noise and Stress Preparation</td>
      <td style="text-align: left;"><code>python -I src/data/convert_nstdb.py</code></td>
      <td style="text-align: left;">Build <code>nstdb_noise.npz</code> (noise bank) and <code>nstdb_stress.npz</code> (SNR stress beats) from <code>nstdb</code></td>
      <td style="text-align: left;">Create a foundation for noise augmentation in training and robustness testing while keeping the main master data unchanged</td>
    </tr>
    <tr>
      <td style="text-align: center;">9</td>
      <td style="text-align: left;">Model Training and Evaluation</td>
      <td style="text-align: left;">Section 6.3</td>
      <td style="text-align: left;">Train and optimize Classical and TinyML models on <code>master_common.npz</code></td>
      <td style="text-align: left;">Achieve high accuracy on unified data and prepare ESP32-S3-compatible <code>INT8</code> models</td>
    </tr>
    <tr>
      <td style="text-align: center;">10</td>
      <td style="text-align: left;">Multi-Stage Detection Pipeline</td>
      <td style="text-align: left;">Section 6.4</td>
      <td style="text-align: left;">Arrhythmia detection across <code>SQI Gate</code>, <code>Rate Engine</code>, <code>Beat Classifier</code>, and <code>Rhythm Strip</code> layers</td>
      <td style="text-align: left;">Obtain reliable outputs using the appropriate method for every clinical condition on a Single-Lead device</td>
    </tr>
  </tbody>
</table>

*Operational Constraint: Model training must not be initiated unless Step 4 and Step 5 pass successfully; if a new database is to be integrated, particular care must be taken to follow all pre-checks in Section 7 beforehand.*

---

## 1. Common Format Specifications and Schema

### 1.1 Beat Window Structure (`360`-Sample)

![Single heartbeat window sample](https://raw.githubusercontent.com/md-rejoyan-islam/CardioEdgeAI/main/project-guides/common_format_window.png)

*Figure ([`common_format_window.png`](common_format_window.png)): Three sample windows from the master dataset. Blue region: 144 samples (`0.4 s`) before the R-peak. Yellow region: 216 samples (`0.6 s`) after the R-peak. In every window, the R-peak is located at index `144`.*

Signals from every database are converted to a single standard: an R-peak-centered **`360`-sample window** (`144` samples before + `216` samples after, totaling `1.0` second at `360 Hz`).

### 1.2 Unified Signal-Processing Pipeline

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Operation</th>
      <th style="text-align: left;">Defined Standard</th>
      <th style="text-align: left;">Technical Rationale</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>Lead Selection</strong></td>
      <td style="text-align: left;">Single lead from each database (priority <strong>Lead II</strong>): <code>MIT-BIH</code> (<code>MLII</code>, 46 records), <code>PTB-XL</code> / <code>Chapman</code> / <code>CPSC 2018</code> / <code>INCART</code> (<code>Lead II</code>), <code>SVDB</code> and <code>AFDB</code> (<code>ECG1</code>), <code>Challenge 2017</code> (single handheld lead — closest to <code>Lead I</code>)</td>
      <td style="text-align: left;">The target Single-Lead hardware (<code>AD8232</code> / <code>MAX30003</code>) reads only one lead, and the <code>P-wave</code> and <code>QRS</code> are comparatively clearer in <code>Lead II</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Sampling Rate</strong></td>
      <td style="text-align: left;">Universal <strong><code>360 Hz</code></strong></td>
      <td style="text-align: left;"><code>MIT-BIH</code>'s native rate is <code>360 Hz</code> (no extra resampling needed); on-device firmware also operates at <code>360 Hz</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Resampling</strong></td>
      <td style="text-align: left;"><code>scipy.signal.resample_poly</code> at integer ratios: <code>128→360</code> (<code>45/16</code>), <code>250→360</code> (<code>36/25</code>), <code>257→360</code> (<code>360/257</code>), <code>300→360</code> (<code>6/5</code>), <code>500→360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">FFT-based resampling introduces ringing artifacts at the edges of short records</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Band-Pass Filter</strong></td>
      <td style="text-align: left;">4th-order Butterworth <strong><code>0.5–40 Hz</code></strong> (<code>scipy.signal.butter(4, ...)</code> SOS format), <code>sosfiltfilt</code> (zero-phase), applied once over the full record</td>
      <td style="text-align: left;">Removes baseline wander and high-frequency muscle noise; being zero-phase, the R-peak is not shifted</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Notch Filter</strong></td>
      <td style="text-align: left;">No separate notch filter in the pipeline</td>
      <td style="text-align: left;">The <code>40 Hz</code> low-pass stage itself attenuates <code>50 Hz</code> by <code>-18.6 dB</code> and <code>60 Hz</code> by <code>-32.8 dB</code> <em>(see Section 10.2 for firmware differences)</em></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Normalization</strong></td>
      <td style="text-align: left;">Record-wise Z-score: <code>z = (x - mean) / (std + 1e-9)</code></td>
      <td style="text-align: left;">Eliminates differences between clinical <code>mV</code> and sensor ADC units as well as inter-subject amplitude variations</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Window Slicing</strong></td>
      <td style="text-align: left;"><code>-144</code> to <code>+216</code> samples from the R-peak</td>
      <td style="text-align: left;">Captures the full <code>P-QRS-T</code> with boundary margins and fits within the memory budget of the <code>ESP32-S3</code></td>
    </tr>
  </tbody>
</table>

The processing order for every record is immutable: **Lead selection → `360 Hz` conversion → Band-pass filter → R-peak detection → Z-score → Window slicing → Labeling.**

### 1.3 Dataset Columns and Metadata Schema

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Column / Key</th>
      <th style="text-align: left;">Data Description</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>X</code></td>
      <td style="text-align: left;"><code>float32</code> window array <code>(N, 360)</code> — filtered and Z-score normalized beat signals</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>r</code></td>
      <td style="text-align: left;">Sample index of the R-peak relative to the <code>360 Hz</code> record</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>y</code></td>
      <td style="text-align: left;">AAMI beat class: <code>N</code>, <code>S</code>, <code>V</code>, <code>F</code>, <code>Q</code>, or <code>U</code> (reliable beat-level label unavailable)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>label_src</code></td>
      <td style="text-align: left;">Source of <code>y</code>: <code>beat</code> (expert annotation), <code>record</code> (confirmed normal record), <code>none</code> (<code>y == &#x27;U&#x27;</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>beat_sym</code></td>
      <td style="text-align: left;">Original <code>.atr</code> beat symbol (<code>N</code>, <code>A</code>, <code>V</code>, <code>L</code>, <code>R</code>, etc.); empty string if absent</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>peak_src</code></td>
      <td style="text-align: left;">Source of R-peak: <code>annot</code> (expert), <code>auto</code> (database automatic marker), <code>detected</code> (signal detector)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>rhythm</code>, <code>rhythm_grp</code></td>
      <td style="text-align: left;">Instantaneous rhythm code and unified 4-class group (<code>SR</code>, <code>AFIB</code>, <code>AFL</code>, <code>OTHER</code>; <code>SVT</code> mapped to <code>OTHER</code>, Rate orthogonal)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>rhythm_src</code></td>
      <td style="text-align: left;"><code>segment</code> (expert rhythm segment) or <code>record</code> (record-level rhythm diagnosis)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>dx</code>, <code>dx_raw</code>, <code>dx_super</code></td>
      <td style="text-align: left;">Record-level diagnostic code, original text, and PTB-XL superclass (<code>NORM</code>, <code>MI</code>, <code>STTC</code>, <code>CD</code>, <code>HYP</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>extra_beats</code>, <code>validated_by_human</code></td>
      <td style="text-align: left;">Extra beat remarks and human-validated flag (<code>PTB-XL</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>dataset</code>, <code>record</code>, <code>patient_id</code></td>
      <td style="text-align: left;">Source identity (e.g., <code>ptbxl:00003</code>, <code>incartdb:P1</code>); all copies of duplicate recordings hold the first copy's <code>patient_id</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>split</code></td>
      <td style="text-align: left;">Patient-based split: <code>fit</code> / <code>val</code> / <code>test</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>meta</code></td>
      <td style="text-align: left;">Database statistics, code dictionaries, <code>record_seconds</code> (<code>CPSC 2018</code>, <code>Challenge 2017</code>), <code>record_quality</code> (<code>Challenge 2017</code>, <code>0–1</code>), and <code>repeated_recordings</code> list</td>
    </tr>
  </tbody>
</table>

### 1.4 Codebase Module Mapping

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">File</th>
      <th style="text-align: left;">Assigned Responsibilities and Configuration</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>src/config.py</code></td>
      <td style="text-align: left;"><code>SAMPLING_RATE_HZ</code> (<code>360</code>), <code>WINDOW_BEFORE_S</code> / <code>WINDOW_AFTER_S</code> (<code>0.4</code> / <code>0.6</code>), <code>FILTER_LOW_HZ</code> / <code>FILTER_HIGH_HZ</code> / <code>FILTER_ORDER</code>, <code>DATASET_DIRS</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/preprocess.py</code></td>
      <td style="text-align: left;"><code>bandpass()</code> function, <code>BEFORE</code> / <code>AFTER</code> (<code>144</code> / <code>216</code>), <code>SYMBOL_TO_GROUP</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/extract_archives.py</code></td>
      <td style="text-align: left;"><code>ARCHIVES</code>, <code>KEEP</code>, <code>NESTED</code> zip extraction rules</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/common.py</code></td>
      <td style="text-align: left;"><code>to_model_rate()</code>, <code>zscore()</code>, <code>cut_beats()</code>, <code>detect_peaks()</code> / <code>run_detectors()</code> / <code>combine_peaks()</code>, <code>normal_beat_positions()</code>, <code>confirmation()</code>, <code>rhythm_markers()</code>, <code>beat_rhythm()</code>, <code>rhythm_group()</code>, <code>make_part()</code>, <code>run_shards()</code>, <code>DATASETS</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/convert_&lt;name&gt;.py</code></td>
      <td style="text-align: left;">Database-specific lead, R-peak, and label converters</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/build_master.py</code></td>
      <td style="text-align: left;"><code>record_splits()</code> (<code>stratified()</code>, <code>per_patient()</code>), master assembly</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/duplicates.py</code></td>
      <td style="text-align: left;"><code>SIGNAL_FILES</code>, signal checksum matching, <code>share_patient_ids()</code>, <code>follow()</code></td>
    </tr>
  </tbody>
</table>

If any of the above configurations or filters are modified, particular care must be taken to rebuild the full master dataset so that no format inconsistency occurs with previously generated data.

### 1.5 Architectural Design Rationale

- **Single Beat Window vs. 10-Second Strip:** Beat-level classifiers (`N / S / V`) operate on specific heartbeat morphology. Assigning a single label to an entire strip destroys the granularity of expert per-beat annotations. Conversely, rhythm classes (`AFib`, `AFL`) are stored in each beat's `rhythm_grp`, and sequence models read context including the preceding 4 beats.
- **Strict Labeling Policy:** For example, the majority of beats in a record diagnosed with `PVC` are actually normal (`N`). Therefore, except for `confirmed-normal` records, no record-level diagnosis is directly imposed onto the per-beat `y` column; uncertain beats are preserved as `U`.

---

## 2. Step 1 — Raw Data Storage and Extraction

### 2.1 Directory Structure and File Verification

Files for each database are stored in the `data/raw/<name>/` directory:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Database</th>
      <th style="text-align: left;">Directory</th>
      <th style="text-align: left;">Expected Files and Counts</th>
      <th style="text-align: left;">Archive File</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: left;"><code>data/raw/mitdb/</code></td>
      <td style="text-align: left;"><code>48</code> records (<code>.dat</code>, <code>.hea</code>, <code>.atr</code>)</td>
      <td style="text-align: left;"><code>MIT-BIH Arrhythmia (mitdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;"><code>data/raw/ptbxl/</code></td>
      <td style="text-align: left;"><code>21,799</code> <code>.hea</code> files in <code>records500/</code>, plus <code>ptbxl_database.csv</code>, <code>scp_statements.csv</code></td>
      <td style="text-align: left;"><code>PTB-XL (ptbxl).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: left;"><code>data/raw/chapman/</code></td>
      <td style="text-align: left;"><code>45,152</code> <code>.hea</code> files in <code>WFDBRecords/</code>, plus <code>ConditionNames_SNOMED-CT.csv</code></td>
      <td style="text-align: left;"><code>Chapman-Shaoxing.zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>afdb</code></td>
      <td style="text-align: left;"><code>data/raw/afdb/</code></td>
      <td style="text-align: left;"><code>23</code> <code>.dat</code> (+ <code>2</code> annotation records without signals)</td>
      <td style="text-align: left;"><code>MIT-BIH AF (afdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: left;"><code>data/raw/svdb/</code></td>
      <td style="text-align: left;"><code>78</code> records (<code>.dat</code>, <code>.hea</code>, <code>.atr</code>; extra <code>.xws</code>, <code>.hea-</code>, <code>.atr-</code> are ignored by the converter)</td>
      <td style="text-align: left;"><code>MIT-BIH Supraventricular (svdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: left;"><code>data/raw/incartdb/</code></td>
      <td style="text-align: left;"><code>75</code> <code>I*.hea</code> + <code>.atr</code>, plus <code>files-patients-diagnoses.txt</code></td>
      <td style="text-align: left;">Direct file download</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>nstdb</code></td>
      <td style="text-align: left;"><code>data/raw/nstdb/</code></td>
      <td style="text-align: left;"><code>15</code> <code>.hea</code> (<code>bw</code>, <code>em</code>, <code>ma</code> + <code>12</code> stress records)</td>
      <td style="text-align: left;"><code>MIT-BIH Noise Stress Test (nstdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;"><code>data/raw/challenge2017/</code></td>
      <td style="text-align: left;"><code>8,528</code> <code>.hea</code> + <code>.mat</code> in <code>training2017/</code>, plus <code>REFERENCE-v3.csv</code></td>
      <td style="text-align: left;"><code>PhysioNet Challenge 2017 (challenge2017).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;"><code>data/raw/cpsc2018/</code></td>
      <td style="text-align: left;"><code>6,877</code> <code>.hea</code> + <code>.mat</code> in <code>Training_WFDB/</code></td>
      <td style="text-align: left;"><code>CPSC 2018 (cpsc2018).zip</code></td>
    </tr>
  </tbody>
</table>

Record count verification commands (examples):

```bash
ls data/raw/svdb/*.hea | wc -l                         # 78
ls data/raw/incartdb/I*.hea | wc -l                    # 75
ls data/raw/cpsc2018/Training_WFDB/*.hea | wc -l       # 6877
```

### 2.2 Archive Extraction

```bash
python src/data/extract_archives.py              # Extract all archives
python src/data/extract_archives.py --only svdb  # Extract specific database
```

`extract_archives.py` flattens nested folders inside the archives to place files into `data/raw/<name>/`, discards unnecessary files according to the `KEEP` policy, and automatically unpacks `NESTED` zips (`training2017.zip` in `challenge2017`). Because it skips overwriting existing files of identical size, the process is resumable.

### 2.3 Configuration for a New Database

1. Add the new folder path to the `DATASET_DIRS` dictionary in `src/config.py`:
   ```python
   "svdb": REPO_ROOT / "data" / "raw" / "svdb",
   ```
2. Add the corresponding `.zip` filename to the `ARCHIVES` mapping in `src/data/extract_archives.py`.

---

## 3. Step 2 — Converter Pipeline (`convert_<name>.py`)

### 3.1 Converter Workflow

For each database, the `src/data/convert_<name>.py` script performs the following 6 steps:

1. Select the specific lead by name from the header (`common.find_lead`);
2. Convert the signal to **`360 Hz`** (`common.to_model_rate`);
3. Apply the **`0.5–40 Hz`** band-pass filter (`bandpass`);
4. Determine **R-peak** positions (Section 3.8);
5. Record-wise Z-score and window slicing (`common.cut_beats`);
6. AAMI/rhythm labeling (Section 3.7) and saving partial files (`common.make_part`).

Results are saved as `data/.cache/common/<name>/<record>.npz`. The process is resumable; if any record fails, its details are logged in `data/.cache/common/<name>/failures.jsonl`. (`data/raw/`, `data/.cache/`, and `data/processed/` are listed in `.gitignore`.)

### 3.2 Database-Specific Settings and Resulting Beat Counts

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Database</th>
      <th style="text-align: left;">Type</th>
      <th style="text-align: left;">Lead</th>
      <th style="text-align: left;">Resampling (Hz)</th>
      <th style="text-align: left;">R-peak Source</th>
      <th style="text-align: left;">Labeling Policy</th>
      <th style="text-align: left;">Converter</th>
      <th style="text-align: center;">Total Beats</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: left;">A — Expert beat</td>
      <td style="text-align: left;"><code>MLII</code></td>
      <td style="text-align: left;"><code>360</code> (unchanged)</td>
      <td style="text-align: left;"><code>.atr</code></td>
      <td style="text-align: left;">AAMI: <code>N, S, V, F, Q</code></td>
      <td style="text-align: left;"><code>convert_mitdb.py</code></td>
      <td style="text-align: center;">109,436</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: left;">A — Expert beat</td>
      <td style="text-align: left;"><code>ECG1</code> (ch 0)</td>
      <td style="text-align: left;"><code>128 → 360</code> (<code>45/16</code>)</td>
      <td style="text-align: left;"><code>.atr</code></td>
      <td style="text-align: left;">AAMI: <code>N, S, V, F, Q</code></td>
      <td style="text-align: left;"><code>convert_svdb.py</code></td>
      <td style="text-align: center;">184,483</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: left;">A — Expert beat</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>257 → 360</code> (<code>360/257</code>)</td>
      <td style="text-align: left;"><code>.atr</code></td>
      <td style="text-align: left;">AAMI: <code>N, S, V, F, Q</code></td>
      <td style="text-align: left;"><code>convert_incartdb.py</code></td>
      <td style="text-align: center;">175,783</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;">B — Record diagnosis</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>500 → 360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">Three-detector vote</td>
      <td style="text-align: left;">confirmed-normal → <code>N</code>; otherwise <code>U</code></td>
      <td style="text-align: left;"><code>convert_ptbxl.py</code></td>
      <td style="text-align: center;">242,785</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: left;">B — Record diagnosis</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>500 → 360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">Three-detector vote</td>
      <td style="text-align: left;">confirmed sinus-rhythm → <code>N</code>; otherwise <code>U</code></td>
      <td style="text-align: left;"><code>convert_chapman.py</code></td>
      <td style="text-align: center;">548,056</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;">B — Record diagnosis</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>500 → 360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">Three-detector vote</td>
      <td style="text-align: left;">confirmed sinus-rhythm → <code>N</code>; otherwise <code>U</code></td>
      <td style="text-align: left;"><code>convert_cpsc2018.py</code></td>
      <td style="text-align: center;">137,706</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;">C — Single-lead record</td>
      <td style="text-align: left;"><code>ECG</code></td>
      <td style="text-align: left;"><code>300 → 360</code> (<code>6/5</code>)</td>
      <td style="text-align: left;">Three-detector vote</td>
      <td style="text-align: left;">Normal → <code>N</code>; otherwise <code>U</code> + <code>quality</code></td>
      <td style="text-align: left;"><code>convert_challenge2017.py</code></td>
      <td style="text-align: center;">340,132</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>afdb</code></td>
      <td style="text-align: left;">D — Rhythm annotation</td>
      <td style="text-align: left;"><code>ECG1</code></td>
      <td style="text-align: left;"><code>250 → 360</code> (<code>36/25</code>)</td>
      <td style="text-align: left;"><code>.qrs</code> auto marker</td>
      <td style="text-align: left;">all <code>U</code>; rhythm tags preserved</td>
      <td style="text-align: left;"><code>convert_afdb.py</code></td>
      <td style="text-align: center;">1,130,164</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>nstdb</code></td>
      <td style="text-align: left;">Noise and stress</td>
      <td style="text-align: left;">—</td>
      <td style="text-align: left;"><code>360</code></td>
      <td style="text-align: left;">—</td>
      <td style="text-align: left;">Unlabeled (outside master)</td>
      <td style="text-align: left;"><code>convert_nstdb.py</code></td>
      <td style="text-align: center;">25,578 (stress)</td>
    </tr>
  </tbody>
</table>

### 3.3 Method A — Expert Beat Annotations (`mitdb`, `svdb`, `incartdb`)

- **Lead:** `mitdb` (`MLII`), `svdb` (`ECG1`), `incartdb` (`II`).
- **R-peak:** Sample position of `.atr` annotation multiplied by the resampling scale factor.
- **Labels:** `SYMBOL_TO_GROUP` mapping (`label_src = 'beat'`, `peak_src = 'annot'`); non-beat symbols (`~`, `+`, `B`, `|`) are excluded.
- **Patient ID:** In `incartdb`, `# patient N` (`"P" + N`) from the header; in `mitdb`, records `201` and `202` belong to the same patient; in `svdb`, the record ID serves as the patient ID.

Core conversion function (`convert_svdb.py`):

```python
def convert_shard(record_id: str) -> int:
    rec = wfdb.rdrecord(str(DATASET_DIRS["svdb"] / record_id))
    lead = common.find_lead(rec.sig_name, "ECG1")
    signal, scale = common.to_model_rate(rec.p_signal[:, lead].astype(np.float64), rec.fs)
    filtered = bandpass(signal)                     # 128 -> 360 Hz (45/16), then 0.5-40 Hz
    ann = wfdb.rdann(str(DATASET_DIRS["svdb"] / record_id), "atr")
    samples, symbols = np.asarray(ann.sample), np.asarray(ann.symbol)
    mark_samples, mark_codes = common.rhythm_markers(ann)     # the '(AFIB' notes

    group = np.array([SYMBOL_TO_GROUP.get(sym, "") for sym in symbols])
    is_beat = group != ""                            # |, ~, + and B are not beats of a class
    r_idx = np.round(samples[is_beat].astype(np.float64) * scale).astype(np.int64)
    X, r_kept, kept = common.cut_beats(common.zscore(filtered), r_idx)
    if not len(X):
        raise ValueError("no complete beat window")

    rhythm = common.beat_rhythm(np.round(mark_samples * scale).astype(np.int64),
                                mark_codes, r_kept)
    common.save_part("svdb", record_id, common.make_part(
        X, r_kept, "svdb", record_id, record_id,
        y=group[is_beat][kept], beat_sym=symbols[is_beat][kept],
        label_src=common.LABEL_BEAT, peak_src=common.PEAK_ANNOT,
        rhythm=rhythm, rhythm_grp=[common.rhythm_group(c) for c in rhythm],
        rhythm_src=common.RHYTHM_SEGMENT if len(mark_codes) else ""))
    return len(X)
```

For `incartdb`, lead `"II"`, patient `"P" + N`, and header diagnoses are stored in the `dx_raw` column. The `78` records of `svdb` yield `184,483` beats (`N 162,246`, `S 12,196`, `V 9,939`, `F 23`, `Q 79`), and the `75` records of `incartdb` yield `175,783` beats (`N 153,596`, `S 1,958`, `V 20,004`, `F 219`, `Q 6`).

- **Boundary Beat Exclusion:** Some beats at the edges of records are discarded due to lacking `144` preceding and `216` following samples (`svdb` `99`, `incartdb` `91`, `mitdb` `58`).
- **SVDB Annotation Offset:** `SVDB` annotations are positioned a median **`17 ms` before** the main deflection (`-42` to `+67 ms`, compared to a median `0 ms` in `INCART` and `MIT-BIH`). Because re-centering R-peaks in `src/evaluation/annotation_centring.py` experiments reduced accuracy in 3 out of 4 models (`-1.5` to `+0.4` points, macro-F1 difference `0.01–0.02`), the original annotation sample positions were preserved unchanged in `master_common.npz`, and beat-offset tolerance is instead trained via `shift` augmentation (`±6` samples / `~±16.7 ms` in `src/models/augment.py`).

### 3.4 Method B — Record Diagnosis (`ptbxl`, `chapman`, `cpsc2018`)

- **Lead and R-peak:** `Lead II` by name; from the signal via three-detector consensus (`common.detect_peaks`).
- **Labeling Policy:** Only beats from normal records meeting the two-tier criteria receive `N`; beats from all other records remain `U`, with their diagnosis/rhythm stored in the `dx` and `rhythm_grp` columns.

Core converter pattern (`convert_cpsc2018.py`):

```python
def dx_codes(header) -> list:                     # header line '#Dx: 59118001, 164889003'
    line = next((c for c in header.comments if c.startswith("Dx:")), "")
    return [code.strip() for code in line[3:].split(",") if code.strip()]


def convert_record(context, path) -> dict:
    header = wfdb.rdheader(str(path))
    signal, _ = wfdb.rdsamp(str(path), channels=[common.find_lead(header.sig_name, "II")])
    signal, _ = common.to_model_rate(signal[:, 0].astype(np.float64), header.fs)
    filtered = bandpass(signal)
    peak_src, peaks, check_peaks = common.detect_peaks(filtered)
    X, r_kept, _ = common.cut_beats(common.zscore(filtered), peaks)

    codes = dx_codes(header)
    confirmed = (codes == ["426783006"]              # the only diagnosis: Normal Sinus Rhythm
                 and common.normal_beat_positions(r_kept, len(filtered), check_peaks))
    acronyms = [context["acronym"].get(code, code) for code in codes]   # SNOMED-CT -> SR, AFIB ...
    rhythms = sorted(a for a in acronyms if a in RHYTHM_ACRONYMS)
    part = common.make_part(
        X, r_kept, "cpsc2018", path.name, path.name,
        y="N" if confirmed else common.UNLABELLED,
        label_src=common.LABEL_RECORD if confirmed else common.LABEL_NONE,
        peak_src=peak_src, dx=",".join(codes),
        rhythm=",".join(rhythms), rhythm_grp=common.rhythm_group(*rhythms),
        rhythm_src=common.RHYTHM_RECORD if rhythms else "")
    part["seconds"] = np.full(len(X), len(filtered) / 360, dtype=np.float32)   # the record's length
    return part
```

- **SNOMED-CT and Duration:** `RHYTHM_ACRONYMS` and code meanings are obtained from `chapman/ConditionNames_SNOMED-CT.csv` (`164889003` AFIB, `164890007` AFL, `426177001` SB, `427084000` ST). Variable record durations for `CPSC 2018` and `Challenge 2017` are stored in `meta['record_seconds']`.
- **Chapman Corrupted Header Handling:** Because the first and second lines are merged in headers `JS01052` and `JS23074`, `wfdb` fails. The `_read_corrupted_header()` function in `convert_chapman.py` reads the `.mat` directly, counts all signal lines, and selects the correct `Lead II` row (`row 1`).

`Confirmed-Normal` criteria for each database:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Database</th>
      <th style="text-align: left;">Confirmed-Normal Criteria</th>
      <th style="text-align: center;">Records Assigned <code>N</code> (Beats)</th>
      <th style="text-align: center;">Excluded by Rhythm Check</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;"><code>NORM</code> 100%, extra codes only <code>SR</code>, free of <code>extra_beats</code> and <code>pacemaker</code>, human-validated, passes rhythm check</td>
      <td style="text-align: center;"><code>5,111</code> (<code>53,775</code>)</td>
      <td style="text-align: center;"><code>35</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: left;">Only code <code>426783006</code>, passes rhythm check</td>
      <td style="text-align: center;"><code>5,834</code> (<code>66,402</code>)</td>
      <td style="text-align: center;"><code>74</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;">Only code <code>426783006</code>, passes rhythm check</td>
      <td style="text-align: center;"><code>913</code> (<code>16,506</code>)</td>
      <td style="text-align: center;"><code>5</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;"><code>REFERENCE-v3.csv</code> class <code>N</code>, passes rhythm check</td>
      <td style="text-align: center;"><code>4,419</code> (<code>164,056</code>)</td>
      <td style="text-align: center;"><code>657</code></td>
    </tr>
  </tbody>
</table>

### 3.5 Method C — Single-Lead and Record-Level (`challenge2017`)

`convert_challenge2017.py` is similar to Method B, with four special characteristics:
- **Lead and Rate:** Handheld single `ECG` lead (closest to `Lead I`), `300 → 360 Hz`.
- **Label Source:** Final revised `REFERENCE-v3.csv` (`N` → conditionally `N`; `A` → `y='U', rhythm='AFIB'`; `O` → `y='U', rhythm='O'`; `~` → `y='U', rhythm='~'`).
- **Quality Metric (`record_quality`):** The agreement ratio between the leader and check detectors computed by `common.confirmation()` is stored in `meta['record_quality']` (median `0.980` across `8,528` records; `12.8%` below `0.9`, `0.8%` below `0.5`). Total `340,132` beats (`N 164,056`, `U 176,076`).

### 3.6 Method D — Rhythm Annotations (`afdb`)

`convert_afdb.py` uses the records' automatic `.qrs` markers for R-peak positions, slices windows from `ECG1`, and assigns `.atr` rhythm tags (`AFIB`, `AFL`, `N`, `J`) to every beat (`y == 'U'`). This database is primarily applicable to rhythm and RR-based tasks.

### 3.7 Label and Rhythm Mapping Rules

**Expert Annotations → AAMI Classes (`SYMBOL_TO_GROUP`):**

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;"><code>.atr</code> Symbol</th>
      <th style="text-align: left;">Clinical Meaning</th>
      <th style="text-align: center;">Class</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>N</code>, <code>L</code>, <code>R</code>, <code>e</code>, <code>j</code></td>
      <td style="text-align: left;">Normal, LBBB, RBBB, atrial escape, nodal escape</td>
      <td style="text-align: center;"><strong><code>N</code></strong></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>A</code>, <code>a</code>, <code>J</code>, <code>S</code></td>
      <td style="text-align: left;">PAC and other supraventricular premature beats</td>
      <td style="text-align: center;"><strong><code>S</code></strong></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>V</code>, <code>E</code></td>
      <td style="text-align: left;">PVC and ventricular escape beat</td>
      <td style="text-align: center;"><strong><code>V</code></strong></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>F</code></td>
      <td style="text-align: left;">Fusion of ventricular and normal beat</td>
      <td style="text-align: center;"><code>F</code> <em>(preserved)</em></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>/</code>, <code>f</code>, <code>Q</code></td>
      <td style="text-align: left;">Paced, paced-normal fusion, unclassifiable</td>
      <td style="text-align: center;"><code>Q</code> <em>(preserved)</em></td>
    </tr>
  </tbody>
</table>

**Normal Rhythm Check (`common.normal_beat_positions`):**
1. Every `RR` interval is between `0.33 s` and `2.0 s`;
2. Mean heart rate `< 120 bpm`;
3. At most `1` beat (or `10%`) is permitted without confirmation within `100 ms` by the `check` detector. *(These `971` unconfirmed beats represent `0.32%` of the `300,739` total, of which ~`83` potential premature beats correspond to a ~`0.03%` rate.)*

**Rhythm Grouping (`common.RHYTHM_GROUPS`):**
`AF`, `AFLT`, `AFL` → `AFL`; `AFIB` → `AFIB`; `N`, `SR`, `B`, `SB`, `SBRAD`, `T`, `ST`, `STACH` → `SR` (sinus rate brady/tachy is orthogonal to rhythm and handled independently by the deterministic Rate Engine); `SVT`, `SVTAC`, `PSVT`, `AT`, `AVNRT`, `AVRT`, `PREX`, `WPWAF`, `O`, `~` → `OTHER`. Priority: `AFIB > AFL > OTHER > SR`. (`A` in `Challenge 2017` maps to `AFIB`, and `AF` in `Chapman` maps to `AFL`.) Non-beat markers (`|`, `~`, `+`, `B`, `n`) are not counted as beats.

### 3.8 R-Peak Detection (Databases Without Annotations)

`common.detect_peaks(filtered)` combines three `neurokit2` detectors (`F1 = 0.9948` on `MIT-BIH`):
- **Leader (`khamis2016`):** Determines initial candidate beat positions.
- **Check (`neurokit`) and Witness (`pantompkins1985`):** A peak is accepted if supported by at least one detector within a `100 ms` radius; otherwise, a peak found only by the `check` detector is accepted as a missing beat if there is a `>= 1.3` cycle gap—the rest are rejected as T-waves.

### 3.9 Execution Commands and Conversion Summary

```bash
python -I src/data/convert_mitdb.py --workers 4
python -I src/data/convert_ptbxl.py
python -I src/data/convert_chapman.py
python -I src/data/convert_afdb.py
python -I src/data/convert_svdb.py --workers 4
python -I src/data/convert_incartdb.py --workers 4
python -I src/data/convert_cpsc2018.py
python -I src/data/convert_challenge2017.py
python -I src/data/convert_nstdb.py        # Noise bank and stress beats (Section 6.2)
```

Available flags: `--limit N`, `--force`, `--workers N`. Successful execution outputs: `<name>: <parts> parts, <beats> beats, 0 failed shard(s), 0 failed record(s)`.

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Database</th>
      <th style="text-align: center;">Part Count</th>
      <th style="text-align: center;">Total Beats</th>
      <th style="text-align: center;">Failed Records</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: center;">48</td>
      <td style="text-align: center;">109,436</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: center;">218</td>
      <td style="text-align: center;">242,785</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: center;">452</td>
      <td style="text-align: center;">548,056</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>afdb</code></td>
      <td style="text-align: center;">23</td>
      <td style="text-align: center;">1,130,164</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: center;">78</td>
      <td style="text-align: center;">184,483</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: center;">75</td>
      <td style="text-align: center;">175,783</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: center;">69</td>
      <td style="text-align: center;">137,706</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: center;">86</td>
      <td style="text-align: center;">340,132</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Total</strong></td>
      <td style="text-align: center;"><strong>1,049</strong></td>
      <td style="text-align: center;"><strong>2,868,545</strong></td>
      <td style="text-align: center;"><strong>0</strong></td>
    </tr>
  </tbody>
</table>

---

## 4. Step 3 — Master Dataset Assembly (`build_master.py`)

### 4.1 Master File Construction and Memory-Map Buffer

```bash
python src/data/build_master.py
```

The script merges all parts from `data/.cache/common/<name>/` to build `data/processed/master_common.npz` and applies integer dictionary encoding (`master["rhythm_grp_values"][master["rhythm_grp"]]`). During construction, a memory-mapped buffer named `data/.cache/common/master_X.npy` is created, which must be preserved for fast reading via **`common.load_master(mmap_x=True)`** without loading the full `2.7 GB` into RAM. Subsequently, `src/data/slim_master.py` produces two slimmed files in `data/.cache/colab/` for training and Colab (`common_data.py` reads `master_rhythm.npz` from `data/processed/` or `data/.cache/colab/`):
- **`data/.cache/colab/master_train.npz` (`770,441` rows):** Labeled beats (`N, S, V, F, Q` + `beat_sym` `L/R`) — for `beat` and `beat7` tasks.
- **`data/.cache/colab/master_rhythm.npz`:** Balanced 20-beat blocks across the 4 rhythm classes (`SR, AFIB, AFL, OTHER` — excluding discordant duplicate pairs in `Chapman`/`CPSC 2018`, with `has_context`) — for the `rhythm` task.

### 4.2 Patient-Based Data Splitting (`Fit / Val / Test`)

To prevent data leakage, `record_splits()` enforces patient-based splitting:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Database</th>
      <th style="text-align: left;">Splitting Rule</th>
      <th style="text-align: center;">Fit / Val / Test Patient Count</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: left;"><code>DS1 → fit</code> (early stopping records <code>215, 220, 223, 230 → val</code>); <code>DS2 → test</code></td>
      <td style="text-align: center;"><code>18 / 4 / 26</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;">Provided <code>strat_fold</code>: <code>1–7 fit</code>, <code>8 val</code>, <code>9–10 test</code></td>
      <td style="text-align: center;"><code>13,142 / 1,881 / 3,846</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code>, <code>afdb</code></td>
      <td style="text-align: left;">Rhythm-stratified <code>70 / 10 / 20%</code> (<code>stratified()</code>)</td>
      <td style="text-align: center;"><code>31,592 / 4,478 / 8,995</code> · <code>16 / 2 / 5</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: left;">Record-wise stratified by class set <code>70 / 10 / 20%</code></td>
      <td style="text-align: center;"><code>56 / 7 / 15</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: left;"><code>per_patient()</code> by header <code>patient N</code> (<code>70 / 10 / 20%</code>)</td>
      <td style="text-align: center;"><code>23 / 3 / 6</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;">Stratified by rhythm/diagnosis <code>70 / 10 / 20%</code></td>
      <td style="text-align: center;"><code>4,635 / 658 / 1,329</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;">Stratified by <code>REFERENCE-v3</code> class (<code>N/A/O/~</code>) <code>70 / 10 / 20%</code></td>
      <td style="text-align: center;"><code>5,967 / 854 / 1,705</code></td>
    </tr>
  </tbody>
</table>

- **Duplicate Recording Reconciliation (`duplicates.py`):** Across `Chapman` (`87`), `CPSC 2018` (`250`), and `Challenge 2017` (`2`), a total of `683` records (`14,634` beats, of which `7,365` are exact duplicates) exist under multiple names. `duplicates.py` matches byte hashes to bind all copies to the same `patient_id` and the same split (`meta['datasets'][name]['repeated_recordings']`). Crucially, `slim_master.py --rhythm` excludes all `43` discordant `Chapman` (and `1` `CPSC 2018`) conflicting `AFIB`/`AFL` duplicate groups across `fit`/`val`/`test` and logs them in `meta['excluded_discordant_records']`.
- **INCART RBBB Split Characteristics:** Due to `per_patient()` splitting, among `INCART`'s `3,173` `R` (`RBBB`) beats, records `I16` and `I17` fall in the `val` split and `8` beats of `I71` fall in the `fit` split (`0` in the `test` split). Consequently, `I16` and `I17` can serve as unseen-hospital `RBBB` validation samples.

### 4.3 Requirements for Adding a New Database

1. Add the name to the `DATASETS` tuple in `src/data/common.py`;
2. Add the corresponding split branch to `record_splits()` in `build_master.py`;
3. Register the lead and R-peak source in `common.LEADS` and `meta['r_peaks']`, respectively.

---

## 5. Step 4 — Data Verification and Audit Suite

### 5.1 Internal Consistency Check (`validate_master.py`)

```bash
python src/data/validate_master.py
```

Executes 20 internal checks (`~7 minutes`, peak memory `~6.5 GB`): column presence, `finite` values, `label_src`/`y`/`rhythm` consistency, patient-split disjointness, record counts, R-peak ordering, `RR` range (`99.85%` of beats in `0.24–2.0 s`), `MIT-BIH N/S/V` count (`100,596`), `16,277` confirmed-normal records, and duplicate grouping. Successful output: **`ALL CHECKS PASSED`**.

### 5.2 Raw-File-Based Independent Audit (`audit_master.py`)

```bash
python -I src/data/audit_master.py                     # 8 sample records per database
python -I src/data/audit_master.py --per-dataset 20
python -I src/data/audit_master.py --quality 500
```

Re-reads raw files independently of the converter code to verify signal processing, labels, leads, residual mains noise, `SHA256SUMS.txt`, and duplicate hashes (`~4 minutes`, peak memory `~3.4 GB`). Final output: **`ALL CHECKS PASSED — 25 passed, 0 failed`** (maximum difference `8.6 × 10⁻⁷` across `1,918` windows from `64` records). *(Due to memory constraints, text columns `dx`/`dx_raw` are verified as indices without decoding.)*

### 5.3 Cross-Dataset Sanity Check (`cross_dataset_sanity.py`)

```bash
python -I src/evaluation/cross_dataset_sanity.py
```

Lead/polarity/resampling consistency check on `N` beats from the new databases using a Logistic Regression model trained solely on `MIT-BIH` (`v1`):

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Source</th>
      <th style="text-align: center;"><code>N</code> Beat Count</th>
      <th style="text-align: center;">Predicted as <code>N</code> (%)</th>
      <th style="text-align: center;"><code>S</code> (%)</th>
      <th style="text-align: center;"><code>V</code> (%)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>MIT-BIH DS2</code> (baseline test)</td>
      <td style="text-align: center;">44,742</td>
      <td style="text-align: center;">80.1 %</td>
      <td style="text-align: center;">14.0 %</td>
      <td style="text-align: center;">5.9 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>PTB-XL</code></td>
      <td style="text-align: center;">12,337</td>
      <td style="text-align: center;">97.7 %</td>
      <td style="text-align: center;">1.0 %</td>
      <td style="text-align: center;">1.3 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Chapman</code></td>
      <td style="text-align: center;">13,335</td>
      <td style="text-align: center;">95.6 %</td>
      <td style="text-align: center;">2.2 %</td>
      <td style="text-align: center;">2.2 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>CPSC 2018</code></td>
      <td style="text-align: center;">3,181</td>
      <td style="text-align: center;">95.4 %</td>
      <td style="text-align: center;">1.4 %</td>
      <td style="text-align: center;">3.1 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Challenge 2017</code></td>
      <td style="text-align: center;">33,006</td>
      <td style="text-align: center;">81.9 %</td>
      <td style="text-align: center;">6.5 %</td>
      <td style="text-align: center;">11.7 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>SVDB</code></td>
      <td style="text-align: center;">30,922</td>
      <td style="text-align: center;">81.0 %</td>
      <td style="text-align: center;">4.8 %</td>
      <td style="text-align: center;">14.2 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>INCART</code></td>
      <td style="text-align: center;">26,487</td>
      <td style="text-align: center;">76.7 %</td>
      <td style="text-align: center;">18.7 %</td>
      <td style="text-align: center;">4.6 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>INCART RBBB</code> (<code>R</code>, <code>val+test</code>)</td>
      <td style="text-align: center;">3,165</td>
      <td style="text-align: center;">21.0 %</td>
      <td style="text-align: center;">0.1 %</td>
      <td style="text-align: center;">78.9 %</td>
    </tr>
  </tbody>
</table>

### 5.4 Unit Tests (`tests/test_common_format.py`)

```bash
python tests/test_common_format.py
```

Verifies window slicing, labeling, peaks, splitting, class weights, augmentation, and duplicate logic across `15` unit tests without requiring raw data.

### 5.5 Full Window Reconstruction Audit (`audit_all_records.py`)

```bash
python -I src/data/audit_all_records.py
python -I src/data/audit_all_records.py --only chapman --limit 500
```

Reconstructs every single window (`2,868,545`) of all `82,580` records in the master file from raw files using independent code, compares sample-by-sample, and verifies rate, lead, flat lines, R-peak centering (`±100 ms` peak within `±22 ms`), and heart rate (`25–180 bpm`). Observed result (`~5 minutes`, `<2 GB` RAM): **`ALL WINDOWS REBUILT`** (maximum difference `1.9 × 10⁻⁶`, report saved to `data/.cache/common/audit_all_records.json`).

---

## 6. Dataset Usage and Model Training Framework

### 6.1 Set Splits and Data Loading

Evaluation sets according to `masks(beats, extra=True)` in `src/models/common_data.py`:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Set</th>
      <th style="text-align: left;">Source</th>
      <th style="text-align: center;">Beat Count (<code>N / S / V</code>)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>fit</code></td>
      <td style="text-align: left;"><code>MIT-BIH DS1</code> + <code>PTB-XL</code>/<code>Chapman</code> confirmed-normal + <code>SVDB</code>/<code>INCART</code> expert beats</td>
      <td style="text-align: center;"><code>511,284</code> (<code>474,512 / 10,577 / 26,195</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>val</code> *(Process 1 + <code>--deploy</code>)*</td>
      <td style="text-align: left;"><code>MIT-BIH</code> (`215, 220, 223, 230`) + <code>SVDB val</code> (7 records)</td>
      <td style="text-align: center;"><code>28,411</code> (`10,250` legacy MIT-BIH alone)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test A</code></td>
      <td style="text-align: left;"><code>MIT-BIH DS2</code> (first 4 beats excluded)</td>
      <td style="text-align: center;"><code>49,922</code> (<code>44,653 / 1,835 / 3,434</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test B</code></td>
      <td style="text-align: left;"><code>test A</code> + <code>PTB-XL</code> and <code>Chapman</code> confirmed-normal</td>
      <td style="text-align: center;"><code>66,198</code> (<code>60,929 / 1,835 / 3,434</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test C</code></td>
      <td style="text-align: left;"><code>SVDB</code> + <code>INCART</code> expert test beats</td>
      <td style="text-align: center;"><code>66,378</code> (<code>57,305 / 3,477 / 5,596</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test D</code></td>
      <td style="text-align: left;"><code>CPSC 2018</code> + <code>Challenge 2017</code> confirmed-normal</td>
      <td style="text-align: center;"><code>31,923</code> (all <code>N</code>)</td>
    </tr>
  </tbody>
</table>

*(`beat7` split & patient-count note: `src/models/common_data.py` applies patient-wise overrides `BEAT7_FIT_RECORDS = ("mitdb:102", "mitdb:104")`, `BEAT7_VAL_RECORDS = ("mitdb:107", "mitdb:207")`, and `BEAT7_TEST_RECORDS = ("mitdb:217",)` solely for the 7-class `beat7` task so paced `Q` and `LBBB` beats exist across `fit`, `val`, and `test` without changing the 3-class `DS1/DS2` benchmark split. Because per-beat `L`, `R`, and especially `Q` come from a small number of unique patients — e.g., `Q` has `2` patients in `val` (`mitdb:107, 207`) and `1` in `test` (`mitdb:217`) — `common_data.patient_counts()` prints and logs unique patient counts alongside beat counts in every training JSON, and `beat7` `L/R/Q` results should be presented in the thesis as single-lead screening alongside patient counts and record-level `LBBB`/`RBBB` cohorts from `PTB-XL`, `Chapman`, and `CPSC 2018`.)*

Memory-friendly loading and intra-record `RR` interval computation:

```python
from src.data import common
import numpy as np

master = common.load_master(mmap_x=True)                 # Does not load full 2.7 GB into RAM
beats = common.select(master, classes=("N", "S", "V"))   # Selected N/S/V windows (~1.44 KB/beat)

# Compute RR intervals within a single record before filtering:
r, record = beats["r"], beats["record"]
same = record[1:] == record[:-1]
gap = np.diff(r) / 360.0
rr_prev = np.r_[np.nan, np.where(same, gap, np.nan)]
rr_next = np.r_[np.where(same, gap, np.nan), np.nan]
```

*(Model features are defined in `rr_feature_matrix` [4 features] in `src/models/cnn.py` and `rr_features` [5 features] in `src/features/classical.py`.)*

### 6.2 NSTDB Noise Augmentation and Stress Benchmark

`python -I src/data/convert_nstdb.py` creates two separate files (leaving the main master unchanged):
- **`data/processed/nstdb_noise.npz`:** `bw` (baseline wander), `em` (electrode motion), `ma` (muscle/EMG) — 6 `360 Hz`, `0.5–40 Hz` band-passed channels.
- **`data/processed/nstdb_stress.npz`:** `MIT-BIH` `118`/`119` (`25,578` beats: `N 22,242`, `V 2,760`, `S 576`; `11,130` noise-corrupted) with clean reference `X_clean`, measured `snr_db` (median `-1.4 dB`), and `nominal_snr`.

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Record</th>
      <th style="text-align: center;"><code>e_6</code></th>
      <th style="text-align: center;"><code>e00</code></th>
      <th style="text-align: center;"><code>e06</code></th>
      <th style="text-align: center;"><code>e12</code></th>
      <th style="text-align: center;"><code>e18</code></th>
      <th style="text-align: center;"><code>e24</code></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;">Nominal SNR (dB)</td>
      <td style="text-align: center;">−6</td>
      <td style="text-align: center;">0</td>
      <td style="text-align: center;">6</td>
      <td style="text-align: center;">12</td>
      <td style="text-align: center;">18</td>
      <td style="text-align: center;">24</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>118</code> Measured SNR (dB)</td>
      <td style="text-align: center;">−18.9</td>
      <td style="text-align: center;">−12.9</td>
      <td style="text-align: center;">−6.9</td>
      <td style="text-align: center;">−1.0</td>
      <td style="text-align: center;">4.7</td>
      <td style="text-align: center;">9.7</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>119</code> Measured SNR (dB)</td>
      <td style="text-align: center;">−15.5</td>
      <td style="text-align: center;">−9.5</td>
      <td style="text-align: center;">−3.5</td>
      <td style="text-align: center;">2.4</td>
      <td style="text-align: center;">8.0</td>
      <td style="text-align: center;">12.7</td>
    </tr>
  </tbody>
</table>

`src/models/augment.py` applies random `NSTDB` noise at `12–24 dB` SNR (`noise`), `128 Hz` rate downsampling (`rate`), polarity inversion (`polarity`), and edge-padded temporal shift (`shift`, `±6` samples / `~±16.7 ms` for `SVDB` offset & R-peak jitter) only to a designated fraction of the `fit` set (`--augment-share 0.5`); the `val` and `test` sets remain untouched. Robustness verification command: `python -I src/evaluation/noise_robustness.py [--tag aug]`.

### 6.3 Model Training, Augmentation, and Google Colab Pipeline

- **Multi-Task, Early Stopping, and Class Weights (`common_data.class_weights()`):** `train_common_nn.py` and `train_common_classical.py` (`--task beat|beat7|rhythm`) support all three tasks: `beat` (`3`-class: `--weights smoothed` default computes `(N / (K * n_c))^0.65` clipped to `[0.25, 15.0]` from the ACTIVE 8-database fit counts; `--weights v1` keeps the legacy `V1_COUNTS`-scaled weights `N 0.046`, `S 0.585`, `V 0.24` for reproducing old runs), `beat7` (`7`-class `N, L, R, S, V, F, Q`: smoothed `^0.65` inverse-frequency weights + `patient_counts()` logging), and `rhythm` (`4`-class `SR, AFIB, AFL, OTHER`, orthogonal to Brady/Tachy rate). `train_common_nn.py` defaults to `--stop-on macro_f1` AND uses the expanded `MIT-BIH + SVDB val` (`28,411` beats) across all tasks (including Process 1 `beat`), preventing majority-`N` early stopping. For `SVDB` `S`-F1 cross-database reporting run `test_c_by_database.py`; for `--task rhythm` cross-database generalization run `python -I src/evaluation/rhythm_lodo.py --lodo`.
- **Input Order and Batch Generation:** `common_bench.convert` arranges calibration samples according to the input order in the TFLite graph (`rr` first, `window` second), and the `batches()` generator is used to keep sequence models (`9, 10`) within memory limits.

```bash
tools/train_common_all.sh --only 6,7,8,9,10,10kd
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r
tools/train_common_all.sh --only 6,7,8,9,10,10kd --augment all,shift --tag aug
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r --augment all,shift --tag aug
python -I src/evaluation/common_report.py
python -I src/evaluation/noise_robustness.py --tag aug
python -I src/evaluation/test_c_by_database.py --tag aug
```

**Google Colab (`notebooks/Train_Common_Colab.ipynb`, default `TASK = "beat7+rhythm"` — `--stop-on macro_f1` and `--augment all,shift`, syncing all 13 models `1-by-1` to Drive `live/`):**
```bash
tools/colab_bundle.sh                                # code.zip + master_train.npz + master_rhythm.npz + NSTDB (~1.4 GB)
tools/colab_takeback.sh cardio_results_plain.zip     # Reconcile downloaded results, optimize, and measure laptop latency
```

**Model and Multi-Task Unit Tests:**
```bash
python tests/test_common_models.py                   # int8 port, RBF samples, and sequence batches (8 tests)
python tests/test_common_tasks.py                    # beat7, rhythm, classical multi-task, and live_analyze tests
```

### 6.4 Four-Tier Multi-Arrhythmia Pipeline

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Tier</th>
      <th style="text-align: left;">Target Category / Output</th>
      <th style="text-align: left;">Method Used</th>
      <th style="text-align: left;">Input and Offline Verification Source</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>1. Signal Quality Gate (<code>SQI</code>)</strong></td>
      <td style="text-align: left;">Lead-off, flat line, ADC saturation, noise rejection</td>
      <td style="text-align: left;">Deterministic rules (model-free, <code>0 KB</code>) — active clipping/flatline SQI in <code>CardioEdgeAI.ino</code> (<code>SIGNAL_POOR</code>) &amp; <code>live_analyze.py</code></td>
      <td style="text-align: left;"><code>1–2 s</code> / rolling window; verified on <code>Challenge 2017 ~</code> (<code>9,577</code> beats) &amp; <code>nstdb_stress.npz</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>2. Rate Engine and Pattern Rules</strong></td>
      <td style="text-align: left;">Bradycardia (<code>&lt; 60 bpm</code> adult), Tachycardia (<code>&gt; 100 bpm</code> adult; pediatric notice if <code>Age &lt; 12</code>), HRV, and <strong><code>VT (&gt;=3 V)</code>, <code>Bigeminy / Couplet</code>, <code>Sinus Pause (RR &gt; 2.0 s)</code>, <code>SVT Run</code>, <code>Wide QRS (&gt;= 120 ms)</code></strong></td>
      <td style="text-align: left;"><code>RR</code> intervals, beat sequence, QRS width, and HRV mathematical rules (<code>0 KB</code>)</td>
      <td style="text-align: left;">Consecutive beats and <code>RR</code> intervals (<code>live_analyze.py</code> and firmware thresholds)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>3. Beat Classifier (<code>beat</code> / <code>beat7</code>)</strong></td>
      <td style="text-align: left;"><code>N, S, V</code> (<code>beat</code>) and <code>N, L, R, S, V, F, Q</code> (<code>beat7</code>)</td>
      <td style="text-align: left;">Quantized <code>INT8</code> and <code>Classical</code> models</td>
      <td style="text-align: left;"><code>360 Hz</code>, <code>360</code>-sample beat window + <code>4</code> <code>RR</code> features (<code>master_train.npz</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>4. Rhythm Classifier (<code>rhythm</code>)</strong></td>
      <td style="text-align: left;"><code>SR</code>, <code>AFIB</code>, <code>AFL</code>, <code>OTHER</code> (<code>SVT/WPW</code>; Brady/Tachy handled by Rate Engine)</td>
      <td style="text-align: left;"><code>9, 10</code> sequence-prioritized models on <code>master_rhythm.npz</code> (<code>336,036</code> rows) and recording-averaged predictions + <code>rhythm_lodo.py</code></td>
      <td style="text-align: left;"><code>360</code>-sample windows of <code>360 Hz</code> balanced 20-beat blocks + <code>4</code> <code>RR</code> / 5-beat context</td>
    </tr>
  </tbody>
</table>

---

## 7. Protocol for Adding a New Database

### 7.1 Codebase Modification Checklist

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">Order</th>
      <th style="text-align: left;">File</th>
      <th style="text-align: left;">Required Addition</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">0</td>
      <td style="text-align: left;"><code>src/evaluation/mixing_checks.py</code></td>
      <td style="text-align: left;">Pre-integration lead and annotation position checks (Section 7.2)</td>
    </tr>
    <tr>
      <td style="text-align: center;">1</td>
      <td style="text-align: left;"><code>src/config.py</code></td>
      <td style="text-align: left;">Raw data directory in <code>DATASET_DIRS</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;"><code>src/data/extract_archives.py</code></td>
      <td style="text-align: left;"><code>.zip</code> mapping in <code>ARCHIVES</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">3</td>
      <td style="text-align: left;"><code>src/data/convert_&lt;name&gt;.py</code></td>
      <td style="text-align: left;">Database converter script</td>
    </tr>
    <tr>
      <td style="text-align: center;">4</td>
      <td style="text-align: left;"><code>src/data/common.py</code></td>
      <td style="text-align: left;"><code>DATASETS</code>, <code>LEADS</code>, <code>RHYTHM_GROUPS</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">5</td>
      <td style="text-align: left;"><code>src/data/build_master.py</code></td>
      <td style="text-align: left;"><code>record_splits()</code> and <code>meta[&#x27;r_peaks&#x27;]</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">6</td>
      <td style="text-align: left;"><code>src/data/validate_master.py</code></td>
      <td style="text-align: left;">Expected record count and R-peak source</td>
    </tr>
    <tr>
      <td style="text-align: center;">7</td>
      <td style="text-align: left;"><code>src/data/audit_master.py</code></td>
      <td style="text-align: left;"><code>RAW_FOLDERS</code>, <code>LEAD_NAME</code>, <code>EXPERT_BEATS</code>, label audit</td>
    </tr>
    <tr>
      <td style="text-align: center;">7a</td>
      <td style="text-align: left;"><code>src/data/duplicates.py</code></td>
      <td style="text-align: left;">Signal file pattern in <code>SIGNAL_FILES</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">8</td>
      <td style="text-align: left;"><code>src/evaluation/cross_dataset_sanity.py</code></td>
      <td style="text-align: left;">Add name to the <code>SOURCES</code> list</td>
    </tr>
    <tr>
      <td style="text-align: center;">9</td>
      <td style="text-align: left;"><code>src/models/common_data.py</code></td>
      <td style="text-align: left;">Split mapping in <code>masks()</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">10</td>
      <td style="text-align: left;"><code>tests/test_common_format.py</code></td>
      <td style="text-align: left;">Unit tests for new rules</td>
    </tr>
  </tbody>
</table>

### 7.2 Six Pre-Integration Checks (`mixing_checks.py`)

Script command: `python -I src/evaluation/mixing_checks.py` (output: `docs/mixing_checks.json`).

1. **Patient Overlap (`svdb` vs. `mitdb`):** In mean normal beat morphology correlation, the median maximum match is `0.58` (max `0.86`) with a 1st-to-2nd gap of `0.04` — thus `SVDB` is safe for record-based splitting.
2. **Lead Polarity and Alignment:** `SVDB ECG1` (`74.7%` positive), `SVDB ECG2` (`34.3%`), `INCART II` (`82.7%`), `MIT-BIH MLII` (`97.0%`); therefore `ECG1` is selected for `SVDB`, and inverted polarity (`SVDB 20`, `INCART 13`) is handled via augmentation.
3. **Annotation vs. QRS Peak:** `MIT-BIH` (`0 ms`), `INCART` (`0 ms`), `SVDB` (`+17 ms` median).
4. **R-Peak Detector on New Signals:** `Challenge 2017 N` (`100%` median confirmation), `A` (`98.6%`), `CPSC 2018 Normal` (`100%`), `AF` (`97.4%`).
5. **Preventing Sampling Rate Shortcuts:** Since `72%` of `S` beats originate from `SVDB` (`128 Hz`), verified via `--augment rate` and `test_c_by_database.py --tag aug`.
6. **Duplicate Recording Detection:** Checksum verification via `duplicates.py --only <name>` and `--verify`.

---

## 8. Troubleshooting

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Symptom / Error Message</th>
      <th style="text-align: left;">Possible Cause</th>
      <th style="text-align: left;">Remediation</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>no converted parts for: &lt;name&gt;</code></td>
      <td style="text-align: left;">The converter for the corresponding database was not run</td>
      <td style="text-align: left;">Run <code>convert_&lt;dataset&gt;.py</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>non-finite window in &lt;part&gt;</code></td>
      <td style="text-align: left;"><code>NaN</code>/<code>Inf</code> values in the record</td>
      <td style="text-align: left;">Inspect raw file and reprocess with <code>--force</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>unknown dataset &#x27;&lt;name&gt;&#x27;</code></td>
      <td style="text-align: left;">Missing branch in <code>record_splits()</code></td>
      <td style="text-align: left;">Add splitting rule in <code>build_master.py</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>lead &#x27;II&#x27; missing from [...]</code></td>
      <td style="text-align: left;">Different lead name in the header</td>
      <td style="text-align: left;">Inspect <code>.hea</code> file and specify the correct lead name in the converter</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>no complete beat window</code></td>
      <td style="text-align: left;">Record is too short or corrupted</td>
      <td style="text-align: left;">Review <code>failures.jsonl</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>FAIL</code> in validate or audit</td>
      <td style="text-align: left;">Inconsistency in processed data</td>
      <td style="text-align: left;">Model training must remain halted until the error is resolved</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Killed</code> (OOM)</td>
      <td style="text-align: left;">Insufficient RAM while running <code>validate_master.py</code> (<code>~6.5 GB</code>)</td>
      <td style="text-align: left;">Heavy background processes should be closed and code-encoded access preserved</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Chapman</code> header <code>list index out of range</code></td>
      <td style="text-align: left;">Corrupted header (<code>JS01052</code>, <code>JS23074</code>)</td>
      <td style="text-align: left;">Read directly from <code>.mat</code> via <code>_read_corrupted_header()</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>duplicates.py</code>: <code>N group(s) in more than one split</code></td>
      <td style="text-align: left;">Master built under older rules</td>
      <td style="text-align: left;">Re-run <code>python src/data/build_master.py</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>V</code> class recall near zero / <code>macro-F1 ~0.4</code></td>
      <td style="text-align: left;"><code>class_weights()</code> discrepancy (comma error in <code>V1_COUNTS</code>)</td>
      <td style="text-align: left;">Run <code>test_common_format.py</code> to verify weights (<code>0.046 / 0.585 / 0.24</code>)</td>
    </tr>
  </tbody>
</table>

---

## 9. Arrhythmia Categories and Column Mapping

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">Category</th>
      <th style="text-align: left;">Location (Column)</th>
      <th style="text-align: left;">Count Available in <code>master_common.npz</code></th>
      <th style="text-align: left;">Modeling Strategy</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">1</td>
      <td style="text-align: left;">Normal (<code>N</code>)</td>
      <td style="text-align: left;"><code>y == &#x27;N&#x27;</code></td>
      <td style="text-align: left;"><code>707,162</code> (<code>406,423</code> beat-level + <code>300,739</code> confirmed-normal)</td>
      <td style="text-align: left;">Beat classifier (<code>N/S/V</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">2</td>
      <td style="text-align: left;">PAC (<code>S</code>)</td>
      <td style="text-align: left;"><code>y == &#x27;S&#x27;</code></td>
      <td style="text-align: left;"><code>16,934</code> (<code>mitdb 2,780</code>, <code>svdb 12,196</code>, <code>incartdb 1,958</code>)</td>
      <td style="text-align: left;">Beat classifier (<code>N/S/V</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">3</td>
      <td style="text-align: left;">PVC (<code>V</code>)</td>
      <td style="text-align: left;"><code>y == &#x27;V&#x27;</code></td>
      <td style="text-align: left;"><code>37,178</code> (<code>mitdb 7,235</code>, <code>svdb 9,939</code>, <code>incartdb 20,004</code>)</td>
      <td style="text-align: left;">Beat classifier (<code>N/S/V</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">4</td>
      <td style="text-align: left;">AFib</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;AFIB&#x27;</code></td>
      <td style="text-align: left;"><code>637,682</code> (7 databases including <code>afdb 510,030</code>)</td>
      <td style="text-align: left;">Rhythm sequence / RR model</td>
    </tr>
    <tr>
      <td style="text-align: center;">5</td>
      <td style="text-align: left;">AFL</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;AFL&#x27;</code></td>
      <td style="text-align: left;"><code>131,709</code> (primarily <code>chapman</code> and <code>afdb</code>)</td>
      <td style="text-align: left;">Rhythm sequence / strip model</td>
    </tr>
    <tr>
      <td style="text-align: center;">6</td>
      <td style="text-align: left;">Sinus Bradycardia</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;BRADY&#x27;</code></td>
      <td style="text-align: left;"><code>145,640</code></td>
      <td style="text-align: left;">Firmware threshold (<code>&lt; 60 bpm</code>) and validation</td>
    </tr>
    <tr>
      <td style="text-align: center;">7</td>
      <td style="text-align: left;">Sinus Tachycardia</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;TACHY&#x27;</code></td>
      <td style="text-align: left;"><code>161,149</code></td>
      <td style="text-align: left;">Firmware threshold (<code>&gt; 100 bpm</code>) and validation</td>
    </tr>
    <tr>
      <td style="text-align: center;">8</td>
      <td style="text-align: left;">LBBB / RBBB</td>
      <td style="text-align: left;"><code>beat_sym</code> (<code>L</code>/<code>R</code>) and <code>dx</code></td>
      <td style="text-align: left;">Beat-level <code>18,499</code> (<code>mitdb</code>+<code>incart</code>); Record-level <code>LBBB 1,012</code>, <code>RBBB 3,047</code> records</td>
      <td style="text-align: left;">Unchanged in 3-class <code>beat</code> task via <code>SYMBOL_TO_GROUP</code> (<code>N</code>); in <strong>7-class <code>beat7</code> task</strong>, <code>L</code> and <code>R</code> are trained directly as separate classes</td>
    </tr>
  </tbody>
</table>

Sample code to read `LBBB`/`RBBB` separately from `beat_sym` and `dx`:

```python
import numpy as np

with np.load("data/processed/master_common.npz", allow_pickle=False) as d:
    dataset = d["dataset"]
    symbol = d["beat_sym_values"][d["beat_sym"]]
    lbbb = (dataset == "mitdb") & (symbol == "L")           # 8,071 beats
    rbbb = (dataset == "mitdb") & (symbol == "R")           # 7,255 beats
    rbbb_incart = (dataset == "incartdb") & (symbol == "R") # 3,173 beats

    dx = d["dx_values"][d["dx"]]
    record_lbbb = (dataset == "ptbxl") & np.isin(dx, ["CLBBB", "CLBBB,SR"]) # 2,543 beats
    record_rbbb = (dataset == "ptbxl") & np.isin(dx, ["CRBBB", "CRBBB,SR"]) # 668 beats
```

---

## 10. Dataset and Firmware Alignment (Live Deployment Alignment)

### 10.1 Z-Score Buffer Alignment
Training uses full-record mean/std, whereas `CardioEdgeAI.ino` firmware uses a **`10`-second rolling buffer** (`kZscoreBufferSec = 10`, `g_hist`, with an initial `5`-second `kWarmupSamples` stabilization period before the first beat verdict), which directly aligns with `10`-second clinical records (`PTB-XL`, `Chapman`).

### 10.2 Band-Pass vs. 50 Hz Mains Noise
The dataset's 4th-order zero-phase filter attenuates `50 Hz` by `-18.6 dB`, whereas the firmware's initial causal biquad attenuated it by `-5.7 dB`. Therefore, a `50 Hz` notch filter (`g_notch`) is included in `CardioEdgeAI.ino`, and its effect can be verified in offline noise simulation.

### 10.3 Impact of Inverted Electrode Polarity (`Test A`, INT8)

When electrodes (`RA` vs. `LA`) are swapped, the R-peak detector remains functional because it takes the absolute value of the slope, but model accuracy drops significantly:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Model (<code>INT8</code>)</th>
      <th style="text-align: center;">Normal Accuracy</th>
      <th style="text-align: center;">Inverted Polarity Accuracy</th>
      <th style="text-align: center;">Normal Macro-F1</th>
      <th style="text-align: center;">Inverted Polarity Macro-F1</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>5</code> — 1D CNN (morphology)</td>
      <td style="text-align: center;">0.908</td>
      <td style="text-align: center;">0.697</td>
      <td style="text-align: center;">0.554</td>
      <td style="text-align: center;">0.561</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>6</code> — Two-branch CNN + RR</td>
      <td style="text-align: center;">0.927</td>
      <td style="text-align: center;">0.795</td>
      <td style="text-align: center;">0.729</td>
      <td style="text-align: center;">0.485</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>7</code> — Depthwise-separable CNN</td>
      <td style="text-align: center;">0.915</td>
      <td style="text-align: center;">0.883</td>
      <td style="text-align: center;">0.538</td>
      <td style="text-align: center;">0.392</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>8</code> — Tiny ResNet</td>
      <td style="text-align: center;">0.944</td>
      <td style="text-align: center;">0.823</td>
      <td style="text-align: center;">0.711</td>
      <td style="text-align: center;">0.490</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>9</code> — CNN + GRU</td>
      <td style="text-align: center;">0.922</td>
      <td style="text-align: center;">0.291</td>
      <td style="text-align: center;">0.706</td>
      <td style="text-align: center;">0.298</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>10</code> — Transformer</td>
      <td style="text-align: center;">0.924</td>
      <td style="text-align: center;">0.684</td>
      <td style="text-align: center;">0.723</td>
      <td style="text-align: center;">0.480</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>10kd</code> — Distilled Student</td>
      <td style="text-align: center;">0.945</td>
      <td style="text-align: center;">0.824</td>
      <td style="text-align: center;">0.704</td>
      <td style="text-align: center;">0.575</td>
    </tr>
  </tbody>
</table>

**Mitigation Strategy:**
1. **`--augment all,shift` (incl. `polarity`) Training:** Polarity-invariant models should be trained by inverting the sign of half of the beats in the `fit` set; accordingly, this transform is active in the augmentation preset.
2. **Electrode Placement & Planned Firmware Polarity Guard:** When live ECG acquisition is performed, particular care must be taken to place `RA / LA / RL` electrodes in the proper orientation; as a planned firmware enhancement to be completed in the next phase, the window will be auto-inverted prior to inference whenever the maximum QRS deflection is negative (`CardioEdgeAI.ino` currently feeds `(window[i] - mean) / sd` directly).
