# ডেটাসেট-পরবর্তী প্রসেসিং, মডেল ট্রেইনিং ও ডিপ্লয়েমেন্ট পাইপলাইন

*একীভূত কমন ডেটাসেট (`master_common.npz` → `master_train.npz` ও `master_rhythm.npz`) প্রস্তুত হওয়ার পরবর্তী চারটি ধাপ—(১) Beat (`beat` / `beat7`) ও Rhythm (`rhythm`) ১৩-মডেল তুলনামূলক ট্রেইনিং ও রোবাস্টনেস মূল্যায়ন, (২) ডিপ্লয় মডেল অপ্টিমাইজেশন ও ৫০ Hz ফিল্টার সামঞ্জস্য, (৩) ওয়েব ৩-লেয়ার লাইভ অ্যানালাইসিস + `SQI` / `Rate` ও প্যাটার্ন রুল, এবং (৪) মাল্টি-টাস্ক `Rhythm` (`6` শ্রেণি) ও `LBBB/RBBB` (`beat7`)—সম্পাদনের কারিগরি নির্দেশিকা।*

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
      <td style="text-align: left;"><strong>১৩-মডেল তুলনা ও রোবাস্টনেস (<code>beat</code> / <code>beat7</code>)</strong></td>
      <td style="text-align: left;">একই ডেটায় ১৩টি মডেল (৭ Neural + ৬ Classical) Plain ও Augmented মোডে ট্রেইন করে সেরা আর্কিটেকচার নির্বাচন</td>
      <td style="text-align: left;"><code>beat</code> (<code>N, S, V</code>) ও <code>beat7</code> (<code>N, L, R, S, V, F, Q</code>)</td>
      <td style="text-align: left;"><code>models/trained_models/</code>, বেঞ্চমার্ক JSON ও ওয়েব রিপোর্ট</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>২</strong></td>
      <td style="text-align: left;"><strong>ডিভাইস মডেল অপ্টিমাইজেশন ও ৫০ Hz ফিল্টার</strong></td>
      <td style="text-align: left;"><code>macro-F1</code> আর্লি-স্টপিং, <code>INT8</code> কোয়ান্টাইজেশন, <code>optimization_summary.json</code> ও অফলাইন/ফার্মওয়্যার ফিল্টার সামঞ্জস্য</td>
      <td style="text-align: left;"><code>beat</code>, <code>beat7</code> ও <code>rhythm</code> ডিপ্লয় মডেল</td>
      <td style="text-align: left;"><code>models/optimized_models/</code>, <code>model.h</code>, Arena রিপোর্ট ও <code>CardioEdgeAI.ino</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৩</strong></td>
      <td style="text-align: left;"><strong>নিয়মভিত্তিক SQI, Rate ও Pattern Rules + ওয়েব টেস্ট</strong></td>
      <td style="text-align: left;">নয়েজ বর্জন, BPM নির্ণয় এবং Beat + Rhythm + Pattern Rules (<code>VT, Bigeminy, Pause, SVT</code>) একত্রে ওয়েব ও ফার্মওয়্যারে চালানো</td>
      <td style="text-align: left;"><code>#9 Noisy</code>, <code>#6 Brady</code>, <code>#7 Tachy</code>, <code>VT/Bigeminy/Pause</code></td>
      <td style="text-align: left;"><code>src/evaluation/live_analyze.py</code>, <code>website/</code> ৩-লেয়ার UI ও ডিভাইস লজিক</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৪</strong></td>
      <td style="text-align: left;"><strong>৬-ক্লাস Rhythm (<code>--task rhythm</code>) ও <code>LBBB/RBBB</code> (<code>beat7</code>)</strong></td>
      <td style="text-align: left;">২০-বিট ব্লক ও রেকর্ডিং-গড় প্রেডিকশনে <code>AFib/AFL/Brady/Tachy/Other</code> এবং <code>beat7</code>-এ <code>L/R/F/Q</code> শ্রেণিবিন্যাস</td>
      <td style="text-align: left;"><code>SR, AFIB, AFL, BRADY, TACHY, OTHER</code> + <code>LBBB, RBBB</code></td>
      <td style="text-align: left;"><code>master_rhythm.npz</code>, <code>models/rhythm_models/</code> ও <code>beat7</code> মডেলসমূহ</td>
    </tr>
  </tbody>
</table>

### নির্বাহ ক্রম ও অভিন্ন মানদণ্ড

- **নির্বাহ ক্রম:** প্রসেস ১ → প্রসেস ২ ও প্রসেস ৪ ([`Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb)-এ `beat7 + rhythm` একত্রে অথবা পৃথক টাস্ক হিসেবে নির্বাহযোগ্য) → প্রসেস ৩ (ওয়েব ৩-লেয়ার লাইভ অ্যানালাইসিস ও `ESP32-S3` ফার্মওয়্যার সমন্বয়)।
- **অভিন্ন স্প্লিট ও ক্লাস ওয়েট (`SEED = 42`, `patient_id` বিভাজন):**
  - `--task beat`: নির্ধারিত ফর্মুলা ওয়েট (`N 0.046`, `S 0.585`, `V 0.24`)
  - `--task beat7`: স্মুদড ইনভার্স-ফ্রিকোয়েন্সি ওয়েট (`^0.65`, সীমা `0.25..15.0`) এবং `val_macro_f1` ভিত্তিক আর্লি-স্টপিং
  - `--task rhythm`: ব্যালান্সড ইনভার্স-ফ্রিকোয়েন্সি ওয়েট (সীমা `0.25..5.0`) এবং `val_macro_f1` ভিত্তিক আর্লি-স্টপিং
- **মডেল কোয়ান্টাইজেশন ও ল্যাটেন্সি:** MCU-তে স্থাপনযোগ্য প্রতিটি নিউরাল নেটওয়ার্ক `Full-INT8` ফরম্যাটে রূপান্তরিত হয় এবং মডেলের ইনফারেন্স ল্যাটেন্সি স্থানীয় কম্পিউটার ও `tflm_arena.py` পরিবেশে পরিমাপ করা হয়।

---

## প্রসেস ১ — ১৩-মডেল তুলনা (`beat` / `beat7` / `rhythm`) ও রোবাস্টনেস মূল্যায়ন

### ১.১ লক্ষ্য ও পরিধি
আর্কিটেকচারসমূহের তুলনামূলক বেঞ্চমার্ক মূল্যায়নের জন্য মোট **১৩টি মডেল** — ৭টি Neural মডেল (`5, 6, 7, 8, 9, 10, 10kd`) এবং ৬টি Classical বেসলাইন (`1, 2, 3x, 3l, 4l, 4r`) — অভিন্ন ডেটাসেটে দুটি মোডে প্রশিক্ষিত ও মূল্যায়িত হয়: **(ক) Plain** এবং **(খ) Augmentation (`--augment all`: NSTDB noise + 128 Hz rate + polarity flip)**। Neural (`train_common_nn.py`) ও Classical (`train_common_classical.py`) উভয় স্ক্রিপ্টেই `--task beat|beat7|rhythm` সমর্থিত।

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
      <td style="text-align: left;">Neural ও Classical ট্রেইনিং (Plain / টাস্কভেদে)</td>
      <td style="text-align: left;"><code>tools/train_common_all.sh --only 5,6,7,8,9,10,10kd [--task beat|beat7|rhythm]</code><br><code>tools/train_common_all.sh --only 1,2,3x,3l,4l,4r [--task beat|beat7|rhythm]</code></td>
      <td style="text-align: left;"><code>models/trained_models/</code> (<code>beat/beat7</code>) বা <code>models/rhythm_models/</code> (<code>rhythm</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">১খ</td>
      <td style="text-align: left;">Neural ও Classical ট্রেইনিং (Augmented)</td>
      <td style="text-align: left;"><code>tools/train_common_all.sh --only 5,6,7,8,9,10,10kd --augment all --tag aug</code><br><code>tools/train_common_all.sh --only 1,2,3x,3l,4l,4r --augment all --tag aug</code></td>
      <td style="text-align: left;"><code>models/trained_models/aug/</code> ও <code>models/rhythm_models/aug/</code> (মডেল ও JSON)</td>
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
      <td style="text-align: left;">ওয়েব রিপোর্ট এক্সপোর্ট ও লাইভ UI (৩-ট্যাব / ৩-লেয়ার)</td>
      <td style="text-align: left;"><code>python tools/optimize_models.py</code><br><code>python tools/export_web_models.py</code><br><code>bash tools/launch_web.sh</code></td>
      <td style="text-align: left;"><code>models/optimized_models/</code> ও <code>website/models.html</code> (Trained / Optimized / Comparison) + <code>index.html</code> লাইভ অ্যানালাইজার</td>
    </tr>
  </tbody>
</table>

### ১.৩ Google Colab-এ GPU ট্রেইনিং ও ফলাফল পুনরুদ্ধার

স্থানীয় কম্পিউটারের পরিবর্তে Google Colab T4 GPU পরিবেশে প্রশিক্ষণ সম্পাদনের জন্য [`notebooks/Train_Common_Colab.ipynb`](../notebooks/Train_Common_Colab.ipynb) ব্যবহৃত হয়, যেখানে ১৩টি মডেলের জন্য `beat`, `beat7`, `rhythm` এবং যৌথ `beat7 + rhythm` নির্বাহের `#@param` কনফিগারেশন, `MAX_MODELS_PER_SESSION`, এবং প্রতিটি মডেল শেষে Google Drive-এর `live/` ডিরেক্টরিতে স্বয়ংক্রিয় সিঙ্ক সুবিধা অন্তর্ভুক্ত রয়েছে:

```bash
# ১. কোড ও Slim ডেটাসেট বান্ডেল তৈরি (code.zip + master_train.npz + master_rhythm.npz + NSTDB)
tools/colab_bundle.sh

# ২. Colab থেকে প্রাপ্ত আর্কাইভ বা live-*.zip স্থানীয় প্রজেক্টে সমন্বয় ও ওয়েব রিপোর্ট হালনাগাদ
tools/colab_takeback.sh ~/Downloads/cardio_results_plain.zip
tools/colab_takeback.sh ~/Downloads/live-*.zip
```

*(দ্রষ্টব্য: `train_common_all.sh` এবং Colab-এর `live/` সিঙ্ক ইতিমধ্যে সম্পন্ন মডেলসমূহ স্বয়ংক্রিয়ভাবে পরিহার করে অবশিষ্ট অংশ থেকে পুনরায় শুরু করে; পুনঃপ্রশিক্ষণের জন্য `--force` ফ্ল্যাগ ব্যবহৃত হয় এবং কার্যবিবরণী `data/.cache/train_logs/`-এ সংরক্ষিত থাকে।)*

### ১.৪ যাচাই মানদণ্ড (Process 1 Verification)

- ট্রেইনিং লগে `class weights:` লাইনে টাস্কভেদে সঠিক ওয়েট নিশ্চিত করা (যেমন `beat`-এ `V ≈ 0.24`; ভুলক্রমে `~0.0002` হলে মডেল `V` শেখে না; `beat7`-এ `^0.65` ও `rhythm`-এ ব্যালান্সড ওয়েট)।
- প্রতিটি JSON-এর `after` অংশে `INT8` মেট্রিক্স বিদ্যমান এবং তা `float32`-এর নিকটবর্তী।
- মডেল বা টাস্ক কোড পরিবর্তনের পর `python -m pytest tests/test_common_models.py tests/test_common_tasks.py tests/test_live_pipeline.py` উত্তীর্ণ হওয়া।
- `noise_robustness` পরীক্ষায় `--tag aug` মডেলের বিপরীত-পোলারিটি `macro-F1` Plain মডেলের চেয়ে উল্লেখযোগ্যভাবে উন্নত।

---

## প্রসেস ২ — ফাইনাল ডিভাইস Beat মডেল ও ৫০ Hz ফিল্টার সামঞ্জস্য

### ২.১ প্রসেস ১ থেকে পার্থক্যের কারণ
বেসলাইন প্রশিক্ষণে `EarlyStopping` মনিটর করে `val_accuracy` এবং ভ্যালিডেশন সেটে থাকে কেবল `MIT-BIH`-এর ৪টি রেকর্ড (`10,250` বিট, যার মাত্র `170`টি `S` বিট = `1.7%`)। ফলে সংখ্যাগরিষ্ঠ `N` বিটের কারণে প্রাথমিক ইপকেই প্রশিক্ষণ সমাপ্ত হতে পারে। প্রসেস ২-এ তুলনামূলক ফলাফল অপরিবর্তিত রেখে নিচের দুটি উন্নয়ন পৃথক `--tag deploy` ফ্ল্যাগে যাচাই করা হয়:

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
      <td style="text-align: left;"><code>tests/test_common_models.py</code> ও <code>test_common_tasks.py</code></td>
      <td style="text-align: left;"><code>beat</code>, <code>beat7</code>, <code>rhythm</code> বিভাজন ও <code>macro-F1</code> মেট্রিক যাচাই</td>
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
# অথবা অপ্টিমাইজেশন পাইপলাইন থেকে:
python tools/optimize_models.py
cp models/optimized_models/headers/<selected>_model.h deploy/esp32/CardioEdgeAI/model.h
```

এরপর `tflm_arena.py` দ্বারা নিশ্চিত করা হয় যে মডেলের প্রকৃত টেনসর এরিনা `CardioEdgeAI.ino`-এর `kTensorArenaSize` (`48 KB`)-এর সীমার ভেতরে রয়েছে।

---

## প্রসেস ৩ — নিয়মভিত্তিক SQI, Rate ও Pattern Rules + ওয়েব ৩-লেয়ার লাইভ অ্যানালাইসিস

এই ধাপে কোনো অতিরিক্ত ML মডেল ছাড়াই ব্যাখ্যাযোগ্য গাণিতিক নিয়ম (Rate / SQI / Pattern Rules) ওয়েব অ্যানালাইজার (`src/evaluation/live_analyze.py`) এবং ফার্মওয়্যারে (`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`) যুক্ত হয়:

### ৩.১ Signal Quality Gate (`SQI` — ফার্মওয়্যার ও সিগন্যাল চেক)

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

### ৩.২ Rate Engine ও Multi-Beat Pattern Rules (`0 KB` ML)
- **গড় BPM ও HR থ্রেশহোল্ড:** শেষ `N`-টি R-peak-এর RR ইন্টারভ্যাল থেকে গড় BPM নির্ণয়: `< 60 bpm` → Bradycardia, `> 100 bpm` → Tachycardia (`master_common.npz`-এর `r` কলাম ও `rhythm_grp`: `BRADY 145,640`, `TACHY 161,149`, `SR 1,165,858` লেবেলের সাথে সামঞ্জস্যপূর্ণ)।
- **ওয়েব ৩-লেয়ার প্যাটার্ন রুল ([`src/evaluation/live_analyze.py`](../src/evaluation/live_analyze.py) ও `website/js/app.js`):**
  - `3+` পরপর `V` বিট → **Ventricular Tachycardia (`VT`)**
  - পর্যায়ক্রমিক `N-V-N-V` (`4+` বিট) বা পরপর `2+` `V` বিট → **Ventricular Bigeminy / Couplet**
  - `RR > 2.0 s` → **Sinus Pause / Arrest**
  - `3+` পরপর `S` বিট → **PAC Run / SVT Trigger**
- **সীমাবদ্ধতা:** `Chapman`/`PTB-XL` লেবেল `10`-সেকেন্ড রেকর্ড-লেভেল এবং ডিভাইসের নিজস্ব `CardioEdgeAI.ino` R-detector-এর অফলাইন নির্ভুলতা `src/evaluation/r_detector_eval.py` দিয়ে যাচাইযোগ্য।

---

## প্রসেস ৪ — ৬-ক্লাস Rhythm মডেল (`--task rhythm`) ও `LBBB/RBBB` (`--task beat7`)

### ৪.১ ডেটাসেট উৎস ও সতর্কতা

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">রিদম / কন্ডাকশন গ্রুপ</th>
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
- **ডুপ্লিকেট ও গ্র্যানুলারিটি:** `Chapman`-এর `43`টি discordant অনুলিপি জোড়া (`AFIB` vs `AFL`) এবং `AFDB`/`MIT-BIH` (সেগমেন্ট-লেভেল) বনাম বাকি ডেটাবেসের (`10 s` রেকর্ড-লেভেল) পার্থক্য বিবেচনায় রাখতে হবে।

### ৪.২ বাস্তবায়িত ধাপসমূহ (৪ক – ৪গ)

1. **৪ক — ব্যালান্সড Rhythm ডেটাসেট (`data/processed/master_rhythm.npz`):** `src/data/slim_master.py --rhythm` দ্বারা ৬টি রিদম শ্রেণির (`SR, AFIB, AFL, BRADY, TACHY, OTHER`) ২০-বিট ব্লকে `546,348` রো (`360 Hz`, `360`-স্যাম্পল বিট + `4` RR ফিচার) নির্মিত ও Colab বান্ডেলে অন্তর্ভুক্ত।
2. **৪খ — ১৩টি মডেলে `--task rhythm` ট্রেইনিং ও রেকর্ডিং-গড় প্রেডিকশন:** Neural (`train_common_nn.py --task rhythm`) ও Classical (`train_common_classical.py --task rhythm`) উভয়ই একই `1..10kd` স্থাপত্যে ৬-ক্লাস রিদম মডেল (`models/rhythm_models/`) ট্রেইন করে; ইনফারেন্সের সময় একটি রেকর্ডের সব বিটের সম্ভাবনার গড় নিয়ে চূড়ান্ত রিদম নির্ণীত হয় (`live_analyze.py` ও `optimize_models.py`)।
3. **৪গ — `--task beat7` দিয়ে `LBBB`, `RBBB`, `Fusion (F)` ও `Paced (Q)`:** আলাদা স্ট্রিপ মডেলের বদলে `src/models/common_data.py`-তে `MIT-BIH`-এর paced/LBBB রেকর্ড (`107, 207` ইত্যাদি) `fit/val/test`-এ রোগী-ভিত্তিকভাবে বিন্যস্ত করে ৭-ক্লাস `beat7` (`N, L, R, S, V, F, Q`) ট্রেইন করা হয় (এবং ভবিষ্যতে রেকর্ড-লেভেল `PTB-XL/Chapman/CPSC` `LBBB 1,012` / `RBBB 3,047` দিয়ে আরও সম্প্রসারণযোগ্য)।

---

## পরবর্তী ডিপ্লয়েমেন্ট ও ভ্যালিডেশন ক্ষেত্র

- **অন-ডিভাইস হার্ডওয়্যার মূল্যায়ন:** নির্বাচিত `model.h` (`ESP32-S3`-এ ফ্ল্যাশ) এবং রিয়েল-টাইম Inference Latency (`ms/beat`), SRAM/Flash Footprint ও Power Consumption (`mW`) পরিমাপ।
- **ক্লিনিক্যাল রেফারেন্স পরীক্ষা:** `Bionet CardioTouch 3000` থেকে সংগৃহীত রেকর্ডে (`machine/data-collection/`) মডেলের অফলাইন ও অন-ডিভাইস পারফরম্যান্স যাচাই।
- **ভবিষ্যৎ সম্প্রসারণ:** `WPW`, `1AVB` ও `ST-T` পরিবর্তন (`MAX30003 @ 0.05 Hz` মোড)।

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
      <td style="text-align: left;"><code>python -I src/models/train_common_nn.py --quantize --bench --models &lt;model&gt;</code> অথবা <code>python tools/optimize_models.py</code> নির্বাহ করা</td>
    </tr>
    <tr>
      <td style="text-align: left;">প্রশিক্ষণ বা Colab সেশন মাঝপথে বিচ্ছিন্ন হওয়া</td>
      <td style="text-align: left;"><code>live/</code> ডিরেক্টরি বা সম্পন্ন JSON সংরক্ষিত রেখে একই কমান্ড পুনরায় নির্বাহ করলে অবশিষ্ট মডেল থেকে পুনঃপ্রশিক্ষণ শুরু হয়</td>
    </tr>
  </tbody>
</table>
