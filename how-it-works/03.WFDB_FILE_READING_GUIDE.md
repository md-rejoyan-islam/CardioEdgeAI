# কাঁচা ECG ডেটাসেটের ফাইল এক্সটেনশন ও লেবেল পাঠের নির্দেশিকা

*PhysioNet ও অন্যান্য ওপেন-অ্যাক্সেস ECG ডেটাসেটের `.hea`, `.dat`, `.mat`, `.atr`, `.qrs`, `.csv` এবং `.txt` ফাইলসমূহের গঠন, সেগুলো পড়ার পদ্ধতি এবং অ্যারিদমিয়া কোড/লেবেল ব্যাখ্যার আনুষ্ঠানিক নির্দেশিকা।*

---

## ১. ফাইল এক্সটেনশন পরিচিতি (কোন ফাইলে কী থাকে)

কাঁচা ডেটাসেটগুলোর অধিকাংশই **WFDB (WaveForm Database)** স্ট্যান্ডার্ড অনুসরণ করে। প্রতিটি রেকর্ডের সাথে সাধারণত একাধিক ফাইল থাকে:

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">ফাইল এক্সটেনশন</th>
    <th style="text-align: left;">ফাইলের ধরন</th>
    <th style="text-align: left;">পাঠের মাধ্যম</th>
    <th style="text-align: left;">ভেতরের বিষয়বস্তু</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong><code>.hea</code></strong> (Header)</td>
      <td style="text-align: left;">প্লেইন টেক্সট</td>
      <td style="text-align: left;">টেক্সট এডিটর / VS Code / <code>cat</code></td>
      <td style="text-align: left;">স্যাম্পলিং রেট (<code>Hz</code>), লিডের সংখ্যা ও নাম (<code>MLII</code>, <code>I..V6</code>), গেইন (<code>adu/mV</code>), রেকর্ডের দৈর্ঘ্য এবং অনেক ক্ষেত্রে ক্লিনিক্যাল মেটাডেটা (<code>#Age</code>, <code>#Sex</code>, <code>#Dx</code>)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.dat</code></strong> (Signal Data)</td>
      <td style="text-align: left;">বাইনারি</td>
      <td style="text-align: left;">Python (<code>wfdb.rdrecord</code>)</td>
      <td style="text-align: left;">মূল ECG ভোল্টেজ ওয়েভফর্মের এনকোডেড বাইনারি ডেটা (<code>10</code>, <code>11</code>, <code>12</code> বা <code>16</code>-বিট)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.mat</code></strong> (Signal Matrix)</td>
      <td style="text-align: left;">বাইনারি (WFDB / MATLAB v4)</td>
      <td style="text-align: left;">Python (<code>wfdb.rdrecord</code>)</td>
      <td style="text-align: left;">মূল ECG সিগন্যাল ম্যাট্রিক্স (<code>chapman</code>, <code>cpsc2018</code>, <code>challenge2017</code>-এ ব্যবহৃত)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.atr</code></strong> (Annotation)</td>
      <td style="text-align: left;">বাইনারি</td>
      <td style="text-align: left;">Python (<code>wfdb.rdann</code>)</td>
      <td style="text-align: left;">বিশেষজ্ঞ কার্ডিওলজিস্ট প্রদত্ত প্রতি-বিট (<code>N</code>, <code>A</code>, <code>V</code>, <code>L</code>, <code>R</code>) বা রিদম-পরিবর্তন (<code>(AFIB</code>, <code>(AFL</code>) অ্যানোটেশন ও তাদের সঠিক স্যাম্পল অবস্থান</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.qrs</code></strong> (QRS Detector)</td>
      <td style="text-align: left;">বাইনারি</td>
      <td style="text-align: left;">Python (<code>wfdb.rdann</code>)</td>
      <td style="text-align: left;">স্বয়ংক্রিয়ভাবে শনাক্তকৃত R-peak / QRS পজিশন (যেমন <code>afdb</code>-তে)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>.csv</code> / <code>.txt</code></strong></td>
      <td style="text-align: left;">ট্যাবুলার টেক্সট</td>
      <td style="text-align: left;">টেক্সট এডিটর / <code>pandas</code></td>
      <td style="text-align: left;">রেকর্ড-লেভেল রোগ নির্ণয় ও কোড ম্যাপিং (<code>ptbxl_database.csv</code>, <code>scp_statements.csv</code>, <code>ConditionNames_SNOMED-CT.csv</code>, <code>REFERENCE-v3.csv</code>, <code>files-patients-diagnoses.txt</code>)</td>
    </tr>
  </tbody>
</table>

---

## ২. প্লেইন টেক্সট ফাইল (`.hea`, `.csv`, `.txt`) সরাসরি পাঠের নিয়ম

### ২.১ `.hea` হেডার ফাইলের গঠন

যেকোনো `.hea` ফাইল সরাসরি টেক্সট এডিটরে খোলা যায়।

#### উদাহরণ ক — `mitdb/100.hea`
```text
100 2 360 650000
100.dat 212 200 11 1024 995 -22131 0 MLII
100.dat 212 200 11 1024 1011 20052 0 V5
# 69 M 1085 1629 x1
# Aldomet, Inderal
```
- **১ম লাইন:** রেকর্ড আইডি (`100`), চ্যানেল সংখ্যা (`2`), স্যাম্পলিং ফ্রিকোয়েন্সি (`360 Hz`), প্রতি চ্যানেলে মোট স্যাম্পল (`650000`)।
- **২য় ও ৩য় লাইন:** সিগন্যাল ফাইল (`100.dat`), স্টোরেজ ফরম্যাট (`212`), গেইন (`200 adu/mV`), বিট রেজোলিউশন (`11`), এবং চ্যানেলের লিড নাম (`MLII`, `V5`)।
- **`#` দিয়ে শুরু হওয়া কমেন্ট লাইন:** রোগীর বয়স ও লিঙ্গ (`69 M`) এবং ব্যবহৃত ওষুধের নাম (`Aldomet, Inderal`)।

#### উদাহরণ খ — `cpsc2018/Training_WFDB/A0001.hea` (একই কাঠামো `chapman/`-এও ব্যবহৃত)
```text
A0001 12 500 7500 12-May-2020 12:33:59
...
#Age: 74
#Sex: Male
#Dx: 59118001
#Rx: Unknown
#Hx: Unknown
#Sx: Unknown
```
- এখানে `#Dx:` ফিল্ডের সংখ্যাগুলো হলো আন্তর্জাতিক **SNOMED-CT** ডায়াগনস্টিক কোড। একাধিক কোড থাকলে কমা (`,`) দিয়ে আলাদা করা থাকে।

---

## ৩. বাইনারি ফাইল (`.dat`, `.mat`, `.atr`, `.qrs`) Python-এর মাধ্যমে পড়া

প্রজেক্টের ভার্চুয়াল এনভায়রনমেন্ট (`.venv`)-এ `wfdb` লাইব্রেরি (`4.3.1`) ইনস্টল রয়েছে। এর মাধ্যমে বাইনারি সিগন্যাল ও অ্যানোটেশন ফাইল সহজে পাঠ করা যায়।

### ৩.১ Beat-Level অ্যানোটেশনসহ ডেটাসেট (`mitdb`, `svdb`, `incartdb`)

```bash
cd /home/rejoyan/Desktop/ECG/project/CardioEdgeAI
.venv/bin/python -c "
import wfdb, collections
rec = wfdb.rdrecord('data/raw/mitdb/100')
ann = wfdb.rdann('data/raw/mitdb/100', 'atr')
print('Signal shape:', rec.p_signal.shape, 'Hz:', rec.fs, 'Leads:', rec.sig_name)
print('Beat counts:', dict(collections.Counter(ann.symbol)))
print('First 5 beats (sample, symbol):', list(zip(ann.sample[:5], ann.symbol[:5])))
"
```

*উদাহরণ আউটপুট (`mitdb/100`):*
- `Signal shape: (650000, 2) Hz: 360 Leads: ['MLII', 'V5']`
- `Beat counts: {'+': 1, 'N': 2239, 'A': 33, 'V': 1}`

এখানে `rec.p_signal` হলো ভৌত মিলিভোল্ট (`mV`) মানের অ্যারে, `ann.sample` হলো কোন স্যাম্পল ইনডেক্সে হার্টবিট ঘটেছে তা এবং `ann.symbol` হলো সেই বিটের অ্যারিদমিয়া শ্রেণি।

### ৩.২ Rhythm-Level অ্যানোটেশনসহ ডেটাসেট (`afdb`)

`afdb`-তে প্রতি বিটের পরিবর্তে রিদম শুরুর/পরিবর্তনের অবস্থান `ann.aux_note` অ্যারেতে সংরক্ষিত থাকে:

```bash
cd /home/rejoyan/Desktop/ECG/project/CardioEdgeAI
.venv/bin/python -c "
import wfdb
ann = wfdb.rdann('data/raw/afdb/04015', 'atr')
print('Rhythm changes:', [(int(s), n) for s, n in zip(ann.sample, ann.aux_note) if n])
"
```

*উদাহরণ আউটপুট (`afdb/04015`):* `['(N', '(AFIB', '(N', '(AFIB', ...]` — প্রতিটি ট্যাগ পরবর্তী ট্যাগ না আসা পর্যন্ত চলমান রিদম নির্দেশ করে।

### ৩.৩ ওয়েভফর্ম ও অ্যানোটেশন গ্রাফ আকারে দেখা

```bash
cd /home/rejoyan/Desktop/ECG/project/CardioEdgeAI
.venv/bin/python -c "
import wfdb
rec = wfdb.rdrecord('data/raw/mitdb/100', sampfrom=0, sampto=2000)
ann = wfdb.rdann('data/raw/mitdb/100', 'atr', sampfrom=0, sampto=2000)
wfdb.plot_wfdb(record=rec, annotation=ann, title='MIT-BIH Record 100')
"
```

---

## ৪. কোড ও সিম্বল অনুযায়ী অ্যারিদমিয়া শনাক্তকরণ

### ৪.১ বিট অ্যানোটেশন সিম্বল (`ann.symbol` — `mitdb`, `svdb`, `incartdb`)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">সিম্বল</th>
    <th style="text-align: left;">পূর্ণ ক্লিনিক্যাল নাম</th>
    <th style="text-align: left;">AAMI EC57 সুপার-ক্লাস</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>N</code></td>
      <td style="text-align: left;">Normal sinus beat</td>
      <td style="text-align: left;"><code>N</code> (Normal)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>L</code></td>
      <td style="text-align: left;">Left Bundle Branch Block (<code>LBBB</code>)</td>
      <td style="text-align: left;"><code>N</code> (কন্ডাকশন ব্লক আলাদাভাবে বিবেচ্য)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>R</code></td>
      <td style="text-align: left;">Right Bundle Branch Block (<code>RBBB</code>)</td>
      <td style="text-align: left;"><code>N</code> (কন্ডাকশন ব্লক আলাদাভাবে বিবেচ্য)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>e</code>, <code>j</code></td>
      <td style="text-align: left;">Atrial / Nodal (Junctional) escape beat</td>
      <td style="text-align: left;"><code>N</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>A</code></td>
      <td style="text-align: left;">Atrial Premature Contraction (<code>PAC</code>)</td>
      <td style="text-align: left;"><code>S</code> (Supraventricular ectopic)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>a</code></td>
      <td style="text-align: left;">Aberrated atrial premature beat</td>
      <td style="text-align: left;"><code>S</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>J</code></td>
      <td style="text-align: left;">Nodal (Junctional) premature beat</td>
      <td style="text-align: left;"><code>S</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>S</code></td>
      <td style="text-align: left;">Supraventricular premature beat</td>
      <td style="text-align: left;"><code>S</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>V</code></td>
      <td style="text-align: left;">Premature Ventricular Contraction (<code>PVC</code>)</td>
      <td style="text-align: left;"><code>V</code> (Ventricular ectopic)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>E</code></td>
      <td style="text-align: left;">Ventricular escape beat</td>
      <td style="text-align: left;"><code>V</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>F</code></td>
      <td style="text-align: left;">Fusion of ventricular and normal beat</td>
      <td style="text-align: left;"><code>F</code> (Fusion)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>/</code></td>
      <td style="text-align: left;">Paced beat</td>
      <td style="text-align: left;"><code>Q</code> (Unknown / Paced)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>Q</code>, <code>f</code></td>
      <td style="text-align: left;">Unclassifiable / Fusion of paced and normal</td>
      <td style="text-align: left;"><code>Q</code></td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>+</code></td>
      <td style="text-align: left;">Rhythm change indicator (বিট নয়; <code>aux_note</code>-এর সাথে রিদম পরিবর্তন জানায়)</td>
      <td style="text-align: left;">মার্কার</td>
    </tr>
  </tbody>
</table>

### ৪.২ রিদম মার্কার (`ann.aux_note` — `afdb`, `mitdb`)

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">ট্যাগ</th>
    <th style="text-align: left;">অর্থ</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><code>(N</code></td>
      <td style="text-align: left;">Normal Sinus Rhythm</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(AFIB</code></td>
      <td style="text-align: left;">Atrial Fibrillation</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(AFL</code></td>
      <td style="text-align: left;">Atrial Flutter</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(J</code></td>
      <td style="text-align: left;">Nodal / Junctional Rhythm</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(B</code> / <code>(T</code></td>
      <td style="text-align: left;">Ventricular Bigeminy / Trigeminy</td>
    </tr>
    <tr>
      <td style="text-align: left;"><code>(VT</code></td>
      <td style="text-align: left;">Ventricular Tachycardia</td>
    </tr>
  </tbody>
</table>

### ৪.৩ CSV / TXT-ভিত্তিক ডেটাসেটে অ্যারিদমিয়া নির্ণয়ের পদ্ধতি

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead><tr>
    <th style="text-align: left;">ডেটাসেট</th>
    <th style="text-align: left;">লেবেল উৎস ফাইল</th>
    <th style="text-align: left;">অর্থ নির্ণয় করার নিয়ম</th>
  </tr></thead>
  <tbody>
    <tr>
      <td style="text-align: left;"><strong><code>ptbxl/</code></strong></td>
      <td style="text-align: left;"><a href="../data/raw/ptbxl/ptbxl_database.csv">ptbxl_database.csv</a></td>
      <td style="text-align: left;"><code>scp_codes</code> কলামের কোডগুলো (যেমন <code>&#x27;NORM&#x27;</code>, <code>&#x27;AFIB&#x27;</code>, <code>&#x27;PVC&#x27;</code>, <code>&#x27;STACH&#x27;</code>) <a href="../data/raw/ptbxl/scp_statements.csv">scp_statements.csv</a> থেকে মিলিয়ে পূর্ণ ডায়াগনসিস ও ক্যাটাগরি (<code>diagnostic</code>, <code>form</code>, <code>rhythm</code>) জানা যায়</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>chapman/</code> ও <code>cpsc2018/</code></strong></td>
      <td style="text-align: left;">প্রতিটি রেকর্ডের <code>.hea</code> (<code>#Dx:</code>)</td>
      <td style="text-align: left;"><code>#Dx:</code> লাইনের SNOMED-CT কোডগুলো <a href="../data/raw/chapman/ConditionNames_SNOMED-CT.csv">ConditionNames_SNOMED-CT.csv</a>-এ খুঁজে <code>Acronym Name</code> ও <code>Full Name</code> পাওয়া যায়</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>challenge2017/</code></strong></td>
      <td style="text-align: left;"><a href="../data/raw/challenge2017/REFERENCE-v3.csv">REFERENCE-v3.csv</a></td>
      <td style="text-align: left;">প্রতিটি রেকর্ডের পাশে এক অক্ষরের ক্লাস দেওয়া থাকে: <code>N</code> = Normal, <code>A</code> = Atrial Fibrillation (<code>AF</code>), <code>O</code> = Other rhythm, <code>~</code> = Noisy (প্রসেস করার অনুপযুক্ত)</td>
    </tr>
    <tr>
      <td style="text-align: left;"><strong><code>incartdb/</code></strong></td>
      <td style="text-align: left;"><a href="../data/raw/incartdb/files-patients-diagnoses.txt">files-patients-diagnoses.txt</a> ও <code>.atr</code></td>
      <td style="text-align: left;"><code>files-patients-diagnoses.txt</code>-এ রোগী-ভিত্তিক মূল ডায়াগনসিস (যেমন <code>Acute MI</code>, <code>Coronary artery disease</code>) এবং <code>.atr</code> ফাইলে প্রতি-বিটের অ্যানোটেশন থাকে</td>
    </tr>
  </tbody>
</table>
