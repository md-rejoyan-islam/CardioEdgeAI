# `data/.cache/` ডিরেক্টরি গাইড (কোন ফোল্ডার কী কাজে লাগে)

এই ফোল্ডারে ডেটাসেট কনভার্শন, Google Colab বান্ডেল, C++ টুল বিল্ড এবং লোকাল ট্রেইনিং লগের **স্বয়ংক্রিয়ভাবে তৈরি ক্যাশ ও ইন্টারমিডিয়েট ফাইল** সংরক্ষিত থাকে। *(গিটে কেবল এই `README.md` সংরক্ষিত; ভেতরের বড় ক্যাশ ফাইলগুলো `.gitignore`-এ বাদ রাখা হয়েছে।)*

---

## সাবফোল্ডারগুলোর তালিকা ও কাজ

| ফোল্ডার | আনুমানিক আকার | কীভাবে তৈরি হয় | মূল কাজ ও গুরুত্ব | ডিলিট করা নিরাপদ কি? |
|---|---|---|---|---|
| **`common/`** | `~6.6 GB` | `tools/build_common_all.sh` বা `src/data/convert_*.py` + `build_master.py` | • `master_X.npy` (`~3.9 GB`): `common.load_master(mmap_x=True)` দিয়ে কম RAM-এ `master_common.npz` পড়ার মেমোরি-ম্যাপ বাফার।<br>• `duplicates.json`: ৩৩৯টি ডুপ্লিকেট রেকর্ডিংয়ের তালিকা।<br>• `mitdb/..afdb/` (`~2.7 GB`): ৮টি ডেটাবেসের কনভার্টেড শার্ড (রিজিউম সুবিধা)।<br>• `audit_all_records.json`: পূর্ণ অডিট রিপোর্ট। | **না** *(যতদিন নতুন করে ডেটাসেট রিবিল্ড বা লোড করবেন; কেবল আর কখনো রিবিল্ড না করলে ডেটাবেস শার্ড ডিলিট করা যায়)*। |
| **`colab/`** | `~1.4 GB` | `tools/colab_bundle.sh` ও `src/data/slim_master.py` | Google Drive (`My Drive/cardio_colab/`)-এ আপলোড করার প্রস্তুত বান্ডেল (`master_train.npz`, `master_rhythm.npz`, `code.zip`, `nstdb_noise.npz`, `nstdb_stress.npz`, `Train_Common_Colab.ipynb`)। | Colab চালালে **রাখা জরুরি** *(ডিলিট করলেও `./tools/colab_bundle.sh` দিয়ে আবার তৈরি হয়)*। |
| **`scratch/`** | `~69 MB` *(ব্যবহৃত অবস্থায়)* | `tools/tflm_build.sh` ও `tools/ino_syntax_check.sh` | • `tflm/`: `tensorflow/tflite-micro` ক্লোন ও কম্পাইলকৃত `arena` বাইনারি (যা দিয়ে `tflm_arena.py` প্রতিটি INT8 মডেলের RAM Arena মাপে)।<br>• `ino_check/`: পিসিতে `CardioEdgeAI.ino` ও `model.h` C++ সিনট্যাক্স চেক করার অস্থায়ী স্টাব। | **হ্যাঁ** — ডিলিট করলে মডেল/ওয়েবসাইটে সমস্যা নেই; দরকার হলে `./tools/tflm_build.sh` চালালেই আবার তৈরি হয়। |
| **`train_logs/`** | `< 1 MB` | `tools/train_common_all.sh` | লোকাল পিসিতে মডেল ট্রেইনিংয়ের সময় ও ফলাফলের লগ (`plain.log`, `aug.log` ইত্যাদি) এবং ডিবাগ আউটপুট। | **হ্যাঁ** — কেবল লগ ইতিহাস; ডিলিট করলেও পরের বার ট্রেইন করলে আবার তৈরি হয়। |

---

## কোন কোন ফোল্ডার কীভাবে পুনর্গঠন করবেন (প্রয়োজন হলে)

```bash
cd CardioEdgeAI

# common/ ও colab/-এর মাস্টার/স্লিম ডেটাসেট পুনরায় তৈরি বা রিজিউম করতে:
./tools/build_common_all.sh

# শুধু colab/ বান্ডেল আপডেট করতে (কোড পরিবর্তনের পর):
bash tools/colab_bundle.sh

# scratch/tflm/ আবার তৈরি করতে (TFLM Arena ও .ino সিনট্যাক্স চেকের জন্য):
./tools/tflm_build.sh
./tools/ino_syntax_check.sh
```
