# Raw ECG ডেটাসেট থেকে কমন ডেটাসেট তৈরির ধাপে ধাপে নির্দেশিকা (`data/raw/`)

এই ডিরেক্টরিতে **৯টি আন্তর্জাতিক ECG ডেটাবেস** (`mitdb`, `ptbxl`, `afdb`, `chapman`, `svdb`, `incartdb`, `challenge2017`, `nstdb`, `cpsc2018`) এবং সংশ্লিষ্ট `.zip` আর্কাইভসমূহ সংরক্ষিত রয়েছে। এগুলো থেকে কীভাবে একীভূত **কমন ডেটাসেট** (`master_common.npz`, `master_rhythm.npz`, `master_train.npz`, `nstdb_noise.npz`, `nstdb_stress.npz`) প্রস্তুত করা উচিত, কোনো ধাপ ব্যর্থ হলে কী প্রতিকার গ্রহণ করতে হবে, এবং কাজ শেষে ডেটার অখণ্ডতা কীভাবে যাচাই করা হবে—তার সম্পূর্ণ বিবরণ নিচে দেওয়া হলো।

---

## ১. এই ফোল্ডারে কী থাকে এবং কী তৈরি হয়

- **ইনপুট (`data/raw/`):**
  - ৯টি ফোল্ডার: `mitdb/`, `ptbxl/`, `afdb/`, `chapman/`, `svdb/`, `incartdb/`, `challenge2017/`, `nstdb/`, `cpsc2018/` (এবং চাইলে তাদের `.zip` ফাইল)।
- **আউটপুট (`data/processed/` ও `data/.cache/colab/`):**
  - `data/processed/master_common.npz` (`~2.7 GB`, `2,868,545` বিট) — সব ৮টি বিট/রিদম ডেটাবেসের অভিন্ন `360 Hz`, `0.5–40 Hz`, `Modified Lead II` মাস্টার ফাইল।
  - `data/processed/master_rhythm.npz` (`~412 MB`, `336,036` রো) — `4`-ক্লাস রিদম (`SR, AFIB, AFL, OTHER`; discordant `Chapman` ডুপ্লিকেট বাদ) মডেলের ডেটাসেট।
  - `data/processed/nstdb_noise.npz` ও `data/processed/nstdb_stress.npz` — অগমেন্টেশন নয়েজ ব্যাংক ও SNR স্ট্রেস টেস্ট।
  - `data/.cache/colab/master_train.npz` (`~771 MB`, `770,441` রো) — Colab-এ `beat` ও `beat7` প্রশিক্ষণের স্লিম ফাইল।

---

## ২. দ্রুত পদ্ধতি (এক কমান্ডেই সম্পূর্ণ কাজ)

সবচেয়ে নির্ভরযোগ্য ও নিরাপদ উপায় হলো প্রজেক্ট রুট (`CardioEdgeAI/`) থেকে নিচের কমান্ডটি নির্বাহ করা। স্ক্রিপ্টটি স্বয়ংক্রিয়ভাবে ১ থেকে ৭ নম্বর পর্যন্ত সব ধাপ ক্রমানুসারে সম্পন্ন করে এবং মাঝপথে থেমে গেলে পরবর্তী রানে অসম্পূর্ণ অংশ থেকেই পুনরায় শুরু করে:

```bash
cd CardioEdgeAI
./tools/build_common_all.sh
```

- **যদি `data/raw/` ডিরেক্টরিতে কেবল `.zip` ফাইল থাকে (ফোল্ডার আনপ্যাক করা না থাকে):**
  ```bash
  ./tools/build_common_all.sh --extract
  ```
- **কম্পিউটারে RAM সীমিত থাকলে (`8 GB` বা তার কম), ওয়ার্কার সংখ্যা কমিয়ে চালানো উচিত:**
  ```bash
  ./tools/build_common_all.sh --workers 2
  ```

---

## ৩. ধাপে ধাপে বিস্তারিত প্রক্রিয়া (কোন কমান্ড কখন ও কেন নির্বাহযোগ্য)

একক কমান্ডের পরিবর্তে প্রতিটি ধাপ পৃথকভাবে নির্বাহ করতে হলে প্রজেক্ট রুট (`CardioEdgeAI/`) থেকে নিচের ক্রম অনুসরণ করা উচিত (প্যাকেজ আইসোলেশনের জন্য `python`-এর পরিবর্তে `.venv/bin/python -I` ব্যবহার করা বাঞ্ছনীয়):

### ধাপ ১: `.zip` আর্কাইভ আনপ্যাক করা *(যদি `data/raw/<name>/` ফোল্ডার না থাকে)*
```bash
.venv/bin/python -I src/data/extract_archives.py
```
- **প্রয়োজনীয়তা ও বাস্তবায়ন:** ডাউনলোডকৃত `.zip` ফাইলের অতিরিক্ত বাইরের ফোল্ডার স্তর বাদ দিয়ে সরাসরি `data/raw/<dataset>/` কাঠামোতে রেকর্ডগুলো স্থাপন করা উচিত; একই আকারের বিদ্যমান ফাইল থাকলে স্ক্রিপ্টটি তা স্বয়ংক্রিয়ভাবে এড়িয়ে যায়।

### ধাপ ২: ৮টি বিট ও রিদম ডেটাবেসকে কমন ফরম্যাটে কনভার্ট করা
```bash
.venv/bin/python -I src/data/convert_mitdb.py --workers 4
.venv/bin/python -I src/data/convert_svdb.py --workers 4
.venv/bin/python -I src/data/convert_incartdb.py --workers 4
.venv/bin/python -I src/data/convert_ptbxl.py --workers 4
.venv/bin/python -I src/data/convert_chapman.py --workers 4
.venv/bin/python -I src/data/convert_cpsc2018.py --workers 4
.venv/bin/python -I src/data/convert_challenge2017.py --workers 4
.venv/bin/python -I src/data/convert_afdb.py
```
- **প্রয়োজনীয়তা ও বাস্তবায়ন:** প্রতিটি ডেটাবেস ভিন্ন স্যাম্পলিং রেট (`128–500 Hz`) ও লিডে (`1/2/12`-lead) থাকে বলে সব সিগন্যালকে অভিন্ন কাঠামোয় আনা আবশ্যক। সেই অনুযায়ী এই স্ক্রিপ্টগুলো সব ডেটাকে `Modified Lead II`, `360 Hz`, `0.5–40 Hz` ব্যান্ড-পাস, Z-score নরমালাইজেশন এবং `360`-স্যাম্পল (`0.4s + 0.6s`) বিট উইন্ডো + `4 RR` ফিচারে রূপান্তর করে `data/.cache/common/<db>/` শার্ডে সংরক্ষণ করে।
- *(দ্রষ্টব্য: `convert_afdb.py` স্ক্রিপ্টে `--workers` ফ্ল্যাগ প্রযোজ্য নয়।)*

### ধাপ ৩: NSTDB নয়েজ ব্যাংক ও স্ট্রেস টেস্ট তৈরি
```bash
.venv/bin/python -I src/data/convert_nstdb.py
```
- **প্রয়োজনীয়তা ও বাস্তবায়ন:** `nstdb` কোনো সাধারণ বিট ডেটাসেট নয়—এতে প্রকৃত ইলেকট্রোড মোশন, পেশী নয়েজ ও বেসলাইন ওয়ান্ডার রয়েছে। তাই এটিকে `master_common.npz`-এ না মিশিয়ে পৃথকভাবে `data/processed/nstdb_noise.npz` (ট্রেইনিং অগমেন্টেশনের জন্য) ও `data/processed/nstdb_stress.npz` (SNR রোবাস্টনেস পরীক্ষার জন্য) হিসেবে প্রস্তুত করা হয়।

### ধাপ ৪: ডুপ্লিকেট রেকর্ডিং শনাক্ত করা
```bash
.venv/bin/python -I src/data/duplicates.py
```
- **প্রয়োজনীয়তা ও বাস্তবায়ন:** `Chapman`, `CPSC 2018` ও `Challenge 2017`-এ কিছু অভিন্ন রেকর্ডিং একাধিক নামে উপস্থিত থাকে। এই ধাপে বাইট-হ্যাশ (`SHA256 / MD5`) মিলিয়ে `data/.cache/common/duplicates.json` তৈরি করা হয়, যাতে ডুপ্লিকেট কপিগুলো Train ও Test উভয় ভাগে পড়ে `Data Leakage` না ঘটায়।

### ধাপ ৫: মাস্টার কমন ডেটাসেট (`master_common.npz`) নির্মাণ
```bash
.venv/bin/python -I src/data/build_master.py
.venv/bin/python -I src/data/duplicates.py
```
- **প্রয়োজনীয়তা ও বাস্তবায়ন:** `data/.cache/common/`-এর ৮টি ডেটাবেসের সব শার্ড একত্র করে রোগী-ভিত্তিক (`patient_id`) `fit / val / test` বিভাজনসহ মূল `data/processed/master_common.npz` (`~2.7 GB`) গঠন করা হয়। দ্বিতীয়বার `duplicates.py` নির্বাহ করলে মাস্টার স্প্লিটের সাথে ডুপ্লিকেট ম্যাচ চূড়ান্তভাবে নিশ্চিত হয়।

### ধাপ ৬: টাস্কভিত্তিক স্লিম ডেটাসেট (`beat/beat7` ও `rhythm`) তৈরি
```bash
.venv/bin/python -I src/data/slim_master.py --all
.venv/bin/python -I src/data/slim_master.py --rhythm --rhythm-out data/processed/master_rhythm.npz
```
- **প্রয়োজনীয়তা ও বাস্তবায়ন:** `2.7 GB` মাস্টার ফাইল Colab-এর `12.7 GB` RAM-এ সরাসরি লোড করলে মেমোরি চাপ তৈরি হতে পারে। তাই লেবেলযুক্ত বিট নিয়ে `master_train.npz` (`beat` ৩-ক্লাস ও `beat7` ৭-ক্লাসের জন্য) এবং ২০-বিট ব্লকের ব্যালান্সড `master_rhythm.npz` (`4`-ক্লাস রিদমের জন্য) প্রস্তুত করা হয়।

---

## ৪. কোনো ধাপ বিঘ্নিত বা ব্যর্থ হলে করণীয় সতর্কতা ও প্রতিকার

| সমস্যা / ত্রুটির ধরন | সম্ভাব্য কারণ | প্রযোজ্য প্রতিকার ও লক্ষ্যণীয় বিষয় |
|---|---|---|
| **১. মাঝপথে প্রক্রিয়া বিচ্ছিন্ন হওয়া (`Ctrl+C` / বিদ্যুৎ বিভ্রাট)** | কনভার্শন অসম্পূর্ণ অবস্থায় থেমে গেছে | পুনরায় **`./tools/build_common_all.sh`** (বা অসম্পূর্ণ ডেটাবেসের `convert_<db>.py`) নির্বাহ করা উচিত; পূর্বে সম্পন্ন শার্ডগুলো স্বয়ংক্রিয়ভাবে এড়িয়ে যাওয়া হয়। |
| **২. `Killed` / `MemoryError` (RAM সীমা অতিক্রম)** | একাধিক ওয়ার্কার প্রসেস অতিরিক্ত RAM গ্রহণ করছে | যদি RAM সীমিত হয়, তবে **`--workers 1`** বা **`--workers 2`** নির্ধারণ করা আবশ্যক: `./tools/build_common_all.sh --workers 2` অথবা নির্দিষ্ট ডেটাবেসে `--workers 1`। |
| **৩. নির্দিষ্ট কোনো ডেটাবেসে ত্রুটিপূর্ণ আউটপুট** | অসম্পূর্ণ `.part` ফাইল বা পুরোনো ক্যাশ | সংশ্লিষ্ট ডেটাবেসে `--force` ফ্ল্যাগ দিয়ে পুনঃকনভার্ট করা উচিত (`.venv/bin/python -I src/data/convert_<name>.py --force`), অথবা সম্পূর্ণ পুনর্গঠনের জন্য `./tools/build_common_all.sh --force`। |
| **৪. `afdb` রেকর্ড মিসিং বা অসম্পূর্ণ ডাউনলোড** | PhysioNet থেকে `afdb` সংগ্রহে নেটওয়ার্ক বিরতি | `./tools/afdb_retry.sh` নির্বাহ করা উচিত (উল্লেখ্য, মূল PhysioNet-এই `afdb`-র `00735` ও `03665` রেকর্ডের `.dat` সিগন্যাল ফাইল অনুপস্থিত)। |
| **৫. `ModuleNotFoundError` বা প্যাকেজ কনফ্লিক্ট** | ভুল Python বা `PYTHONPATH` দূষণ | সর্বদা প্রজেক্ট রুট (`CardioEdgeAI/`) থেকে `.venv/bin/python -I ...` আইসোলেশন মোড ব্যবহার করা উচিত। |
| **৬. `archive not found` বা `missing directory` ত্রুটি** | `data/raw/` ডিরেক্টরিতে `.zip` আনপ্যাক হয়নি | পূর্বে `.venv/bin/python -I src/data/extract_archives.py` বা `--only <name>` নির্বাহ করা আবশ্যক (`incartdb` সরাসরি `data/raw/incartdb/` ফোল্ডারে থাকা প্রয়োজন)। |

---

## ৫. কাজ শেষে ডেটা অখণ্ডতা যাচাই পদ্ধতি

সব ধাপ সম্পন্ন হওয়ার পর নিচের **৪টি যাচাই কমান্ড** চালিয়ে নিশ্চিত করা উচিত যে ডেটাসেটে কোনো ত্রুটি, `NaN`, বা `Data Leakage` নেই:

### ক) উৎপন্ন আউটপুট ফাইল যাচাই
```bash
ls -lh data/processed/ data/.cache/colab/
```
নিশ্চিত করতে হবে যে নিচের ফাইলগুলো সঠিকভাবে তৈরি হয়েছে (সাইজ আনুমানিক):
- `data/processed/master_common.npz` (`~2.7 GB`)
- `data/processed/master_rhythm.npz` (`~412 MB`)
- `data/processed/nstdb_noise.npz` (`~14 MB`) ও `nstdb_stress.npz` (`~54 MB`)
- `data/.cache/colab/master_train.npz` (`~771 MB`) ও `data/.cache/colab/master_rhythm.npz` (`~412 MB`)

### খ) মাস্টার ডেটাসেট ভ্যালিডেশন (`২০+` ইনভ্যারিয়েন্ট চেক)
```bash
.venv/bin/python -I src/data/validate_master.py
```
- **যাচাই ক্ষেত্র:** সব স্কিমা কলাম, `NaN/Inf` অনুপস্থিতি, `patient_id` স্প্লিটে রোগী-বিচ্ছিন্নতা, ডুপ্লিকেট রেকর্ডের অভিন্ন স্প্লিট ও `MIT-BIH DS1/DS2` সংখ্যার মিল যাচাই করে (`exit code 0` প্রত্যাশিত)।

### গ) কমন ফরম্যাট ও মাল্টি-টাস্ক ইউনিট টেস্ট
```bash
.venv/bin/python -I tests/test_common_format.py
.venv/bin/python -I tests/test_common_tasks.py
```
- **যাচাই ক্ষেত্র:** `test_common_format.py`-এর `15`টি টেস্ট (`all common-format tests passed`) এবং `test_common_tasks.py`-তে `beat`, `beat7` ও `rhythm` ডেটা লোডার, ক্লাস ওয়েট ও বিভাজন যাচাই করে।

### ঘ) ডেটাবেস অডিট ও মিক্সিং চেক
```bash
.venv/bin/python -I src/data/audit_master.py
.venv/bin/python -I src/evaluation/mixing_checks.py
```
- *(ঐচ্ছিক পূর্ণ অডিট — `~৫ মিনিট` সময়সাপেক্ষ):* কাঁচা ফাইল থেকে `2,868,545`টি উইন্ডো পুনরায় তৈরি করে স্যাম্পল-বাই-স্যাম্পল মিল যাচাইয়ের জন্য নিচের কমান্ডটি নির্বাহ করা যায়:
  ```bash
  .venv/bin/python -I src/data/audit_all_records.py
  ```
  সফল হলে **`ALL WINDOWS REBUILT`** বার্তা প্রদর্শিত হয়।

---

**পরবর্তী ধাপ:** সব যাচাই সম্পন্ন হলে Google Colab-এ প্রশিক্ষণের জন্য `./tools/colab_bundle.sh` চালিয়ে `data/.cache/colab/` বান্ডেল প্রস্তুত করা হবে।
