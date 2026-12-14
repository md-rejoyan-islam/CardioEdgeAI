# Colab নোটবুক (`Train_Common_Colab.ipynb`) অভ্যন্তরীণ কার্যপ্রণালী নির্দেশিকা

*[Train_Common_Colab.ipynb](../notebooks/Train_Common_Colab.ipynb) নোটবুকের প্রতিটি সেলের কোড, `TASK` নির্বাচন, কনফিগারেশন টগল (`Cell 3a`), ব্যাকগ্রাউন্ড প্রশিক্ষণ লজিক, `save_live()` ব্যাকআপ এবং আর্কাইভ প্যাকেজিং কীভাবে কাজ করে তার বিস্তারিত কারিগরি বিবরণ।*

---

## নোটবুকটির মূল কারিগরি নকশা

সাধারণ Colab নোটবুকের মতো সরাসরি সেলের ভেতর প্রশিক্ষণ না চালিয়ে এই নোটবুকটিতে ৫টি প্রকৌশলগত ব্যবস্থা রাখা হয়েছে:

1. **ডিটাচড ব্যাকগ্রাউন্ড সেশন (`run.sh` ও `deploy.sh`):** ব্রাউজার ট্যাব বন্ধ হলেও প্রশিক্ষণ যেন তাৎক্ষণিক থেমে না যায়, সেজন্য লঞ্চার সেলগুলো `subprocess.Popen(..., start_new_session=True)` এবং `trap '' INT TERM` ব্যবহার করে পৃথক Linux সেশনে কাজ চালায়।
2. **মাল্টি-টাস্ক ও পৃথক-প্রসেস নির্বাহ (`TASK`):** নির্বাচিত `TASK` (`beat7+rhythm`, `all`, `beat`, `beat7`, বা `rhythm`)-এর প্রতিটি টাস্ক ও প্রতিটি মডেল আলাদা সাব-প্রসেসে চলে, যাতে প্রতি মডেল শেষে ফ্রি Colab-এর `12.7 GB` RAM সম্পূর্ণ পরিষ্কার থাকে।
3. **ইন্টারঅ্যাক্টিভ ON / OFF টগল ও সেশন সীমা (`Cell 3a` → `/content/colab_toggles.env`):** কোড পরিবর্তন ছাড়াই ফর্মের মাধ্যমে `Plain`, `Augmentation`, `Deploy`, `Neural` বা `Classical` (১৩টি মডেলই), এবং `MAX_MODELS_PER_SESSION` নির্ধারণ করা যায়।
4. **প্রতি মডেলের পর ১-বাই-১ লাইভ সিঙ্ক (`save_live()` → `live/`):** প্রতিটি মডেল শেষ হওয়ামাত্রই `rsync` ও `sync` চালিয়ে `live/trained_models/`, `live/rhythm_models/`, ও `live/optimized_models/` Drive-এ ফ্লাশ হয়; পুনঃসংযোগে সম্পন্ন `.json` দেখে বাকি অংশ থেকে রিজিউম হয়।
5. **মেমোরি, INT8 ও স্বয়ংক্রিয় মনিটর সুরক্ষা:** সিকোয়েন্স মডেল (`9, 10`) ব্যাচ-বাই-ব্যাচ স্ট্রিম করে, `common_bench.convert` TFLite ইনপুট ক্রম (`rr`, `window`) মিলিয়ে INT8 কোয়ান্টাইজেশন করে, এবং মনিটর সেল কাজ শেষে নিজেই বেরিয়ে গিয়ে idle GPU কোটা রক্ষা করে।

---

## সেল-বাই-সেল কার্যপ্রণালী (মোট ১৩টি সেল: ৪টি Markdown + ৯টি কোড সেল)

| সেল # | ধরন / শিরোনাম | ভেতরের কোড ঠিক কীভাবে কাজ করে | তৈরি বা যাচাইকৃত আউটপুট |
|---|---|---|---|
| **Cell 0** | Markdown (`Intro`) | নোটবুকটির উদ্দেশ্য, ১৩টি মডেলের (`7 Neural + 6 Classical`) পরিচিতি, ডিফল্ট `TASK = "beat7+rhythm"`, এবং ডিসকানেক্ট পুনরুদ্ধারের নিয়মাবলি। | — |
| **Cell 1** | Code (`Dependencies & GPU`) | `%pip install -q wfdb neurokit2 xgboost lightgbm` নির্বাহ করে, তারপর `tensorflow` ও `tf.config.list_physical_devices("GPU")` প্রিন্ট করে `T4 GPU` সক্রিয় আছে কি না নিশ্চিত করে। | TensorFlow ও GPU স্ট্যাটাস |
| **Cell 2** | Markdown (`## 1. The code and the data`) | সেকশন ১-এর শিরোনাম। | — |
| **Cell 3** | Code (`Load Bundle` + `TASK`) | `TASK` ড্রপডাউন (`"beat7+rhythm"`, `"all"`, `"beat"`, `"beat7"`, `"rhythm"`) সেট করে। Drive (`My Drive/cardio_colab/`) অথবা ফলব্যাক `/content/` থেকে `code.zip`, `master_train.npz`, `nstdb_noise.npz`, `nstdb_stress.npz` (এবং `rhythm` প্রয়োজনে `master_rhythm.npz`) নিয়ে `/content/CardioEdgeAI/`-এ সেটআপ করে (`master_train.npz` → `master_common.npz`)। | `/content/CardioEdgeAI/` ও `data/processed/*` |
| **Cell 4** | Code (`Verify & SHA-256`) | `/content/code.zip` পাওয়া গেলে সেটি `/content/CardioEdgeAI/`-এ আনপ্যাক করে Drive-এর পুরনো `code.zip`-কেও হালনাগাদ করে। এরপর `master_common.npz` বনাম মূল `master_train.npz`-এর **`sha256` হ্যাশ** মিলিয়ে অখণ্ডতা যাচাই করে (`OK — the same file as on Drive`)। | SHA-256 অখণ্ডতা প্রতিবেদন |
| **Cell 5** | Markdown (`## 2. What Colab will train on`) | সেকশন ২-এর শিরোনাম। | — |
| **Cell 6** | Code (`Dataset Check`) | নির্বাচিত `TASK` তালিকার প্রতিটি টাস্কে (`beat`, `beat7`, `rhythm`) `common_data.load_beats()` চালিয়ে মোট রো-সংখ্যা, শ্রেণি-বণ্টন (`print_counts`) ও টাস্ক-ভিত্তিক `class_weights` যাচাই করে। | প্রতি টাস্কের কাউন্ট ও `class weights` |
| **Cell 7** | Markdown (`## 3. Configure Toggles & Train`) | ১৩টি মডেলের পরিচিতি, `trained_models/` বনাম `rhythm_models/` সংরক্ষণ পথ এবং `beat7` (`--tag beat7`) ট্যাগ বিচ্ছিন্ন থাকার নিয়ম। | — |
| **Cell 8** | Code (`#@title 3a. Training Toggles`) | `#@param` ফর্মের ইনপুট (`RUN_*`, মডেল তালিকা, `DEPLOY_MODELS`, `MAX_MODELS_PER_SESSION`, `CLASSICAL_JOBS`) যাচাই করে `/content/colab_toggles.env` ফাইলে সংরক্ষণ করে। | `/content/colab_toggles.env` |
| **Cell 9** | Code (`Launcher — run.sh`) | `/content/colab_toggles.env` পড়ে `/content/run.sh` তৈরি করে আলাদা সেশনে চালায় (লগ `/content/run.log`, PID `/content/run.pid`)। আগে `live/` থেকে রিস্টোর করে, তারপর প্রতিটি `CUR_TASK`-এ একক-মডেল লুপে Neural ও Classical (`1..4r` `--task $CUR_TASK` সমর্থিত) চালায়, প্রতি মডেল শেষে `save_live()` ও `optimize_models.py --no-web` নির্বাহ করে, ক্যাপ হলে `PAUSED AT` লিখে ক্লিনভাবে থামে, নতুবা টাস্কশেষে Zip তৈরি করে `ALL DONE` লেখে। | `/content/run.sh`, `run.log`, `cardio_results_[<task>_]plain/aug.zip` |
| **Cell 10** | Code (`Deploy Queue — deploy.sh`) | আলাদা সেশনে `/content/deploy.sh` চালু করে। `RUN_DEPLOY` ও `RUN_DEPLOY_NOAUG` উভয়ই `False` থাকলে সরাসরি `DEPLOY SKIPPED` লিখে বেরিয়ে যায়। সক্রিয় থাকলে `run.pid` শেষ হওয়ার পর টাস্ক লুপে `--smoke --deploy` পরীক্ষা চালিয়ে `DEPLOY_MODELS` (`6,7,8`) প্রশিক্ষণ দেয় ও `cardio_results_[<task>_]deploy.zip` তৈরি করে `DEPLOY DONE` লেখে। | `/content/deploy.sh`, `deploy.log`, `cardio_results_[<task>_]deploy.zip` |
| **Cell 11** | Code (`Live Monitor`) | প্রতি ১০ সেকেন্ডে UTC সময়, চলমান `ps` প্রসেস, `run.log` ও `deploy.log`-এর মূল লাইন এবং সম্পন্ন JSON ফলাফল দেখায়। `run.sh` এবং `deploy.sh` উভয় প্রসেস সম্পন্ন হলে (অথবা `PAUSED AT` হলে) সেলটি স্বয়ংক্রিয়ভাবে লুপ থেকে বেরিয়ে যায়। | লাইভ স্ট্যাটাস ডিসপ্লে (Auto-Exit) |
| **Cell 12** | Markdown (`## Back on the laptop`) | ডাউনলোডের পর স্থানীয় কম্পিউটারে `tools/colab_takeback.sh` ও মূল্যায়ন স্ক্রিপ্ট নির্বাহের নির্দেশিকা। | — |

---

## `Cell 8` (`3a. Training Toggles`): সব টগল ও মডেল কোড

### টগল ভ্যারিয়েবলসমূহ

| টগল ভ্যারিয়েবল | ডিফল্ট মান | কাজ ও প্রভাব |
|---|---|---|
| `RUN_PLAIN_NN` / `PLAIN_NN_MODELS` | `True` / `"6,7,8,5,10,10kd,9"` | Unaugmented ডেটায় দ্রুত-থেকে-ধীর ক্রমে নির্বাচিত Neural মডেলসমূহ প্রশিক্ষণ দেয়। |
| `RUN_PLAIN_CLASSICAL` / `PLAIN_CLASSICAL_MODELS` | `True` / `"1,4l,3l,3x,4r,2"` | Unaugmented `35` ফিচারে নির্বাচিত Classical ML মডেলসমূহ (`--task beat|beat7|rhythm`) দ্রুত-থেকে-ধীর ক্রমে প্রশিক্ষণ দেয়। |
| `RUN_AUG_NN` / `AUG_NN_MODELS` | `True` / `"6,7,8,5,10,10kd,9"` | `--augment all --tag aug` মোডে (`NSTDB noise + 128 Hz + polarity flip`) Neural মডেল প্রশিক্ষণ দেয়। |
| `RUN_AUG_CLASSICAL` / `AUG_CLASSICAL_MODELS` | `True` / `"1,4l,3l,3x,4r,2"` | একই `--augment all --tag aug` ডেটায় Classical ML মডেলসমূহ প্রশিক্ষণ দেয়। |
| `RUN_DEPLOY` / `DEPLOY_MODELS` | `False` / `"6,7,8"` | ডিভাইসের জন্য প্রসারিত validation, `val_macro_f1` আর্লি-স্টপিং ও `--augment all` সহ ডিপ্লয় মডেল (`_deploy`) প্রশিক্ষণ দেয়। |
| `RUN_DEPLOY_NOAUG` | `False` | একই `--deploy` সেটিংসে augmentation ব্যতীত (`--tag deploynoaug`) তুলনার জন্য প্রশিক্ষণ দেয়। |
| `MAX_MODELS_PER_SESSION` | `0` | `> 0` দিলে এক সেশনে নির্দিষ্টসংখ্যক মডেল শেষে `PAUSED AT` দেখিয়ে নিরাপদে থামে (`0` = সীমাহীন)। |
| `CLASSICAL_JOBS` | `2` | `train_common_classical.py`-তে CPU থ্রেড সংখ্যা (ফ্রি Colab-এর `12.7 GB` RAM সুরক্ষায় `2` নির্ধারিত)। |

*(দ্রষ্টব্য: `PLAIN_CLASSICAL_MODELS`-এর ডিফল্ট অর্ডার `"1,4l,3l,3x,4r,2"` এবং `NN_MODELS`-এর `"6,7,8,5,10,10kd,9"` এমনভাবে সাজানো যাতে তুলনামূলক দ্রুত ও প্রধান মডেলগুলো সেশনের শুরুতেই `live/`-এ সংরক্ষিত হয়ে যায়।)*

### মডেল কোডের অর্থ (`1..10kd`)

- **Classical (`1..4r`, তিনটি টাস্কেই সমর্থিত):** `1` = Logistic Regression (`int8` C-port), `4l` = Linear SVM (`int8` C-port), `3l` = LightGBM (`300` trees), `3x` = XGBoost (`300` trees), `4r` = RBF SVM (`20,000` stratified/balanced উপসেট), `2` = Random Forest (`300` trees Full + `100` trees `2-MCU` C-port)।
- **Neural (`5..10kd`, তিনটি টাস্কেই সমর্থিত):** `6` = Two-Branch 1D-CNN + RR, `7` = Depthwise-Separable 1D-CNN + RR, `8` = Tiny ResNet-1D + RR, `5` = 1D-CNN Morphology-Only, `10` = Tiny Transformer (`5`-বিট Teacher), `10kd` = Distilled Student (`10` থেকে শেখা; এর পূর্বে `10` প্রশিক্ষিত থাকতে হয়), `9` = 1D-CNN + Unrolled GRU (`5`-বিট)।

---

## আর্কাইভ প্যাকেজিং ও স্থানীয় কম্পিউটারে পুনরুদ্ধার

| টাস্ক মোড অনুযায়ী তৈরি Zip | কী কী প্যাক হয় | স্থানীয় কম্পিউটারে প্রয়োগের কমান্ড |
|---|---|---|
| **`cardio_results_beat7_plain.zip` / `aug.zip`** *(বা একক টাস্কে `cardio_results_plain.zip` / `aug.zip`)* | `models/trained_models/` + `models/optimized_models/` (`beat` বা `beat7` ওয়েট, `.json` ও `.h` হেডার) | `tools/colab_takeback.sh ~/Downloads/cardio_results_*.zip` |
| **`cardio_results_rhythm_plain.zip` / `aug.zip`** | `models/rhythm_models/` + `models/optimized_models/` (`rhythm` ৬-ক্লাস ওয়েট ও `rhythm_*.json`) | `tools/colab_takeback.sh ~/Downloads/cardio_results_rhythm_*.zip` |
| **`cardio_results_[<task>_]deploy.zip`** *(যদি `RUN_DEPLOY` চালু থাকে)* | `models/trained_models/*deploy*` বা `models/rhythm_models/*deploy*` + `models/optimized_models/` | `tools/colab_takeback.sh` |
| **`live-*.zip`** *(Drive `live/` ফোল্ডার ডাউনলোড করলে)* | সর্বশেষ ১-বাই-১ সিঙ্ক হওয়া `trained_models/`, `rhythm_models/` ও `optimized_models/` | `tools/colab_takeback.sh ~/Downloads/live-*.zip` |

`tools/colab_takeback.sh` ফাইলগুলো প্রজেক্টের সঠিক ডিরেক্টরিতে সমন্বয় করে এবং zip-এ Neural মডেল থাকলে স্থানীয় কম্পিউটারের CPU-তে পুনরায় INT8 যাচাই ও Latency পরিমাপ সম্পাদন করে (অন্যথায় Classical ও Rhythm ফলাফলসহ নিরাপদে আনপ্যাক ও `website/` এক্সপোর্ট সম্পন্ন করে)।
