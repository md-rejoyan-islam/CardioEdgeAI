"""Host C++17 unit tests for CardioEdgeAI wearable firmware modules:
  - deploy/esp32/CardioEdgeAI/battery_lut.h (11-point LiPo discharge curve + EMA)
  - deploy/esp32/CardioEdgeAI/clinical_engine.h (Rate Engine, VT, Couplet, Bigeminy,
    Sinus Pause, SVT Run, Lead-Off gate, waveform ring buffer, 3-class & 7-class labels)

Run: .venv/bin/python tests/test_firmware_modules.py
"""
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FW_DIR = REPO / "deploy" / "esp32" / "CardioEdgeAI"

CPP_HARNESS = r"""
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "battery_lut.h"
#include "clinical_engine.h"

static bool approx(float a, float b, float tol = 0.05f) {
  return std::fabs(a - b) <= tol;
}

int main() {
  using namespace cardio;

  // 1) Battery 11-point LiPo LUT endpoints & piecewise interpolation
  assert(approx(batteryPercentFromVoltage(4.30f), 100.0f));
  assert(approx(batteryPercentFromVoltage(4.20f), 100.0f));
  assert(approx(batteryPercentFromVoltage(4.06f), 90.0f));
  assert(approx(batteryPercentFromVoltage(3.82f), 50.0f));
  assert(approx(batteryPercentFromVoltage(3.50f), 10.0f));
  assert(approx(batteryPercentFromVoltage(3.20f), 0.0f));
  assert(approx(batteryPercentFromVoltage(2.90f), 0.0f));
  // Midpoint between 4.20V (100%) and 4.06V (90%) -> 95%
  assert(approx(batteryPercentFromVoltage(4.13f), 95.0f));

  BatteryMonitor bm;
  bm.update(3.82f);
  assert(bm.initialized() && bm.percent() == 50);
  bm.update(4.20f);
  assert(bm.voltage() > 3.82f && bm.voltage() < 4.20f);  // smoothed EMA

  // 2) Rate Engine: BRADY (<60), NORMAL (60-100), TACHY (>100)
  ClinicalEngine eng;
  eng.reset(1000);
  for (int i = 0; i < 6; i++) eng.onBeat(0, 3, 0.95f, 1.20f, 1.20f, 1000 + i * 1200);
  assert(eng.snapshot().rateState == RateState::BRADY);
  assert(std::strcmp(eng.snapshot().statusTag, "BRADY") == 0);
  assert(approx(eng.snapshot().bpmMean, 50.0f, 0.2f));

  eng.reset(0);
  for (int i = 0; i < 6; i++) eng.onBeat(0, 3, 0.95f, 0.80f, 0.80f, i * 800);
  assert(eng.snapshot().rateState == RateState::NORMAL);
  assert(approx(eng.snapshot().bpmMean, 75.0f, 0.2f));

  eng.reset(0);
  for (int i = 0; i < 6; i++) eng.onBeat(0, 3, 0.95f, 0.50f, 0.50f, i * 500);
  assert(eng.snapshot().rateState == RateState::TACHY);
  assert(std::strcmp(eng.snapshot().statusTag, "TACHY") == 0);
  assert(approx(eng.snapshot().bpmMean, 120.0f, 0.2f));

  // 3) Pattern Rules: isolated PVC (no buzz) -> Couplet (buzz) -> VT (buzz), Bigeminy, Pause >2.5s, SVT Run
  eng.reset(0);
  eng.onBeat(2, 3, 0.92f, 0.60f, 1.00f, 1000);  // 1st V -> PVC (no buzzer spam!)
  assert(std::strcmp(eng.snapshot().statusTag, "PVC") == 0);
  assert(eng.consumeBuzzerTrigger() == false);
  eng.onBeat(2, 3, 0.93f, 0.55f, 0.95f, 1600);  // 2nd V -> COUPLET (buzz!)
  assert(std::strcmp(eng.snapshot().statusTag, "COUPLET") == 0);
  assert(eng.consumeBuzzerTrigger() == true);
  eng.onBeat(2, 3, 0.94f, 0.50f, 0.90f, 2200);  // 3rd V -> VT! (buzz!)
  assert(std::strcmp(eng.snapshot().statusTag, "VT!") == 0);
  assert(eng.snapshot().countVt == 1 && eng.consumeBuzzerTrigger() == true);

  eng.reset(0);
  eng.onBeat(0, 3, 0.95f, 0.80f, 0.80f, 1000);  // N
  eng.onBeat(2, 3, 0.90f, 0.60f, 1.00f, 1600);  // V
  eng.onBeat(0, 3, 0.95f, 0.80f, 0.80f, 2600);  // N
  eng.onBeat(2, 3, 0.91f, 0.60f, 1.00f, 3200);  // V -> BIGEMINY
  assert(eng.snapshot().countBigeminy == 1);
  assert(std::strcmp(eng.snapshot().statusTag, "BIGEM") == 0);

  eng.reset(0);
  eng.onBeat(0, 3, 0.95f, 0.80f, 2.30f, 3000);  // Borderline 2.30 s <= 2.50 s -> no false pause alarm
  assert(eng.snapshot().countPause == 0);
  eng.onBeat(0, 3, 0.95f, 0.80f, 2.65f, 5650);  // Verified Pause > 2.5 s
  assert(eng.snapshot().countPause == 1);
  assert(std::strcmp(eng.snapshot().statusTag, "PAUSE!") == 0);
  // Asystole watchdog: fires even with zero new R-peaks after >3 s!
  assert(eng.checkAsystole(7000, 3000) == false);
  assert(eng.checkAsystole(9000, 3000) == true);
  assert(std::strcmp(eng.snapshot().statusTag, "ASYSTOLE!") == 0);
  assert(eng.consumeBuzzerTrigger() == true);

  eng.reset(0);
  eng.onBeat(1, 3, 0.80f, 0.55f, 0.70f, 1000);
  eng.onBeat(1, 3, 0.82f, 0.50f, 0.70f, 1500);
  eng.onBeat(1, 3, 0.85f, 0.50f, 0.70f, 2000);  // 3rd S -> SVT!
  assert(eng.snapshot().countSvtRun == 1);
  assert(std::strcmp(eng.snapshot().statusTag, "SVT!") == 0);

  // 4) 7-class beat7 labels + low-confidence abstention
  eng.reset(0);
  eng.onBeat(1, 7, 0.88f, 0.80f, 0.80f, 500);   // L (LBBB)
  eng.onBeat(6, 7, 0.91f, 0.80f, 0.80f, 1300);  // Q (Paced)
  assert(eng.snapshot().countL == 1 && eng.snapshot().countQ == 1);
  eng.onBeat(0, 3, 0.42f, 0.80f, 0.80f, 2100);  // Low confidence -> abstention tag
  assert(eng.snapshot().lowConf && std::strcmp(eng.snapshot().statusTag, "LOW CONF") == 0);

  // 5) Layer 2 4-class Rhythm AI (SR / AFIB / AFL / OTHER) + 6/10 persistence + cooldown
  eng.reset(0);
  for (int i = 0; i < 5; i++) eng.onRhythm(1, 0.91f, 1000 + i * 800, 10000);
  assert(eng.consumeBuzzerTrigger() == false);  // <6 hits: no buzzer spam!
  eng.onRhythm(1, 0.91f, 5000, 10000);          // 6th AFIB hit -> buzz!
  assert(std::strcmp(eng.snapshot().rhythmLabel, "AFIB") == 0);
  assert(eng.snapshot().rhythmCounts[1] == 6);
  assert(eng.consumeBuzzerTrigger() == true);
  eng.onRhythm(1, 0.89f, 7000, 10000);          // Within 10 s cooldown -> no repeat buzz
  assert(eng.consumeBuzzerTrigger() == false);
  for (int i = 0; i < 6; i++) eng.onRhythm(2, 0.82f, 16000 + i * 800, 10000);
  assert(std::strcmp(eng.snapshot().rhythmLabel, "AFL") == 0);
  assert(eng.consumeBuzzerTrigger() == true);

  eng.setLeadOff(true, 8000);
  assert(eng.snapshot().leadOff && std::strcmp(eng.snapshot().statusTag, "LEAD OFF") == 0);
  assert(eng.isAlertActive(8500));

  for (int i = 0; i < 150; i++) eng.pushWaveSample(static_cast<float>(i));
  float wave[kWaveRingLen];
  int wn = eng.copyWave(wave, kWaveRingLen);
  assert(wn == kWaveRingLen && approx(wave[0], 22.0f) && approx(wave[wn - 1], 149.0f));

  // 6) USB / charger safety interlock (IEC 60601-1): blocks beat/asystole while plugged in
  eng.setUsbSafetyLock(true, 9000);
  assert(eng.snapshot().usbSafetyLock && std::strcmp(eng.snapshot().statusTag, "USB LOCK!") == 0);
  assert(eng.consumeBuzzerTrigger() == true);
  uint32_t beatsBefore = eng.snapshot().totalBeats;
  eng.onBeat(2, 3, 0.99f, 0.50f, 0.50f, 9500);
  assert(eng.snapshot().totalBeats == beatsBefore);  // blocked!
  assert(eng.checkAsystole(20000, 3000) == false);   // blocked!
  eng.setUsbSafetyLock(false, 21000);
  assert(!eng.snapshot().usbSafetyLock);

  std::puts("all firmware module tests passed");
  return 0;
}
"""


def test_firmware_cpp_modules() -> None:
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "harness.cpp"
        exe = Path(td) / "harness"
        src.write_text(CPP_HARNESS, encoding="utf-8")
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-I", str(FW_DIR), str(src), "-o", str(exe)],
            check=True,
        )
        res = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
        assert "all firmware module tests passed" in res.stdout, res.stdout
        print("PASS test_firmware_cpp_modules")


def test_rhythm_header_export() -> None:
    import sys
    sys.path.append(str(REPO))
    from deploy.tflite import export_model_header as emh

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        fake_tflite = td_path / "rhythm.tflite"
        fake_tflite.write_bytes(b"\x00\x01\x02\x03")
        # Bypass TF tensor inspection on tiny synthetic byte stub
        orig_inspect = emh.inspect_tflite
        emh.inspect_tflite = lambda _: ["// outputs: [((1, 4), 'int8')]"]
        try:
            out_h = td_path / "rhythm_model.h"
            n = emh.write_header(
                fake_tflite, out_h,
                symbol_prefix="cardioedge_rhythm_model",
                guard="CARDIOEDGE_RHYTHM_MODEL_H_",
                expected_classes=(4,),
            )
            txt = out_h.read_text(encoding="utf-8")
            assert n == 4
            assert "#ifndef CARDIOEDGE_RHYTHM_MODEL_H_" in txt
            assert "cardioedge_rhythm_model_data[]" in txt
            assert "cardioedge_rhythm_model_len = 4;" in txt
        finally:
            emh.inspect_tflite = orig_inspect
        print("PASS test_rhythm_header_export")


if __name__ == "__main__":
    test_firmware_cpp_modules()
    test_rhythm_header_export()
