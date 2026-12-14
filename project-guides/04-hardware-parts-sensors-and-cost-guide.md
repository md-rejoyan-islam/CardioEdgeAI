# CardioEdgeAI প্রজেক্টের হার্ডওয়্যার অপশন ও টেকনিক্যাল মেটাডেটা তালিকা

*প্রজেক্টের জন্য বিবেচনাধীন সব হার্ডওয়্যার ক্যাটাগরি—মাইক্রোকন্ট্রোলার বোর্ড, ECG সেন্সর (`Single-Lead` ও `Dual-Lead`), ডিসপ্লে/ওয়েব আউটপুট, ব্যাটারি ও ফিক্সড/অ্যাডজাস্টেবল ভোল্টেজ রেগুলেটর এবং বায়োমেডিক্যাল সামগ্রীর পূর্ণাঙ্গ স্পেসিফিকেশন ও প্রয়োজনীয় মেটাডেটা (প্রতিটি টেবিল **কম থেকে বেশি দামের ক্রমে** সাজানো)।*

---

## ১. মাইক্রোকন্ট্রোলার ও প্রসেসিং বোর্ডের অপশনসমূহ (৮টি)

| # | বোর্ডের নাম | আর্কিটেকচার ও ক্লক | RAM / Flash | ADC ও ওয়্যারলেস | ভোল্টেজ, USB ও কানেক্টিভিটি মেটাডেটা | দাম (BDT) | IDE / ফ্রেমওয়ার্ক |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| ০১ | **Raspberry Pi Pico (RP2040)** | Dual-Core ARM Cortex-M0+ (`133 MHz`) | `264 KB SRAM` / `2 MB Flash` | `12-bit ADC` (`4 ch`, `0.5 MSPS`); Wi-Fi / BT নেই | **Logic:** `3.3V` (Non-5V tolerant) · **VSYS:** `1.8–5.5V` · **USB:** Micro-USB · **Bus:** `2× SPI / 2× I2C` · **Active/Dormant:** `~10–30 mA` / `~180 µA` | ৫০০৳ – ৯৫০৳ | Pico SDK / Arduino-Pico / MicroPython (`C/C++`, `TFLM`) |
| ০২ | **ESP32-WROOM-32 (38P NodeMCU)** | Dual-Core Xtensa LX6 (`240 MHz`) | `520 KB SRAM` / `4 MB Flash` | `12-bit SAR ADC` (`ADC1` নিরাপদ, Wi-Fi-তে `ADC2` অকার্যকর); Built-in Wi-Fi + BT | **Logic:** `3.3V` (Non-5V tolerant) · **VIN:** `5V` (Micro-USB, `CP2102/CH340`) · **Bus:** `SPI / I2C / UART` · **Active/TX:** `~30–80 mA` / `~240 mA` | ৫১৯৳ | Arduino IDE / PlatformIO (`C++`, `TFLite Micro`) |
| ০৩ | **ESP32-C3 SuperMini** | Single-Core 32-bit RISC-V (`160 MHz`) | `400 KB SRAM` / `4 MB Flash` | `12-bit SAR ADC`; Built-in Wi-Fi + BLE 5.0 | **Logic:** `3.3V` · **VIN:** `5V` · **USB:** Type-C · AI ভেক্টর এক্সটেনশন নেই (সিঙ্গেল-কোর) | ৫২০৳ – ৫৩৯৳ | Arduino IDE / ESP-IDF (`C++`, `TFLite Micro`) |
| ০৪ | **STM32F411 (Black Pill)** | Single-Core ARM Cortex-M4F (`100 MHz`, FPU) | `128 KB SRAM` / `512 KB Flash` | `12-bit ADC` (`16 ch`, `2.4 MSPS`, রেডিও নয়েজহীন); Wi-Fi / BT নেই | **Logic:** `3.3V` (অধিকাংশ ডিজিটাল পিন 5V-tolerant, তবে ADC পিন `3.3V Max`) · **USB:** Type-C DFU · **Bus:** `5× SPI / 3× I2C` · **Idle/Stop:** `~15–25 mA` / `~42 µA` | ৭১০৳ | STM32CubeIDE / Arduino (`C/C++`, `STM32Cube.AI` / `TFLM`) |
| ০৫ | **ESP32-S3 (N16R8 DevKit)** | Dual-Core Xtensa LX7 (`240 MHz` + AI Vector) | `512 KB SRAM + 8 MB PSRAM` / `16 MB Flash` | `12-bit ADC` (`20 ch`, `ADC1` নিরাপদ); Built-in Wi-Fi + BLE 5.0 | **Logic:** `3.3V` (Non-5V tolerant) · **VIN:** `5V` (Dual USB Type-C: UART + Native OTG) · **Bus:** `SPI / I2C / UART` · **Active/TX:** `~30–60 mA` / `~240–350 mA` | ৯৪০৳ – ৯৪৫৳ | Arduino IDE / ESP-IDF (`C++`, `TFLM` / `ESP-DL`) |
| ০৬ | **Raspberry Pi Pico W** | Dual-Core ARM Cortex-M0+ (`133 MHz`) | `264 KB SRAM` / `2 MB Flash` | `12-bit ADC` (`0.5 MSPS`); Built-in Wi-Fi (`802.11n`) + BLE 5.2 (`CYW43439`) | **Logic:** `3.3V` (Non-5V tolerant) · **VSYS:** `1.8–5.5V` · **USB:** Micro-USB · **Bus:** `2× SPI / 2× I2C` | ১,৪০০৳ – ১,৫৫০৳ | Pico SDK / Arduino-Pico (`C/C++`, `TFLM`) |
| ০৭ | **Seeed Studio XIAO ESP32-S3** | Dual-Core Xtensa LX7 (`240 MHz` + AI Vector) | `512 KB SRAM + 8 MB PSRAM` / `8 MB Flash` | `12-bit ADC`; Built-in Wi-Fi + BLE 5.0 | **Size:** `21 × 17.5 mm` · **Logic:** `3.3V` · **Battery:** ইন-বিল্ট LiPo চার্জার প্যাড (`BAT+/BAT-`) · **USB:** Type-C | ২,২৯৮৳ – ২,৫০০৳ | Arduino IDE / ESP-IDF / PlatformIO (`C++`, `TFLM` / `ESP-DL`) |
| ০৮ | **Raspberry Pi 4 Model B** | Quad-Core ARM Cortex-A72 (`1.5 GHz`) | `2 GB – 8 GB LPDDR4` / SD Card | **বিল্ট-ইন ADC নেই** (অ্যানালগ সেন্সরের জন্য আলাদা `ADS1115` লাগে); Wi-Fi + BT | **Power:** `5V / 3A` (USB-C) · **Logic:** `3.3V GPIO` · পোর্টেবল ব্যাটারি প্রোটোটাইপের বদলে ল্যাব/PC-সমমান বেঞ্চমার্কিং | ২০,০০০৳ – ৩৪,৫০০৳ | Linux / Python (`TFLite` / `PyTorch`) |

---

## ২. ECG সেন্সর মডিউলের অপশনসমূহ (Single-Lead বনাম Multi-Lead ও টেকনিক্যাল মেটাডেটা)

| # | সেন্সর মডিউল | Lead Support (`Single / Multi`) | Output ও ADC ধরন | ইলেকট্রিক্যাল মেটাডেটা (Supply, CMRR, Gain, Bandwidth) | পিনআউট, ইলেকট্রোড ও বাড়তি মেটাডেটা | দাম (BDT) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| ০১ | **Standard AD8232 ECG Kit** | **Single-Lead (`1`-Ch)** *(Lead I বা Modified Lead II)* | Analog Voltage (`OUTPUT`) — MCU-র `12-bit ADC` দিয়ে পড়তে হয় | **Supply:** `2.0–3.5V` (`3.3V` স্ট্যান্ডার্ড) · **Current:** `170 µA` (`<1 µA @ SDN`) · **CMRR:** `>= 80 dB` · **Gain:** `G=100` (সর্বোচ্চ `~1100`) · **Bandwidth:** `0.5–40 Hz` | **Electrodes:** `3`-টি (`RA, LA, RL`) · **পিন:** `3.3V, GND, OUTPUT, LO+, LO-, SDN` · **Lead-Off:** আছে (`LO+/LO-`) · **Connector:** `3.5 mm` জ্যাক / হেডার পিন | ৭৫০৳ – ১,৩১৫৳ |
| ০২ | **SparkFun Original AD8232** | **Single-Lead (`1`-Ch)** *(Lead I বা Modified Lead II)* | Analog Voltage (`OUTPUT`) — MCU-র `12-bit ADC` দিয়ে পড়তে হয় | **Supply:** `3.3V` · **Current:** `170 µA` · **CMRR:** `>= 80 dB` · **Filter:** বিল্ট-ইন `0.5–40 Hz` ২-পোল প্রিসিশন ফিল্টার | **Electrodes:** `3`-টি (`RA, LA, RL`) · **পিন:** `3.3V, GND, OUTPUT, LO+, LO-, SDN` · **Lead-Off:** আছে · **Connector:** অরিজিনাল `3.5 mm` TRS জ্যাক (লো-ড্রিফট) | ২,১৮০৳ |
| ০৩ | **DFRobot Gravity ECG Sensor** | **Single-Lead (`1`-Ch)** *(Lead I বা Modified Lead II)* | Analog Voltage — MCU-র `12-bit ADC` দিয়ে পড়তে হয় | **Supply:** `3.3V–6.0V` (ESP32-তে `3.3V`-এ চালানো নিরাপদ) · **CMRR:** `>= 80 dB` · উন্নত পিসিবি শিল্ডিং ও গ্রাউন্ড প্লেন | **Electrodes:** `3`-টি (`RA, LA, RL`) · **Connector:** Gravity `3`-পিন প্লাগ-এন্ড-প্লে (`+, -, Analog`) ও `3.5 mm` জ্যাক | ৩,৯০০৳ |
| ০৪ | **MAX30003 ECG Breakout** | **Single-Lead (`1`-Ch)** *(Low-noise wearable)* | Digital **`SPI`** (অন-চিপ **`18-bit ADC`** + `32-word FIFO`) | **Supply:** `1.8V / 3.3V` · **Power:** `85 µW` · **HPF:** প্রোগ্রামেবল `0.05 / 0.5 Hz` (ST-সেগমেন্ট সংরক্ষণে সক্ষম) · **SPS:** `128–512 SPS` | **Electrodes:** মাত্র **`2`-টি** (`ECG_P, ECG_N`; `RL` ড্রাইভ লাগে না) · **পিন:** `CS, SCLK, MOSI, MISO, INTB` · **Hardware R-Detector:** অন-চিপ Pan-Tompkins + Lead-on/off | ৪,০০০৳ – ৫,৫০০৳ *(বিদেশ থেকে)* |
| ০৫ | **ADS1292R ECG Module** | **Dual-Lead / `2`-Channel Multi-Lead** *(২টি ECG লিড, অথবা ১টি ECG + ১টি Respiration)* | Digital **`SPI`** (অন-চিপ **`24-bit Sigma-Delta ADC`**) | **Supply:** `3.3V` · **PGA Gain:** `1–12` প্রোগ্রামেবল · **Data Rate:** `125–8000 SPS` · ক্লিনিক্যাল-মানের ২৪-বিট রেজোলিউশন | **Electrodes:** `3–4`-টি (২ চ্যানেল ইনপুট + `RLD`) · **পিন:** `DRDY, CS, SCLK, DIN, DOUT, START, RESET` · **Extra:** Impedance Pneumography (শ্বাস-প্রশ্বাসের গতি) | ৪,৫০০৳ – ৬,০০০৳ *(বিদেশ থেকে)* |

*(দ্রষ্টব্য: পূর্ণাঙ্গ **12-Lead** ECG হার্ডওয়্যার চাইলে `8`-চ্যানেলের `ADS1298` বা `ADS1293` ক্যাসকেড লাগে—উপরের ৫টির মধ্যে প্রথম ৪টি **Single-Lead** এবং `ADS1292R` হলো **2-Channel / Dual-Lead**।)*

---

## ৩. ডিসপ্লে ও ভিজ্যুয়াল আউটপুটের অপশনসমূহ (৩টি)

| # | অপশন | রেজোলিউশন ও ধরন | ইন্টারফেস, পিন ও মেটাডেটা | পাওয়ার ও লাইব্রেরি | দাম (BDT) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ০১ | **ডিসপ্লে-বিহীন Wi-Fi ওয়েব ড্যাশবোর্ড (`192.168.4.1`)** | ফোন/ল্যাপটপের Responsive HD স্ক্রিন | **Hardware Pins:** `0` · **Protocol:** বিল্ট-ইন `Wi-Fi SoftAP + HTTP / WebSocket` | **Extra Hardware Cost:** `০৳` · ব্রাউজার-ভিত্তিক ওয়েভফর্ম, BPM ও রিপোর্ট ডাউনলোড | ০৳ |
| ০২ | **0.96" বা 1.3" I2C OLED (`SSD1306 / SH1106`)** | `128 × 64 px`, মনোক্রম (সাদা/নীল) | **Bus:** `I2C` (`4`-পিন: `VCC, GND, SDA, SCL`) · **Address:** `0x3C` (কখনো `0x3D`) | **Voltage:** `3.3V` · **Current:** `~15–20 mA` · **Library:** `Adafruit_SSD1306` / `U8g2` | ২৫০৳ – ৪৫০৳ |
| ০৩ | **1.8" বা 2.4" TFT SPI Color (`ST7735 / ILI9341`)** | `128 × 160` বা `240 × 320 px`, ফুল-কালার | **Bus:** `SPI` (`8`-পিন: `VCC, GND, CS, DC, RST, MOSI, SCLK, LED`) | **Voltage:** `3.3V` · **Current:** `~40–80 mA` · **Library:** `TFT_eSPI` / `Adafruit_ST7735` / `ILI9341` | ৪৫০৳ – ৮৫০৳ |

---

## ৪. ব্যাটারি ও ভোল্টেজ রেগুলেশন (`Fixed` বনাম `Adjustable`) কম্পোনেন্টসমূহ

### ৪.১ ভোল্টেজ ফিক্সড করার জন্য কোন কোন কম্পোনেন্ট আছে?

হ্যাঁ—প্রজেক্টে ভোল্টেজ ফিক্সড ও স্থিতিশীল রাখার জন্য **চার ধরনের কম্পোনেন্ট/অপশন** ব্যবহার করা যায়:

| # | ভোল্টেজ কম্পোনেন্ট | রূপান্তর (`Input -> Output`) | ফিক্সড নাকি টিউনিং দরকার? | কারিগরি মেটাডেটা ও ভূমিকা | দাম (BDT) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ০১ | **External Fixed `3.3V` LDO Regulator (`AMS1117-3.3` / `MCP1700-3.3` / `HT7333`)** | `5.0V` (বা `4.2V`) → **`Fixed 3.30V`** | **True Fixed** *(কোনো টিউনিং ছাড়াই স্থির `3.30V`)* | **কেন আলাদাভাবে কাজে লাগে:** বোর্ডের নিজস্ব LDO বা `MT3608` বুস্ট কনভার্টারের সুইচিং নয়েজ থেকে ECG সেন্সর (`AD8232`)-কে আলাদা করে একেবারে লো-নয়েজ **`3.3V`** দেওয়ার জন্য (`HT7333` / `MCP1700` আল্ট্রা-লো Quiescent কারেন্ট ও লো-নয়েজ) | ১০৳ – ৩০৳ |
| ০২ | **TP4056 Type-C Charger (`DW01A + FS8205A`)** | `5V USB` → **`Fixed 4.20V ±1%`** | **True Fixed** (ব্যাটারি চার্জিংয়ের জন্য) | **Current:** `1A` ডিফল্ট (`Rprog = 1.2 kΩ`) · অটো-কাটঅফ, ওভার-ডিসচার্জ (`~2.4V`) ও শর্ট-সার্কিট প্রোটেকশন | ৩২৳ – ৪০৳ |
| ০৩ | **Fixed 5V Step-Up Boost Module (`CE8301` / `5V Fixed Boost`)** | `0.9V–4.5V` → **`5.0V` Pre-Fixed** | **True Fixed** *(কোনো পটেনশিওমিটার নেই; আলাদা টিউনিং ছাড়াই `5.0V` দেয়)* | ভুলে অতিরিক্ত ভোল্টেজ (`>5.5V`) চলে যাওয়ার ঝুঁকি থাকে না; সাধারণত `~500 mA – 600 mA` পর্যন্ত দেয় (ESP32 Wi-Fi TX পিকে পর্যাপ্ত কারেন্ট রেটিং যাচাই করে নিতে হয়) | ৪০৳ – ৮০৳ |
| ০৪ | **MT3608 DC-DC Step-Up Boost** | `2V–24V` → `Fixed 5.00V` *(টিউন করার পর)* | **Adjustable** *(প্রথমবার স্ক্রু ঘুরিয়ে মাল্টিমিটারে `5.00V` ফিক্সড করতে হয়)* | **Freq:** `1.2 MHz` · **Max Current:** `2A` · **Efficiency:** `~93%` · আউটপুটে `100 µF` ক্যাপাসিটর দিলে রিপল কমে | ৫৫৳ – ৮৯৳ |
| — | **ESP32/MCU Onboard LDO Regulator** | `5.0V (VIN)` → **`Fixed 3.30V`** | **True Fixed** (বোর্ডের ভেতরে বিল্ট-ইন) | `5V` ইনপুট দিলে বোর্ড নিজেই অভ্যন্তরীণ সার্কিট ও `3V3` পিনের জন্য স্থির `3.3V` তৈরি করে | বিল্ট-ইন |

### ৪.২ রিচার্জেবল ব্যাটারি, সুইচ ও মনিটরিং কম্পোনেন্ট

| # | পার্টস | মেটাডেটা (ভোল্টেজ, ক্যাপাসিটি, কানেক্টর) | দাম (BDT) | ভূমিকা |
| :--- | :--- | :--- | :--- | :--- |
| ০৫ | **ব্যাটারি % ভোল্টেজ ডিভাইডার** | **২টি `100 kΩ` (`1%` tolerance হলে ভালো) রেজিস্টর + ১টি `0.1 µF` সিরামিক ক্যাপাসিটর** | ~১০৳ | `4.2V` সর্বোচ্চ ভোল্টেজকে অর্ধেক (`2.1V`) করে MCU-র `3.3V ADC1` পিনে নিরাপদে চার্জ % পড়া |
| ০৬ | **SPDT Slide / Toggle Switch** | `3-Pin Mini Switch`, রেটিং `50V/0.5A` বা `250V/3A` | ১০৳ – ২০৳ | ব্যবহারের বাইরে সার্কিটের কুইসেন্ট কারেন্ট ড্রেন শূন্য রাখা |
| ০৭ | **3.7V 1500mAh LiPo Battery** *(অপশন A)* | **Chemistry:** LiPo `1S` · **Voltage:** `3.7V` Nominal (`4.2V` Max, `3.0V` Cutoff) · **Energy:** `~5.55 Wh` · **Plug:** `JST-PH 2-Pin` | ৬৯৬৳ – ৮২০৳ | হালকা ও পাতলা ওয়্যারেবল পাওয়ার সাপ্লাই |
| ০৮ | **18650 Panasonic 3300mAh + Cell Holder** *(অপশন B)* | **Chemistry:** Li-ion `1S` (`3.7V`) · **Energy:** `~12.2 Wh` · **Holder:** `18650 1-Slot Holder` (`~৩০৳–৫০৳`) | ৬৯৬৳ – ৮২০৳ | দীর্ঘস্থায়ী ল্যাব টেস্ট ও সোল্ডারিং ছাড়াই ব্যাটারি বদলানো |

---

## ৫. বায়োমেডিক্যাল, অ্যালার্ট, কন্ট্রোল ও ল্যাব প্রোটোটাইপিং সামগ্রী *(সেট মোট: ১,১৩০৳ – ১,৬৯০৳)*

| # | সামগ্রী | ক্যাটাগরি | স্পেসিফিকেশন ও মেটাডেটা | দাম (BDT) | ভূমিকা |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ০১ | **Active Buzzer (`3.3V / 5V`)** | অ্যালার্ট | ১টি (`3.3V` ট্রানজিস্টর ছাড়া বা `~20–30 mA`, `2.7 kHz` ফিক্সড টোন) | ২০৳ – ৩০৳ | অ্যারিদমিয়া ধরা পড়লে তাৎক্ষণিক অডিও সতর্কবার্তা |
| ০২ | **Tactile Push Button ও ফিল্টার ক্যাপাসিটর** | কন্ট্রোল ও ফিল্টার | ২টি বাটন (`6×6 mm`) + ২টি `100 µF (16V/25V)` ইলেকট্রোলাইটিক + `0.1 µF (104)` সিরামিক ক্যাপাসিটর | ২০৳ – ৩০৳ | স্ক্রিন/সেশন সুইচ এবং পাওয়ার লাইনের হাই/লো-ফ্রিকোয়েন্সি নয়েজ ফিল্টারিং |
| ০৩ | **Alcohol Prep Pads / তুলা** | বায়োমেডিক্যাল | ১ বক্স/বোতল (`70%` Isopropyl Alcohol) | ৫০৳ – ১০০৳ | ত্বকের ঘাম ও তেল মুছে Baseline Wander ও মোশন নয়েজ কমানো |
| ০৪ | **Jumper Wires** | প্রোটোটাইপিং | ৪০+ পিস (`M-to-M` ও `M-to-F`, `22–26 AWG` Dupont) | ১২০৳ – ১৫০৳ | সেন্সর, বোর্ড, ডিসপ্লে ও পাওয়ার মডিউলের রঙ-কোডেড সংযোগ |
| ০৫ | **Breadboard** | প্রোটোটাইপিং | ১টি (`830-pin` বা `400-pin`, সোল্ডারলেস, `0.1" / 2.54 mm` পিচ) | ১২০৳ – ১৮০৳ | ঝালাইয়ের আগে দ্রুত সংযোগ পরীক্ষা ও ডিবাগিং |
| ০৬ | **Disposable ECG Electrodes** | বায়োমেডিক্যাল | ৫০ পিস, `Ag/AgCl` ওয়েট-জেল প্যাড (`3M / Skintact`), স্ট্যান্ডার্ড **`4 mm` বাটন স্ন্যাপ** (AD8232 লিডের সাথে মিলে) | ২৫০৳ – ৩৫০৳ | ত্বকের সাথে কম ইম্পিড্যান্সে পরিষ্কার ECG সিগন্যাল সংগ্রহ |
| ০৭ | **Digital Multimeter** | ক্যালিব্রেশন | ১টি (`DC Voltage ±0.5%`, `Continuity Buzzer`, `Current`) | ২৫০৳ – ৪০০৳ | `MT3608` ঠিক `5.00V` সেট করা, লিড কন্টিনিউইটি ও শর্ট-সার্কিট চেক |
| ০৮ | **Soldering Iron, Lead ও Veroboard** | স্থায়ী অ্যাসেম্বলি | `60W` Iron, `60/40` Rosin-core Solder Lead ও Dot Veroboard | ৩০০৳ – ৪৫০৳ | ব্রেডবোর্ডের লুজ-তার নয়েজ বাদ দিয়ে স্থায়ী পোর্টেবল সার্কিট তৈরি |
| ০৯ | **ক্যাবল ও এনক্লোজার** | ফ্ল্যাশিং ও প্যাকেজিং | **Data-supported USB Type-C ক্যাবল** (4-wire data + power) + Mini Project Box / 3D Enclosure + Velcro Strap | *(অতিরিক্ত)* | ফার্মওয়্যার ফ্ল্যাশিং, সিরিয়াল মনিটর ও ওয়্যারেবল কেসিং |

---

## ৬. সাধারণ হার্ডওয়্যার নিরাপত্তা ও গুরুত্বপূর্ণ টেকনিক্যাল সতর্কতা

1. **Wi-Fi ও `ADC1` পিন সতর্কতা:** `ESP32` ও `ESP32-S3`-এ Wi-Fi চালু থাকলে `ADC2` চ্যানেল অকার্যকর হয়ে যায়; তাই অ্যানালগ ECG সেন্সরের `OUTPUT` পিন ও ব্যাটারি ভোল্টেজ ডিভাইডার অবশ্যই **`ADC1` পিনে** সংযোগ দিতে হবে (এবং ভোল্টেজ ইনপুট কখনোই `3.3V` অতিক্রম করতে দেওয়া যাবে না)।
2. **ভোল্টেজ টিউনিং ও পোলারিটি:** `MT3608` ব্যবহার করলে বোর্ডের `5V (VIN)` পিনে সংযোগ দেওয়ার আগে মাল্টিমিটারে অবশ্যই **`5.00V`** যাচাই করবেন; ভুল পোলারিটি বা অতিরিক্ত ভোল্টেজে `3.3V` সেন্সর ও MCU ক্ষতিগ্রস্ত হতে পারে।
3. **মানবদেহে পরীক্ষার বৈদ্যুতিক নিরাপত্তা:** শরীরে ECG ইলেকট্রোড সংযুক্ত থাকা অবস্থায় কখনোই AC ওয়াল চার্জার বা ওয়াল-সকেটে প্লাগ করা ল্যাপটপের USB ক্যাবল যুক্ত রাখবেন না—সবসময় বিচ্ছিন্ন ব্যাটারি পাওয়ারে ডেটা সংগ্রহ করবেন।
