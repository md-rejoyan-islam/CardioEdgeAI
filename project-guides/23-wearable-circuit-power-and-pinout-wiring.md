# Complete Hardware Circuit, Power Management, and Wiring Guide

*Following the basic `AD8232 + ESP32-S3` serial connection, this guide details the full portable device power chain (`LiPo/18650 → TP4056 → SPDT Switch → MT3608 Fixed 5.00V → ESP32-S3 VIN`), battery % voltage divider, `LO+/LO-`, `I2C OLED`, `Active Buzzer`, `Push Buttons` pinout, and Veroboard + enclosure assembly instructions.*

---

## 1. Complete Power and Circuit Architecture

To deliver a stable, noise-free supply voltage to the `ESP32-S3` and the analog ECG front-end (`AD8232`) even as the portable battery voltage drops (`4.20V → 3.20V`), the power chain is structured as follows:

```text
[ 3.7V LiPo (1500mAh) / 18650 (3300mAh + Holder) ]
         │  (B+ / B-)
         ▼
[ TP4056 Type-C Module (DW01A + FS8205A Dual Protection) ]
         │  (OUT+ / OUT-)
         ├──────────────────────────────────────────────────────────────┐
         ▼                                                              ▼
[ SPDT Slide Switch ]                                       (Post-Switch BAT+)
         │                                                              │
         ▼                                                              ▼
[ MT3608 Boost Converter (Tuned: Fixed 5.00V) ]        [ Battery % Voltage Divider ]
   + Output 100 µF Electrolytic + 0.1 µF Cap           2× 100 kΩ Resistors + 0.1 µF Cap
         │  (Fixed 5.00V, ripple-free)                                  │ (0 – 2.10V max)
         ▼                                                              ▼
[ ESP32-S3 5V (VIN) & GND Pins ] ◄─────────────────────────► [ GPIO 5 (ADC1 Pin) ]
         │
         ├──► [ On-Board 3.3V Rail ] ──► I2C OLED (VCC), Active Buzzer (via NPN Driver)
         │
         └──► [ Dedicated Low-Noise 3.3V LDO (`MCP1700-3.3` / `HT7333`) + 10 µF & 0.1 µF Caps ]
                     │
                     ▼ (Isolated Analog 3.3V)
               [ AD8232 (3.3V, SDN=3.3V) ]
```

---

## 2. ESP32-S3 (`N16R8`) Complete Pin-to-Pin Connection Table

On the `ESP32-S3 (N16R8)` board, `ADC2` does not function while Wi-Fi is active, and `GPIO 26–37` are reserved for SPI Flash and Octal PSRAM. Therefore, the following **non-reserved safe pins** must be used:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">External Module / Component</th>
      <th style="text-align: left;">Module Pin</th>
      <th style="text-align: left;">ESP32-S3 Pin</th>
      <th style="text-align: left;">Technical Rationale &amp; Notes</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>MT3608 Boost Converter</strong></td>
      <td style="text-align: left;"><code>OUT+</code> (Fixed <code>5.00V</code>) / <code>OUT-</code></td>
      <td style="text-align: left;"><code>5V (VIN)</code> / <code>GND</code></td>
      <td style="text-align: left;">Parallel <code>100 µF</code> + <code>0.1 µF</code> capacitors at output reduce switching ripple</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>AD8232 ECG Sensor</strong></td>
      <td style="text-align: left;"><code>3.3V</code> / <code>GND</code> / <code>SDN</code></td>
      <td style="text-align: left;"><code>Low-Noise LDO VOUT (3.30V)</code> / <code>GND</code> / <code>LDO VOUT (3.30V)</code></td>
      <td style="text-align: left;">Feed via dedicated <code>MCP1700-3.3</code> / <code>HT7333</code> LDO (+ <code>10 µF</code> &amp; <code>0.1 µF</code> caps) to isolate ECG analog supply from Wi-Fi/boost noise; never connect to <code>5V</code>; tying <code>SDN</code> high keeps chip active</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>AD8232 Signal &amp; Lead-Off</strong></td>
      <td style="text-align: left;"><code>OUTPUT</code> / <code>LO+</code> / <code>LO-</code></td>
      <td style="text-align: left;"><code>GPIO 4</code> (<code>ADC1</code>) / <code>GPIO 6</code> / <code>GPIO 7</code></td>
      <td style="text-align: left;"><code>ADC1</code> (<code>GPIO 4</code>) remains reliable with Wi-Fi active; <code>LO+/LO-</code> detect lead detachment</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Battery % Voltage Divider</strong></td>
      <td style="text-align: left;">Divider Midpoint</td>
      <td style="text-align: left;"><code>GPIO 5</code> (<code>ADC1</code>)</td>
      <td style="text-align: left;">Halves max <code>4.2V</code> to <code>≤ 2.10V</code> input (safely below the <code>3.3V</code> limit)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>0.96"/1.3" I2C OLED</strong></td>
      <td style="text-align: left;"><code>VCC</code> / <code>GND</code> / <code>SDA</code> / <code>SCL</code></td>
      <td style="text-align: left;"><code>3V3</code> / <code>GND</code> / <code>GPIO 8</code> / <code>GPIO 9</code></td>
      <td style="text-align: left;">Default I2C bus (<code>0x3C</code>); minimal wiring and <code>~15–20 mA</code> current draw</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Active Buzzer (<code>3.3V</code>)</strong></td>
      <td style="text-align: left;"><code>+</code> / <code>-</code> (via NPN transistor)</td>
      <td style="text-align: left;"><code>GPIO 15</code> → <code>1 kΩ</code> → NPN Base (<code>2N2222</code>/<code>S8050</code>); Collector → Buzzer <code>-</code>, Emitter → <code>GND</code></td>
      <td style="text-align: left;">Protects ESP32 GPIO from <code>20–30 mA</code> buzzer load (+ <code>1N4148</code> flyback diode across buzzer if magnetic)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Tactile Push Buttons (2×)</strong></td>
      <td style="text-align: left;">Button 1 (Screen) / Button 2 (Session)</td>
      <td style="text-align: left;"><code>GPIO 16</code> → <code>GND</code>, <code>GPIO 17</code> → <code>GND</code></td>
      <td style="text-align: left;">Using <code>INPUT_PULLUP</code> in code eliminates the need for external pull-up resistors</td>
    </tr>
  </tbody>
</table>

*Reserved Pin Consideration: If peripherals are wired to the `ESP32-S3 (N16R8)` board, careful attention must be paid to GPIO conflicts: **`GPIO 19, 20`** (Native USB D-/D+), **`GPIO 26–37`** (SPI Flash and Octal PSRAM), and strapping pins **`GPIO 0, 3, 45, 46`** must not be assigned to external sensors.*

---

## 3. Battery % Measurement Circuit (Voltage Divider)

A `3.7V` battery reaches `4.20V` at full charge, which is hazardous if applied directly to a `3.3V` GPIO/ADC pin on the `ESP32-S3`. Therefore, a voltage divider is constructed using two **`100 kΩ`** (`1%` tolerance recommended) resistors and one **`0.1 µF`** ceramic capacitor:

```text
Post-Switch BAT+ (3.0V – 4.2V) ──[ 100 kΩ (R1) ]──┬──► ESP32-S3 GPIO 5 (ADC1)
                                                   │
                                             [ 100 kΩ (R2) ]  ∥  [ 0.1 µF Cap ]
                                                   │
                                                  GND
```

- **Voltage Ratio:** $V_{\text{ADC}} = V_{\text{BAT}} \times \frac{R_2}{R_1 + R_2} = \frac{V_{\text{BAT}}}{2}$ (i.e., at `4.20V`, the ADC pin receives **`2.10V`**).
- **`0.1 µF` Capacitor:** Reduces ADC sampling noise across the high-impedance resistor divider.
- **Percentage Mapping (10-Point LiPo LUT):** The wearable firmware (upcoming phase) will compute `V_bat = analogReadMilliVolts(5) * 2.0f * 0.001f` and use a **10-point LiPo discharge curve LUT** (`4.20V=100%, 4.06V=90%, 3.98V=80%, 3.92V=70%, 3.87V=60%, 3.82V=50%, 3.79V=40%, 3.75V=30%, 3.68V=20%, 3.50V=10%, 3.20V=0%`) with piecewise linear interpolation instead of a naive linear map across `3.20V–4.20V`.

---

## 4. Calibration, Assembly, and Packaging Steps

1. **Step 1 — Pre-Connection Power Calibration (`Mandatory`):**
   - Initially, **without connecting** the `ESP32-S3` or `AD8232`, `LiPo/18650` → `TP4056` → `SPDT Switch` → `MT3608` should be wired.
   - If the `MT3608` boost stage is powered prior to MCU attachment, careful attention must be paid to its output voltage: the `MT3608` output should be measured with a **Digital Multimeter** and the small brass screw (potentiometer) adjusted until it reads exactly **`5.00V`** (supplying `> 5.5V` to the board can damage the voltage regulator).
2. **Step 2 — Breadboard Prototype Verification:**
   - With power disconnected (`SPDT Switch` turned off), the `ESP32-S3`, `AD8232`, `I2C OLED`, `Active Buzzer`, `Push Buttons`, and voltage divider should be assembled on a breadboard.
   - Upon powering on, `AD8232`, `LO+/LO-`, and battery voltage readings should be verified on the OLED display and Serial Monitor; full physical hardware bring-up will be completed in upcoming phases.
3. **Step 3 — Permanent Veroboard Soldering and Enclosure:**
   - To eliminate contact noise caused by loose breadboard jumper wires, `Female Pin Headers` should be soldered onto a Dot Veroboard for modular mounting (allowing the board or sensors to be detached if needed).
   - Housing the assembly inside a **Mini Project Box** or 3D-printed case with cutouts for the battery (`18650 Holder` or `LiPo`), switch, Type-C charging port, `3.5 mm` ECG jack, and `OLED` screen, along with attaching a **Velcro Strap**, will be completed in upcoming phases.

---

## 5. Hardware Safety Checklist

1. **Charger vs. Human Body Testing:** If charging via USB Type-C with the `TP4056`, careful attention must be paid to electrical isolation: the `SPDT Switch` must remain **strictly OFF**, and ECG pads must never remain attached to human skin while a charger is plugged in.
2. **Polarity and Short-Circuit Check:** If connecting the battery `B+`/`B-` (`TP4056`) and `MT3608`, careful attention must be paid to polarity and power rails: `5V–GND` and `3.3V–GND` short-circuit checks should be performed beforehand using a multimeter in Continuity mode.
3. **Electrode Placement:** Because the models are trained on `Lead II / MLII`, if live human signals are acquired via the `AD8232`, **Modified Lead II** (`RA` right collarbone, `LA` lower left ribs, `RL` lower right ribs) should be maintained for optimal accuracy.

---

## 6. IEC 60601-1 Electrical Isolation, USB Safety Interlock & Pre-Human-Testing Verification

> **Rule:** Never attach electrodes to human skin while **ANY** mains-connected USB laptop cable, power bank being charged, or wall adapter is plugged into the ESP32-S3 or TP4056.
>
> **CRITICAL SAFETY WARNING — Software Interlock Is NOT Galvanic Isolation:**
> The `GPIO 10` USB VBUS interlock (`-e esp32s3-n8-safe`) is a **software/firmware safety mechanism ONLY**. It does **NOT** create galvanic isolation, does **NOT** physically disconnect the USB electrical path, and **cannot** protect against a firmware crash, wiring fault, or VBUS detection failure. Battery-only operation reduces risk, **but is NOT a substitute for certified IEC 60601-1 testing**.
>
> **IEC 60601-1 Items Explicitly NOT YET TESTED (Required Before Any Clinical / Human-Safe Claim):**
> 1. **Patient leakage current** (measured `< 10 µA` Type CF — `TBD / NOT TESTED`)
> 2. **Isolation barrier / creepage & clearance** (2MOPP — `NOT PRESENT / NOT TESTED`)
> 3. **Applied-part / defibrillation protection** (`NOT TESTED`)
> 4. **Single fault condition testing** (`NOT TESTED`)
> 5. **Charger connection fault safety** (`NOT TESTED`)
> 6. **Certified medical electrical safety compliance** (accredited lab — `NOT PERFORMED`)

### A. Which Isolation Architecture Is Best (Comparison)

| Tier | Design | Cost | When to Use | Verdict |
| :--- | :--- | :---: | :--- | :--- |
| **Tier 1 (Recommended Now)** | **Battery-only LiPo** + **SPDT power cutoff** + **TP4056 charging port locked out** + **`GPIO 10` USB VBUS Firmware Interlock** (`-e esp32s3-n8-safe`) + **`10 kΩ–100 kΩ` series protection resistors** on RA/LA/RL | Very Low (~৳30) | Thesis prototype, lab volunteer screening, zero mains path | **BEST choice for CardioEdgeAI prototype** — no mains path exists when unplugged, firmware blocks operation if plugged in |
| **Tier 2 (Upgrade)** | Tier 1 + **`B0505S-1W` / `SN6505`** isolated DC-DC + **`ISO7741` / `ADuM1201`** digital isolator between AFE and MCU | Medium (~৳400–800) | Required if live USB data logging **must** run simultaneously with electrodes on skin | Better for lab bench debugging while connected to PC |
| **Tier 3 (Clinical / Commercial)** | **`ADS1292R` / `MAX30003`** isolated AFE + **IEC 60601-1 2MOPP** medical power isolation + certified defibrillation protection + independent lab certification | High | Commercial hospital / home diagnostic product | Mandatory for IEC 60601-1 / FDA 510(k) / CE medical clearance |

### B. `GPIO 10` USB / Charger Safety Interlock Wiring (`-e esp32s3-n8-safe`)

Connect the USB / TP4056 **`5 V VBUS`** line to ESP32-S3 **`GPIO 10`** through a `2 × 100 kΩ` voltage divider (max `2.5 V`, safe for `3.3 V` logic):

```text
USB / TP4056 5V VBUS ──[ 100 kΩ ]──┬──► ESP32-S3 GPIO 10 (kUsbDetectPin)
                                   │
                              [ 100 kΩ ]
                                   │
                                  GND
```

**Firmware behavior (`CARDIOEDGE_ENABLE_USB_INTERLOCK=1`):**
- On `HIGH` (`VBUS` detected): immediately calls `resetSignalState()`, sets status to **`USB LOCK!`**, fires a warning buzzer beep, prints `USB_SAFETY_LOCK`, and **refuses all ECG sampling, beat classification, and Asystole checks** until USB/charger is unplugged.
- **Physical best practice:** Also use a **single SPDT / DPDT slide switch** that physically breaks the `AD8232` `3.3 V` rail whenever charging is enabled.

### C. Pre-Human-Testing Safety Verification Checklist (Sign-Off Before Touching Skin)

1. [ ] **Power & Short-Circuit Check:** Verify zero continuity between `5V–GND`, `3.3V–GND`, and `V_bat–GND`.
2. [ ] **Series Lead Resistors:** Confirm `10 kΩ–100 kΩ` current-limiting resistor in series with RA/LA/RL leads (AD8232 modules often include internal resistors; verify with multimeter).
3. [ ] **USB Interlock Test:** Plug in USB/charger while running `-e esp32s3-n8-safe` → verify **`USB LOCK!`** appears, buzzer beeps once, and ECG beat counting **freezes at 0 new beats**.
4. [ ] **Battery-Only Test:** Unplug ALL USB cables and mains chargers; verify clean `3.3 V` operation on LiPo battery + SoftAP `CardioEdge-Monitor` (WPA2).
5. [ ] **Leakage Current Check:** With battery power only, confirm no measurable DC/AC leakage path between chassis/enclosure and electrodes (`< 10 µA` Type CF target for cardiac applied parts).
6. [ ] **Enclosure Check:** Confirm all bare solder pads, battery terminals, and TP4056 metal tabs are sealed inside a non-conductive plastic/3D-printed enclosure before placing on skin.
7. [ ] **Supervision & Emergency:** First volunteer tests must occur in a safe environment with the device removed immediately if discomfort or skin irritation occurs.

---

## 7. Pending Battery & Hardware Validation Checklist (Bench Tests Required)

Firmware now emits periodic `HWSTAT` telemetry every `5 s` (`fs_hz`, `max_dt_us`, `dropped`, `bat_v`, `bat_pct`, `wifi`, `leadoff_cnt`, `recovery_ms`). Run all tests below with **[hardware_bench_validate.py](../tools/hardware_bench_validate.py)** on the assembled PCB (**ECG simulator only when USB is plugged in!**) and record measured values:

| # | Test Item | Pass Criterion | Command | Measured Result | Status |
| :- | :--- | :--- | :--- | :--- | :---: |
| **1** | **Battery Backup Runtime** | `≥ 8 hrs` continuous monitoring (`3.7 V` LiPo → `3.2 V` cutoff) | `py -3.14 tools/hardware_bench_validate.py --port COM7 --mode battery --seconds 28800` | `TBD` | ⏳ Pending |
| **2** | **Boost Converter (`MT3608`) Ripple / Noise** | `< 20 mVpp` ripple on `3.3 V` rail & quiet AD8232 baseline (add **`100 µF + 0.1 µF` + LC π-filter** or low-noise LDO `AP2112K` if noisy) | Oscilloscope / DMM AC-coupled on `3.3 V` & `AD8232 OUT` | `TBD` | ⏳ Pending |
| **3** | **Long-Term `360 Hz` ADC Sampling Stability** | `fs_hz = 360.0 ± 2.0 Hz`, `dropped < 0.1%` over 30–60 min | `py -3.14 tools/hardware_bench_validate.py --port COM7 --mode sampling --seconds 1800` | `TBD` | ⏳ Pending |
| **4** | **Wi-Fi ON vs OFF ECG Interference** | Baseline SD change `< 15%` with SoftAP active (`esp32s3-n8` vs `esp32s3-serial`) | `py -3.14 tools/hardware_bench_validate.py --port COM7 --mode wifi_ab --seconds 120` | `TBD` | ⏳ Pending |
| **5** | **Lead-Off Detach → Reattach Recovery** | Clean recovery within `5–6 s` (`recovery_ms <= 6500`), **`0` false VT/Pause alerts** | `py -3.14 tools/hardware_bench_validate.py --port COM7 --mode leadoff --seconds 60` | `TBD` | ⏳ Pending |

> **Power-rail recommendation:** `MT3608` switching converters generate high-frequency ripple that can leak into microvolt ECG traces. Placing a **low-noise `3.3 V` LDO (`AP2112K` / `MCP1700`) + `100 µF / 0.1 µF` decoupling** right before `AD8232` (or running `AD8232` directly from a regulated `3.3 V` LiPo LDO without boosting to `5 V` first!) produces a dramatically cleaner baseline.

---

## 8. Offline microSD Data Logging & Session Recovery (`-e esp32s3-n8-sd`)

When Wi-Fi disconnects or a wearer moves out of AP range, the firmware logs continuous raw/filtered ECG samples, timestamps, and per-beat AI classifications directly to a FAT32 **microSD card** via the dedicated `HSPI` bus (`deploy/esp32/CardioEdgeAI/sd_logger.h`).

### A. Why Buffered microSD CSV Beats ESP32 Internal Flash

| Option | Storage Size | Flash Wear / Risk | Ease of Recovery | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **microSD (Buffered 4 KB CSV, `1 s` flush)** | `4–32 GB` (weeks of `360 Hz` ECG) | **Zero wear** on ESP32 MCU flash | Pop card into PC → drag-and-drop CSV | **BEST choice** — massive capacity, removable, power-loss safe |
| **Internal LittleFS / SPIFFS** | `~1–3 MB` usable on `N8` (`~1–2 min` raw ECG) | High write-cycle wear, risks corrupting OTA/app | Requires serial/Wi-Fi dump | Too small for continuous ECG |

### B. microSD SPI Module Wiring (`HSPI` — Free Pins on `ESP32-S3-N8`)

Use a **`3.3 V`-compatible microSD breakout** (avoid `5 V`-only level-shifter boards unless powered from `5 V` with `3.3 V` logic confirmed):

| microSD Module Pin | ESP32-S3 Pin | Config Constant (`config_pins.h`) | Notes |
| :--- | :--- | :--- | :--- |
| `VCC` | `3V3` | — | Dedicated `100 µF + 0.1 µF` decoupling recommended (SD writes spike `50–100 mA`) |
| `GND` | `GND` | — | Common ground |
| `CS` | `GPIO 11` | `kSdCsPin` | Active-low chip select |
| `MOSI` (`DI`) | `GPIO 12` | `kSdMosiPin` | SPI data out |
| `SCK` (`CLK`) | `GPIO 13` | `kSdSckPin` | `10 MHz` SPI clock |
| `MISO` (`DO`) | `GPIO 14` | `kSdMisoPin` | SPI data in |

### C. Auto-Incrementing Session File Format (Never Overwrites Prior Boots)

Each power-on creates a fresh set of files using the next free 4-digit session ID:

| File | Format / Columns | Flush Strategy |
| :--- | :--- | :--- |
| `/session_0001_ecg.csv` | `t_ms,raw_mv,filtered,lead_off` | Fixed **`4 KB` static ring buffer** (zero heap churn), flushed at buffer full or every **`1 s`** |
| `/session_0001_beats.csv` | `t_ms,beat_cls,conf,rhythm,hr_bpm,status,rr_pre_s,rr_post_s` | Flushed immediately on each detected beat |
| `/session_0001_meta.json` | `{"session_id":1,"fs_hz":360,"last_t_ms":...,"total_beats":...,"ecg_file":"...","beats_file":"..."}` | Updated every **`5 s`** alongside `HWSTAT` for crash/power-loss recovery |

> **Storage estimate at `360 Hz`:** ~`22 bytes/sample` ≈ **`7.9 KB/s` ≈ `28.5 MB/hour` ≈ `684 MB/day`** — a standard `16 GB` FAT32 microSD card stores **> 20 days** of continuous raw + filtered ECG.

### D. Build & Post-Session Recovery

1. **Flash SD-enabled + USB-safe firmware:**
   ```powershell
   pio run -e esp32s3-n8-sd -t upload
   ```
2. **Recover an offline session into a website-ready CSV + summary JSON:**
   ```powershell
   py -3.14 tools/recover_sd_session.py path/to/session_0001_ecg.csv
   ```
   Outputs `session_0001_upload_ready.csv` (`time_s,mv`) ready to drag-and-drop into the CardioEdgeAI web analyzer, plus measured duration, effective `Fs (Hz)`, lead-off sample count, and beat-class counts.
