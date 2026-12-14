# 📚 CardioEdgeAI — Step-by-Step Project Guides (`project-guides/`)

Complete end-to-end guides and technical READMEs explaining how every part of **CardioEdgeAI** works and how to run each stage — from environment setup, 9 ECG databases, and common-format processing to multi-task Colab training, INT8 ESP32-S3 optimization, hardware wiring, firmware flashing, and live web testing.

| # | Guide File | Topics Covered |
|---|---|---|
| `00` | [00-how-the-whole-project-works.md](00-how-the-whole-project-works.md) | End-to-end flowchart & 11-step project pipeline |
| `01` | [01-how-to-setup-python-and-tools.md](01-how-to-setup-python-and-tools.md) | Python environment, directory layout & dependencies |
| `02` | [02-all-9-ecg-datasets-explained.md](02-all-9-ecg-datasets-explained.md) | All 9 public ECG databases, counts & sources |
| `03` | [03-how-to-read-raw-ecg-files-and-labels.md](03-how-to-read-raw-ecg-files-and-labels.md) | Reading WFDB `.dat/.hea/.atr` & `.mat` ECG files |
| `04` | [04-hardware-parts-sensors-and-cost-guide.md](04-hardware-parts-sensors-and-cost-guide.md) | AD8232, MAX30003, ESP32-S3, power & display BOM |
| `05` | [05-ecg-leads-and-electrode-placement-guide.md](05-ecg-leads-and-electrode-placement-guide.md) | Lead selection (`MLII / Lead II / ECG1`) & electrode placement |
| `06` | [06-arrhythmia-types-and-detection-plan.md](06-arrhythmia-types-and-detection-plan.md) | 16 arrhythmia categories & single-lead feasibility |
| `07` | [07-how-common-dataset-preprocessing-works.md](07-how-common-dataset-preprocessing-works.md) | Signal preprocessing, `360 Hz` windows, `master_common.npz` & audit |
| `08` | [08-all-models-and-architectures-compared.md](08-all-models-and-architectures-compared.md) | 13 implemented models (`1..10kd`), complementary engines & `S1–S5` |
| `09` | [09-how-training-evaluation-and-deployment-work.md](09-how-training-evaluation-and-deployment-work.md) | Training process, splits, class weights & augmentation |
| `10` | [10-how-to-train-models-on-google-colab.md](10-how-to-train-models-on-google-colab.md) | Preparing bundles & training on Google Colab T4 GPU |
| `11` | [11-how-laptop-drive-and-colab-sync-works.md](11-how-laptop-drive-and-colab-sync-works.md) | Drive `live/` backup & syncing results back to laptop |
| `12` | [12-colab-notebook-cells-and-toggles-guide.md](12-colab-notebook-cells-and-toggles-guide.md) | `Train_Common_Colab.ipynb` cell-by-cell reference & toggles |
| `13` | [13-how-to-download-results-and-view-web-reports.md](13-how-to-download-results-and-view-web-reports.md) | `colab_takeback.sh`, report generation & benchmark dashboard |
| `14` | [14-how-int8-quantization-and-esp32-headers-work.md](14-how-int8-quantization-and-esp32-headers-work.md) | Full-INT8 quantization, `optimize_models.py`, TFLM arena & `_model.h` |
| `15` | [15-how-to-deploy-trained-models-to-esp32.md](15-how-to-deploy-trained-models-to-esp32.md) | Post-training deployment checks & firmware header selection |
| `16` | [16-how-to-flash-esp32-firmware-and-run-tests.md](16-how-to-flash-esp32-firmware-and-run-tests.md) | Arduino IDE / ESP32-S3 firmware setup & bring-up |
| `17` | [17-wearable-circuit-power-and-pinout-wiring.md](17-wearable-circuit-power-and-pinout-wiring.md) | Full battery/boost/AD8232/OLED/ESP32-S3 circuit wiring |
| `18` | [18-full-device-oled-and-wifi-dashboard-plan.md](18-full-device-oled-and-wifi-dashboard-plan.md) | Complete on-device OLED + Wi-Fi dashboard firmware plan |
| `19` | [19-how-to-test-models-live-with-ecg-uploads.md](19-how-to-test-models-live-with-ecg-uploads.md) | Live ECG upload testing via `website/index.html` & dataset samples |
