# `data/` ডিরেক্টরি গাইড (`raw`, `processed`, ও `.cache`)

এই ফোল্ডারটিতে `CardioEdgeAI` প্রজেক্টের সম্পূর্ণ ডেটা লাইফসাইকেল সংরক্ষিত থাকে — **কাঁচা ডেটাবেস (`raw/`)**, **চূড়ান্ত প্রসেসকৃত ডেটাসেট (`processed/`)**, এবং **অভ্যন্তরীণ কনভার্শন/Colab/বিল্ড ক্যাশ (`.cache/`)**। *(বড় ডেটা ও ক্যাশ ফাইল `.gitignore`-এ বাদ রাখা হয়েছে; কেবল কাঠামো ও নির্দেশিকা ফাইল গিটে সংরক্ষিত থাকে।)*

---

## ১. প্রধান সাবফোল্ডারগুলোর সারসংক্ষেপ

| ফোল্ডার | আনুমানিক আকার | ভূমিকা |
|---|---|---|
| **`data/raw/`** | `~7.3 GB` *(zip সহ)* | ৯টি আন্তর্জাতিক ECG ডেটাবেসের কাঁচা ফাইল (`.dat`, `.hea`, `.atr`, `.mat`, `.csv`, `.zip`)। বিস্তারিত ও কমান্ডসমূহ [`data/raw/README.md`](raw/README.md) নথিতে উল্লেখ রয়েছে। |
| **`data/processed/`** | `~2.9 GB` | কাঁচা ডেটা প্রসেস করে তৈরি চূড়ান্ত একীভূত `.npz` ডেটাসেটসমূহ (যা সরাসরি মডেল ট্রেইনিং ও মূল্যায়ন পড়ে)। |
| **`data/.cache/`** | `~8.1 GB` | কনভার্শন শার্ড, কম-RAM মেমোরি-ম্যাপ বাফার, Colab বান্ডেল, TFLite Micro বিল্ড এবং লোকাল ট্রেইনিং লগ। |

---

## ২. প্রতিটি ফোল্ডার ও ভেতরের ফাইলগুলোর কাজ

### ২.১ `data/raw/` (কাঁচা ডেটা উৎস)
- `mitdb/`, `ptbxl/`, `afdb/`, `chapman/`, `svdb/`, `incartdb/`, `challenge2017/`, `nstdb/`, `cpsc2018/`: প্রতিটি পাবলিক ECG ডেটাবেসের মূল ডাউনলোডকৃত রেকর্ডিং।
- `*.zip`: মূল আর্কাইভ ফাইল (`src/data/extract_archives.py` অথবা `./tools/build_common_all.sh --extract` দিয়ে আনপ্যাক হয়)।
- **`README.md`:** ৯টি ডেটাবেস থেকে কমন ডেটাসেট নির্মাণ, ত্রুটি সমাধান ও যাচাইয়ের পূর্ণ কারিগরি নির্দেশিকা ([`raw/README.md`](raw/README.md))।

### ২.২ `data/processed/` (চূড়ান্ত প্রসেসকৃত ডেটাসেট)
| ফাইল | আকার | কীভাবে তৈরি হয় | কী কাজে লাগে |
|---|---|---|---|
| **`master_common.npz`** | `~2.7 GB` | `src/data/build_master.py` | ৮টি ডেটাবেস মিলিয়ে `2,868,545`টি বিট (`Modified Lead II`, `360 Hz`, `0.5–40 Hz`, রোগী-ভিত্তিক স্প্লিট)। |
| **`master_rhythm.npz`** | `~412 MB` (`data/.cache/colab/`) | `src/data/slim_master.py --rhythm` *(বা `--rhythm-out data/processed/master_rhythm.npz`)* | ৪-ক্লাস রিদম (`SR, AFIB, AFL, OTHER`; Rate থেকে পৃথক, discordant ডুপ্লিকেট বাদ) টাস্কের জন্য ব্যালান্সড ২০-বিট ব্লকের `336,036` রো। |
| **`nstdb_noise.npz`** | `~14 MB` | `src/data/convert_nstdb.py` | বাস্তব ইলেকট্রোড মোশন (`em`), EMG (`ma`) ও বেসলাইন ওয়ান্ডার (`bw`) নয়েজ ব্যাংক (`--augment all,shift`-এর জন্য)। |
| **`nstdb_stress.npz`** | `~54 MB` | `src/data/convert_nstdb.py` | `-6` থেকে `24 dB` SNR-যুক্ত নয়েজ স্ট্রেস বিট (`noise_robustness.py` পরীক্ষার জন্য)। |
| **`mitbih_nsv.npz`** | `~99 MB` | `src/data/preprocess.py` | প্রাথমিক `v1` MIT-BIH (`N/S/V`) পাইপলাইনের ডেটাসেট। |

### ২.৩ `data/.cache/` (অভ্যন্তরীণ ক্যাশ, Colab বান্ডেল ও লগ)
| সাবফোল্ডার / ফাইল | আকার | কীভাবে তৈরি হয় | কাজ ও ডিলিটযোগ্যতা |
|---|---|---|---|
| **`common/`** (`master_X.npy` `~3.9 GB`, `duplicates.json`, `audit_all_records.json`, `mitdb/..afdb/` শার্ড `~2.7 GB`) | `~6.6 GB` | `tools/build_common_all.sh` বা `convert_*.py` + `build_master.py` | `master_X.npy` কম RAM-এ `master_common.npz` পড়তে (`mmap_x=True`) সাহায্য করে; শার্ডগুলো পুনরায় কনভার্ট এড়িয়ে রিজিউম দেয়; `duplicates.json` ডেটা-লিকেজ রোধ করে। **রাখা জরুরি।** |
| **`colab/`** (`master_train.npz` `~771 MB`, `master_rhythm.npz` `~412 MB`, `code.zip`, `nstdb_*.npz`, `Train_Common_Colab.ipynb`) | `~1.3 GB` | `tools/colab_bundle.sh` ও `slim_master.py` | Google Drive (`My Drive/cardio_colab/`)-এ আপলোডের স্লিম বান্ডেল। লোকাল `--task rhythm`-ও এটি ব্যবহার করতে পারে। Colab চালালে **রাখা জরুরি** (`colab_bundle.sh`-এ পুনর্গঠনযোগ্য)। |
| **`scratch/`** (`tflm/` `~69 MB`, `ino_check/`) | `~69 MB` | `tools/tflm_build.sh` ও `tools/ino_syntax_check.sh` | TFLite Micro C++ লাইব্রেরি ও `arena` বাইনারি (যাতে `tflm_arena.py` RAM মাপে এবং `ino_syntax_check.sh` `.ino` যাচাই করে)। **ডিলিট করা নিরাপদ** (`tflm_build.sh`-এ আবার তৈরি হয়)। |
| **`train_logs/`** (`plain.log`, `aug.log`, ইত্যাদি) | `< 1 MB` | `tools/train_common_all.sh` | লোকাল ট্রেইনিং রানের ইতিহাস ও ডিবাগ লগ। **ডিলিট করা নিরাপদ।** |

---

## ৩. এক নজরে ডেটা তৈরির মূল কমান্ড

```bash
cd CardioEdgeAI

# ১) raw/ থেকে processed/ ও .cache/common/ সব ডেটাসেট তৈরি (রিজিউম সমর্থিত):
./tools/build_common_all.sh

# ২) Google Colab-এ আপলোডের জন্য .cache/colab/ বান্ডেল আপডেট:
bash tools/colab_bundle.sh

# ৩) C++ TFLM Arena ও ফার্মওয়্যার সিনট্যাক্স চেকের জন্য .cache/scratch/tflm/ তৈরি:
./tools/tflm_build.sh
./tools/ino_syntax_check.sh
```
