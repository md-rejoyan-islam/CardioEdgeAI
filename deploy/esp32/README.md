# ESP32-S3 Deployment (TFLite Micro)

## What is here

```
CardioEdgeAI/
├── CardioEdgeAI.ino     Main sketch: Core 1 360 Hz ECG/INT8 + Core 0 UI/SoftAP task
├── config_pins.h        Unified GPIO pinout (4/5/6/7/8/9/15/16/17) & feature flags
├── battery_lut.h        11-point LiPo discharge LUT (3.20-4.20 V) + EMA smoothing
├── clinical_engine.h    Layer 2 Rate Engine & Layer 3 Pattern Rules (VT/Bigeminy/Pause/SVT)
├── oled_ui.h            128x64 I2C SSD1306 2-screen UI & emergency alert banner
├── wifi_dashboard.h     SoftAP 192.168.4.1 live dashboard + CSV/JSON report download
├── platformio.ini       Build envs: esp32s3-serial, esp32s3-full & esp32s3-dual (Huge APP + PSRAM)
└── model.h              INT8 model bytes (auto-generated — do not edit by hand; --role rhythm writes rhythm_model.h)
```

## Bill of materials

| Part | Purpose |
|---|---|
| ESP32-S3 DevKitC | MCU, 512 KB SRAM, WiFi/BLE |
| AD8232 breakout | single-lead ECG analog front end (3-electrode) |
| Ag/AgCl electrodes + leads | RA / LA / RL placement |
| Jumper wires, breadboard | Prototype: `OUT -> GPIO4, 3V3, GND` (wearable: see [`project-guides/23-wearable-circuit-power-and-pinout-wiring.md`](../../project-guides/23-wearable-circuit-power-and-pinout-wiring.md): `LO+ -> GPIO6`, `LO- -> GPIO7`, `Battery ADC -> GPIO5` with 10-pt LiPo LUT, `Buzzer -> GPIO15` via `1 kΩ + 2N2222/S8050` NPN driver, and dedicated `MCP1700/HT7333` `3.3V` LDO for `AD8232`) |

## Software setup

1. Arduino IDE 2.x → Boards Manager → install **esp32 by Espressif**.
2. Library Manager → install **TensorFlowLite_ESP32**.
3. Open `CardioEdgeAI.ino`, select the **ESP32S3 Dev Module** (`N16R8` `16 MB Flash` + `8 MB PSRAM`, `Huge APP` for lightweight `~22–24 KB` INT8 models like `6`/`7`/`10kd`; `2-MCU` at `3.05–3.36 MB` exceeds `3 MB Huge APP` and needs a custom `16 MB` Flash partition), Upload.
4. Serial Monitor at 115200 — after the `5 s` rolling-buffer warm-up (`WARMUP complete (5 s)`), each detected beat prints
   `BEAT <N|S|V> conf=0.xx rr_pre=0.72s rr_post=0.98s` (clipped/saturated or flat signals report `SIGNAL_POOR` instead of a false beat verdict).

## Regenerating the model

After any retraining/quantization run:

```bash
.venv/bin/python -I tools/optimize_models.py   # packages optimized INT8 + headers under models/optimized_models/
.venv/bin/python deploy/tflite/export_model_header.py --model models/optimized_models/models/plain/6/int8.tflite
.venv/bin/python deploy/tflite/export_model_header.py --role rhythm --model models/rhythm_models/aug/9/int8.tflite
```

## Memory budget

| Item | Size |
|---|---|
| INT8 model (`model.h`, e.g. `6` / `7`) | `22.4–23.5 KB` (inside `3 MB Huge APP`) |
| Tensor arena (runtime) | `48 KB` (share one arena across `beat` + `rhythm` or use `N16R8` `8 MB PSRAM` for a second interpreter) |
| Rolling z-score buffer | 14.4 KB (10 s × 360 Hz × 4 B) |
| Total | « 512 KB ESP32-S3 SRAM |

## Pipeline parity with training

Every transform on the device mirrors `src/` exactly:
exact `360 Hz` sampling via `micros()` (`2778 us` tick, keeping the `1.0 s` window and `50 Hz` notch aligned),
`0.5–40 Hz` bandpass (`src/data/preprocess.py` biquad coefficients) + `50 Hz` mains notch,
z-score over a rolling `10 s` window (after a `5 s` warm-up + `ADC` clipping/flatline SQI guard),
`0.4 s / 0.6 s` window around the R peak,
RR features with the fixed (0.8 s, 0.3 s) normalization
(`src/models/cnn.py`), int8 input quantization using the tensor's own
scale/zero-point (same path as `src/models/quantize.py`).

One deliberate difference: the on-device R detector is a derivative +
adaptive threshold (training used gold-standard annotations). Its quality
must be evaluated separately — see `project-guides/22-how-to-flash-esp32-firmware-and-run-tests.md`.

## Operational Considerations & Safety

This firmware is an academic research prototype and must not be used as a diagnostic medical device. Whenever human skin contact is established during testing, electrode leads must pass through an isolated ECG front-end (`AD8232`), and strict battery-only power should be enforced without mains-referenced supplies or USB chargers attached. Physical hardware bring-up and on-board validation will be completed in the upcoming hardware phase.
