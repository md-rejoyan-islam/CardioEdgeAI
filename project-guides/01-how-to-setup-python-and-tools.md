# Project Environment, Dependencies & Software Setup Guide

*Complete guide for configuring the system requirements, Python virtual environment (`.venv`), `requirements.txt` packages, C++/TFLM build tools, local web server, and `ESP32-S3` firmware toolchain (Arduino IDE or PlatformIO / `arduino-cli`) required to run `CardioEdgeAI` (including `website/`) on a new computer or laptop.*

---

## 1. System & Hardware Prerequisites

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Component</th>
      <th style="text-align: left;">Required Specification / Version</th>
      <th style="text-align: left;">Operational Purpose</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>Operating System</strong></td>
      <td style="text-align: left;">Linux (Ubuntu / Debian-based recommended; current environment is Linux)</td>
      <td style="text-align: left;">Execution of <code>tools/*.sh</code> bash scripts, TFLM Makefile builds, and serial port management</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Python</strong></td>
      <td style="text-align: left;"><strong><code>Python 3.14+</code></strong> (currently <code>3.14.4</code> in <code>.venv</code>) or a TensorFlow-supported version per <code>requirements.txt</code></td>
      <td style="text-align: left;">Data conversion, model training, <code>INT8</code> quantization, and web export</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>System RAM &amp; Disk Space</strong></td>
      <td style="text-align: left;">Minimum <code>10–16 GB RAM</code> and <code>~35+ GB</code> free disk space</td>
      <td style="text-align: left;">Handling 9 raw datasets, <code>master_common.npz</code> (<code>2.7 GB</code>), and <code>validate_master.py</code> (peak <code>~6.5 GB</code> RAM)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>C/C++ &amp; Build Tools</strong></td>
      <td style="text-align: left;"><code>git</code>, <code>g++</code> (C++17), <code>make</code>, <code>zip</code>, <code>unzip</code></td>
      <td style="text-align: left;">Running <code>tools/tflm_build.sh</code>, <code>tools/ino_syntax_check.sh</code>, and Colab bundle (<code>colab_bundle.sh</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Download Tools (Optional)</strong></td>
      <td style="text-align: left;"><code>aws</code> CLI, <code>huggingface_hub</code> (<code>pip</code>)</td>
      <td style="text-align: left;">Acquiring raw ECG datasets from PhysioNet S3 and Hugging Face mirrors</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Cloud GPU (Optional)</strong></td>
      <td style="text-align: left;">Google Colab (<code>T4 GPU</code>) and Google Drive (<code>~2 GB+</code> free space)</td>
      <td style="text-align: left;">Fast Neural and Classical model training instead of local laptop execution</td>
    </tr>
  </tbody>
</table>

---

## 2. Project Directory Structure (Workspace Layout)

Core project directory layout (both `launch_web.sh` and `export_web_models.py` use the `website/` folder):

```text
CardioEdgeAI/
├── project-guides/    # Step-by-step technical README and reference guides (00–26 + problems/)
├── data/              # raw/ (9 datasets), processed/ (master_common.npz, master_rhythm.npz, nstdb_*.npz), and .cache/colab/
├── src/               # Data converters, features, model architectures (beat/beat7/rhythm), and evaluation scripts
├── tools/             # Automation scripts (colab_bundle, optimize_models, launch_web, web_server, tflm_build)
├── deploy/            # esp32/CardioEdgeAI/ (firmware) and tflite/ (export_model_header.py)
├── models/            # trained_models/ (beat/beat7*), rhythm_models/ (rhythm), and optimized_models/ (.tflite, _model.h, reports)
├── tests/             # Unit and end-to-end tests (test_common_format/models/tasks, test_live_pipeline)
├── docs/              # common_results/ (tflm/filters.json), technical documents (.docx), and diagrams
├── website/           # Live ECG file analyzer (index.html) and 3-tab model lab (models.html)
└── requirements.txt   # Pinned Python package list
```

---

## 3. Python Virtual Environment & `requirements.txt` Setup

### 3.1 Core Package Installation (`CardioEdgeAI/.venv`)

The Python virtual environment should be created from the repository root and the dependencies listed in [`requirements.txt`](../requirements.txt) should be installed using the following commands:

```bash
cd CardioEdgeAI   # Project root directory (where the repository is cloned)

# 1. Create and activate the virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Upgrade pip and install pinned dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

### 3.2 Core Pinned Libraries in `requirements.txt`

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">Package &amp; Version</th>
      <th style="text-align: left;">Role in Project</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>numpy==2.5.2</code> · <code>pandas==2.3.3</code></td>
      <td style="text-align: left;"><code>.npz</code> matrix handling, memory-mapped loading, and CSV metadata analysis</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>scipy==1.18.1</code></td>
      <td style="text-align: left;"><code>resample_poly</code> resampling and Butterworth <code>0.5–40 Hz</code> bandpass filtering</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>wfdb==4.3.1</code></td>
      <td style="text-align: left;">Reading PhysioNet <code>.hea</code>, <code>.dat</code>, <code>.mat</code>, <code>.atr</code>, and <code>.qrs</code> files</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>neurokit2==0.2.13</code></td>
      <td style="text-align: left;">R-peak detection in unannotated databases (<code>khamis2016</code>, <code>neurokit</code>, <code>pantompkins1985</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>tensorflow==2.22.0</code></td>
      <td style="text-align: left;">Neural model (<code>5–10kd</code>) training, <code>Full-INT8</code> quantization, and TFLite benchmarking</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>scikit-learn==1.9.1</code></td>
      <td style="text-align: left;">Classical models (<code>1</code> LogReg, <code>2</code> RF, <code>4l/4r</code> SVM) and scoring metrics</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>matplotlib==3.11.1</code></td>
      <td style="text-align: left;">Waveform visualization and confusion matrix / response plots</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>pyserial==3.5</code> · <code>jupyterlab</code></td>
      <td style="text-align: left;">ESP32 serial monitor (<code>miniterm</code>), <code>CardioTouch 3000</code> RS-232 capture (<code>tools/serial_capture.py</code>), and notebooks</td>
    </tr>
  </tbody>
</table>

### 3.3 Additional Classical ML Packages (Outside `requirements.txt`)

To run and optimize the `XGBoost` (`3x`) and `LightGBM` (`3l`) models, these two packages must be installed separately inside `.venv`:

```bash
.venv/bin/pip install xgboost lightgbm
```

*(Currently verified versions: `xgboost==3.4.1`, `lightgbm==4.7.0`, `joblib==1.6.0`.)*

---

## 4. TFLite Micro (C++) & System Tools Setup

### 4.1 System Compiler & Archive Packages (Ubuntu / Debian)

```bash
sudo apt update
sudo apt install -y build-essential git zip unzip python3-venv python3-dev
```

### 4.2 TFLite Micro (TFLM) Local Build (for Arena & C++ Syntax Checks)

To verify the actual TFLM RAM Arena (`tflm_arena.py`) and sketch C++ compilation (`ino_syntax_check.sh`) prior to hardware deployment, the following build script should be executed once (this clones and compiles TFLite Micro inside `data/.cache/scratch/tflm/src/`):

```bash
cd CardioEdgeAI
./tools/tflm_build.sh
```

### 4.3 Shell Script Execution Permissions

```bash
chmod +x tools/*.sh
```

---

## 5. ESP32-S3 Firmware Toolchain Setup (Arduino IDE or VS Code / CLI Alternatives)

Any of the following environments can be used to compile and upload [`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) to the board:

### 5.1 Option A — Arduino IDE 2.x (Standard GUI)
1. **Arduino IDE 2.x** should be installed on the workstation.
2. **ESP32 Board Support:** Under `Tools → Board → Boards Manager...`, **`esp32` by Espressif Systems** should be installed (for `ESP32S3 Dev Module` support).
3. **TFLite Micro Library:** Under `Sketch → Include Library → Manage Libraries...`, **`TensorFlowLite_ESP32`** should be installed.

### 5.2 Option B — PlatformIO (VS Code Extension, Recommended)
To edit, build, upload, and monitor serial output directly inside VS Code without a standalone Arduino IDE installation:
1. **PlatformIO IDE** should be installed from the VS Code Extensions marketplace (or via CLI: `pip install platformio`).
2. Firmware builds and uploads are executed via `deploy/esp32/CardioEdgeAI/platformio.ini` using **`platform = espressif32 @ 6.9.0`**, `framework = arduino`, and library `TensorFlowLite_ESP32 @ 1.0.0` (`esp32s3-serial`, `esp32s3-full`, or `esp32s3-dual`).
3. **Version &amp; Windows Notes:**
   - Pin **`espressif32 @ 6.9.0`** — newer `9.x` releases drop legacy `driver/i2s.h`, which breaks `TensorFlowLite_ESP32 @ 1.0.0`.
   - `TensorFlowLite_ESP32 @ 1.0.0` requires passing `&amp;micro_error_reporter` as the 5th argument to `tflite::MicroInterpreter(...)`.
   - **Windows paths with spaces:** If `%USERPROFILE%\.platformio` contains a space, GCC 8.4.0 may fail with `CreateProcess: No such file or directory`. Create a directory junction (`mklink /J C:\pio "%USERPROFILE%\.platformio"`) and run with `PLATFORMIO_CORE_DIR=C:\pio`.
   - **Python on Windows:** Use `py -3.14` (instead of `.venv/bin/python`) when running project scripts natively on Windows PowerShell.

### 5.3 Option C — `arduino-cli` or `ESP-IDF`
- **`arduino-cli` (Lightweight Terminal Tool):** Compiles (`esp32:esp32:esp32s3`) and uploads `.ino` sketches directly from the terminal without a GUI.
- **`ESP-IDF` (Espressif Official SDK):** Ports the `.ino` sketch to pure C/C++ (`CMakeLists.txt` + `main.cpp`) to utilize the full capabilities of `ESP32-S3` AI Vector (SIMD) instructions and `FreeRTOS`.

### 5.4 Linux Serial Port Permissions & Monitor
```bash
sudo usermod -aG dialout "$USER"
```
*(If group membership is updated with this command, a session log-out and log-in is required to activate permissions on `/dev/ttyUSB*` or `/dev/ttyACM*` ports. `pyserial==3.5` and [`tools/serial_capture.py`](../tools/serial_capture.py) are already included in `.venv` for reading serial output.)*

---

## 6. Local Web Dashboard (`website/`) Setup

The web dashboard does not require separate Node.js or npm dependencies; it runs on static HTML/CSS/JS and the project's own Python analyzer server ([`tools/web_server.py`](../tools/web_server.py), which handles real-time file uploads and 3-layer inference via `POST /api/analyze`):

```bash
cd CardioEdgeAI
./tools/launch_web.sh
```

Once the server is active, `http://localhost:8080/index.html` (real ECG file upload, 3-layer arrhythmia analysis, and report download) and `http://localhost:8080/models.html` (3-tab model benchmarks, optimization, and comparison) become accessible in any standard web browser.

---

## 7. Environment Verification (Smoke Verification)

To verify that all dependencies and modules are properly configured, the following checks should be executed from the repository root:

```bash
cd CardioEdgeAI

# 1. Verify core Python and ML libraries
.venv/bin/python -c "import numpy, scipy, pandas, sklearn, tensorflow, wfdb, neurokit2, xgboost, lightgbm; print('ENV OK')"

# 2. Run dataset-free unit tests (Common Format + Models + Multi-Task beat7/rhythm)
.venv/bin/python tests/test_common_format.py
.venv/bin/python tests/test_common_models.py
.venv/bin/python tests/test_common_tasks.py
```
