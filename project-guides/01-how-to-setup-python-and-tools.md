# প্রজেক্ট এনভায়রনমেন্ট, ডিপেন্ডেন্সি ও সফটওয়্যার সেটআপ নির্দেশিকা

*নতুন কম্পিউটার বা ল্যাপটপে `CardioEdgeAI` (সহ `website/`) চালানোর জন্য প্রয়োজনীয় সিস্টেম রিকোয়ারমেন্টস, Python ভার্চুয়াল এনভায়রনমেন্ট (`.venv`), `requirements.txt` প্যাকেজসমূহ, C++/TFLM বিল্ড টুলস, লোকাল ওয়েব সার্ভার এবং `ESP32-S3` ফার্মওয়্যার টুলচেইন (Arduino IDE অথবা PlatformIO / `arduino-cli`) সেটআপের পূর্ণাঙ্গ নির্দেশিকা।*

---

## ১. সিস্টেম ও হার্ডওয়্যার পূর্বশর্ত (System Prerequisites)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">উপাদান</th>
      <th style="text-align: left;">প্রয়োজনীয় মান / সংস্করণ</th>
      <th style="text-align: left;">ব্যবহারিক উদ্দেশ্য</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>অপারেটিং সিস্টেম</strong></td>
      <td style="text-align: left;">Linux (Ubuntu / Debian ভিত্তিক সুপারিশকৃত; বর্তমান এনভায়রনমেন্ট Linux)</td>
      <td style="text-align: left;"><code>tools/*.sh</code> ব্যাশ স্ক্রিপ্ট, TFLM Makefile বিল্ড ও সিরিয়াল পোর্ট পরিচালনা</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Python</strong></td>
      <td style="text-align: left;"><strong><code>Python 3.14+</code></strong> (বর্তমান <code>.venv</code>-এ <code>3.14.4</code>) অথবা <code>requirements.txt</code> অনুযায়ী TensorFlow সাপোর্টেড সংস্করণ</td>
      <td style="text-align: left;">ডেটা কনভার্শন, মডেল ট্রেইনিং, <code>INT8</code> কোয়ান্টাইজেশন ও ওয়েব এক্সপোর্ট</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>সিস্টেম RAM ও ডিস্ক স্পেস</strong></td>
      <td style="text-align: left;">ন্যূনতম <code>10–16 GB RAM</code> ও <code>~35+ GB</code> ফ্রি ডিস্ক স্পেস</td>
      <td style="text-align: left;">৯টি কাঁচা ডেটাসেট, <code>master_common.npz</code> (<code>2.7 GB</code>) ও <code>validate_master.py</code> (পিক <code>~6.5 GB</code> RAM) পরিচালনা</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>C/C++ ও বিল্ড টুলস</strong></td>
      <td style="text-align: left;"><code>git</code>, <code>g++</code> (C++17), <code>make</code>, <code>zip</code>, <code>unzip</code></td>
      <td style="text-align: left;"><code>tools/tflm_build.sh</code>, <code>tools/ino_syntax_check.sh</code> এবং Colab বান্ডেল (<code>colab_bundle.sh</code>) চালানো</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>ডাউনলোড টুলস (ঐচ্ছিক)</strong></td>
      <td style="text-align: left;"><code>aws</code> CLI, <code>huggingface_hub</code> (<code>pip</code>)</td>
      <td style="text-align: left;">PhysioNet S3 ও Hugging Face মিরর থেকে কাঁচা ECG ডেটাসেট সংগ্রহ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>ক্লাউড GPU (ঐচ্ছিক)</strong></td>
      <td style="text-align: left;">Google Colab (<code>T4 GPU</code>) ও Google Drive (<code>~2 GB+</code> ফ্রি স্পেস)</td>
      <td style="text-align: left;">ল্যাপটপের বদলে দ্রুত Neural ও Classical মডেল ট্রেইনিং</td>
    </tr>
  </tbody>
</table>

---

## ২. প্রজেক্ট ডিরেক্টরি কাঠামো (Workspace Layout)

প্রজেক্টের মূল ডিরেক্টরি কাঠামো (`launch_web.sh` ও `export_web_models.py` উভয়েই `website/` ফোল্ডার ব্যবহার করে):

```text
CardioEdgeAI/
├── project-guides/    # 00–19 নম্বরের ধাপভিত্তিক কারিগরি README ও গাইড নির্দেশিকা
├── data/              # raw/ (৯ ডেটাসেট), processed/ (master_common.npz, master_rhythm.npz, nstdb_*.npz) ও .cache/colab/
├── src/               # ডেটা কনভার্টার, ফিচার, মডেল আর্কিটেকচার (beat/beat7/rhythm) ও মূল্যায়ন স্ক্রিপ্ট
├── tools/             # অটোমেশন স্ক্রিপ্ট (colab_bundle, optimize_models, launch_web, web_server, tflm_build)
├── deploy/            # esp32/CardioEdgeAI/ (ফার্মওয়্যার) ও tflite/ (export_model_header.py)
├── models/            # trained_models/ (beat/beat7*), rhythm_models/ (rhythm) এবং optimized_models/ (.tflite, _model.h, রিপোর্ট)
├── tests/             # ইউনিট ও এন্ড-টু-এন্ড টেস্ট (test_common_format/models/tasks, test_live_pipeline)
├── docs/              # common_results/ (tflm/filters.json), কারিগরি নথি (.docx) ও ডায়াগ্রাম
├── website/           # লাইভ ECG ফাইল অ্যানালাইজার (index.html) ও ৩-ট্যাব মডেল ল্যাব (models.html)
└── requirements.txt   # পিন করা Python প্যাকেজ তালিকা
```

---

## ৩. Python ভার্চুয়াল এনভায়রনমেন্ট ও `requirements.txt` সেটআপ

### ৩.১ মূল প্যাকেজ ইনস্টলেশন (`CardioEdgeAI/.venv`)

প্রজেক্টের মূল রুট থেকে ভার্চুয়াল এনভায়রনমেন্ট তৈরি করে [`requirements.txt`](../requirements.txt) ইনস্টল করতে হয়:

```bash
cd CardioEdgeAI   # প্রজেক্ট রুট ডিরেক্টরি (যেখানে repo ক্লোন করা আছে)

# ১. ভার্চুয়াল এনভায়রনমেন্ট তৈরি ও সক্রিয় করা
python3 -m venv .venv
source .venv/bin/activate

# ২. pip আপগ্রেড ও পিন করা ডিপেন্ডেন্সি ইনস্টল
pip install --upgrade pip
pip install -r requirements.txt
```

### ৩.২ `requirements.txt`-এ পিন করা মূল লাইব্রেরিসমূহ

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">প্যাকেজ ও সংস্করণ</th>
      <th style="text-align: left;">প্রজেক্টে ভূমিকা</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>numpy==2.5.2</code> · <code>pandas==2.3.3</code></td>
      <td style="text-align: left;"><code>.npz</code> ম্যাট্রিক্স পরিচালনা, মেমোরি-ম্যাপ লোডিং ও CSV মেটাডেটা বিশ্লেষণ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>scipy==1.18.1</code></td>
      <td style="text-align: left;"><code>resample_poly</code> রিস্যাম্পলিং ও Butterworth <code>0.5–40 Hz</code> ব্যান্ড-পাস ফিল্টারিং</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>wfdb==4.3.1</code></td>
      <td style="text-align: left;">PhysioNet-এর <code>.hea</code>, <code>.dat</code>, <code>.mat</code>, <code>.atr</code> এবং <code>.qrs</code> ফাইল পঠন</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>neurokit2==0.2.13</code></td>
      <td style="text-align: left;">অ্যানোটেশনবিহীন ডেটাবেসে R-peak শনাক্তকরণ (<code>khamis2016</code>, <code>neurokit</code>, <code>pantompkins1985</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>tensorflow==2.22.0rc0</code></td>
      <td style="text-align: left;">Neural মডেল (<code>5–10kd</code>) ট্রেইনিং, <code>Full-INT8</code> কোয়ান্টাইজেশন ও TFLite বেঞ্চমার্কিং</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>scikit-learn==1.9.1</code></td>
      <td style="text-align: left;">Classical মডেল (<code>1</code> LogReg, <code>2</code> RF, <code>4l/4r</code> SVM) ও স্কোরিং মেট্রিক্স</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>matplotlib==3.11.1</code></td>
      <td style="text-align: left;">ওয়েভফর্ম ভিজ্যুয়ালাইজেশন ও কনফিউশন ম্যাট্রিক্স/রেসপন্স প্লট</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>pyserial==3.5</code> · <code>jupyterlab</code></td>
      <td style="text-align: left;">ESP32 সিরিয়াল মনিটর (<code>miniterm</code>), <code>CardioTouch 3000</code> RS-232 ক্যাপচার (<code>tools/serial_capture.py</code>) ও নোটবুক পরিচালনা</td>
    </tr>
  </tbody>
</table>

### ৩.৩ অতিরিক্ত Classical ML প্যাকেজ (`requirements.txt`-এর বাইরে)

`XGBoost` (`3x`) ও `LightGBM` (`3l`) মডেল চালানো ও অপ্টিমাইজেশন স্ক্রিপ্টের জন্য `.venv`-এ নিচের প্যাকেজ দুটি আলাদাভাবে ইনস্টল থাকা প্রয়োজন:

```bash
.venv/bin/pip install xgboost lightgbm
```

*(বর্তমান যাচাইকৃত সংস্করণ: `xgboost==3.4.1`, `lightgbm==4.7.0`, `joblib==1.6.0`।)*

---

## ৪. TFLite Micro (C++) ও সিস্টেম টুলস সেটআপ

### ৪.১ সিস্টেম কম্পাইলার ও আর্কাইভ প্যাকেজ (Ubuntu / Debian)

```bash
sudo apt update
sudo apt install -y build-essential git zip unzip python3-venv python3-dev
```

### ৪.২ TFLite Micro (TFLM) লোকাল বিল্ড (Arena ও C++ সিনট্যাক্স চেকের জন্য)

হার্ডওয়্যারে আপলোডের আগেই মডেলটির প্রকৃত TFLM RAM Arena (`tflm_arena.py`) ও স্কেচের C++ কম্পাইলেশন (`ino_syntax_check.sh`) যাচাই করতে একবার নিচের স্ক্রিপ্টটি চালাতে হয় (এটি `data/.cache/scratch/tflm/src/`-এ TFLite Micro ক্লোন ও বিল্ড করে):

```bash
cd CardioEdgeAI
./tools/tflm_build.sh
```

### ৪.৩ শেল স্ক্রিপ্ট এক্সিকিউশন অনুমতি

```bash
chmod +x tools/*.sh
```

---

## ৫. ESP32-S3 ফার্মওয়্যার টুলচেইন সেটআপ (Arduino IDE অথবা VS Code / CLI বিকল্প)

[`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino) কম্পাইল ও বোর্ডে আপলোড করার জন্য নিচের যেকোনো একটি পরিবেশ ব্যবহার করা যায়:

### ৫.১ বিকল্প ক — Arduino IDE 2.x (স্ট্যান্ডার্ড GUI)
1. **Arduino IDE 2.x** ইনস্টল করা।
2. **ESP32 Board Support:** `Tools → Board → Boards Manager...` → **`esp32` by Espressif Systems** ইনস্টল করা (`ESP32S3 Dev Module` সমর্থনের জন্য)।
3. **TFLite Micro লাইব্রেরি:** `Sketch → Include Library → Manage Libraries...` → **`TensorFlowLite_ESP32`** ইনস্টল করা।

### ৫.২ বিকল্প খ — PlatformIO (VS Code Extension, Arduino IDE ছাড়াই)
আলাদা Arduino IDE ইনস্টল না করে সরাসরি VS Code-এর ভেতরেই কোড এডিট, বিল্ড, আপলোড ও সিরিয়াল মনিটর চালানোর জন্য:
1. VS Code-এর Extensions মার্কেটপ্লেস থেকে **PlatformIO IDE** ইনস্টল করা (অথবা CLI: `pip install platformio`)।
2. বোর্ড প্ল্যাটফর্ম `espressif32`, `framework = arduino`, এবং লাইব্রেরি `TensorFlowLite_ESP32` ব্যবহার করে সরাসরি বিল্ড ও আপলোড (`pio run -t upload`) করা।

### ৫.৩ বিকল্প গ — `arduino-cli` অথবা `ESP-IDF`
- **`arduino-cli` (হালকা টার্মিনাল টুল):** GUI ছাড়াই সরাসরি টার্মিনাল থেকে `.ino` স্কেচ কম্পাইল (`esp32:esp32:esp32s3`) ও আপলোড করা যায়।
- **`ESP-IDF` (Espressif অফিশিয়াল SDK):** `.ino` স্কেচকে Pure C/C++-এ (`CMakeLists.txt` + `main.cpp`) পোর্ট করে `ESP32-S3`-এর AI Vector (SIMD) ও `FreeRTOS` পূর্ণ ক্ষমতায় ব্যবহার করা যায়।

### ৫.৪ Linux সিরিয়াল পোর্ট অনুমতি ও মনিটর
```bash
sudo usermod -aG dialout "$USER"
```
*(কমান্ডটির পর একবার লগ-আউট/লগ-ইন করলে `/dev/ttyUSB*` বা `/dev/ttyACM*` পোর্টে অনুমতি সক্রিয় হয়। সিরিয়াল আউটপুট পড়ার জন্য `.venv`-এ `pyserial==3.5` ও [`tools/serial_capture.py`](../tools/serial_capture.py) ইতিমধ্যেই অন্তর্ভুক্ত রয়েছে।)*

---

## ৬. লোকাল ওয়েব ড্যাশবোর্ড (`website/`) সেটআপ

ওয়েব ড্যাশবোর্ডের জন্য আলাদা Node.js বা npm ডিপেন্ডেন্সি প্রয়োজন হয় না; এটি স্ট্যাটিক HTML/CSS/JS এবং প্রজেক্টের নিজস্ব Python অ্যানালাইজার সার্ভারে ([`tools/web_server.py`](../tools/web_server.py), যা `POST /api/analyze` দিয়ে রিয়েল-টাইম ফাইল আপলোড ও ৩-লেয়ার ইনফারেন্স চালায়) চলে:

```bash
cd CardioEdgeAI
./tools/launch_web.sh
```

সার্ভার চালু হলে ব্রাউজারে `http://localhost:8080/index.html` (বাস্তব ECG ফাইল আপলোড, ৩-লেয়ার অ্যারিদমিয়া বিশ্লেষণ ও রিপোর্ট ডাউনলোড) এবং `http://localhost:8080/models.html` (৩-ট্যাব মডেল বেঞ্চমার্ক, অপ্টিমাইজেশন ও তুলনা) খোলা যায়।

---

## ৭. এনভায়রনমেন্ট যাচাই (Smoke Verification)

সবকিছু সঠিকভাবে সেটআপ হয়েছে কি না তা যাচাই করতে রিপোজিটরি রুট থেকে নিচের পরীক্ষাগুলো চালানো যায়:

```bash
cd CardioEdgeAI

# ১. কোর Python ও ML লাইব্রেরি যাচাই
.venv/bin/python -c "import numpy, scipy, pandas, sklearn, tensorflow, wfdb, neurokit2, xgboost, lightgbm; print('ENV OK')"

# ২. ডেটাসেট ছাড়াই ইউনিট টেস্ট (Common Format + Models + Multi-Task beat7/rhythm)
.venv/bin/python tests/test_common_format.py
.venv/bin/python tests/test_common_models.py
.venv/bin/python tests/test_common_tasks.py
```
