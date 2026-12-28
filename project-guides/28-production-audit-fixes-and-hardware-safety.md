# 28 — Production Audit Fixes, Architecture Choices & Hardware Safety

This guide documents every **software, firmware, ML pipeline, security, and clinical safety fix** applied across CardioEdgeAI after the full end-to-end engineering, scientific, clinical, and hardware audit — **what is now used, what changed, and why** — plus the remaining upgrades that require new physical hardware.

---

## 1. Firmware & Embedded Fixes (`deploy/esp32/CardioEdgeAI/`)

| Component | Before | Now (Fixed) | Why |
| :--- | :--- | :--- | :--- |
| **`platformio.ini`** | Only `16MB` / `qio_opi` / `-DBOARD_HAS_PSRAM` | Added **`esp32s3-n8`** and **`esp32s3-n8-dual`** (`8MB`, `dio_qspi`, static RAM, no PSRAM) | Prevents `ps_malloc()` returning `NULL` and halting on **`ESP32-S3-DevKitC-1-N8`** (no PSRAM). |
| **Signal Rolling Buffer (`CardioEdgeAI.ino`)** | `memmove(g_hist, ...)` 360×/sec (`~5.18 MB/s` waste) + full 3,600-sample loop on every beat + `memmove(g_seq5)` | **`O(1)` circular ring buffers** with running `double` sum/sum-of-squares (re-synced every 1,000 samples) & circular `g_seq5_head` | Eliminates CPU jitter so Core 1 keeps a rock-steady `360 Hz` (`2,778 µs`) sampling interval. |
| **Rolling Z-score Robustness** | Raw cough/motion spike inflated SD for 10 seconds | **±5σ clipped updates** to running rolling stats | Prevents a single movement spike from crushing normal QRS amplitudes for the next 10 seconds. |
| **Lead-Off Recovery** | Bare `return;` left stale biquad filter & ring state | **`resetSignalState()`** clears `g_hp`, `g_lp`, `g_notch`, z-score stats, derivative floor, and `g_seq5` on detach | Prevents false PVCs/VT bursts caused by filter ringing when electrodes reconnect. |
| **R-Peak Detector** | Fast `0.8/0.2` EMA derivative (`3.5×`) easily blinded by PVCs/tall spikes | Slower **`0.985/0.015` noise floor** + **4× spike clamping** | Keeps detection stable after tall PVCs/motion without missing the very next beat. |
| **Asystole Watchdog (`clinical_engine.h`)** | No beat = `classifyPrevBeat()` never called = **silent failure on cardiac arrest** | Independent **`checkAsystole(nowMs, 3000UL)`** called every tick | Fires `ASYSTOLE!` + buzzer if no beat arrives for `> 3.0 s` while electrodes are attached. |
| **Alarm Fatigue Fixes** | Single PVC buzzed; single `2.0 s` gap buzzed; single AFib beat buzzed | Isolated PVC = count/display only (**no buzzer**); Pause = **`> 2.5 s`**; AFib/AFL = **`≥ 6/10` persistence** + `10 s` cooldown | Eliminates constant false alarms on benign isolated beats and transient noise. |
| **Low-Confidence Abstention** | Always printed hard beat labels even at `40%` confidence | Sets `lowConf = true` (`< 0.55`) and shows **`LOW CONF`** tag | Warns the user instead of presenting overconfident guesses on noisy/out-of-distribution signals. |
| **SoftAP Security (`config_pins.h`)** | Open unencrypted Wi-Fi (`kSoftApPass = ""`) | WPA2-protected AP (`kSoftApPass = "CardioEdge2026"`) | Prevents unauthorized nearby devices from viewing live ECG telemetry. |

---

## 2. Live Web & Server Pipeline Fixes (`Phase 1`)

- **`float32.tflite` Default on Web/Server (`live_analyze.py`, `web_server.py`, `index.html`):** Avoids post-training INT8 quantization collapse on sequence/rhythm models (`rhythm_10`: `0.517 → 0.446`; `rhythm_10kd`: `0.591 → 0.222`). `INT8 — ESP32-S3 Quantized Mode` remains selectable in the UI dropdown and serves as an automatic fallback if `float32.tflite` is absent.
- **Stage-Independent Primary Model Selection:** Both `float32` and `INT8` now rank and select the **exact same model UID** (`10__aug` Beat, `rhythm_10__aug` Rhythm).
- **3-Detector R-Peak Consensus (`common.detect_peaks`):** Uses `khamis2016 + neurokit + pantompkins1985` instead of `neurokit` alone (falls back safely on edge cases). Eliminated false pause dropouts (`vfdb/614`: `85 → 0`, `incartdb/I63`: `6 → 0`, `incartdb/I69`: `1 → 0`).
- **Noise-Safe Pause & Burden-Aware Pattern Rules:** `Sinus Pause` requires `RR > 2.5 s` and inspects the gap interior for flatline, clipping, missed QRS spikes, or high-frequency VF/noise. Isolated single couplets (`36.0`) and single brief 3–4 beat NSVT runs (`58.0`) no longer override predominant AFib/PREX rhythms.
- **Sliding-Window Paroxysmal Rhythm & Multi-Label Output:** 20-beat windows (stride 10) surface paroxysmal AFib/AFL/OTHER episodes (`win_pct ≥ 20%`, `peak_prob ≥ 70%`). The UI displays **Primary finding** (using its real winning score, alongside `beat_mean_conf`), **`Also detected:` secondary chips**, and **Low-confidence warnings** (`score < 50%` or `beat_mean_conf < 65%`).
- **Physiological QRS Duration Estimator (`_estimate_qrs_ms`):** Uses local isoelectric baseline + `8%` outer crossing + multiphasic checks (`mitdb/111` LBBB: `186 ms`, `mitdb/118` RBBB: `128 ms`, `mitdb/112` normal: `100 ms`).
- **Security & Docker Hardening (`Dockerfile`, `tools/web_server.py`):** Non-root `appuser`, `HEALTHCHECK` on `/api/health`, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), extension allowlist, and per-IP rate limiting (`20` `/api/analyze` requests/min).
- **Medical Safety Disclaimer:** Prominent **Research & Screening Prototype — Not a Certified Medical Device** notice added to `website/index.html`, `wifi_dashboard.h`, and Serial startup logs.

---

## 3. Phase 2 Re-Training Pipeline Fixes (`src/` & `locally-test-all-model/`)

- **Expanded Shift Augmentation (`src/models/augment.py`):** `MAX_SHIFT_SAMPLES` increased from `6` (`±16.7 ms`) to **`20` (`±55.6 ms`)** to cover real cross-database centering offsets (`SVDB: -16`, `EDB: +16–17` samples).
- **Clean, Balanced `master_rhythm.npz` (`src/data/slim_master.py`):** Removed pure noise codes (`~`, `NOISE`, `ARTIFACT`) from `OTHER`, remapped benign sinus arrhythmia (`SA`, `SARRH`) to `SR`, and capped any single dataset at **`50%`** of a class split (cutting Chapman `AFL` dominance from `83.8%` down to `69.8%`).
- **Larger Stratified INT8 Calibration (`src/models/train_common_nn.py`):** `CALIBRATION_BEATS` raised from `2,000` to **`4,000`** for more stable PTQ scale/zero-point estimation.
- **Task-Specific Phase 2 Recipes (`locally-test-all-model/run_all_training.py` & `CardioEdgeAI_Phase2_Colab.ipynb`):**
  - `beat`: Focal loss (`γ=2.0`) + `2.0×` rare oversampling + `all,shift`
  - `beat7`: Focal loss (`γ=2.0`) + `2.5×` rare oversampling + `all,shift`
  - `rhythm`: Clean balanced `master_rhythm.npz` + `all,shift`
  - Auto-patches legacy `10kd` `teacher_predictions()` `IndexError` in Colab.

---

## 4. What Still Requires Physical Hardware / Clinical Work

These items **cannot** be solved in software alone:
1. **Hospital-grade ECG AFE:** Upgrading from `AD8232 + internal ESP32 ADC` to **`ADS1292R`** or **`MAX30003`** (SPI 24-bit sigma-delta ECG front-end) for lower noise and cleaner ST/P-wave morphology.
2. **Electrical Isolation Safety (IEC 60601-1):** Never connect a USB charger/laptop while electrodes touch human skin. Power exclusively via an **isolated LiPo battery** (or add `ISO7741` + isolated DC-DC).
3. **Offline Data Logging:** Adding a **`microSD`** SPI card module for continuous Holter recording when Wi-Fi disconnects.
4. **Prospective Human Validation:** Recording 10–20 volunteers simultaneously alongside a clinical 12-lead ECG (`Bionet CardioTouch 3000`) to measure true real-world sensitivity/specificity.
5. **Regulatory Certification:** IEC 60601-2-47 / ANSI/AAMI EC57 / FDA 510(k) or CE clearance before any diagnostic clinical use.
