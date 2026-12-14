# মডেল প্রশিক্ষণ-পরবর্তী ধাপসমূহ: Optimization থেকে ESP32-S3 ডিপ্লয়েমেন্ট

*স্থানীয় কম্পিউটার বা Google Colab GPU-তে `float32` মডেল (`beat`, `beat7`, ও `rhythm`) প্রশিক্ষণ সম্পন্ন হওয়ার পর থেকে সেটিকে অপ্টিমাইজ, যাচাই এবং ESP32-S3 হার্ডওয়্যারে আপলোড করা পর্যন্ত কারিগরি কর্মপদ্ধতি।*

---

## মৌলিক কার্যপ্রণালী

ESP32-S3 মাইক্রোকন্ট্রোলারে সরাসরি মডেল প্রশিক্ষণ করা হয় না, এবং পূর্ণ-প্রিসিশন `.keras` (`float32`) মডেলও সরাসরি বোর্ডে চালানো হয় না। প্রথমে **স্থানীয় কম্পিউটার বা Google Colab GPU-তে** `float32` মডেল প্রশিক্ষণ করে সেটিকে **Full-INT8 (`int8.tflite`)** বা **C-array**-তে কমপ্রেস ও যাচাই করার পর C হেক্স হেডার আকারে ফার্মওয়্যারে ফ্ল্যাশ করা হয়:

`Training (float32 .keras)` → `INT8 Quantization (.tflite)` → `Accuracy & Robustness Verification` → `TFLM RAM/Operator Check` → `C Header Export (model.h)` → `ESP32-S3 Firmware Flash & On-Board Benchmark`

---

## ধাপে ধাপে কারিগরি প্রক্রিয়া

### ধাপ ১: Optimization ও Full-INT8 Quantization (`float32` → `int8.tflite`)

- **লক্ষ্য:** বড় `.keras` (`~113 KB+` float32) এবং `float32.tflite` মডেলকে **Post-Training Full-Integer Quantization (INT8)**-এর মাধ্যমে ক্ষুদ্র `int8.tflite` (যেমন Model `6`-এ `23.5 KB`, Model `7`-এ `22.4 KB`)-এ রূপান্তর করা, যাতে ফ্ল্যাশ মেমোরি ও ইনফারেন্স সময় কমে এবং ESP32-তে ইন্টিজার কার্নেলে চলে।
- **ক্যালিব্রেশন নিয়ম:** প্রশিক্ষণ সেটের **`2,000`টি stratified calibration বিট** ব্যবহার করা হয় (যেখানে সংখ্যালঘু শ্রেণি সীমাবদ্ধ রাখা হয়; `beat`, `beat7`, ও `rhythm` তিনটি টাস্কেই প্রযোজ্য)।
- **এক্সিকিউশন:**
  - `src/models/train_common_nn.py` প্রশিক্ষণ শেষে স্বয়ংক্রিয়ভাবে `model.keras`, `float32.tflite` এবং `int8.tflite` তৈরি করে।
  - Google Colab থেকে প্রাপ্ত কোনো মডেলে INT8 অনুপস্থিত থাকলে স্থানীয় কম্পিউটারে নিচের কমান্ডে INT8 তৈরি ও টাইমিং সম্পন্ন হয়:
    ```bash
    tools/colab_takeback.sh
    # অথবা সরাসরি একক মডেলের জন্য:
    .venv/bin/python -I src/models/train_common_nn.py --task <beat|beat7|rhythm> --quantize --bench --models <model_keys>
    ```

### ধাপ ২: Quantization-পরবর্তী Accuracy ও Robustness যাচাই (`Before vs After`)

- **লক্ষ্য:** Full-INT8 কমপ্রেশনের ফলে মডেলের `Macro-F1` বা নির্দিষ্ট ক্লাসের (`S` / `V`) নির্ভুলতা নষ্ট হয়েছে কি না তা নিশ্চিত করা (যেমন `Depthwise` স্তর অনেক সময় PTQ-তে সংবেদনশীল হতে পারে)।
- **কমান্ডসমূহ:**
  ```bash
  .venv/bin/python -I src/evaluation/noise_robustness.py
  .venv/bin/python -I src/evaluation/noise_robustness.py --tag aug
  .venv/bin/python -I src/evaluation/test_c_by_database.py
  .venv/bin/python -I src/evaluation/test_c_by_database.py --tag aug
  .venv/bin/python -I src/evaluation/common_report.py
  ```
- **সিদ্ধান্ত মানদণ্ড:** `test A–D` সেটে `float32` (`before`) ও `INT8` (`after`)-এর `Macro-F1` প্রায় সমান থাকতে হবে এবং `--augment all` চালে নয়েজ ও উল্টো পোলারিটিতে পারফরম্যান্স স্থিতিশীল থাকতে হবে।

### ধাপ ৩: TFLite Micro (TFLM) Operator ও Memory Arena যাচাই

- **লক্ষ্য:** ডিস্কে তৈরি হওয়া `int8.tflite` মডেলটির সব অপারেটর ESP32-র `TensorFlowLite_ESP32` লাইব্রেরি সাপোর্ট করে কি না এবং রানটাইম অ্যাক্টিভেশন বাফার অনুমোদিত SRAM সীমার মধ্যে থাকে কি না তা যাচাই করা।
- **কমান্ডসমূহ:**
  ```bash
  tools/tflm_build.sh
  .venv/bin/python src/evaluation/tflm_arena.py --binary <path> --version <commit>
  ```
- **সীমা:** [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)-তে নির্ধারিত `kTensorArenaSize = 48 * 1024` (`48 KB`) বাফারের ভেতরেই মডেলের `arena` (যেমন Model `6`-এ `13.2 KB`, Model `7`-এ `17.1 KB`, Model `8`-এ `19.3 KB`) ফিট হতে হবে। `beat7` এবং `6-Class Rhythm` (`--task rhythm`) একসাথে চালানোর ক্ষেত্রে উভয় মডেলের সম্মিলিত SRAM বাজেট Wi-Fi ও Web Dashboard-এর সাথে মিলিয়ে পরিমাপ করতে হবে।

### ধাপ ৪: C Header Array (`model.h`)-এ কনভার্ট

- **লক্ষ্য:** Arduino / C++ ফার্মওয়্যার সরাসরি `.tflite` বাইনারি ফাইল রিড করে না; তাই `int8.tflite` ফাইলটিকে বাইট-অ্যারে (`const unsigned char cardioedge_model_data[]` ও `cardioedge_model_len`) হিসেবে C হেডারে রূপান্তর করা হয়।
- **কমান্ড:**
  ```bash
  .venv/bin/python deploy/tflite/export_model_header.py --model models/trained_models/deploy/<model>/int8.tflite
  ```
- **ফলাফল:** স্ক্রিপ্টটি স্বয়ংক্রিয়ভাবে [model.h](../deploy/esp32/CardioEdgeAI/model.h) ফাইলটি আপডেট করে।

### ধাপ ৫: Firmware সংযোজন ও ESP32-S3 বোর্ডে ফ্ল্যাশ (Upload)

- **ফার্মওয়্যার সমন্বয় ([CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)):**
  - নতুন `model.h` যুক্ত করার পাশাপাশি `0.5–40 Hz` biquad ফিল্টারের সাথে **`50 Hz` notch** (`g_notch`) ফিল্টার এবং `10 s` রোলিং Z-score (`kZscoreBufferSec = 10`) সক্রিয় রাখা।
  - **`SQI Gate`**, **`Rate & HRV Engine`**, **Multi-Beat Pattern Rules** (`VT, Bigeminy, Pause, SVT`), `6-Class Rhythm` (`--task rhythm`) / `beat7` (`N, L, R, S, V, F, Q`), OLED ডিসপ্লে ও Web Dashboard কোড সংযুক্ত করা।
- **বোর্ড আপলোড:** Arduino IDE বা PlatformIO-এর মাধ্যমে ESP32-S3 DevKitC বোর্ডে (`GPIO4` বা নির্বাচিত সেন্সর ইন্টারফেসসহ) কোড কম্পাইল ও ফ্ল্যাশ করা।

### ধাপ ৬: অন-বোর্ড হার্ডওয়্যার ও ল্যাব ভ্যালিডেশন

- **ডিভাইস বেঞ্চমার্কিং:** বাস্তব ESP32-S3 হার্ডওয়্যারে প্রতিটি বিট/উইন্ডো প্রসেস করার **Inference Latency (`ms`)**, প্রকৃত **RAM / Flash Footprint (`KB`)**, এবং চলমান **Power Consumption (`mW`)** পরিমাপ করা।
- **ক্লিনিক্যাল যাচাই:** ল্যাবে `Bionet CardioTouch 3000` থেকে সংগৃহীত রেকর্ডিংয়ের বিপরীতে অফলাইন (`src/evaluation/live_analyze.py`) ও লাইভ ডিভাইসের `BPM`, `Beat` (`beat`/`beat7`), `Rhythm` (`6` শ্রেণি) ও প্যাটার্ন ফলাফল তুলনা করা।

---

## বিশেষ মডেলের ক্ষেত্রে ব্যতিক্রম

| ধরন | ডিপ্লয়েমেন্ট পদ্ধতি |
|---|---|
| **Rule-Based মডিউল (`SQI Gate`, `Rate & HRV Engine`)** | কোনো ট্রেইনিং, Quantization বা `model.h` প্রয়োজন নেই; অফলাইন যাচাইয়ের পর সরাসরি C++ লজিক হিসেবে `CardioEdgeAI.ino`-তে যুক্ত হয়। |
| **Classical C-Port (`1` LogReg, `4l` Linear SVM, `2-MCU` RF)** | `.tflite`-এর বদলে `int8` ওয়েট/থ্রেশহোল্ড অ্যারে (`train_common_classical.py`-এর numpy পোর্ট) সরাসরি C ফাংশন হিসেবে ফার্মওয়্যারে ব্যবহার করা হয়। |
