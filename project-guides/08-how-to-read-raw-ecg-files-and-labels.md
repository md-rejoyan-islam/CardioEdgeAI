# Raw ECG Dataset File Extensions & Label Reading Guide

*Formal guide to the structure, reading methods, and arrhythmia code/label interpretation for `.hea`, `.dat`, `.mat`, `.atr`, `.qrs`, `.csv`, and `.txt` files across PhysioNet and other open-access ECG datasets.*

---

## 1. File Extension Reference (Contents by File Type)

Most raw datasets follow the **WFDB (WaveForm Database)** standard. Each recording typically includes multiple companion files:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">File Extension</th>
    <th style="text-align: left;">File Type</th>
    <th style="text-align: left;">Reading Tool</th>
    <th style="text-align: left;">Contents</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong><code>.hea</code></strong> (Header)</td>
      <td style="text-align: left;">Plain text</td>
      <td style="text-align: left;">Text editor / VS Code / <code>cat</code></td>
      <td style="text-align: left;">Sampling rate (<code>Hz</code>), lead count and names (<code>MLII</code>, <code>I..V6</code>), gain (<code>adu/mV</code>), recording length, and often clinical metadata (<code>#Age</code>, <code>#Sex</code>, <code>#Dx</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.dat</code></strong> (Signal Data)</td>
      <td style="text-align: left;">Binary</td>
      <td style="text-align: left;">Python (<code>wfdb.rdrecord</code>)</td>
      <td style="text-align: left;">Encoded binary data of the raw ECG voltage waveforms (<code>10</code>, <code>11</code>, <code>12</code>, or <code>16</code>-bit)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.mat</code></strong> (Signal Matrix)</td>
      <td style="text-align: left;">Binary (WFDB / MATLAB v4)</td>
      <td style="text-align: left;">Python (<code>wfdb.rdrecord</code>)</td>
      <td style="text-align: left;">Raw ECG signal matrix (used in <code>chapman</code>, <code>cpsc2018</code>, and <code>challenge2017</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.atr</code></strong> (Annotation)</td>
      <td style="text-align: left;">Binary</td>
      <td style="text-align: left;">Python (<code>wfdb.rdann</code>)</td>
      <td style="text-align: left;">Cardiologist per-beat (<code>N</code>, <code>A</code>, <code>V</code>, <code>L</code>, <code>R</code>) or rhythm-change (<code>(AFIB</code>, <code>(AFL</code>) annotations and their exact sample indices</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.qrs</code></strong> (QRS Detector)</td>
      <td style="text-align: left;">Binary</td>
      <td style="text-align: left;">Python (<code>wfdb.rdann</code>)</td>
      <td style="text-align: left;">Automatically detected R-peak / QRS positions (e.g., in <code>afdb</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.csv</code> / <code>.txt</code></strong></td>
      <td style="text-align: left;">Tabular text</td>
      <td style="text-align: left;">Text editor / <code>pandas</code></td>
      <td style="text-align: left;">Record-level diagnostic labels and code mappings (<code>ptbxl_database.csv</code>, <code>scp_statements.csv</code>, <code>ConditionNames_SNOMED-CT.csv</code>, <code>REFERENCE-v3.csv</code>, <code>files-patients-diagnoses.txt</code>)</td>
    </tr>
  </tbody>
</table>

---

## 2. Rules for Reading Plain-Text Files (`.hea`, `.csv`, `.txt`)

### 2.1 Structure of `.hea` Header Files

Header metadata in `.hea` files is stored as plain text and should be inspected directly in a text editor when verifying recording parameters.

#### Example A — `mitdb/100.hea`
```text
100 2 360 650000
100.dat 212 200 11 1024 995 -22131 0 MLII
100.dat 212 200 11 1024 1011 20052 0 V5
# 69 M 1085 1629 x1
# Aldomet, Inderal
```
- **Line 1:** Record ID (`100`), number of channels (`2`), sampling frequency (`360 Hz`), and total samples per channel (`650000`).
- **Lines 2 & 3:** Signal filename (`100.dat`), storage format (`212`), gain (`200 adu/mV`), bit resolution (`11`), and channel lead names (`MLII`, `V5`).
- **Comment lines starting with `#`:** Patient age and sex (`69 M`) and active medications (`Aldomet, Inderal`).

#### Example B — `cpsc2018/Training_WFDB/A0001.hea` (same structure used in `chapman/`)
```text
A0001 12 500 7500 12-May-2020 12:33:59
...
#Age: 74
#Sex: Male
#Dx: 59118001
#Rx: Unknown
#Hx: Unknown
#Sx: Unknown
```
- The numbers in the `#Dx:` field are international **SNOMED-CT** diagnostic codes. Multiple codes, when present, are separated by commas (`,`).

---

## 3. Reading Binary Files (`.dat`, `.mat`, `.atr`, `.qrs`) in Python

The `wfdb` library (`4.3.1`) is installed in the project's virtual environment (`.venv`), allowing binary signal and annotation files to be read directly.

### 3.1 Datasets with Beat-Level Annotations (`mitdb`, `svdb`, `incartdb`)

```bash
cd CardioEdgeAI
.venv/bin/python -c "
import wfdb, collections
rec = wfdb.rdrecord('data/raw/mitdb/100')
ann = wfdb.rdann('data/raw/mitdb/100', 'atr')
print('Signal shape:', rec.p_signal.shape, 'Hz:', rec.fs, 'Leads:', rec.sig_name)
print('Beat counts:', dict(collections.Counter(ann.symbol)))
print('First 5 beats (sample, symbol):', list(zip(ann.sample[:5], ann.symbol[:5])))
"
```

*Example Output (`mitdb/100`):*
- `Signal shape: (650000, 2) Hz: 360 Leads: ['MLII', 'V5']`
- `Beat counts: {'+': 1, 'N': 2239, 'A': 33, 'V': 1}`

Here, `rec.p_signal` is the array of physical millivolt (`mV`) values, `ann.sample` gives the sample index at which each heartbeat occurs, and `ann.symbol` gives the arrhythmia class of that beat.

### 3.2 Datasets with Rhythm-Level Annotations (`afdb`)

In `afdb`, rhythm onset/change locations are stored in the `ann.aux_note` array instead of per-beat labels:

```bash
cd CardioEdgeAI
.venv/bin/python -c "
import wfdb
ann = wfdb.rdann('data/raw/afdb/04015', 'atr')
print('Rhythm changes:', [(int(s), n) for s, n in zip(ann.sample, ann.aux_note) if n])
"
```

*Example Output (`afdb/04015`):* `['(N', '(AFIB', '(N', '(AFIB', ...]` — each tag indicates the active rhythm until the next tag occurs.

### 3.3 Plotting Waveforms & Annotations

```bash
cd CardioEdgeAI
.venv/bin/python -c "
import wfdb
rec = wfdb.rdrecord('data/raw/mitdb/100', sampfrom=0, sampto=2000)
ann = wfdb.rdann('data/raw/mitdb/100', 'atr', sampfrom=0, sampto=2000)
wfdb.plot_wfdb(record=rec, annotation=ann, title='MIT-BIH Record 100')
"
```

---

## 4. Arrhythmia Identification by Codes & Symbols

### 4.1 Beat Annotation Symbols (`ann.symbol` — `mitdb`, `svdb`, `incartdb`)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">Symbol</th>
    <th style="text-align: left;">Full Clinical Name</th>
    <th style="text-align: left;">AAMI EC57 Superclass</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>N</code></td>
      <td style="text-align: left;">Normal sinus beat</td>
      <td style="text-align: left;"><code>N</code> (Normal)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>L</code></td>
      <td style="text-align: left;">Left Bundle Branch Block (<code>LBBB</code>)</td>
      <td style="text-align: left;"><code>N</code> (Conduction block; separate <code>L</code> class in <code>beat7</code> task)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>R</code></td>
      <td style="text-align: left;">Right Bundle Branch Block (<code>RBBB</code>)</td>
      <td style="text-align: left;"><code>N</code> (Conduction block; separate <code>R</code> class in <code>beat7</code> task)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>e</code>, <code>j</code></td>
      <td style="text-align: left;">Atrial / Nodal (Junctional) escape beat</td>
      <td style="text-align: left;"><code>N</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>A</code></td>
      <td style="text-align: left;">Atrial Premature Contraction (<code>PAC</code>)</td>
      <td style="text-align: left;"><code>S</code> (Supraventricular ectopic)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>a</code></td>
      <td style="text-align: left;">Aberrated atrial premature beat</td>
      <td style="text-align: left;"><code>S</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>J</code></td>
      <td style="text-align: left;">Nodal (Junctional) premature beat</td>
      <td style="text-align: left;"><code>S</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>S</code></td>
      <td style="text-align: left;">Supraventricular premature beat</td>
      <td style="text-align: left;"><code>S</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>V</code></td>
      <td style="text-align: left;">Premature Ventricular Contraction (<code>PVC</code>)</td>
      <td style="text-align: left;"><code>V</code> (Ventricular ectopic)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>E</code></td>
      <td style="text-align: left;">Ventricular escape beat</td>
      <td style="text-align: left;"><code>V</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>F</code></td>
      <td style="text-align: left;">Fusion of ventricular and normal beat</td>
      <td style="text-align: left;"><code>F</code> (Fusion)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>/</code></td>
      <td style="text-align: left;">Paced beat</td>
      <td style="text-align: left;"><code>Q</code> (Unknown / Paced)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Q</code>, <code>f</code></td>
      <td style="text-align: left;">Unclassifiable / Fusion of paced and normal</td>
      <td style="text-align: left;"><code>Q</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>+</code></td>
      <td style="text-align: left;">Rhythm change indicator (not a beat; signals rhythm transition alongside <code>aux_note</code>)</td>
      <td style="text-align: left;">Marker</td>
    </tr>
  </tbody>
</table>

### 4.2 Rhythm Markers (`ann.aux_note` — `afdb`, `mitdb`)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">Tag</th>
    <th style="text-align: left;">Meaning</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>(N</code></td>
      <td style="text-align: left;">Normal Sinus Rhythm</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(AFIB</code></td>
      <td style="text-align: left;">Atrial Fibrillation</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(AFL</code></td>
      <td style="text-align: left;">Atrial Flutter</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(J</code></td>
      <td style="text-align: left;">Nodal / Junctional Rhythm</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(B</code> / <code>(T</code></td>
      <td style="text-align: left;">Ventricular Bigeminy / Trigeminy</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(VT</code></td>
      <td style="text-align: left;">Ventricular Tachycardia</td>
    </tr>
  </tbody>
</table>

### 4.3 Procedure for Determining Arrhythmias in CSV/TXT-Based Datasets

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">Dataset</th>
    <th style="text-align: left;">Label Source File</th>
    <th style="text-align: left;">Interpretation Rule</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong><code>ptbxl/</code></strong></td>
      <td style="text-align: left;"><a href="../data/raw/ptbxl/ptbxl_database.csv">ptbxl_database.csv</a></td>
      <td style="text-align: left;">Codes in the <code>scp_codes</code> column (e.g., <code>&#x27;NORM&#x27;</code>, <code>&#x27;AFIB&#x27;</code>, <code>&#x27;PVC&#x27;</code>, <code>&#x27;STACH&#x27;</code>) are matched against <a href="../data/raw/ptbxl/scp_statements.csv">scp_statements.csv</a> to obtain full diagnoses and categories (<code>diagnostic</code>, <code>form</code>, <code>rhythm</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>chapman/</code> &amp; <code>cpsc2018/</code></strong></td>
      <td style="text-align: left;"><code>.hea</code> file per record (<code>#Dx:</code>)</td>
      <td style="text-align: left;">SNOMED-CT codes on the <code>#Dx:</code> line are looked up in <a href="../data/raw/chapman/ConditionNames_SNOMED-CT.csv">ConditionNames_SNOMED-CT.csv</a> to retrieve <code>Acronym Name</code> and <code>Full Name</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>challenge2017/</code></strong></td>
      <td style="text-align: left;"><a href="../data/raw/challenge2017/REFERENCE-v3.csv">REFERENCE-v3.csv</a></td>
      <td style="text-align: left;">Each record is assigned a single-character class: <code>N</code> = Normal, <code>A</code> = Atrial Fibrillation (<code>AF</code>), <code>O</code> = Other rhythm, <code>~</code> = Noisy (unsuitable for processing)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>incartdb/</code></strong></td>
      <td style="text-align: left;"><a href="../data/raw/incartdb/files-patients-diagnoses.txt">files-patients-diagnoses.txt</a> &amp; <code>.atr</code></td>
      <td style="text-align: left;"><code>files-patients-diagnoses.txt</code> provides patient-level primary diagnoses (e.g., <code>Acute MI</code>, <code>Coronary artery disease</code>), while <code>.atr</code> files contain per-beat annotations</td>
    </tr>
  </tbody>
</table>
