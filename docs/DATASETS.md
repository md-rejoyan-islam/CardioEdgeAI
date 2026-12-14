# 📦 Dataset Inventory

Datasets used or planned for CardioEdgeAI, all stored locally under
`data/raw/<name>/` (git-ignored — re-download with the commands below).

| Dataset | Folder | Size | Status | Purpose |
|---|---|---|---|---|
| MIT-BIH Arrhythmia | `data/raw/mitdb/` | 90 MB | ✅ complete | Beat-level N/S/V training + testing (the main dataset) |
| PTB-XL 1.0.3 | `data/raw/ptbxl/` | 3.2 GB | ✅ complete (21,799/21,799 both 100 Hz + 500 Hz, verified) | Modern 12-lead generalization testing |
| MIT-BIH Atrial Fibrillation | `data/raw/afdb/` | 607 MB | ✅ complete (verified, 25 records) | AF rhythm-level future work |
| Kaggle ECG Heartbeat | `data/raw/kaggle_ecg/` | ~700 MB | 🔑 needs Kaggle account | Beginner-friendly CSV beats (derived from MIT-BIH/PTB) |
| Chapman-Shaoxing | `data/raw/chapman/` | 5.5 GB | ✅ complete (45,152/45,152 records, verified) | Large-scale 12-lead generalisation + rhythm labels |
| MIT-BIH Supraventricular Arrhythmia | `data/raw/svdb/` | 54 MB | ✅ complete (78/78 records) | 12,196 expert-labelled supraventricular ectopic beats — the largest source of the S class |
| St Petersburg INCART 12-lead Arrhythmia | `data/raw/incartdb/` | 796 MB | ✅ complete (75/75 records, 32 patients) | 20,004 expert-labelled PVCs, 3,173 RBBB beats |
| PhysioNet / Computing in Cardiology Challenge 2017 | `data/raw/challenge2017/` | 211 MB | ✅ complete (8,528/8,528 recordings) | Single-lead handheld ECGs with normal / AF / other / noisy labels |
| CPSC 2018 | `data/raw/cpsc2018/` | 1.4 GB | ✅ complete (6,877/6,877 records) | 12-lead ECGs of 6–144 s with SNOMED-CT diagnoses |
| MIT-BIH Noise Stress Test | `data/raw/nstdb/` | 31 MB | ✅ complete (15 records) | Noise bank and stressed beats for robustness tests — not part of the master |
| **Common beat-level dataset** | `data/processed/master_common.npz` | 2.7 GB | ✅ built · validated (20 checks) · audited (25 checks) · every window rebuilt from the raw files | **Every beat of eight databases in one file — 2,868,545 beats** — see *Common beat-level dataset* below |
| NSTDB noise bank + stressed beats | `data/processed/nstdb_noise.npz`, `data/processed/nstdb_stress.npz` | 68 MB | ✅ built | Noise augmentation and noise-robustness tests; the models have not been retrained with it yet |

## MIT-BIH Arrhythmia Database (main dataset)

- **Source**: <https://physionet.org/content/mitdb/1.0.0/>
- **Contents**: 48 half-hour 2-lead records, 47 patients, 360 Hz,
  cardiologist beat annotations (`.dat/.hea/.atr`)
- **License**: PhysioNet open data — cite Moody & Mark (2001)
- **Downloaded with**:
  ```bash
  py src/data/download_mitbih.py
  ```

## PTB-XL 1.0.3

- **Source (canonical)**: <https://physionet.org/content/ptb-xl/1.0.3/>
- **Downloaded from**: Hugging Face mirror
  [`roisincrtai/ptb-xl-1.0.3`](https://huggingface.co/datasets/roisincrtai/ptb-xl-1.0.3)
  — byte-identical layout (87,205 files incl. `SHA256SUMS.txt` for
  verification). Reason: PhysioNet route was throttled to ~60 KB/s from
  this network; the HF CDN delivered the same files much faster.
- **Contents**: 21,799 × 10 s 12-lead ECGs, 18,869 patients, 500 Hz
  (`records500/`) + 100 Hz (`records100/`), `ptbxl_database.csv` with
  SNOMED labels and ready-made `strat_fold` splits
- **License**: Open — cite Wagner et al., *Scientific Data* (2020), CC-BY-4.0
- **Downloaded with**:
  ```bash
  py -c "from huggingface_hub import snapshot_download; \
  snapshot_download(repo_id='roisincrtai/ptb-xl-1.0.3', repo_type='dataset', \
  local_dir='data/raw/ptbxl', max_workers=16)"
  ```
- **Integrity**: run `SHA256SUMS.txt` verification after download (see below)

## MIT-BIH Atrial Fibrillation Database (afdb)

- **Source**: <https://physionet.org/content/afdb/1.0.0/>
- **Contents**: 25 long-term (~10 h) 2-lead records, 250 Hz, AF episode
  annotations — the dataset for rhythm-level AF detection future work
- **Downloaded from** PhysioNet's public S3 bucket (`s3://physionet-open/afdb/1.0.0/`)
  — the web route was throttled to <1 KB/s from this network while S3
  delivered ~5 MB/s. Files are identical to physionet.org.
- **Downloaded with**:
  ```bash
  aws s3 sync --no-sign-request s3://physionet-open/afdb/1.0.0/ data/raw/afdb
  ```
- **Verified**: 25 records in RECORDS, wfdb reads record 04015 (250 Hz, 2 leads, ~10 h).

## Kaggle ECG Heartbeat Categorization

- **Source**: <https://www.kaggle.com/datasets/shayanfazeli/heartbeat>
- Derived (pre-segmented beat CSVs) from MIT-BIH + PTB — useful for
  quick Pandas experiments; **not** a source of new information for this
  project (our pipeline already builds beat windows from the raw MIT-BIH)
- **Requires a Kaggle account + API token** (`kaggle.json`):
  ```bash
  pip install kaggle
  # place kaggle.json in %USERPROFILE%\.kaggle\ first
  kaggle datasets download -d shayanfazeli/heartbeat -p data/raw/kaggle_ecg --unzip
  ```

## Chapman-Shaoxing 12-lead

- **Source**: <https://physionet.org/content/ecg-arrhythmia/1.0.0/>
- The anonymous public S3 mirror works for this dataset:
  ```bash
  aws s3 sync --no-sign-request s3://physionet-open/ecg-arrhythmia/1.0.0/ data/raw/chapman
  ```
- 45,152 patients × 10 s 12-lead — production-scale rhythm + normal-beat source.

## MIT-BIH Supraventricular Arrhythmia Database (svdb)

- **Source**: <https://physionet.org/content/svdb/1.0.0/>
- **Contents**: 78 half-hour 2-lead records (ECG1 / ECG2, records 800–894)
  at 128 Hz with beat-by-beat cardiologist annotations. Assembled to
  supplement MIT-BIH's supraventricular examples, it is rich in premature
  atrial beats — the fix for the weak S class
- **Download**: the official zip `MIT-BIH Supraventricular (svdb).zip` from
  PhysioNet (the same files are in the public bucket
  `s3://physionet-open/svdb/1.0.0/`); `python src/data/extract_archives.py`
  unpacks it into `data/raw/svdb/`
- **In the common dataset**: 184,483 beats — N 162,246 · S 12,196 ·
  V 9,939 — taken from ECG1

## St Petersburg INCART 12-lead Arrhythmia Database (incartdb)

- **Source**: <https://physionet.org/content/incartdb/1.0.0/>
- **Contents**: 75 half-hour 12-lead records at 257 Hz — 30-minute excerpts
  of the Holter tapes of 32 patients, every beat annotated by
  cardiologists, with a diagnosis note in each header
- **Download**: file by file from PhysioNet's public bucket
  `s3://physionet-open/incartdb/1.0.0/` (there is no official zip) into
  `data/raw/incartdb/`
- **In the common dataset**: 175,783 beats — N 153,596 · V 20,004 ·
  S 1,958 — the largest source of the V class; 3,173 of its N beats are
  right bundle branch block beats (symbol `R`)

## PhysioNet / Computing in Cardiology Challenge 2017 (challenge2017)

- **Source**: <https://physionet.org/content/challenge-2017/1.0.0/>
- **Contents**: 8,528 single-lead recordings of 9–61 s at 300 Hz, made
  with a handheld consumer device, with one label per recording. Use the
  final labels, `REFERENCE-v3.csv` (normal 5,076 · AF 758 · other 2,415 ·
  noisy 279); the `REFERENCE.csv` inside `training2017/` is an earlier
  revision
- **In the common dataset**: 340,132 beats, 164,056 of them confirmed
  normal. The lead is not lead II, and every record carries a quality
  measure in the meta

## CPSC 2018 (cpsc2018)

- **Source (canonical)**: the challenge-2020 repack
  <https://physionet.org/content/challenge-2020/1.0.2/>
  (`training/cpsc_2018`); also available as the Kaggle mirror
  [`physionet/china-physiological-signal-challenge-in-2018`](https://www.kaggle.com/datasets/physionet/china-physiological-signal-challenge-in-2018),
  which is the copy on this machine (`CPSC 2018 (cpsc2018).zip`)
- **Contents**: 6,877 12-lead recordings of 6–144 s at 500 Hz with
  SNOMED-CT diagnoses in the header line `#Dx:` — counting every header,
  1,857 records carry RBBB (`59118001`), 1,221 AF (`164889003`) and 918
  nothing but sinus rhythm (`426783006`)
- **In the common dataset**: 137,706 beats, 16,506 of them confirmed normal

## MIT-BIH Noise Stress Test Database (nstdb)

- **Source**: <https://physionet.org/content/nstdb/1.0.0/>
- **Contents**: three half-hour noise tapes (baseline wander, electrode
  motion, muscle / EMG) and twelve stressed copies of MIT-BIH records 118
  and 119 with that noise added
- **Not part of the master** — see
  [NSTDB — noise bank and stressed beats](#nstdb--noise-bank-and-stressed-beats)

## Common beat-level dataset — `data/processed/master_common.npz`

Every heartbeat of the eight databases with a local copy and a usable
signal — MIT-BIH Arrhythmia, PTB-XL, Chapman-Shaoxing, MIT-BIH AF, SVDB,
INCART, Challenge 2017 and CPSC 2018 — in the one shape the models consume.
**2,868,545 rows, 82,580 records, 2.7 GB; one row = one beat.** Nothing a
source provides is dropped — beat annotations, diagnoses, rhythms, notes —
and every label says where it came from. The Kaggle heartbeat CSVs are not
part of it (not on this machine, and derived from MIT-BIH); NSTDB holds no
labelled beats of its own.

The procedure, with the reason for every rule, is
`data/raw/COMMON_FORMAT.md` (Bengali). Built by
[common.py](../src/data/common.py) and the `convert_*.py` scripts next to it:

```bash
python src/data/extract_archives.py           # once: the PhysioNet zips -> data/raw/<name>
python -I src/data/convert_mitdb.py --workers 4     # each converter writes resumable
python -I src/data/convert_ptbxl.py                  # parts to data/.cache/ (git-ignored)
python -I src/data/convert_chapman.py
python -I src/data/convert_afdb.py
python -I src/data/convert_svdb.py --workers 4
python -I src/data/convert_incartdb.py --workers 4
python -I src/data/convert_cpsc2018.py
python -I src/data/convert_challenge2017.py
python src/data/build_master.py       # -> data/processed/master_common.npz
python -I src/data/duplicates.py      # recordings a database ships twice: one patient, one split
python src/data/validate_master.py    # 20 checks on the file (~7 min); exits 1 on a failure
python -I src/data/audit_master.py    # the independent audit: rebuilds signals, labels and the
                                     # normal-rhythm rule from the raw files (~4 min)
python -I src/data/audit_all_records.py   # every window of every record, rebuilt from the raw files (~5 min)
python -I src/evaluation/cross_dataset_sanity.py   # the v1 LR baseline on the other databases
python tests/test_common_format.py    # 15 unit tests, need no database
python tests/test_common_models.py    # the int8 ports, the RBF sample and the sequence models' training batches
python -I src/data/convert_nstdb.py   # -> nstdb_noise.npz and nstdb_stress.npz
tools/train_common_all.sh --only 6,7,8,9,10,10kd     # -> the six networks chosen for the project
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r      # -> the classical baselines
```

`mitbih_nsv.npz` and the v1 training scripts are untouched: the MIT-BIH N / S
/ V rows of the master reproduce it beat for beat (checked at 1e-6) — in
every record but 114, whose windows are cut from MLII here and were cut from
its first channel (V5) in v1.

**Lead, one per database** (`meta['signal']['leads']`): MIT-BIH — MLII
wherever the record has it (46 records); 102 and 104 have no MLII and use
their first channel (V5). PTB-XL, Chapman, CPSC 2018 and INCART — lead II.
SVDB and AFDB — ECG1, a lead the database does not name anatomically; in
SVDB it was chosen over ECG2 because the normal beats point up there in 58
of 78 records, against 25 on ECG2. Challenge 2017 — the single lead of a
handheld recorder, which is not lead II. Everything is resampled to 360 Hz:
500 → 360 (18/25), 300 → 360 (6/5), 257 → 360 (360/257), 250 → 360 (36/25),
128 → 360 (45/16). Two Chapman headers (JS01052, JS23074) cannot be read by
wfdb — in both the record line has run into the lead I line. They are read
from the .mat file directly, whose rows follow the signal lines, so lead II
is the second row.

### Columns

| Column | Meaning |
|---|---|
| `X` | `(N, 360)` float32 — 0.4 s before / 0.6 s after the R peak at 360 Hz, 0.5–40 Hz band-passed, z-scored per record (same signal path as v1) |
| `r` | R-peak sample index inside the 360 Hz record (RR / HRV features) |
| `y` | AAMI class `N / S / V / F / Q`, or `U` = no trustworthy beat label |
| `label_src` | `beat` expert annotation · `record` confirmed-normal record, every beat `N` · `none` → `y = U` |
| `beat_sym` | original annotation symbol (`L`, `A`, `V`, `R`, …), `''` if none |
| `peak_src` | `annot` expert R peaks · `auto` the database's automated markers (AFDB) · `detected` found on the signal (see below) |
| `rhythm`, `rhythm_grp` | rhythm at the beat as the source states it, and its harmonised group `SR / AFIB / AFL / BRADY / TACHY / OTHER` |
| `rhythm_src` | `segment` annotated per segment (MIT-BIH, AFDB, SVDB, INCART) · `record` record-level diagnosis or label |
| `dx`, `dx_raw`, `dx_super` | diagnosis codes (PTB-XL statements, SNOMED-CT, the Challenge 2017 reference label), the diagnosis as stored (free text of the INCART headers), PTB-XL superclass (`NORM/MI/STTC/CD/HYP`) |
| `extra_beats`, `validated_by_human` | PTB-XL notes (free text) |
| `dataset`, `record`, `patient_id` | origin; ids are prefixed with the dataset name (`incartdb:P1` for the patients INCART names in its headers) |
| `split`, `train_mask`, `val_mask`, `test_mask` | patient-wise `fit / val / test` (`train_mask` includes val) |
| `classes`, `meta` | label classes present; build description, per-dataset counts, code legends, the duration of every CPSC 2018 and Challenge 2017 record (`record_seconds`) and one quality measure per Challenge 2017 record (`record_quality`) |

Text columns are stored as int32 codes with a sorted vocabulary:
`names = master["rhythm_values"][master["rhythm"]]`.

```python
from src.data import common

master = common.load_master(mmap_x=True)            # 4.1 GB of windows stay on disk
beats = common.select(master, splits=("fit", "val"))                  # N / S / V beats
rhythm = common.select(master, datasets=("afdb", "chapman"), classes=None)   # keeps U
```

### What each database contributes

| Database | Records | Patients | Beats | N | S | V | F | Q | U | fit / val / test beats |
|---|---|---|---|---|---|---|---|---|---|---|
| MIT-BIH Arrhythmia | 48 | 47 | 109,436 | 90,581 | 2,780 | 7,235 | 802 | 8,038 | 0 | 40,727 / 10,265 / 58,444 |
| PTB-XL (500 Hz, lead II) | 21,799 | 18,869 | 242,785 | 53,775 | – | – | – | – | 189,010 | 169,573 / 24,247 / 48,965 |
| Chapman-Shaoxing (lead II) | 45,152 | 45,065 | 548,056 | 66,402 | – | – | – | – | 481,654 | 384,449 / 54,150 / 109,457 |
| MIT-BIH AF (10 h records) | 23 | 23 | 1,130,164 | – | – | – | – | – | 1,130,164 | 806,399 / 105,763 / 218,002 |
| SVDB (128 Hz, ECG1) | 78 | 78 | 184,483 | 162,246 | 12,196 | 9,939 | 23 | 79 | 0 | 130,747 / 18,174 / 35,562 |
| INCART (257 Hz, lead II) | 75 | 32 | 175,783 | 153,596 | 1,958 | 20,004 | 219 | 6 | 0 | 131,668 / 13,062 / 31,053 |
| CPSC 2018 (500 Hz, lead II) | 6,877 | 6,622 | 137,706 | 16,506 | – | – | – | – | 121,200 | 97,200 / 13,710 / 26,796 |
| Challenge 2017 (300 Hz, single lead) | 8,528 | 8,526 | 340,132 | 164,056 | – | – | – | – | 176,076 | 237,671 / 34,520 / 67,941 |
| **all** | **82,580** | **79,262** | **2,868,545** | **707,162** | **16,934** | **37,178** | **1,044** | **8,123** | **2,098,104** | 1,998,434 / 273,891 / 596,220 |

Every record of every database is in: 48/48, 21,799/21,799, 45,152/45,152,
23/23, 78/78, 75/75, 6,877/6,877 and 8,528/8,528 (AFDB has 25 records, two
ship without signal files). Beats whose window would run past the start or
the end of a record are left out — 99 in SVDB, 91 in INCART, 58 in MIT-BIH.

- **Expert beat labels → `N / S / V / F / Q`** (`label_src = beat`). MIT-BIH,
  SVDB and INCART are the only databases annotated beat by beat, and they
  hold every S and V beat of the master — S: 2,780 in MIT-BIH, 12,196 in
  SVDB, 1,958 in INCART; V: 7,235, 9,939 and 20,004. SVDB is sampled at
  128 Hz, so its windows come from an upsampled signal; annotation symbols
  with no AAMI class are left out (`|`, `~`, `+`, `B`, and INCART's 32 `n`).
- **confirmed normal → every beat `N`** (`label_src = record`) only for a
  record that states nothing but *normal ECG* **and** whose detected beats
  form a normal rhythm. The statement: PTB-XL — `NORM` 100 %, at most `SR`,
  no extra systoles noted, no pacemaker, statements validated by a human;
  Chapman and CPSC 2018 — the single diagnosis *Sinus Rhythm*; Challenge
  2017 — the reference label *normal*. The rhythm
  (`common.normal_beat_positions`): every RR interval inside 0.33–2.0 s, a
  mean rate under 120 bpm, and at most one beat in ten that the
  inference-time detector does not confirm. That leaves **5,111 PTB-XL
  records (53,775 beats), 5,834 Chapman records (66,402 beats), 913 CPSC
  2018 records (16,506 beats) and 4,419 Challenge 2017 records (164,056
  beats)**. A record the database calls normal but whose peaks are not a
  normal rhythm stays `U` — 35, 74, 5 and 657 records. Once a record is
  confirmed normal every beat of it is labelled `N`, including the few the
  inference-time detector did not confirm: 971 beats in all (0.32 % of the
  300,739 labelled beats), 933 of them in Challenge 2017. Most are the first
  or last beat of a record or a beat lost in noise; at most 83 look like
  premature beats — about half the normal distance from the beat before
  them, and not shaped like the record's other beats. So up to 0.03 % of the
  confirmed-normal `N` beats may be mislabelled. The rule was left as it is;
  a stricter one (an unconfirmed beat stays `U`) would mean converting the
  four databases again.
- **everything else → `U`**: a record-level "PVC" does not say *which* beats
  are ectopic, and guessing would inject label noise. Diagnoses and rhythm
  stay in `dx` / `rhythm`, so these records still serve rhythm-level work
  and unlabelled use.
- **AFDB** locates beats with its own automated markers (`.qrs`, `.qrsc`
  where provided) that label every beat as normal; they are positions, not
  labels, so all its beats are `U` with the expert rhythm annotation
  (AFIB / AFL / …) resolved per beat. Its lead (`ECG1`) is undocumented and
  wired differently from record to record — treat AFDB as a source of
  rhythms and RR intervals. Record 07162 has a very small amplitude
  (0.15 mV); `meta['afdb_record_amplitude_mv']` lists every record.

**Splits.** MIT-BIH reproduces the masks of `src/data/preprocess.py`: DS1 →
fit (four DS1 records → val for early stopping), everything outside DS1 →
test. So, as in v1, the test set is DS2 **plus** the four records that belong
to neither set (102, 104, 107, 217 — 733 of their N / S / V beats). PTB-XL
uses the database's own `strat_fold` (1–7 / 8 / 9–10). Chapman, AFDB, SVDB,
CPSC 2018 and Challenge 2017 have no official split and no patient ids:
one record is one patient, stratified 70 / 10 / 20 % — by rhythm (Chapman,
AFDB, CPSC 2018; by diagnosis where a CPSC record has no rhythm code), by
the set of beat classes a record holds (SVDB) or by reference label
(Challenge 2017). INCART groups its 75 records under the 32 patients named
in the header comment `patient N` and is split per patient the same way.
The `val` tenth of the seven databases other than MIT-BIH is used by no
training set — early stopping reads four MIT-BIH records only — so its
61,400 labelled beats are held in reserve. No patient is in two splits, with
one documented exception: MIT-BIH records 201 and 202 are two halves of one
patient and the standard DS1 / DS2 split puts them on opposite sides. It is
kept as it is so DS2 numbers stay comparable; `meta['patient_overlap']`
recorded it, and dropping record 202 from the test set gives a strictly
patient-wise score.

Three of the databases ship some recordings twice: two record names,
byte-identical signal files — Chapman 87 recordings (174 records), CPSC 2018
250 (505 records; three under three names and one under four) and Challenge
2017 2 (4 records). For Chapman the publisher's own `SHA256SUMS.txt` lists one
hash under both names. MIT-BIH, PTB-XL, SVDB, INCART and AFDB contain none.
Split record by record, the copies of 163 of these recordings fell on both
sides of the train / test line, so the build treats the copies of one
recording as one patient: they share the `patient_id` of the first copy and
every copy takes its split. No other record changed split and nothing was
dropped. `python -I src/data/duplicates.py` finds them from the checksum of
every signal file and reports where the copies sit;
`meta['datasets'][name]['repeated_recordings']` lists them. In 43 of the
Chapman pairs the two copies carry different diagnoses for the same ECG
(JS00321 is labelled AFIB, its copy JS16520 atrial flutter). Their beat labels
agree, and they are now in the same split, but a rhythm model should count
these 43 as label noise.

One consequence of the INCART split is worth knowing: its 3,173 right
bundle branch block beats (symbol `R`, class N) lie in three records — I16,
I17 and I71 — and I16 and I17 fell into the val tenth. INCART's test records
therefore hold no bundle branch block beat, and its fit records only eight;
the models learn RBBB from MIT-BIH alone (L 8,071 + R 7,255 beats). I16 and
I17 are never trained on, which makes them a held-out RBBB test of another
hospital.

### Rhythm groups

`rhythm_grp` harmonises the rhythm codes of the eight databases — resolved
per beat where the database annotates rhythm segments (MIT-BIH, AFDB, SVDB,
INCART), record-level elsewhere:

| Database | SR | AFIB | AFL | BRADY | TACHY | OTHER | no rhythm code |
|---|---|---|---|---|---|---|---|
| MIT-BIH Arrhythmia | 79,437 | 11,481 | 1,381 | 3,287 | 1,360 | 12,490 | 0 |
| PTB-XL | 179,826 | 20,737 | 1,064 | 4,773 | 14,194 | 13,681 | 8,510 |
| Chapman-Shaoxing | 90,529 | 25,498 | 117,553 | 137,580 | 145,595 | 20,587 | 10,715 |
| MIT-BIH AF | 608,122 | 510,030 | 11,711 | 0 | 0 | 301 | 0 |
| SVDB | 1,382 | 0 | 0 | 0 | 0 | 0 | 183,101 |
| INCART | 0 | 5,144 | 0 | 0 | 0 | 8,145 | 162,494 |
| CPSC 2018 | 16,576 | 28,001 | 0 | 0 | 0 | 0 | 93,129 |
| Challenge 2017 | 189,986 | 36,791 | 0 | 0 | 0 | 113,355 | 0 |
| **all** | **1,165,858** | **637,682** | **131,709** | **145,640** | **161,149** | **168,559** | **457,949** |

SR = normal / sinus rhythm · BRADY = sinus bradycardia · TACHY = sinus
tachycardia and the supraventricular tachycardias (SVT, AT, PSVT, …) ·
AFL = atrial flutter (MIT-BIH `AFL`, PTB-XL `AFLT`, Chapman `AF`) ·
AFIB = atrial fibrillation (Challenge 2017's label `A`) · OTHER = anything
else (sinus arrhythmia, paced rhythm, VT, junctional, INCART's
pre-excitation `PREX` and `WPWAF`, Challenge 2017's other and noisy
recordings). `meta['rhythm_groups']` holds the code table.

### Checks

`validate_master.py` passes all of its **20 checks** on the current build:
schema, finite windows, label provenance, rhythm and its group agreeing, one
known R-peak source per database, every source record present, R peaks
ordered, 99.85 % of RR intervals inside 0.24–2.0 s, one quality measure for
every Challenge 2017 record, no patient in two splits apart from the
documented 201 / 202 case, the recordings shipped twice being one patient in
one split, every one of the 16,277 confirmed-normal records passing the
normal-rhythm rule, and the MIT-BIH N / S / V rows reproducing
`mitbih_nsv.npz`.

An independent audit goes further —
[audit_master.py](../src/data/audit_master.py) uses none of the builder's
code: it streams the windows out of the file and rebuilds them from the raw
records (lead, resampling, band-pass, z-score, R-centred cut; largest
difference 8.6 × 10⁻⁷ over 1,918 windows of 64 records), rebuilds every
label from the annotation, header and reference files of all eight
databases, recomputes the Challenge 2017 quality measure, looks for mains
hum in the spectrum, evaluates the normal-rhythm rule on all 16,277 labelled
and 771 unlabelled records, hashes every signal file and compares it with the
publisher's `SHA256SUMS.txt` where there is one, checks that the recordings a
database ships twice are one patient in one split with identical windows, and
rebuilds the splits. **25 of 25 checks pass.** For the first, four-database
build this audit found three faults — record 114 read from the wrong lead,
and 109 "normal" records whose beats were not a normal rhythm — which were
fixed and the dataset rebuilt (13 December 2026); when the next four
databases were added, the original four were re-checked against the
procedure and passed unchanged.

A third script closes the gap the sampling leaves.
[audit_all_records.py](../src/data/audit_all_records.py) rebuilds **every
window of every record** — 2,868,545 windows in 82,580 records — from the raw
files with the audit's signal path (no converter code) and compares them
sample by sample: all identical, the largest difference 1.9 × 10⁻⁶ (float32
rounding; the limit is 10⁻⁴), every record read at the right rate and from
the lead the rule names (about five minutes on this machine). It also
measures each record against the procedure — flat leads, artifacts that
squash the z-score, where the stored R peak sits, a physiologic rate — and
lists what stands out: 12 records with squashed beats and 468 with an
implausible heart rate, none of them labelled. This full rebuild is what
caught the two damaged Chapman headers (JS01052 and JS23074): their record
line is merged with the lead I line, so a reader that counts only
well-formed signal lines took `.mat` row 0 — lead I — instead of lead II.
Both the converter and the audit's reader were fixed, the two shards
converted again and the master rebuilt; the 199 other records of those
shards came out byte-identical. A fourth check ran the detector rule again
on 3,569 records of the four databases whose peaks are detected and got
exactly the stored peaks in every one.

A behavioural check
([cross_dataset_sanity.py](../src/evaluation/cross_dataset_sanity.py)): the
v1 logistic-regression baseline, trained on MIT-BIH DS1 only, is shown the
N beats of databases it has never seen. If the conversion had the wrong
lead, polarity or window centre these would look ectopic to it:

| Source | N beats | called `N` | called `S` | called `V` |
|---|---|---|---|---|
| MIT-BIH DS2 (in-domain) | 44,742 | 80.1 % | 14.0 % | 5.9 % |
| PTB-XL | 12,337 | 97.7 % | 1.0 % | 1.3 % |
| Chapman | 13,335 | 95.6 % | 2.2 % | 2.2 % |
| CPSC 2018 | 3,181 | 95.4 % | 1.4 % | 3.1 % |
| Challenge 2017 | 33,006 | 81.9 % | 6.5 % | 11.7 % |
| SVDB | 30,922 | 81.0 % | 4.8 % | 14.2 % |
| INCART | 26,487 | 76.7 % | 18.7 % | 4.6 % |
| INCART, bundle branch block beats (val + test) | 3,165 | 21.0 % | 0.1 % | 78.9 % |

The record-level databases with clean short ECGs come out at 95 %+. The
long Holter recordings and the handheld recorder sit near 80 %, which is
the baseline's own level on its in-domain test set (DS2: 80.1 %) rather
than a sign of a wrong conversion. The last line is the baseline's weakness
with wide QRS complexes, not a conversion fault: the mean window of those
beats shows a P wave in front of a wide, notched QRS, and the same baseline
calls 92 % of MIT-BIH's own RBBB beats `N` — beats it saw in training.

### Checks made before mixing the new databases

[mixing_checks.py](../src/evaluation/mixing_checks.py), results in
[mixing_checks.json](mixing_checks.json):

- **Patient overlap.** SVDB comes from the same recording programme as
  MIT-BIH and publishes no patient ids. The mean normal beat of every SVDB
  record was correlated with those of the 48 MIT-BIH records: the best
  match per record has a median correlation of 0.58 (maximum 0.86, svdb 827
  ~ mitdb 121) and never stands out from the second-best (median gap 0.04).
  No SVDB record is a MIT-BIH patient, so SVDB is split record by record.
- **Lead.** Annotated normal beats point up on SVDB's ECG1 in 74.7 % of
  162,339 beats (58 of 78 records) and on ECG2 in 34.3 % (25 of 78); on
  INCART's lead II in 82.7 % (62 of 75); on MIT-BIH's MLII in 97.0 %.
- **Annotation centring.** SVDB's beat annotations are not on the R peak:
  the largest QRS deflection follows the annotated sample by a median
  17 ms (per record −42 to +67 ms). INCART's and MIT-BIH's are centred
  (median 0). The windows are cut at the annotation all the same, because
  re-centring them changed the accuracy of four trained INT8 models by
  −1.5 to +0.4 points with no consistent gain
  ([annotation_centring.py](../src/evaluation/annotation_centring.py)).
- **Detectors on a new kind of signal.** On 300 Challenge 2017 recordings
  per class the check detector confirms a median 100 % of the leader's
  peaks on normal recordings, 98.6 % on AF and 85 % on noisy ones; on CPSC
  2018, 100 % (normal) and 97.4 % (AF). The detector rule was kept.
- **Sampling rate** (open, on the training side): SVDB's 128 Hz makes its
  QRS smoother, and 72 % of the S class now comes from SVDB. Rate
  augmentation — taking part of the fit set down to 128 Hz and back up —
  is to be tried before the models are retrained.

### Where the R peaks come from

The three expert-annotated databases give the position of every beat; the
record-level ones (PTB-XL, Chapman, CPSC 2018, Challenge 2017) do not, so
the R peaks have to be found on the signal. The inference-time
detector (`neurokit`) cannot simply be reused for that: scored on MIT-BIH cut
into 10-second pieces against the expert annotations
([peak_detector_eval.py](../src/evaluation/peak_detector_eval.py),
[peak_detector_eval.json](peak_detector_eval.json)) it finds no peak at all
in fast rhythms — 65 Chapman SVT records came out empty — and misses 2.4 % of
the beats of ordinary records:

| Detector | Sensitivity | Precision | F1 | Sensitivity above 167 bpm |
|---|---|---|---|---|
| `neurokit` (inference-time) | 0.9762 | 0.9921 | 0.9841 | 0.750 |
| `hamilton2002` | 0.8839 | 0.7807 | 0.8291 | 0.940 |
| `pantompkins1985` | 0.9592 | 0.9255 | 0.9420 | 0.974 |
| `khamis2016` | 0.9976 | 0.9901 | 0.9939 | 0.978 |
| **`common.combine_peaks` (used)** | **0.9964** | **0.9932** | **0.9948** | **0.976** |

`combine_peaks` takes the Khamis detector and keeps each of its peaks where
the inference-time detector agrees or left a hole (it missed that beat), or
where Pan-Tompkins places a peak. A peak that detector did not take *inside*
one of its normal cycles is a tall T wave the leader mistook for a beat, and
is dropped. The check is switched off where it is the one that is wrong: when
it finds fewer than three peaks (fast rhythms), or when it disputes almost
every peak (paced records, where it marks the pacing spike and the leader the
evoked R wave).

### Training views

`src/models/common_data.py` decides which beats a model is trained and
scored on. The fit split holds 511,284 N / S / V beats (N 474,512 · S
10,577 · V 26,195) — six times the S beats of the four-database build. Test
A (MIT-BIH test records, 49,922 beats) and test B (test A plus the
confirmed-normal test beats of PTB-XL and Chapman, 66,198 beats) are the sets
of the four-database build, so the thirteen models trained on it stay
comparable — test A exactly, test B to within 19 beats, which is what the
copies of a repeated recording changing split comes to. The databases added later form two more test sets,
available through `common_data.masks(beats, extra=True)`:

| Set | Beats | N | S | V |
|---|---|---|---|---|
| test C — expert-labelled test beats of SVDB and INCART | 66,378 | 57,305 | 3,477 | 5,596 |
| test D — confirmed-normal test beats of CPSC 2018 and Challenge 2017 | 31,923 | 31,923 | – | – |

Every training and report script scores all four test sets. Training on this
build — the six networks chosen for the project first (hours on a laptop:
the fit split is four times the first build's), then the classical baselines:

```bash
tools/train_common_all.sh --only 6,7,8,9,10,10kd     # in order; resumes where it stopped
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r      # the classical baselines, about half an hour
tools/train_common_all.sh --only 6,7,8,9,10,10kd --augment all --tag aug     # again, with augmentation
python -I src/evaluation/common_report.py             # -> docs/COMMON_MODELS.md
```

The two sequence models (9, 10) read five windows per beat: 465,812
training beats, 3.4 GB of windows, twice that once Keras has copied them —
more than a 10 GB laptop holds without swapping, and more than Colab's 12.7
GB holds next to TensorFlow. Their training inputs are therefore built one
batch at a time (`batches()` in `train_common_nn.py`), on every machine.

The same networks train on a GPU in `notebooks/Train_Common_Colab.ipynb`:
`tools/colab_bundle.sh` makes the upload folder (the code and the N / S / V
beats of the master alone, 762 MB), `tools/colab_takeback.sh` brings a run
back and times every network again on the laptop.

The converter hands its calibration samples to the graph by position, in the
TFLite graph's own input order — which is not the model's (rr comes before
window; a sequence model's five beats come in no order at all) — so
`common_bench.convert` reorders them by input name. Given in the model's
order, Colab's TensorFlow 2.21 fails on these graphs with `RESHAPE … 4 !=
360`, and the laptop's 2.22 converts them only through a fallback.

`--augment` changes a share of the training beats and nothing else
(`src/models/augment.py`): `polarity` negates the window (an electrode swap),
`rate` takes it down to 128 Hz and back — what a beat of SVDB looks like —
and `noise` adds a piece of the NSTDB noise bank at a random SNR.
`--augment-share` (default 0.5) and `--snr 12,24` set how much, and `--tag`
keeps an augmented run apart from the plain one; the report lists both. The
classical models get their features taken again on the changed windows. On
this machine a beat network takes half an hour to an hour; the two sequence
models are many times slower on a CPU, and are the ones to train on a GPU.

## NSTDB — noise bank and stressed beats

The MIT-BIH Noise Stress Test Database holds no labels of its own and stays
out of the master; `convert_nstdb.py` turns it into two files:

- **`data/processed/nstdb_noise.npz`** — the noise bank: six channels (`bw`
  baseline wander, `em` electrode motion, `ma` muscle / EMG, two each; 30
  minutes at 360 Hz), band-passed like the ECG and kept in mV.
  `convert_nstdb.mix(window, cut, snr_db)` adds a random 360-sample piece
  to a beat window at a chosen SNR. It is meant for part of the fit set
  only, never for val or test beats.
- **`data/processed/nstdb_stress.npz`** — 25,578 beats (N 22,242 · S 576 ·
  V 2,760) of the twelve stressed records `118e_6` … `119e24`, 11,130 of
  them inside noise. Each beat carries the noisy window `X`, the same beat
  from the clean record `X_clean` — normalised with the stressed record's
  statistics, so that `X` and `X_clean` are equal wherever the stressed record
  is clean — the SNR measured on that window
  (`snr_db`) and the nominal one (`nominal_snr`). The nominal SNR is 10–13
  dB optimistic — record `118e24` is called 24 dB and measures 9.7 dB — so
  the measured value is the one to use. Records 118 and 119 are MIT-BIH
  fit-split patients: this file measures how a model stands up to noise,
  not how it generalises.

The models have not yet been retrained with this augmentation. Once they
are, `python -I src/evaluation/noise_robustness.py` (or `--tag aug`) measures
every saved network on test A with NSTDB noise at 24 / 18 / 12 / 6 dB, on
reversed beats, and on the stressed beats by measured SNR, and writes
`docs/common_results/robustness[_<tag>].json`. `python -I
src/evaluation/test_c_by_database.py --tag aug` scores the same networks on
the SVDB and the INCART test beats of test C apart — recall of S and V, and
how many normal beats are called S — which shows whether rate augmentation
took away the "smooth = S" shortcut.

## Verify a downloaded dataset (PTB-XL example)

```bash
cd data/raw/ptbxl
py -c "
import hashlib, pathlib
ok = bad = 0
for line in open('SHA256SUMS.txt', encoding='utf-8'):
    h, name = line.split()
    p = pathlib.Path(name)
    if not p.exists(): bad += 1; continue
    if hashlib.sha256(p.read_bytes()).hexdigest() == h: ok += 1
    else: bad += 1
print(f'verified {ok} files, {bad} missing/corrupt')
"
```
