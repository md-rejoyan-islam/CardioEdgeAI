#pragma once
/*
 * CardioEdgeAI — Buffered microSD offline ECG & beat logger with session recovery.
 * Enabled with -DCARDIOEDGE_ENABLE_SD_LOG=1 (uses built-in SPI.h & SD.h — zero
 * extra library dependencies).
 *
 * Files created per boot (auto-incrementing, never overwrites prior sessions):
 *   /session_0001_ecg.csv     -> t_ms,raw_mv,filtered,lead_off
 *   /session_0001_beats.csv   -> t_ms,beat_cls,conf,rhythm,hr_bpm,status,rr_pre_s,rr_post_s
 *   /session_0001_meta.json   -> session recovery & summary metadata
 */
#include "config_pins.h"
#include "clinical_engine.h"

namespace cardio {

class SdLogger {
 public:
  bool begin();
  void logSample(unsigned long tMs, int rawMv, float filtered, bool leadOff);
  void logBeat(unsigned long tMs, const char* beatCls, float conf,
               const char* rhythm, float hrBpm, const char* status,
               float rrPreS, float rrPostS);
  void flush(unsigned long tMs, uint32_t totalBeats);
  bool active() const { return active_; }
  int sessionId() const { return sessionId_; }

 private:
  bool active_ = false;
  int sessionId_ = 0;
  unsigned long lastFlushMs_ = 0;
};

}  // namespace cardio

#if CARDIOEDGE_ENABLE_SD_LOG
#include <SD.h>
#include <SPI.h>

namespace cardio {

static SPIClass g_sdSpi(HSPI);
static File g_ecgFile;
static File g_beatFile;
static char g_ecgPath[32];
static char g_beatPath[32];
static char g_metaPath[32];
static char g_ecgBuf[4096];
static size_t g_ecgBufLen = 0;

inline int findNextSessionId() {
  char probe[32];
  for (int id = 1; id <= 9999; id++) {
    snprintf(probe, sizeof(probe), "/session_%04d_ecg.csv", id);
    if (!SD.exists(probe)) return id;
  }
  return 1;
}

inline bool SdLogger::begin() {
  g_sdSpi.begin(kSdSckPin, kSdMisoPin, kSdMosiPin, kSdCsPin);
  if (!SD.begin(kSdCsPin, g_sdSpi, 10000000UL)) {
    active_ = false;
    return false;
  }
  sessionId_ = findNextSessionId();
  snprintf(g_ecgPath, sizeof(g_ecgPath), "/session_%04d_ecg.csv", sessionId_);
  snprintf(g_beatPath, sizeof(g_beatPath), "/session_%04d_beats.csv", sessionId_);
  snprintf(g_metaPath, sizeof(g_metaPath), "/session_%04d_meta.json", sessionId_);

  g_ecgFile = SD.open(g_ecgPath, FILE_WRITE);
  g_beatFile = SD.open(g_beatPath, FILE_WRITE);
  if (!g_ecgFile || !g_beatFile) {
    active_ = false;
    return false;
  }
  g_ecgFile.println("t_ms,raw_mv,filtered,lead_off");
  g_ecgFile.flush();
  g_beatFile.println("t_ms,beat_cls,conf,rhythm,hr_bpm,status,rr_pre_s,rr_post_s");
  g_beatFile.flush();
  g_ecgBufLen = 0;
  lastFlushMs_ = millis();
  active_ = true;
  return true;
}

inline void SdLogger::logSample(unsigned long tMs, int rawMv, float filtered, bool leadOff) {
  if (!active_) return;
  char line[64];
  int n = snprintf(line, sizeof(line), "%lu,%d,%.4f,%d\n",
                   tMs, rawMv, filtered, leadOff ? 1 : 0);
  if (n <= 0) return;
  if (static_cast<size_t>(n) >= sizeof(line)) n = static_cast<int>(sizeof(line)) - 1;

  // Flush before buffer overflow or once per second to avoid blocking 360 Hz ADC sampling
  if (g_ecgBufLen + static_cast<size_t>(n) >= sizeof(g_ecgBuf)) {
    g_ecgFile.write(reinterpret_cast<const uint8_t*>(g_ecgBuf), g_ecgBufLen);
    g_ecgFile.flush();
    g_ecgBufLen = 0;
    lastFlushMs_ = tMs;
  }
  memcpy(g_ecgBuf + g_ecgBufLen, line, static_cast<size_t>(n));
  g_ecgBufLen += static_cast<size_t>(n);
  if ((tMs - lastFlushMs_) >= 1000UL) {
    g_ecgFile.write(reinterpret_cast<const uint8_t*>(g_ecgBuf), g_ecgBufLen);
    g_ecgFile.flush();
    g_ecgBufLen = 0;
    lastFlushMs_ = tMs;
  }
}

inline void SdLogger::logBeat(unsigned long tMs, const char* beatCls, float conf,
                              const char* rhythm, float hrBpm, const char* status,
                              float rrPreS, float rrPostS) {
  if (!active_) return;
  g_beatFile.printf("%lu,%s,%.3f,%s,%.1f,%s,%.3f,%.3f\n",
                    tMs, beatCls, conf, rhythm, hrBpm, status, rrPreS, rrPostS);
  g_beatFile.flush();
}

inline void SdLogger::flush(unsigned long tMs, uint32_t totalBeats) {
  if (!active_) return;
  if (g_ecgBufLen > 0) {
    g_ecgFile.write(reinterpret_cast<const uint8_t*>(g_ecgBuf), g_ecgBufLen);
    g_ecgFile.flush();
    g_ecgBufLen = 0;
  }
  File mf = SD.open(g_metaPath, FILE_WRITE);
  if (mf) {
    mf.printf("{\"session_id\":%d,\"fs_hz\":360,\"last_t_ms\":%lu,\"total_beats\":%lu,\"ecg_file\":\"%s\",\"beats_file\":\"%s\"}\n",
              sessionId_, tMs, static_cast<unsigned long>(totalBeats), g_ecgPath, g_beatPath);
    mf.close();
  }
  lastFlushMs_ = tMs;
}

}  // namespace cardio

#else
namespace cardio {
inline bool SdLogger::begin() { active_ = false; return false; }
inline void SdLogger::logSample(unsigned long, int, float, bool) {}
inline void SdLogger::logBeat(unsigned long, const char*, float, const char*, float, const char*, float, float) {}
inline void SdLogger::flush(unsigned long, uint32_t) {}
}  // namespace cardio
#endif
