# Raw ECG ডেটাসেট থেকে কমন ডেটাসেট তৈরির ধাপে ধাপে নির্দেশিকা (`data/raw/`)

এই ডিরেক্টরিতে **৯টি মূল আন্তর্জাতিক ECG ডেটাবেস** (`mitdb`, `ptbxl`, `afdb`, `chapman`, `svdb`, `incartdb`, `challenge2017`, `nstdb`, `cpsc2018`) এবং তাদের ডাউনলোডকৃত `.zip` আর্কাইভ সংরক্ষিত থাকে। এগুলো থেকে কীভাবে একীভূত **কমন ডেটাসেট** (`master_common.npz`, `master_rhythm.npz`, `master_train.npz`, `nstdb_noise.npz`, `nstdb_stress.npz`) তৈরি করবেন, কোনো ধাপ ব্যর্থ হলে কী করবেন, এবং কাজ শেষে সবকিছু ঠিক আছে কি না তা কীভাবে টেস্ট করবেন—তার সম্পূর্ণ ধাপ নিচে দেওয়া হলো।

---

## ১. এই ফোল্ডারে কী থাকে এবং কী তৈরি হয়

- **ইনপুট (`data/raw/`):**
  - ৯টি ফোল্ডার: `mitdb/`, `ptbxl/`, `afdb/`, `chapman/`, `svdb/`, `incartdb/`, `challenge2017/`, `nstdb/`, `cpsc2018/` (এবং চাইলে তাদের `.zip` ফাইল)।
- **আউটপুট (`data/processed/` ও `data/.cache/colab/`):**
  - `data/processed/master_common.npz` (`~2.7 GB`, `2,868,545` বিট) — সব ৮টি বিট/রিদম ডেটাবেসের অভিন্ন `360 Hz`, `0.5–40 Hz`, `Modified Lead II` মাস্টার ফাইল।
  - `data/processed/master_rhythm.npz` (`~525 MB`, `546,348` রো) — `6`-ক্লাস রিদম (`SR, AFIB, AFL, BRADY, TACHY, OTHER`) মডেলের ডেটাসেট।
  - `data/processed/nstdb_noise.npz` ও `data/processed/nstdb_stress.npz` — অগমেন্টেশন নয়েজ ব্যাংক ও SNR স্ট্রেস টেস্ট।
  - `data/.cache/colab/master_train.npz` (`~771 MB`, `770,441` রো) — Colab-এ `beat` ও `beat7` প্রশিক্ষণের স্লিম ফাইল।

---

## ২. দ্রুত পদ্ধতি (এক কমান্ডেই সম্পূর্ণ কাজ)

সবচেয়ে সহজ ও নিরাপদ উপায় হলো প্রজেক্ট রুট (`CardioEdgeAI/`) থেকে নিচের একটি কমান্ড চালানো। এটি নিজেই নিচের ১ থেকে ৭ নম্বর সব ধাপ ক্রমানুসারে করে এবং মাঝপথে থেমে গেলে পরের বার বাকি অংশ থেকেই শুরু করে:

```bash
cd CardioEdgeAI
./tools/build_common_all.sh
```

- **যদি `data/raw/`-তে কেবল `.zip` ফাইল থাকে (ফোল্ডার extract করা না থাকে):**
  ```bash
  ./tools/build_common_all.sh --extract
  ```
- **যদি আপনার পিসিতে RAM কম থাকে (`8 GB` বা তার কম):**
  ```bash
  ./tools/build_common_all.sh --workers 2
  ```

---

## ৩. ধাপে ধাপে বিস্তারিত নির্দেশিকা (কোন কমান্ড কখন ও কেন চালাবেন)

এক কমান্ডের পরিবর্তে প্রতিটি ধাপ নিজে আলাদা করে বুঝতে ও চালাতে চাইলে প্রজেক্ট রুট (`CardioEdgeAI/`) থেকে নিচের ক্রম অনুসরণ করুন (`python` এর বদলে `.venv/bin/python -I` ব্যবহার করা নিরাপদ):

### ধাপ ১: `.zip` আর্কাইভ আনপ্যাক করা *(যদি `data/raw/<name>/` ফোল্ডার না থাকে)*
```bash
.venv/bin/python -I src/data/extract_archives.py
```
- **কেন চালাবেন:** ডাউনলোডকৃত `.zip` ফাইলের ভেতরের বাড়তি বাইরের ফোল্ডার বাদ দিয়ে ঠিক `data/raw/<dataset>/` কাঠামোতে রেকর্ডগুলো বসায় (আগের একই সাইজের ফাইল থাকলে স্কিপ করে)।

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
- **কেন চালাবেন:** প্রতিটি ডেটাবেস ভিন্ন রেট (`128–500 Hz`) ও লিডে (`1/2/12`-lead) থাকে। এই স্ক্রিপ্টগুলো সবগুলোকে `Modified Lead II`, `360 Hz`, `0.5–40 Hz` ব্যান্ডপাস, Z-score নরমালাইজেশন এবং `360`-স্যাম্পল (`0.4s + 0.6s`) বিট উইন্ডো + `4 RR` ফিচারে রূপান্তর করে `data/.cache/common/<db>/` শার্ডে জমা করে।
- *(লক্ষ্য করুন: `convert_afdb.py`-তে `--workers` ফ্ল্যাগ প্রযোজ্য নয়।)*

### ধাপ ৩: NSTDB নয়েজ ব্যাংক ও স্ট্রেস টেস্ট তৈরি
```bash
.venv/bin/python -I src/data/convert_nstdb.py
```
- **কেন চালাবেন:** `nstdb` কোনো সাধারণ বিট ডেটাসেট নয়—এতে রয়েছে বাস্তব ইলেকট্রোড মোশন, পেশী নয়েজ ও বেসলাইন ওয়ান্ডার। তাই এটিকে `master_common.npz`-এ না মিশিয়ে আলাদা `data/processed/nstdb_noise.npz` (ট্রেইনিং অগমেন্টেশনের জন্য) এবং `nstdb_stress.npz` (SNR রোবাস্টনেস পরীক্ষার জন্য) বানায়।

### ধাপ ৪: ডুপ্লিকেট রেকর্ডিং শনাক্ত করা
```bash
.venv/bin/python -I src/data/duplicates.py
```
- **কেন চালাবেন:** `Chapman`, `CPSC 2018` ও `Challenge 2017`-এ কিছু অভিন্ন রেকর্ডিং একাধিক নামে রয়েছে। এই ধাপটি বাইট-হ্যাশ (`SHA256 / MD5`) মিলিয়ে `data/.cache/common/duplicates.json` তৈরি করে, যাতে ডুপ্লিকেট কপিগুলো Train ও Test উভয় ভাগে পড়ে `Data Leakage` না ঘটায়।

### ধাপ ৫: মাস্টার কমন ডেটাসেট (`master_common.npz`) নির্মাণ
```bash
.venv/bin/python -I src/data/build_master.py
.venv/bin/python -I src/data/duplicates.py
```
- **কেন চালাবেন:** `data/.cache/common/`-এর ৮টি ডেটাবেসের সব শার্ড একত্র করে রোগী-ভিত্তিক (`patient_id`) `fit / val / test` বিভাজনসহ মূল `data/processed/master_common.npz` (`~2.7 GB`) তৈরি করে। দ্বিতীয়বার `duplicates.py` চালালে মাস্টার স্প্লিটের সাথে ডুপ্লিকেট ম্যাচ আরও একবার নিশ্চিত হয়।

### ধাপ ৬: টাস্কভিত্তিক স্লিম ডেটাসেট (`beat/beat7` ও `rhythm`) তৈরি
```bash
.venv/bin/python -I src/data/slim_master.py --all
.venv/bin/python -I src/data/slim_master.py --rhythm --rhythm-out data/processed/master_rhythm.npz
```
- **কেন চালাবেন:** `2.7 GB` মাস্টার ফাইল Colab-এর `12.7 GB` RAM-এ সরাসরি লোড করলে মেমোরি চাপ তৈরি হয়। তাই লেবেলযুক্ত বিট নিয়ে `master_train.npz` (`beat` ৩-ক্লাস ও `beat7` ৭-ক্লাসের জন্য) এবং ২০-বিট ব্লকের ব্যালান্সড `master_rhythm.npz` (`6`-ক্লাস রিদমের জন্য) প্রস্তুত করা হয়।

---

## ৪. কোনো ধাপ Fail বা বন্ধ হয়ে গেলে কী কমান্ড চালাবেন?

| সমস্যা / এরর পরিস্থিতি | কারণ | যে কমান্ড চালাবেন ও সমাধান |
|---|---|---|
| **১. মাঝপথে Ctrl+C বা বিদ্যুৎ চলে গিয়ে প্রক্রিয়া বন্ধ হয়ে গেছে** | প্রক্রিয়া অসম্পূর্ণ অবস্থায় থেমে গেছে | আবার **`./tools/build_common_all.sh`** (বা অসম্পূর্ণ ডেটাবেসের `convert_<db>.py`) চালান। আগের সম্পন্ন শার্ডগুলো অটোমেটিক স্কিপ হয়ে বাকি অংশ থেকেই শুরু হবে। |
| **২. `Killed` / `MemoryError` (RAM শেষ হয়ে যাওয়া)** | একসাথে ৪টি ওয়ার্কার প্রসেস বেশি RAM নিচ্ছে | **`--workers 1`** বা **`--workers 2`** দিয়ে চালান:<br>`./tools/build_common_all.sh --workers 2`<br>অথবা নির্দিষ্ট বড় ডেটাবেসে: `.venv/bin/python -I src/data/convert_chapman.py --workers 1` |
| **৩. নির্দিষ্ট একটি ডেটাবেস করাপ্ট বা ভুল আউটপুট দিয়েছে** | অসম্পূর্ণ `.part` ফাইল বা পুরনো ক্যাশ | ওই ডেটাবেসে `--force` দিন:<br>`.venv/bin/python -I src/data/convert_<name>.py --force`<br>সবগুলো একদম শুরু থেকে বানাতে চাইলে: `./tools/build_common_all.sh --force` |
| **৪. `afdb` রেকর্ড মিসিং বা অসম্পূর্ণ ডাউনলোড** | PhysioNet থেকে `afdb` আনতে নেটওয়ার্ক বিরতি | `./tools/afdb_retry.sh` চালান (দ্রষ্টব্য: মূল PhysioNet-এই `afdb`-র `00735` ও `03665` রেকর্ডের সিগন্যাল `.dat` নেই, এটি স্বাভাবিক)। |
| **৫. `ModuleNotFoundError` বা লোকাল প্যাকেজ কনফ্লিক্ট** | ভুল Python বা `PYTHONPATH` দূষণ | সর্বদা `.venv/bin/python -I ...` দিয়ে প্রজেক্টের `CardioEdgeAI/` রুট থেকে চালান (`-I` আইসোলেশন মোড নিরাপদ রাখে)। |
| **৬. `archive not found` বা `missing directory` এরর** | `data/raw/`-এ `.zip` আনপ্যাক হয়নি | আগে `.venv/bin/python -I src/data/extract_archives.py` অথবা `--only <name>` চালান (আর `incartdb` সরাসরি `data/raw/incartdb/` ফোল্ডারে থাকা প্রয়োজন)। |

---

## ৫. কাজ শেষে সবকিছু ঠিক আছে কি না তা কীভাবে টেস্ট করবেন

সব ধাপ শেষ হওয়ার পর নিচের **৪টি যাচাই কমান্ড** চালিয়ে নিশ্চিত হবেন ডেটাসেটে কোনো ত্রুটি, `NaN`, বা `Data Leakage` নেই:

### ক) তৈরি হওয়া আউটপুট ফাইল চেক
```bash
ls -lh data/processed/ data/.cache/colab/
```
নিশ্চিত করুন নিচের ফাইলগুলো তৈরি হয়েছে (সাইজ আনুমানিক):
- `data/processed/master_common.npz` (`~2.7 GB`)
- `data/processed/master_rhythm.npz` (`~525 MB`)
- `data/processed/nstdb_noise.npz` (`~14 MB`) ও `nstdb_stress.npz` (`~54 MB`)
- `data/.cache/colab/master_train.npz` (`~771 MB`) ও `data/.cache/colab/master_rhythm.npz` (`~525 MB`)

### খ) মাস্টার ডেটাসেট ভ্যালিডেশন (২০+ ইনভ্যারিয়েন্ট চেক)
```bash
.venv/bin/python -I src/data/validate_master.py
```
- **যা পরীক্ষা করে:** সব স্কিমা কলাম, কোনো `NaN/Inf` আছে কি না, `patient_id` স্প্লিটে কোনো রোগী দুই ভাগে পড়েছে কি না, ডুপ্লিকেট রেকর্ড একই ভাগে আছে কি না এবং `MIT-BIH DS1/DS2` সংখ্যা হুবহু মিলছে কি না। এক্সিট কোড `0` হতে হবে।

### গ) কমন ফরম্যাট ও মাল্টি-টাস্ক ইউনিট টেস্ট
```bash
.venv/bin/python -I tests/test_common_format.py
.venv/bin/python -I tests/test_common_tasks.py
```
- **যা পরীক্ষা করে:** `test_common_format.py`-এর `15`টি টেস্ট (`all common-format tests passed`) এবং `test_common_tasks.py`-তে `beat`, `beat7` ও `rhythm` ডেটা লোডার, ক্লাস ওয়েট ও বিভাজন শতভাগ সঠিক আছে কি না।

### ঘ) ডেটাবেস অডিট ও মিক্সিং চেক
```bash
.venv/bin/python -I src/data/audit_master.py
.venv/bin/python -I src/evaluation/mixing_checks.py
```
- *(ঐচ্ছিক গভীর অডিট — `~৫ মিনিট` নেয়):* কাঁচা ফাইল থেকে `2,868,545`টি উইন্ডো পুনরায় বানিয়ে স্যাম্পল-বাই-স্যাম্পল মিলাতে চাইলে চালান:
  ```bash
  .venv/bin/python -I src/data/audit_all_records.py
  ```
  সফল হলে আউটপুট আসবে: **`ALL WINDOWS REBUILT`**।

---

**পরবর্তী ধাপ:** সব টেস্ট পাস করলে Google Colab-এ প্রশিক্ষণের জন্য `./tools/colab_bundle.sh` চালিয়ে `data/.cache/colab/` তৈরি করতে পারেন।
