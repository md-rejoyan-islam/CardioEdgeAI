/* What a .tflite model needs from TFLite Micro — measured, not estimated.
 *
 * Loads a model into a real MicroInterpreter, the runtime the ESP32 firmware
 * uses, with exactly the operators the CardioEdgeAI models are built from,
 * and reports:
 *
 *   operators     every operator of the model, and any this TFLite Micro
 *                 build cannot run
 *   arena bytes   what AllocateTensors() needed — the number an ESP32 gets
 *                 from arena_used_bytes(): activations and the scratch
 *                 buffers the kernels ask for
 *   invoke time   one invoke at a time on this computer; a microcontroller
 *                 is slower by orders of magnitude
 *
 * Build with tools/tflm_build.sh, then:
 *     arena model.tflite [invokes] [arena bytes, default 64 KB]
 */
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include <unistd.h>

#include "flatbuffers/flatbuffers.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/schema/schema_generated.h"

namespace {

constexpr int kMaxOps = 32;
using Resolver = tflite::MicroMutableOpResolver<kMaxOps>;

// Every operator the models of src/models/candidates.py convert to.
Resolver MakeResolver() {
  Resolver resolver;
  resolver.AddAdd();
  resolver.AddBatchMatMul();
  resolver.AddConcatenation();
  resolver.AddConv2D();
  resolver.AddDepthwiseConv2D();
  resolver.AddFullyConnected();
  resolver.AddLogistic();
  resolver.AddMaxPool2D();
  resolver.AddMean();
  resolver.AddMul();
  resolver.AddPack();
  resolver.AddQuantize();
  resolver.AddReshape();
  resolver.AddShape();
  resolver.AddSlice();
  resolver.AddSoftmax();
  resolver.AddStridedSlice();
  resolver.AddSub();
  resolver.AddSum();
  resolver.AddTanh();
  return resolver;
}

// Keeps TFLite Micro's complaints about arenas that were too small off the
// screen, so that what the tool itself prints stays readable.
class Quiet {
 public:
  Quiet() {
    std::fflush(stderr);
    saved_ = dup(STDERR_FILENO);
    const int null = open("/dev/null", O_WRONLY);
    dup2(null, STDERR_FILENO);
    close(null);
  }
  ~Quiet() {
    std::fflush(stderr);
    dup2(saved_, STDERR_FILENO);
    close(saved_);
  }
 private:
  int saved_ = -1;
};

std::vector<char> Read(const char* path) {
  std::ifstream file(path, std::ios::binary);
  if (!file) {
    std::fprintf(stderr, "cannot read %s\n", path);
    std::exit(2);
  }
  return std::vector<char>((std::istreambuf_iterator<char>(file)),
                           std::istreambuf_iterator<char>());
}

const char* TypeName(tflite::micro::TfLiteType type) {
  switch (type) {
    case kTfLiteFloat32:
      return "float32";
    case kTfLiteInt8:
      return "int8";
    case kTfLiteUInt8:
      return "uint8";
    case kTfLiteInt16:
      return "int16";
    case kTfLiteInt32:
      return "int32";
    case kTfLiteBool:
      return "bool";
    case kTfLiteFloat16:
      return "float16";
    default:
      return "other";
  }
}

// Element i of an output, as a number whatever its type.
float Value(const TfLiteTensor* tensor, int i) {
  if (tensor->type == kTfLiteFloat32) {
    return tensor->data.f[i];
  }
  if (tensor->type == kTfLiteInt8) {
    return tensor->params.scale * (tensor->data.int8[i] - tensor->params.zero_point);
  }
  return 0.0f;
}

void PrintShape(const TfLiteTensor* tensor) {
  std::printf(" %s[", TypeName(tensor->type));
  for (int d = 0; d < tensor->dims->size; ++d) {
    std::printf("%s%d", d ? "," : "", tensor->dims->data[d]);
  }
  std::printf("]");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 2) {
    std::fprintf(stderr, "usage: arena model.tflite [invokes]\n");
    return 1;
  }
  const int invokes = argc > 2 ? std::atoi(argv[2]) : 2000;
  const size_t size = argc > 3 ? std::strtoul(argv[3], nullptr, 10) : 64 * 1024;   // the arena offered
  const std::vector<char> blob = Read(argv[1]);
  const tflite::Model* model = tflite::GetModel(blob.data());
  const tflite::SubGraph* graph = model->subgraphs()->Get(0);
  Resolver resolver = MakeResolver();

  // ---- operators ----------------------------------------------------------
  std::vector<std::string> names;
  int missing = 0;
  for (int i = 0; i < graph->operators()->size(); ++i) {
    const auto* code = model->operator_codes()->Get(graph->operators()->Get(i)->opcode_index());
    const auto builtin = static_cast<tflite::BuiltinOperator>(code->builtin_code());
    names.push_back(tflite::EnumNameBuiltinOperator(builtin));
    if (resolver.FindOp(builtin) == nullptr) {
      std::printf("unsupported %s\n", names.back().c_str());
      ++missing;
    }
  }
  std::sort(names.begin(), names.end());
  for (size_t i = 0; i < names.size();) {
    const size_t count = std::count(names.begin(), names.end(), names[i]);
    std::printf("op %s x%zu\n", names[i].c_str(), count);
    i += count;
  }
  std::printf("file_bytes %zu\n", blob.size());
  if (missing > 0) {
    std::printf("runs 0\n");
    return 3;
  }

  // ---- arena --------------------------------------------------------------
  // One attempt, in a process of its own: after a failed allocation TFLite
  // Micro is in no state to be asked again with a larger arena.
  std::vector<uint8_t> arena(size, 0);
  tflite::MicroInterpreter interpreter(model, resolver, arena.data(), arena.size());
  {
    const Quiet quiet;
    if (interpreter.AllocateTensors() != kTfLiteOk) {
      std::printf("arena 0\nruns 0\n");
      return 4;
    }
  }
  std::printf("arena %zu\n", interpreter.arena_used_bytes());   // what it needed, not what it was offered

  std::printf("inputs");
  for (int i = 0; i < interpreter.inputs_size(); ++i) {
    TfLiteTensor* input = interpreter.input_tensor(i);
    std::memset(input->data.raw, input->params.zero_point, input->bytes);   // a zero signal
    PrintShape(input);
  }
  std::printf("\n");

  // ---- invoke time --------------------------------------------------------
  if (interpreter.Invoke() != kTfLiteOk) {
    std::printf("runs 0\n");
    return 5;
  }
  const TfLiteTensor* output = interpreter.output_tensor(0);
  std::printf("output");
  PrintShape(output);
  std::printf(" %.3f %.3f %.3f\n", Value(output, 0), Value(output, 1), Value(output, 2));

  std::vector<double> ms;
  ms.reserve(invokes);
  for (int i = 0; i < invokes; ++i) {
    const auto start = std::chrono::steady_clock::now();
    interpreter.Invoke();
    ms.push_back(std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count());
  }
  std::sort(ms.begin(), ms.end());
  double mean = 0;
  for (double value : ms) {
    mean += value;
  }
  std::printf("ms mean %.4f median %.4f p95 %.4f\n", mean / ms.size(), ms[ms.size() / 2],
              ms[static_cast<size_t>(0.95 * ms.size())]);
  std::printf("runs 1\n");
  return 0;
}
