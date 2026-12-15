# `models/` ডিরেক্টরি গাইড (কাঠামো, ফোল্ডার পরিচিতি ও ব্যবহার)

এই ফোল্ডারে `CardioEdgeAI` প্রজেক্টের সব **প্রশিক্ষিত মডেল (`trained_models/`, `rhythm_models/`)**, **ESP32-S3-উপযোগী অপ্টিমাইজড `INT8` ও `C-header` ফাইল (`optimized_models/`)**, এবং দ্রুত অপ্টিমাইজেশন স্ক্রিপ্ট ([`optimize.py`](optimize.py)) সংরক্ষিত থাকে।

---

## ১. অভ্যন্তরীণ ফোল্ডার কাঠামো (Inner Folder Structure)

```text
models/
├── README.md                          # এই নির্দেশিকা ফাইল
├── optimize.py                        # দ্রুত অপ্টিমাইজেশন এন্ট্রিপয়েন্ট (-> tools/optimize_models.py)
│
├── trained_models/                    # Beat (beat 3-class ও beat7 7-class) প্রশিক্ষিত মডেল
│   ├── <key>/                         # Plain রানের মডেল (যেমন 6/, 7/, 8/, 9/, বা Classical 1..4r/)
│   │   ├── model.keras                # পূর্ণ Unoptimized float32 Keras মডেল (Neural)
│   │   ├── float32.tflite             # Unoptimized float32 TFLite ফ্ল্যাটবাফার (Neural)
│   │   ├── int8.tflite                # Full-INT8 TFLite ফ্ল্যাটবাফার (Neural)
│   │   ├── model.joblib               # Classical ML মডেল (1, 2, 3x, 3l, 4l, 4r) ও model_small.joblib (2-MCU)
│   │   └── <key>.json                 # Test A–D Accuracy, Macro-F1, P/R/F1, Latency, Size ও মেটাডেটা
│   ├── aug/<key>/                     # --augment all --tag aug রানের মডেল ও <key>_aug.json
│   ├── beat7/<key>/                   # --task beat7 (৭-ক্লাস N/L/R/S/V/F/Q) মডেল ও <key>_beat7.json
│   ├── beat7_aug/<key>/               # ৭-ক্লাস Augmented মডেল ও <key>_beat7_aug.json
│   └── deploy*/<key>/                 # --deploy / deploynoaug ফাইনাল ডিপ্লয় মডেল ও JSON
│
├── rhythm_models/                     # --task rhythm (৬-ক্লাস রিদম) চালালে তৈরি হয়
│   ├── <key>/                         # ওয়েট (.keras/.tflite বা .joblib) ও rhythm_<key>.json
│   └── aug/<key>/                     # Augmented রিদম মডেল ও rhythm_<key>_aug.json
│
└── optimized_models/                  # ESP32-S3-উপযোগী চূড়ান্ত অপ্টিমাইজড আউটপুট
    ├── README.md                      # optimized_models/ নির্দেশিকা
    ├── models/<tag>/<key>/int8.tflite # Full-INT8 TFLite FlatBuffer
    ├── headers/<tag>_<key>_model.h    # Arduino/ESP32 C-array হেডার (cardioedge_model_data[])
    └── reports/
        └── optimization_summary.json  # Before vs After সাইজ, Ratio, Macro-F1, Latency ও RAM Arena রিপোর্ট
```

---

## ২. কোন ফোল্ডার কীভাবে তৈরি হয় ও কী কাজ করে

| ফোল্ডার / ফাইল | কীভাবে তৈরি হয় | ভেতরের ফাইল কী কাজ করে |
|---|---|---|
| **`trained_models/`** | স্থানীয় পিসিতে `tools/train_common_all.sh` / `train_common_nn.py` / `train_common_classical.py` চালালে অথবা Google Colab থেকে ডাউনলোড করা Zip-এ `tools/colab_takeback.sh` চালালে। | ৩-ক্লাস `beat` (`N, S, V`) এবং ৭-ক্লাস `beat7` (`N, L, R, S, V, F, Q`) মডেলের ওয়েট ও মূল্যায়ন JSON রাখে। ওয়েবসাইটের **`models.html`** (Trained ট্যাব) ও **`index.html`** (লাইভ ইনফারেন্সে `float32` ও `INT8` তুলনা) সরাসরি এখান থেকে পড়ে। |
| **`rhythm_models/`** | `--task rhythm` (`train_common_nn.py` / `train_common_classical.py` / Colab `beat7+rhythm`) চালিয়ে `colab_takeback.sh` দিয়ে আনলে স্বয়ংক্রিয়ভাবে তৈরি হয়। | ৬-ক্লাস রিদম (`SR, AFIB, AFL, BRADY, TACHY, OTHER`) মডেল ও JSON রাখে। লাইভ ওয়েব অ্যানালাইজার ([`src/evaluation/live_analyze.py`](../src/evaluation/live_analyze.py)) রেকর্ডিংয়ের সব বিটের সম্ভাবনার গড় নিয়ে রিদম নির্ণয়ে এটি ব্যবহার করে। |
| **`optimized_models/`** | `python3 models/optimize.py` (বা `tools/optimize_models.py`, যা `colab_takeback.sh` ও `launch_web.sh`-এর ভেতর অটোমেটিক চলে) চালালে তৈরি হয়। | সব ট্রেইনকৃত মডেল থেকে `ESP32-S3` ডিপ্লয়েবল `INT8` `.tflite`, সরাসরি ফার্মওয়্যারে বসানোর `_model.h` হেডার (`deploy/esp32/CardioEdgeAI/model.h`-এর উৎস), এবং `optimization_summary.json` (যা ওয়েবসাইটের **Optimized** ও **Comparison** ট্যাবে দেখানো হয়) তৈরি করে। বিস্তারিত: [`optimized_models/README.md`](optimized_models/README.md)। |
| **[`optimize.py`](optimize.py)** | রিপোজিটরির বিল্ট-ইন স্ক্রিপ্ট | যেকোনো ডিরেক্টরি থেকে `.venv`-এর Python ব্যবহার করে `tools/optimize_models.py` চালানোর শর্টকাট। |

---

## ৩. সাধারণ ব্যবহারের কমান্ডসমূহ

```bash
cd CardioEdgeAI

# ১) Colab থেকে নামানো ফলাফল (trained_models/ ও rhythm_models/) আনপ্যাক ও অপ্টিমাইজ:
./tools/colab_takeback.sh

# ২) ডিস্কে থাকা সব মডেল থেকে optimized_models/ (INT8, .h হেডার ও রিপোর্ট) আপডেট:
python3 models/optimize.py

# ৩) ওয়েবসাইটে Trained, Optimized, Comparison ও লাইভ ECG আপলোড পরীক্ষা:
./tools/launch_web.sh

# ৪) নির্বাচিত INT8 হেডার ESP32-S3 ফার্মওয়্যারে কপি করা:
cp models/optimized_models/headers/plain_6_model.h deploy/esp32/CardioEdgeAI/model.h
```
