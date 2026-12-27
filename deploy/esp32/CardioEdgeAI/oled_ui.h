#pragma once
/*
 * CardioEdgeAI — 128x64 I2C SSD1306 OLED UI (Screen 1 / Screen 2 + Alerts).
 * Enabled with -DCARDIOEDGE_ENABLE_OLED=1 (requires Adafruit GFX + SSD1306).
 * Matches project-guides/24-full-device-oled-and-wifi-dashboard-plan.md.
 */
#include "config_pins.h"
#include "clinical_engine.h"

namespace cardio {

class OledUi {
 public:
  bool begin();
  void setScreen(int screenIdx) { screen_ = (screenIdx & 1); }
  void toggleScreen() { screen_ = 1 - screen_; }
  int screen() const { return screen_; }
  void render(const ClinicalEngine& engine, int batPct, float batV,
              bool wifiActive, unsigned long nowMs);

 private:
  int screen_ = 0;
  bool ready_ = false;
};

}  // namespace cardio

#if CARDIOEDGE_ENABLE_OLED
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

namespace cardio {

static Adafruit_SSD1306 g_ssd1306(kOledWidth, kOledHeight, &Wire, -1);

inline bool OledUi::begin() {
  Wire.begin(kI2cSdaPin, kI2cSclPin);
  ready_ = g_ssd1306.begin(SSD1306_SWITCHCAPVCC, kOledAddr);
  if (ready_) {
    g_ssd1306.clearDisplay();
    g_ssd1306.setTextSize(1);
    g_ssd1306.setTextColor(SSD1306_WHITE);
    g_ssd1306.setCursor(10, 22);
    g_ssd1306.println("CardioEdgeAI");
    g_ssd1306.setCursor(10, 36);
    g_ssd1306.println("Initializing...");
    g_ssd1306.display();
  }
  return ready_;
}

inline void OledUi::render(const ClinicalEngine& engine, int batPct, float batV,
                           bool wifiActive, unsigned long nowMs) {
  if (!ready_) return;
  const ClinicalSnapshot& s = engine.snapshot();
  g_ssd1306.clearDisplay();
  g_ssd1306.setTextSize(1);
  g_ssd1306.setTextColor(SSD1306_WHITE);

  // Emergency inverted alert overlay for Lead-Off or high-priority arrhythmia
  if (s.leadOff || engine.isAlertActive(nowMs)) {
    g_ssd1306.fillRect(0, 0, kOledWidth, kOledHeight, SSD1306_WHITE);
    g_ssd1306.setTextColor(SSD1306_BLACK);
    g_ssd1306.setCursor(6, 16);
    g_ssd1306.println(s.leadOff ? "! LEAD OFF !" : "! ARRHYTHMIA !");
    g_ssd1306.setCursor(6, 32);
    g_ssd1306.println(s.leadOff ? "CHECK PADS" : s.alertText);
    g_ssd1306.setCursor(6, 48);
    g_ssd1306.printf("HR:%3.0f  BAT:%d%%", s.bpmMean, batPct);
    g_ssd1306.display();
    return;
  }

  if (screen_ == 0) {
    // Screen 1: Top 14px status bar
    g_ssd1306.setCursor(0, 2);
    g_ssd1306.printf("HR:%2.0f %s %d%%%s", s.bpmMean, s.statusTag, batPct, wifiActive ? " W" : "");
    g_ssd1306.drawLine(0, 13, kOledWidth - 1, 13, SSD1306_WHITE);

    // Middle 38px live scrolling ECG waveform (y: 15..51)
    float wave[kWaveRingLen];
    const int n = engine.copyWave(wave, kWaveRingLen);
    if (n > 1) {
      float mn = wave[0], mx = wave[0];
      for (int i = 1; i < n; i++) {
        if (wave[i] < mn) mn = wave[i];
        if (wave[i] > mx) mx = wave[i];
      }
      const float span = (mx - mn) > 1e-4f ? (mx - mn) : 1.0f;
      int prevX = 0;
      int prevY = 33;
      for (int i = 0; i < n; i++) {
        const int x = (i * (kOledWidth - 1)) / (kWaveRingLen - 1);
        const int y = 50 - static_cast<int>(((wave[i] - mn) / span) * 34.0f);
        if (i > 0) g_ssd1306.drawLine(prevX, prevY, x, y, SSD1306_WHITE);
        prevX = x;
        prevY = y;
      }
    }

    // Bottom 12px counters
    g_ssd1306.drawLine(0, 52, kOledWidth - 1, 52, SSD1306_WHITE);
    g_ssd1306.setCursor(0, 55);
    g_ssd1306.printf("%s %.0f%% N:%lu S:%lu V:%lu",
                     s.lastLabel, s.lastConf * 100.0f,
                     (unsigned long)s.countN, (unsigned long)s.countS, (unsigned long)s.countV);
  } else {
    // Screen 2: Session summary & SoftAP address
    const unsigned long sec = s.sessionMs / 1000UL;
    g_ssd1306.setCursor(0, 2);
    g_ssd1306.printf("Time:%02lu:%02lu Beats:%lu", sec / 60UL, sec % 60UL,
                     (unsigned long)s.totalBeats);
    g_ssd1306.drawLine(0, 13, kOledWidth - 1, 13, SSD1306_WHITE);
    g_ssd1306.setCursor(0, 18);
    g_ssd1306.printf("N:%lu  S:%lu  V:%lu",
                     (unsigned long)s.countN, (unsigned long)s.countS, (unsigned long)s.countV);
    g_ssd1306.setCursor(0, 30);
    g_ssd1306.printf("R:%s VT:%lu BG:%lu",
                     s.rhythmLabel, (unsigned long)s.countVt,
                     (unsigned long)s.countBigeminy);
    g_ssd1306.setCursor(0, 42);
    g_ssd1306.printf("Bat:%d%% (%.2fV)", batPct, batV);
    g_ssd1306.setCursor(0, 54);
    g_ssd1306.printf("IP: %s", wifiActive ? kSoftApIpStr : "WiFi OFF");
  }
  g_ssd1306.display();
}

}  // namespace cardio

#else
namespace cardio {
inline bool OledUi::begin() { ready_ = false; return false; }
inline void OledUi::render(const ClinicalEngine&, int, float, bool, unsigned long) {}
}  // namespace cardio
#endif
