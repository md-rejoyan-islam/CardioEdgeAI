# পূর্ণাঙ্গ ডিভাইস ফার্মওয়্যার, OLED ডিসপ্লে ও Wi-Fi ওয়েব ড্যাশবোর্ড নির্দেশিকা

*বেসিক সিরিয়াল ইনফারেন্স ([`CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)) থেকে পূর্ণাঙ্গ স্ট্যান্ডঅ্যালোন পোর্টেবল ডিভাইসে রূপান্তরের সফটওয়্যার আর্কিটেকচার—যেখানে `LO+/LO- SQI Gate`, `Rate & HRV Engine`, `I2C OLED` ২-স্ক্রিন ইন্টারফেস, `Buzzer` অ্যালার্ট, `Battery %`, এবং `ESP32-S3 SoftAP (192.168.4.1)` লাইভ ওয়েব ড্যাশবোর্ড ও রিপোর্ট ডাউনলোড ফিচার অন্তর্ভুক্ত।*

---

## ১. বর্তমান ফার্মওয়্যার বনাম ফিনিশড ডিভাইস মডিউল

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ফার্মওয়্যার মডিউল</th>
      <th style="text-align: left;">বর্তমান বেসিক স্কেচ (<code>CardioEdgeAI.ino</code>)</th>
      <th style="text-align: left;">পূর্ণাঙ্গ ফিনিশড ডিভাইস আর্কিটেকচার</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>ECG সিগন্যাল ও ফিল্টার</strong></td>
      <td style="text-align: left;">সক্রিয় (<code>360 Hz</code> ADC <code>GPIO 4</code>, <code>0.5–40 Hz + 50 Hz</code> Notch, <code>10 s</code> Z-score)</td>
      <td style="text-align: left;">একই পাইপলাইন + পোলারিটি/স্যাচুরেশন গার্ড</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>AI Beat ও Rhythm Inference</strong></td>
      <td style="text-align: left;">সক্রিয় (<code>beat</code> <code>N/S/V</code> <code>INT8</code> TFLM, <code>48 KB</code> Arena, Serial প্রিন্ট)</td>
      <td style="text-align: left;"><code>SQI Gate</code> পাস হওয়া পরিষ্কার বিটে <code>beat</code>/<code>beat7</code> (<code>N/L/R/S/V/F/Q</code>) + <code>6-Class Rhythm</code> + প্যাটার্ন রুল (<code>VT, Bigeminy, Pause, SVT</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>SQI Gate</code> ও <code>LO+/LO-</code></strong></td>
      <td style="text-align: left;">অনুপস্থিত</td>
      <td style="text-align: left;"><code>GPIO 6/7</code> (<code>LO+/LO-</code>), ফ্ল্যাট-লাইন ও ক্লিপিং চেক করে নয়েজি বিট বর্জন</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Rate &amp; HRV Engine</strong></td>
      <td style="text-align: left;">কেবল <code>rr_pre/rr_post</code> প্রিন্ট</td>
      <td style="text-align: left;">শেষ <code>8–16</code> বিট থেকে গড় <code>BPM</code>, Bradycardia (<code>&lt;60</code>) ও Tachycardia (<code>&gt;100</code>) ফ্ল্যাগ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>I2C OLED ডিসপ্লে ও Buzzer</strong></td>
      <td style="text-align: left;">অনুপস্থিত</td>
      <td style="text-align: left;">২-স্ক্রিন ডিসপ্লে + Lead-Off/Arrhythmia Inverted ফ্ল্যাশ + <code>GPIO 15</code> Buzzer বিপ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Battery % মনিটরিং</strong></td>
      <td style="text-align: left;">অনুপস্থিত</td>
      <td style="text-align: left;"><code>GPIO 5</code> ভোল্টেজ ডিভাইডার থেকে লাইভ <code>0–100%</code> ও ভোল্টেজ (<code>V</code>) হিসাব</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>Wi-Fi ওয়েব ড্যাশবোর্ড ও রিপোর্ট</strong></td>
      <td style="text-align: left;">অনুপস্থিত</td>
      <td style="text-align: left;"><code>SoftAP (192.168.4.1)</code> + WebSocket/HTTP লাইভ ওয়েভ, ক্যাটাগরি ও রিপোর্ট ডাউনলোড</td>
    </tr>
  </tbody>
</table>

---

## ২. পূর্ণাঙ্গ ফার্মওয়্যারের অভ্যন্তরীণ প্রবাহ (Execution Loop)

`ESP32-S3`-এর ডুয়াল-কোর আর্কিটেকচারে সিগন্যাল স্যাম্পলিং যেন Wi-Fi বা OLED রেন্ডারিংয়ের কারণে বিঘ্নিত না হয়, সেজন্য রিয়েল-টাইম কাজটি **টাইমার/ডুয়াল-কোর** ভিত্তিতে বিভক্ত থাকে:

```text
[ Core 1: Hard Real-Time (360 Hz) ]
  1. GPIO 4 ADC Read + 0.5-40 Hz HP/LP + 50 Hz Notch
  2. GPIO 6/7 (LO+/LO-) + Flat-line / Saturation -> SQI Flag
  3. Rolling 10s Z-Score & R-Peak Detector -> RR Intervals -> BPM / Brady / Tachy
  4. Clean Beat Window (360) + 4 RR Features -> INT8 TFLM Inference (beat/beat7 + rhythm + Pattern Rules)
  5. GPIO 5 Battery ADC (প্রতি ২–৫ সেকেন্ডে গড় মান)

[ Core 0: UI & Connectivity (20–30 Hz Refresh) ]
  1. Push Button (GPIO 16/17) রিড: Screen 1 / Screen 2 ও Session Reset
  2. I2C OLED (GPIO 8/9, 0x3C) আপডেট + Active Buzzer (GPIO 15) ট্রিগার
  3. Wi-Fi SoftAP (192.168.4.1) WebSocket-এ লাইভ ECG প্যাকেট ও সেশন সামারি সম্প্রচার
```

---

## ৩. অন-ডিভাইস OLED ডিসপ্লে (`128×64 px`) ইন্টারফেস ডিজাইন

Push Button (`GPIO 16`) ব্যবহার করে `128×64` মনোক্রম OLED স্ক্রিনে দুটি মোড ও জরুরি অ্যালার্ট প্রদর্শিত হয়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">ডিসপ্লে মোড</th>
      <th style="text-align: left;">পিক্সেল লেআউট ও প্রদর্শিত তথ্য</th>
      <th style="text-align: left;">ব্যবহারিক ভূমিকা</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong>স্ক্রিন ১: লাইভ ECG ও অ্যালার্ট</strong><br><em>(ডিফল্ট রানিং মোড)</em></td>
      <td style="text-align: left;">• <strong>Top 14 px (Status Bar):</strong> বামে লাইভ হার্ট রেট (<code>HR: 74</code>), মাঝে বর্তমান অবস্থা (<code>NORM</code> / <code>PAC!</code> / <code>PVC!</code> / <code>BRADY</code> / <code>TACHY</code>), ডানে ব্যাটারি % (<code>87%</code>) ও Wi-Fi আইকন।<br>• <strong>Middle 38 px:</strong> <code>360 Hz</code> ফিল্টারকৃত লাইভ স্ক্রলিং ECG ওয়েভফর্ম।<br>• <strong>Bottom 12 px:</strong> শেষ বিটের ফলাফল ও কাউন্টার (<code>Last: PVC 94% | N:42 S:1 V:2</code>)।</td>
      <td style="text-align: left;">ফোন বা ব্রাউজার ছাড়াই ডিভাইসের গায়েই রিয়েল-টাইম ওয়েভ, BPM, ব্যাটারি % ও ক্যাটাগরি পর্যবেক্ষণ</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>স্ক্রিন ২: সেশন সামারি</strong><br><em>(বাটন প্রেস করলে)</em></td>
      <td style="text-align: left;">• রেকর্ডিং সময়কাল ও মোট বিট: <code>Time: 02:15 | Beats: 162</code><br>• শ্রেণি-ভিত্তিক গণনা: <code>Normal (N): 155</code> · <code>PAC (S): 3</code> · <code>PVC (V): 4</code><br>• রিদম ও পাওয়ার সামারি: <code>Bat: 87% (4.05V) | IP: 192.168.4.1</code></td>
      <td style="text-align: left;">ছোট স্ক্রিনেও সম্পূর্ণ সেশনের সামারি ও Wi-Fi সংযোগ অ্যাড্রেস পড়া</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong>জরুরি অ্যালার্ট ফ্ল্যাশ</strong><br><em>(Inverted Box + Buzzer)</em></td>
      <td style="text-align: left;">• <code>LO+/LO-</code> হাই হলে গ্রাফ থামিয়ে বড় অক্ষরে: <code>! LEAD OFF — CHECK PADS !</code><br>• <code>PVC</code>, <code>AFib</code> বা <code>Tachycardia</code> ধরা পড়লে ২ সেকেন্ড সাদা ব্যাকগ্রাউন্ডে কালো লেখায় <code>! ALERT: PVC DETECTED !</code> + <code>GPIO 15</code> Active Buzzer বিপ।</td>
      <td style="text-align: left;">অস্বাভাবিক বা ঝুঁকিপূর্ণ বিটে তাৎক্ষণিক দৃশ্যমান ও শ্রবণযোগ্য সতর্কতা প্রদান</td>
    </tr>
  </tbody>
</table>

---

## ৪. Wi-Fi SoftAP (`192.168.4.1`) লাইভ ওয়েব ড্যাশবোর্ড ও রিপোর্ট ডাউনলোড

### ৪.১ সংযোগ পদ্ধতি (ইন্টারনেট ছাড়াই)
1. ডিভাইস চালুর সময় `ESP32-S3` নিজস্ব Wi-Fi Access Point তৈরি করে (যেমন SSID: `CardioEdge-Monitor`, ডিফল্ট IP: **`192.168.4.1`**)।
2. মোবাইল বা স্থানীয় কম্পিউটার ওই Wi-Fi-তে যুক্ত করে ব্রাউজারে `http://192.168.4.1` খুললেই সরাসরি লাইভ ড্যাশবোর্ড প্রদর্শিত হয়।

### ৪.২ ওয়েব ড্যাশবোর্ডের মূল বৈশিষ্ট্যসমূহ
- **লাইভ ওয়েভফর্ম ও Telemetry:** WebSocket (`50–60 Hz` ডিসপ্লে-ডাউনস্যাম্পলকৃত বাফার) দিয়ে স্মুথ স্ক্রলিং ECG গ্রাফ, লাইভ BPM, শনাক্তকৃত অ্যারিদমিয়া ক্যাটাগরি ও ব্যাটারি % (`0–100%`)।
- **অডিও অ্যালার্ট টগল:** ব্রাউজারের Web Audio API এবং অন-বোর্ড Buzzer-এর সমন্বিত অ্যালার্ট।
- **রিপোর্ট ডাউনলোড:** সেশন শেষে রোগীর নাম/আইডি, সেশনের সময়কাল, গড়/সর্বনিম্ন/সর্বোচ্চ BPM, প্রতিটি ক্যাটাগরির বিট-কাউন্ট ও নমুনা ওয়েভফর্মসহ **CSV / JSON অথবা প্রিন্টেবল PDF রিপোর্ট ডাউনলোড** বাটন। *(সংরক্ষিত `.csv` / `.txt` লগগুলো পিসিতে [`website/index.html`](../website/index.html)-এ আপলোড করেও বিশ্লেষণ করা যায়।)*

---

## ৫. পূর্ণাঙ্গ ফার্মওয়্যারের প্রয়োজনীয় Arduino / PlatformIO লাইব্রেরিসমূহ

[`deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino`](../deploy/esp32/CardioEdgeAI/CardioEdgeAI.ino)-তে OLED ও Wi-Fi ড্যাশবোর্ড সংযোজনের সময় নিচের লাইব্রেরিগুলো `platformio.ini` (`lib_deps`) অথবা Arduino Library Manager-এ যোগ করতে হয়:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: left;">লাইব্রেরি</th>
      <th style="text-align: left;">কাজ</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>TensorFlowLite_ESP32</code></td>
      <td style="text-align: left;"><code>INT8</code> বিট (<code>beat</code>/<code>beat7</code>) এবং রিদম (<code>--task rhythm</code>) মডেল ইনফারেন্স</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Adafruit SSD1306</code> + <code>Adafruit GFX Library</code> *(অথবা <code>U8g2</code>)*</td>
      <td style="text-align: left;"><code>128×64</code> I2C OLED-এ ওয়েভফর্ম ও টেক্সট রেন্ডারিং</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>WiFi.h</code> (ESP32 বিল্ট-ইন) + <code>ESPAsyncWebServer</code> / <code>WebSocketsServer</code></td>
      <td style="text-align: left;"><code>192.168.4.1</code> SoftAP ওয়েবপেজ হোস্টিং ও লো-লেটেন্সি লাইভ WebSocket স্ট্রিম</td>
    </tr>
  </tbody>
</table>

*(মেমোরি নোট: `ESP32-S3 N16R8`-এ `Wi-Fi + WebServer + OLED + TFLM` একসাথে চালানোর সময় PlatformIO / Arduino-তে Partition Scheme হিসেবে `Huge APP (3MB No OTA/1MB SPIFFS)` নির্বাচন করলে Flash পর্যাপ্ত থাকে এবং অভ্যন্তরীণ `512 KB SRAM`-এর ওপর চাপ কম পড়ে।)*
