#!/bin/bash
# Syntax-check the ESP32 sketch on this computer, against the TFLite Micro
# sources tools/tflm_build.sh cloned — the real headers, so a call the
# runtime does not have, or a name the sketch never declared, shows here
# and not at the first upload. The Arduino core and the ADC calls are
# stand-ins: this finds errors of the C++, not of the board.
#
#   tools/tflm_build.sh              # once: clones and builds TFLite Micro
#   tools/ino_syntax_check.sh        # prints "the sketch compiles" or the errors
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
src=$here/data/.cache/scratch/tflm/src
sketch=$here/deploy/esp32/CardioEdgeAI
work=$here/data/.cache/scratch/ino_check
[ -d "$src/tensorflow/lite/micro" ] || { echo "no TFLite Micro sources at $src — run tools/tflm_build.sh first"; exit 2; }
downloads=$src/tensorflow/lite/micro/tools/make/downloads
rm -rf "$work"
mkdir -p "$work/stub/tensorflow/lite/micro" "$work/stub/tensorflow/lite/schema"
cp "$sketch/CardioEdgeAI.ino" "$sketch/"*.h "$work/"

# The sketch includes the Arduino library's headers, which are older than
# the sources here and laid out differently: these three forward to them.
echo "// stand-in: the Arduino library's header, on this TFLM's resolver" > "$work/stub/TensorFlowLite_ESP32.h"
cat > "$work/stub/tensorflow/lite/micro/all_ops_resolver.h" <<'EOF'
#pragma once
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
namespace tflite {
class AllOpsResolver : public MicroMutableOpResolver<128> {
 public:
  AllOpsResolver() {}
};
}  // namespace tflite
EOF
echo "// stand-in: not in this TFLM version" > "$work/stub/tensorflow/lite/micro/micro_error_reporter.h"
echo '#include "tensorflow/lite/micro/schema/schema_generated.h"' > "$work/stub/tensorflow/lite/schema/schema_generated.h"

# What Arduino.h gives a sketch: the macros after the TFLM headers, which
# they would break.
cat > "$work/stub/arduino_stub.h" <<'EOF'
#include <cmath>
#include <cstdint>
#include <cstring>
constexpr int ADC_11db = 3;
constexpr int HIGH = 1;
constexpr int LOW = 0;
constexpr int OUTPUT = 1;
constexpr int INPUT_PULLUP = 2;
constexpr int INPUT_PULLDOWN = 3;
inline unsigned long millis() { return 0; }
inline unsigned long micros() { return 0; }
inline void analogReadResolution(int) {}
inline void analogSetPinAttenuation(int, int) {}
inline uint32_t analogReadMilliVolts(int) { return 0; }
inline void pinMode(int, int) {}
inline int digitalRead(int) { return 0; }
inline void digitalWrite(int, int) {}
struct SerialStub {
  void begin(unsigned long) {}
  void println(const char*) {}
  template <typename... Args> void printf(const char*, Args...) {}
};
static SerialStub Serial;
EOF
cat > "$work/sketch.cpp" <<'EOF'
#include "tensorflow/lite/micro/all_ops_resolver.h"
#include "tensorflow/lite/micro/micro_error_reporter.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"
#define constrain(amt, low, high) ((amt) < (low) ? (low) : ((amt) > (high) ? (high) : (amt)))
#define max(a, b) ((a) > (b) ? (a) : (b))
#include "arduino_stub.h"
#include "CardioEdgeAI.ino"
EOF

g++ -std=c++17 -fsyntax-only -Wall -Wno-unused-parameter -x c++ \
  -I "$work/stub" -I "$work" -I "$src" -I "$downloads" -I "$downloads/flatbuffers/include" \
  "$work/sketch.cpp" 2>&1 | grep -v -E 'note:|^ +[0-9]+ \||^ +\^|In file included' || true
if g++ -std=c++17 -fsyntax-only -w -x c++ \
     -I "$work/stub" -I "$work" -I "$src" -I "$downloads" -I "$downloads/flatbuffers/include" \
     "$work/sketch.cpp" 2>/dev/null; then
  echo "the sketch compiles (syntax and TFLite Micro headers at $(git -C "$src" rev-parse --short HEAD 2>/dev/null || echo '?'))"
else
  echo "the sketch does not compile — see above"
  exit 1
fi
