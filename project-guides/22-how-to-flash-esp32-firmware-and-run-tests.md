# Complete ESP32-S3 Firmware and Hardware Setup Guide

*Step-by-step instructions covering optimized INT8 models (`models/optimized_models/headers/`), `ESP32-S3 + AD8232` hardware wiring, electrode placement, power safety, firmware building/flashing via Arduino IDE, PlatformIO (VS Code Extension), or `arduino-cli`, and real-time testing on the Serial Monitor.*

---

## 1. Ready vs. Upcoming Modules in Current Firmware

### 1.1 Already Implemented in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)

| Module | Code Configuration / Details | Status |
| :--- | :--- | :--- |
| **ADC Sampling** | `GPIO4` (`kAdcPin = 4`), `360 Hz` (`kSampleRate = 360`), `analogReadResolution(12)`, `ADC_11db` | Active |
| **Digital Filter Chain** | `0.5 Hz` High-Pass (`g_hp`) → `40 Hz` Low-Pass (`g_lp`) → **`50 Hz` Notch (`g_notch`)** | Active |
| **Rolling Normalization** | `10 seconds` (`kZscoreBufferSec = 10.0f`, `kZscoreLen = 3600`) rolling Z-score buffer (`g_hist`) | Active |
| **R-peak & Beat Window** | Derivative + adaptive threshold, `kRefractoryMs = 250`, window `144` before + `216` after = `360` samples | Active |
| **RR Feature Computation** | `rr_pre`, `rr_post`, `rr_local`, `rr_ratio` from last `6` R-peaks (`g_r_ms[6]`) (`kRrMean = 0.8f`, `kRrStd = 0.3f`) | Active |
| **TFLite Micro Inference** | `INT8` model execution (`kTensorArenaSize = 48 * 1024`), classes `0=N, 1=S, 2=V` | Active |
| **Serial Output** | Prints `BEAT <N/S/V> conf=0.xx rr_pre=0.xxs rr_post=0.xxs` per beat at `115200` baud | Active |

### 1.2 Modules to Be Integrated in Upcoming Phases for the Complete Device

The current [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) is implemented as a basic serial inference prototype. For the complete portable device, the following modules will be integrated into the firmware in upcoming phases:

1. **`AD8232 LO+` / `LO-` and SQI Gate:** Skip inference and display a warning if electrodes detach or the signal saturates.
2. **Rate & HRV Engine:** Compute real-time BPM to flag Bradycardia (`< 60 BPM`) and Tachycardia (`> 100 BPM`).
3. **OLED Display, Buzzer, and Push Button:** Show live waveform/BPM/status on the OLED and sound alerts on abnormal beats.
4. **Battery % Monitoring:** Compute battery charge percentage via a voltage divider from the `3.7V LiPo + TP4056 + MT3608 5V Boost` supply.
5. **Wi-Fi AP / WebSocket:** Stream live data to the web dashboard (`website/`).
6. **7-Class Beat (`beat7`), 4-Class Rhythm (`rhythm`), and Pattern Rules:** Integrate `LBBB/RBBB/F/Q`, `4`-class `SR/AFib/AFL/Other` (orthogonal to Brady/Tachy Rate Engine), and `VT`, `Bigeminy`, `Sinus Pause` logic into the firmware (sharing the `48 KB` `tensor_arena` or offloading to `N16R8` `8 MB PSRAM`).

---

## 2. Placing an Optimized Model in the Firmware (`model.h`)

Currently, [deploy/esp32/CardioEdgeAI/model.h](../deploy/esp32/CardioEdgeAI/model.h) already includes [plain_6_model.h](../models/optimized_models/headers/phase2_6_model.h) (`24,096 bytes`, `23.5 KB`). All optimized header files—such as [plain_6_model.h](../models/optimized_models/headers/phase2_6_model.h) (`24,096 bytes`) and [plain_7_model.h](../models/optimized_models/headers/phase2_7_model.h) (`22,904 bytes`)—share the following structure:

- C array name: `cardioedge_model_data[]` (`#ifndef CARDIOEDGE_MODEL_H_`)
- Dynamic input binding by tensor byte size and output tensor (`beat` / `beat7` / `rhythm`):
  - Because `TFLiteConverter` INT8 export swaps input indices across graphs (e.g. `plain_6_model.h` puts `rr` `[1, 4]` at `input(0)` and `window` `[1, 360, 1]` at `input(1)`), [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L99-L116) dynamically binds `sig_input` (`360` bytes, `kWindowLen`) and `rr_input` (`4` bytes) regardless of index order, and [export_model_header.py](../deploy/tflite/export_model_header.py) validates `[1,360,1]` + `[1,4]` `int8` shapes at export time.
  - `output(0)`: `Identity_int8` — `[1, 3]` (`beat`: `N/S/V`), `[1, 7]` (`beat7`: `N/L/R/S/V/F/Q`), or `[1, 4]` (`rhythm`: `SR/AFIB/AFL/OTHER`)

These are directly compatible with [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L99-L116) for 3-class `beat` models (when using `beat7` or `rhythm`, the output class count and label array in the sketch must be updated accordingly).

### RR Feature & Causal Preprocessing Parity Verification

Both [`src/models/cnn.py`](../src/models/cnn.py) and [`CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L148-L149) compute the exact same 4 RR scalars (`rr_pre`, `rr_post`, `rr_local`, `rr_ratio = (pre / local - 1.0) / 0.3` with `RR_MEAN_S = 0.8`, `RR_STD_S = 0.3`, `max_abs_diff = 0.0`). Exact offline-vs-firmware preprocessing parity (causal biquads `g_hp -> g_lp -> g_notch` + `10 s` rolling Z-score + `5 s` warm-up on `49,181` `MIT-BIH DS2` beats) can be benchmarked via:

```bash
python -I src/evaluation/firmware_parity.py --models 6,7,8
```

On `plain/int8` Model `6`, causal QRS-aligned firmware preprocessing achieves `macro-F1 = 0.7397` vs `0.7513` offline (`-0.0116`, see [firmware_parity.json](../models/optimized_models/reports/firmware_parity.json)).

### Command to Copy a New Model

For example, to apply model `6` (`plain_6_model.h`) or any other tagged header:

```bash
cd CardioEdgeAI
cp models/optimized_models/headers/phase2_6_model.h deploy/esp32/CardioEdgeAI/model.h
```

*(If model `7` is selected, `plain_7_model.h` should be copied instead of `plain_6_model.h`.)*

### (Optional) Desktop C++ Syntax Verification

Before flashing via Arduino IDE, the header and sketch should be verified for C++ compilation errors using [tools/ino_syntax_check.sh](../tools/ino_syntax_check.sh) (this requires having cloned the TFLite Micro source beforehand using `tools/tflm_build.sh`):

```bash
./tools/ino_syntax_check.sh
```

---

## 3. Hardware Components and Wiring Setup

### 3.1 Required Hardware

| Component | Function |
| :--- | :--- |
| **ESP32-S3 DevKitC** | Main MCU (`512 KB SRAM`, Wi-Fi/BLE, `3.3V` logic) |
| **AD8232 ECG Breakout** | Single-lead analog front-end (3-electrode input) |
| **Ag/AgCl Electrodes + 3-Lead Cable** | `RA`, `LA`, `RL` acquisition of ECG signal from skin |
| **Jumper Wires & Breadboard** | For initial prototype connections |
| **Portable Battery Circuit (for Live Human Testing)** | `3.7V LiPo + TP4056 Charger + MT3608 5V Boost` or isolated USB battery bank |

### 3.2 Pin Connections (`AD8232` ↔ `ESP32-S3`)

| AD8232 Pin | ESP32-S3 Pin | Notes |
| :--- | :--- | :--- |
| `3.3V` | `3V3` | Sensor power supply (if wired, it must **never be connected to `5V`**) |
| `GND` | `GND` | Common ground |
| `OUTPUT` | `GPIO 4` | Analog ECG output (`kAdcPin = 4` in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L39)) |
| `LO+` | *(Unconnected — **`GPIO 6`** in wearable assembly; `GPIO 5` is Battery ADC1)* | Lead-off (+) status pin |
| `LO-` | *(Unconnected — **`GPIO 7`** in wearable assembly)* | Lead-off (-) status pin |
| `SDN` | Unconnected (or `3V3`) | Shutdown control (chip stays active when left unconnected) |

### 3.3 Body Electrode Placement (Modified Lead II Configuration)

| Lead | Location | Placement Guidelines |
| :--- | :--- | :--- |
| **RA (Right Arm)** | Just below the right shoulder / right collarbone | The skin should be cleaned and the negative electrode pad attached |
| **LA (Left Arm)** | Near the lower left ribs (V5 position / below left chest) | The positive pad should be attached aligned with the `MLII / Lead II` axis of the common dataset |
| **RL (Right Leg)** | Lower right ribs / right side of the abdomen | Reference/ground electrode |

- If live skin recording is performed, careful attention must be paid to signal stability and posture: the skin should be wiped with an alcohol swab or dry cloth before applying electrodes, and the subject should remain seated or lying still to minimize muscle noise (`EMG`) and baseline wander.

### 3.4 Electrical Safety Precautions (Mandatory)

1. This hardware assembly is a **research prototype**; it must not be used as a clinical or medical diagnostic device.
2. If electrodes are attached to the human body, careful attention must be paid to electrical isolation: the ESP32 must **never be powered from a mains/AC wall charger or an AC-connected computer**.
3. If live testing is conducted over USB Serial, the **laptop's AC adapter must be unplugged so that it runs solely on its internal battery**, or the device must be powered exclusively using completely isolated **battery power**.

---

## 4. Firmware Compilation, Flashing, and Testing (Arduino IDE or PlatformIO / CLI)

Any of **Arduino IDE**, **PlatformIO (VS Code Extension)**, or **`arduino-cli`** can be used to upload the firmware:

### 4.1 Option A — Arduino IDE 2.x

1. **Install ESP32 Board Package:**
   - `Tools → Board → Boards Manager...` should be opened.
   - `esp32` should be searched and **`esp32` by Espressif Systems** installed.
2. **Install TFLite Micro Library:**
   - `Sketch → Include Library → Manage Libraries...` should be opened.
   - **`TensorFlowLite_ESP32`** should be searched and installed.
3. **Open Sketch and Select Board:**
   - `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino` should be opened via `File → Open` (`model.h` in the same directory is included automatically).
   - Under `Tools → Board`, **`ESP32S3 Dev Module`** (or the specific ESP32-S3 board in use) should be selected, along with the active USB port under `Tools → Port`.
4. **Upload:**
   - The **Upload** button should be selected to flash the firmware. (If flashing does not initiate, the `BOOT` button on the ESP32-S3 board should be held, `RST/EN` pressed once, and the Upload action retried.)

### 4.2 Option B — PlatformIO (VS Code Extension — Without Arduino IDE)

If building, flashing, and serial monitoring are performed directly inside VS Code:

1. The **PlatformIO IDE** extension should be installed in VS Code.
2. The following `platformio.ini` configuration should be used for the project:
   ```ini
   [env:esp32-s3]
   platform = espressif32
   board = esp32-s3-devkitc-1
   framework = arduino
   monitor_speed = 115200
   lib_deps =
     TensorFlowLite_ESP32
   ```
3. `CardioEdgeAI.ino` (or `main.cpp` with `#include <Arduino.h>`) and `model.h` should be placed in the `src/` folder, after which **Build**, **Upload**, and **Serial Monitor** from the VS Code bottom status bar can be invoked, or `pio run -t upload && pio device monitor` can be executed in the terminal.

### 4.3 Option C — `arduino-cli` (From Terminal, Without GUI)

```bash
arduino-cli core update-index
arduino-cli core install esp32:esp32
arduino-cli lib install "TensorFlowLite_ESP32"
arduino-cli compile --fqbn esp32:esp32:esp32s3 deploy/esp32/CardioEdgeAI
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3 deploy/esp32/CardioEdgeAI
```

*(For maximum production speed and SIMD vector optimizations, the `.ino` sketch can be ported to Espressif's official **`ESP-IDF`** in upcoming phases.)*

### 4.4 Testing and Verification on Serial Monitor

1. The **Serial Monitor** in Arduino IDE / PlatformIO should be opened (or `.venv/bin/python -m serial.tools.miniterm /dev/ttyACM0 115200` executed) with the baud rate set to **`115200`**.
2. Upon board reset, the following line is printed:
   ```text
   CardioEdgeAI ready. Classes: 0=N 1=S 2=V
   ```
3. Sampling runs at an exact **`360 Hz`** via `micros()` (`kSampleIntervalUs = 2778 us`), keeping the `1.0 s` window and `50 Hz` biquad notch aligned. If a recording session begins, careful attention must be paid to the initial **`5-second` warm-up window** (`kWarmupSamples = 1,800` samples): during this interval, the rolling Z-score buffer stabilizes and prints `WARMUP buffering ECG...` → `WARMUP complete (5 s) — classifying beats` (while filling the full `10 s` rolling history `g_hist`), and beats are not classified until warm-up completes.
4. After warm-up, each detected heartbeat outputs in the following format (or `SIGNAL_POOR clipped=...` / `SIGNAL_POOR flat_or_leadoff` if >10% of the window saturates the 12-bit ADC rails or variance collapses):
   ```text
   BEAT N conf=0.95 rr_pre=0.78s rr_post=0.80s
   ```
   - `N` = Normal, `S` = Supraventricular (PAC/SVEB), `V` = Ventricular (PVC/VEB)
   - `conf` = Softmax probability confidence (`0.00` – `1.00`)
   - `rr_pre`, `rr_post` = Preceding and subsequent RR intervals (in seconds)

---

## 5. Common Hardware Testing Issues and Troubleshooting

| Issue | Probable Cause | Resolution |
| :--- | :--- | :--- |
| **`BEAT` not printing or printing erratically** | Loose electrodes or loose `GPIO4` connection | `RA/LA/RL` pads should be replaced; `AD8232 OUTPUT -> GPIO4` and `3.3V/GND` connections should be verified |
| **`SIGNAL_POOR` (`clipped` or `flat_or_leadoff`)** | `GPIO4` ADC saturating at `0 V` / `3.3 V` or disconnected electrodes | Electrode gel/skin contact should be checked, `AD8232` supply at `3.3V` verified, and motion minimized |
| **Severe `50 Hz` noise** | Proximity to mains lines or body movement | Laptop charger should be disconnected, `GND` connection secured, and body movement avoided |
| **`Invoke` or `AllocateTensors` fails** | Insufficient `kTensorArenaSize` for new model or unsupported operator | `kTensorArenaSize` in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L43) should be increased to `64 * 1024` or `96 * 1024` and re-tested |
| **Flash error / port not found** | `USB CDC On Boot` or `BOOT` mode on ESP32-S3 | `Tools → USB CDC On Boot: Enabled` should be set, or `BOOT + RST` held while flashing |

> **Hardware Environment Update:** Use `-e esp32s3-n8` or `-e esp32s3-n8-dual` for **ESP32-S3-DevKitC-1-N8** (`8 MB` Flash, no PSRAM), and `-e esp32s3-full` / `-e esp32s3-dual` for **N16R8** (`16 MB` Flash, Octal PSRAM). SoftAP now uses WPA2 (`CardioEdge2026`), Asystole watchdog triggers after `3 s` with no beat, isolated PVCs no longer fire the buzzer, and lead-off resets all filter states. See [28-production-audit-fixes-and-hardware-safety.md](28-production-audit-fixes-and-hardware-safety.md).
