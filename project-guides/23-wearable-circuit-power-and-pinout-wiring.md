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
