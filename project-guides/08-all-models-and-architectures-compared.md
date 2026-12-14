# Single-Lead ECG মডেল আর্কিটেকচার ও নির্বাচনের নির্দেশিকা

*Single-Lead ECG (`Lead II / MLII / ECG1`, ১ চ্যানেল, `360 Hz`) সিগন্যালের জন্য `ESP32-S3` (On-Device Edge) এবং `Laptop / Google Colab` (Benchmark ও SOTA Upper-Bound) পরিবেশে ব্যবহৃত সমস্ত মডেল ও পরিপূরক অ্যালগরিদমের কারিগরি তালিকা, ইনপুট-আউটপুট স্পেসিফিকেশন, মেমোরি ফুটপ্রিন্ট এবং ট্রেইনিং মানদণ্ড।*

---

## সিস্টেমের স্তরভিত্তিক আর্কিটেকচার

একক কোনো ক্ষুদ্র মডেল দ্বারা সমস্ত কার্ডিয়াক অ্যানোমালি নির্ভুলভাবে শনাক্ত করা সম্ভব নয়; কারণ কিছু অস্বাভাবিকতা **একক বিটের মরফোলজিতে**, কিছু **ধারাবাহিক RR সময়ের ব্যবধানে**, এবং কিছু **ধারাবাহিক বহু-বিট রিদম ও প্যাটার্নে** প্রকাশ পায়। তদনুসারে প্রজেক্টের মডেল ও অ্যালগরিদমসমূহকে তিনটি কার্যকর স্তরে বিভক্ত করা হয়েছে:

1. **ESP32-S3 On-Device Beat মডেল (`৯টি` প্রার্থী):** প্রতিটি একক হার্টবিট শ্রেণিবিন্যাসের জন্য নির্মিত ক্ষুদ্র `INT8` ও `C-port` মডেল (`beat`: `N, S, V` এবং `beat7`: `N, L [LBBB], R [RBBB], S, V, F, Q`); তুলনামূলক মূল্যায়নের পর সেরা প্রার্থীটি চূড়ান্ত ফার্মওয়্যারে স্থাপিত হয়।
2. **ESP32-S3 On-Device পরিপূরক ও রিদম স্তর (`৪টি` মডিউল):** সিগন্যাল কোয়ালিটি যাচাই (`#9 Noisy`), হার্ট-রেট সীমা ও HRV (`#6 Bradycardia`, `#7 Tachycardia`, `#12 Sinus Arrhythmia`), **`6-ক্লাস` Rhythm মডেল** (`SR, AFIB, AFL, BRADY, TACHY, OTHER` — `master_rhythm.npz`), এবং **Multi-Beat Pattern Rules** (`VT`, `Bigeminy/Couplet`, `Sinus Pause/Arrest`, `SVT Run`)।
3. **Laptop / Colab Benchmark (`৫টি`) ও ঐচ্ছিক SOTA (`৫টি`):** উচ্চ-সক্ষমতার রেফারেন্স বেঞ্চমার্ক (`beat`, `beat7`, ও `rhythm` টাস্কে সমর্থিত), যার Accuracy ও Macro-F1-এর বিপরীতে `ESP32-S3` মডেলের দক্ষতা পরিমাপ করা হয়।

---

## ১. ESP32-S3 (On-Device) Beat ও Rhythm-সক্ষম মডেল — ৯টি প্রার্থী

এই মডেলসমূহ একক হার্টবিট (`beat` ৩-ক্লাস `N/S/V` ও `beat7` ৭-ক্লাস `N/L/R/S/V/F/Q`) এবং `--task rhythm` (`6`-ক্লাস রিদম) শ্রেণিবিন্যাসের জন্য নকশা করা হয়েছে (`[window, rr]` অথবা `35`-ফিচার ভেক্টর)।

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">কী</th>
      <th style="text-align: left;">মডেলের নাম</th>
      <th style="text-align: left;">নির্বাচনের উদ্দেশ্য</th>
      <th style="text-align: left;">ব্যবহারিক ক্ষেত্র</th>
      <th style="text-align: left;">স্থাপত্য, আকার ও Arena (যাচাইকৃত)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><code>6</code></td>
      <td style="text-align: left;"><strong>Two-Branch 1D-CNN + RR</strong></td>
      <td style="text-align: left;">একক বিটের মরফোলজি ও RR-সময়ের ব্যবধানকে সমান্তরাল দুটি শাখায় প্রক্রিয়াকরণ</td>
      <td style="text-align: left;">প্রধান প্রোডাকশন প্রার্থী: <code>PVC (V)</code> ও সময়-নির্ভর <code>PAC (S)</code>—উভয় শ্রেণিতে সুষম কর্মক্ষমতা</td>
      <td style="text-align: left;">ইনপুট: <code>(360, 1)</code> + <code>(4 RR)</code> · INT8 Flash: <strong><code>23.5 KB</code></strong> (float32 <code>49.9 KB</code>) · TFLM Arena: <strong><code>13.2 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>93.43%</code>, Macro-F1 <code>0.7389</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>10kd</code></td>
      <td style="text-align: left;"><strong>Distilled Student (CNN + RR)</strong></td>
      <td style="text-align: left;">ভারী <code>Transformer (10)</code> শিক্ষক মডেলের লজিট থেকে Knowledge Distillation দ্বারা ক্ষুদ্র মডেলে জ্ঞান স্থানান্তর</td>
      <td style="text-align: left;">সীমিত Flash/RAM-এর ভেতরই সিকোয়েন্স-শিক্ষক মডেলের উচ্চতর ডিসিশন বাউন্ডারি অর্জন</td>
      <td style="text-align: left;"><code>Model 6</code>-এর সমরূপ <code>Two-Branch</code> স্থাপত্য · <code>~23.5 KB</code> INT8 Flash, <code>ESP32</code>-তে সরাসরি ব্যবহারযোগ্য</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>7</code></td>
      <td style="text-align: left;"><strong>Depthwise-Separable 1D-CNN + RR</strong></td>
      <td style="text-align: left;">স্ট্যান্ডার্ড কনভোলিউশনের তুলনায় FLOPs ও প্যারামিটার সংখ্যা উল্লেখযোগ্যভাবে হ্রাস করা</td>
      <td style="text-align: left;">সর্বনিম্ন Flash ও কম পাওয়ার-চাহিদাসম্পন্ন মাইক্রোকন্ট্রোলার তুলনার জন্য উপযোগী</td>
      <td style="text-align: left;"><code>DepthwiseConv2D + 1x1 Pointwise</code> (~<code>5.7k</code> প্যারামিটার) · INT8 Flash: <strong><code>22.4 KB</code></strong> · TFLM Arena: <strong><code>17.1 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>90.79%</code>, Macro-F1 <code>0.7279</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>8</code></td>
      <td style="text-align: left;"><strong>Tiny ResNet-1D + RR</strong></td>
      <td style="text-align: left;">Residual Skip Connection ব্যবহার করে গভীরতর ফিচার শেখার সক্ষমতা যাচাই</td>
      <td style="text-align: left;">বহু-ডেটাবেস উৎস হতে প্রাপ্ত জটিল ও সূক্ষ্ম QRS পরিবর্তন পৃথকীকরণ</td>
      <td style="text-align: left;">৩টি Residual Block (~<code>31.9k</code> প্যারামিটার) · INT8 Flash: <strong><code>54.7 KB</code></strong> · TFLM Arena: <strong><code>19.3 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>92.78%</code>, Macro-F1 <code>0.7089</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>9</code></td>
      <td style="text-align: left;"><strong>1D-CNN + Unrolled GRU (5-Beat)</strong></td>
      <td style="text-align: left;">বর্তমান বিটের সাথে পূর্ববর্তী ৪টি বিটের ধারাবাহিক রিদম কনটেক্সট সমন্বয় করা</td>
      <td style="text-align: left;">ধারাবাহিক ছন্দ-পরিবর্তন নির্ভর <code>PAC / PVC</code> শনাক্তকরণের সুবিধা মূল্যায়ন</td>
      <td style="text-align: left;">৫টি বিট ইনপুট (<code>w0..w4, rr</code>) + unrolled GRU · INT8 Flash: <strong><code>66.2 KB</code></strong> · TFLM Arena: <strong><code>43.9 KB</code></strong> (<code>ESP32_READY</code>; plain MIT-BIH Acc <code>89.31%</code>, Macro-F1 <code>0.5840</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>5</code></td>
      <td style="text-align: left;"><strong>1D-CNN (Morphology-Only)</strong></td>
      <td style="text-align: left;">Ablation Study: RR-টাইমিং বাদ দিলে শ্রেণিবিন্যাসে কী প্রভাব পড়ে তা পরিমাপ</td>
      <td style="text-align: left;">প্রমাণ করে যে কেবল ওয়েভফর্ম দিয়ে <code>V</code> ধরা গেলেও RR ছাড়া <code>S (PAC)</code> F1 ব্যাপকভাবে হ্রাস পায়</td>
      <td style="text-align: left;">কেবল <code>(360, 1)</code> উইন্ডো · <code>~23.2 KB</code> INT8 (তুলনামূলক বেসলাইন)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>1</code></td>
      <td style="text-align: left;"><strong>Logistic Regression (<code>int8</code> C-port)</strong></td>
      <td style="text-align: left;">ডিপ লার্নিং ছাড়া ন্যূনতম রৈখিক মডেল কতটুকু কর্মক্ষমতা দেয় তা নির্ধারণ</td>
      <td style="text-align: left;">TFLite Micro রানটাইম ব্যতীত সর্বনিম্ন মেমোরি ফুটপ্রিন্টের রেফারেন্স বেসলাইন</td>
      <td style="text-align: left;">৩৫টি ফিচার → C-array: <strong><code>413 B</code> Flash</strong>, <strong><code>239 B</code> Arena</strong> (<code>ESP32_READY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>4l</code></td>
      <td style="text-align: left;"><strong>Linear SVM (<code>int8</code> C-port)</strong></td>
      <td style="text-align: left;">রৈখিক মার্জিন-ভিত্তিক ফিচার শ্রেণিবিন্যাসের তুলনামূলক মূল্যায়ন</td>
      <td style="text-align: left;"><code>1 KB</code>-এর নিচে Pure C-array লিনিয়ার বেসলাইন হিসেবে ব্যবহার</td>
      <td style="text-align: left;">৩৫টি ফিচার → C-array: <strong><code>413 B</code> Flash</strong>, <strong><code>239 B</code> Arena</strong> (<code>ESP32_READY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>2-MCU</code></td>
      <td style="text-align: left;"><strong>Random Forest (<code>int8</code> C-port)</strong></td>
      <td style="text-align: left;">Tree-ভিত্তিক এনসেম্বলকে সীমিত গভীরতায় (<code>100</code> গাছ / int8 গ্রিড) MCU-তে রূপান্তর যাচাই</td>
      <td style="text-align: left;">Classical Tree বনাম TinyML Neural নেটওয়ার্কের অন-ডিভাইস ট্রেড-অফ তুলনা</td>
      <td style="text-align: left;">৩৫টি ফিচার · C-port সাইজ <strong><code>3.05 MB</code></strong> (plain) / <strong><code>3.36 MB</code></strong> (aug), Arena <code>239 B</code> (<code>16 MB</code> Flash যুক্ত <code>ESP32-S3</code>-এ ফিট)</td>
    </tr>
  </tbody>
</table>

---

## ২. ESP32-S3 (On-Device) পরিপূরক মডিউল ও মডেল — ৪টি

নয়েজ, হার্ট-রেট সীমা, বহু-বিট প্যাটার্ন এবং `AFib / AFL / Brady / Tachy` রিদম কেবল একক `beat` শ্রেণিতে (`N/S/V`) ধরা না পড়ায় `beat7` (`N, L, R, S, V, F, Q` — `LBBB/RBBB` সহ)-এর পাশাপাশি নিচের চারটি মডিউল পরিচালিত হয়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">মডিউল / মডেল</th>
      <th style="text-align: left;">প্রযুক্তিগত উদ্দেশ্য</th>
      <th style="text-align: left;">সংশ্লিষ্ট ক্যাটাগরি</th>
      <th style="text-align: left;">বাস্তবায়ন পদ্ধতি ও ডিভাইস লোড</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>১. Signal Quality Gate (<code>SQI</code>)</strong></td>
      <td style="text-align: left;">মোশন আর্টিফ্যাক্ট বা ইলেকট্রোড বিচ্ছিন্নতার কারণে Beat মডেলের মিথ্যা অ্যালার্ম প্রতিরোধ</td>
      <td style="text-align: left;"><code>#9 Noisy / Artifact (~)</code></td>
      <td style="text-align: left;"><strong>Rule-based (<code>0 KB</code> ML):</strong> <code>LO+/LO-</code> পিন, ফ্ল্যাট-লাইন (<code>std ≈ 0</code>), ADC স্যাচুরেশন ও উচ্চ-ফ্রিকোয়েন্সি নয়েজ অনুপাত</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>২. Rate &amp; HRV Engine</strong></td>
      <td style="text-align: left;">হৃদস্পন্দনের গতি ও RR পরিবর্তনশীলতা নির্ভুল গাণিতিক সূত্রে পরিমাপ</td>
      <td style="text-align: left;"><code>#6 Bradycardia (&lt; 60 bpm)</code>, <code>#7 Tachycardia (&gt; 100 bpm)</code>, <code>#12 Sinus Arrhythmia</code></td>
      <td style="text-align: left;"><strong>Deterministic Math (<code>0 KB</code> ML):</strong> শেষ <code>8–16</code>টি R-peak-এর RR-গ্যাপ থেকে গড় BPM ও <code>SDNN / RMSSD</code> হিসাব</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>৩. 6-Class Rhythm মডেল (<code>--task rhythm</code>)</strong></td>
      <td style="text-align: left;">নিয়মিত/অনিয়মিত বহু-বিট ছন্দ ও <code>P/F</code> ওয়েভ বৈশিষ্ট্য থেকে রিদম শ্রেণিবিন্যাস</td>
      <td style="text-align: left;"><code>SR</code>, <code>#4 AFib</code>, <code>#5 AFL</code>, <code>#6 Brady</code>, <code>#7 Tachy</code>, <code>SVT / Other</code></td>
      <td style="text-align: left;"><code>master_rhythm.npz</code> (<code>546,348</code> রো, <code>360 Hz</code> ২০-বিট ব্লক)-এ <code>1..10kd</code> ট্রেইনকৃত ও রেকর্ডিংয়ের গড় প্রেডিকশন (<code>models/rhythm_models/</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>৪. Multi-Beat Pattern Rules</strong></td>
      <td style="text-align: left;">ধারাবাহিক বিট ও RR-সময় মিলিয়ে তাৎক্ষণিক বিপজ্জনক রিদম প্যাটার্ন শনাক্তকরণ</td>
      <td style="text-align: left;"><code>VT</code> (<code>3+ V</code>), <code>Bigeminy / Couplet</code> (<code>N-V-N-V</code> / <code>2+ V</code>), <code>Sinus Pause</code> (<code>RR &gt; 2.0s</code>), <code>SVT Trigger</code> (<code>3+ S</code>)</td>
      <td style="text-align: left;"><strong>Rule-based (<code>0 KB</code> ML):</strong> Beat আউটপুট সিকোয়েন্স ও RR ব্যবধানের ওপর ডায়াগনস্টিক রুল (<code>src/evaluation/live_analyze.py</code> ও ডিভাইস লজিক)</td>
    </tr>
  </tbody>
</table>

---

## ৩. কেবল Laptop / Colab Benchmark মডেল — ৫টি

নিচের মডেলগুলো অতিরিক্ত মেমোরি, প্রচুর Support Vector, অথবা TFLite Micro অপারেটর সীমাবদ্ধতার কারণে `ESP32-S3`-এ ব্যবহৃত হয় না; এগুলো পিসিতে ভারী বেঞ্চমার্ক মানদণ্ড হিসেবে ব্যবহৃত হয়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">কী</th>
      <th style="text-align: left;">মডেলের নাম</th>
      <th style="text-align: left;">গবেষণাগত উদ্দেশ্য</th>
      <th style="text-align: left;">বেঞ্চমার্কে ভূমিকা</th>
      <th style="text-align: left;">ESP32-এ অযোগ্যতার কারণ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><code>3x</code></td>
      <td style="text-align: left;"><strong>XGBoost (<code>300</code> trees)</strong></td>
      <td style="text-align: left;">ইমব্যালেন্সড টেবুলার ডেটায় Gradient Boosted Tree-র সর্বোচ্চ সক্ষমতা পরিমাপ</td>
      <td style="text-align: left;">৩৫টি ফিচারের ওপর প্রধান Classical ML বেঞ্চমার্ক ও ফিচার গুরুত্ব বিশ্লেষণ</td>
      <td style="text-align: left;">ফাইল সাইজ <code>3.40 MB</code> (int8 সিমুলেটেড <code>549.3 KB</code>) ও TFLM সাপোর্ট নেই (<code>PC_ONLY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>3l</code></td>
      <td style="text-align: left;"><strong>LightGBM (<code>300</code> trees)</strong></td>
      <td style="text-align: left;">বৃহৎ <code>500k+</code> বিট ডেটায় হিস্টোগ্রাম-ভিত্তিক বুস্টিং দক্ষতা যাচাই</td>
      <td style="text-align: left;"><code>XGBoost</code>-এর সমান্তরাল শীর্ষ Classical Tree বেঞ্চমার্ক</td>
      <td style="text-align: left;">ফাইল সাইজ <code>3.05 MB</code> (int8 সিমুলেটেড <code>240.2 KB</code>); MCU SRAM/আর্কিটেকচারের বাইরে (<code>PC_ONLY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>2</code></td>
      <td style="text-align: left;"><strong>Random Forest (Full <code>300</code> trees)</strong></td>
      <td style="text-align: left;">গভীরতা সীমিত না করে পূর্ণাঙ্গ ৩০০-গাছের এনসেম্বল ভোটের ক্ষমতা যাচাই</td>
      <td style="text-align: left;">প্রচলিত Classical Ensemble রেফারেন্স মানদণ্ড</td>
      <td style="text-align: left;">পূর্ণ <code>joblib</code> মডেল অনেক বড় (ESP32-তে কেবল সীমিত গাছের C-port ব্যবহৃত হয়)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>4r</code></td>
      <td style="text-align: left;"><strong>RBF SVM (<code>SVC</code>)</strong></td>
      <td style="text-align: left;">নন-লিনিয়ার কার্নেল বাউন্ডারির মাধ্যমে <code>beat</code> (<code>N/S/V</code>), <code>beat7</code> ও <code>rhythm</code> শ্রেণি পৃথকীকরণ যাচাই</td>
      <td style="text-align: left;">কার্নেল-ভিত্তিক ক্লাসিক্যাল বনাম নিউরাল মডেলের বাউন্ডারি তুলনা (<code>20,000</code> stratified বিট)</td>
      <td style="text-align: left;">বিপুল Support Vector (<code>O(n²)</code> হিসাব ও <code>205.6–224.6 KB</code> C-port); রিয়েল-টাইম MCU-তে অনুপযোগী (<code>PC_ONLY</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>10</code></td>
      <td style="text-align: left;"><strong>Tiny Transformer (5-Beat Teacher)</strong></td>
      <td style="text-align: left;">Self-Attention দ্বারা ৫টি বিটের মধ্যকার দূরবর্তী সম্পর্ক শেখা</td>
      <td style="text-align: left;">উচ্চ-সক্ষমতা Sequence Benchmark এবং <code>10kd</code> Student মডেলের Teacher</td>
      <td style="text-align: left;"><code>BATCH_MATMUL</code> Attention MCU-তে ধীর ও মেমোরি-ব্যয়বহুল; এর পরিবর্তে distilled <code>10kd</code> ডিভাইসে যায়</td>
    </tr>
  </tbody>
</table>

---

## ৪. ইনপুট-আউটপুট চুক্তি, ফিচার সেট ও কোডবেস ম্যাপিং

### ৪.১ Neural বনাম Classical মডেলের ইনপুট স্পেসিফিকেশন

- **Neural নেটওয়ার্ক (`src/models/candidates.py`, `src/models/train_common_nn.py`):**
  - TFLite-এর INT8 কোয়ান্টাইজার `Conv1D` দিয়ে শুরু হওয়া গ্রাফ ক্যালিব্রেট করতে না পারায় প্রতিটি কনভোলিউশন **`Conv2D` with `(1, k)` kernel** ও `(batch, 1, time, 1)` শেপে নির্মিত এবং সিকোয়েন্স স্তরসমূহ (`9`, `10`) কাস্টম unrolled লেয়ারে লেখা।
  - **On-Device ইনপুট/আউটপুট (`6, 7, 8, 10kd`):** `input(0) = window_int8 [1, 360, 1]` (Z-scored বিট), `input(1) = rr_int8 [1, 4]` (`pre-RR`, `post-RR`, `local mean RR`, `ratio`), এবং টাস্কভেদে `output(0)`:
    - `--task beat`: `[1, 3]` (`N, S, V`)
    - `--task beat7`: `[1, 7]` (`N, L, R, S, V, F, Q`)
    - `--task rhythm`: `[1, 6]` (`SR, AFIB, AFL, BRADY, TACHY, OTHER`)
  - **Sequence ইনপুট (`9, 10`):** `[w0..w4, rr]` — যেখানে `w4` হলো শ্রেণিবিন্যাসযোগ্য বর্তমান বিট এবং `w0..w3` পূর্ববর্তী ৪টি বিট (৩টি টাস্কেই প্রযোজ্য)।
- **Classical মডেল (`src/features/classical.py`, `src/models/train_common_classical.py`):**
  - **৩৫টি হ্যান্ড-ক্রাফটেড ফিচার:** ৫টি RR/HRV ফিচার (`pre-RR`, `post-RR`, `local mean RR`, `ratio`, `post - pre`) + মরফোলজি ও স্ট্যাটিস্টিক্যাল ফিচার (QRS/T বিস্তার, অবস্থান, প্রস্থ, স্লোপ, এরিয়া ও ডাউনস্যাম্পল); `--task beat`, `--task beat7`, এবং `--task rhythm`—তিন টাস্কেই সমর্থিত। *(দ্রষ্টব্য: `post-RR` ব্যবহারের ফলে স্ট্রিমিংয়ে ১-বিট ল্যাটেন্সি সৃষ্টি হয়।)*

### ৪.২ সব মডেলের অভিন্ন ট্রেইনিং ও মূল্যায়ন মানদণ্ড

- **সিগন্যাল-পাথ:** Single-Lead (`Lead II / MLII / ECG1`), `360 Hz`, `0.5–40 Hz` ব্যান্ড-পাস, Z-score নরমালাইজেশন।
- **রোগী-ভিত্তিক বিভাজন ও ডুপ্লিকেট নিয়ন্ত্রণ:** `patient_id` অনুযায়ী `fit / val / test` বিভাজন এবং `339`টি ডুপ্লিকেট রেকর্ডিং গ্রুপ (`683`টি রেকর্ড) একই ভাগে সীমাবদ্ধ।
- **ইমব্যালেন্স, আর্লি-স্টপিং ও অগমেন্টেশন (`SEED = 42`):**
  - `beat`: ফিক্সড ফর্মুলা ওয়েট (`N 0.046`, `S 0.585`, `V 0.24`)
  - `beat7`: স্মুদড ইনভার্স-ফ্রিকোয়েন্সি ওয়েট (`^0.65`, সীমা `0.25..15.0`) + `val_macro_f1` আর্লি-স্টপিং (বিরল `F/Q` শ্রেণিতে স্থিতিশীল গ্রেডিয়েন্টের জন্য)
  - `rhythm`: ব্যালান্সড ইনভার্স-ফ্রিকোয়েন্সি ওয়েট (সীমা `0.25..5.0`) + `val_macro_f1` আর্লি-স্টপিং
  - অগমেন্টেশন: বাস্তব-পরিবেশের জন্য `--augment all` (`NSTDB noise + 128 Hz rate + polarity flip`)।
- **মূল্যায়ন সেট ও মেট্রিক্স:** ৪টি টেস্ট সেট (`Test A: MIT-BIH`, `Test B: +PTB-XL/Chapman`, `Test C: SVDB/INCART`, `Test D: CPSC/Challenge`) এবং অভিন্ন সূচক: `Macro-F1`, `Per-Class P/R/F1`, `Size`, `RAM Arena`, এবং `Latency (ms)`।

---

## ৫. ডেটাসেট নির্ভরতা ও বাস্তবায়ন পর্যায়

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডেটাসেট / আর্টিফ্যাক্ট</th>
      <th style="text-align: left;">সংশ্লিষ্ট মডেল ও মডিউল</th>
      <th style="text-align: left;">প্রস্তুতি অবস্থা</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>data/processed/master_common.npz</code> (<code>2,868,545</code> বিট)</td>
      <td style="text-align: left;">• <strong>১৩টি Beat মডেল</strong> (<code>1..10kd</code>, <code>beat</code> ও <code>beat7</code>)<br>• <strong>Rate &amp; HRV Engine</strong> (<code>r</code>, <code>rhythm_grp</code>)<br>• <strong>Multi-Beat Pattern Rules</strong> (<code>VT / Bigeminy / Pause / SVT</code>)</td>
      <td style="text-align: left;">প্রস্তুত ও যাচাইকৃত (Colab বান্ডেলের <code>master_train.npz</code>-এ <code>770,441</code> রো: <code>N, S, V, F, Q</code> + <code>beat_sym</code> <code>L/R</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>nstdb_noise.npz</code> ও <code>nstdb_stress.npz</code></td>
      <td style="text-align: left;">• Beat ও Rhythm মডেলে <code>--augment all</code> নয়েজ অগমেন্টেশন<br>• <code>noise_robustness.py</code> SNR স্ট্রেস পরীক্ষা</td>
      <td style="text-align: left;">প্রস্তুত ও যাচাইকৃত (<code>data/processed/</code> ও Colab বান্ডেল)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/raw/challenge2017/</code> + <code>nstdb_noise.npz</code></td>
      <td style="text-align: left;">• <strong>Signal Quality Gate (<code>SQI</code>)</strong> অফলাইন যাচাই (<code>~</code> ২৭৯টি নয়েজি বনাম <code>N</code> রেকর্ড)</td>
      <td style="text-align: left;">কাঁচা ডেটা প্রস্তুত (অফলাইন গেট যাচাইযোগ্য)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>data/processed/master_rhythm.npz</code> (<code>546,348</code> রো, <code>360 Hz</code> ২০-বিট ব্লক)</td>
      <td style="text-align: left;">• <strong>৬-ক্লাস Rhythm মডেল</strong> (<code>1..10kd</code>, <code>--task rhythm</code>: <code>SR, AFIB, AFL, BRADY, TACHY, OTHER</code>)<br>• ওয়েব ও ডিভাইসে রেকর্ডিং-গড় রিদম প্রেডিকশন</td>
      <td style="text-align: left;">প্রস্তুত ও যাচাইকৃত (<code>src/data/slim_master.py --rhythm</code> ও Colab বান্ডেল)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>0.05–40 Hz</code> প্রি-প্রসেসড স্ট্রিপ</td>
      <td style="text-align: left;">• <code>#15 STTC</code> (কেবল <code>MAX30003</code> <code>0.05 Hz</code> HPF মোডের জন্য; <code>AD8232</code>-এ অনুপযোগী)</td>
      <td style="text-align: left;">ভবিষ্যৎ সম্প্রসারণ (বর্তমান পাইপলাইনের বাইরে)</td>
    </tr>
  </tbody>
</table>

### ট্রেইনিং ও ডিপ্লয়েমেন্ট পাইপলাইন ক্রম

1. **ধাপ ১ (`beat` / `beat7` / `rhythm` ১৩-মডেল ট্রেইনিং):** Google Colab T4 GPU-তে (`notebooks/Train_Common_Colab.ipynb`, ১৩টি মডেলের সবই `1..10kd` এবং প্রতিটি মডেল শেষে Drive `live/` সিঙ্কসহ `beat7 + rhythm` একসাথে বা আলাদা টাস্কে) অথবা ল্যাপটপে (`tools/train_common_all.sh`) `plain` ও `--augment all` মোডে ট্রেইন করে `tools/colab_takeback.sh`, `noise_robustness.py`, `test_c_by_database.py` ও `common_report.py` দ্বারা মূল্যায়ন।
2. **ধাপ ২ (অপ্টিমাইজেশন ও টাস্ক প্যাকেজিং):** `tools/optimize_models.py` ও `deploy/tflite/export_model_header.py` দ্বারা Beat ও Rhythm (`models/rhythm_models/`) মডেলের `INT8` `.tflite`, C-port ও `model.h` হেডার তৈরি এবং `tflm_arena.py`-তে RAM Arena যাচাই (`models/optimized_models/reports/optimization_summary.json`)।
3. **ধাপ ৩ (ওয়েব ৩-লেয়ার লাইভ অ্যানালাইসিস ও তুলনা):** `src/evaluation/live_analyze.py` ও `website/js/app.js`-এ Beat (`beat`/`beat7`) + Rhythm (`6`-ক্লাস) + Pattern Rules (`VT`, `Bigeminy/Couplet`, `Sinus Pause`, `SVT Trigger`) চালিয়ে সব মডেলের সরাসরি তুলনা এবং `website/models.html`-এ (Trained / Optimized / Comparison ৩-ট্যাব) রিপোর্ট পর্যালোচনা।
4. **ধাপ ৪ (`ESP32-S3` ফার্মওয়্যার ও SQI/Rate Gate):** চূড়ান্ত `model.h`, `50 Hz` নচ ফিল্টার, `LO+/LO-` `SQI Gate`, `Rate & HRV Engine` ও Pattern Rules `CardioEdgeAI.ino`-তে যুক্ত করে হার্ডওয়্যার ভ্যালিডেশন।

---

## ৬. অতিরিক্ত ঐচ্ছিক SOTA মডেল — ৫টি (Upper-Bound বেঞ্চমার্ক)

মূল মডেল সেটের পাশাপাশি Single-Lead-এর সর্বোচ্চ তাত্ত্বিক পারফরম্যান্স সীমা (Theoretical Ceiling) নির্ণয়ের জন্য নিচের ৫টি ভারী SOTA স্থাপত্য কেবল পিসি/GPU বেঞ্চমার্কে বিবেচনাযোগ্য:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">কী</th>
      <th style="text-align: left;">SOTA মডেলের নাম</th>
      <th style="text-align: left;">স্থাপত্যগত কারণ</th>
      <th style="text-align: left;">প্রধান ব্যবহার ক্ষেত্র</th>
      <th style="text-align: left;">MCU সীমাবদ্ধতা</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><code>S1</code></td>
      <td style="text-align: left;"><strong>Deep ResNet-1D (<code>18/34</code> Layer + SE)</strong></td>
      <td style="text-align: left;">গভীর Residual ব্লক ও Squeeze-and-Excitation মনোযোগ দ্বারা সূক্ষ্ম ওয়েভ বিকৃতি শনাক্তকরণ</td>
      <td style="text-align: left;">Beat এবং <code>10-s</code> Rhythm—উভয় ক্ষেত্রে শক্তিশালী Deep Learning আপার-বাউন্ড</td>
      <td style="text-align: left;"><code>0.5M–3M+</code> প্যারামিটার (<code>2–12 MB</code>) ও বৃহৎ অ্যাক্টিভেশন RAM</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S2</code></td>
      <td style="text-align: left;"><strong>InceptionTime-1D</strong></td>
      <td style="text-align: left;">একই ব্লকে একাধিক কার্নেল স্কেলে (<code>k = 5, 11, 21, 41</code>) সমান্তরাল মাল্টি-স্কেল বৈশিষ্ট্য আহরণ</td>
      <td style="text-align: left;">ক্ষুদ্র P-wave (<code>PAC</code>), প্রশস্ত QRS (<code>PVC/BBB</code>) ও F-wave (<code>AFL</code>)—সবদিকে উচ্চ Macro-F1</td>
      <td style="text-align: left;">সমান্তরাল কনভোলিউশন ব্রাঞ্চের কারণে উচ্চ FLOPs ও RAM চাহিদা</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S3</code></td>
      <td style="text-align: left;"><strong>CNN + BiGRU / BiLSTM + Attention</strong></td>
      <td style="text-align: left;">অতীত ও ভবিষ্যৎ উভয় দিকের (Bidirectional) সংকেত একত্রে বিশ্লেষণ</td>
      <td style="text-align: left;">জটিল <code>PAC (S)</code> বিট ও অফলাইন রিদম পরীক্ষায় সর্বোচ্চ Recall নির্ধারণ</td>
      <td style="text-align: left;">Bidirectional হওয়ায় কজাল রিয়েল-টাইম স্ট্রিমে অনুপযোগী</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S4</code></td>
      <td style="text-align: left;"><strong>Full-Width 1D-Transformer / PatchTST</strong></td>
      <td style="text-align: left;"><code>4–8</code> স্তরের Transformer দ্বারা সম্পূর্ণ ১০-সেকেন্ড স্ট্রিপের গ্লোবাল প্যাটার্ন বিশ্লেষণ</td>
      <td style="text-align: left;">দীর্ঘ <code>5–10 s</code> স্ট্রিপে (<code>AFib / AFL / SVT / BBB</code>) সর্বোচ্চ অ্যাকুরেসি</td>
      <td style="text-align: left;"><code>O(L²)</code> Attention মেমোরি ও কয়েক মিলিয়ন প্যারামিটার</td>
    </tr>
    <tr>
      <td style="text-align: center;"><code>S5</code></td>
      <td style="text-align: left;"><strong>Multi-Model Ensemble (Soft-Voting)</strong></td>
      <td style="text-align: left;"><code>XGBoost + Deep ResNet-1D + InceptionTime</code> প্রেডিকশন একত্র করে ভ্যারিয়েন্স কমানো</td>
      <td style="text-align: left;">Edge মডেলের সাথে তুলনার জন্য সর্বোচ্চ তাত্ত্বিক সিলিং নির্ণয়</td>
      <td style="text-align: left;">একাধিক ভারী মডেল একসাথে MCU-তে পরিচালনা অসম্ভব</td>
    </tr>
  </tbody>
</table>
