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
         ▼  (On-board 3.3V LDO Regulator — or separate low-noise 3.3V LDO)
[ Regulated 3.3V Rail ] ──► AD8232 (3.3V), I2C OLED (VCC), Active Buzzer (3.3V)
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
      <td style="text-align: left;"><code>3V3</code> / <code>GND</code> / <code>3V3</code></td>
      <td style="text-align: left;">Never connect to <code>5V</code>; tying <code>SDN</code> to <code>3V3</code> keeps the chip permanently active</td>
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
      <td style="text-align: left;"><code>+</code> / <code>-</code></td>
      <td style="text-align: left;"><code>GPIO 15</code> / <code>GND</code></td>
      <td style="text-align: left;"><code>20–30 mA</code> drive; beeps on arrhythmia or lead-off alerts</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Tactile Push Buttons (2×)</strong></td>
      <td style="text-align: left;">Button 1 (Screen) / Button 2 (Session)</td>
      <td style="text-align: left;"><code>GPIO 16</code> → <code>GND</code>, <code>GPIO 17</code> → <code>GND</code></td>
      <td style="text-align: left;">Using <code>INPUT_PULLUP</code> in code eliminates the need for external pull-up resistors</td>
    </tr>
  </tbody>
</table>

*Reserved Pin Warning: On the `ESP32-S3 (N16R8)` board, **`GPIO 19, 20`** (Native USB D-/D+), **`GPIO 26–37`** (SPI Flash and Octal PSRAM), and strapping pins **`GPIO 0, 3, 45, 46`** must not be used for external sensors.*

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
- **Percentage Mapping:** In firmware, `V_bat = analogReadMilliVolts(5) * 2.0f * 0.001f` maps `3.20V (0%)` to `4.20V (100%)`.

---

## 4. Calibration, Assembly, and Packaging Steps

1. **Step 1 — Pre-Connection Power Calibration (`Mandatory`):**
   - Initially, **without connecting** the `ESP32-S3` or `AD8232`, wire `LiPo/18650` → `TP4056` → `SPDT Switch` → `MT3608`.
   - Measure the `MT3608` output with a **Digital Multimeter** and turn the small brass screw (potentiometer) until it is set to exactly **`5.00V`**. (Supplying `> 5.5V` to the board can burn out the voltage regulator.)
2. **Step 2 — Breadboard Prototype Verification:**
   - With power off (`SPDT Switch` turned off), connect the `ESP32-S3`, `AD8232`, `I2C OLED`, `Active Buzzer`, `Push Buttons`, and voltage divider on a breadboard.
   - Switch power on and verify on the OLED display and Serial Monitor that `AD8232`, `LO+/LO-`, and battery voltage readings are accurate.
3. **Step 3 — Permanent Veroboard Soldering and Enclosure:**
   - To eliminate contact noise caused by loose breadboard jumper wires, solder `Female Pin Headers` onto a Dot Veroboard to mount the modules (allowing the board or sensors to be detached if needed).
   - House the assembly inside a **Mini Project Box** or 3D-printed case with cutouts for the battery (`18650 Holder` or `LiPo`), switch, Type-C charging port, `3.5 mm` ECG jack, and `OLED` screen, and attach a **Velcro Strap**.

---

## 5. Hardware Safety Checklist

1. **Charger vs. Human Body Testing:** When charging via USB Type-C with the `TP4056`, keep the `SPDT Switch` **strictly OFF**, and never keep ECG pads attached to human skin while a charger is plugged in.
2. **Polarity and Short-Circuit Check:** Before connecting the battery `B+`/`B-` (`TP4056`) and `MT3608`, perform `5V–GND` and `3.3V–GND` short-circuit checks using a multimeter in Continuity mode.
3. **Electrode Placement:** Because the models are trained on `Lead II / MLII`, optimal accuracy is achieved on the `AD8232` using **Modified Lead II** (`RA` right collarbone, `LA` lower left ribs, `RL` lower right ribs).
