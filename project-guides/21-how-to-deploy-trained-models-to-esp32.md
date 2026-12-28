# Post-Training Workflow: From Optimization to ESP32-S3 Deployment

*Technical workflow covering optimization, verification, and hardware deployment to ESP32-S3 after completing `float32` model (`beat`, `beat7`, and `rhythm`) training on a local workstation or Google Colab GPU.*

---

## Core Operational Workflow

Models are never trained directly on the ESP32-S3 microcontroller, nor are full-precision `.keras` (`float32`) models executed directly on the target board. First, a `float32` model is trained on a **local workstation or Google Colab GPU**, compressed and verified into **Full-INT8 (`int8.tflite`)** or a **C-array**, and finally flashed into the firmware as a C hexadecimal header:

`Training (float32 .keras)` → `INT8 Quantization (.tflite)` → `Accuracy & Robustness Verification` → `TFLM RAM/Operator Check` → `C Header Export (model.h)` → `ESP32-S3 Firmware Flash & On-Board Benchmark`

---

## Step-by-Step Technical Procedure

### Step 1: Optimization and Full-INT8 Quantization (`float32` → `int8.tflite`)

- **Objective:** Convert large `.keras` (`~113 KB+` float32) and `float32.tflite` models into compact `int8.tflite` models (e.g., `23.5 KB` for Model `6`, `22.4 KB` for Model `7`) via **Post-Training Full-Integer Quantization (INT8)** to reduce flash memory footprint and inference latency while executing on integer kernels on the ESP32.
- **Calibration Rule:** **`4,000` stratified calibration beats** (`CALIBRATION_BEATS = 4000` in `src/models/train_common_nn.py`; earlier v1/baseline runs used `2,000`) from the training set are used (keeping minority classes bounded; applicable across all three tasks: `beat`, `beat7`, and `rhythm`).
- **Execution:**
  - `src/models/train_common_nn.py` automatically generates `model.keras`, `float32.tflite`, and `int8.tflite` upon completing training.
  - If INT8 quantization has not been generated for a model retrieved from Google Colab, local INT8 conversion and timing benchmarks should be executed; accordingly, the following commands are provided:
    ```bash
    tools/colab_takeback.sh
    # Or directly for specific models:
    .venv/bin/python -I src/models/train_common_nn.py --task <beat|beat7|rhythm> --quantize --bench --models <model_keys>
    ```

### Step 2: Post-Quantization Accuracy and Robustness Verification (`Before vs After`)

- **Objective:** Confirm that Full-INT8 compression has not degraded the model's `Macro-F1` or per-class accuracy (`S` / `V`) (for example, `Depthwise` layers can occasionally be sensitive to PTQ).
- **Commands:**
  ```bash
  .venv/bin/python -I src/evaluation/noise_robustness.py
  .venv/bin/python -I src/evaluation/noise_robustness.py --tag aug
  .venv/bin/python -I src/evaluation/test_c_by_database.py
  .venv/bin/python -I src/evaluation/test_c_by_database.py --tag aug
  .venv/bin/python -I src/evaluation/common_report.py
  ```
- **Decision Criteria:** `Macro-F1` between `float32` (`before`) and `INT8` (`after`) must remain nearly identical on the `test A–D` sets, and performance under noise and inverted polarity in the `--augment all,shift` run must remain stable (`firmware_parity.py` also confirms offline vs. causal-biquad + rolling-Z-score parity).

### Step 3: TFLite Micro (TFLM) Operator and Memory Arena Verification

- **Objective:** Verify that all operators in the generated `int8.tflite` file on disk are supported by the ESP32 `TensorFlowLite_ESP32` library and that the runtime activation buffer fits within the permitted SRAM limit.
- **Commands:**
  ```bash
  tools/tflm_build.sh
  .venv/bin/python src/evaluation/tflm_arena.py --binary <path> --version <commit>
  ```
- **Limits & Dual-Model Memory Budget:** A single `~22–24 KB` INT8 model's `arena` (e.g., `13.2 KB` for Model `6`, `17.1 KB` for Model `7`, `19.3 KB` for Model `8`) fits comfortably inside `kTensorArenaSize = 48 * 1024` (`48 KB`) in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) and inside the `3 MB Huge APP` Flash partition (`2-MCU` at `3.07 MB` plain, locally verified, requires a custom `16 MB` partition). If `beat7` and `4-Class Rhythm` (`--task rhythm`) are executed concurrently alongside Wi-Fi and WebServer, careful attention must be paid to SRAM limits; accordingly, a single `~48 KB` `tensor_arena` should be shared sequentially, or the second interpreter's arena and ring buffers should be allocated in `N16R8`'s `8 MB Octal PSRAM`.

### Step 4: Conversion to C Header Array (`model.h`)

- **Objective:** Arduino / C++ firmware does not read `.tflite` binary files directly; therefore, the `int8.tflite` file is converted into a C header containing a byte array (`const unsigned char cardioedge_model_data[]` and `cardioedge_model_len`).
- **Command:**
  ```bash
  .venv/bin/python deploy/tflite/export_model_header.py --model models/trained_models/deploy/<model>/int8.tflite
  ```
- **Output:** The script automatically updates the [model.h](../deploy/esp32/CardioEdgeAI/model.h) file.

### Step 5: Firmware Integration and Flashing (Upload) to ESP32-S3 Board

- **Firmware Integration ([CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)):**
  - Along with integrating the updated `model.h`, the `0.5–40 Hz` biquad filter combined with the **`50 Hz` notch** (`g_notch`) filter and `10 s` rolling Z-score (`kZscoreBufferSec = 10`) should remain enabled; accordingly, these causal DSP blocks are already implemented in the sketch.
  - Integration of the **`SQI Gate`**, **`Rate & HRV Engine`**, **Multi-Beat Pattern Rules** (`VT, Bigeminy, Pause, SVT`), `4-Class Rhythm` (`--task rhythm`) / `beat7` (`N, L, R, S, V, F, Q`), OLED display, and Web Dashboard firmware modules will be completed in upcoming phases.
- **Board Upload:** The compiled firmware should be flashed onto the ESP32-S3 DevKitC board (configured with `GPIO4` or the designated sensor interface) via Arduino IDE or PlatformIO.

### Step 6: On-Board Hardware and Lab Validation

- **Device Benchmarking:** Per-beat/per-window **Inference Latency (`ms`)**, actual **RAM / Flash Footprint (`KB`)**, and active **Power Consumption (`mW`)** should be measured on physical ESP32-S3 hardware during hardware bring-up.
- **Clinical Validation:** Offline (`src/evaluation/live_analyze.py`) and live device `BPM`, `Beat` (`beat`/`beat7`), `Rhythm` (`6` classes), and pattern outputs will be compared against recordings collected from the `Bionet CardioTouch 3000` in the lab in upcoming phases.

---

## Exceptions for Special Models

| Type | Deployment Method |
|---|---|
| **Rule-Based Modules (`SQI Gate`, `Rate & HRV Engine`)** | No training, quantization, or `model.h` required; added directly as C++ logic in `CardioEdgeAI.ino` after offline verification. |
| **Classical C-Port (`1` LogReg, `4l` Linear SVM, `2-MCU` RF)** | Instead of `.tflite`, `int8` weight/threshold arrays (from the numpy port in `train_common_classical.py`) are used directly as C functions in the firmware. |
