# CardioEdgeAI — সম্পূর্ণ প্রজেক্ট ওয়ার্কফ্লো (End-to-End Flowchart & Steps)

*হার্ডওয়্যার ও সেন্সর নির্বাচন থেকে শুরু করে ৯টি ডেটাসেট প্রসেসিং (`beat`, `beat7`, `rhythm`), ১৩টি মডেলের মাল্টি-টাস্ক ট্রেইনিং, MCU অপ্টিমাইজেশন (`TFLM Arena <= 48 KB`), ওয়েব ড্যাশবোর্ডে লাইভ ECG ফাইল আপলোড ও ৩-লেয়ার অ্যারিদমিয়া টেস্ট, পূর্ণাঙ্গ ESP32-S3 ফার্মওয়্যার (`Beat + Rhythm + SQI + Rate + Pattern Rules + OLED/Wi-Fi`) এবং চূড়ান্ত হার্ডওয়্যার/ল্যাব ভ্যালিডেশন পর্যন্ত সম্পূর্ণ প্রজেক্টের ধাপভিত্তিক প্রক্রিয়া।*

---

## ১. প্রজেক্টের সম্পূর্ণ ফ্লোচার্ট (End-to-End Flowchart)

```mermaid
flowchart TD
    S1["1. Single-Lead ECG Sensor নির্বাচন (AD8232 অথবা MAX30003)"] --> S2["2. MCU, ডিসপ্লে ও পাওয়ার সার্কিট (ESP32-S3 + Battery, Fixed 5V/3.3V, OLED)"]
    S2 --> S3["3. ৯টি Raw ECG ডেটাসেট সংগ্রহ (MITDB, PTB-XL, AFDB, Chapman, SVDB, INCART, CPSC2018, CinC2017, NSTDB)"]
    S3 --> S4["4. Common Format ও Multi-Task ডেটা (360 Hz, 0.5-40 Hz -> master_common.npz [beat/beat7], master_rhythm.npz [rhythm], NSTDB)"]
    S4 --> S5["5. মডেল ট্রেইনিং (১৩টি মডেল: ৭ Neural + ৬ Classical/Benchmark · Plain/Aug -> Laptop / Colab 1-by-1 Save)"]
    S5 --> S6["6. প্রাথমিক পারফরম্যান্স ও বেঞ্চমার্ক যাচাই (Tests A-D Macro-F1, Per-Class F1, Before vs After)"]
    S6 --> S7["7. MCU Optimization ও Arena চেক (Full-INT8 .tflite, C-Port, _model.h, TFLM Arena <= 48 KB)"]
    S7 --> S8["8. ওয়েব ড্যাশবোর্ড ও লাইভ ECG আপলোড টেস্ট (৩-ট্যাব মডেল ল্যাব + ৩-লেয়ার Beat/Rhythm/Pattern Rules + Report)"]
    S8 --> S9["9. পূর্ণ ESP32-S3 ফার্মওয়্যার ফ্ল্যাশ (Beat + Rhythm _model.h, SQI Gate, Rate Engine, Pattern Rules, OLED ও Wi-Fi)"]
    S9 --> S10["10. লাইভ ডিভাইস মনিটরিং ও রিপোর্ট (OLED + Wi-Fi ওয়েবপেজ, Category Alert, Battery % ও Report Download)"]
    S10 --> S11["11. চূড়ান্ত হার্ডওয়্যার ও ল্যাব ভ্যালিডেশন (On-Board Latency ms, RAM/Flash KB, Power mW ও Bionet CardioTouch 3000)"]
```

---

## ২. ধাপে ধাপে সম্পূর্ণ প্রক্রিয়া (Step-by-Step Pipeline)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">ধাপ</th>
      <th style="text-align: left;">পর্যায়</th>
      <th style="text-align: left;">মূল কার্যক্রম</th>
      <th style="text-align: left;">ইনপুট → আউটপুট</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>১</strong></td>
      <td style="text-align: left;"><strong>Single-Lead ECG সেন্সর ও লিড নির্বাচন</strong></td>
      <td style="text-align: left;">লক্ষ্য ক্যাটাগরি অনুযায়ী <strong><code>AD8232</code></strong> (<code>Analog 0.5–40 Hz</code>, ৩-ইলেকট্রোড) অথবা <strong><code>MAX30003</code></strong> (<code>18-bit SPI</code>, <code>0.05/0.5 Hz</code>) সেন্সর এবং Modified Lead II ইলেকট্রোড স্থাপন নির্ধারণ।</td>
      <td style="text-align: left;">বায়োমেডিক্যাল সিগন্যাল ও লিড নির্বাচন</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>২</strong></td>
      <td style="text-align: left;"><strong>MCU, পাওয়ার ও পূর্ণ সার্কিট সেটআপ</strong></td>
      <td style="text-align: left;"><code>ESP32-S3</code> / সমমান MCU, <code>I2C OLED</code>, <code>Active Buzzer</code>, <code>Push Button</code>, ব্যাটারি % ডিভাইডার এবং স্থির পাওয়ার চেইন (<code>LiPo/18650 → TP4056 → SPDT → MT3608 Fixed 5.00V → VIN</code>) ওয়্যারিং।</td>
      <td style="text-align: left;">পূর্ণ পোর্টেবল হার্ডওয়্যার প্ল্যাটফর্ম</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৩</strong></td>
      <td style="text-align: left;"><strong>৯টি Raw ডেটাসেট সংগ্রহ</strong></td>
      <td style="text-align: left;">নয়টি ওপেন-সোর্স ডেটাবেজ সংগ্রহ (<code>data/raw/</code>): <strong>1.</strong> <code>mitdb</code>, <strong>2.</strong> <code>ptbxl</code>, <strong>3.</strong> <code>afdb</code>, <strong>4.</strong> <code>chapman</code>, <strong>5.</strong> <code>svdb</code>, <strong>6.</strong> <code>incartdb</code>, <strong>7.</strong> <code>challenge2017</code>, <strong>8.</strong> <code>nstdb</code>, <strong>9.</strong> <code>cpsc2018</code>।</td>
      <td style="text-align: left;">কাঁচা <code>.dat/.mat/.hea/.atr/.csv</code> ও মেটাডেটা</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৪</strong></td>
      <td style="text-align: left;"><strong>Common Format ও Multi-Task ডেটা গঠন</strong></td>
      <td style="text-align: left;">সব সিগন্যালকে একীভূত করে <strong><code>360 Hz</code></strong>, <strong><code>0.5–40 Hz</code> ব্যান্ড-পাস</strong>, Z-score ও <strong><code>360</code>-স্যাম্পল বিট উইন্ডো + RR ফিচারে</strong> আনা, ৩টি টাস্কে (<code>beat</code> 3-ক্লাস, <code>beat7</code> 7-ক্লাস, <code>rhythm</code> 6-ক্লাস ব্যালান্সড) প্রস্তুত করা এবং ভ্যালিডেশন ও অডিট পাস করা।</td>
      <td style="text-align: left;"><code>master_common.npz</code>, <code>master_train.npz</code>, <code>master_rhythm.npz</code>, <code>nstdb_*.npz</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৫</strong></td>
      <td style="text-align: left;"><strong>মাল্টি-টাস্ক মডেল ট্রেইনিং (১৩টি মডেল)</strong></td>
      <td style="text-align: left;">ল্যাপটপ বা Google Colab T4 GPU-তে ৭টি Neural (<code>5, 6, 7, 8, 9, 10, 10kd</code>) ও ৬টি Classical/Benchmark (<code>1, 2, 3x, 3l, 4l, 4r</code>) মডেল Plain এবং <code>--augment all</code> মোডে <code>beat</code> / <code>beat7</code> / <code>rhythm</code> টাস্কে ট্রেইন করা (Colab-এ প্রতিটি মডেল শেষে <code>1-by-1</code> Drive সিঙ্কসহ)।</td>
      <td style="text-align: left;"><code>models/trained_models/</code> (<code>beat</code> / <code>beat7*</code>) ও <code>models/rhythm_models/</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৬</strong></td>
      <td style="text-align: left;"><strong>Pre-Optimization পারফরম্যান্স যাচাই</strong></td>
      <td style="text-align: left;">প্রতিটি মডেলের Tests A–D Accuracy, Macro-F1, Per-class F1 এবং Noise/Polarity রোবাস্টনেস যাচাই করে সেরা Edge ও Benchmark মডেলগুলো চিহ্নিত করা।</td>
      <td style="text-align: left;">ট্রেইন্ড মডেল বেঞ্চমার্ক ও ক্যান্ডিডেট বাছাই</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৭</strong></td>
      <td style="text-align: left;"><strong>MCU Optimization ও Arena যাচাই</strong></td>
      <td style="text-align: left;">Neural মডেলকে <strong>Full-INT8 TFLite</strong> ও Arduino C-হেডার (<code>_model.h</code>)-এ এবং Classical মডেলকে <strong><code>int8</code> C-Port</strong>-এ রূপান্তর করে সাইজ, কম্প্রেশন, Accuracy ডেল্টা এবং <strong>TFLM RAM Arena (<code>&lt;= 48 KB</code>)</strong> যাচাই করা।</td>
      <td style="text-align: left;"><code>models/optimized_models/</code> (<code>int8.tflite</code>, <code>_model.h</code>, <code>optimization_summary.json</code>)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৮</strong></td>
      <td style="text-align: left;"><strong>ওয়েব ড্যাশবোর্ড ও লাইভ ECG আপলোড টেস্ট</strong></td>
      <td style="text-align: left;">হার্ডওয়্যার ফ্ল্যাশের আগেই ব্রাউজার ড্যাশবোর্ডে (<code>website/</code>) ৩-ট্যাব মডেল তুলনা দেখা এবং আসল ECG ফাইল আপলোড করে <strong>৩-লেয়ার অ্যারিদমিয়া ডিটেকশন</strong> (<code>Beat7</code> + <code>Rhythm</code> + <code>VT / Bigeminy / Pause / SVT Run</code> রুল), <code>float32 vs INT8</code> ফলাফল ও প্রিন্টেবল রিপোর্ট টেস্ট করা।</td>
      <td style="text-align: left;">সফটওয়্যার-লেভেল ক্লিনিক্যাল ও মডেল ভ্যালিডেশন</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৯</strong></td>
      <td style="text-align: left;"><strong>পূর্ণ ESP32-S3 ফার্মওয়্যার হোস্ট</strong></td>
      <td style="text-align: left;">নির্বাচিত <code>Beat</code> ও <code>Rhythm</code> মডেলের <code>_model.h</code> হেডার, <strong><code>LO+/LO- SQI Gate</code></strong>, <strong><code>Rate &amp; HRV Engine</code></strong>, <strong>৩-লেয়ার প্যাটার্ন রুল</strong>, <code>OLED</code> ও <code>Wi-Fi</code> কোডসহ Arduino IDE / PlatformIO দিয়ে ESP32-S3-এ ফ্ল্যাশ করা।</td>
      <td style="text-align: left;">কার্যকর পূর্ণাঙ্গ On-Device <code>ESP32-S3</code> ফার্মওয়্যার</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>১০</strong></td>
      <td style="text-align: left;"><strong>লাইভ ডিভাইস মনিটরিং ও রিপোর্ট</strong></td>
      <td style="text-align: left;">ডিভাইসের <strong>I2C OLED ডিসপ্লে</strong> ও <strong>Wi-Fi ওয়েবপেজে (<code>192.168.4.1</code>)</strong> রিয়েল-টাইম ECG ওয়েভফর্ম, BPM, অ্যারিদমিয়া ক্যাটাগরি ও ব্যাটারি % দেখা, Buzzer অ্যালার্ট পাওয়া এবং পূর্ণাঙ্গ <strong>ECG রিপোর্ট ডাউনলোড</strong> করা।</td>
      <td style="text-align: left;">রিয়েল-টাইম পোর্টেবল ECG মনিটরিং ও রিপোর্ট</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>১১</strong></td>
      <td style="text-align: left;"><strong>চূড়ান্ত হার্ডওয়্যার ও ল্যাব ভ্যালিডেশন</strong></td>
      <td style="text-align: left;">বাস্তব ESP32-S3 বোর্ডে <strong>Inference Latency (<code>ms/beat</code>)</strong>, <strong>SRAM/Flash Footprint (<code>KB</code>)</strong> এবং <strong>Power Consumption (<code>mW</code>)</strong> পরিমাপ করা এবং ল্যাবে <code>Bionet CardioTouch 3000</code> (<code>.ekg/.pdf</code>)-এর বিপরীতে ক্লিনিক্যাল অ্যাকুরেসি ক্রস-চেক করা।</td>
      <td style="text-align: left;">মডেল বেঞ্চমার্ক মূল্যায়ন ও ক্লিনিক্যাল ভ্যালিডেশন</td>
    </tr>
  </tbody>
</table>
