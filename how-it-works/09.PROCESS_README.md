# ডেটাসেট-পরবর্তী প্রসেসিং, মডেল ট্রেইনিং ও ডিপ্লয়েমেন্ট পাইপলাইন

*একীভূত কমন ডেটাসেট (`data/processed/master_common.npz`) প্রস্তুত হওয়ার পরবর্তী চারটি ধাপ—(১) Beat মডেল তুলনামূলক ট্রেইনিং ও মূল্যায়ন, (২) ফাইনাল Beat মডেল অপ্টিমাইজেশন ও ৫০ Hz ফিল্টার সামঞ্জস্য, (৩) নিয়মভিত্তিক Signal Quality Gate (`SQI`) ও Rate Engine, এবং (৪) Rhythm (`AFib / AFL`) ও `BBB` মডেলিং—সম্পাদনের আনুষ্ঠানিক কারিগরি নির্দেশিকা।*

---

## সামগ্রিক পাইপলাইন কাঠামো

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">প্রসেস</th>
      <th style="text-align: left;">পর্যায়ের নাম</th>
      <th style="text-align: left;">কেন প্রয়োজন (উদ্দেশ্য)</th>
      <th style="text-align: left;">টার্গেট ক্যাটাগরি</th>
      <th style="text-align: left;">চূড়ান্ত আউটপুট</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>১</strong></td>
      <td style="text-align: left;"><strong>N / S / V মডেল তুলনা ও রোবাস্টনেস</strong></td>
      <td style="text-align: left;">একই ডেটায় ১২টি Classical ও Neural মডেলের Plain ও Augmented কর্মক্ষমতা নির্ণয় করে সেরা আর্কিটেকচার নির্বাচন</td>
      <td style="text-align: left;">ক্যাটাগরি ১–৩ (<code>N, S, V</code>)</td>
      <td style="text-align: left;">ট্রেইনকৃত মডেল ও বেঞ্চমার্ক JSON (<code>models/trained_models/</code>) এবং ওয়েব রিপোর্ট</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>২</strong></td>
      <td style="text-align: left;"><strong>ডিভাইস Beat মডেল, অপ্টিমাইজেশন ও ৫০ Hz ফিল্টার</strong></td>
      <td style="text-align: left;"><code>macro-F1</code> ভিত্তিক আর্লি-স্টপিং, <code>INT8</code> কোয়ান্টাইজেশন এবং অফলাইন ও ফার্মওয়্যার ফিল্টারের সামঞ্জস্য নিশ্চিতকরণ</td>
      <td style="text-align: left;">ক্যাটাগরি ১–৩ (<code>N, S, V</code>)</td>
      <td style="text-align: left;"><code>models/optimized_models/</code> আর্টিফ্যাক্ট, <code>model.h</code> হেডার, Arena রিপোর্ট ও <code>CardioEdgeAI.ino</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৩</strong></td>
      <td style="text-align: left;"><strong>নিয়মভিত্তিক SQI Gate ও Rate Engine</strong></td>
      <td style="text-align: left;">AI লোড ব্যতীত নির্ভুল গাণিতিক সূত্রে নয়েজ বর্জন এবং BPM-ভিত্তিক হার্ট-রেট অ্যানোমালি নির্ণয় (<code>0 KB</code> ML)</td>
      <td style="text-align: left;"><code>#9 Noisy (~)</code>, <code>#6 Bradycardia</code>, <code>#7 Tachycardia</code></td>
      <td style="text-align: left;">অফলাইন ভ্যালিডেশন স্ক্রিপ্ট, মেট্রিক্স ও ফার্মওয়্যার লজিক</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৪</strong></td>
      <td style="text-align: left;"><strong>Rhythm (AFib / AFL) ও BBB মডেল</strong></td>
      <td style="text-align: left;">একক বিটে শনাক্ত-অযোগ্য ছন্দ ও কন্ডাকশন সমস্যা ধরতে RR ও ৫–১০ সেকেন্ড স্ট্রিপ মডেল নির্মাণ</td>
      <td style="text-align: left;">ক্যাটাগরি ৪, ৫, ৮ (<code>AFib, AFL, BBB</code>)</td>
      <td style="text-align: left;"><code>master_rhythm.npz</code>, <code>INT8</code> রিদম মডেল ও মূল্যায়ন রিপোর্ট</td>
    </tr>
  </tbody>
</table>

### নির্বাহ ক্রম ও অভিন্ন মানদণ্ড

- **নির্বাহ ক্রম:** প্রসেস ১ → প্রসেস ২ → প্রসেস ৪ (প্রসেস ৩ স্বাধীন হওয়ায় প্রসেস ১–২-এর সমান্তরালে সম্পাদনযোগ্য)।
- **অভিন্ন স্প্লিট ও প্যারামিটার:** সর্বদা রোগী-ভিত্তিক বিভাজন (`patient_id`), `SEED = 42`, এবং ক্লাস ওয়েট (`N 0.046`, `S 0.585`, `V 0.24`)।
- **চূড়ান্ত ফরম্যাট ও ল্যাটেন্সি:** MCU-তে প্রেরণযোগ্য প্রতিটি নেটওয়ার্ক চূড়ান্তভাবে `Full-INT8` ফরম্যাটে রূপান্তরিত হয় এবং মডেলের ল্যাটেন্সি স্থানীয় পিসি (এবং হার্ডওয়্যার) পরিবেশে পরিমাপ করা হয়।

---

## প্রসেস ১ — `N / S / V` মডেল তুলনা ও রোবাস্টনেস মূল্যায়ন

### ১.১ লক্ষ্য ও পরিধি
থিসিসের প্রধান তুলনামূলক টেবিলের জন্য ৬টি Neural মডেল (`6, 7, 8, 9, 10, 10kd`) এবং ৬টি Classical বেসলাইন (`1, 2, 3x, 3l, 4l, 4r`) একই `master_common.npz` ডেটাসেটে দুটি মোডে ট্রেইন ও মূল্যায়ন করা হয়: **(ক) Plain** এবং **(খ) Augmentation (`--augment all`: NSTDB noise + 128 Hz rate + polarity flip)**।

### ১.২ ধাপে ধাপে নির্বাহ প্রক্রিয়া

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">ধাপ</th>
      <th style="text-align: left;">কার্যক্রম</th>
      <th style="text-align: left;">কমান্ড / পদ্ধতি</th>
      <th style="text-align: left;">উৎপন্ন ফাইল</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">১ক</td>
      <td style="text-align: left;">Neural ও Classical ট্রেইনিং (Plain)</td>
      <td style="text-align: left;"><code>tools/train_common_all.sh --only 6,7,8,9,10,10kd</code><br><code>tools/train_common_all.sh --only 1,2,3x,3l,4l,4r</code></td>
      <td style="text-align: left;"><code>models/trained_models/&lt;model&gt;/</code> (<code>.keras</code>, <code>.tflite</code> ও <code>&lt;model&gt;.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">১খ</td>
      <td style="text-align: left;">Neural ও Classical ট্রেইনিং (Augmented)</td>
      <td style="text-align: left;"><code>tools/train_common_all.sh --only 6,7,8,9,10,10kd --augment all --tag aug</code><br><code>tools/train_common_all.sh --only 1,2,3x,3l,4l,4r --augment all --tag aug</code></td>
      <td style="text-align: left;"><code>models/trained_models/aug/&lt;model&gt;/</code> (মডেল ও <code>&lt;model&gt;_aug.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">১গ</td>
      <td style="text-align: left;">নয়েজ, পোলারিটি ও ক্রস-ডেটাবেস মূল্যায়ন</td>
      <td style="text-align: left;"><code>python -I src/evaluation/noise_robustness.py [--tag aug]</code><br><code>python -I src/evaluation/test_c_by_database.py --tag aug</code><br><code>python -I src/evaluation/common_report.py</code></td>
      <td style="text-align: left;"><code>robustness[_aug].json</code>, <code>test_c_by_database[_aug].json</code>, <code>docs/COMMON_MODELS.md</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">১ঘ</td>
      <td style="text-align: left;">TFLite Micro প্রকৃত RAM Arena পরিমাপ</td>
      <td style="text-align: left;"><code>tools/tflm_build.sh</code> (একবার)<br><code>python src/evaluation/tflm_arena.py --binary &lt;path&gt; --version &lt;commit&gt;</code></td>
      <td style="text-align: left;"><code>docs/common_results/tflm.json</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">১ঙ</td>
      <td style="text-align: left;">ওয়েব রিপোর্ট এক্সপোর্ট (ঐচ্ছিক UI)</td>
      <td style="text-align: left;"><code>python tools/optimize_models.py</code><br><code>python tools/export_web_models.py</code></td>
      <td style="text-align: left;"><code>models/optimized_models/</code> ও <code>website/models.html</code> ডেটা</td>
    </tr>
  </tbody>
</table>

### ১.৩ Google Colab-এ GPU ট্রেইনিং ও পুনরুদ্ধার

ল্যাপটপের পরিবর্তে Google Colab T4 GPU-তে ট্রেইনিং করতে চাইলে (`notebooks/Train_Common_Colab.ipynb`-এ Neural, Classical, Augmented ও Deploy সবগুলো `#@param` টগলযুক্ত রয়েছে):

```bash
# ১. কোড ও Slim ডেটাসেট বান্ডেল তৈরি (Drive/Colab আপলোডের জন্য)
tools/colab_bundle.sh

# ২. Colab থেকে ডাউনলোডকৃত আর্কাইভ লোকাল প্রজেক্টে সমন্বয় ও ল্যাপটপ ল্যাটেন্সি পরিমাপ
tools/colab_takeback.sh cardio_results_plain.zip
tools/colab_takeback.sh cardio_results_aug.zip --tag aug
```

*(নোট: `train_common_all.sh` সম্পন্ন মডেলগুলো স্বয়ংক্রিয়ভাবে স্কিপ করে রিজিউম করে; পুনরায় চালাতে `--force` ব্যবহৃত হয় এবং লগ `data/.cache/train/`-এ সংরক্ষিত থাকে।)*

### ১.৪ যাচাই মানদণ্ড (Process 1 Verification)

- ট্রেইনিং লগে `class weights:` লাইনে `V ≈ 0.24` নিশ্চিত করা (ভুলক্রমে `~0.0002` হলে মডেল `V` শ্রেণি শেখে না)।
- প্রতিটি JSON-এর `after` অংশে `INT8` মেট্রিক্স বিদ্যমান এবং তা `float32`-এর নিকটবর্তী।
- মডেল কোড পরিবর্তনের পর `python tests/test_common_models.py` (৮টি ইউনিট টেস্ট) উত্তীর্ণ।
- `noise_robustness` পরীক্ষায় `--tag aug` চালের বিপরীত-পোলারিটি `macro-F1` Plain চালের চেয়ে উল্লেখযোগ্যভাবে উন্নত।

---

## প্রসেস ২ — ফাইনাল ডিভাইস Beat মডেল ও ৫০ Hz ফিল্টার সামঞ্জস্য

### ২.১ প্রসেস ১ থেকে পার্থক্যের কারণ
তুলনামূলক চালে `EarlyStopping` মনিটর করে `val_accuracy` এবং ভ্যালিডেশন সেটে থাকে কেবল `MIT-BIH`-এর ৪টি রেকর্ড (`10,250` বিট, যার মাত্র `170`টি `S` বিট = `1.7%`)। ফলে সংখ্যাগরিষ্ঠ `N` বিটের কারণে প্রাথমিক ইপকেই ট্রেনিং থেমে যেতে পারে। প্রসেস ২-এ তুলনামূলক ফলাফল অপরিবর্তিত রেখে নিচের দুটি উন্নয়ন পৃথক `--tag deploy` ফ্ল্যাগে যাচাই করা হয়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">উপাদান</th>
      <th style="text-align: left;">কোড মডিউল ও মেথড</th>
      <th style="text-align: left;">বাস্তবায়ন বিবরণ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>সম্প্রসারিত <code>val</code> সেট</strong></td>
      <td style="text-align: left;"><code>src/models/common_data.py</code> — <code>masks()</code></td>
      <td style="text-align: left;"><code>MIT-BIH</code> (৪ রেকর্ড) + <code>SVDB val</code> (৭ রেকর্ড) মিলিয়ে <code>28,411</code> বিট (<code>N 25,998</code>, <code>S 1,013</code>, <code>V 1,400</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Macro-F1 EarlyStopping</strong></td>
      <td style="text-align: left;"><code>src/models/train_common_nn.py</code> — <code>callbacks()</code>, <code>fit()</code></td>
      <td style="text-align: left;"><code>val_accuracy</code>-এর পরিবর্তে ভ্যালিডেশন <code>macro-F1</code> অনুযায়ী <code>best_epoch</code> নির্বাচন</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>পৃথক ডিপ্লয় ট্যাগ</strong></td>
      <td style="text-align: left;"><code>--tag deploy</code></td>
      <td style="text-align: left;">আউটপুট: <code>models/trained_models/deploy/&lt;model&gt;/</code> (মডেল ও <code>&lt;model&gt;_deploy.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>ইউনিট টেস্ট</strong></td>
      <td style="text-align: left;"><code>tests/test_common_models.py</code></td>
      <td style="text-align: left;">নতুন <code>val</code> বিভাজন ও <code>macro-F1</code> মেট্রিক যাচাই</td>
    </tr>
  </tbody>
</table>

### ২.২ অফলাইন বনাম ফার্মওয়্যার ৫০ Hz ফিল্টার যাচাই
ডেটাসেটের ৪র্থ-অর্ডার zero-phase ব্যান্ড-পাস ফিল্টার `50 Hz` মেইন্স নয়েজকে `-18.6 dB` অ্যাটেনুয়েট করে, যেখানে প্রাথমিক causal biquad `-5.7 dB` করত (`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`-তে ইতিমধ্যেই `g_notch` যুক্ত রয়েছে):

1. `src/evaluation/frequency_response.py` দ্বারা ডেটাসেট বনাম ফার্মওয়্যার ফিল্টারের (`0.5–40 Hz` ও `50 Hz`) ফ্রিকোয়েন্সি রেসপন্স পরিমাপ।
2. `src/evaluation/mains_hum.py` দ্বারা `Test A` বিটে বিভিন্ন অ্যাম্প্লিচিউডের `50 Hz` hum যোগ করে `INT8` মডেলের নির্ভুলতা যাচাই।
3. নির্ভুলতা উল্লেখযোগ্য হ্রাস পেলে `src/models/augment.py`-তে `mains` (`50 Hz` ও হারমোনিক্স) অগমেন্টেশন যুক্ত করে `--tag deploy` মডেল পুনঃট্রেইনিং।

### ২.৩ ফার্মওয়্যার হেডার এক্সপোর্ট ও Arena যাচাই

```bash
python deploy/tflite/export_model_header.py --model models/trained_models/deploy/<model>/int8.tflite
# অথবা optimization পাইপলাইন থেকে:
python tools/optimize_models.py
cp models/optimized_models/headers/<selected>_model.h deploy/esp32/CardioEdgeAI/model.h
```

এরপর `tflm_arena.py` দ্বারা নিশ্চিত করা হয় যে মডেলের প্রকৃত টেনসর এরিনা `CardioEdgeAI.ino`-এর `kTensorArenaSize` (`48 KB`)-এর সীমার ভেতরে রয়েছে।

---

## প্রসেস ৩ — নিয়মভিত্তিক SQI Gate ও Rate Engine (`0 KB` ML)

এই ধাপে কোনো নিউরাল নেটওয়ার্ক ট্রেইনিং ছাড়াই সম্পূর্ণ ব্যাখ্যাযোগ্য গাণিতিক নিয়ম অফলাইনে যাচাই করে ফার্মওয়্যারে যুক্ত করা হয়:

### ৩.১ Signal Quality Gate (`SQI` — `src/evaluation/sqi_rules.py`)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">SQI নিয়ম</th>
      <th style="text-align: left;">পর্যবেক্ষণকৃত সংকেত / হার্ডওয়্যার পিন</th>
      <th style="text-align: left;">শনাক্তকৃত ত্রুটি</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>Lead-off Check</strong></td>
      <td style="text-align: left;"><code>AD8232</code>-এর <code>LO+</code> / <code>LO-</code> ডিজিটাল পিন</td>
      <td style="text-align: left;">ইলেকট্রোড ত্বক থেকে বিচ্ছিন্ন বা আলগা হওয়া</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Flat-line Check</strong></td>
      <td style="text-align: left;">শেষ <code>1–2 s</code> উইন্ডোর Standard Deviation (<code>std ≈ 0</code>)</td>
      <td style="text-align: left;">সেন্সর সংযোগ বিচ্ছিন্ন বা শূন্য ইনপুট</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>ADC Saturation</strong></td>
      <td style="text-align: left;">12-bit ADC-র সর্বনিম্ন/সর্বোচ্চ প্রান্তে আটকে থাকা</td>
      <td style="text-align: left;">অ্যামপ্লিফায়ার ওভারলোড বা ক্লিপিং</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Spectral / Mains Noise</strong></td>
      <td style="text-align: left;">উচ্চ-ফ্রিকোয়েন্সি পাওয়ার / মোট পাওয়ার এবং <code>50 Hz</code> পাওয়ার অনুপাত</td>
      <td style="text-align: left;">মোশন আর্টিফ্যাক্ট, EMG ও মেইন্স নয়েজ</td>
    </tr>
  </tbody>
</table>

- **অফলাইন বেঞ্চমার্ক:** `data/raw/challenge2017/`-এর কাঁচা `~` (`Noisy`, `279` রেকর্ড) বনাম `N` (`5,076` রেকর্ড) এবং পরিষ্কার রেকর্ডে `nstdb_noise.npz` যোগ করে বিভিন্ন SNR-এ True Positive ও False Rejection হার পরিমাপ। *(সীমাবদ্ধতা: `LO+/LO-` হার্ডওয়্যার বোর্ডে যাচাইযোগ্য।)*

### ৩.২ Rate Engine (`src/evaluation/rate_rules.py`)
- শেষ `N`-টি R-peak-এর RR ইন্টারভ্যাল থেকে গড় BPM নির্ণয়: `< 60 bpm` → Bradycardia, `> 100 bpm` → Tachycardia।
- **অফলাইন যাচাই:** `master_common.npz`-এর `r` কলাম থেকে হার হিসাব করে `rhythm_grp` (`BRADY 145,640`, `TACHY 161,149`, `SR 1,165,858`) লেবেলের সাথে থ্রেশহোল্ড ও `N` টিউনিং।
- **সীমাবদ্ধতা:** `Chapman`/`PTB-XL` লেবেল `10`-সেকেন্ড রেকর্ড-লেভেল, `TACHY` গ্রুপে `SVT/AT` অন্তর্ভুক্ত, এবং ডিভাইসের নিজস্ব `CardioEdgeAI.ino` R-detector-এর অফলাইন নির্ভুলতা পৃথকভাবে যাচাইযোগ্য।

---

## প্রসেস ৪ — Rhythm মডেল (`AFib / AFL`) ও রেকর্ড-লেভেল `BBB`

### ৪.১ ডেটাসেট উৎস ও সতর্কতা

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">রিদম গ্রুপ</th>
      <th style="text-align: center;">বিট সংখ্যা</th>
      <th style="text-align: left;">উৎসসমূহ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>AFIB</code></td>
      <td style="text-align: center;"><code>637,682</code></td>
      <td style="text-align: left;"><code>AFDB</code> (<code>510,030</code> — ২৩ রেকর্ড), <code>Challenge 2017</code> (<code>36,791</code>), <code>CPSC 2018</code> (<code>28,001</code>), <code>Chapman</code> (<code>25,498</code>), <code>PTB-XL</code> (<code>20,737</code>), <code>MIT-BIH</code> (<code>11,481</code>), <code>INCART</code> (<code>5,144</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>AFL</code></td>
      <td style="text-align: center;"><code>131,709</code></td>
      <td style="text-align: left;"><code>Chapman</code> (<code>117,553</code>), <code>AFDB</code> (<code>11,711</code>), <code>MIT-BIH</code> (<code>1,381</code>), <code>PTB-XL</code> (<code>1,064</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>SR</code></td>
      <td style="text-align: center;"><code>1,165,858</code></td>
      <td style="text-align: left;"><code>AFDB</code>, <code>Challenge 2017</code>, <code>PTB-XL</code>, <code>Chapman</code>, <code>MIT-BIH</code>, <code>CPSC 2018</code>, <code>SVDB</code></td>
    </tr>
  </tbody>
</table>

- **ডেটাবেস শর্টকাট নিয়ন্ত্রণ:** `AFIB`-এর `80%` `AFDB`-তে এবং `AFL`-এর `89%` `Chapman`-এ থাকায় `patient_id` বিভাজনের পাশাপাশি **Leave-One-Database-Out** ক্রস-ডেটাবেস মূল্যায়ন বাধ্যতামূলক।
- **ডুপ্লিকেট ও গ্র্যানুলারিটি:** `Chapman`-এর `43`টি discordant অনুলিপি জোড়া (`AFIB` vs `AFL`) ট্রেইনিংয়ের পূর্বে পর্যালোচনা করতে হবে এবং `AFDB`/`MIT-BIH` (সেগমেন্ট-লেভেল) বনাম বাকি ডেটাবেসের (`10 s` রেকর্ড-লেভেল) পার্থক্য বিবেচনায় রাখতে হবে।

### ৪.২ ধাপসমূহ (৪ক – ৪ঘ)

1. **৪ক — RR-Interval বেসলাইন:** `master_common.npz`-এর `r` থেকে `8–16`টি ধারাবাহিক RR ইন্টারভ্যাল নিয়ে `RMSSD`, `SDNN`, `pNN50`, `CV` ও `Sample Entropy` ফিচারে Logistic Regression / ছোট Boosted Tree (`SR / AFIB / AFL`) — নিয়মিত RR-যুক্ত `AFL` কতটুকু আলাদা হয় তা নির্ণয়ের জন্য।
2. **৪খ — স্ট্রিপ ডেটাসেট (`data/processed/master_rhythm.npz`):** `src/data/build_rhythm.py` দ্বারা কাঁচা রেকর্ড থেকে `5–10 s` ডাউনস্যাম্পলকৃত স্ট্রিপ (`120 / 180 Hz`, `patient_id` স্প্লিট) নির্মাণ ও কাঁচা ফাইলের সাথে অডিট।
3. **৪গ — স্ট্রিপ `INT8` 1D-CNN:** `~20–30 KB` `INT8` মডেল ট্রেইনিং ও `4ক` বেসলাইনের সাথে `Macro-F1`, ক্রস-ডেটাবেস স্কোর ও `tflm_arena.py` তুলনা।
4. **৪ঘ — `BBB` (ক্যাটাগরি ৮):** Beat-level `L` (`4` জন রোগী) ও `R` (`8` জন রোগী) পর্যাপ্ত রোগী-বৈচিত্র্য না থাকায় `PTB-XL`, `Chapman` ও `CPSC 2018`-এর রেকর্ড-লেভেল (`LBBB 1,012`, `RBBB 3,047` রেকর্ড) দিয়ে স্ট্রিপ মডেল নির্মাণ এবং `MIT-BIH` টেস্ট ভাগের `L` (`4,124` বিট, ২ রোগী) ও `R` (`3,475` বিট, ৩ রোগী)-তে মূল্যায়ন।

---

## পরবর্তী ডিপ্লয়েমেন্ট ও ভ্যালিডেশন ক্ষেত্র

- **অন-ডিভাইস হার্ডওয়্যার মূল্যায়ন:** নির্বাচিত `model.h` (`ESP32-S3`-এ ফ্ল্যাশ) এবং রিয়েল-টাইম Inference Latency (`ms/beat`), SRAM/Flash Footprint ও Power Consumption (`mW`) পরিমাপ।
- **ক্লিনিক্যাল রেফারেন্স পরীক্ষা:** `Bionet CardioTouch 3000` থেকে সংগৃহীত রেকর্ডে (`machine/data-collection/`) মডেলের অফলাইন ও অন-ডিভাইস পারফরম্যান্স যাচাই।
- **ভবিষ্যৎ সম্প্রসারণ:** `Paced` বিট, `WPW`, `1AVB` ও `ST-T` পরিবর্তন (`MAX30003 @ 0.05 Hz` মোড)।

---

## ত্রুটি সমাধান (Troubleshooting)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">সমস্যা / লক্ষণ</th>
      <th style="text-align: left;">প্রতিকার</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;">মডেল <code>V</code> শ্রেণি শনাক্ত করছে না (<code>V ≈ 0.0002</code>)</td>
      <td style="text-align: left;"><code>src/models/common_data.py</code>-এ <code>V1_COUNTS</code> ও <code>class weights:</code> লগ যাচাই; <code>python tests/test_common_models.py</code> ও <code>test_common_format.py</code> চালিয়ে পুনরায় ট্রেইনিং</td>
    </tr>
    <tr>
      <td style="text-align: left;">ফলাফল JSON-এ <code>after</code> (<code>INT8</code>) অনুপস্থিত বা এরর</td>
      <td style="text-align: left;"><code>python -I src/models/train_common_nn.py --quantize --bench --models &lt;model&gt;</code> অথবা <code>python tools/optimize_models.py</code> রান করা</td>
    </tr>
    <tr>
      <td style="text-align: left;">ট্রেইনিং বা Colab সেশন মাঝপথে বিচ্ছিন্ন হওয়া</td>
      <td style="text-align: left;"><code>live/</code> ফোল্ডার বা সম্পন্ন JSON রেখে একই কমান্ড পুনরায় চালালে বাকি মডেল থেকে রিজিউম হয়</td>
    </tr>
  </tbody>
</table>
