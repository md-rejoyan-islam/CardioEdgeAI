# The Lab ECG Machine — Bionet CardioTouch 3000

Everything about the machine this project records its external-validation
ECG with: what it is, how it works, its connections, and how data leaves
it. The photos in [`images/`](images/) are the actual lab unit.

> বাংলায় বিস্তারিত হাতে-কলমে গাইড:
> [`manuals/CardioTouch_3000_Practical_Guide_BN.docx`](manuals/CardioTouch_3000_Practical_Guide_BN.docx)

| Folder | Contents |
|---|---|
| [`images/`](images/) | Photos of the lab machine (converted HEIC → JPG) |
| [`manuals/`](manuals/) | Practical guide (Bengali docx); add the official user manual PDF here when obtained |
| [`electrodes/README.md`](electrodes/README.md) | How ECG electrodes work + 12-lead placement |
| [`data-collection/README.md`](data-collection/README.md) | Step-by-step recording & export protocol for this thesis |

## What the machine is

The **Bionet CardioTouch 3000** is a digital **12-channel resting ECG
electrocardiograph** (Bionet Co., Ltd., Korea):

- 4.3-inch touchscreen, one-touch AUTO operation
- Simultaneous 12-lead acquisition and printout (thermal A4)
- Interpretation analysis, regular/negative-dose grid printing
- Resting **snapshot** device: each recording is a ~10 s 12-lead ECG —
  it is **not** a continuous ambulatory monitor (that role belongs to
  the project's AD8232 + ESP32 rig)

## How it works (signal chain)

```
heart's electrical depolarization (mV-level)
   -> 10 electrodes on the body (4 limb + 6 chest)
   -> protected analog front end (isolation, defib protection)
   -> amplification + filtering (bandpass, notch)
   -> ADC (digital samples)
   -> 12 simultaneous leads computed (I, II, III, aVR/aVL/aVF, V1-V6)
   -> on-screen waveform, automatic measurement (HR, intervals, axis)
   -> printout / transfer to PC
```

Each lead is a different *view* of the same electrical event — the same
heart activity appears with different amplitude/shape per lead. This
project uses **lead II** (RA → LL), the classic monitoring lead with the
tallest R waves, matching how the MLII signal of MIT-BIH was chosen.

## Back-panel connections (what leaves the machine)

| Port | Use in this project |
|---|---|
| **LAN (Ethernet)** | Main data path: machine ↔ PC running BMS-Plus / EKG Viewer (set IPs via Device Setup → Network Setup on the machine). Exports land on the PC → classified by `tools/watch_folder.py`. |
| **RS-232C serial** | Byte-level stream for protocol discovery: `tools/serial_capture.py` logs everything the machine sends. Protocol not publicly documented (Bionet support request pending). |
| **USB / printer** | Printouts and file export; not used by the pipeline. |

Live-data paths in detail: [`data-collection/README.md`](data-collection/README.md) · [`../project-guides/20-how-to-test-models-live-with-ecg-uploads.md`](../project-guides/20-how-to-test-models-live-with-ecg-uploads.md).

## Data formats out of the machine

| Format | Pipeline support |
|---|---|
| CSV (time, mV) via BMS-Plus export | Direct input supported in classifier |
| WAV | Direct input supported |
| SCP-ECG | Detected and identified; full binary decoding will be implemented once clinical `.scp` samples are acquired |
| PDF printout / paper | Reference visual printout only |

## Photos

| File | Shows |
|---|---|
| `images/machine_quick_guide_card.jpg` | The lab unit with its quick-guide card: limb-electrode placement (RA/LA/RL/LL), chest V1–V6 diagram, AUTO recording flow — screen showing a **Lead Fault** warning (electrode contact issue, see troubleshooting below) |
| `images/machine_photo_2.jpg` | Lab machine — update this caption after reviewing |
| `images/machine_photo_3.jpg` | Lab machine — update this caption after reviewing |

## Operational Troubleshooting & Considerations

If a **Lead Fault**, noisy baseline, or network transfer failure is observed during lab sessions, the following factors should be examined:

- **"Lead Fault" on screen:** Indicates an electrode is detached, dry, or poorly positioned; the contact site should be cleaned, fresh gel applied, and cable snaps verified.
- **Flat or noisy trace:** Skin impedance, patient motion, and lead wire tension should be checked prior to repeating AUTO acquisition.
- **Network transfer failure:** Machine IP and host PC IP must reside in the same subnet, and the BMS-Plus device entry must match the machine network settings.

## Role in the Thesis

1. **External Clinical Validation (Upcoming Phase):** Exported Lead-II recordings will be used in upcoming sessions to evaluate deployed model generalization under distinct clinical amplifiers, electrodes, and subjects.
2. **Gold-Standard Reference:** Clinician-reviewed CardioTouch 3000 recordings will serve as the reference benchmark alongside wearable rig outputs for the same subject.
3. **Reference Source Role:** Model inference targets the ESP32-S3 wearable; the CardioTouch 3000 serves strictly as the clinical data acquisition and validation reference.
