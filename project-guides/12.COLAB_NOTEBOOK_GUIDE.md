# Colab নোটবুক (`Train_Common_Colab.ipynb`) অভ্যন্তরীণ কার্যপ্রণালী নির্দেশিকা

*[Train_Common_Colab.ipynb](../notebooks/Train_Common_Colab.ipynb) নোটবুকের প্রতিটি সেলের কোড, কনফিগারেশন টগল, ব্যাকগ্রাউন্ড ট্রেইনিং লজিক, লাইভ ব্যাকআপ এবং আর্কাইভ প্যাকেজিং কীভাবে কাজ করে তার বিস্তারিত কারিগরি বিবরণ।*

---

## নোটবুকটির মূল কারিগরি নকশা

সাধারণ Colab নোটবুকের মতো সরাসরি সেলের ভেতর ট্রেইনিং না চালিয়ে এই নোটবুকটিতে ৪টি বিশেষ প্রকৌশলগত ব্যবস্থা রাখা হয়েছে:

1. **ডিটাচড ব্যাকগ্রাউন্ড সেশন (`run.sh` ও `deploy.sh`):** ব্রাউজার বা ট্যাব বন্ধ হলেও যেন ট্রেইনিং সঙ্গে সঙ্গে থেমে না যায়, সেজন্য লঞ্চার সেলগুলো `subprocess.Popen(..., start_new_session=True)` এবং `trap '' INT TERM` ব্যবহার করে আলাদা Linux সেশনে ট্রেইনিং চালায়।
2. **ইন্টারঅ্যাক্টিভ ON / OFF টগল (`Cell 3a` → `/content/colab_toggles.env`):** কোড পরিবর্তন না করেই Colab ফর্মের চেকবক্স ও টেক্সট বক্স দিয়ে `Plain`, `Augmentation`, `Deploy`, `Neural` বা `Classical` যেকোনো অংশ চালু বা বন্ধ করা যায়।
3. **প্রতি মডেলের পর লাইভ ব্যাকআপ ও রিজিউম (`live/`):** প্রতিটি মডেল শেষ হওয়া মাত্র ফলাফল `My Drive/cardio_colab/live/`-এ কপি হয়। Colab ডিসকানেক্ট হলে পুনরায় চালালে সম্পন্ন হওয়া `.json` দেখে সেগুলো স্কিপ করে বাকি মডেল থেকে কাজ শুরু হয়।
4. **মেমোরি ও INT8 গ্রাফ সুরক্ষা:** সিকোয়েন্স মডেল (`9, 10`) ব্যাচ-বাই-ব্যাচ ডেটা স্ট্রিম করে (যাতে `12.7 GB` Colab RAM পূর্ণ না হয়), এবং `common_bench.convert` TFLite গ্রাফের ইনপুট ক্রম (`rr` আগে, `window` পরে) মিলিয়ে INT8 কোয়ান্টাইজেশন করে।

---

## সেল-বাই-সেল কার্যপ্রণালী (মোট ১৩টি সেল: ৫টি Markdown + ৮টি কোড সেল)

| সেল # | ধরন / শিরোনাম | ভেতরের কোড ঠিক কীভাবে কাজ করে | তৈরি বা যাচাইকৃত ফাইল |
|---|---|---|---|
| **Cell 0** | Markdown (`Intro`) | নোটবুকটির উদ্দেশ্য, ১৩টি Beat মডেলের পরিচিতি, T4 GPU সেটআপ এবং ডিসকানেক্ট পুনরুদ্ধারের নিয়মাবলি। | — |
| **Cell 1** | Code (`Dependencies & GPU`) | `%pip install -q wfdb neurokit2 xgboost lightgbm` চালায়, তারপর `tensorflow` ও `tf.config.list_physical_devices("GPU")` প্রিন্ট করে `T4 GPU` সক্রিয় আছে কি না নিশ্চিত করে। | TensorFlow & GPU স্ট্যাটাস |
| **Cell 2** | Markdown (`## 1. The code and the data`) | সেকশন ১-এর শিরোনাম। | — |
| **Cell 3** | Code (`Load Bundle`) | `/content/CardioEdgeAI/` ডিরেক্টরি নতুন করে তৈরি করে। প্রথমে `drive.mount("/content/drive")` চালিয়ে `/content/drive/MyDrive/cardio_colab/` থেকে `code.zip`, `master_train.npz`, `nstdb_noise.npz`, ও `nstdb_stress.npz` খোঁজে। Drive মাউন্ট ব্যর্থ হলে স্বয়ংক্রিয়ভাবে `/content/` (session storage) থেকে নেয়। এরপর `code.zip` আনপ্যাক করে ও `.npz` ফাইলগুলো `data/processed/`-এ কপি করে (`master_train.npz` → `master_common.npz`)। | `/content/CardioEdgeAI/` এবং `data/processed/*` |
| **Cell 4** | Code (`Verify & SHA-256`) | `/content/code.zip` আলাদাভাবে session storage-এ থাকলে সেটি `/content/CardioEdgeAI/`-এ আনপ্যাক করে Drive-এর পুরনো `code.zip`-কেও আপডেট করে। তারপর `master_common.npz` ও Drive-এর `master_train.npz`-এর **`sha256` হ্যাশ** মিলিয়ে ফাইলের অখণ্ডতা যাচাই করে (`OK — the same file as on Drive`)। | SHA-256 চেক আউটপুট |
| **Cell 5** | Markdown (`## 2. What Colab will train on`) | সেকশন ২-এর শিরোনাম। | — |
| **Cell 6** | Code (`%%bash Dataset Check`) | `common_data.load_beats()` চালিয়ে `761,274` `N/S/V` বিটের সংখ্যা, `plain` ও `deploy=True` সেটের বিভাজন এবং `class weights` (`N 0.046, S 0.585, V 0.24`) যাচাই করে। | ডেটাসেট কাউন্ট ও class weight |
| **Cell 7** | Markdown (`## 3. Configure Toggles & Train`) | ১৩টি মডেল কোডের (`1..10kd`) পূর্ণ রেফারেন্স টেবিল এবং টগল ব্যবহারের নির্দেশনা। | — |
| **Cell 8** | Code (`#@title 3a. Training Toggles`) | `#@param` ফর্মের মাধ্যমে ইউজারের দেওয়া `True`/`False` এবং মডেল লিস্ট পড়ে `/content/colab_toggles.env` ফাইলে পরিবেশ ভ্যারিয়েবল হিসেবে সংরক্ষণ করে (বিস্তারিত নিচের সেকশনে)। | `/content/colab_toggles.env` |
| **Cell 9** | Code (`Launcher — run.sh`) | `/content/colab_toggles.env` পড়ে `/content/run.sh` তৈরি করে এবং আলাদা ব্যাকগ্রাউন্ড সেশনে চালু করে (লগ `/content/run.log`, PID `/content/run.pid`)। আগে Drive-এর `live/` থেকে পূর্বের ফল রিস্টোর করে। টগল অনুযায়ী ক্রমানুসারে Plain Neural (`train_nn`), Plain Classical (`train_classical`), `plain` জিপ প্যাক, Aug Neural (`--augment all --tag aug`), Aug Classical এবং `aug` জিপ প্যাক চালায়। শেষে `ALL DONE` লেখে। | `/content/run.sh`, `/content/run.log`, `cardio_results_plain.zip`, `cardio_results_aug.zip` |
| **Cell 10** | Code (`Deploy Queue — deploy.sh`) | আলাদা ব্যাকগ্রাউন্ড সেশনে `/content/deploy.sh` চালু করে। শুরুতে `/content/run.pid` শেষ হওয়া পর্যন্ত `while` লুপে অপেক্ষা করে। এরপর `RUN_DEPLOY` বা `RUN_DEPLOY_NOAUG` চালু থাকলে `--smoke --deploy --augment all` চেক চালিয়ে `DEPLOY_MODELS` (`6,7,8`) যথাক্রমে `--deploy --augment all` ও `--deploy --tag deploynoaug` মোডে ট্রেইন করে এবং `cardio_results_deploy.zip` বানিয়ে `DEPLOY DONE` লেখে। | `/content/deploy.sh`, `/content/deploy.log`, `cardio_results_deploy.zip` |
| **Cell 11** | Code (`Live Monitor`) | `while True` লুপে প্রতি ১০ সেকেন্ডে স্ক্রিন ক্লিয়ার করে UTC সময়, চলমান `ps` প্রসেস, `run.log` ও `deploy.log`-এর মূল লাইন (`TFLite`, `val_accuracy`, `val_macro_f1`, `Error`, `ALL DONE`) এবং প্রতিটি সম্পন্ন `.json`-এর `macro_f1` ও `KB` সাইজ দেখায়। একই সাথে এটি সেশন সক্রিয় রাখে; মনিটর সেল স্টপ করলেও ব্যাকগ্রাউন্ড ট্রেইনিং থামে না। | লাইভ স্ট্যাটাস ডিসপ্লে |
| **Cell 12** | Markdown (`## Back on the laptop`) | ডাউনলোডের পর ল্যাপটপে `tools/colab_takeback.sh` ও `src/evaluation/common_report.py` চালানোর নির্দেশনা। | — |

---

## `Cell 8` (`3a. Training Toggles`): সব টগল ও মডেল কোড

### টগল ভ্যারিয়েবলসমূহ

| টগল ভ্যারিয়েবল | ডিফল্ট মান | কাজ ও প্রভাব |
|---|---|---|
| `RUN_PLAIN_NN` / `PLAIN_NN_MODELS` | `True` / `"5,6,7,8,9,10,10kd"` | আসল (unaugmented) ডেটায় নির্বাচিত Neural মডেলগুলো ট্রেইন করে। |
| `RUN_PLAIN_CLASSICAL` / `PLAIN_CLASSICAL_MODELS` | `True` / `"1,2,3x,3l,4l,4r"` | আসল ডেটায় `35` ফিচারের ওপর নির্বাচিত Classical ML মডেলগুলো ট্রেইন করে। |
| `RUN_AUG_NN` / `AUG_NN_MODELS` | `True` / `"5,6,7,8,9,10,10kd"` | অর্ধেক ডেটায় `NSTDB noise (12–24 dB) + 128 Hz rate + polarity flip` (`--augment all --tag aug`) দিয়ে Neural মডেল ট্রেইন করে। |
| `RUN_AUG_CLASSICAL` / `AUG_CLASSICAL_MODELS` | `True` / `"1,2,3x,3l,4l,4r"` | একই `--augment all --tag aug` ডেটায় Classical ML মডেলগুলো ট্রেইন করে। |
| `RUN_DEPLOY` / `DEPLOY_MODELS` | `True` / `"6,7,8"` | ডিভাইসের জন্য প্রসারিত validation (`MIT-BIH + SVDB`), `val_macro_f1` early stopping এবং `--augment all` সহ ট্রেইন করে (`_deploy`)। |
| `RUN_DEPLOY_NOAUG` | `True` | একই `--deploy` সেটিংসে কিন্তু augmentation ছাড়া (`--tag deploynoaug`) তুলনার জন্য ট্রেইন করে। |
| `CLASSICAL_JOBS` | `2` | `train_common_classical.py`-তে CPU থ্রেড সংখ্যা (ফ্রি Colab-এর `12.7 GB` RAM নিরাপদ রাখতে `2` নির্ধারিত)। |

### মডেল কোডের অর্থ (`1..10kd`)

- **Classical (`1..4r`):** `1` = Logistic Regression, `2` = Random Forest (`300` গাছ Full + `100` গাছ `2-MCU` উভয়ই), `3x` = XGBoost, `3l` = LightGBM, `4l` = Linear SVM, `4r` = RBF SVM।
- **Neural (`5..10kd`):** `5` = 1D-CNN Morphology-Only, `6` = Two-Branch 1D-CNN + RR, `7` = Depthwise-Separable 1D-CNN + RR, `8` = Tiny ResNet-1D + RR, `9` = 1D-CNN + Unrolled GRU (`5`-বিট), `10` = Tiny Transformer (`5`-বিট Teacher), `10kd` = Distilled Student (`10` থেকে শেখা; এর আগে `10` ট্রেইন থাকতে হয়)।

---

## আর্কাইভ প্যাকেজিং ও ল্যাপটপে ফিরে আসা

| ধাপ শেষে তৈরি Zip | কী কী প্যাক হয় | ল্যাপটপে প্রয়োগের কমান্ড |
|---|---|---|
| **`cardio_results_plain.zip`** | `models/trained_models/` + `models/optimized_models/` (`1..10kd`, `.json`, ও `.h` হেডার) | `tools/colab_takeback.sh cardio_results_plain.zip` |
| **`cardio_results_aug.zip`** | `models/trained_models/aug/` + `models/optimized_models/` (`aug` অংশ) | `tools/colab_takeback.sh cardio_results_aug.zip --tag aug` |
| **`cardio_results_deploy.zip`** | `models/trained_models/deploy*` + `models/optimized_models/` (`deploy` অংশ) | `tools/colab_takeback.sh cardio_results_deploy.zip --tag deploy` |

`colab_takeback.sh` ফাইলগুলো প্রজেক্টের সঠিক ডিরেক্টরিতে আনপ্যাক করে এবং zip-এ Neural মডেল থাকলে ল্যাপটপের নিজস্ব CPU-তে পুনরায় INT8 যাচাই ও Latency পরিমাপ চালায় (আর শুধু Classical মডেল থাকলেও কোনো ত্রুটি ছাড়াই আনপ্যাক সম্পন্ন করে)।
