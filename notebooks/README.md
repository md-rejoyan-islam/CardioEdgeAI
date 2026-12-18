# `notebooks/` ডিরেক্টরি গাইড (Google Colab ও প্রিভিউ নোটবুকসমূহ)

এই ফোল্ডারে Google Colab-এ চালানোর উপযোগী **মডেল ট্রেইনিং নোটবুক** এবং **ECG ডেটাসেট ও অ্যারিদমিয়া ভিজ্যুয়ালাইজেশন নোটবুক** সংরক্ষিত রয়েছে।

---

## ১. ফোল্ডারের সব নোটবুকের তালিকা ও কাজ

| নোটবুক ফাইল | সেল সংখ্যা | মূল কাজ ও ব্যবহারের উদ্দেশ্য | প্রয়োগক্ষেত্র |
|---|---|---|---|
| **[`Train_Common_Colab.ipynb`](Train_Common_Colab.ipynb)** | `১৩` | **মূল মাল্টি-টাস্ক ট্রেইনিং নোটবুক:** Google Colab T4 GPU-তে `beat7+rhythm` (অথবা `all`, `beat`, `beat7`, `rhythm`) টাস্কে ১৩টি মডেলের সবগুলো (`7 Neural + 6 Classical`, Plain ও Augmented) আলাদা প্রসেসে ট্রেইন করে, প্রতি মডেল শেষে `tools/optimize_models.py --no-web` চালিয়ে Drive `live/`-এ `1-by-1` ব্যাকআপ রাখে এবং শেষে ফলাফল `.zip` তৈরি করে। | Colab পরিবেশে পূর্ণ বা আংশিক মডেল প্রশিক্ষণের ক্ষেত্রে প্রযোজ্য। বিস্তারিত: [`14`](../project-guides/14-how-to-train-models-on-google-colab.md), [`16`](../project-guides/16-colab-notebook-cells-and-toggles-guide.md)। |
| **[`MIT_BIH_Preview_Colab.ipynb`](MIT_BIH_Preview_Colab.ipynb)** | `১০` | **MIT-BIH ডেটা প্রিভিউ:** কাঁচা ECG ওয়েভফর্ম, `0.5–40 Hz` ব্যান্ড-পাস ফিল্টারিং, R-peak ডিটেকশন, `N / S / V` বিট উইন্ডো এবং রোগী-ভিত্তিক সারসংক্ষেপ প্লট করে দেখায়। | MIT-BIH প্রি-প্রসেসিং ও বিট উইন্ডো ভিজ্যুয়াল পরিদর্শনের জন্য। |
| **[`Datasets_Preview_Colab.ipynb`](Datasets_Preview_Colab.ipynb)** | `১৭` | **মাল্টি-ডেটাবেস প্রিভিউ:** `AFDB` এপিসোড, `PTB-XL` ১২-লিড ECG ও ডায়াগনসিস, এবং `Chapman-Shaoxing` নমুনাসমূহ প্রদর্শন করে। | একক লিডের বাইরে বড় ক্লিনিক্যাল ডেটাবেসের গঠন বিশ্লেষণের জন্য। |
| **[`Arrhythmia_Types_Colab.ipynb`](Arrhythmia_Types_Colab.ipynb)** | `৪০` | **১৯টি অ্যারিদমিয়ার ওয়েভফর্ম গ্রাফ:** ১৯ ধরনের কার্ডিয়াক অ্যারিদমিয়ার ECG ওয়েভফর্ম ও পার্থক্য গ্রাফ আকারে দেখায় (স্বয়ংসম্পূর্ণ, কয়েক সেকেন্ডেই রান হয়)। | বিভিন্ন অ্যারিদমিয়ার আকৃতি তুলনা ও প্রদর্শনের জন্য। |

---

## ২. `Train_Common_Colab.ipynb` ব্যবহারের সংক্ষিপ্ত কর্মপ্রবাহ

নোটবুকটি ব্যবহারের ক্ষেত্রে প্রথমে স্থানীয় কম্পিউটার থেকে বান্ডেল তৈরি করে Drive-এ আপলোড এবং প্রশিক্ষণ শেষে ফলাফল সমন্বয় করা উচিত:

```bash
# ১) স্থানীয় কম্পিউটার থেকে Colab বান্ডেল তৈরি (data/.cache/colab/):
bash tools/colab_bundle.sh

# ২) data/.cache/colab/-এর ফাইলগুলো Google Drive-এ My Drive/cardio_colab/ ফোল্ডারে আপলোড করতে হবে
# ৩) Colab-এ Train_Common_Colab.ipynb খুলে Runtime -> T4 GPU নির্বাচন করে Run all নির্বাহ করা উচিত
# ৪) প্রশিক্ষণ শেষে ডাউনলোড করা .zip বা live-*.zip স্থানীয় প্রজেক্টে সমন্বয়:
./tools/colab_takeback.sh
```
