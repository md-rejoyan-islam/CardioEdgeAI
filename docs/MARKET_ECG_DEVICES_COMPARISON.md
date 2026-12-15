# প্রচলিত পোর্টেবল ও ওয়্যারেবল ECG ডিভাইসসমূহের তুলনামূলক বিশ্লেষণ (`CardioEdgeAI` অবস্থান)

*বাজারে প্রচলিত বাণিজ্যিক পোর্টেবল ও ওয়্যারেবল ECG ডিভাইসগুলোর কারিগরি বৈশিষ্ট্য, মূল্য, সাবস্ক্রিপশন নীতি ও সীমাবদ্ধতার বিপরীতে **CardioEdgeAI** প্রোটোটাইপের অবস্থান ও কারিগরি সুবিধাসমূহের আনুষ্ঠানিক তুলনামূলক প্রতিবেদন।*

---

## ১. বাজারে প্রচলিত পোর্টেবল ও ওয়্যারেবল ECG ডিভাইসসমূহ (Market Comparison)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">ডিভাইসের নাম ও ধরন</th>
      <th style="text-align: left;">দাম ও সাবস্ক্রিপশন</th>
      <th style="text-align: left;">লিড ও পরিমাপ পদ্ধতি</th>
      <th style="text-align: left;">শনাক্তযোগ্য অ্যারিদমিয়া</th>
      <th style="text-align: left;">মূল সীমাবদ্ধতা ও প্রজেক্টের অবস্থান</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>০১</strong></td>
      <td style="text-align: left;"><strong>AliveCor KardiaMobile</strong><br><em>(1-Lead ও 6-Lead)</em></td>
      <td style="text-align: left;"><code>$79</code> (1L) / <code>$149</code> (6L) (~<code>৳১০,০০০–৳১৮,০০০</code>) + KardiaCare <code>$9.99/mo</code></td>
      <td style="text-align: left;"><code>1-Lead / 6-Lead</code><br>(আঙুল স্পর্শে ৩০ সে.)</td>
      <td style="text-align: left;"><strong>ফ্রি:</strong> <code>AFib</code>, Bradycardia, Tachycardia, Normal<br><strong>পেইড:</strong> <code>PVC</code>, <code>SVE</code>, Wide QRS</td>
      <td style="text-align: left;"><code>PVC</code> ও <code>SVE</code>-এর মতো উন্নত অ্যারিদমিয়া দেখতে প্রতি মাসে পেইড সাবস্ক্রিপশন (<code>$99/yr</code>) আবশ্যক; ওপেন-সোর্স বা কাস্টমাইজযোগ্য নয়।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০২</strong></td>
      <td style="text-align: left;"><strong>Apple Watch (Series / Ultra)</strong><br><em>(FDA-Cleared ECG App)</em></td>
      <td style="text-align: left;"><code>$399 – $799+</code><br>(বাংলাদেশে ~<code>৳৫০,০০০+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code><br>(ক্রাউন স্পর্শে ৩০ সে.)</td>
      <td style="text-align: left;">কেবল <code>Sinus Rhythm</code> ও <code>AFib</code> স্ক্রিনিং</td>
      <td style="text-align: left;">অত্যন্ত ব্যয়বহুল; <code>iPhone</code> বাধ্যতামূলক; নেটিভ অ্যাপ একক-বিট <code>PVC</code> বা <code>PAC</code> শনাক্ত করতে পারে না (প্রায়ই <em>Inconclusive</em> বা ভুলবশত <em>AFib</em> দেখায়)।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৩</strong></td>
      <td style="text-align: left;"><strong>Samsung Galaxy Watch (Watch 4–7 / Ultra)</strong></td>
      <td style="text-align: left;"><code>$280 – $650+</code><br>(বাংলাদেশে ~<code>৳৩৫,০০০+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code><br>(বাটন স্পর্শে ৩০ সে.)</td>
      <td style="text-align: left;">কেবল <code>Sinus Rhythm</code> ও <code>AFib</code> স্ক্রিনিং</td>
      <td style="text-align: left;"><code>Samsung Galaxy</code> ফোন বাধ্যতামূলক; বিট-লেভেল <code>PVC/PAC</code> শ্রেণিবিন্যাস বা গবেষণা-উপযোগী কাঁচা ওয়েভফর্ম অ্যাক্সেস নেই।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৪</strong></td>
      <td style="text-align: left;"><strong>Teton myECGai (Basic / Plus)</strong><br><em>[বাংলাদেশ — BUET-সহযোগিতায়]</em></td>
      <td style="text-align: left;"><code>৳৭,৯৯৯ – ৳৯,৯৯৯</code></td>
      <td style="text-align: left;"><code>1-Lead</code> (Basic) / <code>6-Lead</code> (Plus)</td>
      <td style="text-align: left;">৯ থেকে ১৩ ধরনের রিদম অনিয়ম শনাক্তকরণ (Teton Health অ্যাপ)</td>
      <td style="text-align: left;">প্রধানত Android অ্যাপ-নির্ভর; ক্লোজড-সোর্স প্রোপ্রাইটারি ফার্মওয়্যার; কাস্টম অন-ডিভাইস <code>TinyML</code> বা ওপেন ওয়েব সার্ভার নেই।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৫</strong></td>
      <td style="text-align: left;"><strong>Teton myECGai Pro ও ক্লিনিক্যাল পোর্টেবল মেশিন</strong></td>
      <td style="text-align: left;"><code>৳৩৫,৯৯৯ – ৳৪৮,০০০+</code><br>(Pro MRP ~<code>৳৫৯,৯৯৯</code>)</td>
      <td style="text-align: left;"><code>12-Lead</code><br>(ক্লিনিক্যাল পোর্টেবল)</td>
      <td style="text-align: left;">পূর্ণাঙ্গ ১২-লিড ক্লিনিক্যাল ECG রিপোর্ট</td>
      <td style="text-align: left;">উচ্চ মূল্য ও বৃহৎ আকার—সাধারণ ব্যবহারকারীর দৈনন্দিন ওয়্যারেবল বা কম খরচের বাজেট গবেষণার উপযোগী নয়।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৬</strong></td>
      <td style="text-align: left;"><strong>Contec PM10 Pocket ECG</strong><br><em>(হ্যান্ডহেল্ড মনিটর)</em></td>
      <td style="text-align: left;"><code>৳৬,০০০ – ৳১০,০০০</code></td>
      <td style="text-align: left;"><code>1-Lead</code><br>(হ্যান্ডহেল্ড / ক্যাবল)</td>
      <td style="text-align: left;">বেসিক হার্ট রেট ও সীমিত রিদম স্টোরেজ</td>
      <td style="text-align: left;">অন-বোর্ড ডিপ লার্নিং (<code>TinyML</code>) বিট ক্লাসিফিকেশন কিংবা আধুনিক লাইভ ব্রাউজার ড্যাশবোর্ড অনুপস্থিত।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৭</strong></td>
      <td style="text-align: left;"><strong>Wellue DuoEK / Checkme Pro ও Fourth Frontier X2</strong></td>
      <td style="text-align: left;">DuoEK: <code>$60–$100</code><br>Checkme: <code>$300–$470+</code><br>Frontier X2: <code>$350–$400+</code></td>
      <td style="text-align: left;"><code>1-Lead</code> / Holter / Continuous Chest Strap</td>
      <td style="text-align: left;">DuoEK: <code>AFib/AFL</code>; Checkme: Holter+SpO2; Frontier: Continuous Strain/AI</td>
      <td style="text-align: left;">স্থানীয় বাজারে প্রাপ্যতা সীমিত; আমদানিতে উচ্চ ব্যয়, শিপিং ও কাস্টমস জটিলতা বিদ্যমান।</td>
    </tr>
  </tbody>
</table>

---

## ২. প্রচলিত ডিভাইসগুলোর বিপরীতে `CardioEdgeAI` সিস্টেমের কারিগরি সুবিধাসমূহ

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">তুলনার মাপকাঠি</th>
      <th style="text-align: left;">প্রচলিত বাণিজ্যিক ডিভাইসের সীমাবদ্ধতা</th>
      <th style="text-align: left;"><code>CardioEdgeAI</code> সিস্টেমের কারিগরি সুবিধা</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>০১</strong></td>
      <td style="text-align: left;"><strong>অত্যন্ত কম উৎপাদন ব্যয়</strong><br><em>(Cost Efficiency)</em></td>
      <td style="text-align: left;"><code>KardiaMobile</code> (<code>৳১০,০০০–৳১৮,০০০</code>), <code>myECGai</code> (<code>৳৮,০০০–৳৩৬,০০০</code>) বা স্মার্টওয়াচ (<code>৳৩৫,০০০–৳১,০০,০০০+</code>) সাধারণ নাগালের বাইরে।</td>
      <td style="text-align: left;">প্রায় <strong><code>৳২,২০০ – ৳৩,৫০০</code></strong> ব্যয়ে <code>ESP32-S3</code> ও <code>AD8232</code> ভিত্তিক পূর্ণাঙ্গ পোর্টেবল সিস্টেম নির্মাণযোগ্য।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০২</strong></td>
      <td style="text-align: left;"><strong>আজীবন সাবস্ক্রিপশন-মুক্ত</strong><br><em>(Zero Monthly Fee)</em></td>
      <td style="text-align: left;"><code>KardiaMobile</code>-এ <code>PVC</code> ও <code>SVE (PAC)</code> বিশ্লেষণের জন্য প্রতি মাসে <code>$9.99</code> (~<code>$99/yr</code>) KardiaCare ফি পরিশোধ করতে হয়।</td>
      <td style="text-align: left;">এককালীন ডিভাইস খরচেই বিট-লেভেল (<code>beat</code> / <code>beat7</code>), ৬-ক্লাস রিদম ও প্যাটার্ন বিশ্লেষণ সম্পূর্ণ বিনামূল্যে পাওয়া যায়।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৩</strong></td>
      <td style="text-align: left;"><strong>বিট-লেভেল <code>PVC/PAC</code> ও বহু-স্তর শনাক্তকরণ</strong><br><em>(Smartwatch Blind Spot সমাধান)</em></td>
      <td style="text-align: left;"><code>Apple Watch</code> ও <code>Samsung Watch</code> নেটিভভাবে <code>PVC/PAC</code> ধরতে পারে না—প্রায়ই <em>Inconclusive</em> বা ভুলভাবে <em>AFib</em> দেখায়।</td>
      <td style="text-align: left;"><code>Beat AI</code> (Morphology + 4 RR ফিচার: <code>N, L, R, S, V, F, Q</code>) + <code>6-Class Rhythm AI</code> + <code>Pattern Rules</code> (<code>VT, Bigeminy, Pause, SVT</code>)-এর মাধ্যমে ৩ স্তরে ১৬টি ক্যাটাগরি শনাক্ত করা যায়।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৪</strong></td>
      <td style="text-align: left;"><strong>পিওর অন-ডিভাইস <code>TinyML</code></strong><br><em>(No Cloud / No Internet)</em></td>
      <td style="text-align: left;">বাণিজ্যিক ডিভাইসগুলোর AI বিশ্লেষণের জন্য স্মার্টফোন অ্যাপ ও ক্লাউড সার্ভারের ওপর নির্ভর করতে হয়।</td>
      <td style="text-align: left;"><code>Full-INT8</code> কোয়ান্টাইজড (<code>~23.5 KB</code> Flash, <code>~13.2 KB</code> RAM) মডেল সরাসরি <code>ESP32-S3</code>-এ চলে—ফলে ইন্টারনেট ছাড়াই রিয়েল-টাইম ফলাফল ও পূর্ণ ডেটা প্রাইভেসি নিশ্চিত হয়।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৫</strong></td>
      <td style="text-align: left;"><strong>ক্রস-প্ল্যাটফর্ম লাইভ ওয়েব ড্যাশবোর্ড</strong><br><em>(Cross-Platform Web UI)</em></td>
      <td style="text-align: left;"><code>Apple Watch</code>-এ <code>iPhone</code>, <code>Samsung</code>-এ <code>Galaxy</code> ফোন এবং <code>myECGai</code>-তে নির্দিষ্ট <code>Android</code> অ্যাপ বাধ্যতামূলক।</td>
      <td style="text-align: left;"><code>ESP32-S3</code> নিজেই Wi-Fi SoftAP (<code>192.168.4.1</code>) তৈরি করে, এবং পিসিতে <code>website/</code> প্ল্যাটফর্মে যেকোনো ব্রাউজার থেকে লাইভ ওয়েভ ও প্রিন্টযোগ্য রিপোর্ট পাওয়া যায়।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৬</strong></td>
      <td style="text-align: left;"><strong>আঞ্চলিক ৫০ Hz গ্রিড ও নয়েজ প্রতিরোধী ডিজাইন</strong></td>
      <td style="text-align: left;">বিদেশি ডিভাইসগুলো নির্দিষ্ট পরিবেশ ও স্থির হার্ডওয়্যার ফিল্টারের ওপর নির্ভরশীল।</td>
      <td style="text-align: left;">ফার্মওয়্যারে বাংলাদেশের ৫০ Hz পাওয়ারলাইন নয়েজ দমনে ডেডিকেটেড <code>Notch Filter</code>, <code>0.5–40 Hz</code> Bandpass, Z-Score স্কেলিং এবং NSTDB নয়েজ-অগমেন্টেশন অন্তর্ভুক্ত রয়েছে।</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>০৭</strong></td>
      <td style="text-align: left;"><strong>উন্মুক্ত ও গবেষণা-বান্ধব আর্কিটেকচার</strong><br><em>(Open &amp; Extensible)</em></td>
      <td style="text-align: left;">বাণিজ্যিক যন্ত্রগুলো ক্লোজড ব্ল্যাক-বক্স; কাঁচা ওয়েভফর্ম, ফিল্টার প্যারামিটার বা মডেল টিউন করা যায় না।</td>
      <td style="text-align: left;">৯টি আন্তর্জাতিক ডেটাবেস থেকে মডেল ট্রেইনিং, <code>float32 vs INT8</code> বেঞ্চমার্কিং (Macro-F1, Latency, Arena, Power) এবং নতুন অ্যারিদমিয়া সংযোজন সম্পূর্ণ উন্মুক্ত।</td>
    </tr>
  </tbody>
</table>

---

## ৩. বাজার বিশ্লেষণের মূল সারসংক্ষেপ

> **প্রাসঙ্গিকতা:** বাজারে বিদ্যমান সাশ্রয়ী পোর্টেবল ডিভাইসগুলোতে অন-ডিভাইস AI বিট ক্লাসিফিকেশন অনুপস্থিত, আর যেসব বাণিজ্যিক সিস্টেমে AI বিশ্লেষণ রয়েছে সেগুলোর মূল্য সাধারণ ব্যবহারকারীর ক্রয়ক্ষমতার বাইরে অথবা মাসিক সাবস্ক্রিপশন-নির্ভর। **CardioEdgeAI**-এর কোয়ান্টাইজড `TinyML` ও ৩-স্তরবিশিষ্ট ওয়্যারেবল-ওয়েব আর্কিটেকচার এই শূন্যস্থান পূরণ করে—অত্যন্ত কম খরচে, ইন্টারনেট ও সাবস্ক্রিপশন ব্যতীত সরাসরি ব্রাউজার ও ডিভাইসে গবেষণা-ভিত্তিক রিয়েল-টাইম অ্যারিদমিয়া স্ক্রিনিং প্রদান করে।
