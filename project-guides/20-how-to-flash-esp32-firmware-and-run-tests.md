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

### 1.2 Modules to Add in Future Firmware Updates for the Complete Device

The current [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) is built as a basic serial inference prototype. For a complete portable device, the following modules should be added to the sketch subsequently:

1. **`AD8232 LO+` / `LO-` and SQI Gate:** Skip inference and display a warning if electrodes detach or the signal saturates.
2. **Rate & HRV Engine:** Compute real-time BPM to flag Bradycardia (`< 60 BPM`) and Tachycardia (`> 100 BPM`).
3. **OLED Display, Buzzer, and Push Button:** Show live waveform/BPM/status on the OLED and sound alerts on abnormal beats.
4. **Battery % Monitoring:** Compute battery charge percentage via a voltage divider from the `3.7V LiPo + TP4056 + MT3608 5V Boost` supply.
5. **Wi-Fi AP / WebSocket:** Stream live data to the web dashboard (`website/`).
6. **7-Class Beat (`beat7`), 6-Class Rhythm (`rhythm`), and Pattern Rules:** Integrate `LBBB/RBBB/F/Q`, `AFib/AFL/Brady/Tachy/Other`, and `VT`, `Bigeminy`, `Sinus Pause` logic into the firmware.

---

## 2. Placing an Optimized Model in the Firmware (`model.h`)

Currently, [deploy/esp32/CardioEdgeAI/model.h](../deploy/esp32/CardioEdgeAI/model.h) already includes [plain_6_model.h](../models/optimized_models/headers/plain_6_model.h) (`24,096 bytes`, `23.5 KB`). All optimized header files—such as [plain_6_model.h](../models/optimized_models/headers/plain_6_model.h) (`24,096 bytes`) and [plain_7_model.h](../models/optimized_models/headers/plain_7_model.h) (`22,904 bytes`)—share the following structure:

- C array name: `cardioedge_model_data[]` (`#ifndef CARDIOEDGE_MODEL_H_`)
- Input and output tensor order (inputs are identical across `beat` / `beat7` / `rhythm` models):
  - `input(0)`: `window_int8` — `[1, 360, 1]` (`int8`)
  - `input(1)`: `rr_int8` — `[1, 4]` (`int8`)
  - `output(0)`: `Identity_int8` — `[1, 3]` (`beat`: `N/S/V`), `[1, 7]` (`beat7`: `N/L/R/S/V/F/Q`), or `[1, 6]` (`rhythm`)

These are directly compatible with the current 3-class `beat` tensor order in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L99-L102) (when using `beat7` or `rhythm`, the output class count and label array in the sketch must be updated accordingly).

### Command to Copy a New Model

For example, to use model `6` (`plain_6_model.h`) or any other tagged header:

```bash
cd CardioEdgeAI
cp models/optimized_models/headers/plain_6_model.h deploy/esp32/CardioEdgeAI/model.h
```

*(To use model `7`, copy `plain_7_model.h` instead of `plain_6_model.h`.)*

### (Optional) Desktop C++ Syntax Verification

Before flashing in Arduino IDE, you can verify that there are no C++ compilation errors in the header or sketch using [tools/ino_syntax_check.sh](../tools/ino_syntax_check.sh) (this requires having cloned the TFLite Micro source beforehand using `tools/tflm_build.sh`):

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
| `3.3V` | `3V3` | Sensor power supply (**never connect to `5V`**) |
| `GND` | `GND` | Common ground |
| `OUTPUT` | `GPIO 4` | Analog ECG output (`kAdcPin = 4` in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L39)) |
| `LO+` | *(Unconnected — `GPIO 5` or assigned GPIO in future update)* | Lead-off (+) status pin |
| `LO-` | *(Unconnected — `GPIO 6` or assigned GPIO in future update)* | Lead-off (-) status pin |
| `SDN` | Unconnected (or `3V3`) | Shutdown control (chip stays active when left unconnected) |

### 3.3 Body Electrode Placement (Modified Lead II Configuration)

| Lead | Location | Placement Guidelines |
| :--- | :--- | :--- |
| **RA (Right Arm)** | Just below the right shoulder / right collarbone | Clean the skin and attach the negative electrode pad |
| **LA (Left Arm)** | Near the lower left ribs (V5 position / below left chest) | Attach the positive pad aligned with the `MLII / Lead II` axis of the common dataset |
| **RL (Right Leg)** | Lower right ribs / right side of the abdomen | Reference/ground electrode |

- To minimize muscle noise (`EMG`) and baseline wander in the signal, wipe the skin with an alcohol swab or dry cloth before applying electrodes, and remain seated or lying still during recording.

### 3.4 ⚠️ Electrical Safety Precautions (Mandatory)

1. This is a **research prototype**—do not use it as a clinical or medical diagnostic device.
2. While electrodes are attached to the human body, **never power the ESP32 from a mains/AC wall charger or an AC-connected computer**.
3. When testing over USB Serial, **unplug the laptop's AC adapter and run solely on its internal battery**, or power the device using completely isolated **battery power**.

---

## 4. Firmware Compilation, Flashing, and Testing (Arduino IDE or PlatformIO / CLI)

Any of **Arduino IDE**, **PlatformIO (VS Code Extension)**, or **`arduino-cli`** can be used to upload the firmware:

### 4.1 Option A — Arduino IDE 2.x

1. **Install ESP32 Board Package:**
   - Open `Tools → Board → Boards Manager...`.
   - Search for `esp32` and install **`esp32` by Espressif Systems**.
2. **Install TFLite Micro Library:**
   - Open `Sketch → Include Library → Manage Libraries...`.
   - Search for **`TensorFlowLite_ESP32`** and install it.
3. **Open Sketch and Select Board:**
   - Open `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino` via `File → Open` (`model.h` in the same directory will be included automatically).
   - Under `Tools → Board`, select **`ESP32S3 Dev Module`** (or your specific ESP32-S3 board), and select the correct USB port under `Tools → Port`.
4. **Upload:**
   - Click the **Upload** button to flash the firmware. (If flashing does not begin, hold the `BOOT` button on the ESP32-S3 board, press `RST/EN` once, and then click Upload.)

### 4.2 Option B — PlatformIO (VS Code Extension — Without Arduino IDE)

To build, flash, and monitor via Serial directly inside VS Code:

1. Install the **PlatformIO IDE** extension in VS Code.
2. Use the following `platformio.ini` configuration for the project:
   ```ini
   [env:esp32-s3]
   platform = espressif32
   board = esp32-s3-devkitc-1
   framework = arduino
   monitor_speed = 115200
   lib_deps =
     TensorFlowLite_ESP32
   ```
3. Place `CardioEdgeAI.ino` (or as `main.cpp` with `#include <Arduino.h>`) and `model.h` in the `src/` folder, then use **Build (✓)**, **Upload (→)**, and **Serial Monitor (🔌)** from the VS Code bottom status bar, or run `pio run -t upload && pio device monitor` in the terminal.

### 4.3 Option C — `arduino-cli` (From Terminal, Without GUI)

```bash
arduino-cli core update-index
arduino-cli core install esp32:esp32
arduino-cli lib install "TensorFlowLite_ESP32"
arduino-cli compile --fqbn esp32:esp32:esp32s3 deploy/esp32/CardioEdgeAI
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3 deploy/esp32/CardioEdgeAI
```

*(For maximum production speed and SIMD vector optimizations, the `.ino` sketch can be ported to Espressif's official **`ESP-IDF`** in the future.)*

### 4.4 Testing and Verification on Serial Monitor

1. Open the **Serial Monitor** in Arduino IDE / PlatformIO (or run `.venv/bin/python -m serial.tools.miniterm /dev/ttyACM0 115200`) and set the baud rate to **`115200`**.
2. Upon board reset, the following line will be printed:
   ```text
   CardioEdgeAI ready. Classes: 0=N 1=S 2=V
   ```
3. Sampling runs at an exact **`360 Hz`** via `micros()` (`kSampleIntervalUs = 2778 us`), keeping the `1.0 s` window and `50 Hz` biquad notch aligned. During the first **`5 seconds`** (`kWarmupSamples = 1,800` samples), the rolling Z-score buffer warms up and prints `WARMUP buffering ECG...` → `WARMUP complete (5 s) — classifying beats` (while filling the full `10 s` rolling history `g_hist`).
4. After warm-up, each detected heartbeat outputs in the following format (or `SIGNAL_POOR clipped=...` / `SIGNAL_POOR flat_or_leadoff` if >10% of the window saturates the 12-bit ADC rails or variance collapses):
   ```text
   BEAT N conf=0.95 rr_pre=0.78s rr_post=0.80s
   ```
   - `N` = Normal, `S` = Supraventricular (PAC/SVEB), `V` = Ventricular (PVC/VEB)
   - `conf` = Softmax probability confidence (`0.00` – `1.00`)
   - `rr_pre`, `rr_post` = Preceding and subsequent RR intervals (in seconds)

---

## 5. Common Hardware Testing Issues and Troubleshooting

| Issue | Probable Cause | Solution |
| :--- | :--- | :--- |
| **`BEAT` not printing or printing erratically** | Loose electrodes or loose `GPIO4` connection | Replace `RA/LA/RL` pads; verify `AD8232 OUTPUT -> GPIO4` and `3.3V/GND` |
| **`SIGNAL_POOR` (`clipped` or `flat_or_leadoff`)** | `GPIO4` ADC saturating at `0 V` / `3.3 V` or disconnected electrodes | Check electrode gel/skin contact, verify `AD8232` is powered from `3.3V`, and reduce motion |
| **Severe `50 Hz` noise** | Proximity to mains lines or body movement | Disconnect laptop charger, secure `GND` connection, remain still |
| **`Invoke` or `AllocateTensors` fails** | Insufficient `kTensorArenaSize` for new model or unsupported operator | Increase `kTensorArenaSize` in [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L43) to `64 * 1024` or `96 * 1024` and retry |
| **Flash error / port not found** | `USB CDC On Boot` or `BOOT` mode on ESP32-S3 | Set `Tools → USB CDC On Boot: Enabled` or hold `BOOT + RST` while flashing |
