# 📚 CardioEdgeAI — Step-by-Step Project Guides (`project-guides/`)

Complete end-to-end guides and technical READMEs explaining how every part of **CardioEdgeAI** works and how to run each stage — from environment setup, 9 ECG databases, and common-format processing to multi-task Colab training, INT8 ESP32-S3 optimization, hardware wiring, firmware flashing, and live web testing.

| # | Guide File | Topics Covered |
|---|---|---|
| `00` | [00.PROJECT_WORKFLOW.md](00.PROJECT_WORKFLOW.md) | End-to-end flowchart & 10-step project pipeline |
| `01` | [01.SETUP_AND_REQUIREMENTS.md](01.SETUP_AND_REQUIREMENTS.md) | Python environment, directory layout & dependencies |
| `02` | [02.DATASETS.md](02.DATASETS.md) | All 9 public ECG databases, counts & sources |
| `03` | [03.WFDB_FILE_READING_GUIDE.md](03.WFDB_FILE_READING_GUIDE.md) | Reading WFDB `.dat/.hea/.atr` & `.mat` ECG files |
| `04` | [04.HARDWARE_COMPONENTS.md](04.HARDWARE_COMPONENTS.md) | AD8232, MAX30003, ESP32-S3, power & display BOM |
| `05` | [05.ECG_LEADS_GUIDE.md](05.ECG_LEADS_GUIDE.md) | Lead selection (`MLII / Lead II / ECG1`) & electrode placement |
| `06` | [06.ARRHYTHMIA_CATEGORIES.md](06.ARRHYTHMIA_CATEGORIES.md) | 16 arrhythmia categories & single-lead feasibility |
| `07` | [07.COMMON_FORMAT.md](07.COMMON_FORMAT.md) | Signal preprocessing, `360 Hz` windows, `master_common.npz` & audit |
| `08` | [08.MODELS.md](08.MODELS.md) | 13 implemented models (`1..10kd`), complementary engines & `S1–S5` |
| `09` | [09.PROCESS_README.md](09.PROCESS_README.md) | Training process, splits, class weights & augmentation |
| `10` | [10.COLAB_TRAINING.md](10.COLAB_TRAINING.md) | Preparing bundles & training on Google Colab T4 GPU |
| `11` | [11.COLAB_SYNC_LINK.md](11.COLAB_SYNC_LINK.md) | Drive `live/` backup & syncing results back to laptop |
| `12` | [12.COLAB_NOTEBOOK_GUIDE.md](12.COLAB_NOTEBOOK_GUIDE.md) | `Train_Common_Colab.ipynb` cell-by-cell reference & toggles |
| `13` | [13.DOWNLOAD_AND_WEB_REPORT.md](13.DOWNLOAD_AND_WEB_REPORT.md) | `colab_takeback.sh`, report generation & benchmark dashboard |
| `14` | [14.ESP32_MODEL_OPTIMIZATION.md](14.ESP32_MODEL_OPTIMIZATION.md) | Full-INT8 quantization, `optimize_models.py`, TFLM arena & `_model.h` |
| `15` | [15.POST_TRAINING_DEPLOY.md](15.POST_TRAINING_DEPLOY.md) | Post-training deployment checks & firmware header selection |
| `16` | [16.ESP32_FIRMWARE_AND_HARDWARE_SETUP.md](16.ESP32_FIRMWARE_AND_HARDWARE_SETUP.md) | Arduino IDE / ESP32-S3 firmware setup & bring-up |
| `17` | [17.FULL_HARDWARE_CIRCUIT_WIRING.md](17.FULL_HARDWARE_CIRCUIT_WIRING.md) | Full battery/boost/AD8232/OLED/ESP32-S3 circuit wiring |
| `18` | [18.FULL_FIRMWARE_OLED_WEB_DASHBOARD.md](18.FULL_FIRMWARE_OLED_WEB_DASHBOARD.md) | Complete on-device OLED + Wi-Fi dashboard firmware plan |
| `19` | [19.LIVE_TESTING_GUIDE.md](19.LIVE_TESTING_GUIDE.md) | Live ECG upload testing via `website/index.html` & dataset samples |
