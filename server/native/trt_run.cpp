// Lớp mỏng gọi TensorRT từ Python 3.12 bằng ctypes (JetPack 5.1.3 chỉ có gói tensorrt cho Python 3.8).
// C=/usr/local/cuda-11.4/targets/aarch64-linux; g++ -O2 -std=c++14 -shared -fPIC trt_run.cpp -o libtrt_run.so -I$C/include -L$C/lib -Wl,-rpath,$C/lib -L/usr/lib/aarch64-linux-gnu -L/usr/lib/aarch64-linux-gnu/tegra -lnvinfer -lcudart
#include <NvInfer.h>
#include <cuda_runtime_api.h>
#include <cstdio>
#include <fstream>
#include <memory>
#include <string>
#include <vector>
using namespace nvinfer1;
struct Log : ILogger { void log(Severity s, const char* m) noexcept override { if (s <= Severity::kERROR) fprintf(stderr, "TRT %s\n", m); } };
static Log logger;
struct Net {
  std::unique_ptr<IRuntime> runtime; std::unique_ptr<ICudaEngine> engine; std::unique_ptr<IExecutionContext> context;
  cudaStream_t stream = nullptr;
  struct Io { std::string name; size_t bytes; void *host, *device; bool input; };
  std::vector<Io> io;
};
extern "C" {
void trt_close(Net* n) {
  if (!n) return;
  for (auto& b : n->io) { cudaFreeHost(b.host); cudaFree(b.device); }
  if (n->stream) cudaStreamDestroy(n->stream);
  n->context.reset(); n->engine.reset(); n->runtime.reset(); delete n;
}
Net* trt_open(const char* path) {
  std::ifstream f(path, std::ios::binary); std::vector<char> d((std::istreambuf_iterator<char>(f)), {});
  if (d.empty()) return nullptr;
  auto* n = new Net;
  n->runtime.reset(createInferRuntime(logger));
  if (n->runtime) n->engine.reset(n->runtime->deserializeCudaEngine(d.data(), d.size()));
  if (n->engine) n->context.reset(n->engine->createExecutionContext());
  if (!n->context || cudaStreamCreate(&n->stream)) { trt_close(n); return nullptr; }
  for (int i = 0; i < n->engine->getNbIOTensors(); i++) {
    const char* name = n->engine->getIOTensorName(i); auto dims = n->engine->getTensorShape(name); size_t bytes = 4;   // vào, ra đều float32
    for (int k = 0; k < dims.nbDims; k++) bytes *= dims.d[k];
    Net::Io b{name, bytes, nullptr, nullptr, n->engine->getTensorIOMode(name) == TensorIOMode::kINPUT};
    bool bad = n->engine->getTensorDataType(name) != DataType::kFLOAT || cudaMallocHost(&b.host, bytes) || cudaMalloc(&b.device, bytes);
    n->io.push_back(b);
    if (bad || !n->context->setTensorAddress(name, b.device)) { trt_close(n); return nullptr; }
  }
  return n;
}
void* trt_buffer(Net* n, const char* name, size_t* bytes) { for (auto& b : n->io) if (b.name == name) { *bytes = b.bytes; return b.host; } return nullptr; }
int trt_run(Net* n) {
  for (auto& b : n->io) if (b.input && cudaMemcpyAsync(b.device, b.host, b.bytes, cudaMemcpyHostToDevice, n->stream)) return 1;
  if (!n->context->enqueueV3(n->stream)) return 2;
  for (auto& b : n->io) if (!b.input && cudaMemcpyAsync(b.host, b.device, b.bytes, cudaMemcpyDeviceToHost, n->stream)) return 3;
  return cudaStreamSynchronize(n->stream) ? 4 : 0;
}
}
