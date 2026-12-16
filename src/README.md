# `src/` ডিরেক্টরি গাইড (`CardioEdgeAI` কোর পাইপলাইন ও মডিউলসমূহ)

এই ফোল্ডারে `CardioEdgeAI` প্রজেক্টের সমস্ত **মূল Python সোর্স কোড** রয়েছে। কাঁচা ECG ডেটাবেস কনভার্সন, প্রি-প্রসেসিং, ফিচার এক্সট্র্যাকশন, ১৩টি মডেল (`7 Neural + 6 Classical`) ট্রেনিং ও `INT8` কোয়ান্টাইজেশন, এবং মূল্যায়ন ও লাইভ ওয়েব ইনফারেন্স ইঞ্জিন — পুরো অ্যালগরিদম স্তর এখানেই অবস্থিত।

> [`tools/`](../tools) ফোল্ডারের স্ক্রিপ্টগুলো ওয়েব সার্ভার, Colab সিঙ্ক এবং ব্যাচ অটোমেশন চালাতে সরাসরি `src/`-এর মডিউলগুলোকে ইমপোর্ট ও কল করে।

---

## ১. অভ্যন্তরীণ ফোল্ডার কাঠামো (Inner Folder Structure)

```text
src/
├── README.md                  # এই নির্দেশিকা ফাইল
├── config.py                  # কেন্দ্রীয় কনফিগারেশন (360 Hz, 360-স্যাম্পল উইন্ডো, 0.5–40 Hz ফিল্টার, DS1/DS2 স্প্লিট)
│
├── data/                      # ৯টি ডেটাবেস কনভার্সন, মাস্টার বিল্ড, অডিট ও প্রি-প্রসেসিং (২১টি ফাইল)
├── features/                  # ক্লাসিক্যাল ML মডেলের জন্য মরফোলজি ও RR ফিচার এক্সট্র্যাকশন (১টি ফাইল)
├── models/                    # নিউরাল ও ক্লাসিক্যাল মডেল আর্কিটেকচার, অগমেন্টেশন, ট্রেনিং ও কোয়ান্টাইজেশন (৮টি ফাইল)
└── evaluation/                # বেঞ্চমার্কিং, নয়েজ/হাম টেস্ট, TFLM অ্যারেনা, R-peak অডিট ও ওয়েব ইনফারেন্স (১৪টি ফাইল)
```

---

## ২. কেন্দ্রীয় কনফিগারেশন

| ফাইল | কাজ ও দায়িত্ব |
|---|---|
| **[`config.py`](config.py)** | প্রজেক্টের স্থির সিগন্যাল ও ডেটাসেট প্যারামিটার সংরক্ষণ করে: `360 Hz` স্যাম্পলিং রেট, `0.4 s` আগে + `0.6 s` পরে (`360` স্যাম্পল) বিট উইন্ডো, `0.5–40 Hz` ৪র্থ-অর্ডার ব্যান্ড-পাস ফিল্টার, MIT-BIH রেকর্ড তালিকা এবং রোগী-বিচ্ছিন্ন `MITDB_DS1` / `MITDB_VAL_RECORDS` / `MITDB_DS2` স্প্লিট। |

---

## ৩. `src/data/` — ডেটা কনভার্সন, মাস্টার ডেটাসেট বিল্ড ও যাচাই (`২১টি` ফাইল)

### ৩.১ ডেটা ডাউনলোড, এক্সট্র্যাক্ট ও কমন ফরম্যাটে রূপান্তর

| ফাইল | কাজ ও দায়িত্ব |
|---|---|
| **[`download_mitbih.py`](data/download_mitbih.py)** | PhysioNet থেকে MIT-BIH ডেটাবেস (`48` রেকর্ড) `data/raw/mitdb/`-এ ডাউনলোড করে। |
| **[`extract_archives.py`](data/extract_archives.py)** | ডাউনলোড করা কাঁচা `.zip` আর্কাইভগুলো স্ট্যান্ডার্ড `data/raw/<dataset>/` কাঠামোতে আনপ্যাক করে। |
| **[`preprocess.py`](data/preprocess.py)** | মূল `v1` প্রি-প্রসেসিং পাইপলাইন (`0.5–40 Hz` বাটারওয়ার্থ ব্যান্ড-পাস, পার-রেকর্ড `z-score`, `360`-স্যাম্পল বিট উইন্ডো) এবং `data/processed/mitbih_nsv.npz` তৈরি করে। |
| **[`common.py`](data/common.py)** | কমন ডেটাসেট স্কিমা (`360`-স্যাম্পল `X`, `r`, `y`, `beat_sym`, `rhythm`, `patient_id`, `label_src`), ফিল্টারিং ও `combine_peaks` / `select` হেল্পার সংজ্ঞায়িত করে। |
| **[`convert_mitdb.py`](data/convert_mitdb.py)** | **MIT-BIH (`mitdb`)** রেকর্ডগুলোকে কমন শর্ডে (`data/.cache/common/mitdb/`) রূপান্তর করে। |
| **[`convert_afdb.py`](data/convert_afdb.py)** | **MIT-BIH Atrial Fibrillation (`afdb`)** রেকর্ড (`AFIB`/`AFL` এপিসোড) কমন শর্ডে রূপান্তর করে। |
| **[`convert_svdb.py`](data/convert_svdb.py)** | **MIT-BIH Supraventricular (`svdb`)** `128 Hz` রেকর্ডগুলোকে `360 Hz`-এ কমন শর্ডে রূপান্তর করে। |
| **[`convert_incartdb.py`](data/convert_incartdb.py)** | **St. Petersburg INCART (`incartdb`)** `257 Hz` থেকে `360 Hz`-এ কমন শর্ডে রূপান্তর করে। |
| **[`convert_ptbxl.py`](data/convert_ptbxl.py)** | **PTB-XL (`ptbxl`)** `12`-লিড থেকে Lead II (`360 Hz`) কমন শর্ডে রূপান্তর করে। |
| **[`convert_chapman.py`](data/convert_chapman.py)** | **Chapman-Shaoxing (`chapman`)** `500 Hz` থেকে Lead II (`360 Hz`) কমন শর্ডে রূপান্তর করে। |
| **[`convert_cpsc2018.py`](data/convert_cpsc2018.py)** | **CPSC 2018 (`cpsc2018`)** `500 Hz` থেকে Lead II (`360 Hz`) কমন শর্ডে রূপান্তর করে। |
| **[`convert_challenge2017.py`](data/convert_challenge2017.py)** | **PhysioNet/CinC Challenge 2017 (`challenge2017`)** হ্যান্ডহেল্ড একক-লিড রেকর্ডিং কমন শর্ডে রূপান্তর করে। |
| **[`convert_nstdb.py`](data/convert_nstdb.py)** | **MIT-BIH Noise Stress Test (`nstdb`)** থেকে অগমেন্টেশনের `nstdb_noise.npz` ও স্ট্রেস টেস্টের `nstdb_stress.npz` তৈরি করে। |

### ৩.২ মাস্টার অ্যাসেম্বলি, স্লিমিং, অডিট ও ল্যাব অ্যাডাপ্টার

| ফাইল | কাজ ও দায়িত্ব |
|---|---|
| **[`duplicates.py`](data/duplicates.py)** | Chapman, CPSC 2018 ও Challenge 2017-এ থাকা একই সিগন্যালের ডুপ্লিকেট রেকর্ড চেকসাম দিয়ে শনাক্ত করে `data/.cache/common/duplicates.json`-এ রাখে যাতে Train/Test লিক না হয়। |
| **[`build_master.py`](data/build_master.py)** | ৯টি কনভার্টেড ক্যাশ ও `duplicates.json` জোড়া দিয়ে রোগী-বিচ্ছিন্ন `fit`/`val`/`test` স্প্লিটসহ `data/processed/master_common.npz` (`~2.87M` বিট) তৈরি করে। |
| **[`slim_master.py`](data/slim_master.py)** | ফুল `master_common.npz` থেকে Colab/ট্রেনিং-বান্ধব `master_train.npz` (`beat`/`beat7`) ও `master_rhythm.npz` (`rhythm`) তৈরি করে। |
| **[`validate_master.py`](data/validate_master.py)** | স্কিমা, `NaN/Inf`, `label_src`, ডুপ্লিকেট, এবং রোগী-স্প্লিটের কোনো লিক আছে কিনা স্বয়ংক্রিয়ভাবে যাচাই করে। |
| **[`audit_master.py`](data/audit_master.py)** | নমুনা রেকর্ডের কাঁচা ফাইল থেকে সরাসরি সিগন্যাল ও লেবেল পুনর্গঠন করে `.npz`-এর সাথে স্যাম্পল-বাই-স্যাম্পল মিল যাচাই করে। |
| **[`audit_all_records.py`](data/audit_all_records.py)** | নমুনার বদলে ৮টি ডেটাবেসের **প্রতিটি রেকর্ডের প্রতিটি বিট উইন্ডো** কাঁচা ফাইল থেকে রিবিল্ড ও সেন্টারিং/রেট/বাউন্ড অডিট করে। |
| **[`cardiotouch.py`](data/cardiotouch.py)** | ল্যাবের Bionet CardioTouch 3000 থেকে পাওয়া `.csv`, `.txt`, `.wav` এক্সপোর্টে ইনফারেন্স-টাইম `NeuroKit2` R-peak (`detect_r_peaks`) + INT8 মডেল চালায় (এবং `.scp` শনাক্ত করে)। |
| **[`visualize.py`](data/visualize.py)** | Phase 1-এর কাঁচা বনাম ফিল্টার করা ECG ও বিট ক্লাসের প্লট তৈরি করে। |

---

## ৪. `src/features/` — ক্লাসিক্যাল ফিচার ইঞ্জিনিয়ারিং (`১টি` ফাইল)

| ফাইল | কাজ ও দায়িত্ব |
|---|---|
| **[`classical.py`](features/classical.py)** | প্রতিটি `360`-স্যাম্পল বিট উইন্ডো থেকে **RR-interval** (`pre-RR`, `post-RR`, `local mean RR`, অনুপাত, পার্থক্য) এবং **মরফোলজি ফিচার** (QRS ও T অঞ্চলের অ্যাম্প্লিটিউড/টাইমিং, হাফ-ম্যাক্স প্রস্থ, সাইন্ড এরিয়া, স্লোপ ও ডাউনস্যাম্পল — যা কমন ক্লাসিক্যাল মডেলে মোট `35`-টি ফিচার দেয়) এক্সট্র্যাক্ট করে। |

---

## ৫. `src/models/` — মডেল আর্কিটেকচার, ট্রেনিং ও কোয়ান্টাইজেশন (`৮টি` ফাইল)

| ফাইল | কাজ ও দায়িত্ব |
|---|---|
| **[`common_data.py`](models/common_data.py)** | `master_common.npz` / `master_train.npz` / `master_rhythm.npz` থেকে `fit`, `val`, `test A`, `test B`, `test C`, `test D` মাস্ক এবং `3`-ক্লাস (`beat`), `7`-ক্লাস (`beat7`) ও `6`-ক্লাস (`rhythm`) ভিউ সরবরাহ করে। |
| **[`augment.py`](models/augment.py)** | কেবল `fit` স্প্লিটে তিন ধরনের অগমেন্টেশন (`polarity` উল্টানো, `128 Hz` ডাউনস্যাম্পল `rate`, এবং `NSTDB noise` মিশ্রণ) প্রয়োগ করে। |
| **[`candidates.py`](models/candidates.py)** | TFLite Micro INT8-উপযোগী `Conv2D (1, k)` প্যাটার্নে তৈরি সব নিউরাল আর্কিটেকচার (`5: CNN`, `6: CNN+RR`, `7: Depthwise CNN+RR`, `8: Tiny ResNet-1D`, `9: 5-beat CNN+Unrolled GRU`, `10: 5-beat Tiny Transformer`, `10kd: Distilled Student`) ধারণ করে। |
| **[`train_common_nn.py`](models/train_common_nn.py)** | `beat`, `beat7` ও `rhythm` টাস্কে নিউরাল নেটওয়ার্ক (`5..10kd`) ট্রেন, `INT8 TFLite` কোয়ান্টাইজেশন, এবং `Test A–D` ও ল্যাটেন্সি পরিমাপ করে [`models/trained_models/`](../models/README.md) ও [`models/rhythm_models/`](../models/README.md)-এ সেভ করে। |
| **[`train_common_classical.py`](models/train_common_classical.py)** | ৬টি ক্লাসিক্যাল মডেল (`1: Logistic Regression`, `2: Random Forest`, `3x: XGBoost`, `3l: LightGBM`, `4l: Linear SVM`, `4r: RBF SVM`) ট্রেন ও মূল্যায়ন করে; MCU-উপযোগী `int8` C-পোর্ট ওয়েট (`1, 2, 4l`) জেনারেট করে। |
| **[`quantize.py`](models/quantize.py)** | Keras মডেলের ওপর `Post-Training INT8` কোয়ান্টাইজেশন ও TFLite প্রেডিকশন হেল্পার ফাংশন দেয়। |
| **[`cnn.py`](models/cnn.py)** | প্রজেক্টের প্রথম `v1` বেসলাইন `2-branch CNN + RR` মডেল ও `rr_feature_matrix()` হেল্পার (যা পরের মডেলগুলোতেও ব্যবহৃত হয়)। |
| **[`cnn_v2.py`](models/cnn_v2.py)** | Oversampling ও Focal Loss নিয়ে তৈরি `v2` এক্সপেরিমেন্টাল CNN মডেল (যেখানে INT8 PTQ-এ কোয়ান্টাইজেশন প্রভাব বিশ্লেষণ করা হয়েছিল)। |

---

## ৬. `src/evaluation/` — বেঞ্চমার্ক, রোবাস্টনেস, হার্ডওয়্যার ও ওয়েব ইঞ্জিন (`১৪টি` ফাইল)

| ফাইল | কাজ ও দায়িত্ব |
|---|---|
| **[`live_analyze.py`](evaluation/live_analyze.py)** | ওয়েব ড্যাশবোর্ডের মূল লাইভ ব্যাকএন্ড: আপলোড করা `.dat+.hea`, `.csv`, `.txt`, `.mat`, `.edf`, `.wav`, `.zip` ফাইল পড়ে প্রি-প্রসেসিং, `NeuroKit2` R-peak ডিটেকশন, সিগন্যাল কোয়ালিটি/শর্ট-ক্লিপ (`< 10 s`)/পেডিয়াট্রিক বয়স নোট এবং সব `beat` / `beat7` / `rhythm` মডেলের **৩-লেয়ার অ্যারিদমিয়া অ্যানালাইসিস** চালায়। |
| **[`common_bench.py`](evaluation/common_bench.py)** | সব মডেলের জন্য অভিন্ন পদ্ধতিতে আর্টিফ্যাক্ট সাইজ, `accuracy`, `macro-F1`, ক্লাস-ভিত্তিক `P/R/F1`, `2-thread` ল্যাটেন্সি, অপারেটর তালিকা ও `arena_estimate` পরিমাপ করে। |
| **[`common_report.py`](evaluation/common_report.py)** | প্রশিক্ষিত মডেলের JSON রেজাল্ট ও `tflm.json` থেকে Markdown তুলনামূলক বেঞ্চমার্ক টেবিল তৈরি করে। |
| **[`tflm_arena.py`](evaluation/tflm_arena.py)** | [`tools/tflm_build.sh`](../tools/tflm_build.sh) দিয়ে কম্পাইল করা প্রকৃত `TFLite Micro` বাইনারিতে প্রতিটি `.tflite` মডেল চালিয়ে আসল `arena` RAM বাইট ও সাপোর্টেড অপারেটর যাচাই করে এবং `models/optimized_models/reports/tflm.json`-এ লেখে। |
| **[`noise_robustness.py`](evaluation/noise_robustness.py)** | `Test A`-তে NSTDB নয়েজ (`24, 18, 12, 6 dB`), পোলারিটি উল্টানো ও `nstdb_stress.npz`-এর ওপর মডেলের সহনশীলতা পরীক্ষা করে। |
| **[`mains_hum.py`](evaluation/mains_hum.py)** | বাংলাদেশের `50 Hz` গ্রিড হাম (ও হারমোনিক্স) যোগ করে ফার্মওয়্যারের ব্যান্ড-পাস ও নচ ফিল্টার মডেলের ওপর কী প্রভাব ফেলে তা মাপে। |
| **[`frequency_response.py`](evaluation/frequency_response.py)** | `src/data/preprocess.py`-এর `0.5–40 Hz` জিরো-ফেজ ফিল্টারের সাথে [`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)-এর রিয়েল-টাইম বাইকোয়াড ফিল্টারের ফ্রিকোয়েন্সি রেসপন্স তুলনা করে। |
| **[`r_detector_eval.py`](evaluation/r_detector_eval.py)** | MIT-BIH-এর `48` রেকর্ডে NeuroKit2 R-peak ডিটেক্টরের (`±50 ms` টলারেন্স) মান পরিমাপ করে। |
| **[`peak_detector_eval.py`](evaluation/peak_detector_eval.py)** | `PTB-XL` ও `Chapman`-এর মতো `10`-সেকেন্ডের খণ্ডিত রেকর্ডে R-peak ডিটেক্টর ও `combine_peaks` রুলের সেন্সিটিভিটি (`150 ms` ANSI/AAMI EC57 উইন্ডো) মাপে। |
| **[`mixing_checks.py`](evaluation/mixing_checks.py)** | নতুন ডেটাবেস যোগ করার আগে `lead` পোলারিটি, MIT-BIH বনাম SVDB রোগী ওভারল্যাপ, `detectors` সামঞ্জস্য ও R-peak `centring` পরীক্ষা করে। |
| **[`annotation_centring.py`](evaluation/annotation_centring.py)** | SVDB-এর অ্যানোটেশন অফসেট (`±40 ms`) প্রশিক্ষিত `INT8` মডেলের স্কোরে কতটা প্রভাব ফেলে তা যাচাই করে। |
| **[`cross_dataset_sanity.py`](evaluation/cross_dataset_sanity.py)** | কেবল MIT-BIH DS1-এ ট্রেন হওয়া `v1` লজিস্টিক রিগ্রেশন মডেল দিয়ে বাকি ডেটাবেসগুলোর `N` ও `R` (BBB) বিট সঠিকভাবে চেনা যাচ্ছে কিনা পরীক্ষা করে। |
| **[`test_c_by_database.py`](evaluation/test_c_by_database.py)** | `Test C`-কে SVDB (`128 Hz`) বনাম INCART (`257 Hz`)-এ আলাদা করে দেখায় (`--augment rate`-এর প্রভাব যাচাইয়ের জন্য)। |
| **[`evaluate.py`](evaluation/evaluate.py)** | প্রথম দিকের `v1` মডেলগুলোর ক্লাসিফিকেশন রিপোর্ট ও কনফিউশন ম্যাট্রিক্স হেল্পার। |
