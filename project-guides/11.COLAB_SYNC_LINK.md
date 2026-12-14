# বর্তমান Colab সংযোগ ব্যবস্থা (ল্যাপটপ ↔ Google Drive ↔ Google Colab)

*ল্যাপটপ, Google Drive (`My Drive/cardio_colab/`), এবং Google Colab রানটাইমের (`/content/CardioEdgeAI/`) মধ্যে কোড, ডেটাসেট এবং ট্রেইন্ড মডেল কীভাবে সংযুক্ত থাকে ও আদান-প্রদান হয় তার কারিগরি আর্কিটেকচার।*

---

## সামগ্রিক সংযোগ প্রবাহ

```text
[ ল্যাপটপ: CardioEdgeAI/ ]
        │
        ├── tools/colab_bundle.sh ──► code.zip + master_train.npz + nstdb_*.npz
        │                                       │
        ▼                                       ▼
[ Google Drive: My Drive/cardio_colab/ ] ◄──────┘  (বা ফলব্যাক: Colab /content/)
        │                                       ▲
        │ (সেল ১–২: /content/CardioEdgeAI/-এ     │ (প্রতি মডেল শেষে live/ ব্যাকআপ
        │  আনপ্যাক ও কপি, sha256 যাচাই)         │  এবং শেষে ৩টি result .zip)
        ▼                                       │
[ Google Colab GPU: /content/CardioEdgeAI/ ] ───┘
        │
        ▼  (৩টি .zip ডাউনলোড → ল্যাপটপে tools/colab_takeback.sh)
[ ল্যাপটপ: models/trained_models/ (মডেল ও .json একসাথে) ]
```

---

## সংযোগের ৩টি মূল ধাপ

### ১. কোড ও ডেটা যাওয়ার লিংক (`tools/colab_bundle.sh` → `My Drive/cardio_colab/`)

- ল্যাপটপে `tools/colab_bundle.sh` চালালে `src`, `tools`, `tests`, `notebooks/Train_Common_Colab.ipynb` ও ডকুমেন্টেশন জিপ হয়ে `code.zip` তৈরি হয় এবং সাথে `master_train.npz` (`N/S/V` বিট), `nstdb_noise.npz` ও `nstdb_stress.npz` ফাইল `data/.cache/colab/`-এ প্রস্তুত হয়।
- Colab নোটবুকের **সেল ১** প্রথমে Google Drive মাউন্ট করে **`/content/drive/MyDrive/cardio_colab/`** থেকে এই ৪টি ফাইল নিয়ে `/content/CardioEdgeAI/` ডিরেক্টরিতে সেটআপ করে (`code.zip` আনপ্যাক এবং `.npz` ফাইলগুলো `data/processed/`-এ কপি)।
- **বিকল্প ফলব্যাক ও কোড আপডেট:**
  - ব্রাউজারে Google Drive মাউন্ট ব্যর্থ হলে সেল ১ স্বয়ংক্রিয়ভাবে Colab-এর **`/content/`** (Files → Upload to session storage) থেকে ওই ৪টি ফাইল গ্রহণ করে।
  - **সেল ২**-এ `/content/code.zip` পাওয়া গেলে সেটি `/content/CardioEdgeAI/`-এ আনপ্যাক করে Drive-এর পুরনো `code.zip`-কেও নতুন কপি দিয়ে আপডেট করে, এবং `sha256` মিলিয়ে `master_train.npz`-এর অখণ্ডতা যাচাই করে।

### ২. ট্রেইনিং চলাকালে লাইভ সেভ লিংক (`live/`)

- নোটবুকের ব্যাকগ্রাউন্ড সেশন (`run.sh` ও `deploy.sh`) চলাকালে প্রতিটি মডেল (`6, 7, 8, 9, 10, 10kd`, `--tag aug`, `--deploy`, `--tag deploynoaug`) সম্পন্ন হওয়া মাত্রই Colab-এই `tools/optimize_models.py --no-web` চলে এবং সরাসরি Drive-এর `live/`-এ ২টি ফোল্ডারে সেভ হয়:
  - **`/content/drive/MyDrive/cardio_colab/live/trained_models/[<tag>/]<key>/`** (ওয়েট ফাইল + `<key>[_<tag>].json` একসাথে)
  - **`/content/drive/MyDrive/cardio_colab/live/optimized_models/`** (`headers/`, `models/`, `reports/optimization_summary.json`)
- Colab রানটাইম ডিসকানেক্ট হলে পুনরায় সংযোগ করে চালু করলে `live/` থেকে পূর্বের ফলাফল পুনরুদ্ধার হয় এবং সম্পন্ন মডেলগুলো স্কিপ করে বাকি অংশ থেকে ট্রেইনিং চলতে থাকে।

### ৩. ফলাফল ল্যাপটপে ফিরে আসার লিংক (`tools/colab_takeback.sh`)

- সবশেষে নোটবুকটি তিনটি আউটপুট আর্কাইভ তৈরি করে **`/content/`** এবং **`My Drive/cardio_colab/`**-এ সংরক্ষণ করে:
  - `cardio_results_plain.zip`
  - `cardio_results_aug.zip`
  - `cardio_results_deploy.zip`
- এই জিপগুলো ল্যাপটপে ডাউনলোড করে `tools/colab_takeback.sh` চালালে (`--tag aug` ও `--tag deploy`-সহ) ফাইলগুলো ল্যাপটপের `models/trained_models/[<tag>/]<key>/` ডিরেক্টরিতে (মডেল ও `.json` একসাথে) আনপ্যাক হয় এবং ল্যাপটপে চূড়ান্ত INT8 যাচাই ও Latency পুনঃপরিমাপ সম্পন্ন হয়।

---

## কোথায় কোন ফাইল থাকে (লোকেশন ম্যাপিং)

| উপাদান                                | ল্যাপটপ (`CardioEdgeAI/`)                                                                                         | Google Drive (`My Drive/cardio_colab/`)                                               | Colab সেশন (`/content/`)                                                |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| **কোড ও স্ক্রিপ্ট**      | `src/`, `tools/`, `tests/`, `notebooks/`                                                                           | `code.zip`                                                                            | `/content/CardioEdgeAI/` (আনপ্যাক করা)                            |
| **ট্রেইনিং ডেটা**         | `data/processed/master_common.npz` (`2.7 GB`) → স্লিম হয়ে `data/.cache/colab/master_train.npz` (`762 MB`) | `master_train.npz`, `nstdb_noise.npz`, `nstdb_stress.npz`                         | `/content/CardioEdgeAI/data/processed/master_common.npz` ও `nstdb_*.npz` |
| **চলমান ব্যাকআপ**         | —                                                                                                                         | `live/trained_models/[<tag>/]<key>/` ও `live/optimized_models/`                        | `/content/run.log`, `/content/deploy.log`                                 |
| **চূড়ান্ত রেজাল্ট Zip** | `tools/colab_takeback.sh` দিয়ে আনপ্যাক হয়ে `models/trained_models/[<tag>/]<key>/`                        | `cardio_results_plain.zip`, `cardio_results_aug.zip`, `cardio_results_deploy.zip` | `/content/cardio_results_*.zip`                                             |

*(দ্রষ্টব্য: বর্তমান সংযোগ ব্যবস্থা সম্পূর্ণরূপে `code.zip` ও `My Drive/cardio_colab/`-ভিত্তিক; সরাসরি GitHub `git clone/pull` সংযোগ এতে ব্যবহৃত হয়নি।)*
