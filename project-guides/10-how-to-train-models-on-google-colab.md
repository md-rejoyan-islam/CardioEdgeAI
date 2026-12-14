# Google Drive ও Google Colab ব্যবহার করে মডেল প্রশিক্ষণ ও ফলাফল পুনরুদ্ধার নির্দেশিকা

*স্থানীয় কম্পিউটারে প্রস্তুতকৃত কমন ডেটাসেট (`master_common.npz` → `master_train.npz` ও `master_rhythm.npz`) ব্যবহার করে Google Colab T4 GPU পরিবেশে ১৩টি মডেল (`beat`, `beat7`, ও `rhythm`) প্রশিক্ষণ, ফলাফল ডাউনলোড এবং স্থানীয় কম্পিউটারে Latency ও অপ্টিমাইজেশন যাচাই করার পূর্ণাঙ্গ কারিগরি প্রক্রিয়া।*

---

## এক নজরে সম্পূর্ণ কর্মপ্রবাহ

`স্থানীয় কম্পিউটারে বান্ডেল তৈরি (colab_bundle.sh)` → `Google Drive-এ আপলোড (My Drive/cardio_colab/)` → `Colab T4 GPU-তে প্রশিক্ষণ (Train_Common_Colab.ipynb)` → `ফলাফল বা live/ Zip ডাউনলোড` → `স্থানীয় কম্পিউটারে সমন্বয়, Latency পরিমাপ ও ওয়েব এক্সপোর্ট (colab_takeback.sh)`

---

## ধাপ ১: স্থানীয় কম্পিউটার থেকে আপলোড বান্ডেল তৈরি

মূল `master_common.npz` ফাইলের আকার `2.7 GB` (`2,868,545` বিট)। Colab পরিবেশে দ্রুত প্রশিক্ষণের জন্য `tools/colab_bundle.sh` স্ক্রিপ্টটি `src/data/slim_master.py` ব্যবহার করে প্রয়োজনীয় স্লিমড ডেটাসেট (`master_train.npz` ও `master_rhythm.npz`), NSTDB নয়েজ ব্যাংক এবং সর্বশেষ সোর্স কোড একটি ডিরেক্টরিতে প্রস্তুত করে।

`CardioEdgeAI/` ডিরেক্টরি থেকে কমান্ডটি নির্বাহ করুন:

```bash
tools/colab_bundle.sh
# ডেটাসেট নতুন করে তৈরি করতে চাইলে:
tools/colab_bundle.sh --rebuild
```

এই কমান্ডটি `data/.cache/colab/` ডিরেক্টরিতে **`~1.4 GB`** আকারের নিচের **৫টি প্রয়োজনীয় ফাইল** (এবং সর্বশেষ নোটবুক কপি) প্রস্তুত করে:

| ফাইল | আকার | বিবরণ |
|---|---|---|
| `master_train.npz` | `~771 MB` | `master_common.npz`-এর লেবেলযুক্ত `770,441` রো (`N, S, V, F, Q` ও `beat_sym` `L/R`) — `beat` ও `beat7` টাস্কের জন্য |
| `master_rhythm.npz` | `~525 MB` | ৬টি রিদম শ্রেণির (`SR, AFIB, AFL, BRADY, TACHY, OTHER`) ব্যালান্সড ২০-বিট ব্লক (`546,348` রো) — `rhythm` টাস্কের জন্য |
| `code.zip` | `~282 KB` | সর্বশেষ `src/`, `tools/`, `tests/`, `requirements.txt`, `README.md`, `docs/DATASETS.md` এবং `notebooks/Train_Common_Colab.ipynb` |
| `nstdb_noise.npz` | `~14 MB` | `--augment all` মোডের জন্য NSTDB নয়েজ ব্যাংক |
| `nstdb_stress.npz` | `~54 MB` | Robustness যাচাইয়ের জন্য NSTDB স্ট্রেস বিট |

*দ্রষ্টব্য: কোড বা নোটবুকে কোনো পরিবর্তন হলে Colab-এ আপলোডের পূর্বে পুনরায় `tools/colab_bundle.sh` নির্বাহ করে `code.zip` হালনাগাদ করতে হবে।*

---

## ধাপ ২: Google Drive ও Colab-এ ফাইল আপলোড

### ২.১ Google Drive পদ্ধতি (সুপারিশকৃত)

1. Google Drive-এর মূল ডিরেক্টরিতে **`cardio_colab`** নামে একটি ফোল্ডার তৈরি করুন (`My Drive/cardio_colab/`)।
2. `data/.cache/colab/` ডিরেক্টরি থেকে **`code.zip`**, **`master_train.npz`**, **`master_rhythm.npz`**, **`nstdb_noise.npz`**, এবং **`nstdb_stress.npz`** — এই **৫টি ফাইল** `My Drive/cardio_colab/` ফোল্ডারে আপলোড করুন।
   *(টাস্ক হিসেবে কেবল একক `beat` চালালে `master_rhythm.npz` প্রয়োজন হয় না, তবে ডিফল্ট `beat7+rhythm` বা `all` চালাতে ৫টি ফাইলই আবশ্যক।)*

### ২.২ বিকল্প পদ্ধতি (Drive মাউন্ট না হলে)

যদি ব্রাউজারের নিরাপত্তা সেটিংসের কারণে Colab Google Drive মাউন্ট করতে ব্যর্থ হয় (`credential propagation was unsuccessful`), তবে Colab-এর বাম পাশের **Files → Upload to session storage** (`/content/`) ব্যবহার করে সরাসরি ৫টি ফাইল আপলোড করা যায়। নোটবুকের প্রথম লোডার সেল Drive না পেলে স্বয়ংক্রিয়ভাবে `/content/` ডিরেক্টরি থেকে ফাইল গ্রহণ করে।

---

## ধাপ ৩: Google Colab-এ নোটবুক সেটআপ ও প্রশিক্ষণ

1. রিপোজিটরির **[notebooks/Train_Common_Colab.ipynb](../notebooks/Train_Common_Colab.ipynb)** ফাইলটি Google Colab-এ আপলোড বা ওপেন করুন।
2. **Cell 3 (`TASK`)** থেকে প্রয়োজনীয় টাস্ক নির্বাচন করুন (ডিফল্ট: **`beat7+rhythm`**; বিকল্প: `"all"`, `"beat"`, `"beat7"`, `"rhythm"`)।
3. প্রয়োজন অনুযায়ী **Cell 8 (`3a. Training Toggles`)** যাচাই করুন — ডিফল্টভাবে ১৩টি মডেলের সবই (৭ Neural: `6, 7, 8, 5, 10, 10kd, 9` এবং ৬ Classical: `1, 4l, 3l, 3x, 4r, 2`) Plain ও Augmented মোডে সক্রিয় রয়েছে, আর `RUN_DEPLOY` ও `RUN_DEPLOY_NOAUG` ঐচ্ছিক টগল হিসেবে বন্ধ আছে। দীর্ঘ সেশন ভাগ করে চালাতে চাইলে `MAX_MODELS_PER_SESSION` নির্ধারণ করা যায়।
4. মেনু থেকে **Runtime → Change runtime type → T4 GPU** নির্বাচন করে **Runtime → Run all** চালু করুন।

### নোটবুকের অভ্যন্তরীণ ধাপসমূহ

| সেল / ধাপ | কারিগরি কার্যক্রম | যাচাইয়ের মানদণ্ড |
|---|---|---|
| **প্রস্তুতি ও ডেটা যাচাই** | `wfdb`, `neurokit2` ইনস্টলেশন; `code.zip` আনপ্যাক, `sha256` মিলিয়ে ডেটা অখণ্ডতা পরীক্ষা এবং পূর্ববর্তী `live/` ফলাফল পুনরুদ্ধার | `OK — the same file as on Drive`; নির্বাচিত `TASK` অনুযায়ী `master_train.npz` ও `master_rhythm.npz` সঠিকভাবে লোড |
| **প্রশিক্ষণ কিউ (`run.sh`)** | Colab-এর `12.7 GB` RAM নিরাপদ রাখতে প্রতিটি টাস্ক (`beat7`, `rhythm`, ইত্যাদি) ও প্রতিটি মডেল পৃথক প্রসেসে চালানো; প্রতিটি মডেল শেষ হওয়ামাত্রই `save_live()` দ্বারা Drive `live/`-এ (`rsync` + `sync`) ফ্লাশ | প্রতি মডেল শেষে `END ...` এবং শেষে `ALL DONE` (বা সেশন সীমা দিলে `PAUSED AT`) প্রিন্ট ও ফলাফল Zip তৈরি |
| **ডিপ্লয় কিউ (`deploy.sh`)** | `RUN_DEPLOY` বা `RUN_DEPLOY_NOAUG` সক্রিয় থাকলে `DEPLOY_MODELS` (`6, 7, 8`) মডেলসমূহ `--deploy` মোডে (`MIT-BIH + SVDB` validation এবং `val_macro_f1` আর্লি-স্টপিং) প্রশিক্ষণ | `DEPLOY DONE` (অথবা টগল বন্ধ থাকলে `DEPLOY SKIPPED`) প্রিন্ট |
| **মনিটর সেল (`Cell 11`)** | প্রতি ১০ সেকেন্ডে `run.log` ও `deploy.log`-এর মূল লাইন এবং সম্পন্ন JSON ফলাফল প্রদর্শন; প্রশিক্ষণ ও ডিপ্লয় সম্পন্ন হওয়ামাত্র স্বয়ংক্রিয়ভাবে প্রস্থান | কাজ শেষে সেল নিজেই বন্ধ হয়ে অকারণে GPU কোটা ব্যয় প্রতিরোধ করে |

### সেশন বিচ্ছিন্ন হলে পুনরুদ্ধার প্রক্রিয়া

প্রতিটি মডেল (`trained_models/` অথবা `rhythm_models/`, JSON এবং অপ্টিমাইজড আর্টিফ্যাক্টসহ) সম্পন্ন হওয়ার সাথে সাথেই `My Drive/cardio_colab/live/` ডিরেক্টরিতে সংরক্ষিত হয়। কোনো কারণে Colab রানটাইম বিচ্ছিন্ন হলে বা `MAX_MODELS_PER_SESSION` পূরণ হয়ে থামলে পুনরায় **Runtime → Connect → Run all** চালালে ইতিমধ্যে সম্পন্ন মডেলগুলো স্কিপ হয়ে কেবল অবশিষ্ট মডেলগুলো থেকে পুনরায় কাজ শুরু হয়।

---

## ধাপ ৪: প্রশিক্ষিত মডেল ও ফলাফল ডাউনলোড

প্রশিক্ষণ সম্পন্ন হলে `My Drive/cardio_colab/` (অথবা `/content/`) ডিরেক্টরিতে নির্বাচিত `TASK` অনুযায়ী টাস্ক-ভিত্তিক ফলাফল Zip ফাইল এবং `live/` ব্যাকআপ তৈরি হয়:

| ডাউনলোডযোগ্য Zip / ফোল্ডার | সংরক্ষিত বিষয়বস্তু |
|---|---|
| **`cardio_results_beat7_plain.zip` / `aug.zip`** | ডিফল্ট `beat7+rhythm` (বা `all`) চালে `beat7` (`N, L, R, S, V, F, Q`) টাস্কের Plain ও Aug মডেল (`models/trained_models/`) এবং JSON রিপোর্ট |
| **`cardio_results_rhythm_plain.zip` / `aug.zip`** | ডিফল্ট `beat7+rhythm` (বা `all`) চালে `rhythm` (`6` শ্রেণি) টাস্কের Plain ও Aug মডেল (`models/rhythm_models/`) এবং `rhythm_*.json` রিপোর্ট |
| **`cardio_results_<task>_deploy.zip`** | `RUN_DEPLOY=True` হলে `--deploy` রানের ডিপ্লয় মডেল ও মেট্রিক্স (`*deploy*.json`) |
| **`My Drive/cardio_colab/live/` (`live-*.zip`)** | রিয়েল-টাইমে ১-বাই-১ সিঙ্ক হওয়া সর্বশেষ পূর্ণাঙ্গ মডেল ও ফলাফল (মাঝপথে থামলেও ব্যবহারযোগ্য) |

*(দ্রষ্টব্য: একক টাস্ক যেমন কেবল `TASK="beat"` বা `TASK="beat7"` চালালে Zip ফাইলের নামে `<task>_` প্রিফিক্স থাকে না — অর্থাৎ `cardio_results_plain.zip`, `cardio_results_aug.zip` ইত্যাদি নামে সংরক্ষিত হয়।)*

- **Drive ব্যবহার করলে:** `My Drive/cardio_colab/` ফোল্ডার থেকে প্রয়োজনীয় `.zip` ফাইলসমূহ (অথবা সম্পূর্ণ `live/` ফোল্ডারটি `live-*.zip` হিসেবে) স্থানীয় কম্পিউটারে ডাউনলোড করুন।
- **Session Storage ব্যবহার করলে:** Colab-এর বাম পাশের **Files** প্যানেল থেকে `/content/` ডিরেক্টরির `.zip` ফাইলগুলোর পাশে **`⋮` → Download** ক্লিক করুন।

---

## ধাপ ৫: স্থানীয় কম্পিউটারে পুনঃস্থাপন, Latency পরিমাপ ও ওয়েব যাচাই

Colab CPU ও TensorFlow ভার্সন স্থানীয় হার্ডওয়্যার থেকে ভিন্ন হওয়ায়, চূড়ান্ত প্রতিবেদনের Inference Latency সর্বদা স্থানীয় কম্পিউটারে পরিমাপ করা হয় এবং প্রয়োজনীয় `INT8` কোয়ান্টাইজেশন যাচাই করা হয়।

ডাউনলোড করা `.zip` ফাইলগুলো `~/Downloads/` বা `CardioEdgeAI/` ডিরেক্টরিতে রেখে নিচের কমান্ডসমূহ নির্বাহ করুন:

```bash
# সর্বাধিক সহজ পদ্ধতি (./ এবং ~/Downloads/-এর সব live-* ও cardio_results_* আর্কাইভ ক্রমানুসারে সমন্বয় করে):
tools/colab_takeback.sh

# অথবা নির্দিষ্ট আর্কাইভ ধরে:
tools/colab_takeback.sh ~/Downloads/live-*.zip
tools/colab_takeback.sh ~/Downloads/cardio_results_beat7_plain.zip
tools/colab_takeback.sh ~/Downloads/cardio_results_rhythm_plain.zip
```

এরপর অপ্টিমাইজেশন, রোবাস্টনেস মূল্যায়ন এবং ওয়েব ড্যাশবোর্ডে ফলাফল যাচাই করুন:

```bash
.venv/bin/python tools/optimize_models.py
.venv/bin/python tools/export_web_models.py
.venv/bin/python -I src/evaluation/noise_robustness.py [--tag aug]
.venv/bin/python -I src/evaluation/test_c_by_database.py [--tag aug]
.venv/bin/python -I src/evaluation/common_report.py
bash tools/launch_web.sh
```

চূড়ান্ত তুলনামূলক প্রতিবেদন `docs/COMMON_MODELS.md`, টাস্ক-ভিত্তিক প্রশিক্ষিত মডেল `models/trained_models/` ও `models/rhythm_models/`, অপ্টিমাইজড `INT8` ও হেডার আর্টিফ্যাক্ট `models/optimized_models/` এবং ওয়েব লাইভ অ্যানালাইজারে (`http://localhost:8080/`) উপলব্ধ হবে।
