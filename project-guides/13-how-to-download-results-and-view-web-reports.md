# Colab/Drive থেকে মডেল ডাউনলোড, লোকাল সংরক্ষণ এবং ওয়েবসাইটে রিপোর্ট দেখার নির্দেশিকা

*Google Colab বা Google Drive থেকে প্রশিক্ষিত মডেলসমূহ ডাউনলোড করা, প্রতিটি মডেলের ওয়েট ও `.json` ফলাফল একত্রে প্রজেক্টের `models/trained_models/` ও `models/rhythm_models/` ডিরেক্টরিতে সংরক্ষণ করা এবং ওয়েবসাইটের ৩-ট্যাব মডেল ড্যাশবোর্ড ([website/models.html](../website/models.html)) ও ৩-লেয়ার লাইভ ECG অ্যানালাইজার ([website/index.html](../website/index.html)) পরিচালনার পূর্ণাঙ্গ কর্মপদ্ধতি।*

---

## সামগ্রিক প্রবাহ

`Colab / Drive থেকে .zip বা live-*.zip ডাউনলোড` → `CardioEdgeAI/ অথবা ~/Downloads/-এ সংরক্ষণ` → `tools/colab_takeback.sh (trained_models/ + rhythm_models/ সমন্বয়, স্থানীয় CPU Latency পরিমাপ, optimized_models/ ও ওয়েব ডেটা এক্সপোর্ট)` → `tools/launch_web.sh` → `http://localhost:8080/models.html` এবং `http://localhost:8080/`

---

## ধাপ ১: Colab / Google Drive থেকে প্রশিক্ষিত মডেল ডাউনলোড

প্রশিক্ষণ সম্পন্ন হলে মনিটর সেলে **`ALL DONE`** (অথবা সেশন-ক্যাপ দিলে **`PAUSED AT`**) এবং **`DEPLOY DONE`** / **`DEPLOY SKIPPED`** প্রদর্শিত হয় এবং নির্বাচিত `TASK` অনুযায়ী আর্কাইভ তৈরি হয়:

- ডিফল্ট **`beat7+rhythm`** (বা `all`) চালে টাস্ক প্রিফিক্সসহ Zip:
  - `cardio_results_beat7_plain.zip`, `cardio_results_beat7_aug.zip`
  - `cardio_results_rhythm_plain.zip`, `cardio_results_rhythm_aug.zip`
  - `RUN_DEPLOY=True` হলে `cardio_results_<task>_deploy.zip`
- একক টাস্ক (যেমন কেবল `beat` বা `beat7`) চালে: `cardio_results_plain.zip`, `cardio_results_aug.zip`, `cardio_results_deploy.zip`
- **লাইভ ব্যাকআপ (`live/`):** প্রতিটি মডেল শেষেই `My Drive/cardio_colab/live/` আপডেট হয়; সেশন মাঝপথে থামলেও সম্পূর্ণ `live/` ফোল্ডারটি **`live-*.zip`** হিসেবে ডাউনলোড করে ব্যবহার করা যায়।

### ডাউনলোডের দুটি মাধ্যম
1. **Google Drive থেকে:** ব্রাউজারে `My Drive/cardio_colab/` ফোল্ডার খুলে প্রয়োজনীয় `.zip` ফাইলসমূহ (অথবা `live/` ফোল্ডার) সরাসরি ডাউনলোড করুন।
2. **সরাসরি Google Colab থেকে (Drive মাউন্ট না থাকলে):** Colab-এর বাম পাশের **Files** প্যানেল থেকে `/content/` ডিরেক্টরির প্রতিটি `.zip` ফাইলের পাশে **`⋮` → Download** নির্বাচন করুন।

---

## ধাপ ২: ডাউনলোড করা Zip ফাইলগুলোতে যা যা পাওয়া যায়

প্রতিটি `.zip` বা `live-*.zip` ফাইলের ভেতরে টাস্ক ও মডেল অনুযায়ী পৃথক ডিরেক্টরি কাঠামো থাকে:

| মডেলের ধরন ও টাস্ক | মডেল ওয়েট / বাইনারি ফাইল (আর্কাইভের ভেতরে) | মেট্রিক্স ও রিপোর্ট ফাইল |
|---|---|---|
| **Neural (`beat` / `beat7`: `5..10kd`)** | `model.keras`, `float32.tflite`, `int8.tflite` (`models/trained_models/[beat7/aug/beat7_aug/deploy*]/<key>/`) | একই ফোল্ডারে `<key>[_<tag>].json` (Accuracy, Macro-F1, `N/S/V` বা `N/L/R/S/V/F/Q` P/R/F1, Confusion Matrix, Size, Arena, Latency) |
| **Classical (`beat` / `beat7`: `1..4r`)** | `model.joblib` (ও `2`-এর জন্য `model_small.joblib`) — `models/trained_models/[<tag>/]<key>/` | একই ফোল্ডারে `<key>[_<tag>].json` (`float64` লাইব্রেরি ও সিমুলেটেড `int8` C-port স্কোর ও আকার) |
| **Rhythm (`--task rhythm`: `1..10kd`)** | `.keras/.tflite` বা `.joblib` (`models/rhythm_models/[aug/deploy*]/<key>/`) | একই ফোল্ডারে `rhythm_<key>[_<tag>].json` (৬ শ্রেণি: `SR, AFIB, AFL, BRADY, TACHY, OTHER`) |

---

## ধাপ ৩: স্থানীয় ডিরেক্টরিতে আনপ্যাক ও সমন্বয় (`tools/colab_takeback.sh`)

1. ডাউনলোডকৃত `.zip` বা `live-*.zip` ফাইলগুলো স্থানীয় কম্পিউটারের `~/Downloads/` ডিরেক্টরিতে রাখুন (অথবা `CardioEdgeAI/` রুটে কপি করুন)।
2. ম্যানুয়ালি আনজিপ না করে `CardioEdgeAI/` রুট থেকে নিচের কমান্ডটি নির্বাহ করুন:
   ```bash
   cd CardioEdgeAI
   ./tools/colab_takeback.sh
   ```
   *(দ্রষ্টব্য: নির্দিষ্ট কোনো আর্কাইভ প্রক্রিয়াকরণের জন্য `./tools/colab_takeback.sh ~/Downloads/live-*.zip` অথবা `cardio_results_beat7_plain.zip` নির্দিষ্ট করে দেওয়া যায়।)*

### `colab_takeback.sh` যা যা সম্পন্ন করে
- `./` ও `~/Downloads/`-এ থাকা matching `cardio_results_*.zip` বা `live-*.zip` থেকে সব ফাইল যথাস্থানে আনপ্যাক করে।
- Neural মডেলসমূহের জন্য স্থানীয় কম্পিউটারের নিজস্ব CPU-তে পুনরায় **INT8 যাচাই ও Latency (`ms/beat`)** পরিমাপ করে (যাতে Colab CPU-র বদলে স্থানীয় হার্ডওয়্যারের মান প্রতিবেদনে থাকে)।
- `beat`/`beat7` মডেলসমূহ **`models/trained_models/[<tag>/]<key>/`** এবং `rhythm` মডেলসমূহ **`models/rhythm_models/[<tag>/]<key>/`**-এ (ওয়েট + JSON একত্রে) সংরক্ষিত করে।
- স্বয়ংক্রিয়ভাবে `tools/optimize_models.py` ও `tools/export_web_models.py` নির্বাহ করে `models/optimized_models/` এবং ওয়েবসাইটের ডেটা (`website/data/models.json` ও `website/js/models-data.js`) হালনাগাদ করে।

---

## ধাপ ৪: ওয়েবসাইটে মডেল বেঞ্চমার্ক (`models.html`) ও লাইভ অ্যানালাইজার (`index.html`) দেখা

ওয়েবসাইটে দুটি স্বতন্ত্র কিন্তু পরস্পর সংযুক্ত পেজ রয়েছে:
1. **[website/models.html](../website/models.html) (Trained Models Benchmark Lab):** কেবল বাস্তব `models/trained_models/`, `models/rhythm_models/`, ও `models/optimized_models/`-এর ডেটা দেখায় (কোনো ডেমো বা স্ট্যাটিক সারি ছাড়া)।
2. **[website/index.html](../website/index.html) (Live ECG Analyzer):** যেকোনো ECG রেকর্ডিং (`.csv`, `.txt`, `.dat+.hea`, `.mat`, `.edf`, `.wav`, `.zip`) আপলোড করলে `src/evaluation/live_analyze.py` ও `website/js/app.js` দ্বারা ৩-লেয়ারে (**Beat** + **6-Class Rhythm** + **Pattern Rules**: `VT`, `Bigeminy/Couplet`, `Sinus Pause`, `PAC Run / SVT`) প্রতিটি প্রশিক্ষিত `float32` ও `INT8` মডেল একসাথে চালিয়ে তুলনামূলক ফলাফল ও পূর্ণ সিগন্যাল রিপোর্ট প্রদর্শন করে।

### ওয়েবসাইট চালু করার পদ্ধতি

```bash
cd CardioEdgeAI
./tools/launch_web.sh
```

এরপর ব্রাউজারে ওপেন করুন:
- **Trained & Optimized Models Lab:** `http://localhost:8080/models.html`
- **Live ECG File Analyzer:** `http://localhost:8080/index.html`

### `website/models.html`-এর ৩টি ট্যাবে যা যা দেখা যায়

| ট্যাব | মূল বৈশিষ্ট্য ও তুলনা |
|---|---|
| **★ Trained Models** | • **টপ ফিল্টার:** `Run variant`, `Test set` (`Test A..D`), `Optimization stage` (`After INT8/C-port` বনাম `Before float32/float64`)<br>• **KPI সামারি কার্ড ও `Macro-F1` বার চার্ট:** বাস্তব প্রশিক্ষিত রান, সর্বোচ্চ `Macro-F1`, ক্ষুদ্রতম Edge সাইজ (`KB`) এবং দ্রুততম Latency (`ms`)<br>• **তুলনামূলক টেবিল ও ডিটেইল কার্ড:** `Accuracy`, `Macro-F1`, শ্রেণি-ভিত্তিক P/R/F1, Confusion Matrix, ট্রেইনিং মেটাডেটা, TFLite অপারেটর, সংরক্ষিত ফাইল তালিকা এবং CSV এক্সপোর্ট |
| **⚡ Optimized Models (ESP32-S3)** | • `models/optimized_models/`-এ সংরক্ষিত `Full-INT8` ও `C-port` মডেলের `Before → After` সাইজ, Compression Ratio, `Acc (After)`, `Macro-F1 (Before → After)`, `Δ F1`, Latency, `Arena / RAM`, `ESP32_READY / PC_ONLY` ভার্ডিক্ট এবং এক্সপোর্টকৃত `.h` / `.tflite` ফাইল পথ + CSV এক্সপোর্ট |
| **⇄ Comparison (Trained vs Optimized)** | • প্রতিটি মডেলের **Unoptimized (`float32/float64`) বনাম Optimized (`INT8/C-port`)** সাইজ, `Macro-F1`, Latency এবং Accuracy পাশাপাশি দেখানো বার চার্ট, সাইড-বাই-সাইড তুলনা ম্যাট্রিক্স ও CSV এক্সপোর্ট |

---

## প্রয়োজনীয় চেক ও অতিরিক্ত কমান্ড

নতুন মডেল নেওয়ার পর Markdown বেঞ্চমার্ক প্রতিবেদন (`docs/COMMON_MODELS.md`) অথবা অপ্টিমাইজেশন সারাংশ হালনাগাদ করতে চাইলে নির্বাহ করুন:

```bash
.venv/bin/python tools/optimize_models.py
.venv/bin/python tools/export_web_models.py
.venv/bin/python -I src/evaluation/common_report.py
```
