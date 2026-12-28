/*
 * CardioEdgeAI — ESP32-S3 real-time ECG arrhythmia classification & wearable UI
 * (TensorFlow Lite Micro, full-integer INT8 model)
 *
 * Pipeline on device (mirrors training parity):
 *   ADC @ 360 Hz (GPIO 4) -> 0.5-40 Hz biquad bandpass -> 50 Hz notch
 *   -> LO+/LO- (GPIO 6/7) & clipping/flatline SQI gate -> z-score over 10 s rolling
 *   buffer -> derivative R-peak detector (adaptive threshold + refractory)
 *   -> on each new R peak: classify the PREVIOUS beat (its window is
 *   complete and post-RR is now known) -> Layer 2 Rate Engine (<60 / >100 BPM)
 *   + Layer 3 Pattern Rules (VT, Couplet, Bigeminy, Sinus Pause, SVT Run)
 *   -> Serial output + optional I2C OLED (GPIO 8/9), Buzzer (GPIO 15),
 *   Buttons (GPIO 16/17), Battery % LUT (GPIO 5), and SoftAP 192.168.4.1 dashboard.
 *
 * Hardware pinout matches project-guides/23-wearable-circuit-power-and-pinout-wiring.md.
 * Compile-time flags in config_pins.h / platformio.ini:
 *   CARDIOEDGE_ENABLE_OLED       (0/1) — 128x64 SSD1306 2-screen UI
 *   CARDIOEDGE_ENABLE_WIFI       (0/1) — SoftAP live web dashboard + CSV/JSON report
 *   CARDIOEDGE_USE_LEADOFF_PINS  (0/1) — AD8232 LO+/LO- pins (GPIO 6/7)
 *
 * Library: TensorFlowLite_ESP32 (+ Adafruit SSD1306 & GFX when OLED=1)
 * Model:   model.h next to this sketch
 *          (regenerate: .venv/bin/python deploy/tflite/export_model_header.py)
 */
#include <TensorFlowLite_ESP32.h>
#include "tensorflow/lite/micro/all_ops_resolver.h"
#include "tensorflow/lite/micro/micro_error_reporter.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"

#include "config_pins.h"
#include "battery_lut.h"
#include "clinical_engine.h"
#include "oled_ui.h"
#include "wifi_dashboard.h"
#include "sd_logger.h"
#include "model.h"
#if CARDIOEDGE_ENABLE_RHYTHM_MODEL
#include "rhythm_model.h"
#endif

// ---------- configuration ----------
constexpr int           kSampleRate       = 360;    // Hz (MIT-BIH native rate)
constexpr unsigned long kSampleIntervalUs = (1000000UL + kSampleRate / 2) / kSampleRate;  // 2778 us (~360.0 Hz)
constexpr int           kWindowBefore     = 144;    // 0.4 s
constexpr int           kWindowAfter      = 216;    // 0.6 s
constexpr int           kWindowLen        = kWindowBefore + kWindowAfter;  // 360
constexpr float         kZscoreBufferSec  = 10.0f;  // rolling normalization window
constexpr int           kZscoreLen        = (int)(kZscoreBufferSec * kSampleRate);
constexpr int           kWarmupSamples    = 5 * kSampleRate;  // 5 s stabilization before first verdict
constexpr int           kAdcPin           = cardio::kAdcPin;  // AD8232 OUT (GPIO 4)
constexpr int           kAdcClipLowMv     = 15;     // near 0 V rail saturation
constexpr int           kAdcClipHighMv    = 3285;   // near 3.3 V rail saturation
constexpr int           kMaxClipPerWindow = 36;     // >10% clipped samples -> SIGNAL_POOR
constexpr int           kTensorArenaSize  = 48 * 1024;
constexpr int           kWaveDownsample   = 10;     // 360 Hz / 10 = 36 Hz display ring
// Fixed RR normalization from training (src/models/cnn.py)
constexpr float         kRrMean = 0.8f, kRrStd = 0.3f;

// ---------- TFLite Micro ----------
const tflite::Model*      model       = nullptr;   // from model.h, set in setup()
tflite::AllOpsResolver    resolver;
tflite::MicroInterpreter* interpreter = nullptr;
TfLiteTensor*             sig_input  = nullptr;
TfLiteTensor*             rr_input   = nullptr;
TfLiteTensor*             output     = nullptr;
int                       g_numClasses = 3;        // 3 (beat) or 7 (beat7)
static uint8_t            tensor_arena[kTensorArenaSize];

#if CARDIOEDGE_ENABLE_RHYTHM_MODEL
// Optional Layer 2 Rhythm AI (4-class SR/AFIB/AFL/OTHER; 1-beat or 5-beat sequence)
const tflite::Model*      g_rhythm_model       = nullptr;
tflite::MicroInterpreter* g_rhythm_interpreter = nullptr;
TfLiteTensor*             g_rhythm_win_in[5]   = {nullptr, nullptr, nullptr, nullptr, nullptr};
int                       g_rhythm_win_count   = 0;
TfLiteTensor*             g_rhythm_rr_in       = nullptr;
TfLiteTensor*             g_rhythm_out         = nullptr;
uint8_t*                  g_rhythm_arena       = nullptr;
float                     g_seq5[5][kWindowLen];
int                       g_seq5_filled        = 0;
int                       g_seq5_head          = 0;  // O(1) circular ring pointer (no memmove)
#if !(defined(BOARD_HAS_PSRAM) && defined(ARDUINO_ARCH_ESP32))
static uint8_t            g_rhythm_arena_static[cardio::kRhythmArenaSize];
#endif
#endif

// ---------- wearable modules ----------
cardio::ClinicalEngine g_clinical;
cardio::BatteryMonitor g_battery;
cardio::OledUi         g_oled;
cardio::WifiDashboard  g_wifi;
cardio::SdLogger       g_sd;
unsigned long          g_lastBatteryMs   = 0;
unsigned long          g_lastUiMs        = 0;
unsigned long          g_lastHwStatMs    = 0;
unsigned long          g_sampleCountWin  = 0;
unsigned long          g_droppedTicksWin = 0;
unsigned long          g_maxDtUsWin      = 0;
unsigned long          g_leadoffEvents   = 0;
unsigned long          g_lastReattachMs  = 0;
unsigned long          g_lastRecoveryMs  = 0;
unsigned long          g_buzzerUntilMs   = 0;
unsigned long          g_lastBtnScreenMs = 0;
unsigned long          g_lastBtnResetMs  = 0;
bool                   g_btnScreenPrev   = true;
bool                   g_btnResetPrev    = true;
int                    g_waveTick        = 0;
#if defined(ARDUINO_ARCH_ESP32) && (CARDIOEDGE_ENABLE_OLED || CARDIOEDGE_ENABLE_WIFI)
TaskHandle_t           g_uiTaskHandle    = nullptr;
#endif

// ---------- signal state (O(1) circular ring buffers — zero memmove @ 360 Hz) ----------
float g_ecg[kWindowLen];          // window being collected (current beat)
float g_prev[kWindowLen];         // completed window of previous beat
float g_hist[kZscoreLen];         // circular rolling buffer for z-score
int   g_hist_len = 0;
int   g_hist_head = 0;
double g_hist_sum = 0.0;
double g_hist_sumsq = 0.0;
unsigned long g_hist_recomp_tick = 0;
bool  g_prevLeadOff = false;
bool  g_prevUsbLock = false;
unsigned long g_lastSampleUs = 0;
bool  g_warmupDone = false;
int   g_sampleIdx = -999;         // position within current window collection
int   g_clipCount = 0;            // clipped samples in current window
int   g_prevClipCount = 0;        // clipped samples in completed previous window
float g_lastVal = 0;
// Causal Pan-Tompkins-lite MWI R-peak detector state (80 ms = 29 samples @ 360 Hz)
constexpr int kMwiWin = 29;
constexpr int kRPeakBackLen = 48;     // ~133 ms history to center R-peak on |filtered| max
constexpr int kPeakWaitSamples = 18;  // 50 ms post-peak confirmation window
float g_mwiBuf[kMwiWin];
int   g_mwiHead = 0;
float g_mwiSum = 0.0f;
float g_mwiSpki = 0.0f;
float g_mwiNpki = 0.0f;
bool  g_mwiArmed = false;
float g_mwiSearchPeak = 0.0f;
int   g_mwiSearchAge = 0;
float g_filtBack[kRPeakBackLen];
int   g_filtBackHead = 0;
unsigned long g_sampleTick = 0;
unsigned long g_lastR_Tick = 0;
unsigned long g_lastDecay_Tick = 0;

// R-peak bookkeeping (ms timestamps; ring of last 6 for local RR)
unsigned long g_r_ms[6]; int g_r_n = 0;
constexpr unsigned long kRefractoryMs = 300;  // Suppresses giant T-waves on low-amp QRS (F1=0.982)

// Band-pass state (biquads @ 360 Hz: 0.5 Hz HP + 40 Hz LP, Q ~ 0.707)
struct Biquad { float b0, b1, b2, a1, a2, x1, x2, y1, y2; };
// scipy.signal.butter(2, 0.5/40, fs=360) — a1/a2 stored for the
// "y = b*x - a1*y1 - a2*y2" convention of runBiquad. The previous values
// were internally inconsistent: the HP pair was unstable (pole 1.26) and
// the LP pair was a ~9 Hz design with a1's sign flipped.
Biquad g_hp = { 0.993848f, -1.987697f, 0.993848f, -1.987659f, 0.987735f, 0, 0, 0, 0 };
Biquad g_lp = { 0.080424f, 0.160847f, 0.080424f, -1.053330f, 0.375025f, 0, 0, 0, 0 };
// Mains: a notch at 50 Hz (the grid of Bangladesh; for a 60 Hz grid see
// src/evaluation/frequency_response.py). The dataset removed 50 Hz by its
// filter (-18.6 dB); the band-pass above keeps most of it (-5.7 dB), and the
// networks have never seen a beat with it. Zeros on the unit circle at
// 50 Hz, poles at r = 0.95: -3 dB from 47 to 53 Hz, so the grid may drift;
// 0.3 dB at 40 Hz. Measured with the rest of the chain: -39 dB at 50 Hz.
Biquad g_notch = { 0.951250f, -1.221296f, 0.951250f, -1.221296f, 0.902500f, 0, 0, 0, 0 };

float runBiquad(Biquad& f, float x) {
  float y = f.b0 * x + f.b1 * f.x1 + f.b2 * f.x2 - f.a1 * f.y1 - f.a2 * f.y2;
  f.x2 = f.x1; f.x1 = x; f.y2 = f.y1; f.y1 = y;
  return y;
}

// Reset filter & rolling stats cleanly when electrode pads detach/reconnect
void resetSignalState() {
  g_hp.x1 = g_hp.x2 = g_hp.y1 = g_hp.y2 = 0.0f;
  g_lp.x1 = g_lp.x2 = g_lp.y1 = g_lp.y2 = 0.0f;
  g_notch.x1 = g_notch.x2 = g_notch.y1 = g_notch.y2 = 0.0f;
  g_hist_len = 0;
  g_hist_head = 0;
  g_hist_sum = 0.0;
  g_hist_sumsq = 0.0;
  g_hist_recomp_tick = 0;
  g_warmupDone = false;
  g_sampleIdx = -999;
  g_clipCount = 0;
  g_prevClipCount = 0;
  g_lastVal = 0.0f;
  memset(g_mwiBuf, 0, sizeof(g_mwiBuf));
  g_mwiHead = 0;
  g_mwiSum = 0.0f;
  g_mwiSpki = 0.0f;
  g_mwiNpki = 0.0f;
  g_mwiArmed = false;
  g_mwiSearchPeak = 0.0f;
  g_mwiSearchAge = 0;
  memset(g_filtBack, 0, sizeof(g_filtBack));
  g_filtBackHead = 0;
  g_sampleTick = 0;
  g_lastR_Tick = 0;
  g_lastDecay_Tick = 0;
  g_r_n = 0;
#if CARDIOEDGE_ENABLE_RHYTHM_MODEL
  g_seq5_filled = 0;
  g_seq5_head = 0;
#endif
}

void updateBattery(unsigned long nowMs, bool force = false) {
  if (!force && (nowMs - g_lastBatteryMs) < cardio::kBatteryReadMs) return;
  g_lastBatteryMs = nowMs;
  const float rawV = analogReadMilliVolts(cardio::kBatteryPin) * cardio::kBatteryDivMult * 0.001f;
  g_battery.update(rawV);
}

void triggerBuzzer(unsigned long nowMs, unsigned long durMs = cardio::kBuzzerBeepMs) {
  g_buzzerUntilMs = nowMs + durMs;
  digitalWrite(cardio::kBuzzerPin, HIGH);
}

void serviceUi(unsigned long nowMs) {
  // Non-blocking buzzer timeout
  if (g_buzzerUntilMs != 0 && nowMs >= g_buzzerUntilMs) {
    g_buzzerUntilMs = 0;
    digitalWrite(cardio::kBuzzerPin, LOW);
  }
  // Debounced push buttons (active LOW with INPUT_PULLUP)
  const bool screenBtn = (digitalRead(cardio::kBtnScreenPin) != 0);
  if (g_btnScreenPrev && !screenBtn && (nowMs - g_lastBtnScreenMs) > cardio::kBtnDebounceMs) {
    g_lastBtnScreenMs = nowMs;
    g_oled.toggleScreen();
  }
  g_btnScreenPrev = screenBtn;

  const bool resetBtn = (digitalRead(cardio::kBtnSessionPin) != 0);
  if (g_btnResetPrev && !resetBtn && (nowMs - g_lastBtnResetMs) > cardio::kBtnDebounceMs) {
    g_lastBtnResetMs = nowMs;
    g_clinical.reset(nowMs);
    Serial.println("SESSION reset via button");
  }
  g_btnResetPrev = resetBtn;

  g_clinical.tickSession(nowMs);
  updateBattery(nowMs);
  if (g_clinical.consumeBuzzerTrigger()) triggerBuzzer(nowMs);

  // Refresh OLED (~20 Hz) and serve SoftAP HTTP dashboard
  if ((nowMs - g_lastUiMs) >= 50UL) {
    g_lastUiMs = nowMs;
    g_oled.render(g_clinical, g_battery.percent(), g_battery.voltage(), g_wifi.active(), nowMs);
  }
  g_wifi.poll(g_battery.percent(), g_battery.voltage());
}

#if defined(ARDUINO_ARCH_ESP32) && (CARDIOEDGE_ENABLE_OLED || CARDIOEDGE_ENABLE_WIFI)
void uiTaskLoop(void*) {
  for (;;) {
    serviceUi(millis());
    vTaskDelay(pdMS_TO_TICKS(15));
  }
}
#endif

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetPinAttenuation(kAdcPin, ADC_11db);
  analogSetPinAttenuation(cardio::kBatteryPin, ADC_11db);

#if CARDIOEDGE_USE_LEADOFF_PINS
  pinMode(cardio::kLoPlusPin, INPUT_PULLDOWN);
  pinMode(cardio::kLoMinusPin, INPUT_PULLDOWN);
#endif
#if CARDIOEDGE_ENABLE_USB_INTERLOCK
  pinMode(cardio::kUsbDetectPin, INPUT_PULLDOWN);
#endif
  pinMode(cardio::kBuzzerPin, OUTPUT);
  digitalWrite(cardio::kBuzzerPin, LOW);
  pinMode(cardio::kBtnScreenPin, INPUT_PULLUP);
  pinMode(cardio::kBtnSessionPin, INPUT_PULLUP);

  g_clinical.reset(millis());
  updateBattery(millis(), true);

  static tflite::MicroErrorReporter micro_error_reporter;
  model = tflite::GetModel(cardioedge_model_data);
  static tflite::MicroInterpreter static_interpreter(
      model, resolver, tensor_arena, kTensorArenaSize, &micro_error_reporter);
  interpreter = &static_interpreter;
  if (interpreter->AllocateTensors() != kTfLiteOk) {
    Serial.println("AllocateTensors failed - increase kTensorArenaSize");
    while (true) {}
  }
  // Bind window (360 bytes) and RR (4 bytes) inputs dynamically by tensor byte size
  // so TFLite graph input reordering across TF versions never swaps inputs.
  sig_input = nullptr;
  rr_input  = nullptr;
  for (size_t i = 0; i < interpreter->inputs_size(); i++) {
    TfLiteTensor* t = interpreter->input(i);
    if (!t || t->type != kTfLiteInt8) continue;
    if (t->bytes == (size_t)kWindowLen && !sig_input) sig_input = t;
    else if (t->bytes == 4 && !rr_input) rr_input = t;
  }
  output = interpreter->output(0);
  if (!sig_input || !rr_input || !output || output->type != kTfLiteInt8 ||
      (output->bytes != 3 && output->bytes != 7)) {
    Serial.println("Model tensor shape/type mismatch (expected int8[360] + int8[4] -> int8[3|7])");
    while (true) {}
  }
  g_numClasses = static_cast<int>(output->bytes);

#if CARDIOEDGE_ENABLE_RHYTHM_MODEL
  // Allocate rhythm interpreter arena in Octal PSRAM when available on N16R8
#if defined(BOARD_HAS_PSRAM) && defined(ARDUINO_ARCH_ESP32)
  g_rhythm_arena = static_cast<uint8_t*>(ps_malloc(cardio::kRhythmArenaSize));
  if (!g_rhythm_arena) {
    Serial.println("Rhythm PSRAM allocation failed");
    while (true) {}
  }
#else
  g_rhythm_arena = g_rhythm_arena_static;
#endif
  g_rhythm_model = tflite::GetModel(cardioedge_rhythm_model_data);
  static tflite::MicroInterpreter static_rhythm_interpreter(
      g_rhythm_model, resolver, g_rhythm_arena, cardio::kRhythmArenaSize, &micro_error_reporter);
  g_rhythm_interpreter = &static_rhythm_interpreter;
  if (g_rhythm_interpreter->AllocateTensors() != kTfLiteOk) {
    Serial.println("Rhythm AllocateTensors failed - increase kRhythmArenaSize");
    while (true) {}
  }
  g_rhythm_win_count = 0;
  g_rhythm_rr_in = nullptr;
  for (size_t i = 0; i < g_rhythm_interpreter->inputs_size(); i++) {
    TfLiteTensor* t = g_rhythm_interpreter->input(i);
    if (!t || t->type != kTfLiteInt8) continue;
    if (t->bytes == (size_t)kWindowLen && g_rhythm_win_count < 5) {
      g_rhythm_win_in[g_rhythm_win_count++] = t;
    } else if (t->bytes == 4 && !g_rhythm_rr_in) {
      g_rhythm_rr_in = t;
    }
  }
  g_rhythm_out = g_rhythm_interpreter->output(0);
  if ((g_rhythm_win_count != 1 && g_rhythm_win_count != 5) || !g_rhythm_rr_in ||
      !g_rhythm_out || g_rhythm_out->type != kTfLiteInt8 || g_rhythm_out->bytes != 4) {
    Serial.println("Rhythm model shape mismatch (expected 1 or 5 x int8[360] + int8[4] -> int8[4])");
    while (true) {}
  }
#endif

  const bool oledOk = g_oled.begin();
  const bool wifiOk = g_wifi.begin(&g_clinical);
  const bool sdOk   = g_sd.begin();
#if defined(ARDUINO_ARCH_ESP32) && (CARDIOEDGE_ENABLE_OLED || CARDIOEDGE_ENABLE_WIFI)
  // Run OLED & SoftAP on Core 0 so Core 1 stays strictly at 360 Hz ADC sampling
  xTaskCreatePinnedToCore(uiTaskLoop, "CardioUI", 6144, nullptr, 1, &g_uiTaskHandle, 0);
#endif
  Serial.printf("CardioEdgeAI ready (RESEARCH PROTOTYPE - NOT FOR DIAGNOSIS). classes=%d oled=%d wifi=%d sd=%d(sid=%d) ap=%s\n",
                g_numClasses, oledOk ? 1 : 0, wifiOk ? 1 : 0, sdOk ? 1 : 0, g_sd.sessionId(), cardio::kSoftApIpStr);
}

float normRr(float sec)  { return (sec - kRrMean) / kRrStd; }
float meanRr(int from, int to) {  // mean of g_r_ms[from..to), seconds
  float s = 0; int n = 0;
  for (int i = from; i < to; i++, n++) s += (g_r_ms[i] - g_r_ms[i - 1]) / 1000.0f;
  return n ? s / n : kRrMean;
}

void classifyPrevBeat(const float* window, int clipCount, unsigned long nowMs) {
  if (g_hist_len < kWarmupSamples) {
    Serial.println("WARMUP buffering ECG...");
    return;
  }
  if (clipCount > kMaxClipPerWindow) {
    g_clinical.setSignalPoor(true);
    Serial.printf("SIGNAL_POOR clipped=%d/%d\n", clipCount, kWindowLen);
    return;
  }
  // RR features of the PREVIOUS beat, now that its post-RR is known:
  // g_r_ms[g_r_n-2] = previous beat, g_r_ms[g_r_n-1] = current beat.
  int cur = g_r_n - 1, prev = g_r_n - 2;
  float pre  = (prev - 1 >= 0) ? (g_r_ms[prev] - g_r_ms[prev - 1]) / 1000.0f : kRrMean;
  float post = (g_r_ms[cur] - g_r_ms[prev]) / 1000.0f;
  int lo = max(0, prev - 5);
  float local = meanRr(max(lo + 1, 1), prev + 1);
  float rr[4] = { normRr(pre), normRr(post), normRr(local),
                  local > 0 ? (pre / local - 1.0f) / kRrStd : 0.0f };

  // O(1) rolling z-score from running sum/sumsq (re-synced periodically to prevent drift)
  const float invN = 1.0f / (float)max(g_hist_len, 1);
  float mean = (float)(g_hist_sum * invN);
  float var = (float)(g_hist_sumsq * invN - (double)mean * (double)mean);
  float sd = sqrtf(var > 0.0f ? var : 0.0f);
  if (sd < 1e-4f) {
    g_clinical.setSignalPoor(true);
    Serial.println("SIGNAL_POOR flat_or_leadoff");
    return;
  }

  // quantize both inputs to int8
  float sscale = sig_input->params.scale == 0 ? 1.0f : sig_input->params.scale;
  int   szp    = sig_input->params.zero_point;
  for (int i = 0; i < kWindowLen; i++) {
    float v = (window[i] - mean) / sd;
    sig_input->data.int8[i] =
        (int8_t)constrain(lroundf(v / sscale) + szp, -128, 127);
  }
  float rscale = rr_input->params.scale == 0 ? 1.0f : rr_input->params.scale;
  int   rzp    = rr_input->params.zero_point;
  for (int i = 0; i < 4; i++)
    rr_input->data.int8[i] =
        (int8_t)constrain(lroundf(rr[i] / rscale) + rzp, -128, 127);

  const unsigned long t0Us = micros();
  if (interpreter->Invoke() != kTfLiteOk) { Serial.println("invoke failed"); return; }
  const unsigned long latUs = micros() - t0Us;
  int best = 0;
  for (int c = 1; c < g_numClasses; c++)
    if (output->data.int8[c] > output->data.int8[best]) best = c;
  float oscale = output->params.scale == 0 ? 1.0f : output->params.scale;
  float conf = (output->data.int8[best] - output->params.zero_point) * oscale;

  g_clinical.onBeat(best, g_numClasses, conf, pre, post, nowMs);

#if CARDIOEDGE_ENABLE_RHYTHM_MODEL
  // Update 5-beat normalized context ring using O(1) head index (no memmove)
  for (int i = 0; i < kWindowLen; i++) g_seq5[g_seq5_head][i] = (window[i] - mean) / sd;
  const int latestSlot = g_seq5_head;
  g_seq5_head = (g_seq5_head + 1) % 5;
  if (g_seq5_filled < 5) g_seq5_filled++;
  if (g_rhythm_interpreter && (g_rhythm_win_count == 1 || g_seq5_filled == 5)) {
    const int oldestSlot = (g_seq5_filled == 5) ? g_seq5_head : 0;
    for (int w = 0; w < g_rhythm_win_count; w++) {
      const float* src = (g_rhythm_win_count == 1) ? g_seq5[latestSlot] : g_seq5[(oldestSlot + w) % 5];
      TfLiteTensor* wt = g_rhythm_win_in[w];
      float ws = wt->params.scale == 0 ? 1.0f : wt->params.scale;
      int wzp = wt->params.zero_point;
      for (int i = 0; i < kWindowLen; i++)
        wt->data.int8[i] = (int8_t)constrain(lroundf(src[i] / ws) + wzp, -128, 127);
    }
    float rs = g_rhythm_rr_in->params.scale == 0 ? 1.0f : g_rhythm_rr_in->params.scale;
    int rzp2 = g_rhythm_rr_in->params.zero_point;
    for (int i = 0; i < 4; i++)
      g_rhythm_rr_in->data.int8[i] = (int8_t)constrain(lroundf(rr[i] / rs) + rzp2, -128, 127);

    if (g_rhythm_interpreter->Invoke() == kTfLiteOk) {
      int rbest = 0;
      for (int c = 1; c < 4; c++)
        if (g_rhythm_out->data.int8[c] > g_rhythm_out->data.int8[rbest]) rbest = c;
      float ros = g_rhythm_out->params.scale == 0 ? 1.0f : g_rhythm_out->params.scale;
      float rconf = (g_rhythm_out->data.int8[rbest] - g_rhythm_out->params.zero_point) * ros;
      g_clinical.onRhythm(rbest, rconf, nowMs, cardio::kRhythmBuzzCooldownMs);
    }
  }
#endif

  const cardio::ClinicalSnapshot& snap = g_clinical.snapshot();
  g_sd.logBeat(nowMs, cardio::beatClassName(best, g_numClasses), conf,
               snap.rhythmLabel, snap.bpmMean, snap.statusTag, pre, post);
  Serial.printf("BEAT %s conf=%.2f rhy=%s hr=%.0f state=%s rr_pre=%.2fs rr_post=%.2fs bat=%d%% lat_us=%lu\n",
                cardio::beatClassName(best, g_numClasses), conf, snap.rhythmLabel, snap.bpmMean,
                snap.statusTag, pre, post, g_battery.percent(), latUs);
}

void loop() {
  unsigned long nowUs = micros();
  if (g_lastSampleUs == 0) g_lastSampleUs = nowUs;
  unsigned long elapsedUs = nowUs - g_lastSampleUs;
  if (elapsedUs < kSampleIntervalUs) {
#if !(defined(ARDUINO_ARCH_ESP32) && (CARDIOEDGE_ENABLE_OLED || CARDIOEDGE_ENABLE_WIFI))
    serviceUi(millis());
#endif
    return;  // exact 360 Hz tick (2778 us)
  }
  if (elapsedUs > 4 * kSampleIntervalUs) g_lastSampleUs = nowUs;
  else g_lastSampleUs += kSampleIntervalUs;

  unsigned long now = millis();
  // Periodic 5 s hardware validation telemetry (sampling stability, jitter, battery, recovery)
  if ((now - g_lastHwStatMs) >= 5000UL) {
    const unsigned long winMs = max(1UL, now - g_lastHwStatMs);
    const float actualFs = (1000.0f * (float)g_sampleCountWin) / (float)winMs;
    Serial.printf("HWSTAT t_s=%lu fs_hz=%.2f max_dt_us=%lu dropped=%lu bat_v=%.2f bat_pct=%d wifi=%d leadoff_cnt=%lu recovery_ms=%lu\n",
                  now / 1000UL, actualFs, g_maxDtUsWin, g_droppedTicksWin,
                  g_battery.voltage(), g_battery.percent(), g_wifi.active() ? 1 : 0,
                  g_leadoffEvents, g_lastRecoveryMs);
    g_sd.flush(now, g_clinical.snapshot().totalBeats);
    g_lastHwStatMs = now;
    g_sampleCountWin = 0;
    g_droppedTicksWin = 0;
    g_maxDtUsWin = 0;
  }
  g_sampleCountWin++;
  if (elapsedUs > g_maxDtUsWin) g_maxDtUsWin = elapsedUs;
  if (elapsedUs > 2 * kSampleIntervalUs) g_droppedTicksWin += (elapsedUs / kSampleIntervalUs) - 1;
#if CARDIOEDGE_ENABLE_USB_INTERLOCK
  // IEC 60601-1 safety interlock: NEVER scan ECG when USB / mains charger 5V VBUS is attached
  const bool usbConnected = (digitalRead(cardio::kUsbDetectPin) == HIGH);
  g_clinical.setUsbSafetyLock(usbConnected, now);
  if (usbConnected) {
    if (!g_prevUsbLock) {
      resetSignalState();
      Serial.println("USB_SAFETY_LOCK: Unplug USB/charger before attaching electrodes to skin!");
    }
    g_prevUsbLock = true;
    return;
  }
  g_prevUsbLock = false;
#endif
#if CARDIOEDGE_USE_LEADOFF_PINS
  const bool leadOff = (digitalRead(cardio::kLoPlusPin) == HIGH) ||
                       (digitalRead(cardio::kLoMinusPin) == HIGH);
  g_clinical.setLeadOff(leadOff, now);
  if (leadOff) {
    if (!g_prevLeadOff) {
      resetSignalState();  // Clear biquad filter & z-score state on disconnect
      g_leadoffEvents++;
    }
    g_prevLeadOff = true;
    return;
  }
  if (g_prevLeadOff) g_lastReattachMs = now;  // Start measuring post-reattach recovery
  g_prevLeadOff = false;
#else
  g_clinical.setLeadOff(false, now);
#endif

  // Independent asystole / no-beat watchdog (fires even when no new R-peak arrives!)
  g_clinical.checkAsystole(now, cardio::kAsystoleTimeoutMs);

  int rawMv = analogReadMilliVolts(kAdcPin);
  bool clipped = (rawMv <= kAdcClipLowMv || rawMv >= kAdcClipHighMv);
  float raw = rawMv * 0.001f;
  float filtered = runBiquad(g_notch, runBiquad(g_lp, runBiquad(g_hp, raw)));
  g_sd.logSample(now, rawMv, filtered, false);

  if (++g_waveTick >= kWaveDownsample) {
    g_waveTick = 0;
    g_clinical.pushWaveSample(filtered);
  }

  // Clipped O(1) circular rolling buffer: prevents a single cough/motion spike
  // from inflating rolling SD and crushing normal beats for the next 10 seconds.
  float statVal = filtered;
  if (g_hist_len >= kWarmupSamples) {
    const float invN = 1.0f / (float)g_hist_len;
    const float curMean = (float)(g_hist_sum * invN);
    const float curVar = (float)(g_hist_sumsq * invN - (double)curMean * (double)curMean);
    const float curSd = sqrtf(curVar > 1e-6f ? curVar : 1e-6f);
    const float maxDev = 5.0f * curSd;
    if (statVal > curMean + maxDev) statVal = curMean + maxDev;
    else if (statVal < curMean - maxDev) statVal = curMean - maxDev;
  }
  if (g_hist_len < kZscoreLen) {
    g_hist[g_hist_head] = statVal;
    g_hist_sum += (double)statVal;
    g_hist_sumsq += (double)statVal * (double)statVal;
    g_hist_head = (g_hist_head + 1) % kZscoreLen;
    g_hist_len++;
    if (!g_warmupDone && g_hist_len >= kWarmupSamples) {
      g_warmupDone = true;
      if (g_lastReattachMs > 0) g_lastRecoveryMs = now - g_lastReattachMs;
      Serial.println("WARMUP complete (5 s) — classifying beats");
    }
  } else {
    const float old = g_hist[g_hist_head];
    g_hist_sum -= (double)old;
    g_hist_sumsq -= (double)old * (double)old;
    g_hist[g_hist_head] = statVal;
    g_hist_sum += (double)statVal;
    g_hist_sumsq += (double)statVal * (double)statVal;
    g_hist_head = (g_hist_head + 1) % kZscoreLen;
    if (++g_hist_recomp_tick >= 1000UL) {
      g_hist_recomp_tick = 0;
      double s = 0.0, s2 = 0.0;
      for (int i = 0; i < kZscoreLen; i++) { s += g_hist[i]; s2 += (double)g_hist[i] * (double)g_hist[i]; }
      g_hist_sum = s;
      g_hist_sumsq = s2;
    }
  }

  // Causal Pan-Tompkins-lite MWI R-peak detector (F1 0.98-1.00, ~7-9 ms jitter vs expert R)
  const float d = filtered - g_lastVal;
  g_lastVal = filtered;
  const float sq = d * d;
  g_mwiSum -= g_mwiBuf[g_mwiHead];
  g_mwiBuf[g_mwiHead] = sq;
  g_mwiSum += sq;
  g_mwiHead = (g_mwiHead + 1) % kMwiWin;
  if (g_mwiSum < 0.0f) g_mwiSum = 0.0f;
  const float mwi = g_mwiSum / (float)kMwiWin;

  g_filtBack[g_filtBackHead] = filtered;
  g_filtBackHead = (g_filtBackHead + 1) % kRPeakBackLen;
  g_sampleTick++;

  bool rPeak = false;
  unsigned long peakMs = now;
  const unsigned long refrSamples = (unsigned long)(kRefractoryMs * kSampleRate / 1000UL);
  if (!g_warmupDone) {
    if (g_sampleTick > (unsigned long)kMwiWin) {
      if (mwi > g_mwiSpki) g_mwiSpki = mwi;
      g_mwiNpki = 0.995f * g_mwiNpki + 0.005f * mwi;
    }
  } else {
    // Missed-beat gentle decay (prevents high spike from blinding low-amp beats for >1.35 s)
    const unsigned long decayGap = (unsigned long)(135UL * kSampleRate / 100UL);
    const unsigned long decayCooldown = (unsigned long)(45UL * kSampleRate / 100UL);
    if ((g_sampleTick - g_lastR_Tick) > decayGap && (g_sampleTick - g_lastDecay_Tick) > decayCooldown) {
      g_mwiSpki = max(g_mwiSpki * 0.80f, g_mwiNpki * 3.5f);
      g_lastDecay_Tick = g_sampleTick;
    }
    if (g_mwiSpki < g_mwiNpki * 3.5f) g_mwiSpki = g_mwiNpki * 3.5f;
    // Causal-MWI v2 (k=0.36, 300 ms refr, capped npki/spki -> F1 0.975-1.000 incl. low_amp=0.982!)
    const float thr = g_mwiNpki + 0.36f * (g_mwiSpki - g_mwiNpki);
    if (!g_mwiArmed) {
      if (mwi > thr && (g_lastR_Tick == 0 || (g_sampleTick - g_lastR_Tick) > refrSamples)) {
        g_mwiArmed = true;
        g_mwiSearchPeak = mwi;
        g_mwiSearchAge = 0;
      } else {
        const float nFloor = max(g_mwiNpki, 1e-8f);
        const float nVal = min(mwi, 2.5f * nFloor);
        g_mwiNpki = 0.985f * g_mwiNpki + 0.015f * nVal;
      }
    } else {
      if (mwi > g_mwiSearchPeak) {
        g_mwiSearchPeak = mwi;
        g_mwiSearchAge = 0;
      } else {
        g_mwiSearchAge++;
      }
      if (g_mwiSearchAge >= kPeakWaitSamples || mwi < 0.5f * thr) {
        // Locate exact |filtered| peak inside the last kRPeakBackLen samples
        int bestBack = 0;
        float bestAbs = -1.0f;
        const int scan = min(kRPeakBackLen, kMwiWin + g_mwiSearchAge + 2);
        for (int b = 0; b < scan; b++) {
          const int idx = (g_filtBackHead - 1 - b + kRPeakBackLen) % kRPeakBackLen;
          const float av = fabsf(g_filtBack[idx]);
          if (av > bestAbs) { bestAbs = av; bestBack = b; }
        }
        const unsigned long candTick = (g_sampleTick > (unsigned long)bestBack) ? (g_sampleTick - (unsigned long)bestBack) : 0;
        if (g_lastR_Tick == 0 || (candTick - g_lastR_Tick) > refrSamples) {
          g_lastR_Tick = candTick;
          peakMs = now - (unsigned long)((bestBack * 1000UL) / kSampleRate);
          rPeak = true;
        }
        const float updPeak = min(g_mwiSearchPeak, 2.5f * g_mwiSpki);
        g_mwiSpki = 0.875f * g_mwiSpki + 0.125f * updPeak;
        g_mwiArmed = false;
      }
    }
  }

  if (rPeak) {
    // classify the previous beat now that its post-RR is known
    if (g_sampleIdx >= kWindowAfter) classifyPrevBeat(g_prev, g_prevClipCount, peakMs);
    // bookkeeping: shift timestamps, start collecting the new window
    if (g_r_n < 6) g_r_ms[g_r_n++] = peakMs;
    else { memmove(g_r_ms, g_r_ms + 1, 5 * sizeof(unsigned long));
           g_r_ms[5] = peakMs; }
    g_sampleIdx = -(kWindowBefore - 1);
    g_clipCount = clipped ? 1 : 0;
  }

  if (g_sampleIdx > -kWindowBefore && g_sampleIdx < kWindowAfter) {
    g_ecg[kWindowBefore - 1 + g_sampleIdx] = filtered;
    if (clipped) g_clipCount++;
    g_sampleIdx++;
    if (g_sampleIdx == kWindowAfter) {   // window complete -> stage it
      memcpy(g_prev, g_ecg, sizeof(g_ecg));
      g_prevClipCount = g_clipCount;
      g_sampleIdx = kWindowAfter + 1;    // done until next R peak
    }
  }
}
