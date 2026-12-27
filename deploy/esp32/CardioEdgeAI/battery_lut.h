#pragma once
/*
 * CardioEdgeAI — 11-point LiPo discharge curve lookup table (3.20V - 4.20V).
 * Piecewise linear interpolation replaces naive linear mapping across LiPo's
 * flat mid-discharge plateau.
 */

namespace cardio {

struct LutPoint {
  float voltage;
  float percent;
};

constexpr int kBatteryLutSize = 11;
constexpr LutPoint kBatteryLut[kBatteryLutSize] = {
    {4.20f, 100.0f},
    {4.06f,  90.0f},
    {3.98f,  80.0f},
    {3.92f,  70.0f},
    {3.87f,  60.0f},
    {3.82f,  50.0f},
    {3.79f,  40.0f},
    {3.75f,  30.0f},
    {3.68f,  20.0f},
    {3.50f,  10.0f},
    {3.20f,   0.0f},
};

inline float batteryPercentFromVoltage(float v) {
  if (v >= kBatteryLut[0].voltage) return 100.0f;
  if (v <= kBatteryLut[kBatteryLutSize - 1].voltage) return 0.0f;
  for (int i = 0; i < kBatteryLutSize - 1; i++) {
    const float v_hi = kBatteryLut[i].voltage;
    const float v_lo = kBatteryLut[i + 1].voltage;
    if (v <= v_hi && v >= v_lo) {
      const float span = v_hi - v_lo;
      const float t = (span > 0.0f) ? (v - v_lo) / span : 0.0f;
      return kBatteryLut[i + 1].percent + t * (kBatteryLut[i].percent - kBatteryLut[i + 1].percent);
    }
  }
  return 0.0f;
}

class BatteryMonitor {
 public:
  void update(float rawVoltage) {
    if (!initialized_) {
      voltage_ = rawVoltage;
      initialized_ = true;
    } else {
      // Gentle EMA smoothing against transient Wi-Fi / buzzer load dips
      voltage_ = 0.8f * voltage_ + 0.2f * rawVoltage;
    }
    percent_ = batteryPercentFromVoltage(voltage_);
  }

  float voltage() const { return voltage_; }
  int percent() const { return static_cast<int>(percent_ + 0.5f); }
  bool initialized() const { return initialized_; }

 private:
  float voltage_ = 0.0f;
  float percent_ = 0.0f;
  bool initialized_ = false;
};

}  // namespace cardio
