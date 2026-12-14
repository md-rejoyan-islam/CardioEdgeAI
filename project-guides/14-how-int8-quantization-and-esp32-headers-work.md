# ESP32-S3-এর জন্য মডেল Optimization ও কনভার্শন নির্দেশিকা

*ট্রেইনকৃত `float32` / `float64` মডেলসমূহকে ESP32-S3 মাইক্রোকন্ট্রোলারের সীমিত Flash ও SRAM-এ চালানোর উপযোগী Full-INT8 (`.tflite`), C-array (`int8`), এবং Arduino হেডার (`model.h`) ফরম্যাটে অপ্টিমাইজ করার কারিগরি পদ্ধতি ও ধাপসমূহ।*

---

## ১. Optimization-এর কারিগরি পদ্ধতিসমূহ

প্রজেক্টের মডেলগুলোর ধরন অনুযায়ী দুটি পৃথক Optimization পদ্ধতি প্রয়োগ করা হয়:

### ১.১ Neural নেটওয়ার্ক (`5, 6, 7, 8, 9, 10kd` — `beat`, `beat7` ও `rhythm`) → Full-INT8 Quantization (`.tflite`)

1. **MCU-বান্ধব অপারেটর ও লেয়ার গঠন ([candidates.py](../src/models/candidates.py)):**
   - প্রথম কনভোলিউশন স্তরে `Conv1D`-এর পরিবর্তে **`Conv2D` with `(1, k)` kernel** ও `(batch, 1, 360, 1)` ইনপুট শেপ ব্যবহৃত হয়, কারণ TFLite-এর INT8 কোয়ান্টাইজার `Conv1D` দিয়ে শুরু হওয়া গ্রাফ ক্যালিব্রেট করতে পারে না।
   - সিকোয়েন্স মডেল `9`-এ Keras-এর বিল্ট-ইন RNN লুপের বদলে **Unrolled GRU** এবং `10`-এ `REDUCE_PROD` এড়াতে custom **`AttentionProduct`** ও **`Stack`** লেয়ার ব্যবহৃত হয়।
2. **Post-Training Full-Integer Quantization ([common_bench.py](../src/evaluation/common_bench.py)):**
   - `train_common_nn.py` ও `common_bench.convert(..., int8=True)` ফাংশনে `tf.lite.Optimize.DEFAULT`, `TFLITE_BUILTINS_INT8`, `inference_input_type = tf.int8` এবং `inference_output_type = tf.int8` প্রয়োগ করা হয় (`--task beat` `[1, 3]`, `--task beat7` `[1, 7]`, এবং `--task rhythm` `[1, 6]`)।
   - এর ফলে শুধু ওয়েট নয়—**ইনপুট, ওয়েট, অ্যাক্টিভেশন ও আউটপুট—সবকিছু 32-bit float থেকে 8-bit integer (`int8`)**-এ রূপান্তরিত হয়। এতে `.keras` / `float32.tflite` থেকে সাইজ ~`4×–9×` কমে Model `6`-এ `23.5 KB` (`24,096 B`) ও Model `7`-এ `22.4 KB` (`22,904 B`)-এ নেমে আসে।
3. **Stratified Calibration ও ইনপুট অর্ডার সমন্বয় ([train_common_nn.py](../src/models/train_common_nn.py)):**
   - ট্রেইনিং সেট থেকে **`2,000`টি stratified calibration বিট** (সংখ্যালঘু শ্রেণি ক্যাপড) ব্যবহার করে প্রতিটি স্তরের অ্যাক্টিভেশন রেঞ্জ নির্ধারণ করা হয়, যাতে বিরল `S`, `V` বা `F/Q` শ্রেণির সংবেদনশীলতা নষ্ট না হয়।
   - TFLite গ্রাফে ইনপুট ক্রম মডেলের ক্রম থেকে ভিন্ন হওয়ায় (`rr` আগে, `window` পরে), `common_bench.convert` ইনপুট নাম অনুযায়ী স্যাম্পলগুলো সাজিয়ে ক্যালিব্রেট করে।
4. **Knowledge Distillation (`10 → 10kd`):**
   - ভারী ৫-বিটের `Transformer (10)` সরাসরি MCU-তে চালানোর পরিবর্তে তার লজিট থেকে (`α=0.5, τ=4.0`) ছোট `Two-Branch CNN+RR (10kd)` মডেলে জ্ঞান স্থানান্তর করে সেটিকে `~23.5 KB` `INT8`-এ নামানো হয়।

### ১.২ Classical মডেলসমূহ (`1, 4l, 2-MCU`) → Integer C-Port

- [train_common_classical.py](../src/models/train_common_classical.py) (`--task beat|beat7|rhythm`) টিউনড ৩৫টি স্ট্যান্ডার্ডাইজড ফিচারকে একক স্কেলে **`int8` গ্রিডে (`-127..127`)** কোয়ান্টাইজ করে:
  - **Linear (`1` Logistic Regression, `4l` Linear SVM):** `int8` ওয়েট ও `int32` বায়াস অ্যারে (`beat` ৩-ক্লাসে `413 B` – `< 1 KB` flash)।
  - **Random Forest MCU (`2-MCU`):** `300`-গাছের বদলে `100`-গাছের depth-capped (`10 / 12 / 14`) ফরেস্টে ট্রি-থ্রেশহোল্ড `int8` গ্রিডে এবং leaf মান `float16`-এ রাখা হয়।

---

## ২. কার্যকরী ধাপসমূহ (প্রশিক্ষণের পর থেকে ESP32-S3)

`train_common_nn.py` প্রশিক্ষণের সময়েই `int8.tflite` তৈরি করে। Colab বা স্থানীয় কম্পিউটারে প্রশিক্ষণের পর ESP32-S3-এ চূড়ান্ত করার জন্য নিচের ৪টি ধাপ অনুসরণ করতে হয়:

### ধাপ ১: আনপ্যাক, Optimization ও `models/optimized_models/` ফোল্ডারে সংরক্ষণ
Colab থেকে নামানো `.zip` বা `live-*.zip` ফাইলগুলো `~/Downloads/` বা `CardioEdgeAI/`-এ রেখে নির্বাহ করুন:

```bash
cd CardioEdgeAI
./tools/colab_takeback.sh
# অথবা আগে থেকে থাকা সব beat/beat7/rhythm মডেল অপ্টিমাইজ করতে:
.venv/bin/python -I tools/optimize_models.py
```

- কোনো মডেলে Colab-এ INT8 কোয়ান্টাইজেশন সম্পন্ন না হয়ে থাকলে `colab_takeback.sh` স্বয়ংক্রিয়ভাবে স্থানীয় কম্পিউটারে `--quantize` চালিয়ে `int8.tflite` তৈরি করে, লোকাল CPU-তে Latency পরিমাপ করে, এবং `trained_models/` ও `rhythm_models/` উভয়ের অপ্টিমাইজড ফাইল ও রিপোর্ট `CardioEdgeAI/models/optimized_models/` ফোল্ডারে সংরক্ষণ করে ওয়েবসাইটের ডেটা হালনাগাদ করে।

### ধাপ ২: Before vs After তুলনা ও সেরা Edge মডেল নির্বাচন
ওয়েব ড্যাশবোর্ডে (`./tools/launch_web.sh` → `http://localhost:8080/models.html`-এর **⚡ Optimized Models (ESP32-S3)** ও **⇄ Comparison** ট্যাব) অথবা `models/optimized_models/reports/optimization_summary.json`-এ যাচাই করুন:
- **Optimization Stage = `After optimization (INT8 / C-port)`** অবস্থায় কোন মডেলটি (`deploy/6`, `deploy/7`, বা `aug/10kd`) `float32`-এর তুলনায় সর্বনিম্ন accuracy-ক্ষয়সহ সর্বোচ্চ `Macro-F1`, বেশি Compression Ratio এবং কম `Size`/`Latency` দিচ্ছে।

### ধাপ ৩: TFLite Micro (TFLM) Operator ও RAM Arena যাচাই

```bash
./tools/tflm_build.sh
.venv/bin/python src/evaluation/tflm_arena.py --binary <path> --version <commit>
```

- নিশ্চিত করতে হবে নির্বাচিত মডেলের সব অপারেটর TFLM সাপোর্টেড এবং রানটাইম অ্যাক্টিভেশন বাফার [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)-এর `kTensorArenaSize` (`48 * 1024 = 48 KB`) সীমার ভেতরে ফিট হয়।

### ধাপ ৪: চূড়ান্ত `model.h` ফার্মওয়্যারে বসানো ও ESP32-S3-এ ফ্ল্যাশ
`models/optimized_models/headers/` থেকে নির্বাচিত মডেলের হেডারটি (`<tag>_<key>_model.h`) সরাসরি `deploy/esp32/CardioEdgeAI/model.h`-এ কপি করুন অথবা নিচের কমান্ডে এক্সপোর্ট করুন:

```bash
.venv/bin/python deploy/tflite/export_model_header.py --model models/optimized_models/models/deploy/6/int8.tflite
```

*(প্রয়োজন অনুযায়ী `models/optimized_models/models/<tag>/<model_key>/int8.tflite` পাথ প্রদান করুন।)*

- এরপর Arduino IDE বা PlatformIO দিয়ে [CardioEdgeAI.ino](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) (সঙ্গে `50 Hz notch`, `SQI Gate`, `Rate Engine`) ESP32-S3 বোর্ডে কম্পাইল ও আপলোড করুন।

---

## ৩. Optimization-এর পর প্রাপ্ত ফাইল ফরম্যাট ও ফোল্ডার কাঠামো

Optimization সম্পন্ন হলে `CardioEdgeAI/models/optimized_models/` ফোল্ডার এবং ওয়েবসাইটে নিচের ফরম্যাটগুলোতে ফাইল তৈরি হয়:

| ফাইল ফরম্যাট | লোকেশন ও ফাইলের নাম | বিবরণ ও ব্যবহার |
|---|---|---|
| **`.tflite`** *(Full-INT8 FlatBuffer)* | `models/optimized_models/models/<tag>/<model_key>/int8.tflite` | TensorFlow Lite Micro ইঞ্জিনের জন্য `int8` ইনপুট/ওয়েট/অ্যাক্টিভেশন/আউটপুট বাইনারি (`~22–25 KB`)। |
| **`.h`** *(Arduino / ESP32 C Header)* | `models/optimized_models/headers/<tag>_<model_key>_model.h`<br>*(এবং ডিপ্লয়ে `deploy/esp32/CardioEdgeAI/model.h`)* | `int8.tflite`-এর হেক্সাডেসিমেল বাইট-অ্যারে (`alignas(16) const unsigned char cardioedge_model_data[]` ও `cardioedge_model_len`), যা সরাসরি ESP32-S3 C++ ফার্মওয়্যারে অন্তর্ভুক্ত হয়। |
| **`.json`** *(Optimization রিপোর্ট)* | `models/optimized_models/reports/optimization_summary.json` | প্রতিটি মডেলের `task` (`beat`/`beat7`/`rhythm`), Before vs After আকার, Compression Ratio, Accuracy, Macro-F1 (`Δ F1`), Latency, RAM Arena ও `ESP32_READY` / `PSRAM_ONLY` / `PC_ONLY` স্ট্যাটাস। |
| **Classical `int8` C-Port মেট্রিক্স & `.joblib`** | `models/optimized_models/reports/optimization_summary.json` এবং `models/(trained\|rhythm)_models/[<tag>/]<model_key>/model[_small].joblib` | Classical (`1, 4l, 2-MCU`) মডেলগুলোর `int8` ওয়েট/থ্রেশহোল্ড সিমুলেশন রিপোর্ট ও সংরক্ষিত `.joblib` আর্টিফ্যাক্ট। |
| **Web Dashboard ডেটা (`.json` ও `.js`)** | `website/data/models.json` ও `website/js/models-data.js` | ওয়েবসাইটের `models.html` (৩-ট্যাব ড্যাশবোর্ড) পেজে গ্রাফ ও টেবিল প্রদর্শনের জন্য স্বয়ংক্রিয়ভাবে রপ্তানিকৃত রিপোর্ট ডেটা। |
