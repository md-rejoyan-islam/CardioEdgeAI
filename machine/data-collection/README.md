# Recording & Exporting ECG Data from the CardioTouch 3000

Standard lab-session acquisition and export protocol, ensuring consistent data formatting, patient anonymization, and pipeline compatibility across all clinical recordings. External human data collection will be carried out under this protocol in the upcoming validation phase.

## 0. Pre-Session Hardware & Software Preparation

Before starting subject recordings, the following setup items should be verified:

- [ ] LAN connection established between machine and PC; **Device Setup → Network Setup** configured with a fixed IP in the PC's subnet
- [ ] BMS-Plus / EKG Viewer installed on the PC with the machine added and reachable
- [ ] Export directory created (e.g., `C:\BMS-Plus\Exports`) for continuous monitoring by `tools/watch_folder.py`
- [ ] Fresh Ag/AgCl electrodes, alcohol swabs, non-identifying markers, and signed consent forms prepared
- [ ] Watch-folder monitor active on host PC (`py tools/watch_folder.py --folder "C:/BMS-Plus/Exports"`)

## 1. Record (per subject, ~5 minutes)

1. Consent + explain; subject lies supine, relaxed, phone off/body still.
2. Skin prep + 10 electrodes per
   [`../electrodes/README.md`](../electrodes/README.md) checklist.
3. On the machine confirm **12 clean traces, no Lead Fault**.
4. Press **AUTO** → ~10 s 12-lead snapshot is acquired and printed.
5. Let the machine's on-screen interpretation print *for the clinician's
   reference only* — it is never used as a label for the model.

## 2. Export the lead-II data

1. In BMS-Plus/EKG Viewer: open the just-transferred study.
2. Export **lead II as CSV** (two columns: time and mV preferred; a
   plain WAV export also works) into the watched folder.
3. The watch-folder tool auto-classifies it within ~1 s — result prints
   on console, lands in `live_results.log` and a `.result.json` next to
   the export.
4. If the machine only produces SCP-ECG: keep the `.scp` file (the
   pipeline detects and explains it) and convert it in the Viewer to CSV.

## 3. Data Anonymization & Ethical Considerations

If clinical recordings are exported into the project directory, strict privacy controls must be observed:

- File names must exclude patient names, national IDs, and dates of birth; standardized identifiers such as `ct_<seq>_<session>.csv` (e.g., `ct_007_s03.csv`) should be used.
- Any CSV header lines containing identifying patient metadata should be removed prior to ingestion.
- The consent-to-subject-code mapping table must remain offline and never be committed to this repository.
- Demographic metadata (age group, sex, clinical rhythm) should be logged separately in `subjects.csv` keyed solely by the anonymous code.

## 4. Post-Session Archival & Validation Steps

- Exported recordings should be copied to `captures/` (git-ignored) with raw originals archived on a backup drive.
- Clinician beat-by-beat annotations serve as the gold-standard ground truth for external `S`/`V` performance evaluation.
- Benchmark tables in [`../../project-guides/12-all-models-and-architectures-compared.md`](../../project-guides/12-all-models-and-architectures-compared.md) and evaluation JSONs will be updated as clinical datasets are collected in upcoming sessions.

## Quick command reference

```bash
# live classification of every new export
py tools/watch_folder.py --folder "C:/BMS-Plus/Exports"

# classify a single file explicitly
py src/data/cardiotouch.py --file ct_007_s03.csv

# no time column in the CSV? force the sampling rate
py src/data/cardiotouch.py --file ct_007_s03.csv --fs 1000

# serial capture instead of LAN (protocol discovery)
py tools/serial_capture.py --list
py tools/serial_capture.py --port COM3 --baud 9600

# log live ESP32-S3 telemetry, on-device latency (lat_us), and multimeter power (mW)
.venv/bin/python tools/esp32_serial_bench.py --port /dev/ttyACM0 --duration 60 \
    --save-log captures/esp32_001.log --voltage-v 5.00 --current-ma 92.0

# run Bland-Altman BPM, PVC/PAC F1 & Cohen's Kappa agreement across captures/subjects.csv
.venv/bin/python tools/clinical_validate.py --captures captures/
```

## Ethics rules (short form)

Supervised recordings only (technician/clinician present) · informed
consent before electrodes touch skin · anonymize before anything enters
a computer folder this repository touches · research prototype, not a
medical device — no clinical decisions from the model's output.
