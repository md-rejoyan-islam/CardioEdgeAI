# External Unseen ECG Datasets for Testing

*Additional free, open-access PhysioNet ECG databases outside the project's 9 training datasets (`mitdb`, `ptbxl`, `afdb`, `chapman`, `svdb`, `incartdb`, `challenge2017`, `nstdb`, `cpsc2018`). These datasets are ideal for **unseen external testing** on the live `CardioEdgeAI` web dashboard (`index.html`) or offline evaluation.*

---

## Recommended External Test Datasets (PhysioNet)

| # | Dataset & Official Link | Sampling Rate & Leads | Format | Best Used For Testing |
|---:|---|---|---|---|
| 1 | **[European ST-T Database (`edb`)](https://physionet.org/content/edb/1.0.0/)** | `250 Hz`, 2-Lead (90 records) | `.dat/.hea/.atr` | Long recordings for Beat + Rhythm + ST-T testing |
| 2 | **[Long-Term AF Database (`ltafdb`)](https://physionet.org/content/ltafdb/1.0.0/)** | `128 Hz`, 2-Lead (84 records, 24h) | `.dat/.hea/.atr` | Real-world `AFib` / `AFL` / `SR` rhythm evaluation |
| 3 | **[MIT-BIH Malignant Ventricular Ectopy (`vfdb`)](https://physionet.org/content/vfdb/1.0.0/)** | `250 Hz`, 2-Lead (22 records) | `.dat/.hea/.atr` | `PVC`, `VT`, and hazardous ventricular pattern rules |
| 4 | **[CU Ventricular Tachyarrhythmia (`cudb`)](https://physionet.org/content/cudb/1.0.0/)** | `250 Hz`, 1-Lead (35 records) | `.dat/.hea/.atr` | Single-Lead `VT` / `VF` stress testing |
| 5 | **[PTB Diagnostic ECG (`ptbdb`)](https://physionet.org/content/ptbdb/1.0.0/)** | `1000 Hz`, 12-Lead (549 records) | `.dat/.hea` | High-rate resampling (`1000 Hz → 360 Hz`) testing |
| 6 | **[Long-Term ST Database (`ltstdb`)](https://physionet.org/content/ltstdb/1.0.0/)** | `250 Hz`, 2/3-Lead (86 records) | `.dat/.hea/.atr` | 24-hour ambulatory signal & noise resilience |
| 7 | **[MIT-BIH Normal Sinus Rhythm (`nsrdb`)](https://physionet.org/content/nsrdb/1.0.0/)** | `128 Hz`, 2-Lead (18 records) | `.dat/.hea/.atr` | False-positive checks on healthy sinus recordings |

---

## How to Test on the `CardioEdgeAI` Web Dashboard

1. Download **one recording's `.dat` and `.hea` files** from any dataset above.
2. Open the live `CardioEdgeAI` dashboard (`index.html`).
3. Drag and drop **both `.dat` and `.hea` together** into the upload box (keep total size under **`16 MB`**).
4. Click **Analyze** — the backend automatically resamples to **`360 Hz`**, applies the `0.5–40 Hz` bandpass + Z-score, and returns the 3-layer report.

> **Suggested quick test trio:** 1 record from **`nsrdb`** (Normal), 1 from **`edb`** (Beat/Rhythm), and 1 from **`cudb`** (VT).
