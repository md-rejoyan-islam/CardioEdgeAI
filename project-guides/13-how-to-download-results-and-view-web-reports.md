# Colab/Drive থেকে মডেল ডাউনলোড, লোকাল সংরক্ষণ এবং ওয়েবসাইটে রিপোর্ট দেখার নির্দেশিকা

*Google Colab বা Google Drive থেকে ট্রেইনকৃত মডেলগুলো ডাউনলোড করা, প্রতিটি মডেলের ওয়েট ও `.json` ফলাফল একসাথে প্রজেক্টের `models/trained_models/` ফোল্ডারে সংরক্ষণ করা এবং আলাদা ওয়েব পেজ (`website/models.html`)-এ প্রতিটি মডেলের Accuracy, Latency ও Size রিপোর্ট দেখার পূর্ণাঙ্গ কর্মপদ্ধতি।*

---

## সামগ্রিক প্রবাহ

`Colab / Drive থেকে .zip ডাউনলোড` → `CardioEdgeAI/ অথবা ~/Downloads/-এ রাখা` → `tools/colab_takeback.sh (models/trained_models/-এ মডেল ও .json একসাথে আনপ্যাক + ল্যাপটপ Latency পরিমাপ + models/optimized_models/ ও ওয়েব ডেটা এক্সপোর্ট)` → `tools/launch_web.sh` → `http://localhost:8080/models.html`

---

## ধাপ ১: Colab / Google Drive থেকে ট্রেইন্ড মডেল ডাউনলোড

ট্রেইনিং সম্পন্ন হলে মনিটর সেলে **`ALL DONE`** এবং **`DEPLOY DONE`** দেখা যায় এবং ৩টি ফলাফল আর্কাইভ তৈরি হয়:

- `cardio_results_plain.zip` — Plain (unaugmented) মডেলসমূহ
- `cardio_results_aug.zip` — `--augment all --tag aug` মডেলসমূহ
- `cardio_results_deploy.zip` — `--deploy` এবং `--tag deploynoaug` মডেলসমূহ

### ডাউনলোডের দুটি মাধ্যম
1. **Google Drive থেকে:** ব্রাউজারে `My Drive/cardio_colab/` ফোল্ডার খুলে তিনটি `.zip` ফাইল সরাসরি ডাউনলোড করুন।
2. **সরাসরি Google Colab থেকে (Drive মাউন্ট না থাকলে):** Colab-এর বাম পাশের **Files** প্যানেল থেকে `/content/` ডিরেক্টরির প্রতিটি `.zip` ফাইলের পাশে **`⋮` → Download** নির্বাচন করুন।

---

## ধাপ ২: ডাউনলোড করা Zip ফাইলগুলোতে যা যা পাওয়া যায়

প্রতিটি `.zip` ফাইলের ভেতরে প্রতিটি মডেলের জন্য আলাদা ফোল্ডার ও আলাদা ফলাফল ফাইল থাকে:

| মডেলের ধরন | মডেল ওয়েট / বাইনারি ফাইল (আর্কাইভের ভেতরে) | মেট্রিক্স ও রিপোর্ট ফাইল |
|---|---|---|
| **Neural (`5, 6, 7, 8, 9, 10, 10kd`)** | `model.keras`, `float32.tflite`, `int8.tflite` (`models/trained_models/[aug/deploy/deploynoaug]/<key>/`) | একই ফোল্ডারে `<key>[_aug / _deploy / _deploynoaug].json` (Accuracy, Macro-F1, N/S/V P/R/F1, Confusion Matrix, Size, Arena, Latency) |
| **Classical (`1, 2, 3x, 3l, 4l, 4r`)** | `model.joblib` (ও `2`-এর জন্য `model_small.joblib`) — `models/trained_models/[aug]/<key>/` | একই ফোল্ডারে `<key>[_aug].json` (`float64` লাইব্রেরি ও সিমুলেটেড `int8` C-port স্কোর ও আকার) |

---

## ধাপ ৩: লোকাল ফাইলে আনপ্যাক ও সংরক্ষণ (`models/trained_models/`)

1. ডাউনলোডকৃত `.zip` ফাইলগুলো ল্যাপটপের `~/Downloads/` ফোল্ডারে রাখুন (অথবা `CardioEdgeAI/` রুটে কপি করুন)।
2. ম্যানুয়ালি আনজিপ না করে `CardioEdgeAI/` রুট থেকে নিচের কমান্ডটি চালান:
   ```bash
   cd /home/rejoyan/Desktop/ECG/project/CardioEdgeAI
   ./tools/colab_takeback.sh
   ```
   *(নোট: নির্দিষ্ট কোনো জিপ চালাতে চাইলে `./tools/colab_takeback.sh ~/Downloads/cardio_results_plain.zip` বা `--tag aug` দিয়ে চালানো যায়।)*

### `colab_takeback.sh` যা যা সম্পন্ন করে
- `./cardio_results_*.zip` বা `~/Downloads/cardio_results_*.zip` থেকে সব ফাইল যথাস্থানে আনপ্যাক করে।
- Neural মডেলগুলোর জন্য ল্যাপটপের নিজস্ব CPU-তে পুনরায় **INT8 চেক ও Latency (`ms/beat`)** পরিমাপ করে (যাতে Colab CPU-র বদলে লোকাল মেশিনের মান রিপোর্টে থাকে)।
- প্রতিটি মডেলের ওয়েট ও `.json` ফলাফল আলাদা না রেখে **একই ফোল্ডারে (`CardioEdgeAI/models/trained_models/[<tag>/]<key>/`)** সংরক্ষিত করে।
- স্বয়ংক্রিয়ভাবে `tools/optimize_models.py` ও `tools/export_web_models.py` চালিয়ে `models/optimized_models/` এবং ওয়েবসাইটের ডেটা (`website/data/models.json` ও `website/js/models-data.js`) হালনাগাদ করে।

---

## ধাপ ৪: আলাদা ওয়েবসাইট পেজে মডেল রিপোর্ট দেখা (`website/models.html`)

লাইভ ECG রিপোর্ট ডেমো ([website/index.html](../website/index.html)) অপরিবর্তিত রেখে, ট্রেইনকৃত মডেলগুলোর বেঞ্চমার্ক দেখার জন্য আলাদা **[website/models.html](../website/models.html)** পেজ যুক্ত করা হয়েছে (উভয় পেজের হেডারেই পরস্পরের সাথে সংযুক্ত লিংক রয়েছে)।

### ওয়েবসাইট চালু করার পদ্ধতি

```bash
cd /home/rejoyan/Desktop/ECG/project/CardioEdgeAI
./tools/launch_web.sh
```

এরপর ব্রাউজারে ওপেন করুন:
- **Trained Models Benchmark পেজ:** `http://localhost:8080/models.html`
- **Live ECG Report Demo পেজ:** `http://localhost:8080/index.html`

*(বিকল্প: কোনো লোকাল সার্ভার না চালিয়েই সরাসরি ফাইল ম্যানেজার থেকে `website/models.html` ফাইলটি ব্রাউজারে খুললেও `js/models-data.js`-এর মাধ্যমে সমস্ত ডেটা প্রদর্শিত হবে।)*

### ওয়েবসাইটে যা যা দেখা ও তুলনা করা যায়

| অংশ | কী কী দেখা ও ফিল্টার করা যায় |
|---|---|
| **টপ কন্ট্রোল ফিল্টার** | • **Run Variant:** `All runs`, `Plain`, `Augmented`, `Deploy`, `Deploy (no aug)`<br>• **Test Set:** `Test A (MIT-BIH DS2)`, `Test B (Common)`, `Test C (SVDB+INCART)`, `Test D (CPSC+Challenge 2017)`<br>• **Optimization Stage:** `After optimization (INT8 / C-port)` বনাম `Before optimization (float32 / float64)` |
| **KPI সামারি কার্ড** | প্রদর্শিত মোট ট্রেইনকৃত রান, সর্বোচ্চ `Macro-F1`, সবচেয়ে ছোট Edge মডেল (`KB`), এবং দ্রুততম `Latency (ms)` |
| **Macro-F1 বার চার্ট** | শুধু `models/trained_models/`-এ থাকা বাস্তব ট্রেইন্ড মডেলগুলোর `Macro-F1` তুলনামূলক গ্রাফ (`deployed` সবুজ, `plain` নীল, `aug` বেগুনি) |
| **মূল তুলনামূলক টেবিল** | প্রতিটি মডেলের `Model Key`, `Run Tag`, `Accuracy (%)`, `Macro-F1`, `N-F1`, `S-F1`, `V-F1`, `Latency (median)`, `Size`, `Arena / RAM`, এবং `Status` (`deployed / trained` — কোনো ডেমো/স্ট্যাটিক সারি ছাড়া) |
| **বিস্তারিত ডিটেইল কার্ড (সারিতে ক্লিক করলে)** | **Before vs After** তুলনা, `Latency (median & p95)`, প্রতিটি ক্লাসের (`N, S, V`) **Precision / Recall / F1**, Training Epochs / Best Epoch / Time / Augmentation তথ্য, TFLite Operators, এবং `models/trained_models/`-এ সংরক্ষিত মডেলের ফাইল তালিকা |

---

## প্রয়োজনীয় চেক ও অতিরিক্ত কমান্ড

নতুন মডেল নেওয়ার পর প্রজেক্টের Markdown বেঞ্চমার্ক টেবিল (`docs/COMMON_MODELS.md`) আপডেট করতে চাইলে চালাতে পারেন:

```bash
.venv/bin/python -I src/evaluation/common_report.py
```
