# `models/optimized_models/` — ESP32-S3-উপযোগী Optimized মডেল ও রিপোর্ট

এই ফোল্ডারে ট্রেইনকৃত মডেলগুলোর **Full-INT8 (`.tflite`)**, **Arduino C Header (`_model.h`)**, এবং **Before vs After Optimization রিপোর্ট** সংরক্ষিত থাকে।

স্বয়ংক্রিয়ভাবে আপডেট করার কমান্ড:
```bash
cd /home/rejoyan/Desktop/ECG/project/CardioEdgeAI
python3 models/optimize.py
# অথবা:
.venv/bin/python -I tools/optimize_models.py
# অথবা Colab zip আনপ্যাকসহ:
./tools/colab_takeback.sh
./tools/launch_web.sh
```

ভেতরের গঠন:
- `models/optimized_models/models/<tag>/<model_key>/int8.tflite` — Full-INT8 কমপ্রেসড মডেল
- `models/optimized_models/headers/<tag>_<model_key>_model.h` — `CardioEdgeAI.ino`-তে সরাসরি ব্যবহারযোগ্য C হেডার (`cardioedge_model_data[]`)
- `models/optimized_models/reports/optimization_summary.json` — প্রতিটি মডেলের Compression Ratio, Macro-F1 পার্থক্য, RAM Arena ও ESP32-S3 ফিট রিপোর্ট (যা `website/models.html`-এ প্রদর্শিত হয়)
