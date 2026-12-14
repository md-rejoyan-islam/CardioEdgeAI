# Google Drive ও Google Colab ব্যবহার করে মডেল ট্রেইনিং ও ডাউনলোড নির্দেশিকা

*ল্যাপটপে প্রস্তুতকৃত কমন ডেটাসেট (`master_common.npz`) ব্যবহার করে Google Colab T4 GPU-তে মডেল ট্রেইন করা, ট্রেইন্ড মডেলসমূহ ডাউনলোড করা এবং ল্যাপটপে পুনঃস্থাপন করে Latency পরিমাপ করার পূর্ণাঙ্গ কারিগরি প্রক্রিয়া।*


---

## এক নজরে সম্পূর্ণ কর্মপ্রবাহ

`ল্যাপটপে বান্ডেল তৈরি (colab_bundle.sh)` → `Google Drive-এ আপলোড (My Drive/cardio_colab/)` → `Colab T4 GPU-তে ট্রেইনিং (Train_Common_Colab.ipynb)` → `ফলাফল Zip ডাউনলোড` → `ল্যাপটপে আনপ্যাক ও Latency পরিমাপ (colab_takeback.sh)`

---

## ধাপ ১: ল্যাপটপ থেকে আপলোড বান্ডেল তৈরি

মূল `master_common.npz` ফাইলের আকার `2.7 GB` (`2,868,545` বিট)। Colab-এ নিউরাল মডেল ট্রেইনিংয়ের জন্য শুধুমাত্র লেবেলযুক্ত `N / S / V` বিটগুলো (`761,274` বিট) প্রয়োজন হয়; তাই `tools/colab_bundle.sh` স্ক্রিপ্টটি `src/data/slim_master.py` ব্যবহার করে `~762 MB`-এর হালকা কপি তৈরি করে।

`CardioEdgeAI/` ডিরেক্টরি থেকে কমান্ডটি চালান:

```bash
tools/colab_bundle.sh
```

এই কমান্ডটি `data/.cache/colab/` ফোল্ডারে নিচের ৪টি ফাইল প্রস্তুত করে (`~830 MB`):

| ফাইল             | বিবরণ                                                                                                     |
| -------------------- | -------------------------------------------------------------------------------------------------------------- |
| `master_train.npz` | `master_common.npz`-এর `N / S / V` অংশ (`761,274` বিট)                                           |
| `code.zip`         | সর্বশেষ `src`, `tools`, `tests`, `notebooks/Train_Common_Colab.ipynb` ও ডকুমেন্টেশন |
| `nstdb_noise.npz`  | `--augment all` মোডের জন্য NSTDB নয়েজ ব্যাংক                                              |
| `nstdb_stress.npz` | Robustness যাচাইয়ের জন্য NSTDB স্ট্রেস বিট                                               |

*দ্রষ্টব্য: কোড বা নোটবুকে কোনো পরিবর্তন হলে Colab-এ আপলোডের আগে পুনরায় `tools/colab_bundle.sh` চালিয়ে `code.zip` হালনাগাদ করতে হবে।*

---

## ধাপ ২: Google Drive ও Colab-এ ফাইল আপলোড

### ২.১ Google Drive পদ্ধতি (সুপারিশকৃত)

1. Google Drive-এর মূল ডিরেক্টরিতে **`cardio_colab`** নামে একটি ফোল্ডার তৈরি করুন (`My Drive/cardio_colab/`)।
2. `data/.cache/colab/` থেকে **`code.zip`**, **`master_train.npz`**, **`nstdb_noise.npz`**, এবং **`nstdb_stress.npz`** ফাইল ৪টি `My Drive/cardio_colab/` ফোল্ডারে আপলোড করুন।
   *(ফোল্ডারের ভেতরের `parts/` বা `update/` বা পুরনো `.ipynb` কপি আপলোডের প্রয়োজন নেই।)*

### ২.২ বিকল্প পদ্ধতি (Drive মাউন্ট না হলে)

যদি ব্রাউজারের নিরাপত্তা সেটিংসের কারণে Colab Google Drive মাউন্ট করতে ব্যর্থ হয় (`credential propagation was unsuccessful`), তবে Colab-এর বাম পাশের **Files → Upload to session storage** (`/content/`) ব্যবহার করে সরাসরি ৪টি ফাইল আপলোড করা যায়। নোটবুকের প্রথম কোড সেলটি Drive না পেলে স্বয়ংক্রিয়ভাবে `/content/` থেকে ফাইল গ্রহণ করে।

---

## ধাপ ৩: Google Colab-এ নোটবুক সেটআপ ও ট্রেইনিং

1. রিপোজিটরির **[notebooks/Train_Common_Colab.ipynb](../notebooks/Train_Common_Colab.ipynb)** ফাইলটি Google Colab-এ আপলোড/ওপেন করুন।
2. মেনু থেকে **Runtime → Change runtime type → T4 GPU** নির্বাচন করুন।
3. **Runtime → Run all** চালু করুন।

### নোটবুকের ভেতর যা যা ঘটে

| সেল / ধাপ                                  | কারিগরি কাজ                                                                                                                                                                                     | যাচাইয়ের মানদণ্ড                                                                                                                       |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| **প্রিপারেশন ও যাচাই**     | `wfdb`, `neurokit2` ইনস্টল; Drive/Session থেকে `code.zip` আনপ্যাক ও `sha256` হ্যাশ মিলিয়ে ডেটা অখণ্ডতা যাচাই                                         | `OK — the same file as on Drive`; `761,274 N / S / V beats` (`fit 511,284`, `val 10,250`) এবং `class weights: N 0.046, S 0.585, V 0.24` |
| **ট্রেইনিং চেইন (`run.sh`)** | ব্যাকগ্রাউন্ড সেশনে (হ্যাং-আপ ছাড়া) ক্রমানুসারে Plain (`5, 6, 7, 8, 9, 10, 10kd`), Classical (`1..4r`) এবং `--augment all --tag aug` (`5..10kd` ও `1..4r`) ট্রেইন ও জিপ তৈরি | মনিটরে `ALL DONE` প্রিন্ট এবং `cardio_results_plain.zip` ও `cardio_results_aug.zip` তৈরি                                   |
| **ডিপ্লয় কিউ (`deploy.sh`)**    | `run.sh` শেষ হওয়ার পর `--deploy` (MIT-BIH + SVDB validation ও `val_macro_f1` early stopping) মোডে `6, 7, 8` ও `deploynoaug` ট্রেইন                                        | মনিটরে `DEPLOY DONE` প্রিন্ট এবং `cardio_results_deploy.zip` তৈরি                                                             |
| **মনিটর সেল**                      | প্রতি ১০ সেকেন্ডে `run.log` ও `deploy.log`-এর মূল লাইন এবং সম্পন্ন `.json` ফলাফল প্রদর্শন (সেশন সচল রাখে)                                | `ALL DONE` ও `DEPLOY DONE` দেখালে মনিটর স্টপ করা যায়                                                                        |

### সেশন বিচ্ছিন্ন হলে পুনরুদ্ধার প্রক্রিয়া

সম্পূর্ণ রান শেষ হতে T4 GPU-তে আনুমানিক ৪ ঘণ্টা লাগে। প্রতিটি মডেল সম্পন্ন হওয়ার সাথে সাথেই ফলাফল `My Drive/cardio_colab/live/` ফোল্ডারে ব্যাকআপ হয়। কোনো কারণে Colab রানটাইম বিচ্ছিন্ন হলে পুনরায় **Runtime → Connect** করে প্রথম থেকে সেলগুলো চালালে আগে সম্পন্ন হওয়া মডেলগুলো স্কিপ হয়ে অবশিষ্ট মডেল থেকে কাজ শুরু হয়।

---

## ধাপ ৪: ট্রেইন্ড মডেল ও রেজাল্ট ডাউনলোড

ট্রেইনিং সম্পন্ন হলে প্রতিটি জিপ ফাইলের ভেতরে ট্রেইনকৃত মডেল (`model.keras`, `float32.tflite`, `int8.tflite`) ও মেট্রিক্স ফাইল (`docs/common_results/*.json`) সংরক্ষিত থাকে:

| ডাউনলোডযোগ্য Zip ফাইল   | ভেতরে যা থাকে                                                                                                              |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| **`cardio_results_plain.zip`**  | Plain রানের `5..10kd` ও `1..4r` মডেল ও `.json` রেজাল্ট                                                        |
| **`cardio_results_aug.zip`**    | `--augment all --tag aug` রানের `5..10kd` ও `1..4r` মডেল ও `*_aug.json`                                            |
| **`cardio_results_deploy.zip`** | `--deploy` রানের `6, 7, 8` মডেল (`models/trained_models/deploy/`) ও `*_deploy.json` / `*_deploynoaug.json` রেজাল্ট |

- **Drive ব্যবহার করলে:** `My Drive/cardio_colab/` ফোল্ডার থেকে তিনটি `.zip` ফাইল সরাসরি ল্যাপটপে ডাউনলোড করুন। *(নোট: `deploynoaug`-এর মডেল ওয়েট প্রয়োজন হলে সেটি `My Drive/cardio_colab/live/models/.../deploynoaug/` থেকে সংগ্রহ করা যায়।)*
- **Session Storage ব্যবহার করলে:** Colab-এর বাম পাশের **Files** প্যানেল থেকে `/content/` ডিরেক্টরির `.zip` ফাইলগুলোর পাশে **`⋮` → Download** ক্লিক করুন।

---

## ধাপ ৫: ল্যাপটপে পুনঃস্থাপন ও Latency পরিমাপ

Colab CPU ও TensorFlow ভার্সন ল্যাপটপের থেকে ভিন্ন হওয়ায়, চূড়ান্ত রিপোর্টের Latency সবসময় ল্যাপটপে পরিমাপ করা হয়। পাশাপাশি Colab-এ কোনো গ্রাফ INT8 কোয়ান্টাইজ না হয়ে থাকলে ল্যাপটপে তা সম্পন্ন করা হয়।

ডাউনলোড করা `.zip` ফাইলগুলো `CardioEdgeAI/` মূল ফোল্ডারে রেখে নিচের কমান্ডগুলো চালান:

```bash
tools/colab_takeback.sh cardio_results_plain.zip
tools/colab_takeback.sh cardio_results_aug.zip --tag aug
tools/colab_takeback.sh cardio_results_deploy.zip --tag deploy
```

এরপর রিপোর্ট ও অতিরিক্ত যাচাই স্ক্রিপ্টগুলো চালান:

```bash
.venv/bin/python -I src/evaluation/noise_robustness.py
.venv/bin/python -I src/evaluation/noise_robustness.py --tag aug
.venv/bin/python -I src/evaluation/test_c_by_database.py
.venv/bin/python -I src/evaluation/test_c_by_database.py --tag aug
.venv/bin/python -I src/evaluation/common_report.py
```

চূড়ান্ত তুলনামূলক ফলাফল `docs/COMMON_MODELS.md` এবং ডিভাইস-উপযোগী মডেল `models/trained_models/deploy/<model>/int8.tflite`-এ সংরক্ষিত হবে।
