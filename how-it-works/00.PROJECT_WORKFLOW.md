# CardioEdgeAI — সম্পূর্ণ প্রজেক্ট ওয়ার্কফ্লো (End-to-End Flowchart & Steps)

*হার্ডওয়্যার ও সেন্সর নির্বাচন থেকে শুরু করে ৯টি ডেটাসেট প্রসেসিং, মডেল ট্রেইনিং, MCU অপ্টিমাইজেশন, পূর্ণাঙ্গ ফার্মওয়্যার (`model.h + SQI Gate + Rate Engine + Rhythm Model`) হোস্টিং, `OLED / Webpage`-এ লাইভ ECG ও রিপোর্ট ডাউনলোড এবং চূড়ান্ত হার্ডওয়্যার/ল্যাব ভ্যালিডেশন পর্যন্ত সম্পূর্ণ প্রজেক্টের ধাপভিত্তিক প্রক্রিয়া।*

---

## ১. প্রজেক্টের সম্পূর্ণ ফ্লোচার্ট (End-to-End Flowchart)

```mermaid
flowchart TD
    S1["1. Single-Lead ECG Sensor নির্বাচন (AD8232 অথবা MAX30003)"] --> S2["2. MCU, ডিসপ্লে ও পাওয়ার সার্কিট (ESP32-S3 / MCU + Battery, Fixed 5V/3.3V, OLED)"]
    S2 --> S3["3. ৯টি Raw ECG ডেটাসেট সংগ্রহ (MITDB, PTB-XL, AFDB, Chapman, SVDB, INCART, CPSC2018, CinC2017, NSTDB)"]
    S3 --> S4["4. Common Format-এ রূপান্তর (360 Hz, 0.5-40 Hz, Z-score -> master_common.npz + NSTDB npz)"]
    S4 --> S5["5. মডেল ট্রেইনিং (Classical + TinyML Neural Models -> Laptop / Colab -> models/trained_models/)"]
    S5 --> S6["6. প্রাথমিক Accuracy ও Performance যাচাই (Macro-F1, Per-class F1, Latency)"]
    S6 --> S7["7. MCU Optimization (Full-INT8 .tflite / C-Port -> models/optimized_models/ ও model.h)"]
    S7 --> S8["8. Post-Optimization Check ও পূর্ণ ফার্মওয়্যার ফ্ল্যাশ (model.h + SQI Gate + Rate Engine + Rhythm Model + OLED/Wi-Fi)"]
    S8 --> S9["9. লাইভ মনিটরিং ও রিপোর্ট (OLED Display ও Wi-Fi Webpage-এ Live ECG, Category, Battery % ও Report Download)"]
    S9 --> S10["10. চূড়ান্ত হার্ডওয়্যার ও ল্যাব ভ্যালিডেশন (On-Board Latency ms, RAM/Flash KB, Power mW ও Bionet CardioTouch 3000 টেস্ট)"]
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
      <td style="text-align: left;"><strong>Common Format-এ রূপান্তর</strong></td>
      <td style="text-align: left;">সব সিগন্যালকে একীভূত করে <strong><code>360 Hz</code></strong>, <strong><code>0.5–40 Hz</code> ব্যান্ড-পাস</strong>, Z-score এবং <strong><code>360</code>-স্যাম্পল বিট উইন্ডো + RR ফিচারে</strong> আনা ও অডিট করা (<code>1–7, 9</code> → <code>master_common.npz</code>; <code>nstdb</code> → <code>nstdb_noise/stress.npz</code>)।</td>
      <td style="text-align: left;"><code>data/processed/*.npz</code> ও অডিট পাস</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৫</strong></td>
      <td style="text-align: left;"><strong>মডেল ট্রেইনিং</strong></td>
      <td style="text-align: left;">একীভূত ডেটা দিয়ে ল্যাপটপ বা Google Colab T4 GPU-তে Classical ও TinyML Neural মডেল (<code>Plain</code>, <code>--augment all</code>, <code>--deploy</code> ও <code>Knowledge Distillation</code>) ট্রেইন করা।</td>
      <td style="text-align: left;"><code>models/trained_models/</code> (মডেল ফাইল + <code>&lt;key&gt;.json</code> একসাথে)</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৬</strong></td>
      <td style="text-align: left;"><strong>Pre-Optimization Performance যাচাই</strong></td>
      <td style="text-align: left;">প্রতিটি মডেলের Test A–D Accuracy, Macro-F1, Per-class (<code>N, S, V</code>) F1, Noise/Polarity রোবাস্টনেস ও ওয়েবসাইটে (<code>website/models.html</code>) তুলনামূলক বিশ্লেষণ।</td>
      <td style="text-align: left;">সেরা ক্যান্ডিডেট মডেল নির্বাচন</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৭</strong></td>
      <td style="text-align: left;"><strong>MCU Optimization</strong></td>
      <td style="text-align: left;">নির্বাচিত Neural মডেলকে <strong>Full-INT8 Quantization (<code>.tflite</code>)</strong> ও C-অ্যারে হেডার (<code>model.h</code>)-এ এবং Classical মডেলকে <strong><code>int8</code> C-Port</strong>-এ রূপান্তর করা।</td>
      <td style="text-align: left;"><code>models/optimized_models/models/</code>, <code>models/optimized_models/headers/</code>, <code>optimization_summary.json</code></td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৮</strong></td>
      <td style="text-align: left;"><strong>Post-Opt Check ও পূর্ণ ফার্মওয়্যার হোস্ট</strong></td>
      <td style="text-align: left;">INT8 Accuracy ড্রপ, TFLM Memory Arena (<code>&lt;= 48 KB</code>), Flash ও Supported Ops যাচাই করে নির্বাচিত <code>model.h</code>, <strong><code>LO+/LO- SQI Gate</code></strong>, <strong><code>Rate Engine (&lt;60 / &gt;100 BPM)</code></strong>, <strong><code>Rhythm Model (AFib/AFL/BBB)</code></strong>, <code>OLED</code> ও <code>Wi-Fi</code> কোডসহ <code>Arduino IDE / PlatformIO / arduino-cli</code> দিয়ে ESP32-এ ফ্ল্যাশ করা।</td>
      <td style="text-align: left;">কার্যকর পূর্ণাঙ্গ On-Device <code>ESP32</code> ফার্মওয়্যার</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>৯</strong></td>
      <td style="text-align: left;"><strong>লাইভ ডিসপ্লে, ওয়েবপেজ ও রিপোর্ট ডাউনলোড</strong></td>
      <td style="text-align: left;">ডিভাইসের <strong>I2C OLED ডিসপ্লে</strong> ও <strong>Wi-Fi ওয়েবপেজে (<code>192.168.4.1</code>)</strong> রিয়েল-টাইম ECG ওয়েভফর্ম, BPM, অ্যারিদমিয়া ক্যাটাগরি ও ব্যাটারি % দেখা, Buzzer অ্যালার্ট পাওয়া এবং পূর্ণাঙ্গ <strong>ECG রিপোর্ট ডাউনলোড</strong> করা।</td>
      <td style="text-align: left;">রিয়েল-টাইম পোর্টেবল ECG মনিটরিং ও রিপোর্ট</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>১০</strong></td>
      <td style="text-align: left;"><strong>চূড়ান্ত হার্ডওয়্যার বেঞ্চমার্ক ও ল্যাব ভ্যালিডেশন</strong></td>
      <td style="text-align: left;">বাস্তব ESP32-S3 বোর্ডে <strong>Inference Latency (<code>ms/beat</code>)</strong>, <strong>SRAM/Flash Footprint (<code>KB</code>)</strong> এবং <strong>Power Consumption (<code>mW</code>)</strong> পরিমাপ করা এবং ল্যাবে <code>Bionet CardioTouch 3000</code> (<code>.ekg/.pdf</code>)-এর বিপরীতে মডেলের ক্লিনিক্যাল অ্যাকুরেসি ক্রস-চেক করা।</td>
      <td style="text-align: left;">থিসিস বেঞ্চমার্ক টেবিল ও ক্লিনিক্যাল ভ্যালিডেশন</td>
    </tr>
  </tbody>
</table>
