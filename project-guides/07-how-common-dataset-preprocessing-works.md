# কমন ডেটা ফরম্যাট — কারিগরি স্পেসিফিকেশন ও পাইপলাইন নির্দেশিকা

*ভিন্ন স্যাম্পলিং রেট, লিড ও অ্যানোটেশনের ৯টি কাঁচা ECG ডেটাবেসকে একটি অভিন্ন Single-Lead (`360 Hz`, `0.5–40 Hz`, `360`-স্যাম্পল বিট উইন্ডো) ফরম্যাটে এনে একসাথে মডেল ট্রেইন ও ESP32-তে চালানোর জন্য এই প্রক্রিয়া নির্মিত হয়েছে। এখানে কাঁচা ডেটা থেকে `master_common.npz` ও `NSTDB` ফাইল গঠন, ডেটা যাচাই, অগমেন্টেশন এবং ট্রেইনিং সম্পাদনের ধারাবাহিক ধাপসমূহ দেওয়া রয়েছে।*

*নোট: প্রজেক্টের সব স্ক্রিপ্ট রিপোজিটরি রুট (`CardioEdgeAI/`) থেকে `.venv` সক্রিয় করে চালাতে হয়; কাঁচা ডেটা পাঠকারী স্ক্রিপ্টগুলোতে `python -I` ফ্ল্যাগ ব্যবহৃত হয়।*

---

## কমন ডেটা ফরম্যাটের উদ্দেশ্য ও কার্যপ্রণালি

### প্রেক্ষাপট ও উদ্দেশ্য
নয়টি কাঁচা ECG ডেটাবেস বিভিন্ন উৎস ও যন্ত্র থেকে সংগৃহীত হওয়ায় এদের গঠনে মৌলিক ভিন্নতা বিদ্যমান—যেমন ভিন্ন স্যাম্পলিং রেট (`128 Hz`, `250 Hz`, `257 Hz`, `300 Hz`, `360 Hz`, `500 Hz`), ভিন্ন লিড সংখ্যা (`1`-লিড, `2`-লিড ও `12`-লিড), ভিন্ন ভোল্টেজ রেজোলিউশন এবং ভিন্ন স্তরের অ্যানোটেশন (প্রতি-বিট `.atr`, রিদম সেগমেন্ট ও রেকর্ড-লেভেল `SCP`/`SNOMED-CT` কোড)। এই অসম ডেটা দিয়ে সরাসরি একক মডেল ট্রেইন করা বা মাইক্রোকন্ট্রোলারে চালানো সম্ভব নয়। সব ডেটাবেসকে একটি অভিন্ন গাণিতিক ও কাঠামোগত মানদণ্ডে নিয়ে আসার জন্যই কমন ফরম্যাট নির্মিত হয়েছে।

### একীভূত ফরম্যাটের মূল সুবিধাসমূহ
1. **একীভূত মডেল ট্রেইনিং ও মূল্যায়ন:** সব ডেটাবেসের সিগন্যাল একক **`360 Hz`**, **`0.5–40 Hz` ব্যান্ড-পাস**, Z-score এবং **`360`-স্যাম্পল বিট উইন্ডোতে** রূপান্তরিত হওয়ায় একই পাইপলাইনে একাধিক ডেটাবেস মিলিয়ে ট্রেইনিং ও ক্রস-ডেটাসেট বেঞ্চমার্কিং সম্ভব হয়।
2. **হার্ডওয়্যার ও ফার্মওয়্যার সামঞ্জস্য (`ESP32-S3 + Single-Lead`):** অফলাইন কনভার্শন ও অন-ডিভাইস ফার্মওয়্যার (`CardioEdgeAI.ino`) উভয়ই অভিন্ন `360 Hz` ও `0.5–40 Hz` সিগন্যাল-পাথ অনুসরণ করায় ট্রেইনকৃত `INT8` মডেল সরাসরি হার্ডওয়্যারে সঠিকভাবে কার্যকর থাকে।
3. **লেবেল নির্ভুলতা ও Data Leakage প্রতিরোধ:** প্রতি-বিট (`y`, `beat_sym`), রিদম (`rhythm_grp`) ও রেকর্ড-লেভেল (`dx`) তথ্য পৃথক কলামে সংরক্ষিত থাকে এবং রোগী-ভিত্তিক ও ডুপ্লিকেট-সমন্বিত `fit / val / test` বিভাজন নিশ্চিত হয়।
4. **মেমোরি-দক্ষ অ্যাক্সেস:** মেমোরি-ম্যাপড বাফার (`mmap_x=True`) সমর্থনের ফলে সম্পূর্ণ `~2.7 GB` ডেটা RAM-এ লোড না করেই `2,868,545`টি বিট দ্রুত ফিল্টার ও পাঠ করা যায়।

### প্রসেসিং ও যাচাইয়ের সংক্ষিপ্ত কর্মপদ্ধতি
1. **আর্কাইভ এক্সট্র্যাকশন:** `python src/data/extract_archives.py` দ্বারা প্রতিটি আর্কাইভ থেকে `data/raw/<name>/`-এ কাঁচা ফাইল বিন্যাস।
2. **একীভূত কনভার্শন:** প্রতিটি ডেটাবেসের `python -I src/data/convert_<name>.py` স্ক্রিপ্টের মাধ্যমে লিড নির্বাচন (`Lead II` / একক লিড) → `360 Hz` রিস্যাম্পলিং → `0.5–40 Hz` ফিল্টারিং → R-peak শনাক্তকরণ → Z-score নরমালাইজেশন → `360`-স্যাম্পল (`144 + 216`) উইন্ডো কর্তন ও লেবেলিং (`data/.cache/common/<name>/`)।
3. **মাস্টার, স্লিম-টাস্ক ও NSTDB সংযোজন:** `python src/data/build_master.py` ও `python -I src/data/duplicates.py` দ্বারা সমস্ত অংশ একত্র করে রোগী-ভিত্তিক `fit / val / test` বিভাজনসহ `data/processed/master_common.npz` (`8`টি ডেটাবেস), `python -I src/data/slim_master.py` দ্বারা `master_train.npz` (`beat` / `beat7`) ও `--rhythm` দ্বারা `data/processed/master_rhythm.npz` (`6`-ক্লাস রিদম), এবং `python -I src/data/convert_nstdb.py` দ্বারা `nstdb_noise.npz` ও `nstdb_stress.npz` নির্মাণ।
4. **ভ্যালিডেশন ও স্বাধীন অডিট:** `validate_master.py`, `audit_master.py` এবং `audit_all_records.py` দ্বারা প্রতিটি উইন্ডো, লেবেল ও বিভাজনের পূর্ণ নির্ভুলতা যাচাই (যার পরই মডেল ট্রেইনিং ও অপ্টিমাইজেশন ধাপ পরিচালিত হয়)।

---

## ০. সম্পূর্ণ পাইপলাইন সারসংক্ষেপ

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">ধাপ</th>
      <th style="text-align: left;">পর্যায়</th>
      <th style="text-align: left;">নির্বাহ কমান্ড</th>
      <th style="text-align: left;">প্রক্রিয়ার বিবরণ</th>
      <th style="text-align: left;">কেন প্রয়োজন (উদ্দেশ্য)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">১</td>
      <td style="text-align: left;">কাঁচা ডেটা বিন্যাস ও এক্সট্র্যাকশন</td>
      <td style="text-align: left;"><code>python src/data/extract_archives.py</code></td>
      <td style="text-align: left;">আর্কাইভ থেকে ফাইলসমূহ <code>data/raw/&lt;name&gt;/</code>-এ এক্সট্র্যাক্ট ও বিন্যাস করা</td>
      <td style="text-align: left;">পরবর্তী কনভার্শনের জন্য সব ডেটাবেসকে সঠিক ও পরিচ্ছন্ন ডিরেক্টরি কাঠামোয় পাওয়া</td>
    </tr>
    <tr>
      <td style="text-align: center;">২</td>
      <td style="text-align: left;">ডেটাবেস-ভিত্তিক কনভার্শন</td>
      <td style="text-align: left;"><code>python -I src/data/convert_&lt;name&gt;.py</code></td>
      <td style="text-align: left;">লিড নির্বাচন, <code>360 Hz</code> রিস্যাম্পলিং, <code>0.5–40 Hz</code> ফিল্টার, R-peak নির্ণয়, Z-score ও <code>360</code>-স্যাম্পল উইন্ডো কাটা</td>
      <td style="text-align: left;">ভিন্ন ভিন্ন ফরম্যাট, হার্টজ ও লিডের কাঁচা ডেটাকে অভিন্ন কাঠামোয় (<code>data/.cache/common/&lt;name&gt;/</code>) রূপান্তর করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৩</td>
      <td style="text-align: left;">মাস্টার ডেটাসেট সংযোজন</td>
      <td style="text-align: left;"><code>python src/data/build_master.py</code></td>
      <td style="text-align: left;">সব ডেটাবেসের অংশ একত্র করে রোগী-ভিত্তিক <code>fit / val / test</code> বিভাজনসহ <code>master_common.npz</code> নির্মাণ</td>
      <td style="text-align: left;">একক মেমোরি-ম্যাপড ফাইলে সব মডেল ট্রেইনিং পরিচালনা করা এবং Data Leakage প্রতিরোধ করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৩-ক</td>
      <td style="text-align: left;">ডুপ্লিকেট ও স্প্লিট সমন্বয়</td>
      <td style="text-align: left;"><code>python -I src/data/duplicates.py</code></td>
      <td style="text-align: left;">বাইট-চেকসাম দিয়ে একই রেকর্ডিংয়ের অনুলিপি চিহ্নিত করে একই <code>patient_id</code> ও বিভাজনে রাখা</td>
      <td style="text-align: left;">একই সিগন্যালের অনুলিপি ট্রেন ও টেস্ট সেটে বিভক্ত হয়ে মডেল মূল্যায়ন বিকৃত হওয়া রোধ করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৪</td>
      <td style="text-align: left;">অভ্যন্তরীণ স্কিমা ও সামঞ্জস্য যাচাই</td>
      <td style="text-align: left;"><code>python src/data/validate_master.py</code></td>
      <td style="text-align: left;">মাস্টার ফাইলের কলাম, সসীম মান (<code>finite</code>), <code>y</code>/<code>label_src</code>/<code>rhythm</code> মিল ও RR পরিসর পরীক্ষা</td>
      <td style="text-align: left;">ট্রেইনিং শুরুর পূর্বে ডেটাসেটের অভ্যন্তরীণ কোনো গঠনগত বা লেবেল অসঙ্গতি শনাক্ত করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৫</td>
      <td style="text-align: left;">কাঁচা রেকর্ডের সাথে স্বাধীন অডিট</td>
      <td style="text-align: left;"><code>python -I src/data/audit_master.py</code></td>
      <td style="text-align: left;">কনভার্টার কোড ছাড়া পৃথক কোডে কাঁচা ফাইল পুনঃপাঠ করে উইন্ডো, লেবেল, লিড ও চেকসাম মিলিয়ে দেখা</td>
      <td style="text-align: left;">কনভার্শন কোডের সম্ভাব্য বাগ বা ডেটা করাপশন এড়িয়ে কাঁচা ডেটার সাথে হুবহু মিল নিশ্চিত করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৫-ক</td>
      <td style="text-align: left;">পূর্ণ উইন্ডো পুনর্গঠন অডিট</td>
      <td style="text-align: left;"><code>python -I src/data/audit_all_records.py</code></td>
      <td style="text-align: left;">সব রেকর্ডের প্রতিটি উইন্ডো কাঁচা ফাইল থেকে পুনর্গঠন করে রেট, লিড, ফ্ল্যাট লাইন ও R-peak কেন্দ্রিকতা যাচাই</td>
      <td style="text-align: left;">কোনো রেকর্ডের হেডার, সিগন্যাল বা R-peak অবস্থানে প্রান্তিক ত্রুটি নেই তা পূর্ণাঙ্গভাবে নিশ্চিত করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৬</td>
      <td style="text-align: left;">ক্রস-ডেটাসেট স্যানিটি যাচাই</td>
      <td style="text-align: left;"><code>python -I src/evaluation/cross_dataset_sanity.py</code></td>
      <td style="text-align: left;">বেসলাইন (<code>MIT-BIH v1</code>) মডেল দ্বারা নতুন ডেটাবেসগুলোর <code>N</code>-বিটের আচরণ পরীক্ষা</td>
      <td style="text-align: left;">বিভিন্ন হাসপাতাল ও ডিভাইসের ডেটায় লিড, পোলারিটি ও স্কেল সামঞ্জস্যপূর্ণ আছে কি না তা যাচাই করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৭</td>
      <td style="text-align: left;">কোডবেস ইউনিট টেস্ট</td>
      <td style="text-align: left;"><code>python tests/test_common_format.py</code></td>
      <td style="text-align: left;">কাঁচা ডেটা ছাড়াই উইন্ডো, লেবেল, পিক, ক্লাস ওয়েট ও বিভাজন লজিক পরীক্ষা</td>
      <td style="text-align: left;">পাইপলাইনের কোড বা কনফিগারেশন পরিবর্তনের সময় মূল গাণিতিক নিয়ম অটুট রাখা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৮</td>
      <td style="text-align: left;">NSTDB নয়েজ ও স্ট্রেস প্রস্তুতি</td>
      <td style="text-align: left;"><code>python -I src/data/convert_nstdb.py</code></td>
      <td style="text-align: left;"><code>nstdb</code> থেকে <code>nstdb_noise.npz</code> (নয়েজ ব্যাংক) ও <code>nstdb_stress.npz</code> (SNR স্ট্রেস বিট) নির্মাণ</td>
      <td style="text-align: left;">মূল মাস্টার ডেটা অপরিবর্তিত রেখে ট্রেইনিংয়ে নয়েজ অগমেন্টেশন ও রোবাস্টনেস পরীক্ষার ভিত্তি তৈরি করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৯</td>
      <td style="text-align: left;">মডেল ট্রেইনিং ও মূল্যায়ন</td>
      <td style="text-align: left;">সেকশন ৬.৩</td>
      <td style="text-align: left;"><code>master_common.npz</code> দিয়ে Classical ও TinyML মডেল ট্রেইনিং ও অপ্টিমাইজেশন</td>
      <td style="text-align: left;">একীভূত ডেটায় উচ্চ অ্যাকুরেসি ও ESP32-S3-উপযোগী <code>INT8</code> মডেল প্রস্তুত করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">১০</td>
      <td style="text-align: left;">মাল্টি-স্টেজ ডিটেকশন পাইপলাইন</td>
      <td style="text-align: left;">সেকশন ৬.৪</td>
      <td style="text-align: left;"><code>SQI Gate</code>, <code>Rate Engine</code>, <code>Beat Classifier</code> ও <code>Rhythm Strip</code> স্তরে অ্যারিদমিয়া শনাক্তকরণ</td>
      <td style="text-align: left;">Single-Lead ডিভাইসে প্রতিটি ক্লিনিক্যাল অবস্থার জন্য উপযুক্ত পদ্ধতিতে নির্ভরযোগ্য আউটপুট পাওয়া</td>
    </tr>
  </tbody>
</table>

*গুরুত্বপূর্ণ নীতিমালা: ধাপ ৪ ও ধাপ ৫ সফলভাবে উত্তীর্ণ না হওয়া পর্যন্ত ট্রেইনিং প্রক্রিয়া চালানো যাবে না; নতুন ডেটাবেস সংযোজনের পূর্বে সেকশন ৭-এর প্রাক-পরীক্ষাসমূহ অনুসরণীয়।*

---

## ১. কমন ফরম্যাটের মানদণ্ড ও স্কিমা

### ১.১ বিট উইন্ডো কাঠামো (`360`-স্যাম্পল)

![একক হার্টবিট উইন্ডোর নমুনা](https://raw.githubusercontent.com/md-rejoyan-islam/CardioEdgeAI/main/project-guides/common_format_window.png)

*চিত্র ([`common_format_window.png`](common_format_window.png)): মাস্টার ডেটাসেটের তিনটি নমুনা উইন্ডো। নীল অংশ: R-peak-এর পূর্ববর্তী ১৪৪ স্যাম্পল (`0.4 s`)। হলুদ অংশ: R-peak-এর পরবর্তী ২১৬ স্যাম্পল (`0.6 s`)। প্রতিটি উইন্ডোতে R-peak সূচক `144`-এ অবস্থিত।*

প্রতিটি ডেটাবেসের সিগন্যালকে একক মানদণ্ডে রূপান্তরিত করা হয়: R-peak-কেন্দ্রিক **`360` স্যাম্পলের উইন্ডো** (`144` স্যাম্পল পূর্বে + `216` স্যাম্পল পরে, `360 Hz`-এ মোট `1.0` সেকেন্ড)।

### ১.২ একীভূত সিগন্যাল-প্রসেসিং পাইপলাইন

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">প্রক্রিয়া</th>
      <th style="text-align: left;">নির্ধারিত মানদণ্ড</th>
      <th style="text-align: left;">কারিগরি যুক্তি</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>লিড নির্বাচন</strong></td>
      <td style="text-align: left;">প্রতিটি ডেটাবেস থেকে একক লিড (অগ্রাধিকার <strong>Lead II</strong>): <code>MIT-BIH</code> (<code>MLII</code>, ৪৬ রেকর্ড), <code>PTB-XL</code> / <code>Chapman</code> / <code>CPSC 2018</code> / <code>INCART</code> (<code>Lead II</code>), <code>SVDB</code> ও <code>AFDB</code> (<code>ECG1</code>), <code>Challenge 2017</code> (একক হ্যান্ডহেল্ড লিড — <code>Lead I</code>-এর নিকটবর্তী)</td>
      <td style="text-align: left;">লক্ষ্য Single-Lead হার্ডওয়্যার (<code>AD8232</code> / <code>MAX30003</code>) একটি মাত্র লিড পড়ে এবং <code>Lead II</code>-তে <code>P-wave</code> ও <code>QRS</code> তুলনামূলক স্পষ্ট</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>স্যাম্পলিং রেট</strong></td>
      <td style="text-align: left;">সর্বজনীন <strong><code>360 Hz</code></strong></td>
      <td style="text-align: left;"><code>MIT-BIH</code>-এর নিজস্ব রেট <code>360 Hz</code> (অতিরিক্ত রিস্যাম্পলিং অনাবশ্যক); অন-ডিভাইস ফার্মওয়্যারও <code>360 Hz</code>-এ পরিচালিত</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>রিস্যাম্পলিং</strong></td>
      <td style="text-align: left;"><code>scipy.signal.resample_poly</code> পূর্ণসংখ্যা অনুপাতে: <code>128→360</code> (<code>45/16</code>), <code>250→360</code> (<code>36/25</code>), <code>257→360</code> (<code>360/257</code>), <code>300→360</code> (<code>6/5</code>), <code>500→360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">FFT-ভিত্তিক রিস্যাম্পলিংয়ে ক্ষুদ্র রেকর্ডের প্রান্তে ringing আর্টিফ্যাক্ট সৃষ্টি হয়</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>ব্যান্ড-পাস ফিল্টার</strong></td>
      <td style="text-align: left;">৪র্থ-অর্ডার Butterworth <strong><code>0.5–40 Hz</code></strong> (<code>scipy.signal.butter(4, ...)</code> SOS ফরম্যাট), <code>sosfiltfilt</code> (zero-phase), সম্পূর্ণ রেকর্ডে একবার প্রয়োগ</td>
      <td style="text-align: left;">Baseline wander ও উচ্চ-ফ্রিকোয়েন্সি পেশীর নয়েজ অপসারণ করে; zero-phase হওয়ায় R-peak স্থানান্তরিত হয় না</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>নচ ফিল্টার</strong></td>
      <td style="text-align: left;">পাইপলাইনে পৃথক নচ ফিল্টার অনুপস্থিত</td>
      <td style="text-align: left;"><code>40 Hz</code> লো-পাস স্তরই <code>50 Hz</code>-কে <code>-18.6 dB</code> ও <code>60 Hz</code>-কে <code>-32.8 dB</code> অ্যাটেনুয়েট করে <em>(ফার্মওয়্যার পার্থক্যের জন্য সেকশন ১০.২ দ্রষ্টব্য)</em></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>নরমালাইজেশন</strong></td>
      <td style="text-align: left;">রেকর্ড-ভিত্তিক Z-score: <code>z = (x - mean) / (std + 1e-9)</code></td>
      <td style="text-align: left;">ক্লিনিক্যাল <code>mV</code> এবং সেন্সর ADC এককের মধ্যকার ও ব্যক্তিগত অ্যাম্প্লিচিউড ভিন্নতা দূর করে</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>উইন্ডো কর্তন</strong></td>
      <td style="text-align: left;">R-peak থেকে <code>-144</code> থেকে <code>+216</code> স্যাম্পল</td>
      <td style="text-align: left;">প্রান্তিক মার্জিনসহ পূর্ণ <code>P-QRS-T</code> ধারণ করে এবং <code>ESP32-S3</code>-এর মেমোরি বাজেটে উপযোগী</td>
    </tr>
  </tbody>
</table>

প্রতিটি রেকর্ডের প্রসেসিং ক্রম অপরিবর্তনীয়: **লিড নির্বাচন → `360 Hz` রূপান্তর → Band-pass ফিল্টার → R-peak শনাক্তকরণ → Z-score → উইন্ডো কর্তন → লেবেলিং।**

### ১.৩ ডেটাসেট কলাম ও মেটাডেটা স্কিমা

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">কলাম / কী</th>
      <th style="text-align: left;">উপাত্তের বিবরণ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>X</code></td>
      <td style="text-align: left;"><code>float32</code> উইন্ডো অ্যারে <code>(N, 360)</code> — ফিল্টার ও Z-score সম্পন্ন বিট সিগন্যাল</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>r</code></td>
      <td style="text-align: left;"><code>360 Hz</code> রেকর্ডের সাপেক্ষে R-peak-এর স্যাম্পল ইনডেক্স</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>y</code></td>
      <td style="text-align: left;">AAMI বিট শ্রেণি: <code>N</code>, <code>S</code>, <code>V</code>, <code>F</code>, <code>Q</code>, অথবা <code>U</code> (নির্ভরযোগ্য বিট-লেভেল লেবেল অনুপস্থিত)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>label_src</code></td>
      <td style="text-align: left;"><code>y</code>-এর উৎস: <code>beat</code> (বিশেষজ্ঞ অ্যানোটেশন), <code>record</code> (নিশ্চিত স্বাভাবিক রেকর্ড), <code>none</code> (<code>y == &#x27;U&#x27;</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>beat_sym</code></td>
      <td style="text-align: left;">মূল <code>.atr</code> বিট সিম্বল (<code>N</code>, <code>A</code>, <code>V</code>, <code>L</code>, <code>R</code> ইত্যাদি); অনুপস্থিত হলে খালি স্ট্রিং</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>peak_src</code></td>
      <td style="text-align: left;">R-peak-এর উৎস: <code>annot</code> (এক্সপার্ট), <code>auto</code> (ডেটাবেস অটোমেটিক মার্কার), <code>detected</code> (সিগন্যাল ডিটেক্টর)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>rhythm</code>, <code>rhythm_grp</code></td>
      <td style="text-align: left;">বিটের তাৎক্ষণিক রিদম কোড এবং একীভূত গ্রুপ (<code>SR</code>, <code>AFIB</code>, <code>AFL</code>, <code>BRADY</code>, <code>TACHY</code>, <code>OTHER</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>rhythm_src</code></td>
      <td style="text-align: left;"><code>segment</code> (এক্সপার্ট রিদম সেগমেন্ট) অথবা <code>record</code> (রেকর্ড-লেভেল রিদম ডায়াগনসিস)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>dx</code>, <code>dx_raw</code>, <code>dx_super</code></td>
      <td style="text-align: left;">রেকর্ড-লেভেল ডায়াগনস্টিক কোড, মূল টেক্সট ও PTB-XL সুপারক্লাস (<code>NORM</code>, <code>MI</code>, <code>STTC</code>, <code>CD</code>, <code>HYP</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>extra_beats</code>, <code>validated_by_human</code></td>
      <td style="text-align: left;">অতিরিক্ত বিটের মন্তব্য ও মানব-যাচাইকৃত ফ্ল্যাগ (<code>PTB-XL</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>dataset</code>, <code>record</code>, <code>patient_id</code></td>
      <td style="text-align: left;">উৎস পরিচয় (যেমন <code>ptbxl:00003</code>, <code>incartdb:P1</code>); ডুপ্লিকেট রেকর্ডিংয়ের সব কপি প্রথম কপির <code>patient_id</code> ধারণ করে</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>split</code></td>
      <td style="text-align: left;">রোগী-ভিত্তিক বিভাজন: <code>fit</code> / <code>val</code> / <code>test</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>meta</code></td>
      <td style="text-align: left;">ডেটাবেস পরিসংখ্যান, কোড ডিকশনারি, <code>record_seconds</code> (<code>CPSC 2018</code>, <code>Challenge 2017</code>), <code>record_quality</code> (<code>Challenge 2017</code>, <code>0–1</code>), এবং <code>repeated_recordings</code> তালিকা</td>
    </tr>
  </tbody>
</table>

### ১.৪ কোডবেস মডিউল ম্যাপিং

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ফাইল</th>
      <th style="text-align: left;">নির্ধারিত দায়িত্ব ও কনফিগারেশন</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>src/config.py</code></td>
      <td style="text-align: left;"><code>SAMPLING_RATE_HZ</code> (<code>360</code>), <code>WINDOW_BEFORE_S</code> / <code>WINDOW_AFTER_S</code> (<code>0.4</code> / <code>0.6</code>), <code>FILTER_LOW_HZ</code> / <code>FILTER_HIGH_HZ</code> / <code>FILTER_ORDER</code>, <code>DATASET_DIRS</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/preprocess.py</code></td>
      <td style="text-align: left;"><code>bandpass()</code> ফাংশন, <code>BEFORE</code> / <code>AFTER</code> (<code>144</code> / <code>216</code>), <code>SYMBOL_TO_GROUP</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/extract_archives.py</code></td>
      <td style="text-align: left;"><code>ARCHIVES</code>, <code>KEEP</code>, <code>NESTED</code> জিপ এক্সট্র্যাকশন নিয়ম</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/common.py</code></td>
      <td style="text-align: left;"><code>to_model_rate()</code>, <code>zscore()</code>, <code>cut_beats()</code>, <code>detect_peaks()</code> / <code>run_detectors()</code> / <code>combine_peaks()</code>, <code>normal_beat_positions()</code>, <code>confirmation()</code>, <code>rhythm_markers()</code>, <code>beat_rhythm()</code>, <code>rhythm_group()</code>, <code>make_part()</code>, <code>run_shards()</code>, <code>DATASETS</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/convert_&lt;name&gt;.py</code></td>
      <td style="text-align: left;">ডেটাবেস-নির্দিষ্ট লিড, R-peak ও লেবেল কনভার্টার</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/build_master.py</code></td>
      <td style="text-align: left;"><code>record_splits()</code> (<code>stratified()</code>, <code>per_patient()</code>), মাস্টার অ্যাসেম্বলি</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>src/data/duplicates.py</code></td>
      <td style="text-align: left;"><code>SIGNAL_FILES</code>, সিগন্যাল চেকসাম ম্যাচিং, <code>share_patient_ids()</code>, <code>follow()</code></td>
    </tr>
  </tbody>
</table>

উপরিউক্ত কনফিগারেশন বা ফিল্টারের কোনো পরিবর্তন করা হলে পূর্ণ মাস্টার ডেটাসেট পুনরায় নির্মাণ করতে হয়, যাতে পূর্ববর্তী ডেটার সাথে ফরম্যাটের অসামঞ্জস্য না ঘটে।

### ১.৫ আর্কিটেকচারাল নকশার যৌক্তিকতা

- **একক বিট উইন্ডো বনাম ১০-সেকেন্ড স্ট্রিপ:** বিট-লেভেল ক্লাসিফায়ারসমূহ (`N / S / V`) নির্দিষ্ট হার্টবিট মরফোলজির ওপর কাজ করে। সম্পূর্ণ স্ট্রিপে একক লেবেল বসালে বিশেষজ্ঞদের প্রতি-বিট অ্যানোটেশনের সূক্ষ্মতা নষ্ট হয়। অন্যদিকে রিদম শ্রেণিসমূহ (`AFib`, `AFL`) প্রতি বিটের `rhythm_grp`-এ সংরক্ষিত থাকে এবং সিকোয়েন্স মডেলসমূহ পূর্ববর্তী ৪টি বিটসহ কনটেক্সট পাঠ করে।
- **কঠোর লেবেলিং নীতি:** উদাহরণস্বরূপ, `PVC` ডায়াগনসিসযুক্ত রেকর্ডের অধিকাংশ বিটই আসলে স্বাভাবিক (`N`)। তাই নিশ্চিত স্বাভাবিক (`confirmed-normal`) ব্যতীত কোনো রেকর্ড-লেভেল ডায়াগনসিস সরাসরি প্রতি বিটের `y` কলামে আরোপ করা হয় না; অনিশ্চিত বিটসমূহ `U` হিসেবে সংরক্ষিত থাকে।

---

## ২. ধাপ ১ — কাঁচা ডেটা সংরক্ষণ ও এক্সট্র্যাকশন

### ২.১ ডিরেক্টরি কাঠামো ও ফাইল ভেরিফিকেশন

প্রতিটি ডেটাবেসের ফাইল `data/raw/<name>/` ডিরেক্টরিতে সংরক্ষিত থাকে:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডেটাবেস</th>
      <th style="text-align: left;">ডিরেক্টরি</th>
      <th style="text-align: left;">প্রত্যাশিত ফাইল ও সংখ্যা</th>
      <th style="text-align: left;">আর্কাইভ ফাইল</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: left;"><code>data/raw/mitdb/</code></td>
      <td style="text-align: left;"><code>48</code> রেকর্ড (<code>.dat</code>, <code>.hea</code>, <code>.atr</code>)</td>
      <td style="text-align: left;"><code>MIT-BIH Arrhythmia (mitdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;"><code>data/raw/ptbxl/</code></td>
      <td style="text-align: left;"><code>records500/</code>-এ <code>21,799</code>টি <code>.hea</code>, সাথে <code>ptbxl_database.csv</code>, <code>scp_statements.csv</code></td>
      <td style="text-align: left;"><code>PTB-XL (ptbxl).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: left;"><code>data/raw/chapman/</code></td>
      <td style="text-align: left;"><code>WFDBRecords/</code>-এ <code>45,152</code>টি <code>.hea</code>, সাথে <code>ConditionNames_SNOMED-CT.csv</code></td>
      <td style="text-align: left;"><code>Chapman-Shaoxing.zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>afdb</code></td>
      <td style="text-align: left;"><code>data/raw/afdb/</code></td>
      <td style="text-align: left;"><code>23</code>টি <code>.dat</code> (+ <code>2</code>টি সিগন্যালবিহীন অ্যানোটেশন রেকর্ড)</td>
      <td style="text-align: left;"><code>MIT-BIH AF (afdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: left;"><code>data/raw/svdb/</code></td>
      <td style="text-align: left;"><code>78</code> রেকর্ড (<code>.dat</code>, <code>.hea</code>, <code>.atr</code>; অতিরিক্ত <code>.xws</code>, <code>.hea-</code>, <code>.atr-</code> কনভার্টার উপেক্ষা করে)</td>
      <td style="text-align: left;"><code>MIT-BIH Supraventricular (svdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: left;"><code>data/raw/incartdb/</code></td>
      <td style="text-align: left;"><code>75</code>টি <code>I*.hea</code> + <code>.atr</code>, সাথে <code>files-patients-diagnoses.txt</code></td>
      <td style="text-align: left;">সরাসরি ফাইল ডাউনলোড</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>nstdb</code></td>
      <td style="text-align: left;"><code>data/raw/nstdb/</code></td>
      <td style="text-align: left;"><code>15</code>টি <code>.hea</code> (<code>bw</code>, <code>em</code>, <code>ma</code> + <code>12</code>টি স্ট্রেস রেকর্ড)</td>
      <td style="text-align: left;"><code>MIT-BIH Noise Stress Test (nstdb).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;"><code>data/raw/challenge2017/</code></td>
      <td style="text-align: left;"><code>training2017/</code>-এ <code>8,528</code>টি <code>.hea</code> + <code>.mat</code>, সাথে <code>REFERENCE-v3.csv</code></td>
      <td style="text-align: left;"><code>PhysioNet Challenge 2017 (challenge2017).zip</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;"><code>data/raw/cpsc2018/</code></td>
      <td style="text-align: left;"><code>Training_WFDB/</code>-এ <code>6,877</code>টি <code>.hea</code> + <code>.mat</code></td>
      <td style="text-align: left;"><code>CPSC 2018 (cpsc2018).zip</code></td>
    </tr>
  </tbody>
</table>

রেকর্ড সংখ্যা যাচাই কমান্ড (উদাহরণ):

```bash
ls data/raw/svdb/*.hea | wc -l                         # 78
ls data/raw/incartdb/I*.hea | wc -l                    # 75
ls data/raw/cpsc2018/Training_WFDB/*.hea | wc -l       # 6877
```

### ২.২ আর্কাইভ এক্সট্র্যাকশন

```bash
python src/data/extract_archives.py              # সব আর্কাইভ এক্সট্র্যাক্ট
python src/data/extract_archives.py --only svdb  # নির্দিষ্ট ডেটাবেস এক্সট্র্যাক্ট
```

`extract_archives.py` আর্কাইভের অভ্যন্তরীণ নেস্টেড ফোল্ডার সমতল করে ফাইলগুলোকে `data/raw/<name>/`-এ স্থাপন করে, `KEEP` নীতি অনুযায়ী অপ্রয়োজনীয় ফাইল বাদ দেয়, এবং `NESTED` জিপসমূহ (`challenge2017`-এর `training2017.zip`) স্বয়ংক্রিয়ভাবে খোলে। সমান আকারের বিদ্যমান ফাইল পুনর্লিখন এড়িয়ে যায় বলে প্রক্রিয়াটি রিজিউমযোগ্য।

### ২.৩ নতুন ডেটাবেসের জন্য কনফিগারেশন

১. `src/config.py`-এর `DATASET_DIRS` ডিকশনারিতে নতুন ফোল্ডার পথ যুক্ত করতে হয়:
   ```python
   "svdb": REPO_ROOT / "data" / "raw" / "svdb",
   ```
২. `src/data/extract_archives.py`-এর `ARCHIVES` ম্যাপিংয়ে সংশ্লিষ্ট `.zip` ফাইলনাম যুক্ত করতে হয়।

---

## ৩. ধাপ ২ — কনভার্টার পাইপলাইন (`convert_<name>.py`)

### ৩.১ কনভার্টারের কার্যপ্রণালি

প্রতিটি ডেটাবেসের জন্য `src/data/convert_<name>.py` স্ক্রিপ্ট নিম্নলিখিত ৬টি ধাপ সম্পন্ন করে:

১. হেডার থেকে নাম অনুযায়ী নির্দিষ্ট লিড নির্বাচন (`common.find_lead`);
২. সিগন্যাল **`360 Hz`**-এ রূপান্তর (`common.to_model_rate`);
৩. **`0.5–40 Hz`** ব্যান্ড-পাস ফিল্টার প্রয়োগ (`bandpass`);
৪. **R-peak** অবস্থান নির্ণয় (সেকশন ৩.৮);
৫. রেকর্ড-ভিত্তিক Z-score ও উইন্ডো কর্তন (`common.cut_beats`);
৬. AAMI/রিদম লেবেলিং (সেকশন ৩.৭) ও অংশিক ফাইল সংরক্ষণ (`common.make_part`)।

ফলাফল `data/.cache/common/<name>/<record>.npz` হিসেবে সংরক্ষিত হয়। প্রক্রিয়াটি রিজিউমযোগ্য; কোনো রেকর্ড ব্যর্থ হলে তার বিবরণ `data/.cache/common/<name>/failures.jsonl`-এ লিপিবদ্ধ হয়। (`data/raw/`, `data/.cache/` এবং `data/processed/` `.gitignore`-ভুক্ত।)

### ৩.২ ডেটাবেস-ভিত্তিক সেটিংস ও প্রাপ্ত বিট সংখ্যা

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডেটাবেস</th>
      <th style="text-align: left;">ধরন</th>
      <th style="text-align: left;">লিড</th>
      <th style="text-align: left;">রিস্যাম্পলিং (Hz)</th>
      <th style="text-align: left;">R-peak উৎস</th>
      <th style="text-align: left;">লেবেল নীতি</th>
      <th style="text-align: left;">কনভার্টার</th>
      <th style="text-align: center;">মোট বিট</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: left;">ক — এক্সপার্ট beat</td>
      <td style="text-align: left;"><code>MLII</code></td>
      <td style="text-align: left;"><code>360</code> (অপরিবর্তিত)</td>
      <td style="text-align: left;"><code>.atr</code></td>
      <td style="text-align: left;">AAMI: <code>N, S, V, F, Q</code></td>
      <td style="text-align: left;"><code>convert_mitdb.py</code></td>
      <td style="text-align: center;">109,436</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: left;">ক — এক্সপার্ট beat</td>
      <td style="text-align: left;"><code>ECG1</code> (ch 0)</td>
      <td style="text-align: left;"><code>128 → 360</code> (<code>45/16</code>)</td>
      <td style="text-align: left;"><code>.atr</code></td>
      <td style="text-align: left;">AAMI: <code>N, S, V, F, Q</code></td>
      <td style="text-align: left;"><code>convert_svdb.py</code></td>
      <td style="text-align: center;">184,483</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: left;">ক — এক্সপার্ট beat</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>257 → 360</code> (<code>360/257</code>)</td>
      <td style="text-align: left;"><code>.atr</code></td>
      <td style="text-align: left;">AAMI: <code>N, S, V, F, Q</code></td>
      <td style="text-align: left;"><code>convert_incartdb.py</code></td>
      <td style="text-align: center;">175,783</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;">খ — রেকর্ড diagnosis</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>500 → 360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">তিন-ডিটেক্টর ভোট</td>
      <td style="text-align: left;">confirmed-normal → <code>N</code>; অন্যথা <code>U</code></td>
      <td style="text-align: left;"><code>convert_ptbxl.py</code></td>
      <td style="text-align: center;">242,785</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: left;">খ — রেকর্ড diagnosis</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>500 → 360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">তিন-ডিটেক্টর ভোট</td>
      <td style="text-align: left;">confirmed sinus-rhythm → <code>N</code>; অন্যথা <code>U</code></td>
      <td style="text-align: left;"><code>convert_chapman.py</code></td>
      <td style="text-align: center;">548,056</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;">খ — রেকর্ড diagnosis</td>
      <td style="text-align: left;"><code>II</code></td>
      <td style="text-align: left;"><code>500 → 360</code> (<code>18/25</code>)</td>
      <td style="text-align: left;">তিন-ডিটেক্টর ভোট</td>
      <td style="text-align: left;">confirmed sinus-rhythm → <code>N</code>; অন্যথা <code>U</code></td>
      <td style="text-align: left;"><code>convert_cpsc2018.py</code></td>
      <td style="text-align: center;">137,706</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;">গ — একক লিড রেকর্ড</td>
      <td style="text-align: left;"><code>ECG</code></td>
      <td style="text-align: left;"><code>300 → 360</code> (<code>6/5</code>)</td>
      <td style="text-align: left;">তিন-ডিটেক্টর ভোট</td>
      <td style="text-align: left;">Normal → <code>N</code>; অন্যথা <code>U</code> + <code>quality</code></td>
      <td style="text-align: left;"><code>convert_challenge2017.py</code></td>
      <td style="text-align: center;">340,132</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>afdb</code></td>
      <td style="text-align: left;">ঘ — রিদম অ্যানোটেশন</td>
      <td style="text-align: left;"><code>ECG1</code></td>
      <td style="text-align: left;"><code>250 → 360</code> (<code>36/25</code>)</td>
      <td style="text-align: left;"><code>.qrs</code> অটো মার্কার</td>
      <td style="text-align: left;">সব <code>U</code>; রিদম ট্যাগ সংরক্ষিত</td>
      <td style="text-align: left;"><code>convert_afdb.py</code></td>
      <td style="text-align: center;">1,130,164</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>nstdb</code></td>
      <td style="text-align: left;">নয়েজ ও স্ট্রেস</td>
      <td style="text-align: left;">—</td>
      <td style="text-align: left;"><code>360</code></td>
      <td style="text-align: left;">—</td>
      <td style="text-align: left;">লেবেলবিহীন (মাস্টারের বাইরে)</td>
      <td style="text-align: left;"><code>convert_nstdb.py</code></td>
      <td style="text-align: center;">25,578 (স্ট্রেস)</td>
    </tr>
  </tbody>
</table>

### ৩.৩ পদ্ধতি ক — বিশেষজ্ঞ Beat অ্যানোটেশন (`mitdb`, `svdb`, `incartdb`)

- **লিড:** `mitdb` (`MLII`), `svdb` (`ECG1`), `incartdb` (`II`)।
- **R-peak:** `.atr` অ্যানোটেশনের স্যাম্পল অবস্থান রিস্যাম্পলিং স্কেল দ্বারা গুণিত।
- **লেবেল:** `SYMBOL_TO_GROUP` ম্যাপিং (`label_src = 'beat'`, `peak_src = 'annot'`); নন-বিট সিম্বল (`~`, `+`, `B`, `|`) বাদ দেওয়া হয়।
- **রোগী আইডি:** `incartdb`-তে হেডারের `# patient N` (`"P" + N`), `mitdb`-তে রেকর্ড `201` ও `202` একই রোগী, `svdb`-তে রেকর্ড আইডিই রোগী আইডি।

মূল রূপান্তর ফাংশন (`convert_svdb.py`):

```python
def convert_shard(record_id: str) -> int:
    rec = wfdb.rdrecord(str(DATASET_DIRS["svdb"] / record_id))
    lead = common.find_lead(rec.sig_name, "ECG1")
    signal, scale = common.to_model_rate(rec.p_signal[:, lead].astype(np.float64), rec.fs)
    filtered = bandpass(signal)                     # 128 -> 360 Hz (45/16), then 0.5-40 Hz
    ann = wfdb.rdann(str(DATASET_DIRS["svdb"] / record_id), "atr")
    samples, symbols = np.asarray(ann.sample), np.asarray(ann.symbol)
    mark_samples, mark_codes = common.rhythm_markers(ann)     # the '(AFIB' notes

    group = np.array([SYMBOL_TO_GROUP.get(sym, "") for sym in symbols])
    is_beat = group != ""                            # |, ~, + and B are not beats of a class
    r_idx = np.round(samples[is_beat].astype(np.float64) * scale).astype(np.int64)
    X, r_kept, kept = common.cut_beats(common.zscore(filtered), r_idx)
    if not len(X):
        raise ValueError("no complete beat window")

    rhythm = common.beat_rhythm(np.round(mark_samples * scale).astype(np.int64),
                                mark_codes, r_kept)
    common.save_part("svdb", record_id, common.make_part(
        X, r_kept, "svdb", record_id, record_id,
        y=group[is_beat][kept], beat_sym=symbols[is_beat][kept],
        label_src=common.LABEL_BEAT, peak_src=common.PEAK_ANNOT,
        rhythm=rhythm, rhythm_grp=[common.rhythm_group(c) for c in rhythm],
        rhythm_src=common.RHYTHM_SEGMENT if len(mark_codes) else ""))
    return len(X)
```

`incartdb`-এর ক্ষেত্রে লিড `"II"`, রোগী `"P" + N` এবং হেডারের ডায়াগনসিস `dx_raw` কলামে সংরক্ষিত হয়। `svdb`-এর `78` রেকর্ডে `184,483` বিট (`N 162,246`, `S 12,196`, `V 9,939`, `F 23`, `Q 79`) এবং `incartdb`-এর `75` রেকর্ডে `175,783` বিট (`N 153,596`, `S 1,958`, `V 20,004`, `F 219`, `Q 6`) উৎপন্ন হয়।

- **প্রান্তিক বিট বাদ পড়া:** `144` পূর্ব ও `216` পরবর্তী স্যাম্পল না থাকায় রেকর্ডের প্রান্তের কিছু বিট বাদ পড়ে (`svdb` `99`, `incartdb` `91`, `mitdb` `58`)।
- **SVDB অ্যানোটেশন অফসেট:** `SVDB` অ্যানোটেশন মূল deflection থেকে মধ্যক **`17 ms` পূর্বে** (`-42` থেকে `+67 ms`) অবস্থিত (`INCART` ও `MIT-BIH`-এ মধ্যক `0 ms`)। `src/evaluation/annotation_centring.py` পরীক্ষায় R-peak পুনঃকেন্দ্রিকরণে ৪টি মডেলের মধ্যে ৩টিতে অ্যাকুরেসি হ্রাস পাওয়ায় (`-1.5` থেকে `+0.4` পয়েন্ট, macro-F1 পার্থক্য `0.01–0.02`) অ্যানোটেশনের মূল স্যাম্পল অবস্থানই অপরিবর্তিত রাখা হয়েছে।

### ৩.৪ পদ্ধতি খ — রেকর্ড ডায়াগনসিস (`ptbxl`, `chapman`, `cpsc2018`)

- **লিড ও R-peak:** নাম অনুযায়ী `Lead II`; সিগন্যাল থেকে তিন-ডিটেক্টরের ঐকমত্যে (`common.detect_peaks`)।
- **লেবেল নীতি:** কেবল দ্বিস্তরীয় শর্তপূরণকারী স্বাভাবিক রেকর্ডের বিটসমূহ `N` পায়; বাকি সব রেকর্ডের বিট `U` থাকে এবং তাদের ডায়াগনসিস/রিদম `dx` ও `rhythm_grp` কলামে সংরক্ষিত হয়।

মূল কনভার্টার প্যাটার্ন (`convert_cpsc2018.py`):

```python
def dx_codes(header) -> list:                     # header line '#Dx: 59118001, 164889003'
    line = next((c for c in header.comments if c.startswith("Dx:")), "")
    return [code.strip() for code in line[3:].split(",") if code.strip()]


def convert_record(context, path) -> dict:
    header = wfdb.rdheader(str(path))
    signal, _ = wfdb.rdsamp(str(path), channels=[common.find_lead(header.sig_name, "II")])
    signal, _ = common.to_model_rate(signal[:, 0].astype(np.float64), header.fs)
    filtered = bandpass(signal)
    peak_src, peaks, check_peaks = common.detect_peaks(filtered)
    X, r_kept, _ = common.cut_beats(common.zscore(filtered), peaks)

    codes = dx_codes(header)
    confirmed = (codes == ["426783006"]              # the only diagnosis: Normal Sinus Rhythm
                 and common.normal_beat_positions(r_kept, len(filtered), check_peaks))
    acronyms = [context["acronym"].get(code, code) for code in codes]   # SNOMED-CT -> SR, AFIB ...
    rhythms = sorted(a for a in acronyms if a in RHYTHM_ACRONYMS)
    part = common.make_part(
        X, r_kept, "cpsc2018", path.name, path.name,
        y="N" if confirmed else common.UNLABELLED,
        label_src=common.LABEL_RECORD if confirmed else common.LABEL_NONE,
        peak_src=peak_src, dx=",".join(codes),
        rhythm=",".join(rhythms), rhythm_grp=common.rhythm_group(*rhythms),
        rhythm_src=common.RHYTHM_RECORD if rhythms else "")
    part["seconds"] = np.full(len(X), len(filtered) / 360, dtype=np.float32)   # the record's length
    return part
```

- **SNOMED-CT ও সময়কাল:** `RHYTHM_ACRONYMS` ও কোডের অর্থ `chapman/ConditionNames_SNOMED-CT.csv` থেকে গৃহীত (`164889003` AFIB, `164890007` AFL, `426177001` SB, `427084000` ST)। `CPSC 2018` ও `Challenge 2017`-এর পরিবর্তনশীল রেকর্ডের দৈর্ঘ্য `meta['record_seconds']`-এ সংরক্ষিত।
- **Chapman ত্রুটিপূর্ণ হেডার হ্যান্ডলিং:** `JS01052` ও `JS23074` হেডারে প্রথম ও দ্বিতীয় লাইন মিশ্রিত থাকায় `wfdb` ব্যর্থ হয়। `convert_chapman.py`-এর `_read_corrupted_header()` ফাংশন সরাসরি `.mat` পাঠ করে সমস্ত সিগন্যাল-লাইন গণনা করে সঠিক `Lead II` সারি (`row 1`) নির্বাচন করে।

প্রতিটি ডেটাবেসে `Confirmed-Normal` শর্তাবলি:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডেটাবেস</th>
      <th style="text-align: left;">Confirmed-Normal-এর শর্ত</th>
      <th style="text-align: center;"><code>N</code> প্রাপ্ত রেকর্ড (বিট)</th>
      <th style="text-align: center;">রিদম-যাচাইয়ে বাদ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;"><code>NORM</code> ১০০%, অতিরিক্ত কেবল <code>SR</code>, <code>extra_beats</code> ও <code>pacemaker</code> মুক্ত, মানব-যাচাইকৃত, রিদম-পরীক্ষা পাস</td>
      <td style="text-align: center;"><code>5,111</code> (<code>53,775</code>)</td>
      <td style="text-align: center;"><code>35</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: left;">একমাত্র কোড <code>426783006</code>, রিদম-পরীক্ষা পাস</td>
      <td style="text-align: center;"><code>5,834</code> (<code>66,402</code>)</td>
      <td style="text-align: center;"><code>74</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;">একমাত্র কোড <code>426783006</code>, রিদম-পরীক্ষা পাস</td>
      <td style="text-align: center;"><code>913</code> (<code>16,506</code>)</td>
      <td style="text-align: center;"><code>5</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;"><code>REFERENCE-v3.csv</code> ক্লাস <code>N</code>, রিদম-পরীক্ষা পাস</td>
      <td style="text-align: center;"><code>4,419</code> (<code>164,056</code>)</td>
      <td style="text-align: center;"><code>657</code></td>
    </tr>
  </tbody>
</table>

### ৩.৫ পদ্ধতি গ — একক-লিড ও রেকর্ড-লেবেল (`challenge2017`)

`convert_challenge2017.py` পদ্ধতি খ-এর অনুরূপ, তবে চারটি বিশেষ বৈশিষ্ট্যসহ:
- **লিড ও রেট:** হ্যান্ডহেল্ড একক `ECG` লিড (`Lead I`-এর নিকটবর্তী), `300 → 360 Hz`।
- **লেবেল উৎস:** চূড়ান্ত সংশোধিত `REFERENCE-v3.csv` (`N` → শর্তসাপেক্ষে `N`; `A` → `y='U', rhythm='AFIB'`; `O` → `y='U', rhythm='O'`; `~` → `y='U', rhythm='~'`)।
- **কোয়ালিটি মেট্রিক (`record_quality`):** `common.confirmation()` দ্বারা নির্ণীত leader ও check ডিটেক্টরের মধ্যকার ঐকমত্য অনুপাত `meta['record_quality']`-তে সংরক্ষিত (`8,528` রেকর্ডে মধ্যক `0.980`; `0.9`-এর নিচে `12.8%`, `0.5`-এর নিচে `0.8%`)। মোট `340,132` বিট (`N 164,056`, `U 176,076`)।

### ৩.৬ পদ্ধতি ঘ — রিদম অ্যানোটেশন (`afdb`)

`convert_afdb.py` রেকর্ডের স্বয়ংক্রিয় `.qrs` মার্কার ব্যবহার করে R-peak অবস্থান নেয় এবং `ECG1` থেকে উইন্ডো কেটে প্রতিটি বিটে `.atr`-এর রিদম (`AFIB`, `AFL`, `N`, `J`) আরোপ করে (`y == 'U'`)। এ ডেটাবেসটি মূলত রিদম ও RR-ভিত্তিক কাজের জন্য প্রযোজ্য।

### ৩.৭ লেবেল ও রিদম ম্যাপিং নিয়মাবলি

**এক্সপার্ট অ্যানোটেশন → AAMI শ্রেণি (`SYMBOL_TO_GROUP`):**

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;"><code>.atr</code> সিম্বল</th>
      <th style="text-align: left;">ক্লিনিক্যাল অর্থ</th>
      <th style="text-align: center;">শ্রেণি</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>N</code>, <code>L</code>, <code>R</code>, <code>e</code>, <code>j</code></td>
      <td style="text-align: left;">Normal, LBBB, RBBB, atrial escape, nodal escape</td>
      <td style="text-align: center;"><strong><code>N</code></strong></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>A</code>, <code>a</code>, <code>J</code>, <code>S</code></td>
      <td style="text-align: left;">PAC ও অন্যান্য supraventricular premature beat</td>
      <td style="text-align: center;"><strong><code>S</code></strong></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>V</code>, <code>E</code></td>
      <td style="text-align: left;">PVC ও ventricular escape beat</td>
      <td style="text-align: center;"><strong><code>V</code></strong></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>F</code></td>
      <td style="text-align: left;">Fusion of ventricular and normal beat</td>
      <td style="text-align: center;"><code>F</code> <em>(সংরক্ষিত)</em></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>/</code>, <code>f</code>, <code>Q</code></td>
      <td style="text-align: left;">Paced, paced-normal fusion, unclassifiable</td>
      <td style="text-align: center;"><code>Q</code> <em>(সংরক্ষিত)</em></td>
    </tr>
  </tbody>
</table>

**স্বাভাবিক রিদম-পরীক্ষা (`common.normal_beat_positions`):**
1. প্রতিটি `RR` ইন্টারভ্যাল `0.33 s` থেকে `2.0 s`-এর মধ্যে;
2. গড় হার্ট রেট `< 120 bpm`;
3. সর্বাধিক `1`টি বিট (অথবা `10%`) `check` ডিটেক্টর দ্বারা `100 ms`-এর মধ্যে নিশ্চিত না হলেও গ্রহণযোগ্য। *(এই `971`টি অনিশ্চিত বিট মোট `300,739`টির `0.32%`, যার মধ্যে ~`83`টি সম্ভাব্য premature বিট হিসেবে প্রায় `0.03%` অনুপাতের সমতুল্য।)*

**রিদম গ্রুপিং (`common.RHYTHM_GROUPS`):**
`AF`, `AFLT` → `AFL`; `SBRAD`, `B`, `SB` → `BRADY`; `STACH`, `ST`, `T`, `SVT` → `TACHY`; `N`, `SR` → `SR`; `PREX`, `WPWAF`, `O`, `~` → `OTHER`। (`Challenge 2017`-এর `A` → `AFIB`, এবং `Chapman`-এর `AF` → `AFL` হিসেবে ম্যাপিং করা হয়।) নন-বিট মার্কার (`|`, `~`, `+`, `B`, `n`) বিট হিসেবে গণ্য হয় না।

### ৩.৮ R-Peak শনাক্তকরণ (Annotation-বিহীন ডেটাবেস)

`common.detect_peaks(filtered)` তিনটি `neurokit2` ডিটেক্টর সমন্বয় করে (`MIT-BIH`-এ `F1 = 0.9948`):
- **Leader (`khamis2016`):** প্রাথমিক সম্ভাব্য বিট অবস্থান নির্ণয় করে।
- **Check (`neurokit`) ও Witness (`pantompkins1985`):** `100 ms` ব্যাসার্ধে অন্তত একটি ডিটেক্টর দ্বারা সমর্থিত হলে peak গৃহীত হয়; অন্যথায় কেবল `check` ডিটেক্টরে `>= 1.3` সাইকেল ফাঁক থাকলে missing beat হিসেবে গৃহীত হয়—বাকিগুলো T-wave হিসেবে বর্জিত হয়।

### ৩.৯ এক্সিকিউশন কমান্ড ও কনভার্শন সারসংক্ষেপ

```bash
python -I src/data/convert_mitdb.py --workers 4
python -I src/data/convert_ptbxl.py
python -I src/data/convert_chapman.py
python -I src/data/convert_afdb.py
python -I src/data/convert_svdb.py --workers 4
python -I src/data/convert_incartdb.py --workers 4
python -I src/data/convert_cpsc2018.py
python -I src/data/convert_challenge2017.py
python -I src/data/convert_nstdb.py        # নয়েজ ব্যাংক ও স্ট্রেস বিট (সেকশন ৬.২)
```

উপলব্ধ ফ্ল্যাগ: `--limit N`, `--force`, `--workers N`। সফল সম্পাদনে আউটপুট আসে: `<name>: <parts> parts, <beats> beats, 0 failed shard(s), 0 failed record(s)`।

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডেটাবেস</th>
      <th style="text-align: center;">Part সংখ্যা</th>
      <th style="text-align: center;">মোট বিট</th>
      <th style="text-align: center;">ব্যর্থ রেকর্ড</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: center;">48</td>
      <td style="text-align: center;">109,436</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: center;">218</td>
      <td style="text-align: center;">242,785</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code></td>
      <td style="text-align: center;">452</td>
      <td style="text-align: center;">548,056</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>afdb</code></td>
      <td style="text-align: center;">23</td>
      <td style="text-align: center;">1,130,164</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: center;">78</td>
      <td style="text-align: center;">184,483</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: center;">75</td>
      <td style="text-align: center;">175,783</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: center;">69</td>
      <td style="text-align: center;">137,706</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: center;">86</td>
      <td style="text-align: center;">340,132</td>
      <td style="text-align: center;">0</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>সর্বমোট</strong></td>
      <td style="text-align: center;"><strong>1,049</strong></td>
      <td style="text-align: center;"><strong>2,868,545</strong></td>
      <td style="text-align: center;"><strong>0</strong></td>
    </tr>
  </tbody>
</table>

---

## ৪. ধাপ ৩ — মাস্টার ডেটাসেট সংযোজন (`build_master.py`)

### ৪.১ মাস্টার ফাইল নির্মাণ ও মেমোরি-ম্যাপ বাফার

```bash
python src/data/build_master.py
```

স্ক্রিপ্টটি `data/.cache/common/<name>/`-এর সমস্ত অংশ একত্রিত করে `data/processed/master_common.npz` নির্মাণ করে এবং পূর্ণসংখ্যার ডিকশনারি এনকোডিং প্রয়োগ করে (`master["rhythm_grp_values"][master["rhythm_grp"]]`)। নির্মাণের সময় `data/.cache/common/master_X.npy` নামে একটি memory-mapped বাফার সৃষ্টি হয়, যা **`common.load_master(mmap_x=True)`**-এর মাধ্যমে সম্পূর্ণ `2.7 GB` RAM-এ লোড না করেই দ্রুত পঠনের জন্য সংরক্ষণ করা জরুরি। এরপর `src/data/slim_master.py` দিয়ে ট্রেনিং ও Colab-এর জন্য দুটি স্লিমড ফাইল তৈরি হয়:
- **`master_train.npz` (`770,441` রো):** লেবেলযুক্ত বিট (`N, S, V, F, Q` + `beat_sym` `L/R`) — `beat` ও `beat7` টাস্কের জন্য।
- **`master_rhythm.npz` (`546,348` রো):** প্রতিটি রিদম ক্লাসের (`SR, AFIB, AFL, BRADY, TACHY, OTHER`) ব্যালান্সড ২০-বিট ব্লক — `rhythm` টাস্কের জন্য।

### ৪.২ রোগী-ভিত্তিক ডেটা বিভাজন (`Fit / Val / Test`)

ডাটা লিকেজ রোধে `record_splits()` রোগী-ভিত্তিক বিভাজন নিশ্চিত করে:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডেটাবেস</th>
      <th style="text-align: left;">বিভাজন নিয়ম</th>
      <th style="text-align: center;">Fit / Val / Test রোগী সংখ্যা</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>mitdb</code></td>
      <td style="text-align: left;"><code>DS1 → fit</code> (early stopping রেকর্ড <code>215, 220, 223, 230 → val</code>); <code>DS2 → test</code></td>
      <td style="text-align: center;"><code>18 / 4 / 26</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>ptbxl</code></td>
      <td style="text-align: left;">প্রদত্ত <code>strat_fold</code>: <code>1–7 fit</code>, <code>8 val</code>, <code>9–10 test</code></td>
      <td style="text-align: center;"><code>13,142 / 1,881 / 3,846</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>chapman</code>, <code>afdb</code></td>
      <td style="text-align: left;">রিদম-ভিত্তিক stratified <code>70 / 10 / 20%</code> (<code>stratified()</code>)</td>
      <td style="text-align: center;"><code>31,592 / 4,478 / 8,995</code> · <code>16 / 2 / 5</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>svdb</code></td>
      <td style="text-align: left;">রেকর্ড-ভিত্তিক ক্লাস-সেট অনুযায়ী stratified <code>70 / 10 / 20%</code></td>
      <td style="text-align: center;"><code>56 / 7 / 15</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>incartdb</code></td>
      <td style="text-align: left;">হেডারের <code>patient N</code> অনুযায়ী <code>per_patient()</code> (<code>70 / 10 / 20%</code>)</td>
      <td style="text-align: center;"><code>23 / 3 / 6</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>cpsc2018</code></td>
      <td style="text-align: left;">রিদম/ডায়াগনসিস স্তর অনুযায়ী <code>70 / 10 / 20%</code></td>
      <td style="text-align: center;"><code>4,635 / 658 / 1,329</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>challenge2017</code></td>
      <td style="text-align: left;"><code>REFERENCE-v3</code> ক্লাস (<code>N/A/O/~</code>) অনুযায়ী <code>70 / 10 / 20%</code></td>
      <td style="text-align: center;"><code>5,967 / 854 / 1,705</code></td>
    </tr>
  </tbody>
</table>

- **ডুপ্লিকেট রেকর্ডিং সমন্বয় (`duplicates.py`):** `Chapman` (`87`), `CPSC 2018` (`250`) এবং `Challenge 2017` (`2`) ডেটাবেসে মোট `683`টি রেকর্ড (`14,634` বিট, যার `7,365`টি হুবহু অনুলিপি) একাধিক নামে বিদ্যমান। `duplicates.py` বাইট-হ্যাশ মিলিয়ে সমস্ত অনুলিপিকে একই `patient_id` ও একই বিভাজনে আবদ্ধ রাখে (`meta['datasets'][name]['repeated_recordings']`)। উল্লেখ্য, `Chapman`-এর `43`টি ডুপ্লিকেট জোড়ায় ভিন্ন রিদম ডায়াগনসিস পাওয়া গেছে (যেমন `JS00321` vs `JS16520`), যা রিদম মডেলিংয়ে বিবেচ্য।
- **INCART RBBB বিভাজন বৈশিষ্ট্য:** `per_patient()` বিভাজনের ফলে `INCART`-এর `3,173`টি `R` (`RBBB`) বিটের মধ্যে `I16` ও `I17` রেকর্ডদ্বয় `val` ভাগে এবং `I71`-এর `8`টি বিট `fit` ভাগে পড়েছে (`test` ভাগে `0`টি)। ফলে `I16` ও `I17` অদেখা হাসপাতালের `RBBB` যাচাই নমুনা হিসেবে ব্যবহৃত হতে পারে।

### ৪.৩ নতুন ডেটাবেস সংযোজনের শর্তাবলি

১. `src/data/common.py`-এর `DATASETS` টিউপলে নাম সংযোজন;
২. `build_master.py`-এর `record_splits()`-এ সংশ্লিষ্ট বিভাজন শাখা যুক্ত করা;
৩. `common.LEADS` ও `meta['r_peaks']`-এ যথাক্রমে লিড ও R-peak উৎস নিবন্ধন।

---

## ৫. ধাপ ৪ — ডেটা ভেরিফিকেশন ও অডিট স্যুট

### ৫.১ অভ্যন্তরীণ সামঞ্জস্য যাচাই (`validate_master.py`)

```bash
python src/data/validate_master.py
```

২০টি অভ্যন্তরীণ পরীক্ষা সম্পন্ন হয় (`~৭ মিনিট`, পিক মেমোরি `~6.5 GB`): কলাম উপস্থিতি, সসীম মান (`finite`), `label_src`/`y`/`rhythm` সামঞ্জস্য, রোগী-বিভাজন বিচ্ছিন্নতা, রেকর্ড গণনা, R-peak ক্রম, `RR` পরিসর (`99.85%` বিট `0.24–2.0 s`), `MIT-BIH N/S/V` সংখ্যা (`100,596`), `16,277`টি confirmed-normal রেকর্ড এবং ডুপ্লিকেট গ্রুপিং। সফল ফলাফল: **`ALL CHECKS PASSED`**।

### ৫.২ কাঁচা ফাইল-ভিত্তিক স্বাধীন অডিট (`audit_master.py`)

```bash
python -I src/data/audit_master.py                     # প্রতি ডেটাবেসের ৮টি নমুনা রেকর্ড
python -I src/data/audit_master.py --per-dataset 20
python -I src/data/audit_master.py --quality 500
```

কনভার্টার কোড থেকে স্বাধীনভাবে কাঁচা ফাইল পুনঃপাঠ করে সিগন্যাল প্রসেসিং, লেবেল, লিড, মেইন্স-নয়েজ অবশিষ্টাংশ, `SHA256SUMS.txt` ও ডুপ্লিকেট হ্যাশ যাচাই করে (`~৪ মিনিট`, পিক মেমোরি `~3.4 GB`)। প্রান্তিক ফলাফল: **`ALL CHECKS PASSED — 25 passed, 0 failed`** (`64` রেকর্ডের `1,918`টি উইন্ডোতে সর্বোচ্চ পার্থক্য `8.6 × 10⁻⁷`)। *(মেমোরি সীমার কারণে টেক্সট কলাম `dx`/`dx_raw` ডিকোড না করে ইনডেক্স হিসেবে যাচাই করা হয়।)*

### ৫.৩ ক্রস-ডেটাসেট স্যানিটি যাচাই (`cross_dataset_sanity.py`)

```bash
python -I src/evaluation/cross_dataset_sanity.py
```

কেবল `MIT-BIH` (`v1`) দ্বারা ট্রেইনকৃত Logistic Regression মডেল দিয়ে নতুন ডেটাবেসের `N` বিটগুলোর লিড/পোলারিটি/রিস্যাম্পলিং সামঞ্জস্য পরীক্ষা:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">উৎস</th>
      <th style="text-align: center;"><code>N</code> বিট সংখ্যা</th>
      <th style="text-align: center;"><code>N</code> হিসেবে শনাক্ত (%)</th>
      <th style="text-align: center;"><code>S</code> (%)</th>
      <th style="text-align: center;"><code>V</code> (%)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>MIT-BIH DS2</code> (বেসলাইন test)</td>
      <td style="text-align: center;">44,742</td>
      <td style="text-align: center;">80.1 %</td>
      <td style="text-align: center;">14.0 %</td>
      <td style="text-align: center;">5.9 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>PTB-XL</code></td>
      <td style="text-align: center;">12,337</td>
      <td style="text-align: center;">97.7 %</td>
      <td style="text-align: center;">1.0 %</td>
      <td style="text-align: center;">1.3 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Chapman</code></td>
      <td style="text-align: center;">13,335</td>
      <td style="text-align: center;">95.6 %</td>
      <td style="text-align: center;">2.2 %</td>
      <td style="text-align: center;">2.2 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>CPSC 2018</code></td>
      <td style="text-align: center;">3,181</td>
      <td style="text-align: center;">95.4 %</td>
      <td style="text-align: center;">1.4 %</td>
      <td style="text-align: center;">3.1 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Challenge 2017</code></td>
      <td style="text-align: center;">33,006</td>
      <td style="text-align: center;">81.9 %</td>
      <td style="text-align: center;">6.5 %</td>
      <td style="text-align: center;">11.7 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>SVDB</code></td>
      <td style="text-align: center;">30,922</td>
      <td style="text-align: center;">81.0 %</td>
      <td style="text-align: center;">4.8 %</td>
      <td style="text-align: center;">14.2 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>INCART</code></td>
      <td style="text-align: center;">26,487</td>
      <td style="text-align: center;">76.7 %</td>
      <td style="text-align: center;">18.7 %</td>
      <td style="text-align: center;">4.6 %</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>INCART RBBB</code> (<code>R</code>, <code>val+test</code>)</td>
      <td style="text-align: center;">3,165</td>
      <td style="text-align: center;">21.0 %</td>
      <td style="text-align: center;">0.1 %</td>
      <td style="text-align: center;">78.9 %</td>
    </tr>
  </tbody>
</table>

### ৫.৪ ইউনিট টেস্ট (`tests/test_common_format.py`)

```bash
python tests/test_common_format.py
```

কাঁচা ডেটা ছাড়াই `15`টি ইউনিট টেস্টে উইন্ডো কর্তন, লেবেলিং, পিক, বিভাজন, ক্লাস ওয়েট, অগমেন্টেশন ও ডুপ্লিকেট লজিক যাচাই করে।

### ৫.৫ পূর্ণ উইন্ডো পুনর্গঠন অডিট (`audit_all_records.py`)

```bash
python -I src/data/audit_all_records.py
python -I src/data/audit_all_records.py --only chapman --limit 500
```

মাস্টার ফাইলের সমস্ত `82,580` রেকর্ডের প্রতিটি (`2,868,545`) উইন্ডো কাঁচা ফাইল থেকে স্বাধীন কোডে পুনর্গঠন করে স্যাম্পল-বাই-স্যাম্পল মিলিয়ে দেখে এবং রেট, লিড, ফ্ল্যাট লাইন, R-peak কেন্দ্রিকতা (`±22 ms` ভেতরে `±100 ms` শীর্ষ) ও হার্ট-রেট (`25–180 bpm`) যাচাই করে। প্রাপ্ত ফল (`~৫ মিনিট`, `<2 GB` RAM): **`ALL WINDOWS REBUILT`** (সর্বোচ্চ পার্থক্য `1.9 × 10⁻⁶`, সংরক্ষিত রিপোর্ট `data/.cache/common/audit_all_records.json`)।

---

## ৬. ডেটাসেট ব্যবহার ও মডেল ট্রেইনিং কাঠামো

### ৬.১ সেট বিভাজন ও ডেটা লোডিং

`src/models/common_data.py`-এর `masks(beats, extra=True)` অনুযায়ী মূল্যায়ন সেটসমূহ:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">সেট</th>
      <th style="text-align: left;">উৎস</th>
      <th style="text-align: center;">বিট সংখ্যা (<code>N / S / V</code>)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>fit</code></td>
      <td style="text-align: left;"><code>MIT-BIH DS1</code> + <code>PTB-XL</code>/<code>Chapman</code> confirmed-normal + <code>SVDB</code>/<code>INCART</code> এক্সপার্ট বিট</td>
      <td style="text-align: center;"><code>511,284</code> (<code>474,512 / 10,577 / 26,195</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>val</code></td>
      <td style="text-align: left;"><code>MIT-BIH</code> রেকর্ড <code>215, 220, 223, 230</code></td>
      <td style="text-align: center;"><code>10,250</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test A</code></td>
      <td style="text-align: left;"><code>MIT-BIH DS2</code> (প্রথম ৪ বিট বাদ)</td>
      <td style="text-align: center;"><code>49,922</code> (<code>44,653 / 1,835 / 3,434</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test B</code></td>
      <td style="text-align: left;"><code>test A</code> + <code>PTB-XL</code> ও <code>Chapman</code> confirmed-normal</td>
      <td style="text-align: center;"><code>66,198</code> (<code>60,929 / 1,835 / 3,434</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test C</code></td>
      <td style="text-align: left;"><code>SVDB</code> + <code>INCART</code> এক্সপার্ট test বিট</td>
      <td style="text-align: center;"><code>66,378</code> (<code>57,305 / 3,477 / 5,596</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>test D</code></td>
      <td style="text-align: left;"><code>CPSC 2018</code> + <code>Challenge 2017</code> confirmed-normal</td>
      <td style="text-align: center;"><code>31,923</code> (সব <code>N</code>)</td>
    </tr>
  </tbody>
</table>

মেমোরি-বান্ধব লোডিং এবং রেকর্ডের অভ্যন্তরে `RR` ইন্টারভ্যাল নির্ণয়:

```python
from src.data import common
import numpy as np

master = common.load_master(mmap_x=True)                 # 2.7 GB সম্পূর্ণ RAM-এ তোলে না
beats = common.select(master, classes=("N", "S", "V"))   # নির্বাচিত N/S/V উইন্ডো (~1.44 KB/beat)

# ফিল্টার করার পূর্বে একক রেকর্ডের ভেতর RR ইন্টারভ্যাল হিসাব:
r, record = beats["r"], beats["record"]
same = record[1:] == record[:-1]
gap = np.diff(r) / 360.0
rr_prev = np.r_[np.nan, np.where(same, gap, np.nan)]
rr_next = np.r_[np.where(same, gap, np.nan), np.nan]
```

*(মডেল ফিচারসমূহ `src/models/cnn.py`-এর `rr_feature_matrix` [৪টি] এবং `src/features/classical.py`-এর `rr_features` [৫টি] ফাংশনে নির্ধারিত।)*

### ৬.২ NSTDB নয়েজ অগমেন্টেশন ও স্ট্রেস বেঞ্চমার্ক

`python -I src/data/convert_nstdb.py` দুটি পৃথক ফাইল তৈরি করে (মূল মাস্টার অপরিবর্তিত থাকে):
- **`data/processed/nstdb_noise.npz`:** `bw` (baseline wander), `em` (electrode motion), `ma` (muscle/EMG) — ৬টি `360 Hz`, `0.5–40 Hz` ব্যান্ড-পাসড চ্যানেল।
- **`data/processed/nstdb_stress.npz`:** `MIT-BIH` `118`/`119` (`25,578` বিট: `N 22,242`, `V 2,760`, `S 576`; `11,130`টি নয়েজ-আক্রান্ত) সাথে পরিচ্ছন্ন রেফারেন্স `X_clean`, পরিমাপকৃত `snr_db` (মধ্যক `-1.4 dB`) ও `nominal_snr`।

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">রেকর্ড</th>
      <th style="text-align: center;"><code>e_6</code></th>
      <th style="text-align: center;"><code>e00</code></th>
      <th style="text-align: center;"><code>e06</code></th>
      <th style="text-align: center;"><code>e12</code></th>
      <th style="text-align: center;"><code>e18</code></th>
      <th style="text-align: center;"><code>e24</code></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;">Nominal SNR (dB)</td>
      <td style="text-align: center;">−6</td>
      <td style="text-align: center;">0</td>
      <td style="text-align: center;">6</td>
      <td style="text-align: center;">12</td>
      <td style="text-align: center;">18</td>
      <td style="text-align: center;">24</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>118</code> পরিমাপকৃত SNR (dB)</td>
      <td style="text-align: center;">−18.9</td>
      <td style="text-align: center;">−12.9</td>
      <td style="text-align: center;">−6.9</td>
      <td style="text-align: center;">−1.0</td>
      <td style="text-align: center;">4.7</td>
      <td style="text-align: center;">9.7</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>119</code> পরিমাপকৃত SNR (dB)</td>
      <td style="text-align: center;">−15.5</td>
      <td style="text-align: center;">−9.5</td>
      <td style="text-align: center;">−3.5</td>
      <td style="text-align: center;">2.4</td>
      <td style="text-align: center;">8.0</td>
      <td style="text-align: center;">12.7</td>
    </tr>
  </tbody>
</table>

`src/models/augment.py` কেবল `fit` সেটের নির্ধারিত অংশে (`--augment-share 0.5`) `12–24 dB` SNR-এ র‍্যান্ডম নয়েজ, `128 Hz` রেট-ডাউনস্যাম্পলিং ও পোলারিটি ইনভার্সন প্রয়োগ করে; `val` ও `test` সেট অপরিবর্তিত থাকে। রোবাস্টনেস যাচাই কমান্ড: `python -I src/evaluation/noise_robustness.py [--tag aug]`।

### ৬.৩ মডেল ট্রেইনিং, অগমেন্টেশন ও Google Colab পাইপলাইন

- **মাল্টি-টাস্ক ও ক্লাস ওয়েট (`common_data.class_weights()`):** `beat` (`3`-ক্লাস: `N 0.046`, `S 0.585`, `V 0.24`), `beat7` (`7`-ক্লাস `N, L, R, S, V, F, Q`: smoothed inverse-frequency weights), এবং `rhythm` (`6`-ক্লাস `SR, AFIB, AFL, BRADY, TACHY, OTHER`)—এই তিনটি টাস্কেই `train_common_nn.py` ও `train_common_classical.py` (`--task beat|beat7|rhythm`) কাজ করে।
- **ইনপুট অর্ডার ও ব্যাচ জেনারেশন:** TFLite গ্রাফে ইনপুট ক্রম (`rr` পূর্বে, `window` পরে) অনুযায়ী `common_bench.convert` ক্যালিব্রেশন স্যাম্পল সাজিয়ে দেয় এবং সিকোয়েন্স মডেল (`9, 10`) মেমোরি সীমার মধ্যে রাখতে `batches()` জেনারেটর ব্যবহৃত হয়।

```bash
tools/train_common_all.sh --only 6,7,8,9,10,10kd
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r
tools/train_common_all.sh --only 6,7,8,9,10,10kd --augment all --tag aug
tools/train_common_all.sh --only 1,2,3x,3l,4l,4r --augment all --tag aug
python -I src/evaluation/common_report.py
python -I src/evaluation/noise_robustness.py --tag aug
python -I src/evaluation/test_c_by_database.py --tag aug
```

**Google Colab (`notebooks/Train_Common_Colab.ipynb`, ডিফল্ট `TASK = "beat7+rhythm"` — সব ১৩টি মডেল `1-by-1` Drive `live/`-এ সিঙ্ক হয়):**
```bash
tools/colab_bundle.sh                                # code.zip + master_train.npz + master_rhythm.npz + NSTDB (~1.4 GB)
tools/colab_takeback.sh cardio_results_plain.zip     # ডাউনলোডকৃত ফলাফল সমন্বয়, অপ্টিমাইজ ও ল্যাপটপ লেটেন্সি পরিমাপ
```

**মডেল ও মাল্টি-টাস্ক ইউনিট টেস্ট:**
```bash
python tests/test_common_models.py                   # int8 port, RBF নমুনা ও সিকোয়েন্স ব্যাচ (৮টি টেস্ট)
python tests/test_common_tasks.py                    # beat7, rhythm, classical multi-task ও live_analyze টেস্ট
```

### ৬.৪ চার-স্তরের মাল্টি-অ্যারিদমিয়া পাইপলাইন

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">স্তর</th>
      <th style="text-align: left;">লক্ষ্য ক্যাটাগরি / আউটপুট</th>
      <th style="text-align: left;">ব্যবহৃত পদ্ধতি</th>
      <th style="text-align: left;">ইনপুট ও অফলাইন যাচাই উৎস</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>১. Signal Quality Gate (<code>SQI</code>)</strong></td>
      <td style="text-align: left;">Lead-off, ফ্ল্যাট লাইন, স্যাচুরেশন, নয়েজ বর্জন</td>
      <td style="text-align: left;">ডিটারমিনিস্টিক নিয়ম (মডেল-মুক্ত, <code>0 KB</code>)</td>
      <td style="text-align: left;"><code>1–2 s</code> সিগন্যাল; যাচাই: <code>Challenge 2017 ~</code> (<code>9,577</code> বিট) ও <code>nstdb_stress.npz</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>২. Rate Engine ও প্যাটার্ন রুল</strong></td>
      <td style="text-align: left;">Bradycardia (<code>&lt; 60 bpm</code>), Tachycardia (<code>&gt; 100 bpm</code>), HRV এবং <strong><code>VT (&gt;=3 V)</code>, <code>Bigeminy / Couplet</code>, <code>Sinus Pause (RR &gt; 2.0 s)</code>, <code>SVT Run</code></strong></td>
      <td style="text-align: left;"><code>RR</code> ইন্টারভ্যাল, বিট সিকোয়েন্স ও HRV গাণিতিক নিয়ম (<code>0 KB</code>)</td>
      <td style="text-align: left;">ধারাবাহিক বিট ও <code>RR</code> ইন্টারভ্যাল (<code>live_analyze.py</code> ও ফার্মওয়্যার থ্রেশহোল্ড)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>৩. Beat Classifier (<code>beat</code> / <code>beat7</code>)</strong></td>
      <td style="text-align: left;"><code>N, S, V</code> (<code>beat</code>) এবং <code>N, L, R, S, V, F, Q</code> (<code>beat7</code>)</td>
      <td style="text-align: left;">Quantized <code>INT8</code> ও <code>Classical</code> মডেল</td>
      <td style="text-align: left;"><code>360 Hz</code>, <code>360</code>-স্যাম্পল বিট উইন্ডো + <code>4</code> <code>RR</code> ফিচার (<code>master_train.npz</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>৪. Rhythm Classifier (<code>rhythm</code>)</strong></td>
      <td style="text-align: left;"><code>SR</code>, <code>AFIB</code>, <code>AFL</code>, <code>BRADY</code>, <code>TACHY</code>, <code>OTHER</code> (<code>SVT/WPW</code>)</td>
      <td style="text-align: left;"><code>master_rhythm.npz</code>-এ <code>1..10kd</code> মাল্টি-টাস্ক মডেল ও রেকর্ডিং-গড় প্রেডিকশন</td>
      <td style="text-align: left;"><code>360 Hz</code> ব্যালান্সড ২০-বিট ব্লকের <code>360</code>-স্যাম্পল উইন্ডো + <code>4</code> <code>RR</code> / ৫-বিট কনটেক্সট</td>
    </tr>
  </tbody>
</table>

---

## ৭. নতুন ডেটাবেস সংযোজন প্রোটোকল

### ৭.১ কোডবেস পরিবর্তন তালিকা

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">ক্রম</th>
      <th style="text-align: left;">ফাইল</th>
      <th style="text-align: left;">নির্ধারিত সংযোজন</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">০</td>
      <td style="text-align: left;"><code>src/evaluation/mixing_checks.py</code></td>
      <td style="text-align: left;">প্রাক-সংযোজন লিড ও অ্যানোটেশন অবস্থান যাচাই (সেকশন ৭.২)</td>
    </tr>
    <tr>
      <td style="text-align: center;">১</td>
      <td style="text-align: left;"><code>src/config.py</code></td>
      <td style="text-align: left;"><code>DATASET_DIRS</code>-এ কাঁচা ডেটা ডিরেক্টরি</td>
    </tr>
    <tr>
      <td style="text-align: center;">২</td>
      <td style="text-align: left;"><code>src/data/extract_archives.py</code></td>
      <td style="text-align: left;"><code>ARCHIVES</code>-এ <code>.zip</code> ম্যাপিং</td>
    </tr>
    <tr>
      <td style="text-align: center;">৩</td>
      <td style="text-align: left;"><code>src/data/convert_&lt;name&gt;.py</code></td>
      <td style="text-align: left;">ডেটাবেস কনভার্টার স্ক্রিপ্ট</td>
    </tr>
    <tr>
      <td style="text-align: center;">৪</td>
      <td style="text-align: left;"><code>src/data/common.py</code></td>
      <td style="text-align: left;"><code>DATASETS</code>, <code>LEADS</code>, <code>RHYTHM_GROUPS</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">৫</td>
      <td style="text-align: left;"><code>src/data/build_master.py</code></td>
      <td style="text-align: left;"><code>record_splits()</code> এবং <code>meta[&#x27;r_peaks&#x27;]</code></td>
    </tr>
    <tr>
      <td style="text-align: center;">৬</td>
      <td style="text-align: left;"><code>src/data/validate_master.py</code></td>
      <td style="text-align: left;">প্রত্যাশিত রেকর্ড সংখ্যা ও R-peak উৎস</td>
    </tr>
    <tr>
      <td style="text-align: center;">৭</td>
      <td style="text-align: left;"><code>src/data/audit_master.py</code></td>
      <td style="text-align: left;"><code>RAW_FOLDERS</code>, <code>LEAD_NAME</code>, <code>EXPERT_BEATS</code>, লেবেল অডিট</td>
    </tr>
    <tr>
      <td style="text-align: center;">৭-ক</td>
      <td style="text-align: left;"><code>src/data/duplicates.py</code></td>
      <td style="text-align: left;"><code>SIGNAL_FILES</code>-এ সিগন্যাল ফাইল প্যাটার্ন</td>
    </tr>
    <tr>
      <td style="text-align: center;">৮</td>
      <td style="text-align: left;"><code>src/evaluation/cross_dataset_sanity.py</code></td>
      <td style="text-align: left;"><code>SOURCES</code> তালিকায় নাম যুক্ত করা</td>
    </tr>
    <tr>
      <td style="text-align: center;">৯</td>
      <td style="text-align: left;"><code>src/models/common_data.py</code></td>
      <td style="text-align: left;"><code>masks()</code>-এ বিভাজন ম্যাপিং</td>
    </tr>
    <tr>
      <td style="text-align: center;">১০</td>
      <td style="text-align: left;"><code>tests/test_common_format.py</code></td>
      <td style="text-align: left;">নতুন নিয়মের ইউনিট টেস্ট</td>
    </tr>
  </tbody>
</table>

### ৭.২ প্রাক-সংযোজন ছয়টি যাচাই (`mixing_checks.py`)

স্ক্রিপ্ট কমান্ড: `python -I src/evaluation/mixing_checks.py` (আউটপুট: `docs/mixing_checks.json`)।

1. **রোগী ওভারল্যাপ (`svdb` বনাম `mitdb`):** গড় স্বাভাবিক বিট মরফোলজি কোরিলেশনে মধ্যক সর্বোচ্চ মিল `0.58` (সর্বোচ্চ `0.86`) ও ১ম-২য় ব্যবধান `0.04` — ফলে `SVDB` রেকর্ড-ভিত্তিক বিভাজনে নিরাপদ।
2. **লিড পোলারিটি ও অ্যালাইনমেন্ট:** `SVDB ECG1` (`74.7%` পজিটিভ), `SVDB ECG2` (`34.3%`), `INCART II` (`82.7%`), `MIT-BIH MLII` (`97.0%`); তাই `SVDB`-তে `ECG1` নির্বাচিত এবং উল্টো পোলারিটি (`SVDB 20`, `INCART 13`) অগমেন্টেশন দ্বারা সামাল দেওয়া হয়।
3. **অ্যানোটেশন বনাম QRS শীর্ষ:** `MIT-BIH` (`0 ms`), `INCART` (`0 ms`), `SVDB` (`+17 ms` মধ্যক)।
4. **নতুন সিগন্যালে R-peak ডিটেক্টর:** `Challenge 2017 N` (`100%` মধ্যক নিশ্চিতকরণ), `A` (`98.6%`), `CPSC 2018 Normal` (`100%`), `AF` (`97.4%`)।
5. **স্যাম্পলিং রেট শর্টকাট প্রতিরোধ:** `SVDB` (`128 Hz`) থেকে `72%` `S` বিট আসায় `--augment rate` ও `test_c_by_database.py --tag aug` দ্বারা যাচাই।
6. **ডুপ্লিকেট রেকর্ডিং শনাক্তকরণ:** `duplicates.py --only <name>` ও `--verify` দ্বারা চেকসাম যাচাই।

---

## ৮. ত্রুটি নির্ণয় ও সমাধান (Troubleshooting)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">লক্ষণ / এরর মেসেজ</th>
      <th style="text-align: left;">সম্ভাব্য কারণ</th>
      <th style="text-align: left;">প্রতিকার</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>no converted parts for: &lt;name&gt;</code></td>
      <td style="text-align: left;">সংশ্লিষ্ট ডেটাবেসের কনভার্টার চালানো হয়নি</td>
      <td style="text-align: left;"><code>convert_&lt;dataset&gt;.py</code> রান করা</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>non-finite window in &lt;part&gt;</code></td>
      <td style="text-align: left;">রেকর্ডে <code>NaN</code>/<code>Inf</code> মান</td>
      <td style="text-align: left;">কাঁচা ফাইল যাচাই ও <code>--force</code> সহ পুনঃপ্রক্রিয়াকরণ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>unknown dataset &#x27;&lt;name&gt;&#x27;</code></td>
      <td style="text-align: left;"><code>record_splits()</code>-এ শাখা অনুপস্থিত</td>
      <td style="text-align: left;"><code>build_master.py</code>-তে বিভাজন নিয়ম সংযোজন</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>lead &#x27;II&#x27; missing from [...]</code></td>
      <td style="text-align: left;">হেডারে লিডের নাম ভিন্ন</td>
      <td style="text-align: left;"><code>.hea</code> ফাইল পরীক্ষা ও কনভার্টারে সঠিক লিড নাম প্রদান</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>no complete beat window</code></td>
      <td style="text-align: left;">রেকর্ড অতি ক্ষুদ্র বা ত্রুটিপূর্ণ</td>
      <td style="text-align: left;"><code>failures.jsonl</code> পর্যালোচনা</td>
    </tr>
    <tr>
      <td style="text-align: left;">ভ্যালিডেট বা অডিটে <code>FAIL</code></td>
      <td style="text-align: left;">প্রক্রিয়াকৃত ডেটায় অসঙ্গতি</td>
      <td style="text-align: left;">ত্রুটি সংশোধন না করে মডেল ট্রেইনিং স্থগিত রাখা</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Killed</code> (OOM)</td>
      <td style="text-align: left;"><code>validate_master.py</code> (<code>~6.5 GB</code>) চালাকালে RAM স্বল্পতা</td>
      <td style="text-align: left;">ভারী ব্যাকগ্রাউন্ড প্রোগ্রাম বন্ধ রাখা ও কোড-এনকোডেড অ্যাক্সেস বজায় রাখা</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Chapman</code> হেডার <code>list index out of range</code></td>
      <td style="text-align: left;">ত্রুটিপূর্ণ হেডার (<code>JS01052</code>, <code>JS23074</code>)</td>
      <td style="text-align: left;"><code>_read_corrupted_header()</code> অনুযায়ী <code>.mat</code> থেকে সরাসরি পাঠ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>duplicates.py</code>: <code>N group(s) in more than one split</code></td>
      <td style="text-align: left;">পুরোনো নিয়মে নির্মিত মাস্টার</td>
      <td style="text-align: left;"><code>python src/data/build_master.py</code> পুনরায় চালানো</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>V</code> ক্লাস রিকল শূন্যের কাছাকাছি / <code>macro-F1 ~0.4</code></td>
      <td style="text-align: left;"><code>class_weights()</code> বিভ্রাট (<code>V1_COUNTS</code>-এ কমা ত্রুটি)</td>
      <td style="text-align: left;"><code>test_common_format.py</code> চালিয়ে ওয়েট (<code>0.046 / 0.585 / 0.24</code>) যাচাই</td>
    </tr>
  </tbody>
</table>

---

## ৯. অ্যারিদমিয়া ক্যাটাগরি ও কলাম ম্যাপিং

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">ক্যাটাগরি</th>
      <th style="text-align: left;">অবস্থান (কলাম)</th>
      <th style="text-align: left;"><code>master_common.npz</code>-এ বিদ্যমান সংখ্যা</th>
      <th style="text-align: left;">মডেলিং কৌশল</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;">১</td>
      <td style="text-align: left;">Normal (<code>N</code>)</td>
      <td style="text-align: left;"><code>y == &#x27;N&#x27;</code></td>
      <td style="text-align: left;"><code>707,162</code> (<code>406,423</code> beat-level + <code>300,739</code> confirmed-normal)</td>
      <td style="text-align: left;">বিট ক্লাসিফায়ার (<code>N/S/V</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">২</td>
      <td style="text-align: left;">PAC (<code>S</code>)</td>
      <td style="text-align: left;"><code>y == &#x27;S&#x27;</code></td>
      <td style="text-align: left;"><code>16,934</code> (<code>mitdb 2,780</code>, <code>svdb 12,196</code>, <code>incartdb 1,958</code>)</td>
      <td style="text-align: left;">বিট ক্লাসিফায়ার (<code>N/S/V</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">৩</td>
      <td style="text-align: left;">PVC (<code>V</code>)</td>
      <td style="text-align: left;"><code>y == &#x27;V&#x27;</code></td>
      <td style="text-align: left;"><code>37,178</code> (<code>mitdb 7,235</code>, <code>svdb 9,939</code>, <code>incartdb 20,004</code>)</td>
      <td style="text-align: left;">বিট ক্লাসিফায়ার (<code>N/S/V</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;">৪</td>
      <td style="text-align: left;">AFib</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;AFIB&#x27;</code></td>
      <td style="text-align: left;"><code>637,682</code> (<code>afdb 510,030</code> সহ ৭টি ডেটাবেস)</td>
      <td style="text-align: left;">রিদম সিকোয়েন্স / RR মডেল</td>
    </tr>
    <tr>
      <td style="text-align: center;">৫</td>
      <td style="text-align: left;">AFL</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;AFL&#x27;</code></td>
      <td style="text-align: left;"><code>131,709</code> (<code>chapman</code> ও <code>afdb</code> প্রধান)</td>
      <td style="text-align: left;">রিদম সিকোয়েন্স / স্ট্রিপ মডেল</td>
    </tr>
    <tr>
      <td style="text-align: center;">৬</td>
      <td style="text-align: left;">Sinus Bradycardia</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;BRADY&#x27;</code></td>
      <td style="text-align: left;"><code>145,640</code></td>
      <td style="text-align: left;">ফার্মওয়্যার থ্রেশহোল্ড (<code>&lt; 60 bpm</code>) ও যাচাই</td>
    </tr>
    <tr>
      <td style="text-align: center;">৭</td>
      <td style="text-align: left;">Sinus Tachycardia</td>
      <td style="text-align: left;"><code>rhythm_grp == &#x27;TACHY&#x27;</code></td>
      <td style="text-align: left;"><code>161,149</code></td>
      <td style="text-align: left;">ফার্মওয়্যার থ্রেশহোল্ড (<code>&gt; 100 bpm</code>) ও যাচাই</td>
    </tr>
    <tr>
      <td style="text-align: center;">৮</td>
      <td style="text-align: left;">LBBB / RBBB</td>
      <td style="text-align: left;"><code>beat_sym</code> (<code>L</code>/<code>R</code>) ও <code>dx</code></td>
      <td style="text-align: left;">Beat-level <code>18,499</code> (<code>mitdb</code>+<code>incart</code>); Record-level <code>LBBB 1,012</code>, <code>RBBB 3,047</code> রেকর্ড</td>
      <td style="text-align: left;">৩-ক্লাস <code>beat</code> টাস্কে <code>SYMBOL_TO_GROUP</code> (<code>N</code>) অপরিবর্তিত; <strong>৭-ক্লাস <code>beat7</code> টাস্কে</strong> <code>L</code> ও <code>R</code> সরাসরি আলাদা ক্লাস হিসেবে ট্রেইন হয়</td>
    </tr>
  </tbody>
</table>

`beat_sym` ও `dx` থেকে `LBBB`/`RBBB` আলাদাভাবে পাঠ করার নমুনা কোড:

```python
import numpy as np

with np.load("data/processed/master_common.npz", allow_pickle=False) as d:
    dataset = d["dataset"]
    symbol = d["beat_sym_values"][d["beat_sym"]]
    lbbb = (dataset == "mitdb") & (symbol == "L")           # 8,071 beats
    rbbb = (dataset == "mitdb") & (symbol == "R")           # 7,255 beats
    rbbb_incart = (dataset == "incartdb") & (symbol == "R") # 3,173 beats

    dx = d["dx_values"][d["dx"]]
    record_lbbb = (dataset == "ptbxl") & np.isin(dx, ["CLBBB", "CLBBB,SR"]) # 2,543 beats
    record_rbbb = (dataset == "ptbxl") & np.isin(dx, ["CRBBB", "CRBBB,SR"]) # 668 beats
```

---

## ১০. ডেটাসেট ও ফার্মওয়্যার সামঞ্জস্য (Live Deployment Alignment)

### ১০.১ Z-Score বাফার সামঞ্জস্য
ট্রেইনিংয়ে সম্পূর্ণ রেকর্ডের mean/std এবং `CardioEdgeAI.ino` ফার্মওয়্যারে **`10`-সেকেন্ডের রোলিং বাফার** (`kZscoreBufferSec = 10`, `g_hist`) ব্যবহৃত হয়, যা `10`-সেকেন্ডের ক্লিনিক্যাল রেকর্ড (`PTB-XL`, `Chapman`)-এর সাথে সরাসরি সামঞ্জস্যপূর্ণ।

### ১০.২ ব্যান্ড-পাস বনাম ৫০ Hz মেইন্স নয়েজ
ডেটাসেটের ৪র্থ-অর্ডার zero-phase ফিল্টার `50 Hz`-কে `-18.6 dB` অ্যাটেনুয়েট করে, যেখানে ফার্মওয়্যারের প্রাথমিক causal biquad `-5.7 dB` অ্যাটেনুয়েট করত। এজন্য `CardioEdgeAI.ino`-তে `50 Hz` নচ ফিল্টার (`g_notch`) যুক্ত রয়েছে এবং অফলাইন নয়েজ সিমুলেশনে ইফেক্ট যাচাইযোগ্য।

### ১০.৩ ইলেকট্রোড পোলারিটি উল্টে যাওয়ার প্রভাব (`Test A`, INT8)

ইলেকট্রোড (`RA` বনাম `LA`) অদলবদল হলে R-peak ডিটেক্টর স্লোপের পরম মান নেওয়ায় সচল থাকলেও মডেলসমূহের অ্যাকুরেসি উল্লেখযোগ্যভাবে হ্রাস পায়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">মডেল (<code>INT8</code>)</th>
      <th style="text-align: center;">স্বাভাবিক Accuracy</th>
      <th style="text-align: center;">উল্টো Polarity Accuracy</th>
      <th style="text-align: center;">স্বাভাবিক Macro-F1</th>
      <th style="text-align: center;">উল্টো Polarity Macro-F1</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>5</code> — 1D CNN (morphology)</td>
      <td style="text-align: center;">0.908</td>
      <td style="text-align: center;">0.697</td>
      <td style="text-align: center;">0.554</td>
      <td style="text-align: center;">0.561</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>6</code> — Two-branch CNN + RR</td>
      <td style="text-align: center;">0.927</td>
      <td style="text-align: center;">0.795</td>
      <td style="text-align: center;">0.729</td>
      <td style="text-align: center;">0.485</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>7</code> — Depthwise-separable CNN</td>
      <td style="text-align: center;">0.915</td>
      <td style="text-align: center;">0.883</td>
      <td style="text-align: center;">0.538</td>
      <td style="text-align: center;">0.392</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>8</code> — Tiny ResNet</td>
      <td style="text-align: center;">0.944</td>
      <td style="text-align: center;">0.823</td>
      <td style="text-align: center;">0.711</td>
      <td style="text-align: center;">0.490</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>9</code> — CNN + GRU</td>
      <td style="text-align: center;">0.922</td>
      <td style="text-align: center;">0.291</td>
      <td style="text-align: center;">0.706</td>
      <td style="text-align: center;">0.298</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>10</code> — Transformer</td>
      <td style="text-align: center;">0.924</td>
      <td style="text-align: center;">0.684</td>
      <td style="text-align: center;">0.723</td>
      <td style="text-align: center;">0.480</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>10kd</code> — Distilled Student</td>
      <td style="text-align: center;">0.945</td>
      <td style="text-align: center;">0.824</td>
      <td style="text-align: center;">0.704</td>
      <td style="text-align: center;">0.575</td>
    </tr>
  </tbody>
</table>

**সমাধান কৌশল:**
1. **`--augment polarity` ট্রেইনিং:** fit সেটের অর্ধেক বিটের সাইন উল্টে ট্রেইনিং করে পোলারিটি-নিরপেক্ষ মডেল তৈরি।
2. **ফার্মওয়্যার পোলারিটি গার্ড:** ইনফারেন্সের পূর্বে উইন্ডোর সর্বোচ্চ deflection ঋণাত্মক হলে সিগন্যাল উল্টে দেওয়া (সাথে ইলেকট্রোড `RA / LA / RL` সঠিকভাবে স্থাপন)।
