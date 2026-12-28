#pragma once
/*
 * CardioEdgeAI — Layer 2 Rate Engine & Layer 3 Clinical Pattern Rules.
 * Pure C++17 header (zero Arduino/TFLM dependency) so tests/test_firmware_modules.py
 * can unit-test every rule directly with g++ on the host PC.
 *
 * Implements:
 *   - Mean / min / max BPM over a 16-beat RR ring buffer
 *   - Orthogonal rate state: BRADY (<60 BPM), NORMAL (60-100 BPM), TACHY (>100 BPM)
 *   - Pattern rules: VT (>=3 consecutive V), Couplet (2 consecutive V),
 *     Bigeminy (N-V-N-V), Sinus Pause (RR > 2.0 s), SVT Run (>=3 consecutive S)
 *   - Display-downsampled waveform ring buffer (128 samples) for OLED & SoftAP UI
 *   - Session counters for 3-class (N/S/V) or 7-class (N/L/R/S/V/F/Q) beat models
 */
#include <cstdint>
#include <cstring>

namespace cardio {

constexpr int kWaveRingLen = 128;
constexpr int kRrRingLen   = 16;
constexpr int kSeqRingLen  = 8;
constexpr int kRhyHistLen  = 10;

constexpr float kBradyBpmThreshold  = 60.0f;
constexpr float kTachyBpmThreshold  = 100.0f;
constexpr float kPauseSecThreshold  = 2.5f;   // Strict pause threshold (matches Phase 1 web engine)
constexpr float kLowConfThreshold   = 0.55f;  // Abstention warning threshold
constexpr int   kRhyPersistHits     = 6;      // Require >= 6/10 AFIB/AFL beats before alert
constexpr unsigned long kRhyMinEpisodeMs = 10000UL;   // Minimum 10 s sustained episode before AFIB/AFL buzz
constexpr unsigned long kRhyDefaultCooldownMs = 30000UL;  // 30 s duplicate-alert suppression
constexpr unsigned long kDefaultAsystoleMs = 3000UL;

enum class RateState : uint8_t { UNKNOWN = 0, BRADY = 1, NORMAL = 2, TACHY = 3 };
enum class AlertTier : uint8_t { NONE = 0, INFO = 1, CLINICAL = 2, CRITICAL = 3 };

inline const char* rateStateName(RateState s) {
  switch (s) {
    case RateState::BRADY:  return "BRADY";
    case RateState::NORMAL: return "NORMAL";
    case RateState::TACHY:  return "TACHY";
    default:                return "INIT";
  }
}

inline const char* beatClassName(int cls, int numClasses) {
  if (numClasses == 7) {
    static constexpr const char* kBeat7[7] = {"N", "L", "R", "S", "V", "F", "Q"};
    return (cls >= 0 && cls < 7) ? kBeat7[cls] : "?";
  }
  static constexpr const char* kBeat3[3] = {"N", "S", "V"};
  return (cls >= 0 && cls < 3) ? kBeat3[cls] : "?";
}

inline const char* rhythmClassName(int cls) {
  static constexpr const char* kRhythm4[4] = {"SR", "AFIB", "AFL", "OTHER"};
  return (cls >= 0 && cls < 4) ? kRhythm4[cls] : "UNK";
}

// Normalize 3-class or 7-class index into canonical 'N', 'S', 'V', or 'O' for pattern rules.
inline char canonicalBeatChar(int cls, int numClasses) {
  const char* s = beatClassName(cls, numClasses);
  return s[0];
}

struct ClinicalSnapshot {
  unsigned long sessionMs = 0;
  uint32_t totalBeats     = 0;
  uint32_t countN         = 0;
  uint32_t countL         = 0;
  uint32_t countR         = 0;
  uint32_t countS         = 0;
  uint32_t countV         = 0;
  uint32_t countF         = 0;
  uint32_t countQ         = 0;

  uint32_t countVt        = 0;
  uint32_t countBigeminy  = 0;
  uint32_t countPause     = 0;
  uint32_t countSvtRun    = 0;

  // Layer 2 4-class Rhythm AI state (orthogonal to RateState)
  char rhythmLabel[8]     = {'S', 'R', '\0', '\0', '\0', '\0', '\0', '\0'};
  float rhythmConf        = 0.0f;
  uint32_t rhythmCounts[4] = {0, 0, 0, 0};  // SR, AFIB, AFL, OTHER

  float bpmMean           = 0.0f;
  float bpmMin            = 0.0f;
  float bpmMax            = 0.0f;
  RateState rateState     = RateState::UNKNOWN;

  char lastLabel[4]       = {'-', '\0', '\0', '\0'};
  float lastConf          = 0.0f;
  char statusTag[16]      = "NORM";
  char alertText[32]      = "";
  unsigned long alertUntilMs = 0;
  bool triggerBuzzer      = false;
  bool leadOff            = false;
  bool signalPoor         = false;
  bool lowConf            = false;
  bool asystoleAlert      = false;
  bool usbSafetyLock      = false;
  AlertTier alertTier     = AlertTier::NONE;
  uint32_t suppressedAlerts = 0;  // Alerts suppressed by poor SQI / low confidence
};

class ClinicalEngine {
 public:
  void reset(unsigned long nowMs = 0) {
    snap_ = ClinicalSnapshot{};
    sessionStartMs_ = nowMs;
    lastBeatMs_ = 0;
    rrCount_ = 0;
    rrHead_ = 0;
    seqCount_ = 0;
    consecV_ = 0;
    consecS_ = 0;
    rhyHistCount_ = 0;
    rhyHistHead_ = 0;
    lastRhythmBuzzMs_ = 0;
    lastAsystoleBuzzMs_ = 0;
    rhyEpisodeStartMs_ = 0;
    rhyEpisodeCls_ = 0;
    waveCount_ = 0;
    waveHead_ = 0;
    std::memset(rrRing_, 0, sizeof(rrRing_));
    std::memset(seqRing_, 0, sizeof(seqRing_));
    std::memset(rhyHist_, 0, sizeof(rhyHist_));
    std::memset(waveRing_, 0, sizeof(waveRing_));
    std::strncpy(snap_.statusTag, "INIT", sizeof(snap_.statusTag) - 1);
  }

  void pushWaveSample(float value) {
    waveRing_[waveHead_] = value;
    waveHead_ = (waveHead_ + 1) % kWaveRingLen;
    if (waveCount_ < kWaveRingLen) waveCount_++;
  }

  // Hardware safety interlock: refuse ECG analysis whenever USB/mains charger VBUS is present
  void setUsbSafetyLock(bool usbPresent, unsigned long nowMs) {
    const bool entering = usbPresent && !snap_.usbSafetyLock;
    snap_.usbSafetyLock = usbPresent;
    if (usbPresent) {
      std::strncpy(snap_.statusTag, "USB LOCK!", sizeof(snap_.statusTag) - 1);
      setAlert("UNPLUG USB/CHARGER TO SCAN!", nowMs, 3000UL, entering);
    } else if (std::strcmp(snap_.statusTag, "USB LOCK!") == 0) {
      std::strncpy(snap_.statusTag, "INIT", sizeof(snap_.statusTag) - 1);
      snap_.alertText[0] = '\0';
    }
  }

  void setLeadOff(bool off, unsigned long nowMs) {
    snap_.leadOff = off;
    if (off && !snap_.usbSafetyLock) {
      std::strncpy(snap_.statusTag, "LEAD OFF", sizeof(snap_.statusTag) - 1);
      setAlert("LEAD OFF - CHECK PADS", nowMs, 2000UL, false);
    }
  }

  void setSignalPoor(bool poor) {
    snap_.signalPoor = poor;
    if (poor && !snap_.leadOff && !snap_.usbSafetyLock) {
      std::strncpy(snap_.statusTag, "NOISY", sizeof(snap_.statusTag) - 1);
    }
  }

  void onBeat(int cls, int numClasses, float conf, float rrPreSec, float rrPostSec,
              unsigned long nowMs) {
    if (snap_.usbSafetyLock) return;
    snap_.sessionMs = (nowMs >= sessionStartMs_) ? (nowMs - sessionStartMs_) : 0;
    lastBeatMs_ = nowMs;
    snap_.asystoleAlert = false;
    snap_.signalPoor = false;
    snap_.lowConf = (conf < kLowConfThreshold);
    snap_.totalBeats++;
    snap_.lastConf = conf;

    const char* name = beatClassName(cls, numClasses);
    std::strncpy(snap_.lastLabel, name, sizeof(snap_.lastLabel) - 1);
    snap_.lastLabel[sizeof(snap_.lastLabel) - 1] = '\0';

    const char c = canonicalBeatChar(cls, numClasses);
    if (c == 'N') snap_.countN++;
    else if (c == 'L') snap_.countL++;
    else if (c == 'R') snap_.countR++;
    else if (c == 'S') snap_.countS++;
    else if (c == 'V') snap_.countV++;
    else if (c == 'F') snap_.countF++;
    else if (c == 'Q') snap_.countQ++;

    // Record RR for rate engine (plausible physiological range: 0.25s - 3.5s)
    const float rrUse = (rrPostSec >= 0.25f && rrPostSec <= 3.5f) ? rrPostSec
                      : ((rrPreSec >= 0.25f && rrPreSec <= 3.5f) ? rrPreSec : 0.0f);
    if (rrUse > 0.0f) {
      rrRing_[rrHead_] = rrUse;
      rrHead_ = (rrHead_ + 1) % kRrRingLen;
      if (rrCount_ < kRrRingLen) rrCount_++;
      recomputeRate();
    }

    // Track recent canonical beats for sequence pattern rules
    if (seqCount_ < kSeqRingLen) {
      seqRing_[seqCount_++] = c;
    } else {
      std::memmove(seqRing_, seqRing_ + 1, kSeqRingLen - 1);
      seqRing_[kSeqRingLen - 1] = c;
    }

    // Consecutive runs
    consecV_ = (c == 'V') ? (consecV_ + 1) : 0;
    consecS_ = (c == 'S') ? (consecS_ + 1) : 0;

    // Default status tag from orthogonal rate state
    if (snap_.rateState == RateState::BRADY) {
      std::strncpy(snap_.statusTag, "BRADY", sizeof(snap_.statusTag) - 1);
    } else if (snap_.rateState == RateState::TACHY) {
      std::strncpy(snap_.statusTag, "TACHY", sizeof(snap_.statusTag) - 1);
    } else {
      std::strncpy(snap_.statusTag, "NORM", sizeof(snap_.statusTag) - 1);
    }

    // Pattern rules (highest clinical urgency overrides statusTag & sets alert)
    const bool pauseHit = (rrPostSec > kPauseSecThreshold || rrPreSec > kPauseSecThreshold);
    const bool bigeminyHit = (seqCount_ >= 4 &&
                              seqRing_[seqCount_ - 4] == 'N' &&
                              seqRing_[seqCount_ - 3] == 'V' &&
                              seqRing_[seqCount_ - 2] == 'N' &&
                              seqRing_[seqCount_ - 1] == 'V');

    if (consecV_ >= 3) {
      snap_.countVt++;
      std::strncpy(snap_.statusTag, "VT!", sizeof(snap_.statusTag) - 1);
      setAlert("ALERT: VT RUN DETECTED", nowMs, 2500UL, true, AlertTier::CRITICAL);
    } else if (pauseHit) {
      snap_.countPause++;
      std::strncpy(snap_.statusTag, "PAUSE!", sizeof(snap_.statusTag) - 1);
      setAlert("ALERT: SINUS PAUSE >2.5s", nowMs, 2500UL, true, AlertTier::CRITICAL);
    } else if (bigeminyHit && !snap_.lowConf && !snap_.signalPoor) {
      snap_.countBigeminy++;
      std::strncpy(snap_.statusTag, "BIGEM", sizeof(snap_.statusTag) - 1);
      setAlert("ALERT: BIGEMINY (N-V-N-V)", nowMs, 2000UL, true, AlertTier::CLINICAL);
    } else if (consecS_ >= 3 && !snap_.lowConf && !snap_.signalPoor) {
      snap_.countSvtRun++;
      std::strncpy(snap_.statusTag, "SVT!", sizeof(snap_.statusTag) - 1);
      setAlert("ALERT: SVT / PAC RUN", nowMs, 2000UL, false, AlertTier::INFO);
    } else if (consecV_ == 2) {
      std::strncpy(snap_.statusTag, "COUPLET", sizeof(snap_.statusTag) - 1);
      setAlert("INFO: PVC COUPLET", nowMs, 2000UL, false, AlertTier::INFO);
    } else if (c == 'V') {
      // Isolated single PVC: informational only — never buzzes (prevents alarm fatigue)
      std::strncpy(snap_.statusTag, "PVC", sizeof(snap_.statusTag) - 1);
      setAlert("INFO: ISOLATED PVC", nowMs, 1500UL, false, AlertTier::INFO);
    } else if (c == 'S') {
      std::strncpy(snap_.statusTag, "PAC", sizeof(snap_.statusTag) - 1);
    } else if (snap_.lowConf) {
      snap_.suppressedAlerts++;
      std::strncpy(snap_.statusTag, "LOW CONF", sizeof(snap_.statusTag) - 1);
    } else if (snap_.rateState == RateState::TACHY && rrCount_ >= 4) {
      setAlert("INFO: TACHYCARDIA >100", nowMs, 1800UL, false, AlertTier::INFO);
    }
  }

  // Independent watchdog: detects cardiac arrest / missed beats even when no new R-peak arrives!
  bool checkAsystole(unsigned long nowMs, unsigned long timeoutMs = kDefaultAsystoleMs) {
    if (snap_.usbSafetyLock || snap_.leadOff || snap_.totalBeats == 0 || lastBeatMs_ == 0 || nowMs <= lastBeatMs_) {
      return false;
    }
    if ((nowMs - lastBeatMs_) > timeoutMs) {
      snap_.asystoleAlert = true;
      std::strncpy(snap_.statusTag, "ASYSTOLE!", sizeof(snap_.statusTag) - 1);
      const bool shouldBuzz = (lastAsystoleBuzzMs_ == 0) || ((nowMs - lastAsystoleBuzzMs_) >= 3000UL);
      setAlert("ALERT: NO BEAT >3s (CHECK!)", nowMs, 3000UL, shouldBuzz, AlertTier::CRITICAL);
      if (shouldBuzz) {
        snap_.countPause++;
        lastAsystoleBuzzMs_ = nowMs;
      }
      return true;
    }
    return false;
  }

  // Episode-based persistence for AFib/AFL: requires >= 6/10 hits AND >= 10 s sustained duration
  // plus 30 s duplicate cooldown; suppressed automatically when SQI is poor or lead is off.
  void onRhythm(int cls, float conf, unsigned long nowMs, unsigned long buzzCooldownMs = kRhyDefaultCooldownMs) {
    if (snap_.usbSafetyLock || cls < 0 || cls >= 4) return;
    snap_.rhythmCounts[cls]++;
    snap_.rhythmConf = conf;
    std::strncpy(snap_.rhythmLabel, rhythmClassName(cls), sizeof(snap_.rhythmLabel) - 1);
    snap_.rhythmLabel[sizeof(snap_.rhythmLabel) - 1] = '\0';

    if (snap_.leadOff || snap_.signalPoor) {
      snap_.suppressedAlerts++;
      return;
    }

    const uint8_t vote = ((cls == 1 || cls == 2) && conf >= kLowConfThreshold) ? static_cast<uint8_t>(cls) : 0;
    rhyHist_[rhyHistHead_] = vote;
    rhyHistHead_ = (rhyHistHead_ + 1) % kRhyHistLen;
    if (rhyHistCount_ < kRhyHistLen) rhyHistCount_++;

    int hitsCls = 0;
    for (int i = 0; i < rhyHistCount_; i++) {
      if (rhyHist_[i] == cls && (cls == 1 || cls == 2)) hitsCls++;
    }
    if ((cls == 1 || cls == 2) && conf >= kLowConfThreshold && hitsCls >= kRhyPersistHits) {
      if (rhyEpisodeCls_ != cls) {
        rhyEpisodeCls_ = cls;
        rhyEpisodeStartMs_ = nowMs;
      }
      const bool minDurMet = (nowMs >= rhyEpisodeStartMs_) && ((nowMs - rhyEpisodeStartMs_) >= kRhyMinEpisodeMs);
      if (minDurMet) {
        const bool shouldBuzz = (lastRhythmBuzzMs_ == 0) || ((nowMs - lastRhythmBuzzMs_) >= buzzCooldownMs);
        setAlert(cls == 1 ? "ALERT: SUSTAINED AFIB" : "ALERT: SUSTAINED AFL", nowMs, 2500UL, shouldBuzz, AlertTier::CLINICAL);
        if (shouldBuzz) lastRhythmBuzzMs_ = nowMs;
        std::strncpy(snap_.statusTag, snap_.rhythmLabel, sizeof(snap_.statusTag) - 1);
      } else {
        setAlert(cls == 1 ? "INFO: POSSIBLE AFIB" : "INFO: POSSIBLE AFL", nowMs, 1500UL, false, AlertTier::INFO);
      }
    } else if (cls == 0 || hitsCls < 3) {
      rhyEpisodeCls_ = 0;
      rhyEpisodeStartMs_ = 0;
    }
  }

  bool consumeBuzzerTrigger() {
    const bool t = snap_.triggerBuzzer;
    snap_.triggerBuzzer = false;
    return t;
  }

  bool isAlertActive(unsigned long nowMs) const {
    return snap_.alertText[0] != '\0' && nowMs < snap_.alertUntilMs;
  }

  void tickSession(unsigned long nowMs) {
    snap_.sessionMs = (nowMs >= sessionStartMs_) ? (nowMs - sessionStartMs_) : 0;
  }

  const ClinicalSnapshot& snapshot() const { return snap_; }

  // Copy ordered oldest->newest waveform samples into dst[0..outLen-1]
  int copyWave(float* dst, int maxLen) const {
    const int n = (waveCount_ < maxLen) ? waveCount_ : maxLen;
    const int start = (waveHead_ - n + kWaveRingLen) % kWaveRingLen;
    for (int i = 0; i < n; i++) {
      dst[i] = waveRing_[(start + i) % kWaveRingLen];
    }
    return n;
  }

 private:
  void setAlert(const char* text, unsigned long nowMs, unsigned long durMs, bool buzz,
                AlertTier tier = AlertTier::INFO) {
    std::strncpy(snap_.alertText, text, sizeof(snap_.alertText) - 1);
    snap_.alertText[sizeof(snap_.alertText) - 1] = '\0';
    snap_.alertUntilMs = nowMs + durMs;
    snap_.alertTier = tier;
    if (buzz) snap_.triggerBuzzer = true;
  }

  void recomputeRate() {
    if (rrCount_ == 0) return;
    float sum = 0.0f;
    float mn = 999.0f;
    float mx = 0.0f;
    for (int i = 0; i < rrCount_; i++) {
      const float r = rrRing_[i];
      if (r <= 0.0f) continue;
      const float bpm = 60.0f / r;
      sum += r;
      if (bpm < mn) mn = bpm;
      if (bpm > mx) mx = bpm;
    }
    const float meanRr = sum / static_cast<float>(rrCount_);
    snap_.bpmMean = (meanRr > 0.0f) ? (60.0f / meanRr) : 0.0f;
    snap_.bpmMin = (mn < 999.0f) ? mn : 0.0f;
    snap_.bpmMax = mx;
    if (snap_.bpmMean < kBradyBpmThreshold) snap_.rateState = RateState::BRADY;
    else if (snap_.bpmMean > kTachyBpmThreshold) snap_.rateState = RateState::TACHY;
    else snap_.rateState = RateState::NORMAL;
  }

  ClinicalSnapshot snap_{};
  unsigned long sessionStartMs_ = 0;
  unsigned long lastBeatMs_ = 0;
  float rrRing_[kRrRingLen]{};
  int rrCount_ = 0;
  int rrHead_ = 0;
  char seqRing_[kSeqRingLen]{};
  int seqCount_ = 0;
  int consecV_ = 0;
  int consecS_ = 0;
  uint8_t rhyHist_[kRhyHistLen]{};
  int rhyHistCount_ = 0;
  int rhyHistHead_ = 0;
  unsigned long lastRhythmBuzzMs_ = 0;
  unsigned long lastAsystoleBuzzMs_ = 0;
  unsigned long rhyEpisodeStartMs_ = 0;
  int rhyEpisodeCls_ = 0;
  float waveRing_[kWaveRingLen]{};
  int waveCount_ = 0;
  int waveHead_ = 0;
};

}  // namespace cardio
