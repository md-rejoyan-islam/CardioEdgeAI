# ওয়েবসাইটে মডেল পারফরম্যান্স প্রদর্শন, ফাইল আপলোড রিপোর্ট ও পূর্ণাঙ্গ অ্যারিদমিয়া শনাক্তকরণ প্রক্রিয়া

*প্রশিক্ষিত (`Trained`) ও অপ্টিমাইজকৃত (`Optimized`) মডেলের Accuracy, Macro-F1, সাইজ ও Latency কীভাবে ওয়েব ড্যাশবোর্ডে (`website/models.html`) প্রদর্শিত হয়, সেই মডেলগুলোর বিপরীতে কীভাবে যেকোনো ডেটাসেট বা ECG রেকর্ডিং (`website/index.html`) আপলোড করে রিপোর্ট দেখা যায়, এবং ৩-স্তরবিশিষ্ট (3-Layer) আর্কিটেকচারের মাধ্যমে কীভাবে সমস্ত অ্যারিদমিয়া ক্যাটাগরি শনাক্ত করা হয়—তার আনুষ্ঠানিক কারিগরি নোট।*

---

## ১. Trained, Optimized ও তুলনামূলক পারফরম্যান্স ওয়েবসাইটে প্রদর্শন (`website/models.html`)

প্রজেক্টে প্রশিক্ষিত মডেলসমূহ (`models/trained_models/`, `models/rhythm_models/`) এবং অপ্টিমাইজেশন-পরবর্তী ফলাফল (`models/optimized_models/`) থেকে কোনো স্ট্যাটিক বা কৃত্রিম ডেমো ডেটা ছাড়াই সরাসরি পরিমাপকৃত মেট্রিক্স ওয়েবসাইটে রপ্তানি ও প্রদর্শন করা হয়।

### ১.১ ডেটা রপ্তানি ও পরিমাপ পাইপলাইন

```text
models/trained_models/  (beat / beat7 ওয়েট + .json)  ──┐
models/rhythm_models/   (6-class rhythm + .json)      ──┼──► tools/optimize_models.py ──► optimization_summary.json
                                                      │                                        │
                                                      └──► tools/export_web_models.py ◄────────┘
                                                                       │
                                                                       ▼
                                                   website/data/models.json + website/js/models-data.js
                                                                       │
                                                                       ▼
                                                   website/models.html (৩-ট্যাব ড্যাশবোর্ড)
```

- **[`tools/optimize_models.py`](../tools/optimize_models.py):** প্রতিটি মডেলের `Full-INT8` (`.tflite`), C-port এবং `tflm_arena.py` RAM Arena যাচাই করে `models/optimized_models/reports/optimization_summary.json` তৈরি করে।
- **[`tools/export_web_models.py`](../tools/export_web_models.py):** প্রকৃত প্রশিক্ষণ ও অপ্টিমাইজেশন ফলাফল একত্র করে `website/data/models.json` ও `website/js/models-data.js` তৈরি করে, যা [`website/models.html`](../website/models.html)-এ স্বয়ংক্রিয়ভাবে লোড হয়।

### ১.২ ওয়েব ড্যাশবোর্ডের ৩টি ট্যাব ও প্রদর্শিত তথ্য

| ট্যাব | মূল উদ্দেশ্য ও ফিল্টার | প্রদর্শিত পারফরম্যান্স ও কারিগরি তথ্য |
|---|---|---|
| **★ Trained Models** | • **ফিল্টার:** `Run variant` (`All / Plain / Augmented / Deploy / Deploy no-aug`), `Test set` (`Test A..D`), `Optimization stage` (`After INT8/C-port` বনাম `Before float32/float64`) | • **KPI কার্ড:** মোট প্রশিক্ষিত রান, সর্বোচ্চ `Macro-F1`, ক্ষুদ্রতম Edge সাইজ (`KB`) এবং দ্রুততম `Latency (ms)`<br>• **`Macro-F1` বার চার্ট** ও পূর্ণ টেবিল (`Accuracy %`, `Macro-F1`, শ্রেণি-ভিত্তিক `F1`, `Latency`, `Size`, `Arena`, `Status`)<br>• **ডিটেইল কার্ড (সারিতে ক্লিক করলে):** `Before vs After` তুলনা, `Latency (median & p95)`, প্রতিটি শ্রেণির **Precision / Recall / F1**, Confusion Matrix, ট্রেইনিং ইপক/সময়, TFLite অপারেটর ও ডিস্কে সংরক্ষিত ফাইল তালিকা + **CSV এক্সপোর্ট** |
| **⚡ Optimized Models (ESP32-S3)** | • **ফিল্টার:** `Run variant` | • `Full-INT8` ও `C-port` রূপান্তরের পর **`Size (Before → After)`**, **Compression Ratio**, **`Acc (After)`**, **`Macro-F1 (Before → After)`**, **`Δ F1`**, `Latency`, **`Arena / RAM`**, **`ESP32_READY` / `PSRAM_ONLY` / `PC_ONLY`** ভার্ডিক্ট এবং `.h` / `.tflite` ফাইল পথ + **CSV এক্সপোর্ট** |
| **⇄ Comparison (Trained vs Optimized)** | • **ফিল্টার:** `Run variant` ও `Test set (Test A..D)` | • প্রতিটি মডেলের **Unoptimized (`float32/float64`)** বনাম **Optimized (`INT8/C-port`)** `Macro-F1` পাশাপাশি বার চার্ট, এবং সাইজ-নির্ভুলতা-ল্যাটেন্সির সাইড-বাই-সাইড ম্যাট্রিক্স + **CSV এক্সপোর্ট** |

---

## ২. ওয়েবসাইটে ডেটাসেট / ECG ফাইল আপলোড করে লাইভ রিপোর্ট দেখা (`website/index.html`)

ওয়েব ড্যাশবোর্ডে মডেলের অফলাইন বেঞ্চমার্ক দেখার পাশাপাশি [`website/index.html`](../website/index.html) পেজে যেকোনো বাস্তব বা ডেটাসেট ECG রেকর্ডিং আপলোড করে সেই প্রশিক্ষিত মডেলগুলোর সরাসরি ইনফারেন্স ফলাফল ও ক্লিনিক্যাল ধাঁচের রিপোর্ট দেখা যায়।

### ২.১ সার্ভার চালু ও ফাইল আপলোড প্রক্রিয়া

1. **ব্যাকএন্ড সার্ভার চালু:** প্রজেক্টের রুট থেকে `./tools/launch_web.sh` নির্বাহ করলে [`tools/web_server.py`](../tools/web_server.py) চালু হয় (`http://localhost:8080/index.html`)।
2. **অনুমোদিত ফাইল আপলোড (`128 MB` পর্যন্ত, ন্যূনতম `1.5 s` ও `2+` R-peak):**
   - একসাথে `.dat + .hea` অথবা `.mat + .hea` (WFDB ডেটাসেট — যেমন `MIT-BIH`, `PTB-XL`, `AFDB`, `Chapman`, `SVDB`, `INCART`, `CPSC 2018`, `Challenge 2017`, `NSTDB`)
   - একক ফাইল হিসেবে `.csv`, `.txt`, `.mat`, `.edf`, `.wav`, অথবা সবগুলোর `.zip` আর্কাইভ।
   - ঐচ্ছিক হিসেবে `Patient ID`, `Age`, `Sex` ও প্রয়োজন হলে `Fs (Hz)` (`auto` মোডে ফাইল হেডার বা সময় কলাম থেকে স্বয়ংক্রিয়ভাবে নির্ণীত হয়)।

### ২.২ ব্যাকএন্ড ইনফারেন্স ও রিপোর্ট জেনারেশন (`POST /api/analyze`)

ফাইল আপলোডের পর **Analyze ECG (All Models) →** বাটনে ক্লিক করলে [`src/evaluation/live_analyze.py`](../src/evaluation/live_analyze.py) এবং [`website/js/app.js`](../website/js/app.js) নিচের ধাপসমূহ সম্পন্ন করে:

1. **অভিন্ন সিগন্যাল প্রি-প্রসেসিং:** আপলোড করা সিগন্যালকে `360 Hz`-এ রিস্যাম্পল, `0.5–40 Hz` ব্যান্ড-পাস ফিল্টার, ফুল-রেকর্ডিং Z-score নরমালাইজেশন, অ্যাডাপ্টিভ R-Peak শনাক্তকরণ এবং প্রতিটি বিটের জন্য `360`-স্যাম্পল উইন্ডো ও `4`টি RR ফিচার (`pre-RR`, `post-RR`, `local mean RR`, `ratio`) প্রস্তুত করা হয়।
2. **সব মডেলের স্বয়ংক্রিয় ও যুগপৎ ইনফারেন্স:** কোনো একক মডেল ম্যানুয়ালি নির্বাচন ছাড়াই ডিস্কে থাকা প্রতিটি প্রশিক্ষিত Beat মডেল (`beat` / `beat7`) এবং Rhythm মডেল (`models/rhythm_models/`) একই সিগন্যালে চালানো হয় — তাও **`Unoptimized (float32)` এবং `Optimized (INT8)` উভয় স্টেজেই**।
3. **রিপোর্টে প্রদর্শিত উপাদানসমূহ:**
   - **Signal & beats:** প্রি-প্রসেসকৃত পূর্ণ ECG ওয়েভফর্ম এবং প্রতিটি বিটের ওপর শনাক্তকৃত শ্রেণির চিহ্ন।
   - **সম্মিলিত ও মডেল-ভিত্তিক তুলনা:** প্রতিটি মডেলের `Macro` / `Per-Class` বিট সংখ্যা, গড় কনফিডেন্স (`%`), `ms/beat`, মডেল সাইজ (`KB`), `float32` vs `INT8` সিদ্ধান্তের মিল (`agreement_pct %`), এবং সব মডেলের সম্মিলিত কনসেনসাস।
   - **Analysis report ও এক্সপোর্ট:** চূড়ান্ত সামারি, ঝুঁকিপূর্ণ ফাইন্ডিংস ও **🖨 ECG printout report** → **⬇ Download PNG** অথবা **🖨 Print** (এবং নতুন পরীক্ষার জন্য **↺ Reset** / **↺ New analysis**)।

---

## ৩. ওয়েবসাইটে সমস্ত অ্যারিদমিয়া ক্যাটাগরি শনাক্তকরণের ৩-স্তর (3-Layer) ফরমাল নোট

একক কোনো ক্ষুদ্র নিউরাল নেটওয়ার্ক দিয়ে কেবল ৩৬০-স্যাম্পল বিট উইন্ডো দেখে রিদম বা বহু-বিট প্যাটার্ন নির্ভুলভাবে নির্ণয় করা সম্ভব নয়। তাই [`src/evaluation/live_analyze.py`](../src/evaluation/live_analyze.py) ওয়েবসাইটে তিনটি সমন্বিত স্তরের (3-Layer Pipeline) মাধ্যমে **১৬টি ডায়াগনস্টিক ক্যাটাগরি** শনাক্ত করে:

| স্তর (Layer) | নির্ণয় পদ্ধতি ও ডেটা ইনপুট | শনাক্তকৃত ক্যাটাগরিসমূহ |
|---|---|---|
| **স্তর ১ — Beat Model Layer (`--task beat` / `beat7`)** | একক হার্টবিট উইন্ডো (`360` স্যাম্পল) + `4 RR` ফিচারের ওপর ভিত্তি করে শ্রেণিবিন্যাস (`models/trained_models/`) | • `Normal Sinus Rhythm (N)`<br>• `LBBB — Left Bundle Branch Block (L)`<br>• `RBBB — Right Bundle Branch Block (R)`<br>• `PAC / Supraventricular (S)`<br>• `PVC / Ventricular (V)`<br>• `Fusion Beat (F)`<br>• `Paced / Unknown (Q)` |
| **স্তর ২ — Rhythm Model Layer (`--task rhythm`) ও Rate** | `models/rhythm_models/`-এর ৬-ক্লাস মডেল দ্বারা রেকর্ডিংয়ের সব বিটের সম্ভাবনার গড় + গড় হার্ট-রেট (`HR` / `RR` ব্যবধান) | • `Sinus Rhythm (SR)`<br>• `Atrial Fibrillation (AFIB)`<br>• `Atrial Flutter (AFL)`<br>• `Sinus Bradycardia (BRADY)` (`< 60 bpm`)<br>• `Sinus Tachycardia (TACHY)` (`> 100 bpm`)<br>• `SVT / Other Rhythm (OTHER)` |
| **স্তর ৩ — Multi-Beat Pattern & QRS Conduction Rules (`0 KB` ML)** | স্তর ১-এর ধারাবাহিক বিট সিকোয়েন্স, `RR` মিলিসেকেন্ড ব্যবধান এবং `_estimate_qrs_ms` প্রস্থের ওপর ডায়াগনস্টিক রুল | • `Ventricular Tachycardia (VT)`: পরপর **`3+`টি `V` বিট**<br>• `Ventricular Bigeminy / Couplet`: পর্যায়ক্রমিক **`N-V-N-V` (`4+` বিট)** বা পরপর **`2+`টি `V` বিট**<br>• `Sinus Pause / Arrest`: **`RR > 2.0` সেকেন্ড** বিরতি<br>• `PAC Run / SVT Trigger`: পরপর **`3+`টি `S` বিট**<br>• `Wide QRS / Conduction Delay`: প্রশস্ত QRS মেয়াদ (`QRS Rule`) |

### কারিগরি ও ক্লিনিক্যাল সীমাবদ্ধতা নোট

1. **মডেল প্রাপ্যতা নির্ভরতা:** `beat7` (`7`-ক্লাস) এবং `rhythm` (`6`-ক্লাস) মডেল ডিস্কে থাকলে ৭টি বিট শ্রেণি (`N, L, R, S, V, F, Q`) ও ৬টি রিদম শ্রেণি সরাসরি মডেল থেকে আসে; কেবল ৩-ক্লাস `beat` (`N, S, V`) থাকলে বিরল `L/R/F/Q` আলাদা শ্রেণির বদলে নিকটবর্তী বিট ও `Wide QRS` রুলে প্রতিফলিত হয় এবং রিদম স্তর RR-ভিত্তিক নিয়ম ব্যবহার করে।
2. **Single-Lead সীমাবদ্ধতা:** প্রজেক্টের সব মডেল Single-Lead (`MLII / Lead II / ECG1`) সিগন্যালের ওপর প্রশিক্ষিত; ১২-লিড ছাড়া `LBBB/RBBB` বা জটিল রিদমের ফলাফল কেবল **গবেষণামূলক প্রোটোটাইপ স্ক্রিনিং** হিসেবে বিবেচ্য—যেকোনো গুরুত্বপূর্ণ ক্লিনিক্যাল ফাইন্ডিং অবশ্যই যোগ্য চিকিৎসকের মাধ্যমে নিশ্চিত করতে হবে।
