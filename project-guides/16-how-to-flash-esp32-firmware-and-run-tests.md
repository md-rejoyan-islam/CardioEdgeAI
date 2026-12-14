# ESP32-S3 ফার্মওয়্যার ও হার্ডওয়্যার পূর্ণাঙ্গ সেটআপ নির্দেশিকা

*অপ্টিমাইজ করা INT8 মডেল (`models/optimized_models/headers/`) থেকে শুরু করে `ESP32-S3 + AD8232` হার্ডওয়্যার সংযোগ, ইলেকট্রোড স্থাপন, পাওয়ার সেফটি, Arduino IDE বা PlatformIO (VS Code Extension) / `arduino-cli`-তে ফার্মওয়্যার বিল্ড/ফ্ল্যাশ এবং Serial Monitor-এ রিয়েল-টাইম টেস্ট করার ধাপে ধাপে নির্দেশিকা।*

---

## ১. বর্তমান ফার্মওয়্যারে যা রেডি আছে বনাম যা যোগ করতে হবে

### ১.১ [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)-তে ইতিমধ্যে ইমপ্লিমেন্ট করা অংশসমূহ

| মডিউল | কোডের কনফিগারেশন / বিবরণ | অবস্থা |
| :--- | :--- | :--- |
| **ADC স্যাম্পলিং** | `GPIO4` (`kAdcPin = 4`), `360 Hz` (`kSampleRate = 360`), `analogReadResolution(12)`, `ADC_11db` | সক্রিয় |
| **ডিজিটাল ফিল্টার চেইন** | `0.5 Hz` High-Pass (`g_hp`) → `40 Hz` Low-Pass (`g_lp`) → **`50 Hz` Notch (`g_notch`)** | সক্রিয় |
| **রোলিং নরমালাইজেশন** | `10 সেকেন্ড` (`kZscoreBufferSec = 10.0f`, `kZscoreLen = 3600`) রোলিং Z-score বাফার (`g_hist`) | সক্রিয় |
| **R-peak ও বিট উইন্ডো** | ডেরিভেটিভ + অ্যাডাপ্টিভ থ্রেশহোল্ড, `kRefractoryMs = 250`, উইন্ডো `144` আগে + `216` পরে = `360` স্যাম্পল | সক্রিয় |
| **RR ফিচার হিসাব** | শেষ `6`টি R-peak (`g_r_ms[6]`) থেকে `rr_pre`, `rr_post`, `rr_local`, `rr_ratio` (`kRrMean = 0.8f`, `kRrStd = 0.3f`) | সক্রিয় |
| **TFLite Micro ইনফারেন্স** | `INT8` মডেল এক্সিকিউশন (`kTensorArenaSize = 48 * 1024`), ক্লাস `0=N, 1=S, 2=V` | সক্রিয় |
| **Serial আউটপুট** | `115200` baud-এ প্রতি বিটে `BEAT <N/S/V> conf=0.xx rr_pre=0.xxs rr_post=0.xxs` প্রিন্ট | সক্রিয় |

### ১.২ পূর্ণাঙ্গ ডিভাইসের জন্য পরবর্তী ফার্মওয়্যার আপডেটে যা যোগ করতে হবে

বর্তমান [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) বেসিক সিরিয়াল ইনফারেন্স প্রোটোটাইপ হিসেবে তৈরি। পূর্ণাঙ্গ পোর্টেবল ডিভাইসের জন্য নিচের মডিউলগুলো পরবর্তীতে স্কেচে যুক্ত করতে হবে:

1. **`AD8232 LO+` / `LO-` এবং SQI Gate:** ইলেকট্রোড খুলে গেলে বা সিগন্যাল স্যাচুরেট হলে ইনফারেন্স স্কিপ করা এবং সতর্কবার্তা দেখানো।
2. **Rate & HRV Engine:** রিয়েল-টাইম BPM হিসাব করে Bradycardia (`< 60 BPM`) ও Tachycardia (`> 100 BPM`) ফ্ল্যাগ করা।
3. **OLED ডিসপ্লে, Buzzer ও Push Button:** লাইভ ওয়েভফর্ম/BPM/স্ট্যাটাস OLED-এ প্রদর্শন এবং অস্বাভাবিক বিটে অ্যালার্ট সাউন্ড।
4. **Battery % মনিটরিং:** `3.7V LiPo + TP4056 + MT3608 5V Boost` থেকে ভোল্টেজ ডিভাইডার দিয়ে ব্যাটারি চার্জ শতাংশ হিসাব।
5. **Wi-Fi AP / WebSocket:** ওয়েব ড্যাশবোর্ডের (`website/`) সাথে লাইভ ডেটা স্ট্রিমিং।
6. **৭-ক্লাস Beat (`beat7`), ৬-ক্লাস Rhythm (`rhythm`) ও Pattern Rules:** `LBBB/RBBB/F/Q`, `AFib/AFL/Brady/Tachy/Other` এবং `VT`, `Bigeminy`, `Sinus Pause` লজিক ফার্মওয়্যারে সমন্বয় করা।

---

## ২. অপ্টিমাইজ করা নতুন মডেল ফার্মওয়্যারে বসানো (`model.h`)

বর্তমানে [deploy/esp32/CardioEdgeAI/model.h](../deploy/esp32/CardioEdgeAI/model.h)-এ ইতিমধ্যেই [plain_6_model.h](../models/optimized_models/headers/plain_6_model.h) (`24,096 bytes`, `23.5 KB`) যুক্ত রয়েছে। অপ্টিমাইজকৃত হেডার ফাইলসমূহ—যেমন [plain_6_model.h](../models/optimized_models/headers/plain_6_model.h) (`24,096 bytes`) ও [plain_7_model.h](../models/optimized_models/headers/plain_7_model.h) (`22,904 bytes`)—উভয়েরই:

- C অ্যারের নাম: `cardioedge_model_data[]` (`#ifndef CARDIOEDGE_MODEL_H_`)
- ইনপুট ও আউটপুট টেনসর অর্ডার (`beat` / `beat7` / `rhythm` মডেলের ক্ষেত্রে ইনপুট একই):
  - `input(0)`: `window_int8` — `[1, 360, 1]` (`int8`)
  - `input(1)`: `rr_int8` — `[1, 4]` (`int8`)
  - `output(0)`: `Identity_int8` — `[1, 3]` (`beat`: `N/S/V`), `[1, 7]` (`beat7`: `N/L/R/S/V/F/Q`), অথবা `[1, 6]` (`rhythm`)

এগুলো [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L99-L102)-এর বর্তমান ৩-ক্লাস `beat` টেনসর অর্ডারের সাথে সরাসরি সামঞ্জস্যপূর্ণ (`beat7` বা `rhythm` ব্যবহার করলে স্কেচের আউটপুট ক্লাস সংখ্যা ও লেবেল অ্যারে সে অনুযায়ী আপডেট করতে হয়)।

### নতুন মডেল কপি করার কমান্ড

যেমন মডেল `6` (`plain_6_model.h`) বা অন্য কোনো ট্যাগড হেডার ব্যবহার করতে চাইলে:

```bash
cd CardioEdgeAI
cp models/optimized_models/headers/plain_6_model.h deploy/esp32/CardioEdgeAI/model.h
```

*(মডেল `7` ব্যবহার করতে চাইলে `plain_6_model.h`-এর জায়গায় `plain_7_model.h` কপি করুন।)*

### (ঐচ্ছিক) ডেস্কটপে C++ সিনট্যাক্স যাচাই

Arduino IDE-তে ফ্ল্যাশ করার আগে হেডার ও স্কেচে কোনো C++ কম্পাইল এরর আছে কি না তা [tools/ino_syntax_check.sh](../tools/ino_syntax_check.sh) দিয়ে পরীক্ষা করা যায় (এর জন্য আগে `tools/tflm_build.sh` দিয়ে TFLite Micro সোর্স ক্লোন করা থাকতে হবে):

```bash
./tools/ino_syntax_check.sh
```

---

## ৩. হার্ডওয়্যার উপকরণ ও ওয়্যারিং সেটআপ

### ৩.১ প্রয়োজনীয় হার্ডওয়্যার

| কম্পোনেন্ট | কাজ |
| :--- | :--- |
| **ESP32-S3 DevKitC** | মূল MCU (`512 KB SRAM`, Wi-Fi/BLE, `3.3V` লজিক) |
| **AD8232 ECG Breakout** | Single-lead অ্যানালগ ফ্রন্ট-এন্ড (৩-ইলেকট্রোড ইনপুট) |
| **Ag/AgCl ইলেকট্রোড + ৩-লিড ক্যাবল** | `RA`, `LA`, `RL` ত্বক থেকে ECG সিগন্যাল সংগ্রহ |
| **জাম্পার তার ও ব্রেডবোর্ড** | প্রাথমিক প্রোটোটাইপ সংযোগের জন্য |
| **পোর্টেবল ব্যাটারি সার্কিট (লাইভ হিউম্যান টেস্টের জন্য)** | `3.7V LiPo + TP4056 চার্জার + MT3608 5V Boost` বা isolated USB ব্যাটারি ব্যাংক |

### ৩.২ পিন কানেকশন (`AD8232` ↔ `ESP32-S3`)

| AD8232 পিন | ESP32-S3 পিন | মন্তব্য |
| :--- | :--- | :--- |
| `3.3V` | `3V3` | সেন্সরের পাওয়ার সাপ্লাই (**কখনো `5V`-এ সংযোগ দেবেন না**) |
| `GND` | `GND` | কমন গ্রাউন্ড |
| `OUTPUT` | `GPIO 4` | অ্যানালগ ECG আউটপুট ([CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L37)-এ `kAdcPin = 4`) |
| `LO+` | *(ফাঁকা — পরবর্তী আপডেটে `GPIO 5` বা নির্ধারিত GPIO)* | Lead-off (+) স্ট্যাটাস পিন |
| `LO-` | *(ফাঁকা — পরবর্তী আপডেটে `GPIO 6` বা নির্ধারিত GPIO)* | Lead-off (-) স্ট্যাটাস পিন |
| `SDN` | ফাঁকা (অথবা `3V3`) | Shutdown কন্ট্রোল (ফাঁকা রাখলে চিপ চালু থাকে) |

### ৩.৩ শরীরে ইলেকট্রোড স্থাপন (Modified Lead II কনফিগারেশন)

| লিড | অবস্থান | স্থাপন নির্দেশিকা |
| :--- | :--- | :--- |
| **RA (Right Arm)** | ডান কাঁধ / ডান কলারবোনের ঠিক নিচে | ত্বক পরিষ্কার করে নেগেটিভ ইলেকট্রোড প্যাড বসান |
| **LA (Left Arm)** | বাম দিকের নিচের পাঁজরের কাছে (V5-অবস্থান / বাম বুকের নিচে) | কমন ডেটাসেটের `MLII / Lead II` অক্ষের সাথে মিল রেখে পজিটিভ প্যাড বসান |
| **RL (Right Leg)** | ডান দিকের নিচের পাঁজর / পেটের ডান পাশে | রেফারেন্স/গ্রাউন্ড ইলেকট্রোড |

- সিগন্যালে পেশীর নয়েজ (`EMG`) ও বেসলাইন ওয়ান্ডার কমাতে ইলেকট্রোড লাগানোর আগে অ্যালকোহল সোয়াব বা শুকনো কাপড় দিয়ে ত্বক মুছে নিন এবং রেকর্ডিংয়ের সময় স্থির হয়ে বসে বা শুয়ে থাকুন।

### ৩.৪ ⚠️ ইলেকট্রিক্যাল সেফটি সতর্কতা (অবশ্যই পালনীয়)

1. এটি একটি **গবেষণামূলক প্রোটোটাইপ**—ক্লিনিক্যাল বা মেডিকেল ডায়াগনসিস ডিভাইস হিসেবে ব্যবহার করবেন না।
2. মানবদেহে ইলেকট্রোড সংযুক্ত থাকা অবস্থায় **কখনোই মেইনস/AC ওয়াল চার্জার বা AC-সংযুক্ত কম্পিউটার থেকে ESP32-এ পাওয়ার দেবেন না**।
3. USB Serial-এ টেস্ট করার সময় **কম্পিউটারের AC অ্যাডাপ্টার খুলে কেবল নিজস্ব ব্যাটারি দিয়ে** চালাবেন, অথবা ডিভাইসটি সম্পূর্ণ বিচ্ছিন্ন **ব্যাটারি পাওয়ারে** চালাবেন।

---

## ৪. ফার্মওয়্যার কম্পাইল, ফ্ল্যাশ ও টেস্ট (Arduino IDE অথবা PlatformIO / CLI)

ফার্মওয়্যার আপলোডের জন্য **Arduino IDE**, **PlatformIO (VS Code Extension)**, অথবা **`arduino-cli`**—যেকোনো একটি ব্যবহার করা যায়:

### ৪.১ বিকল্প ক — Arduino IDE 2.x

1. **ESP32 বোর্ড প্যাকেজ ইনস্টল:**
   - `Tools → Board → Boards Manager...` খুলুন।
   - `esp32` লিখে সার্চ করে **`esp32` by Espressif Systems** ইনস্টল করুন।
2. **TFLite Micro লাইব্রেরি ইনস্টল:**
   - `Sketch → Include Library → Manage Libraries...` খুলুন।
   - **`TensorFlowLite_ESP32`** সার্চ করে ইনস্টল করুন।
3. **স্কেচ ওপেন ও বোর্ড সিলেক্ট:**
   - `File → Open` দিয়ে `deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino` খুলুন (একই ডিরেক্টরির `model.h` স্বয়ংক্রিয়ভাবে অন্তর্ভুক্ত হবে)।
   - `Tools → Board` থেকে **`ESP32S3 Dev Module`** (অথবা আপনার ব্যবহৃত নির্দিষ্ট ESP32-S3 বোর্ড) এবং `Tools → Port` থেকে সঠিক USB পোর্ট নির্বাচন করুন।
4. **Upload:**
   - **Upload** বাটনে ক্লিক করে ফার্মওয়্যার ফ্ল্যাশ করুন। (ফ্ল্যাশ শুরু না হলে ESP32-S3 বোর্ডের `BOOT` বাটন ধরে রেখে `RST/EN` একবার প্রেস করে Upload দিন।)

### ৪.২ বিকল্প খ — PlatformIO (VS Code Extension — Arduino IDE ছাড়াই)

VS Code-এর ভেতরেই বিল্ড, ফ্ল্যাশ ও সিরিয়াল মনিটর চালাতে চাইলে:

1. VS Code-এ **PlatformIO IDE** এক্সটেনশন ইনস্টল করুন।
2. প্রজেক্টের জন্য `platformio.ini` কনফিগারেশন ব্যবহার করুন:
   ```ini
   [env:esp32-s3]
   platform = espressif32
   board = esp32-s3-devkitc-1
   framework = arduino
   monitor_speed = 115200
   lib_deps =
     TensorFlowLite_ESP32
   ```
3. `src/` ফোল্ডারে `CardioEdgeAI.ino` (অথবা `main.cpp` হিসেবে `#include <Arduino.h>` সহ) ও `model.h` রেখে VS Code-এর নিচের স্ট্যাটাস বার থেকে **Build (✓)**, **Upload (→)** এবং **Serial Monitor (🔌)** অথবা টার্মিনালে `pio run -t upload && pio device monitor` চালান।

### ৪.৩ বিকল্প গ — `arduino-cli` (টার্মিনাল থেকে, কোনো GUI ছাড়াই)

```bash
arduino-cli core update-index
arduino-cli core install esp32:esp32
arduino-cli lib install "TensorFlowLite_ESP32"
arduino-cli compile --fqbn esp32:esp32:esp32s3 deploy/esp32/CardioEdgeAI
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3 deploy/esp32/CardioEdgeAI
```

*(উৎপাদনের সর্বোচ্চ স্পিড ও SIMD ভেক্টর অপ্টিমাইজেশনের জন্য ভবিষ্যতে `.ino` স্কেচকে Espressif-এর অফিশিয়াল **`ESP-IDF`**-এ পোর্ট করা সম্ভব।)*

### ৪.৪ Serial Monitor-এ টেস্ট ও যাচাই

1. Arduino IDE / PlatformIO-তে **Serial Monitor** (অথবা `.venv/bin/python -m serial.tools.miniterm /dev/ttyACM0 115200`) খুলুন এবং baud rate সেট করুন **`115200`**।
2. বোর্ড রিসেট হলে প্রিন্ট হবে:
   ```text
   CardioEdgeAI ready. Classes: 0=N 1=S 2=V
   ```
3. প্রথম **`10 সেকেন্ড`** রোলিং Z-score বাফার (`g_hist`, `3600` স্যাম্পল) পূর্ণ হবে।
4. বাফার পূর্ণ হওয়ার পর প্রতিটি শনাক্তকৃত হার্টবিটে নিচের ফরম্যাটে আউটপুট আসবে:
   ```text
   BEAT N conf=0.95 rr_pre=0.78s rr_post=0.80s
   ```
   - `N` = Normal, `S` = Supraventricular (PAC/SVEB), `V` = Ventricular (PVC/VEB)
   - `conf` = Softmax প্রোবাবিলিটি কনফিডেন্স (`0.00` – `1.00`)
   - `rr_pre`, `rr_post` = পূর্ববর্তী ও পরবর্তী RR ইন্টারভ্যাল (সেকেন্ডে)

---

## ৫. হার্ডওয়্যার টেস্টের সময় সাধারণ সমস্যা ও সমাধান

| সমস্যা | সম্ভাব্য কারণ | সমাধান |
| :--- | :--- | :--- |
| **`BEAT` প্রিন্ট হচ্ছে না বা এলোমেলো প্রিন্ট** | ইলেকট্রোড আলগা বা `GPIO4` লুজ কানেকশন | `RA/LA/RL` প্যাড বদলান; `AD8232 OUTPUT -> GPIO4` ও `3.3V/GND` যাচাই করুন |
| **প্রচণ্ড `50 Hz` নয়েজ** | মেইনস লাইনের কাছাকাছি বা শরীর নড়াচড়া | কম্পিউটার চার্জার বিচ্ছিন্ন করুন, `GND` কানেকশন দৃঢ় করুন, নড়াচড়া বন্ধ রাখুন |
| **`Invoke` বা `AllocateTensors` ফেইল** | নতুন মডেলের জন্য `kTensorArenaSize` কম পড়া বা ভুল অপারেটর | [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino#L38)-এ `kTensorArenaSize` বাড়িয়ে `64 * 1024` বা `96 * 1024` দিয়ে চেষ্টা করুন |
| **ফ্ল্যাশ এরর / পোর্ট না পাওয়া** | ESP32-S3-এ `USB CDC On Boot` বা `BOOT` মোড | `Tools → USB CDC On Boot: Enabled` সেট করুন অথবা `BOOT + RST` দিয়ে ফ্ল্যাশ করুন |
