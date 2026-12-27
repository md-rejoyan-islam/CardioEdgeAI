# Hardware Options and Technical Metadata Catalog for CardioEdgeAI

*Complete specifications and required metadata for all hardware categories under consideration for the project—microcontroller boards, ECG sensors (`Single-Lead` and `Dual-Lead`), display/web output, batteries, fixed/adjustable voltage regulators, and biomedical supplies (each table is ordered **from lowest to highest price**).*

---

## 1. Microcontroller and Processing Board Options (8)

| # | Board Name | Architecture & Clock | RAM / Flash | ADC & Wireless | Voltage, USB & Connectivity Metadata | Price (BDT) | IDE / Framework |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | **Raspberry Pi Pico (RP2040)** | Dual-Core ARM Cortex-M0+ (`133 MHz`) | `264 KB SRAM` / `2 MB Flash` | `12-bit ADC` (`4 ch`, `0.5 MSPS`); No Wi-Fi / BT | **Logic:** `3.3V` (Non-5V tolerant) · **VSYS:** `1.8–5.5V` · **USB:** Micro-USB · **Bus:** `2× SPI / 2× I2C` · **Active/Dormant:** `~10–30 mA` / `~180 µA` | BDT 500–950 | Pico SDK / Arduino-Pico / MicroPython (`C/C++`, `TFLM`) |
| 02 | **ESP32-WROOM-32 (38P NodeMCU)** | Dual-Core Xtensa LX6 (`240 MHz`) | `520 KB SRAM` / `4 MB Flash` | `12-bit SAR ADC` (`ADC1` safe, `ADC2` unusable when Wi-Fi is active); Built-in Wi-Fi + BT | **Logic:** `3.3V` (Non-5V tolerant) · **VIN:** `5V` (Micro-USB, `CP2102/CH340`) · **Bus:** `SPI / I2C / UART` · **Active/TX:** `~30–80 mA` / `~240 mA` | BDT 519 | Arduino IDE / PlatformIO (`C++`, `TFLite Micro`) |
| 03 | **ESP32-C3 SuperMini** | Single-Core 32-bit RISC-V (`160 MHz`) | `400 KB SRAM` / `4 MB Flash` | `12-bit SAR ADC`; Built-in Wi-Fi + BLE 5.0 | **Logic:** `3.3V` · **VIN:** `5V` · **USB:** Type-C · No AI vector extensions (Single-Core) | BDT 520–539 | Arduino IDE / ESP-IDF (`C++`, `TFLite Micro`) |
| 04 | **STM32F411 (Black Pill)** | Single-Core ARM Cortex-M4F (`100 MHz`, FPU) | `128 KB SRAM` / `512 KB Flash` | `12-bit ADC` (`16 ch`, `2.4 MSPS`, free from radio noise); No Wi-Fi / BT | **Logic:** `3.3V` (Most digital pins 5V-tolerant, but ADC pins `3.3V Max`) · **USB:** Type-C DFU · **Bus:** `5× SPI / 3× I2C` · **Idle/Stop:** `~15–25 mA` / `~42 µA` | BDT 710 | STM32CubeIDE / Arduino (`C/C++`, `STM32Cube.AI` / `TFLM`) |
| 05 | **ESP32-S3 (N16R8 / N8 DevKit)** | Dual-Core Xtensa LX7 (`240 MHz` + AI Vector) | `512 KB SRAM + 8 MB PSRAM` / `16 MB Flash` *(N8: `8 MB Flash`, no PSRAM)* | `12-bit ADC` (`20 ch`, `ADC1` safe); Built-in Wi-Fi + BLE 5.0 | **Logic:** `3.3V` (Non-5V tolerant) · **VIN:** `5V` (Dual USB Type-C: `CH343` UART + Native OTG) · **Bus:** `SPI / I2C / UART` · **Active/TX:** `~30–60 mA` / `~240–350 mA` | BDT 940–945 | Arduino IDE / PlatformIO / ESP-IDF (`C++`, `TFLM` / `ESP-DL`) |
| 06 | **Raspberry Pi Pico W** | Dual-Core ARM Cortex-M0+ (`133 MHz`) | `264 KB SRAM` / `2 MB Flash` | `12-bit ADC` (`0.5 MSPS`); Built-in Wi-Fi (`802.11n`) + BLE 5.2 (`CYW43439`) | **Logic:** `3.3V` (Non-5V tolerant) · **VSYS:** `1.8–5.5V` · **USB:** Micro-USB · **Bus:** `2× SPI / 2× I2C` | BDT 1,400–1,550 | Pico SDK / Arduino-Pico (`C/C++`, `TFLM`) |
| 07 | **Seeed Studio XIAO ESP32-S3** | Dual-Core Xtensa LX7 (`240 MHz` + AI Vector) | `512 KB SRAM + 8 MB PSRAM` / `8 MB Flash` | `12-bit ADC`; Built-in Wi-Fi + BLE 5.0 | **Size:** `21 × 17.5 mm` · **Logic:** `3.3V` · **Battery:** Built-in LiPo charger pads (`BAT+/BAT-`) · **USB:** Type-C | BDT 2,298–2,500 | Arduino IDE / ESP-IDF / PlatformIO (`C++`, `TFLM` / `ESP-DL`) |
| 08 | **Raspberry Pi 4 Model B** | Quad-Core ARM Cortex-A72 (`1.5 GHz`) | `2 GB – 8 GB LPDDR4` / SD Card | **No built-in ADC** (requires external `ADS1115` for analog sensors); Wi-Fi + BT | **Power:** `5V / 3A` (USB-C) · **Logic:** `3.3V GPIO` · Lab/PC-equivalent benchmarking rather than portable battery prototyping | BDT 20,000–34,500 | Linux / Python (`TFLite` / `PyTorch`) |

---

## 2. ECG Sensor Module Options (Single-Lead vs. Multi-Lead and Technical Metadata)

| # | Sensor Module | Lead Support (`Single / Multi`) | Output & ADC Type | Electrical Metadata (Supply, CMRR, Gain, Bandwidth) | Pinout, Electrodes & Additional Metadata | Price (BDT) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | **Standard AD8232 ECG Kit** | **Single-Lead (`1`-Ch)** *(Lead I or Modified Lead II)* | Analog Voltage (`OUTPUT`) — read via MCU's `12-bit ADC` | **Supply:** `2.0–3.5V` (`3.3V` standard) · **Current:** `170 µA` (`<1 µA @ SDN`) · **CMRR:** `>= 80 dB` · **Gain:** `G=100` (max `~1100`) · **Bandwidth:** `0.5–40 Hz` | **Electrodes:** `3` (`RA, LA, RL`) · **Pins:** `3.3V, GND, OUTPUT, LO+, LO-, SDN` · **Lead-Off:** Yes (`LO+/LO-`) · **Connector:** `3.5 mm` jack / header pins | BDT 750–1,315 |
| 02 | **SparkFun Original AD8232** | **Single-Lead (`1`-Ch)** *(Lead I or Modified Lead II)* | Analog Voltage (`OUTPUT`) — read via MCU's `12-bit ADC` | **Supply:** `3.3V` · **Current:** `170 µA` · **CMRR:** `>= 80 dB` · **Filter:** Built-in `0.5–40 Hz` 2-pole precision filter | **Electrodes:** `3` (`RA, LA, RL`) · **Pins:** `3.3V, GND, OUTPUT, LO+, LO-, SDN` · **Lead-Off:** Yes · **Connector:** Original `3.5 mm` TRS jack (low-drift) | BDT 2,180 |
| 03 | **DFRobot Gravity ECG Sensor** | **Single-Lead (`1`-Ch)** *(Lead I or Modified Lead II)* | Analog Voltage — read via MCU's `12-bit ADC` | **Supply:** `3.3V–6.0V` (safe to operate at `3.3V` on ESP32) · **CMRR:** `>= 80 dB` · Improved PCB shielding and ground plane | **Electrodes:** `3` (`RA, LA, RL`) · **Connector:** Gravity `3`-pin plug-and-play (`+, -, Analog`) and `3.5 mm` jack | BDT 3,900 |
| 04 | **MAX30003 ECG Breakout** | **Single-Lead (`1`-Ch)** *(Low-noise wearable)* | Digital **`SPI`** (on-chip **`18-bit ADC`** + `32-word FIFO`) | **Supply:** `1.8V / 3.3V` · **Power:** `85 µW` · **HPF:** Programmable `0.05 / 0.5 Hz` (preserves ST-segment) · **SPS:** `128–512 SPS` | **Electrodes:** Only **`2`** (`ECG_P, ECG_N`; no `RL` drive required) · **Pins:** `CS, SCLK, MOSI, MISO, INTB` · **Hardware R-Detector:** On-chip Pan-Tompkins + Lead-on/off | BDT 4,000–5,500 *(imported)* |
| 05 | **ADS1292R ECG Module** | **Dual-Lead / `2`-Channel Multi-Lead** *(2 ECG leads, or 1 ECG + 1 Respiration)* | Digital **`SPI`** (on-chip **`24-bit Sigma-Delta ADC`**) | **Supply:** `3.3V` · **PGA Gain:** `1–12` programmable · **Data Rate:** `125–8000 SPS` · Clinical-grade 24-bit resolution | **Electrodes:** `3–4` (2-channel input + `RLD`) · **Pins:** `DRDY, CS, SCLK, DIN, DOUT, START, RESET` · **Extra:** Impedance Pneumography (respiration rate) | BDT 4,500–6,000 *(imported)* |

*(Note: Full **12-Lead** ECG hardware requires cascading `8`-channel `ADS1298` or `ADS1293` chips—among the 5 modules above, the first 4 are **Single-Lead** and the `ADS1292R` is **2-Channel / Dual-Lead**.)*

---

## 3. Display and Visual Output Options (3)

| # | Option | Resolution & Type | Interface, Pins & Metadata | Power & Library | Price (BDT) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | **Display-less Wi-Fi Web Dashboard (`192.168.4.1`)** | Responsive HD screen on phone/laptop | **Hardware Pins:** `0` · **Protocol:** Built-in `Wi-Fi SoftAP + HTTP / WebSocket` | **Extra Hardware Cost:** `BDT 0` · Browser-based waveform, BPM, and report download | BDT 0 |
| 02 | **0.96" or 1.3" I2C OLED (`SSD1306 / SH1106`)** | `128 × 64 px`, monochrome (white/blue) | **Bus:** `I2C` (`4`-pin: `VCC, GND, SDA, SCL`) · **Address:** `0x3C` (sometimes `0x3D`) | **Voltage:** `3.3V` · **Current:** `~15–20 mA` · **Library:** `Adafruit_SSD1306` / `U8g2` | BDT 250–450 |
| 03 | **1.8" or 2.4" TFT SPI Color (`ST7735 / ILI9341`)** | `128 × 160` or `240 × 320 px`, full-color | **Bus:** `SPI` (`8`-pin: `VCC, GND, CS, DC, RST, MOSI, SCLK, LED`) | **Voltage:** `3.3V` · **Current:** `~40–80 mA` · **Library:** `TFT_eSPI` / `Adafruit_ST7735` / `ILI9341` | BDT 450–850 |

---

## 4. Battery and Voltage Regulation (`Fixed` vs. `Adjustable`) Components

### 4.1 Voltage Regulation and Stabilization Components

Four distinct component classes are available within the project to maintain fixed, stable supply rails:

| # | Voltage Component | Conversion (`Input -> Output`) | Fixed or Tuning Required? | Technical Metadata & Role | Price (BDT) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | **External Fixed `3.3V` LDO Regulator (`AMS1117-3.3` / `MCP1700-3.3` / `HT7333`)** | `5.0V` (or `4.2V`) → **`Fixed 3.30V`** | **True Fixed** *(stable `3.30V` without any tuning)* | **Why useful separately:** Isolates the ECG sensor (`AD8232`) from switching noise of the board's own LDO or `MT3608` boost converter to deliver ultra-low-noise **`3.3V`** (`HT7333` / `MCP1700` provide ultra-low quiescent current and low noise) | BDT 10–30 |
| 02 | **TP4056 Type-C Charger (`DW01A + FS8205A`)** | `5V USB` → **`Fixed 4.20V ±1%`** | **True Fixed** (for battery charging) | **Current:** `1A` default (`Rprog = 1.2 kΩ`) · Auto-cutoff, over-discharge (`~2.4V`), and short-circuit protection | BDT 32–40 |
| 03 | **Fixed 5V Step-Up Boost Module (`CE8301` / `5V Fixed Boost`)** | `0.9V–4.5V` → **`5.0V` Pre-Fixed** | **True Fixed** *(no potentiometer; outputs `5.0V` without separate tuning)* | Eliminates risk of accidental over-voltage (`>5.5V`); typically delivers up to `~500 mA – 600 mA` (if selected, sufficient current rating for ESP32 Wi-Fi TX peaks must be verified) | BDT 40–80 |
| 04 | **MT3608 DC-DC Step-Up Boost** | `2V–24V` → `Fixed 5.00V` *(after tuning)* | **Adjustable** *(requires initial trimpot calibration with a multimeter to fix output at `5.00V`)* | **Freq:** `1.2 MHz` · **Max Current:** `2A` · **Efficiency:** `~93%` · Adding a `100 µF` capacitor at the output reduces ripple | BDT 55–89 |
| — | **ESP32/MCU Onboard LDO Regulator** | `5.0V (VIN)` → **`Fixed 3.30V`** | **True Fixed** (built into the board) | When supplied with `5V` input, the board internally generates a fixed `3.3V` for internal circuits and the `3V3` pin | Built-in |

### 4.2 Rechargeable Batteries, Switch, and Monitoring Components

| # | Part | Metadata (Voltage, Capacity, Connector) | Price (BDT) | Role |
| :--- | :--- | :--- | :--- | :--- |
| 05 | **Battery % Voltage Divider** | **Two `100 kΩ` (`1%` tolerance preferred) resistors + one `0.1 µF` ceramic capacitor** | ~BDT 10 | Halves the `4.2V` maximum voltage (`2.1V`) to safely read battery charge % on the MCU's `3.3V ADC1` pin |
| 06 | **SPDT Slide / Toggle Switch** | `3-Pin Mini Switch`, rated `50V/0.5A` or `250V/3A` | BDT 10–20 | Keeps circuit quiescent current drain at zero when not in use |
| 07 | **3.7V 1500mAh LiPo Battery** *(Option A)* | **Chemistry:** LiPo `1S` · **Voltage:** `3.7V` Nominal (`4.2V` Max, `3.0V` Cutoff) · **Energy:** `~5.55 Wh` · **Plug:** `JST-PH 2-Pin` | BDT 696–820 | Lightweight and slim wearable power supply |
| 08 | **18650 Panasonic 3300mAh + Cell Holder** *(Option B)* | **Chemistry:** Li-ion `1S` (`3.7V`) · **Energy:** `~12.2 Wh` · **Holder:** `18650 1-Slot Holder` (`~BDT 30–50`) | BDT 696–820 | Long-lasting lab testing and battery replacement without soldering |

---

## 5. Biomedical, Alert, Control, and Lab Prototyping Supplies *(Set Total: BDT 1,130–1,690)*

| # | Item | Category | Specifications & Metadata | Price (BDT) | Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | **Active Buzzer (`3.3V / 5V`) + NPN Driver** | Alert | 1 buzzer (`~20–30 mA`, `2.7 kHz` fixed tone) + `2N2222`/`S8050` NPN transistor + `1 kΩ` base resistor (+ `1N4148` flyback diode if magnetic) | BDT 25–40 | Safe audio warning on arrhythmia without stressing `GPIO 15` |
| 02 | **Tactile Push Button & Filter Capacitors** | Control & Filter | 2 buttons (`6×6 mm`) + 2 `100 µF (16V/25V)` electrolytic + `0.1 µF (104)` ceramic capacitors | BDT 20–30 | Screen/session switching and high/low-frequency power-line noise filtering |
| 03 | **Alcohol Prep Pads / Cotton** | Biomedical | 1 box/bottle (`70%` Isopropyl Alcohol) | BDT 50–100 | Wiping skin sweat and oil to reduce Baseline Wander and motion noise |
| 04 | **Jumper Wires** | Prototyping | 40+ pcs (`M-to-M` and `M-to-F`, `22–26 AWG` Dupont) | BDT 120–150 | Color-coded connections between sensor, board, display, and power modules |
| 05 | **Breadboard** | Prototyping | 1 pc (`830-pin` or `400-pin`, solderless, `0.1" / 2.54 mm` pitch) | BDT 120–180 | Rapid connection testing and debugging prior to soldering |
| 06 | **Disposable ECG Electrodes** | Biomedical | 50 pcs, `Ag/AgCl` wet-gel pads (`3M / Skintact`), standard **`4 mm` button snap** (matches AD8232 leads) | BDT 250–350 | Acquiring clean ECG signals with low skin impedance |
| 07 | **Digital Multimeter** | Calibration | 1 pc (`DC Voltage ±0.5%`, `Continuity Buzzer`, `Current`) | BDT 250–400 | Setting `MT3608` to exact `5.00V`, checking lead continuity and short circuits |
| 08 | **Soldering Iron, Lead & Veroboard** | Permanent Assembly | `60W` Iron, `60/40` Rosin-core Solder Lead, and Dot Veroboard | BDT 300–450 | Building a permanent portable circuit by eliminating loose breadboard wire noise |
| 09 | **Cable & Enclosure** | Flashing & Packaging | **Data-supported USB Type-C cable** (4-wire data + power; use the `CH343`/UART port on `ESP32-S3`) + Mini Project Box / 3D Enclosure + Velcro Strap | *(Additional)* | Firmware flashing, serial monitor, and wearable casing |

---

## 6. General Hardware Safety and Critical Technical Precautions

1. **Wi-Fi and `ADC1` Pin Precaution:** If Wi-Fi is active on `ESP32` or `ESP32-S3`, `ADC2` channels become inoperable; therefore, the analog ECG sensor's `OUTPUT` pin and battery voltage divider must strictly be connected to **`ADC1` pins**, and care must be taken that the analog input voltage never exceeds `3.3V`.
2. **Voltage Tuning and Polarity:** If the adjustable `MT3608` boost converter is used, the output voltage must be verified at **`5.00V`** with a multimeter prior to connecting it to the board's `5V (VIN)` pin; otherwise, incorrect polarity or excessive voltage can damage the `3.3V` sensor and MCU.
3. **Electrical Safety During Human Testing:** If ECG electrodes are placed on a human subject, the circuit must never remain attached to an AC wall charger or a USB cable connected to a wall-plugged laptop; all human subject recordings must be acquired exclusively under isolated battery power.
