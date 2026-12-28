# Model Optimization and Conversion Guide for ESP32-S3

*Technical methods and procedures for optimizing trained `float32` / `float64` models into Full-INT8 (`.tflite`), C-array (`int8`), and Arduino header (`model.h`) formats suitable for running within the constrained Flash and SRAM of the ESP32-S3 microcontroller.*

---

## 1. Technical Optimization Methods

Depending on the model type in the project, two distinct optimization strategies are applied:

### 1.1 Neural Networks (`5, 6, 7, 8, 9, 10kd` — `beat`, `beat7`, and `rhythm`) → Full-INT8 Quantization (`.tflite`)

1. **MCU-Friendly Operators and Layer Design ([candidates.py](../src/models/candidates.py)):**
   - Instead of `Conv1D`, the first convolutional layer uses **`Conv2D` with a `(1, k)` kernel** and `(batch, 1, 360, 1)` input shape because TFLite's INT8 quantizer cannot calibrate graphs starting with `Conv1D`.
   - Sequence model `9` uses an **Unrolled GRU** instead of Keras's built-in RNN loop, and model `10` uses custom **`AttentionProduct`** and **`Stack`** layers to avoid `REDUCE_PROD`.
2. **Post-Training Full-Integer Quantization ([common_bench.py](../src/evaluation/common_bench.py)):**
   - In `train_common_nn.py` and `common_bench.convert(..., int8=True)`, `tf.lite.Optimize.DEFAULT`, `TFLITE_BUILTINS_INT8`, `inference_input_type = tf.int8`, and `inference_output_type = tf.int8` are applied (`--task beat` `[1, 3]`, `--task beat7` `[1, 7]`, and `--task rhythm` `[1, 4]`).
   - Consequently, not only the weights—**inputs, weights, activations, and outputs are all converted from 32-bit float to 8-bit integer (`int8`)**. This shrinks model size by ~`4×–9×` compared to `.keras` / `float32.tflite`, reducing Model `6` to `23.5 KB` (`24,096 B`) and Model `7` to `22.4 KB` (`22,904 B`).
3. **Stratified Calibration and Input Order Alignment ([train_common_nn.py](../src/models/train_common_nn.py)):**
   - Activation ranges for every layer are calibrated using **`4,000` stratified calibration beats** (`CALIBRATION_BEATS = 4000` in `src/models/train_common_nn.py`; earlier v1/baseline runs used `2,000`) from the training set (with minority classes capped) so sensitivity to rare `S`, `V`, or `F/Q` classes is preserved.
   - Because input ordering in the TFLite graph differs from the Keras model ordering (`rr` first, `window` second), `common_bench.convert` aligns calibration samples by input tensor name.
4. **Knowledge Distillation (`10 → 10kd`):**
   - Rather than running the heavy 5-beat `Transformer (10)` directly on the MCU, knowledge is distilled from its logits (`α=0.5, τ=4.0`) into the compact `Two-Branch CNN+RR (10kd)` model and quantized down to `~23.5 KB` `INT8`.

### 1.2 Classical Models (`1, 4l, 2-MCU`) → Integer C-Port

- [train_common_classical.py](../src/models/train_common_classical.py) (`--task beat|beat7|rhythm`) quantizes the 35 tuned standardized features onto a unified **`int8` grid (`-127..127`)**:
  - **Linear (`1` Logistic Regression, `4l` Linear SVM):** `int8` weights and `int32` bias arrays (`413 B` for 3-class `beat` – `< 1 KB` flash).
  - **Random Forest MCU (`2-MCU`):** Instead of `300` trees, uses a `100`-tree depth-capped (`10 / 12 / 14`) forest with tree thresholds quantized to the `int8` grid and leaf values stored in `float16`.

---

## 2. Operational Steps (From Training to ESP32-S3)

`train_common_nn.py` generates `int8.tflite` during training itself. After training on Colab or the local computer, the following 4 steps should be performed to finalize deployment on ESP32-S3; accordingly, the corresponding scripts and tools are implemented:

### Step 1: Unpack, Optimize, and Save to `models/optimized_models/`
The `.zip` or `live-*.zip` files downloaded from Colab should be placed in `~/Downloads/` or `CardioEdgeAI/`, and the following commands should be executed:

```bash
cd CardioEdgeAI
./tools/colab_takeback.sh
# Or to optimize all existing beat/beat7/rhythm models:
.venv/bin/python -I tools/optimize_models.py
```

- If INT8 quantization was not completed on Colab for any model, `colab_takeback.sh` automatically executes `--quantize` on the local computer to generate `int8.tflite`, measures latency on the local CPU, saves optimized files and reports for both `trained_models/` and `rhythm_models/` into `CardioEdgeAI/models/optimized_models/`, and updates the website data.

### Step 2: Before vs. After Comparison and Best Edge Model Selection
In the web dashboard (`./tools/launch_web.sh` → **Optimized Models (ESP32-S3)** and **Comparison** tabs on `http://localhost:8080/models.html`) or in `models/optimized_models/reports/optimization_summary.json`, the following should be verified:
- Under **Optimization Stage = `After optimization (INT8 / C-port)`**, the model (`deploy/6`, `deploy/7`, or `aug/10kd`) delivering the highest `Macro-F1` with minimal accuracy drop relative to `float32`, higher Compression Ratio, and lower `Size`/`Latency` should be selected.

### Step 3: TFLite Micro (TFLM) Operator and RAM Arena Verification

```bash
./tools/tflm_build.sh
.venv/bin/python src/evaluation/tflm_arena.py --binary <path> --version <commit>
```

- It should be confirmed that all operators in the selected model are supported by TFLM and that the runtime activation buffer fits within `kTensorArenaSize` (`48 * 1024 = 48 KB`) in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino).

### Step 4: Embed Final `model.h` in Firmware and Flash ESP32-S3
The selected model's header (`<tag>_<key>_model.h`) should be copied from `models/optimized_models/headers/` directly to `deploy/esp32/CardioEdgeAI/model.h`, or exported with the following command:

```bash
.venv/bin/python deploy/tflite/export_model_header.py --model models/optimized_models/models/deploy/6/int8.tflite
```

*(If a different model is selected, the corresponding `models/optimized_models/models/<tag>/<model_key>/int8.tflite` path should be provided.)*

- Subsequently, [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) (with `50 Hz notch`, `SQI Gate`, and `Rate Engine`) should be compiled and uploaded to the ESP32-S3 board using Arduino IDE or PlatformIO.

---

## 3. Output File Formats and Directory Structure After Optimization

Once optimization completes, files are generated in `CardioEdgeAI/models/optimized_models/` and for the website in the following formats:

| File Format | Location & Filename | Description & Usage |
|---|---|---|
| **`.tflite`** *(Full-INT8 FlatBuffer)* | `models/optimized_models/models/<tag>/<model_key>/int8.tflite` | `int8` input/weight/activation/output binary (`~22–25 KB`) for the TensorFlow Lite Micro engine. |
| **`.h`** *(Arduino / ESP32 C Header)* | `models/optimized_models/headers/<tag>_<model_key>_model.h`<br>*(and in deploy: `deploy/esp32/CardioEdgeAI/model.h`)* | Hexadecimal byte array of `int8.tflite` (`alignas(16) const unsigned char cardioedge_model_data[]` and `cardioedge_model_len`), included directly in ESP32-S3 C++ firmware. |
| **`.json`** *(Optimization Report)* | `models/optimized_models/reports/optimization_summary.json` | Contains each model's `task` (`beat`/`beat7`/`rhythm`), Before vs. After size, Compression Ratio, Accuracy, Macro-F1 (`Δ F1`), Latency, RAM Arena, and `ESP32_READY` / `PSRAM_ONLY` / `PC_ONLY` status. |
| **Classical `int8` C-Port Metrics & `.joblib`** | `models/optimized_models/reports/optimization_summary.json` and `models/(trained\|rhythm)_models/[<tag>/]<model_key>/model[_small].joblib` | `int8` weight/threshold simulation reports and saved `.joblib` artifacts for Classical (`1, 4l, 2-MCU`) models. |
| **Web Dashboard Data (`.json` and `.js`)** | `website/data/models.json` and `website/js/models-data.js` | Automatically exported report data for rendering charts and tables on `models.html` (3-tab dashboard). |
