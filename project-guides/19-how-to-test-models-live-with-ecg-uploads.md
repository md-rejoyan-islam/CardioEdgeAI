# প্রশিক্ষিত মডেল দিয়ে ওয়েবসাইটে লাইভ ECG ফাইল টেস্টিং নির্দেশিকা

*প্রশিক্ষিত ও অপ্টিমাইজ করা মডেল (`models/trained_models/`, `models/rhythm_models/` ও `models/optimized_models/`) ব্যবহার করে ওয়েবসাইটে ([website/index.html](../website/index.html)) সরাসরি ECG ফাইল আপলোড করে ৩-লেয়ার লাইভ সিগন্যাল বিশ্লেষণ (**Beat** `beat`/`beat7` + **6-Class Rhythm** + **Pattern Rules**), সব মডেলের স্বয়ংক্রিয় তুলনা (`float32` বনাম `INT8`) এবং প্রিন্টযোগ্য / PNG রিপোর্ট ডাউনলোডের পূর্ণাঙ্গ কারিগরি নির্দেশিকা।*

---

## ১. সামগ্রিক প্রক্রিয়া

`./tools/launch_web.sh` → `http://localhost:8080/index.html` → `ECG ফাইল আপলোড` → `POST /api/analyze (360 Hz রিস্যাম্পল + 0.5–40 Hz ব্যান্ডপাস + R-Peak + 3-Layer: Beat + Rhythm + Pattern Rules)` → `লাইভ ওয়েভফর্ম, Beat/Rhythm/Pattern ফলাফল, সব মডেলের float32 vs INT8 তুলনা ও প্রিন্ট/PNG ডাউনলোড`

---

## ২. ওয়েব সার্ভার চালু ও টেস্ট করার ধাপসমূহ

### ধাপ ১: লাইভ ইনফারেন্স সার্ভার চালু করা
প্রজেক্টের রুট ডিরেক্টরি থেকে নিচের কমান্ডটি নির্বাহ করুন:

```bash
cd CardioEdgeAI
./tools/launch_web.sh
```

এই কমান্ডটি প্রথমে `optimize_models.py` ও `export_web_models.py` দিয়ে ওয়েবসাইটের মডেল ডেটা হালনাগাদ করে এবং এরপর [tools/web_server.py](../tools/web_server.py) চালু করে (`GET /api/models`, `POST /api/analyze`)।

ব্রাউজারে ওপেন করুন:
- **লাইভ ECG ফাইল অ্যানালাইজার ও রিপোর্ট পেজ:** `http://localhost:8080/index.html`
- **প্রশিক্ষিত ও অপ্টিমাইজড মডেল বেঞ্চমার্ক (৩-ট্যাব ল্যাব):** `http://localhost:8080/models.html`

> **গুরুত্বপূর্ণ:** ফাইল ম্যানেজার থেকে সরাসরি `file:///.../website/index.html` খুললে ব্রাউজার Python ব্যাকএন্ড `/api/analyze` পাবে না। লাইভ ফাইল ইনফারেন্সের জন্য অবশ্যই `./tools/launch_web.sh` দিয়ে সার্ভার চালু করে `http://localhost:8080/index.html` ব্যবহার করতে হবে।

---

### ধাপ ২: ফাইল আপলোড ও ৩-লেয়ার অ্যানালাইসিস

[website/index.html](../website/index.html)-এর **Upload ECG recording** প্যানেলে সরাসরি ECG ফাইল আপলোড করুন (নমুনা নির্বাচনের কোনো অতিরিক্ত ধাপ ছাড়াই এবং কোনোধরনের মডেল বাছাই ছাড়াই প্রতিটি প্রশিক্ষিত মডেল একযোগে চালানো হয়):

1. **ফাইল নির্বাচন (`Dropzone` বা `browse files`):**
   - **WFDB ফাইলের ক্ষেত্রে:** একসাথে `.dat` ও `.hea` (অথবা `.mat` ও `.hea`) **দুটি ফাইলই একসাথে** (`Ctrl + Click`) সিলেক্ট করে আপলোড করুন অথবা একটি `.zip` ফাইলের ভেতরে দিন।
   - **একক ফাইলের ক্ষেত্রে:** `.csv`, `.txt`, `.edf`, `.wav`, বা `.mat` একটি ফাইলই যথেষ্ট। *(দ্রষ্টব্য: `.scp` / `.ecg` বাইনারি দিলে সার্ভার `CSV` বা `WFDB`-তে রূপান্তর করে আপলোডের নির্দেশনা দেয়।)*
2. **Recording info (ঐচ্ছিক):**
   - `Patient ID`, `Age`, `Sex` এবং প্রয়োজনে `Sample rate Fs (Hz)` (`auto` ডিফল্ট — `.hea`, `.edf`, `.wav` বা ২-কলাম CSV-তে স্বয়ংক্রিয়ভাবে নির্ণীত হয়)।
3. **Analyze ECG (All Models) →** এবং **↺ Reset:**
   - **Analyze ECG (All Models) →** বাটনে ক্লিক করলে সার্ভার ডিস্কে থাকা **সবগুলো প্রশিক্ষিত মডেল (`models/trained_models/` ও `models/rhythm_models/`)** চালিয়ে ৩টি স্তরে বিশ্লেষণ দেখায়:
     - **Beat Layer:** `beat` (`N, S, V`) এবং/অথবা `beat7` (`N, L [LBBB], R [RBBB], S, V, F, Q`)
     - **Rhythm Layer (`6` শ্রেণি):** `SR, AFIB, AFL, BRADY, TACHY, OTHER` (রেকর্ডিংয়ের সব বিটের গড় প্রেডিকশন)
     - **Pattern Rules (`0 KB` ML):** `Ventricular Tachycardia (VT)` (`3+` পরপর `V`), `Bigeminy / Couplet` (`N-V-N-V` বা `2+` পরপর `V`), `Sinus Pause / Arrest` (`RR > 2.0 s`), এবং `PAC Run / SVT Trigger` (`3+` পরপর `S`)
   - একই সাথে প্রতিটি মডেলের **`Unoptimized (float32)` বনাম `Optimized (INT8)`** ফলাফল, `Macro`/`Per-Class` বিট বণ্টন, কনফিডেন্স, `ms/beat`, সাইজ (`KB`) ও `f32 vs INT8 Match %` প্রদর্শিত হয়।
   - **↺ Reset** (বা **↺ New analysis**) বাটনে ক্লিক করে যেকোনো সময় পূর্বের ফলাফল পরিষ্কার করা যায় (এবং বেঞ্চমার্ক তুলনার জন্য ৩-ট্যাব `models.html` পেজ নির্ধারিত রয়েছে)।
4. **Signal & beats** ও **Analysis report** সেকশনে পূর্ণ ওয়েভফর্ম দেখে রিপোর্ট সংরক্ষণ করতে **🖨 ECG printout report** → **⬇ Download PNG** অথবা **🖨 Print** ব্যবহার করুন।

---

## ৩. অনুমোদিত ফাইল ফরম্যাট (Accepted File Formats) ও ডেটার গঠন

সার্ভারের [live_analyze.py](../src/evaluation/live_analyze.py) নিচের ফরম্যাট ও নিয়ম অনুযায়ী আপলোড করা ফাইল পার্স করে:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ফরম্যাট</th>
      <th style="text-align: left;">কীভাবে আপলোড করবেন</th>
      <th style="text-align: left;">ফাইলের ভেতরের ডেটা গঠন ও স্যাম্পল রেট (Fs) নিয়ম</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>WFDB (<code>.dat + .hea</code>)</strong></td>
      <td style="text-align: left;"><code>.dat</code> ও <code>.hea</code> একসাথে সিলেক্ট (বা <code>.zip</code>)</td>
      <td style="text-align: left;">স্ট্যান্ডার্ড PhysioNet বাইনারি সিগন্যাল ও হেডার। হেডার থেকে অটোমেটিক <code>Fs</code> নেয় এবং লিড হিসেবে প্রথমে <code>MLII</code>, এরপর <code>II</code> / <code>ML2</code> / <code>ECG</code> / <code>V5</code> অথবা চ্যানেল <code>0</code> নেয়।</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>WFDB-MAT (<code>.mat + .hea</code>)</strong></td>
      <td style="text-align: left;"><code>.mat</code> ও <code>.hea</code> একসাথে সিলেক্ট (বা <code>.zip</code>)</td>
      <td style="text-align: left;">CPSC 2018, Chapman, Challenge 2017 ইত্যাদি রেকর্ডের জন্য। <code>.hea</code> থাকায় সঠিক <code>300 Hz</code> বা <code>500 Hz</code> এবং লিড স্কেল অটোমেটিক পায়।</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Standalone <code>.mat</code></strong></td>
      <td style="text-align: left;">একটি <code>.mat</code> ফাইল</td>
      <td style="text-align: left;">MATLAB স্ট্রাক্ট (<code>ECG.data</code>) বা 1D/2D নিউমেরিক অ্যারে (দৈর্ঘ্য <code>&gt;= 100</code>)। 12-lead অ্যারে হলে <code>Lead II</code> ও <code>500 Hz</code> ধরে নেয়; ভিন্ন রেট হলে UI-তে <code>Fs (Hz)</code> দিন।</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.csv</code> / <code>.txt</code></strong></td>
      <td style="text-align: left;">একটি <code>.csv</code> বা <code>.txt</code> ফাইল</td>
      <td style="text-align: left;">• <strong>২ কলাম (<code>time_s, mV</code>):</strong> কমা, সেমিকোলন, ট্যাব বা স্পেস-সেপারেটেড (টেক্সট হেডার স্কিপ করে); সময় কলাম (সেকেন্ড) থেকে <code>Fs</code> বের হয়।<br>• <strong>১ কলাম (শুধু mV) বা স্যাম্পল ইনডেক্স:</strong> UI-এর <code>Fs (Hz)</code> বক্সে রেট না দিলে ডিফল্ট <code>360 Hz</code> ধরে নেয়।</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.edf</code> (European Data Format)</strong></td>
      <td style="text-align: left;">একটি <code>.edf</code> ফাইল</td>
      <td style="text-align: left;">স্ট্যান্ডার্ড EDF/EDF+ বাইনারি; হেডার থেকে <code>Fs</code> ও ক্যালিব্রেশন (<code>phys_min/max</code>) পড়ে নেয় (<code>µV</code> হলে অটোমেটিক <code>mV</code>-এ কনভার্ট করে)।</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.wav</code></strong></td>
      <td style="text-align: left;">একটি <code>.wav</code> ফাইল</td>
      <td style="text-align: left;">সিঙ্গেল/মাল্টি-চ্যানেল PCM অডিও; চ্যানেল <code>0</code> ও ফাইল হেডারের স্যাম্পলিং রেট ব্যবহার হয়।</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.zip</code></strong></td>
      <td style="text-align: left;">একটি <code>.zip</code> আর্কাইভ</td>
      <td style="text-align: left;">ভেতরে উপরের যেকোনো ফরম্যাট বা <code>.dat/.mat + .hea</code> পেয়ার থাকতে পারবে (ফোল্ডার নেস্টেড হলেও ফাইলনাম অনুযায়ী খুঁজে নেয়)।</td>
    </tr>
  </tbody>
</table>

### আপলোড ডেটার ন্যূনতম শর্ত
- রেকর্ডিংয়ের দৈর্ঘ্য কমপক্ষে **`1.5` সেকেন্ড** হতে হবে এবং সিগন্যালে কমপক্ষে **`2`টি R-peak** ও একটি পূর্ণ বিট উইন্ডো (`R-0.4s` থেকে `R+0.6s`, অর্থাৎ `360` স্যাম্পল @ `360 Hz`) থাকতে হবে।
- আপলোড ফাইলের আকার সীমা `128 MB` পর্যন্ত।
- প্রসেসিংয়ের সময় সার্ভার স্বয়ংক্রিয়ভাবে সিগন্যালকে `360 Hz`-এ রিস্যাম্পল, `0.5–40 Hz` ব্যান্ডপাস ফিল্টার এবং ফুল-রেকর্ডিং Z-score নরমালাইজ করে—তাই কাঁচা ভোল্টেজ (`mV` বা `µV`) সরাসরি দেওয়া যায়।

---

## ৪. ৯টি ডেটাসেটের যেকোনো ডেটা আপলোড করলেই কি কাজ করবে?

**হ্যাঁ—৯টি ডেটাসেটের সবগুলোর ECG রেকর্ডিংই লাইভ টেস্টে কাজ করে** (প্রতিটি ডেটাসেট থেকে বাস্তব ফাইল দিয়ে যাচাই করা হয়েছে), তবে কোথায় কোন ফাইল আপলোড করতে হবে এবং ২টি স্বাভাবিক ব্যতিক্রম নিচের টেবিলে দেওয়া হলো:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">ডেটাসেট ও ফোল্ডার</th>
      <th style="text-align: left;">যে ফাইল একসাথে আপলোড করবেন</th>
      <th style="text-align: left;">কাজ করার অবস্থা ও যাচাইকৃত উদাহরণ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>1</strong></td>
      <td style="text-align: left;"><strong>MIT-BIH Arrhythmia</strong><br><code>data/raw/mitdb/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>360 Hz, MLII</code>) — যেমন <code>100</code> (NSR) বা <code>200</code> (PVC)।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>2</strong></td>
      <td style="text-align: left;"><strong>PTB-XL</strong><br><code>data/raw/ptbxl/records100/</code> বা <code>records500/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>100 / 500 Hz</code>, 12-lead থেকে <code>Lead II</code>) — যেমন <code>08037_hr</code>।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>3</strong></td>
      <td style="text-align: left;"><strong>MIT-BIH AFDB</strong><br><code>data/raw/afdb/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>কাজ করে</strong> (<code>250 Hz, ECG1</code>, যেমন <code>04015</code>)। <em>দ্রষ্টব্য: মূল PhysioNet আর্কাইভে <code>00735</code> ও <code>03665</code> রেকর্ডের <code>.dat</code> ফাইল নেই; বাকি সব <code>.dat</code> রেকর্ডে কাজ করে।</em></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>4</strong></td>
      <td style="text-align: left;"><strong>Chapman-Shaoxing</strong><br><code>data/raw/chapman/WFDBRecords/...</code></td>
      <td style="text-align: left;"><code>JS*.mat</code> + <code>JS*.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>500 Hz, Lead II</code>) — যেমন <code>JS00001</code>।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>5</strong></td>
      <td style="text-align: left;"><strong>SVDB (Supraventricular)</strong><br><code>data/raw/svdb/</code></td>
      <td style="text-align: left;"><code>&lt;id&gt;.dat</code> + <code>&lt;id&gt;.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>128 Hz → 360 Hz</code>) — যেমন <code>800</code>।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>6</strong></td>
      <td style="text-align: left;"><strong>INCART (St. Petersburg)</strong><br><code>data/raw/incartdb/</code></td>
      <td style="text-align: left;"><code>I*.dat</code> + <code>I*.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>257 Hz, Lead II</code>) — যেমন <code>I01</code>।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>7</strong></td>
      <td style="text-align: left;"><strong>CPSC 2018</strong><br><code>data/raw/cpsc2018/Training_WFDB/</code></td>
      <td style="text-align: left;"><code>A*.mat</code> + <code>A*.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>500 Hz, Lead II</code>) — যেমন <code>A0001</code>।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>8</strong></td>
      <td style="text-align: left;"><strong>PhysioNet Challenge 2017</strong><br><code>data/raw/challenge2017/training2017/</code></td>
      <td style="text-align: left;"><code>A*.mat</code> + <code>A*.hea</code></td>
      <td style="text-align: left;"><strong>সম্পূর্ণ কাজ করে</strong> (<code>300 Hz, ECG</code>) — যেমন <code>A00001</code>। <em>(শুধু <code>.mat</code> একা দিলে UI-তে <code>Fs = 300</code> লিখে দিন।)</em></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>9</strong></td>
      <td style="text-align: left;"><strong>NSTDB (Noise Stress Test)</strong><br><code>data/raw/nstdb/</code></td>
      <td style="text-align: left;"><code>118e*.dat/.hea</code> বা <code>119e*.dat/.hea</code></td>
      <td style="text-align: left;"><strong>নয়েজি ECG রেকর্ডিংয়ে কাজ করে</strong> (<code>360 Hz, MLII</code>, যেমন <code>118e00</code>)। <em>ব্যতিক্রম: <code>bw</code>, <code>em</code>, <code>ma</code> ফাইলগুলো শুধু বিশুদ্ধ নয়েজ (ECG বিট নেই)—তাই সেগুলোতে হার্টবিট রিপোর্ট হবে না।</em></td>
    </tr>
  </tbody>
</table>

---

## ৫. টার্মিনাল (CLI) থেকে ফাইল ও অটোমেটেড টেস্ট

ওয়েব ব্রাউজার ছাড়া সরাসরি কমান্ড-লাইন থেকে কোনো `.csv`/`.txt`/`.wav` ফাইল টেস্ট করতে চাইলে:

```bash
.venv/bin/python -I src/data/cardiotouch.py --file path/to/recording.csv
```

*(একই স্ক্রিপ্ট এখন `models/optimized_models/` বা `models/trained_models/`-এর সর্বশেষ INT8 মডেল লোড করে।)*

পুরো লাইভ ইনফারেন্স ও ওয়াচ-ফোল্ডার পাইপলাইন একসাথে যাচাই করতে:

```bash
.venv/bin/python -I tests/test_live_pipeline.py
```
