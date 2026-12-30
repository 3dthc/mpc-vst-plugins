/* A tiny VST2 host for the MPC desktop builds (tools/build_mpc_desktop.sh): load the plugin the way MPC 3 does (VSTPluginMain),
 * open it, play a tone through it, move a parameter, read parameters back, save its state, close it. Exit 0 when everything
 * answered sensibly. Windows: x86_64-w64-mingw32-gcc -static -o host.exe vst2_desktop_host.c (runs under Wine too), with the
 * .dll as the argument. macOS: clang -o host vst2_desktop_host.c, with the .vst bundle as the argument.
 *   host <plugin> [parameter index to move] */
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#include <unistd.h>
#define Sleep(ms) usleep((ms) * 1000)
#endif
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <math.h>
#include <string.h>
typedef struct AEffect AEffect;
typedef intptr_t (*dispatcherF)(AEffect*, int32_t, int32_t, intptr_t, void*, float);
typedef void (*processF)(AEffect*, float**, float**, int32_t);
typedef void (*setParamF)(AEffect*, int32_t, float);
typedef float (*getParamF)(AEffect*, int32_t);
struct AEffect { int32_t magic; dispatcherF dispatcher; processF process; setParamF setParameter; getParamF getParameter;
  int32_t numPrograms, numParams, numInputs, numOutputs, flags; intptr_t r1, r2; int32_t initialDelay, ro1, ro2; float ior;
  void *object, *user; int32_t uniqueID, version; processF processReplacing; void *pd; char future[56]; };
static long automates;
static intptr_t host(AEffect *e, int32_t op, int32_t i, intptr_t v, void *p, float o) {
  (void)e; (void)i; (void)v; (void)p; (void)o;
  if (op == 0) { automates++; return 0; }      /* audioMasterAutomate */
  if (op == 1) return 2400;                     /* audioMasterVersion */
  return 0; }
int main(int argc, char **argv) {
  if (argc < 2) { printf("usage: host <plugin .dll or .vst> [parameter]\n"); return 2; }
#ifdef _WIN32
  HMODULE m = LoadLibraryA(argv[1]);
  if (!m) { printf("FAIL: LoadLibrary %lu\n", GetLastError()); return 1; }
  AEffect *(*entry)(void*) = (AEffect *(*)(void*))GetProcAddress(m, "VSTPluginMain");
#else
  char exe[2048] = "";
  const char *base = strrchr(argv[1], '/'); base = base ? base + 1 : argv[1];
  int bl = (int)strlen(base); if (bl > 4 && !strcmp(base + bl - 4, ".vst")) bl -= 4;
  snprintf(exe, sizeof exe, "%s/Contents/MacOS/%.*s", argv[1], bl, base);
  void *m = dlopen(exe, RTLD_NOW | RTLD_LOCAL);
  if (!m) { printf("FAIL: dlopen %s\n", dlerror()); return 1; }
  AEffect *(*entry)(void*) = (AEffect *(*)(void*))dlsym(m, "VSTPluginMain");
#endif
  if (!entry) { printf("FAIL: no VSTPluginMain\n"); return 1; }
  AEffect *e = entry((void*)host);
  if (!e || e->magic != 0x56737450) { printf("FAIL: bad AEffect\n"); return 1; }
  char name[256] = "", vendor[256] = "";
  e->dispatcher(e, 45, 0, 0, name, 0);   /* effGetEffectName */
  e->dispatcher(e, 47, 0, 0, vendor, 0); /* effGetVendorString */
  printf("plugin: %s / %s, uid %c%c%c%c, %d params, %d in, %d out\n", name, vendor, (e->uniqueID >> 24) & 255,
         (e->uniqueID >> 16) & 255, (e->uniqueID >> 8) & 255, e->uniqueID & 255, e->numParams, e->numInputs, e->numOutputs);
  e->dispatcher(e, 0, 0, 0, NULL, 0);          /* effOpen */
  e->dispatcher(e, 10, 0, 0, NULL, 44100.f);   /* effSetSampleRate */
  e->dispatcher(e, 11, 0, 128, NULL, 0);       /* effSetBlockSize */
  e->dispatcher(e, 12, 0, 1, NULL, 0);         /* effMainsChanged on */
  if (getenv("HOST_WAIT_MS")) Sleep(atoi(getenv("HOST_WAIT_MS")));   /* time for a plugin that loads its samples in the background */
  static float a[2][128], b[2][128]; float *in[2] = {a[0], a[1]}, *out[2] = {b[0], b[1]};
  double peak = 0; int bad = 0;
  int key = argc > 2 ? atoi(argv[2]) : -1;
  int synth = e->numInputs == 0;   /* an instrument: play it notes (effProcessEvents) instead of feeding it audio */
  struct { int32_t type, byteSize, deltaFrames, flags, noteLength, noteOffset; char midiData[4]; char detune, noteOffVelocity, r1, r2; } ev;
  struct { int32_t numEvents; intptr_t reserved; void *events[2]; } evs;
  for (int blk = 0; blk < 3000; blk++) {      /* ~8.7 s of audio */
    for (int c = 0; c < 2; c++) for (int i = 0; i < 128; i++) a[c][i] = 0.25f * sinf((blk * 128 + i) * 0.01f) + 0.05f * ((rand() / (float)RAND_MAX) - 0.5f);
    if (key >= 0 && blk % 50 == 0) e->setParameter(e, key, (blk / 50 % 2) ? 0.8f : 0.2f);
    if (synth && blk % 100 == 10) {   /* a note every ~0.3 s, held ~0.2 s */
      memset(&ev, 0, sizeof ev); ev.type = 1; ev.byteSize = sizeof ev;
      ev.midiData[0] = (char)0x90; ev.midiData[1] = (char)(48 + blk / 100 % 24); ev.midiData[2] = 100;
      evs.numEvents = 1; evs.reserved = 0; evs.events[0] = &ev; e->dispatcher(e, 25, 0, 0, &evs, 0);
    }
    if (synth && blk % 100 == 80) {
      ev.midiData[0] = (char)0x80; ev.midiData[2] = 0; evs.numEvents = 1; evs.events[0] = &ev; e->dispatcher(e, 25, 0, 0, &evs, 0);
    }
    e->processReplacing(e, in, out, 128);
    for (int c = 0; c < 2; c++) for (int i = 0; i < 128; i++) { float x = b[c][i]; if (!isfinite(x)) bad++; if (fabs(x) > peak) peak = fabs(x); }
    if (blk % 30 == 0) Sleep(1);
  }
  char label[64] = "", disp[64] = "";
  int shown = 0;
  for (int p = 0; p < e->numParams && shown < 4; p++) {
    e->dispatcher(e, 8, p, 0, label, 0); e->dispatcher(e, 7, p, 0, disp, 0);  /* effGetParamName, effGetParamDisplay */
    if (p == key || p < 3) { printf("param %d %s = %s (%.3f)\n", p, label, disp, e->getParameter(e, p)); shown++; }
  }
  void *chunk = NULL; intptr_t n = e->dispatcher(e, 23, 0, 0, &chunk, 0);   /* effGetChunk */
  printf("state: %ld bytes; output peak %.3f, non-finite %d; host reports %ld\n", (long)n, peak, bad, automates);
  e->dispatcher(e, 12, 0, 0, NULL, 0);
  e->dispatcher(e, 1, 0, 0, NULL, 0);          /* effClose */
#ifdef _WIN32
  FreeLibrary(m);
#else
  dlclose(m);
#endif
  int quiet = getenv("HOST_SILENT") != NULL;   /* vst.json "silent": a tool, which must add no sound at all */
  int ok = bad == 0 && (quiet ? peak == 0 : peak > 0.01 && peak < 4) && n > 0;
  printf(ok ? "all passed\n" : "FAIL\n");
  return ok ? 0 : 1;
}
