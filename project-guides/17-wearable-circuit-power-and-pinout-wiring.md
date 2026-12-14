# পূর্ণাঙ্গ হার্ডওয়্যার সার্কিট, পাওয়ার ম্যানেজমেন্ট ও ওয়্যারিং নির্দেশিকা

*বেসিক `AD8232 + ESP32-S3` সিরিয়াল সংযোগের পরবর্তী ধাপ হিসেবে পূর্ণ পোর্টেবল ডিভাইসের পাওয়ার চেইন (`LiPo/18650 → TP4056 → SPDT Switch → MT3608 Fixed 5.00V → ESP32-S3 VIN`), ব্যাটারি % ভোল্টেজ ডিভাইডার, `LO+/LO-`, `I2C OLED`, `Active Buzzer`, `Push Buttons` পিনআউট এবং Veroboard + এনক্লোজার অ্যাসেম্বলি নির্দেশিকা।*

---

## ১. সম্পূর্ণ পাওয়ার ও সার্কিট আর্কিটেকচার

পোর্টেবল অবস্থায় ব্যাটারির ভোল্টেজ কমে গেলেও (`4.20V → 3.20V`) `ESP32-S3` ও অ্যানালগ ECG ফ্রন্ট-এন্ড (`AD8232`)-কে স্থির ও নয়েজ-মুক্ত ভোল্টেজ প্রদানের জন্য পাওয়ার চেইনটি নিম্নরূপ:

```text
[ 3.7V LiPo (1500mAh) / 18650 (3300mAh + Holder) ]
         │  (B+ / B-)
         ▼
[ TP4056 Type-C Module (DW01A + FS8205A Dual Protection) ]
         │  (OUT+ / OUT-)
         ├──────────────────────────────────────────────────────────────┐
         ▼                                                              ▼
[ SPDT Slide Switch ]                                       (Switch-পরবর্তী BAT+)
         │                                                              │
         ▼                                                              ▼
[ MT3608 Boost Converter (টিউন: Fixed 5.00V) ]         [ Battery % Voltage Divider ]
   + আউটপুটে 100 µF Electrolytic + 0.1 µF Cap           2× 100 kΩ রেজিস্টর + 0.1 µF Cap
         │  (Fixed 5.00V, রিপল-মুক্ত)                                   │ (0 – 2.10V max)
         ▼                                                              ▼
[ ESP32-S3 5V (VIN) ও GND পিন ] ◄──────────────────────────► [ GPIO 5 (ADC1 পিন) ]
         │
         ▼  (অনবোর্ড 3.3V LDO রেগুলেটর — অথবা আলাদা লো-নয়েজ 3.3V LDO)
[ স্থির 3.3V রেল ] ──► AD8232 (3.3V), I2C OLED (VCC), Active Buzzer (3.3V)
```

---

## ২. ESP32-S3 (`N16R8`) পূর্ণ Pin-to-Pin সংযোগ টেবিল

`ESP32-S3 (N16R8)` বোর্ডে Wi-Fi চালু থাকলে `ADC2` কাজ করে না এবং `GPIO 26–37` ফ্ল্যাশ ও Octal PSRAM-এর জন্য সংরক্ষিত থাকে। তাই নিচের **সংরক্ষিত-বহির্ভূত নিরাপদ পিনগুলো** ব্যবহার করা বাঞ্ছনীয়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">বাহ্যিক মডিউল / কম্পোনেন্ট</th>
      <th style="text-align: left;">মডিউলের পিন</th>
      <th style="text-align: left;">ESP32-S3 পিন</th>
      <th style="text-align: left;">কারিগরি কারণ ও নোট</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>MT3608 Boost Converter</strong></td>
      <td style="text-align: left;"><code>OUT+</code> (Fixed <code>5.00V</code>) / <code>OUT-</code></td>
      <td style="text-align: left;"><code>5V (VIN)</code> / <code>GND</code></td>
      <td style="text-align: left;">আউটপুটে প্যারালালে <code>100 µF</code> + <code>0.1 µF</code> ক্যাপাসিটর সুইচিং রিপল কমায়</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>AD8232 ECG সেন্সর</strong></td>
      <td style="text-align: left;"><code>3.3V</code> / <code>GND</code> / <code>SDN</code></td>
      <td style="text-align: left;"><code>3V3</code> / <code>GND</code> / <code>3V3</code></td>
      <td style="text-align: left;">কখনো <code>5V</code>-এ দেওয়া যাবে না; <code>SDN</code>-কে <code>3V3</code>-এ রাখলে সবসময় সচল থাকে</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>AD8232 সিগন্যাল ও Lead-Off</strong></td>
      <td style="text-align: left;"><code>OUTPUT</code> / <code>LO+</code> / <code>LO-</code></td>
      <td style="text-align: left;"><code>GPIO 4</code> (<code>ADC1</code>) / <code>GPIO 6</code> / <code>GPIO 7</code></td>
      <td style="text-align: left;">Wi-Fi সক্রিয় থাকা অবস্থাতেও <code>ADC1</code> (<code>GPIO 4</code>) নির্ভরযোগ্য; <code>LO+/LO-</code> লিড বিচ্ছিন্নতা ধরে</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Battery % Voltage Divider</strong></td>
      <td style="text-align: left;">ডিভাইডার মধ্যবিন্দু</td>
      <td style="text-align: left;"><code>GPIO 5</code> (<code>ADC1</code>)</td>
      <td style="text-align: left;">সর্বোচ্চ <code>4.2V</code>-কে অর্ধেক করে <code>≤ 2.10V</code> ইনপুট দেয় (<code>3.3V</code> সীমার নিচে নিরাপদ)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>0.96"/1.3" I2C OLED</strong></td>
      <td style="text-align: left;"><code>VCC</code> / <code>GND</code> / <code>SDA</code> / <code>SCL</code></td>
      <td style="text-align: left;"><code>3V3</code> / <code>GND</code> / <code>GPIO 8</code> / <code>GPIO 9</code></td>
      <td style="text-align: left;">ডিফল্ট I2C বাস (<code>0x3C</code>); কম তার ও <code>~15–20 mA</code> কারেন্ট</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Active Buzzer (<code>3.3V</code>)</strong></td>
      <td style="text-align: left;"><code>+</code> / <code>-</code></td>
      <td style="text-align: left;"><code>GPIO 15</code> / <code>GND</code></td>
      <td style="text-align: left;"><code>20–30 mA</code> ড্রাইভ; অ্যারিথমিয়া বা Lead-off অ্যালার্টে বিপ শব্দ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Tactile Push Buttons (২টি)</strong></td>
      <td style="text-align: left;">বাটন ১ (Screen) / বাটন ২ (Session)</td>
      <td style="text-align: left;"><code>GPIO 16</code> → <code>GND</code>, <code>GPIO 17</code> → <code>GND</code></td>
      <td style="text-align: left;">কোডে <code>INPUT_PULLUP</code> ব্যবহার করায় আলাদা এক্সটার্নাল রেজিস্টর লাগে না</td>
    </tr>
  </tbody>
</table>

*সংরক্ষিত পিন সতর্কতা: `ESP32-S3 (N16R8)` বোর্ডে **`GPIO 19, 20`** (Native USB D-/D+), **`GPIO 26–37`** (SPI Flash ও Octal PSRAM), এবং strapping পিন **`GPIO 0, 3, 45, 46`** বাহ্যিক সেন্সরে ব্যবহার করা যাবে না।*

---

## ৩. ব্যাটারি % পরিমাপ সার্কিট (Voltage Divider)

`3.7V` ব্যাটারি ফুল চার্জে `4.20V` পর্যন্ত ওঠে, যা সরাসরি `ESP32-S3`-এর `3.3V` GPIO/ADC পিনে দেওয়া বিপজ্জনক। তাই দুটি **`100 kΩ`** (`1%` tolerance উত্তম) রেজিস্টর ও একটি **`0.1 µF`** সিরামিক ক্যাপাসিটর দিয়ে ভোল্টেজ ডিভাইডার তৈরি করা হয়:

```text
Switch-পরবর্তী BAT+ (3.0V – 4.2V) ──[ 100 kΩ (R1) ]──┬──► ESP32-S3 GPIO 5 (ADC1)
                                                       │
                                                 [ 100 kΩ (R2) ]  ∥  [ 0.1 µF Cap ]
                                                       │
                                                      GND
```

- **ভোল্টেজ অনুপাত:** $V_{\text{ADC}} = V_{\text{BAT}} \times \frac{R_2}{R_1 + R_2} = \frac{V_{\text{BAT}}}{2}$ (অর্থাৎ `4.20V` হলে ADC পিনে পড়ে **`2.10V`**)।
- **`0.1 µF` ক্যাপাসিটর:** উচ্চ ইম্পিড্যান্সের রেজিস্টর ডিভাইডারে ADC স্যাম্পলিং নয়েজ কমায়।
- **শতাংশ ম্যাপিং:** ফার্মওয়্যারে `V_bat = analogReadMilliVolts(5) * 2.0f * 0.001f` হিসেবে `3.20V (0%)` থেকে `4.20V (100%)` নির্ণয় করা হয়।

---

## ৪. ক্যালিব্রেশন, অ্যাসেম্বলি ও প্যাকেজিং ধাপ

1. **ধাপ ১ — প্রাক-সংযোগ পাওয়ার ক্যালিব্রেশন (`বাধ্যতামূলক`):**
   - প্রথমে `ESP32-S3` ও `AD8232` **সংযুক্ত না করেই** `LiPo/18650` → `TP4056` → `SPDT Switch` → `MT3608` সংযোগ দিন।
   - **Digital Multimeter** দিয়ে `MT3608`-এর আউটপুট মেপে ছোট ব্রাস স্ক্রু (পটেনশিওমিটার) ঘুরিয়ে ঠিক **`5.00V`** সেট করুন। (`> 5.5V` অবস্থায় বোর্ডে দিলে ভোল্টেজ রেগুলেটর পুড়ে যেতে পারে।)
2. **ধাপ ২ — ব্রেডবোর্ড প্রোটোটাইপ ভেরিফিকেশন:**
   - পাওয়ার অফ করে (`SPDT Switch` বন্ধ রেখে) `ESP32-S3`, `AD8232`, `I2C OLED`, `Active Buzzer`, `Push Buttons` ও ভোল্টেজ ডিভাইডার ব্রেডবোর্ডে সংযুক্ত করুন।
   - সুইচ অন করে OLED ডিসপ্লে ও সিরিয়াল মনিটরে `AD8232`, `LO+/LO-` ও ব্যাটারি ভোল্টেজ ঠিক আছে কি না নিশ্চিত হন।
3. **ধাপ ৩ — Veroboard স্থায়ী সোল্ডারিং ও এনক্লোজার:**
   - ব্রেডবোর্ডের আলগা তারের কারণে আসা কন্টাক্ট নয়েজ দূর করতে Dot Veroboard-এ `Female Pin Header` ব্যবহার করে মডিউলগুলো সোল্ডার করুন (যাতে প্রয়োজনে বোর্ড বা সেন্সর খোলা যায়)।
   - ব্যাটারি (`18650 Holder` বা `LiPo`), সুইচ, Type-C চার্জিং পোর্ট, `3.5 mm` ECG জ্যাক এবং `OLED` স্ক্রিনের কাট-আউটসহ **Mini Project Box** বা 3D-printed কেসে স্থাপন করে **Velcro Strap** যুক্ত করুন।

---

## ৫. হার্ডওয়্যার নিরাপত্তা চেকলিস্ট

1. **চার্জার বনাম মানবদেহে পরীক্ষা:** `TP4056` দিয়ে USB Type-C চার্জ দেওয়ার সময় `SPDT Switch` **অবশ্যই OFF** রাখুন এবং কখনোই চার্জার লাগানো অবস্থায় মানুষের ত্বকে ECG প্যাড সংযুক্ত রাখবেন না।
2. **পোলারিটি ও শর্ট-সার্কিট চেক:** ব্যাটারি `B+`/`B-` (`TP4056`) ও `MT3608`-এ সংযোগের আগে মাল্টিমিটারের Continuity মোডে `5V–GND` ও `3.3V–GND` শর্ট-সার্কিট পরীক্ষা সম্পন্ন করুন।
3. **ইলেকট্রোড স্থাপন:** মডেলগুলো `Lead II / MLII` দিয়ে ট্রেইনকৃত হওয়ায় `AD8232`-তে **Modified Lead II** (`RA` ডান কলারবোন, `LA` বাম নিচের পাঁজর, `RL` ডান নিচের পাঁজর) ব্যবহারে সর্বোত্তম ফলাফল পাওয়া যায়।
