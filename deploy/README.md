# `deploy/` ডিরেক্টরি গাইড (TFLite এক্সপোর্ট, বেঞ্চমার্ক ও ESP32-S3 ফার্মওয়্যার)

এই ফোল্ডারে `CardioEdgeAI` প্রজেক্টের প্রশিক্ষিত **`INT8 TFLite` মডেলকে মাইক্রোকন্ট্রোলারে চালানোর উপযোগী রূপে রূপান্তর, ল্যাটেন্সি বেঞ্চমার্কিং এবং রিয়েল-টাইম ESP32-S3 ফার্মওয়্যার ডিপ্লয়মেন্ট**-এর সমস্ত কোড সংরক্ষিত রয়েছে।

---

## ১. অভ্যন্তরীণ ফোল্ডার কাঠামো (Inner Folder Structure)

```text
deploy/
├── README.md                              # এই নির্দেশিকা ফাইল
├── esp32/                                 # ESP32-S3 (TFLite Micro) হার্ডওয়্যার ডিপ্লয়মেন্ট
│   ├── README.md                          # বোর্ড সেটআপ, BOM, মেমোরি বাজেট ও ফ্ল্যাশিং গাইড
│   └── CardioEdgeAI/
│       ├── CardioEdgeAI.ino               # মূল Arduino স্কেচ (Core 1: 360 Hz ECG+INT8; Core 0: UI/Wi-Fi)
│       ├── config_pins.h                  # পিনআউট (GPIO 4/5/6/7/8/9/15/16/17) ও ফিচার ফ্ল্যাগ
│       ├── battery_lut.h                  # ১১-পয়েন্ট LiPo ডিসচার্জ LUT (3.20–4.20V) ও EMA ফিল্টার
│       ├── clinical_engine.h              # Rate Engine (<60/>100 BPM) ও প্যাটার্ন রুল (VT/Bigeminy/Pause/SVT)
│       ├── oled_ui.h                      # 128×64 I2C SSD1306 ২-স্ক্রিন ও সতর্কবার্তা UI
│       ├── wifi_dashboard.h               # SoftAP (192.168.4.1) লাইভ ড্যাশবোর্ড ও CSV/JSON রিপোর্ট
│       ├── platformio.ini                 # esp32s3-serial ও esp32s3-full বিল্ড এনভায়রনমেন্ট
│       └── model.h                        # C-byte অ্যারে (`cardioedge_model_data[]`) আকারে INT8 মডেল
└── tflite/                                # TFLite থেকে C-হেডার এক্সপোর্ট ও বেঞ্চমার্ক স্ক্রিপ্ট
    ├── export_model_header.py             # .tflite -> deploy/esp32/CardioEdgeAI/model.h জেনারেটর
    └── benchmark.py                       # ল্যাপটপে (2-thread TFLite) বিট প্রতি ল্যাটেন্সি/থ্রুপুট মাপার স্ক্রিপ্ট
```

---

## ২. কোন ফোল্ডার ও ফাইল কী কাজ করে

| ফাইল / ফোল্ডার | মূল কাজ ও দায়িত্ব | ইনপুট / আউটপুট |
|---|---|---|
| **[`esp32/CardioEdgeAI/CardioEdgeAI.ino`](esp32/CardioEdgeAI/CardioEdgeAI.ino)** | **ESP32-S3 রিয়েল-টাইম ফার্মওয়্যার:** `GPIO4` (AD8232 OUT) থেকে `micros()` (`2778 us`) দিয়ে নির্ভুল `360 Hz` রেটে `12-bit` ADC রিড করে। এরপর `0.5–40 Hz` বাইকোয়াড ব্যান্ড-পাস + `50 Hz` নচ ফিল্টার, `5 s` ওয়ার্ম-আপ ও `ADC` ক্লিপিং/ফ্ল্যাট-সিগন্যাল (`SIGNAL_POOR`) গার্ড, ১০ সেকেন্ড (`3,600` স্যাম্পল) রোলিং z-score, এবং ডেরিভেটিভ R-peak (`250 ms` রিফ্র্যাক্টরি) দিয়ে `[144 + 216] = 360`-স্যাম্পল উইন্ডো ও `4`-টি RR ফিচার `INT8`-এ কোয়ান্টাইজ করে `N / S / V` ক্লাসিফাই করে। | আউটপুট: Serial Monitor (`115200 baud`)-এ `BEAT <N\|S\|V> conf=...` বা `SIGNAL_POOR` |
| **[`esp32/CardioEdgeAI/model.h`](esp32/CardioEdgeAI/model.h)** | **এমবেডেড মডেল হেডার:** `alignas(16) const unsigned char cardioedge_model_data[]` ও `cardioedge_model_len` আকারে `INT8 TFLite` মডেল ধারণ করে (বর্তমানে [`models/optimized_models/models/phase2/7/int8.tflite`](../models/optimized_models/models/phase2/7/int8.tflite), `24,096` বাইট)। হাতে সম্পাদনা করতে হয় না। | `CardioEdgeAI.ino` কম্পাইলের সময় `#include "model.h"` হিসেবে যুক্ত হয় |
| **[`esp32/README.md`](esp32/README.md)** | ESP32-S3 DevKitC + AD8232 ওয়্যারিং, BOM, Arduino IDE লাইব্রেরি (`TensorFlowLite_ESP32`), `48 KB` টেনসর অ্যারেনা বাজেট ও সেফটি নির্দেশনা। | রেফারেন্স ডকুমেন্টেশন |
| **[`tflite/export_model_header.py`](tflite/export_model_header.py)** | যেকোনো `.tflite` ফাইলকে Arduino/TFLite Micro-উপযোগী C-হেডার `deploy/esp32/CardioEdgeAI/model.h`-এ রূপান্তর করে (প্রাথমিকভাবে তৈরি হয়েছিল `models/phase5_cnn_int8.tflite`-এর জন্য; `--model` দিয়ে কমন ডেটাসেটের যেকোনো `int8.tflite` দেওয়া যায়)। | ইনপুট: `--model <path/to/int8.tflite>` <br> আউটপুট: [`esp32/CardioEdgeAI/model.h`](esp32/CardioEdgeAI/model.h) |
| **[`tflite/benchmark.py`](tflite/benchmark.py)** | **ল্যাপটপ রিপ্লে বেঞ্চমার্ক:** `N_TIME = 2,000` টেস্ট বিটে `tf.lite.Interpreter(num_threads=2)` চালিয়ে `mean`, `median`, `p95` ল্যাটেন্সি (ms/beat) এবং থ্রুপুট (beats/s) পরিমাপ করে (Phase 5 বেসলাইন স্ক্রিপ্ট)। | আউটপুট: কনসোলে অ্যাকিউরেসি স্মোক-চেক ও ল্যাটেন্সি রিপোর্ট |

---

## ৩. প্রশিক্ষিত মডেল থেকে ESP32-তে ডিপ্লয় করার সাধারণ ধাপ

> বর্তমানে প্রজেক্টের আধুনিক অপ্টিমাইজেশন পাইপলাইন হলো [`tools/optimize_models.py`](../tools/optimize_models.py), যা সব মডেলের জন্য [`models/optimized_models/headers/`](../models/optimized_models/README.md)-এ `_model.h` তৈরি করে এবং নির্বাচিত ডিপ্লয়েবল মডেলের হেডার `deploy/esp32/CardioEdgeAI/model.h`-এ হালনাগাদ করতে পারে।

```bash
# বিকল্প ১ (প্রস্তাবিত): সব মডেলের C-header ও ওয়েব রিপোর্ট একসাথে তৈরি করা
.venv/bin/python -I tools/optimize_models.py

# বিকল্প ২: নির্দিষ্ট কোনো .tflite সরাসরি deploy/esp32/CardioEdgeAI/model.h বা rhythm_model.h-এ এক্সপোর্ট করা
.venv/bin/python deploy/tflite/export_model_header.py \
  --model models/optimized_models/models/phase2/7/int8.tflite
.venv/bin/python deploy/tflite/export_model_header.py \
  --role rhythm --model models/rhythm_models/aug/9/int8.tflite
```

এরপর Arduino IDE ২.x-এ [`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](esp32/CardioEdgeAI/CardioEdgeAI.ino) ওপেন করে **ESP32S3 Dev Module** সিলেক্ট করে আপলোড করা উচিত এবং `115200` baud-এ Serial Monitor-এ আউটপুট যাচাই করতে হবে। যদি এই ফার্মওয়্যারটি বাস্তব হার্ডওয়্যারে ফ্ল্যাশ করা হয়, তবে সঠিক পিন ম্যাপিং (`LO+` / `LO-` / ব্যাটারি ডিভাইডার), ফ্ল্যাশ পার্টিশন ও `48 KB` অ্যারেনা সীমার বিষয়গুলো বিশেষভাবে খেয়াল রাখা আবশ্যক; বিস্তারিত হার্ডওয়্যার টেস্ট ও ফ্ল্যাশিং প্রক্রিয়া [`project-guides/22-how-to-flash-esp32-firmware-and-run-tests.md`](../project-guides/22-how-to-flash-esp32-firmware-and-run-tests.md) নথিতে সংরক্ষিত রয়েছে।
