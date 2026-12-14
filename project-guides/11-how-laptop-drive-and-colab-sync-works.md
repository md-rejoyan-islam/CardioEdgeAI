# বর্তমান Colab সংযোগ ব্যবস্থা (স্থানীয় কম্পিউটার ↔ Google Drive ↔ Google Colab)

*স্থানীয় কম্পিউটার (`CardioEdgeAI/`), Google Drive (`My Drive/cardio_colab/`), এবং Google Colab রানটাইমের (`/content/CardioEdgeAI/`) মধ্যে কোড, মাল্টি-টাস্ক ডেটাসেট (`beat`, `beat7`, `rhythm`) এবং প্রশিক্ষিত মডেলসমূহ কীভাবে সংযুক্ত থাকে ও আদান-প্রদান হয় তার কারিগরি আর্কিটেকচার।*

---

## সামগ্রিক সংযোগ প্রবাহ

```text
[ স্থানীয় কম্পিউটার: CardioEdgeAI/ ]
        │
        ├── tools/colab_bundle.sh ──► code.zip + master_train.npz + master_rhythm.npz + nstdb_*.npz
        │                                       │
        ▼                                       ▼
[ Google Drive: My Drive/cardio_colab/ ] ◄──────┘  (বা ফলব্যাক: Colab /content/)
        │                                       ▲
        │ (সেল ৩–৪: /content/CardioEdgeAI/-এ     │ (প্রতি মডেল শেষে live/ অটো-সিঙ্ক
        │  আনপ্যাক, কপি ও sha256 যাচাই)         │  এবং টাস্কশেষে result .zip তৈরি)
        ▼                                       │
[ Google Colab GPU: /content/CardioEdgeAI/ ] ───┘
        │
        ▼  (.zip অথবা live-*.zip ডাউনলোড → tools/colab_takeback.sh)
[ স্থানীয় কম্পিউটার: models/trained_models/, models/rhythm_models/, models/optimized_models/ ]
```

---

## সংযোগের ৩টি মূল ধাপ

### ১. কোড ও ডেটা যাওয়ার লিংক (`tools/colab_bundle.sh` → `My Drive/cardio_colab/`)

- স্থানীয় কম্পিউটারে `tools/colab_bundle.sh` নির্বাহ করলে `src/`, `tools/`, `tests/`, `requirements.txt`, `README.md`, `docs/DATASETS.md` ও `notebooks/Train_Common_Colab.ipynb` জিপ হয়ে `code.zip` তৈরি হয় এবং সাথে ৪টি ডেটা ফাইল `data/.cache/colab/`-এ (`~1.4 GB`) প্রস্তুত হয়:
  - `master_train.npz` (`~771 MB`, `770,441` রো: `N, S, V, F, Q` ও `beat_sym` `L/R`)
  - `master_rhythm.npz` (`~525 MB`, `546,348` রো: `SR, AFIB, AFL, BRADY, TACHY, OTHER`)
  - `nstdb_noise.npz` (`~14 MB`) ও `nstdb_stress.npz` (`~54 MB`)
- Colab নোটবুকের **সেল ৩** Google Drive মাউন্ট করে **`/content/drive/MyDrive/cardio_colab/`** থেকে নির্বাচিত `TASK` (`beat7+rhythm`, `all`, `beat`, `beat7`, বা `rhythm`) অনুযায়ী প্রয়োজনীয় ফাইলসমূহ `/content/CardioEdgeAI/` ডিরেক্টরিতে সেটআপ করে (`code.zip` আনপ্যাক এবং `.npz` ফাইল `data/processed/`-এ কপি — `master_train.npz` → `master_common.npz`, এবং `rhythm` প্রয়োজন হলে `master_rhythm.npz`)।
- **বিকল্প ফলব্যাক ও কোড হালনাগাদ:**
  - ব্রাউজারে Google Drive মাউন্ট ব্যর্থ হলে সেল ৩ স্বয়ংক্রিয়ভাবে Colab-এর **`/content/`** (Files → Upload to session storage) থেকে ফাইলসমূহ গ্রহণ করে।
  - **সেল ৪**-এ `/content/code.zip` পাওয়া গেলে সেটি `/content/CardioEdgeAI/`-এ আনপ্যাক করে Drive-এর পুরনো `code.zip`-কেও নতুন কপি দিয়ে হালনাগাদ করে এবং `sha256` হ্যাশ মিলিয়ে `master_common.npz`-এর অখণ্ডতা যাচাই করে।

### ২. প্রশিক্ষণ চলাকালে লাইভ সেভ লিংক (`live/`)

- নোটবুকের ব্যাকগ্রাউন্ড সেশন (`run.sh` ও `deploy.sh`) চলাকালে `12.7 GB` RAM পরিষ্কার রাখতে প্রতিটি টাস্ক ও প্রতিটি মডেল (১৩টি মডেল: Neural `6, 7, 8, 5, 10, 10kd, 9` এবং Classical `1, 4l, 3l, 3x, 4r, 2`) **পৃথক প্রসেসে** চলে।
- প্রতিটি মডেল সম্পন্ন হওয়া মাত্রই `tools/optimize_models.py --no-web` চলে এবং `save_live()` (`rsync -rt --size-only --inplace` + `command sync`) সরাসরি Drive-এর `live/` ডিরেক্টরিতে **৩টি ফোল্ডার** সিঙ্ক করে:
  - **`/content/drive/MyDrive/cardio_colab/live/trained_models/[<tag>/]<key>/`** (`beat` ও `beat7` ওয়েট + `<key>[_<tag>].json`)
  - **`/content/drive/MyDrive/cardio_colab/live/rhythm_models/[<tag>/]<key>/`** (`rhythm` ওয়েট + `rhythm_<key>[_<tag>].json`)
  - **`/content/drive/MyDrive/cardio_colab/live/optimized_models/`** (`headers/`, `models/`, `reports/optimization_summary.json`)
- Colab রানটাইম বিচ্ছিন্ন হলে বা `MAX_MODELS_PER_SESSION` পূরণ হয়ে থামলে পুনরায় সংযোগ করে চালালে `live/` থেকে পূর্ববর্তী ফলাফল পুনরুদ্ধার হয় এবং সম্পন্ন মডেলসমূহ স্কিপ করে অবশিষ্ট অংশ থেকে প্রশিক্ষণ চলতে থাকে।

### ৩. ফলাফল স্থানীয় কম্পিউটারে ফিরে আসার লিংক (`tools/colab_takeback.sh`)

- প্রতিটি টাস্ক ও মোড শেষে নোটবুকটি আউটপুট আর্কাইভ তৈরি করে **`/content/`** এবং **`My Drive/cardio_colab/`**-এ সংরক্ষণ করে:
  - ডিফল্ট `beat7+rhythm` (বা `all`) চালে টাস্ক প্রিফিক্সসহ: `cardio_results_beat7_plain.zip`, `cardio_results_beat7_aug.zip`, `cardio_results_rhythm_plain.zip`, `cardio_results_rhythm_aug.zip` (এবং `RUN_DEPLOY` চালু থাকলে `*_deploy.zip`)
  - একক টাস্ক চালে প্রিফিক্স ছাড়া: `cardio_results_plain.zip`, `cardio_results_aug.zip`, `cardio_results_deploy.zip`
  - অথবা যেকোনো সময় Drive-এর `live/` ফোল্ডারটি `live-*.zip` হিসেবে ডাউনলোড করা যায়।
- এই Zip ফাইলসমূহ স্থানীয় কম্পিউটারে ডাউনলোড করে `tools/colab_takeback.sh` নির্বাহ করলে ফাইলগুলো `models/trained_models/`, `models/rhythm_models/` এবং `models/optimized_models/` ডিরেক্টরিতে সমন্বিত হয়, চূড়ান্ত INT8 যাচাই ও স্থানীয় CPU Latency পুনঃপরিমাপ সম্পন্ন হয় এবং `website/`-এর বেঞ্চমার্ক ডেটা হালনাগাদ হয়।

---

## কোথায় কোন ফাইল থাকে (লোকেশন ম্যাপিং)

| উপাদান | স্থানীয় কম্পিউটার (`CardioEdgeAI/`) | Google Drive (`My Drive/cardio_colab/`) | Colab সেশন (`/content/`) |
|---|---|---|---|
| **কোড ও স্ক্রিপ্ট** | `src/`, `tools/`, `tests/`, `notebooks/` | `code.zip` | `/content/CardioEdgeAI/` (আনপ্যাককৃত) |
| **প্রশিক্ষণ ডেটা** | `master_common.npz` (`2.7 GB`) → `data/.cache/colab/`-এ `master_train.npz` (`~771 MB`) ও `master_rhythm.npz` (`~525 MB`) | `master_train.npz`, `master_rhythm.npz`, `nstdb_noise.npz`, `nstdb_stress.npz` | `/content/CardioEdgeAI/data/processed/` (`master_common.npz`, `master_rhythm.npz`, `nstdb_*.npz`) |
| **চলমান লাইভ ব্যাকআপ** | — | `live/trained_models/`, `live/rhythm_models/`, `live/optimized_models/` | `/content/run.log`, `/content/deploy.log` |
| **চূড়ান্ত ফলাফল Zip** | `tools/colab_takeback.sh` দ্বারা আনপ্যাক হয়ে `models/trained_models/`, `models/rhythm_models/`, `models/optimized_models/` | `cardio_results_[<task>_]plain/aug/deploy.zip` ও `live/` | `/content/cardio_results_*.zip` |

*(দ্রষ্টব্য: বর্তমান সংযোগ ব্যবস্থা সম্পূর্ণরূপে `code.zip` ও `My Drive/cardio_colab/`-ভিত্তিক; Colab রানটাইমের ভেতর সরাসরি `git pull` ব্যবহৃত হয়নি।)*
