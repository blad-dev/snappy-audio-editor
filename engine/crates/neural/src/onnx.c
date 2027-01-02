/* The few calls of onnxruntime's C API that onnx.rs needs: one float input and one float output. */

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "onnxruntime_c_api.h"

static const OrtApi *api(void) { return OrtGetApiBase()->GetApi(ORT_API_VERSION); }

/* 1 if it went well */
static int ok(OrtStatus *status) {
  if (status == NULL) return 1;
  api()->ReleaseStatus(status);
  return 0;
}

/* The runtime keeps one environment for the process, so another is only another reference to it. */
int snappy_onnx_load(const void *model, size_t size, int threads, OrtEnv **env, OrtSession **session) {
  OrtSessionOptions *options = NULL;
  int loaded = ok(api()->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "snappy", env)) &&
               ok(api()->CreateSessionOptions(&options)) && ok(api()->SetIntraOpNumThreads(options, threads)) &&
               ok(api()->SetInterOpNumThreads(options, 1)) && ok(api()->DisableCpuMemArena(options)) &&
               ok(api()->CreateSessionFromArray(*env, model, size, options, session));
  api()->ReleaseSessionOptions(options);
  return loaded;
}

void snappy_onnx_free(OrtEnv *env, OrtSession *session) {
  api()->ReleaseSession(session);
  api()->ReleaseEnv(env);
}

OrtRunOptions *snappy_onnx_new_run(void) {
  OrtRunOptions *run = NULL;
  ok(api()->CreateRunOptions(&run));
  return run;
}

/* From any thread: the runs with it end soon, and fail. */
void snappy_onnx_stop(OrtRunOptions *run) { ok(api()->RunOptionsSetTerminate(run)); }

void snappy_onnx_free_run(OrtRunOptions *run) { api()->ReleaseRunOptions(run); }

int snappy_onnx_run(OrtSession *session, OrtRunOptions *run, const char *input_name, const char *output_name,
                    float *input, const int64_t *input_shape, float *output, const int64_t *output_shape, size_t count,
                    size_t dimensions) {
  OrtMemoryInfo *memory = NULL;
  OrtValue *in = NULL, *out = NULL;
  const size_t bytes = count * sizeof(float);
  const ONNXTensorElementDataType type = ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT;
  int ran = ok(api()->CreateCpuMemoryInfo(OrtDeviceAllocator, OrtMemTypeDefault, &memory)) &&
            ok(api()->CreateTensorWithDataAsOrtValue(memory, input, bytes, input_shape, dimensions, type, &in)) &&
            ok(api()->CreateTensorWithDataAsOrtValue(memory, output, bytes, output_shape, dimensions, type, &out)) &&
            ok(api()->Run(session, run, &input_name, (const OrtValue *const *)&in, 1, &output_name, 1, &out));
  api()->ReleaseValue(in);
  api()->ReleaseValue(out);
  api()->ReleaseMemoryInfo(memory);
  return ran;
}

/* The models for recognition have several inputs and outputs, of sizes that only the run tells. */

int snappy_onnx_open(const ORTCHAR_T *path, int threads, OrtEnv **env, OrtSession **session) {
  OrtSessionOptions *options = NULL;
  int loaded = ok(api()->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "snappy", env)) &&
               ok(api()->CreateSessionOptions(&options)) && ok(api()->SetIntraOpNumThreads(options, threads)) &&
               ok(api()->SetInterOpNumThreads(options, 1)) && ok(api()->DisableCpuMemArena(options)) &&
               ok(api()->CreateSession(*env, path, options, session));
  api()->ReleaseSessionOptions(options);
  return loaded;
}

/* The graphics card that onnxruntime's WebGPU plugin can work on: one with memory of its own before one that is part of
 * the processor. */
static const OrtEpDevice *card(const OrtEpDevice *const *devices, size_t count) {
  const OrtEpDevice *best = NULL;
  for (size_t i = 0; i < count; i++) {
    const OrtHardwareDevice *device = api()->EpDevice_Device(devices[i]);
    if (strcmp(api()->EpDevice_EpName(devices[i]), "WebGpuExecutionProvider") != 0) continue;
    if (api()->HardwareDevice_Type(device) != OrtHardwareDeviceType_GPU) continue;
    const char *discrete = api()->GetKeyValue(api()->HardwareDevice_Metadata(device), "Discrete");
    const int own = (discrete != NULL && strcmp(discrete, "1") == 0) || api()->HardwareDevice_VendorId(device) == 0x10de;
    if (best == NULL || own) best = devices[i];
    if (own) break;
  }
  return best;
}

/* As snappy_onnx_open, on the graphics card, by the plugin in the file `library`. */
int snappy_onnx_open_on_card(const ORTCHAR_T *path, const ORTCHAR_T *library, OrtEnv **env, OrtSession **session) {
  /* One more reference, for good: with the last one the runtime would unload the plugin, and its threads may still run. */
  static OrtEnv *kept = NULL;
  const OrtEpDevice *const *devices = NULL;
  size_t count = 0;
  const OrtEpDevice *chosen = NULL;
  OrtSessionOptions *options = NULL;
  int loaded = 0;
  if (!ok(api()->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "snappy", env))) return 0;
  if (kept == NULL && ok(api()->RegisterExecutionProviderLibrary(*env, "snappy_webgpu", library)))
    ok(api()->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "snappy", &kept));
  if (kept != NULL && ok(api()->GetEpDevices(*env, &devices, &count))) chosen = card(devices, count);
  if (chosen != NULL)
    loaded = ok(api()->CreateSessionOptions(&options)) &&
             ok(api()->SessionOptionsAppendExecutionProvider_V2(options, *env, &chosen, 1, NULL, NULL, 0)) &&
             ok(api()->CreateSession(*env, path, options, session));
  api()->ReleaseSessionOptions(options);
  return loaded;
}

static float from_half(uint16_t half) {
  const uint32_t sign = (uint32_t)(half & 0x8000) << 16, exponent = (half >> 10) & 31, rest = half & 1023;
  union {
    uint32_t bits;
    float value;
  } out;
  if (exponent == 0) { /* zero, and what is too small for a whole first digit */
    out.value = (float)rest / 16777216.0f;
    out.bits |= sign;
  } else {
    out.bits = sign | (exponent == 31 ? 255u : exponent + 112) << 23 | rest << 13;
  }
  return out.value;
}

/* A tensor of half floats as one of floats, with memory of its own; NULL if it is none. */
OrtValue *snappy_onnx_as_floats(OrtValue *halves) {
  OrtTensorTypeAndShapeInfo *info = NULL;
  ONNXTensorElementDataType kind = ONNX_TENSOR_ELEMENT_DATA_TYPE_UNDEFINED;
  OrtAllocator *allocator = NULL;
  OrtValue *floats = NULL;
  int64_t shape[8];
  size_t dimensions = 0, count = 0;
  const uint16_t *from = NULL;
  float *to = NULL;
  int made = ok(api()->GetTensorTypeAndShape(halves, &info)) && ok(api()->GetTensorElementType(info, &kind)) &&
             kind == ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16 && ok(api()->GetDimensionsCount(info, &dimensions)) &&
             dimensions <= 8 && ok(api()->GetDimensions(info, shape, dimensions)) &&
             ok(api()->GetTensorShapeElementCount(info, &count)) &&
             ok(api()->GetAllocatorWithDefaultOptions(&allocator)) &&
             ok(api()->CreateTensorAsOrtValue(allocator, shape, dimensions, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,
                                              &floats)) &&
             ok(api()->GetTensorMutableData(halves, (void **)&from)) &&
             ok(api()->GetTensorMutableData(floats, (void **)&to));
  if (made)
    for (size_t i = 0; i < count; i++) to[i] = from_half(from[i]);
  api()->ReleaseTensorTypeAndShapeInfo(info);
  if (made) return floats;
  api()->ReleaseValue(floats);
  return NULL;
}

/* A tensor over memory that has to live as long as it does; NULL if that failed. */
OrtValue *snappy_onnx_tensor(void *data, size_t bytes, int type, const int64_t *shape, size_t dimensions) {
  OrtMemoryInfo *memory = NULL;
  OrtValue *value = NULL;
  if (ok(api()->CreateCpuMemoryInfo(OrtDeviceAllocator, OrtMemTypeDefault, &memory)))
    ok(api()->CreateTensorWithDataAsOrtValue(memory, data, bytes, shape, dimensions, (ONNXTensorElementDataType)type,
                                             &value));
  api()->ReleaseMemoryInfo(memory);
  return value;
}

void snappy_onnx_free_tensor(OrtValue *value) { api()->ReleaseValue(value); }

/* The outputs are NULL before, and the runtime's own after it. */
int snappy_onnx_run_all(OrtSession *session, OrtRunOptions *run, const char *const *input_names,
                        const OrtValue *const *inputs, size_t input_count, const char *const *output_names,
                        size_t output_count, OrtValue **outputs) {
  return ok(api()->Run(session, run, input_names, inputs, input_count, output_names, output_count, outputs));
}

/* What a tensor holds: its type, its shape (at most `most` dimensions) and where; the number of dimensions, or -1. */
int snappy_onnx_look(OrtValue *value, int *type, int64_t *shape, size_t most, void **data) {
  OrtTensorTypeAndShapeInfo *info = NULL;
  ONNXTensorElementDataType kind = ONNX_TENSOR_ELEMENT_DATA_TYPE_UNDEFINED;
  size_t dimensions = 0;
  int looked = ok(api()->GetTensorTypeAndShape(value, &info)) && ok(api()->GetTensorElementType(info, &kind)) &&
               ok(api()->GetDimensionsCount(info, &dimensions)) && dimensions <= most &&
               ok(api()->GetDimensions(info, shape, dimensions)) && ok(api()->GetTensorMutableData(value, data));
  api()->ReleaseTensorTypeAndShapeInfo(info);
  *type = (int)kind;
  return looked ? (int)dimensions : -1;
}

/* The type that the session's input has, by its place; -1 if there is none. */
int snappy_onnx_input_type(OrtSession *session, size_t place) {
  OrtTypeInfo *info = NULL;
  const OrtTensorTypeAndShapeInfo *tensor = NULL;
  ONNXTensorElementDataType kind = ONNX_TENSOR_ELEMENT_DATA_TYPE_UNDEFINED;
  size_t count = 0;
  int told = ok(api()->SessionGetInputCount(session, &count)) && place < count &&
             ok(api()->SessionGetInputTypeInfo(session, place, &info)) &&
             ok(api()->CastTypeInfoToTensorInfo(info, &tensor)) && tensor != NULL &&
             ok(api()->GetTensorElementType(tensor, &kind));
  api()->ReleaseTypeInfo(info);
  return told ? (int)kind : -1;
}
