#!/bin/bash
# Build tools/tflm_arena.cc against TFLite Micro for this computer, with the
# flags of TFLite Micro's own Makefile, so the arena it reports is the one the
# runtime really allocates.
#
#   tools/tflm_build.sh [directory]      default: data/.cache/scratch/tflm/src
#
# Prints the path of the tool and the TFLite Micro commit it was built from.
set -euo pipefail

here=$(cd "$(dirname "$0")/.." && pwd)
dir=${1:-$here/data/.cache/scratch/tflm/src}
mkdir -p "$(dirname "$dir")"
if [ ! -d "$dir/tensorflow/lite/micro" ]; then
  git clone --depth 1 https://github.com/tensorflow/tflite-micro.git "$dir"
fi
make -C "$dir" -f tensorflow/lite/micro/tools/make/Makefile -j"$(nproc)" microlite

downloads="$dir/tensorflow/lite/micro/tools/make/downloads"
gen="$dir/gen/linux_x86_64_default_gcc"
g++ -std=c++17 -O2 -fno-rtti -fno-exceptions -fno-threadsafe-statics -Wnon-virtual-dtor \
  -fno-unwind-tables -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections \
  -DTFLM_REMOVE_VIRTUAL_DELETE -DTF_LITE_DISABLE_X86_NEON \
  -DFLATBUFFERS_LOCALE_INDEPENDENT=0 -DFLATBUFFERS_PREFER_PRINTF=1 -DTF_LITE_USE_CTIME \
  -I"$dir" -I"$downloads" -I"$downloads/flatbuffers/include" -I"$downloads/kissfft" \
  "$here/tools/tflm_arena.cc" "$gen/lib/libtensorflow-microlite.a" \
  -lpthread -ldl -Wl,--gc-sections -o "$gen/arena"
echo "$(git -C "$dir" rev-parse --short HEAD) $gen/arena"
