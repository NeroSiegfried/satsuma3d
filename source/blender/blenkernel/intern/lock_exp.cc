/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup bke
 *
 * The interface lock experiment. See `BKE_lock_exp.hh`.
 */

#include <cstdarg>
#include <cstdio>
#include <ctime>
#include <cstdlib>
#include <cstring>
#include <cxxabi.h>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include <execinfo.h>
#include <pthread.h>
#include <unistd.h>

#include "DNA_windowmanager_types.h"

#include "BLI_compiler_attrs.hh"
#include "BLI_threads.hh"
#include "BLI_utildefines.hh"

#include "BKE_global.hh"
#include "BKE_lock_exp.hh"
#include "BKE_main.hh"
#include "BKE_report.hh"
#include "BKE_wm_runtime.hh"

namespace blender::bke::lock_exp {

/* -------------------------------------------------------------------- */
/** \name Switches
 * \{ */

static uint32_t switches_parse()
{
  const char *value = getenv("BLENDER_LOCK_EXP");
  if (value == nullptr || value[0] == '\0') {
    return 0;
  }
  static const struct {
    const char *name;
    Switch flag;
  } names[] = {
      {"trace", TRACE},
      {"noholder", NOHOLDER},
      {"skip", SKIP},
      {"ops", OPS},
      {"deps", DEPS},
      {"nocheck9", NOCHECK9},
      {"oldbake", OLDBAKE},
      {"loop", LOOP},
      {"skipall", SKIPALL},
      {"tags", TAGS},
      {"writes", WRITES},
      {"oldcmds", OLDCMDS},
      {"frees", FREES},
      {"lanote", LANOTE},
  };
  uint32_t result = 0;
  std::string list = value;
  size_t start = 0;
  while (start <= list.size()) {
    size_t end = list.find(',', start);
    if (end == std::string::npos) {
      end = list.size();
    }
    const std::string name = list.substr(start, end - start);
    bool known = name.empty();
    for (const auto &item : names) {
      if (name == item.name) {
        result |= item.flag;
        known = true;
      }
    }
    if (!known) {
      fprintf(stderr, "BLENDER_LOCK_EXP: unknown switch \"%s\"\n", name.c_str());
    }
    start = end + 1;
  }
  return result;
}

const uint32_t switches = switches_parse();

/** \} */

static void trace_note(const char *format, ...) ATTR_PRINTF_FORMAT(1, 2);
static const char *thread_kind();

/* -------------------------------------------------------------------- */
/** \name The lock's holder record
 * \{ */

static thread_local const void *worker_job = nullptr;
static thread_local int worker_job_type = 0;

void worker_set(const void *job, const int job_type)
{
  worker_job = job;
  worker_job_type = job_type;
}

const void *worker_get()
{
  return worker_job;
}

void holder_on_lock(wmWindowManager *wm, const bool lock)
{
  WindowManagerRuntime &runtime = *wm->runtime;
  if (on(TRACE)) {
    trace_note("LOCK\t%s\tthread=%s\tholder_before=%d\tjob_type_before=%d\tworker_job_type=%d",
               lock ? "on" : "off",
               thread_kind(),
               runtime.interface_lock_holder.load(),
               runtime.interface_lock_job_type.load(),
               worker_job ? worker_job_type : -1);
  }
  if (!lock) {
    runtime.interface_lock_holder.store(int(Holder::None), std::memory_order_release);
    runtime.interface_lock_job.store(nullptr, std::memory_order_release);
    runtime.interface_lock_job_type.store(0, std::memory_order_release);
    return;
  }
  const Holder holder = Holder(runtime.interface_lock_holder.load(std::memory_order_acquire));
  if (worker_job != nullptr) {
    /* Raised late, inside the job's own thread (Alembic, USD, the point cache's second raise).
     * A lock already held by another job keeps its holder. */
    if (holder != Holder::Job) {
      runtime.interface_lock_job.store(worker_job, std::memory_order_release);
      runtime.interface_lock_job_type.store(worker_job_type, std::memory_order_release);
      runtime.interface_lock_holder.store(int(Holder::Job), std::memory_order_release);
    }
    return;
  }
  /* Raised on a thread that runs no job. Usually the main thread right before #WM_jobs_start,
   * which then names the job. A lock that a job already holds keeps its holder (the pose
   * library restores the flag it found). */
  if (holder == Holder::None) {
    runtime.interface_lock_holder.store(int(Holder::MainThread), std::memory_order_release);
  }
}

void holder_on_job_start(wmWindowManager *wm, const void *job, const int job_type)
{
  WindowManagerRuntime &runtime = *wm->runtime;
  bool claimed = false;
  if (runtime.is_interface_locked) {
    const Holder holder = Holder(runtime.interface_lock_holder.load(std::memory_order_acquire));
    if (ELEM(holder, Holder::MainThread, Holder::JobDone) ||
        (holder == Holder::Job &&
         runtime.interface_lock_job.load(std::memory_order_acquire) == job))
    {
      runtime.interface_lock_job.store(job, std::memory_order_release);
      runtime.interface_lock_job_type.store(job_type, std::memory_order_release);
      runtime.interface_lock_holder.store(int(Holder::Job), std::memory_order_release);
      claimed = true;
    }
  }
  if (on(TRACE)) {
    trace_note("JOB\tstart\tjob_type=%d\tlocked=%d\tclaimed=%d",
               job_type,
               int(runtime.is_interface_locked),
               int(claimed));
  }
}

void holder_on_job_thread_end(wmWindowManager *wm, const void *job)
{
  WindowManagerRuntime &runtime = *wm->runtime;
  if (on(TRACE)) {
    trace_note("JOB\tthread_end\tjob_type=%d\tlocked=%d\tholder=%d",
               worker_job_type,
               int(runtime.is_interface_locked),
               runtime.interface_lock_holder.load());
  }
  if (Holder(runtime.interface_lock_holder.load(std::memory_order_acquire)) == Holder::Job &&
      runtime.interface_lock_job.load(std::memory_order_acquire) == job)
  {
    runtime.interface_lock_holder.store(int(Holder::JobDone), std::memory_order_release);
  }
}

bool held_by_job(const wmWindowManager *wm)
{
  if (on(NOHOLDER)) {
    return wm->runtime->is_interface_locked;
  }
  return Holder(wm->runtime->interface_lock_holder.load(std::memory_order_acquire)) ==
         Holder::Job;
}

bool is_worker_thread(const wmWindowManager *wm)
{
  if (on(NOHOLDER)) {
    return false;
  }
  return worker_job != nullptr &&
         Holder(wm->runtime->interface_lock_holder.load(std::memory_order_acquire)) ==
             Holder::Job &&
         wm->runtime->interface_lock_job.load(std::memory_order_acquire) == worker_job;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name The log
 * \{ */

static PythonLocationFn python_location_fn = nullptr;
static PythonSaveFn python_save_fn = nullptr;

void python_location_fn_set(PythonLocationFn fn, PythonSaveFn save_fn)
{
  python_location_fn = fn;
  python_save_fn = save_fn;
}

void python_location_save()
{
  if (python_save_fn) {
    python_save_fn(true);
  }
}

static const wmWindowManager *trace_wm()
{
  const Main *bmain = G_MAIN;
  if (bmain == nullptr) {
    return nullptr;
  }
  const wmWindowManager *wm = bmain->wm.first();
  if (wm == nullptr || wm->runtime == nullptr) {
    return nullptr;
  }
  return wm;
}

bool main_thread_job_holds_lock()
{
  if (!BLI_thread_is_main()) {
    return false;
  }
  const wmWindowManager *wm = trace_wm();
  return wm != nullptr && held_by_job(wm);
}

const char *refusal_text()
{
  return "a job holds the interface lock (WindowManager.is_interface_locked is True), "
         "call again after the job ends";
}

void note(const char *text)
{
  if (on(TRACE)) {
    trace_note("%s", text);
  }
}

void note_refusal(const char *what)
{
  if (on(TRACE)) {
    trace_note("REFUSE\t%s", what);
  }
}

bool deps_refused(ReportList *reports, const char *what)
{
  if (!on(DEPS) || !main_thread_job_holds_lock()) {
    return false;
  }
  BKE_reportf(reports, RPT_ERROR, "%s refused: %s", what, refusal_text());
  note_refusal(what);
  return true;
}

bool frees_refused(ReportList *reports, const char *what)
{
  if (!on(FREES) || !main_thread_job_holds_lock()) {
    return false;
  }
  BKE_reportf(reports, RPT_ERROR, "%s refused: %s", what, refusal_text());
  note_refusal(what);
  return true;
}

EventClass trace_classify()
{
  const wmWindowManager *wm = trace_wm();
  if (wm == nullptr || !held_by_job(wm)) {
    return EventClass::None;
  }
  if (BLI_thread_is_main()) {
    return EventClass::Door;
  }
  if (is_worker_thread(wm)) {
    return EventClass::None;
  }
  return EventClass::OtherThread;
}

namespace {

struct TracePath {
  int id = 0;
  int count = 0;
  std::string key;
  std::string event_class;
};

struct TraceState {
  std::mutex mutex;
  FILE *file = nullptr;
  bool opened = false;
  int events = 0;
  std::map<std::string, TracePath> paths;
};

}  // namespace

/* Never freed: the exit handler reads it after static destructors may have run. */
static TraceState *trace_state = new TraceState();

static std::string frame_name(const char *symbol)
{
  /* macOS: "12  Blender  0x0000000100abc123 _ZN7blender3fooEv + 123". */
  std::string text = symbol;
  const size_t address = text.find(" 0x");
  if (address == std::string::npos) {
    return text;
  }
  size_t name_start = text.find(' ', address + 1);
  if (name_start == std::string::npos) {
    return text;
  }
  name_start += 1;
  size_t name_end = text.find(" + ", name_start);
  if (name_end == std::string::npos) {
    name_end = text.size();
  }
  std::string mangled = text.substr(name_start, name_end - name_start);
  int status = 0;
  char *demangled = abi::__cxa_demangle(mangled.c_str(), nullptr, nullptr, &status);
  std::string name = (status == 0 && demangled) ? demangled : mangled;
  free(demangled);
  /* Keep the function, drop the argument list. */
  const size_t paren = name.find('(');
  if (paren != std::string::npos && paren > 0) {
    name = name.substr(0, paren);
  }
  const char *prefix = "blender::";
  if (name.compare(0, strlen(prefix), prefix) == 0) {
    name = name.substr(strlen(prefix));
  }
  return name;
}

/** Frames of the log itself, the depsgraph and the scene kernel, left out of the key. */
static bool frame_is_inside(const std::string &name)
{
  static const char *inside[] = {
      "bke::lock_exp::",
      "deg_lock_exp_trace",
      "DEG_lock_exp_skip",
      "DEG_evaluate_on_refresh",
      "DEG_evaluate_on_framechange",
      "deg::",
      "deg_flush_updates_and_refresh",
      "BKE_scene_graph_update_tagged",
      "BKE_scene_graph_evaluated_ensure",
      "BKE_scene_graph_update_for_newframe",
      "BKE_scene_graph_update_for_newframe_ex",
      "scene_graph_update_tagged",
  };
  for (const char *prefix : inside) {
    if (name.compare(0, strlen(prefix), prefix) == 0) {
      return true;
    }
  }
  return false;
}

static void trace_open(TraceState &state)
{
  if (state.opened) {
    return;
  }
  state.opened = true;
  const char *base = getenv("BLENDER_LOCK_EXP_LOG");
  if (base && base[0]) {
    char path[1024];
    snprintf(path, sizeof(path), "%s.%d", base, int(getpid()));
    state.file = fopen(path, "a");
  }
  if (state.file == nullptr) {
    state.file = stderr;
  }
  fprintf(state.file, "LOCK_EXP\tstart\tpid=%d\tswitches=0x%x\n", int(getpid()), switches);
  fflush(state.file);
}

static void trace_at_exit()
{
  TraceState &state = *trace_state;
  std::lock_guard lock(state.mutex);
  if (!state.opened) {
    return;
  }
  fprintf(state.file, "LOCK_EXP\texit\tevents=%d\tpaths=%d\n", state.events, int(state.paths.size()));
  for (const auto &item : state.paths) {
    const TracePath &path = item.second;
    fprintf(state.file,
            "SUMMARY\tpath=%d\tcount=%d\tclass=%s\tkey=%s\n",
            path.id,
            path.count,
            path.event_class.c_str(),
            path.key.c_str());
  }
  fflush(state.file);
}

static const char *thread_kind()
{
  if (BLI_thread_is_main()) {
    return "main";
  }
  return worker_job ? "worker" : "other";
}

static void trace_note(const char *format, ...)
{
  TraceState &state = *trace_state;
  std::lock_guard lock(state.mutex);
  if (!state.opened) {
    trace_open(state);
    atexit(trace_at_exit);
  }
  timespec now;
  clock_gettime(CLOCK_MONOTONIC, &now);
  fprintf(state.file, "%s\t%.4f\t", "NOTE", double(now.tv_sec) + double(now.tv_nsec) * 1e-9);
  va_list args;
  va_start(args, format);
  vfprintf(state.file, format, args);
  va_end(args);
  fputc('\n', state.file);
  fflush(state.file);
}

static uint64_t thread_number()
{
#ifdef __APPLE__
  uint64_t id = 0;
  pthread_threadid_np(nullptr, &id);
  return id;
#else
  return uint64_t(pthread_self());
#endif
}

void trace_log(const EventClass event_class,
               const char *function,
               const bool own_depsgraph,
               const bool tagged)
{
  constexpr int max_frames = 96;
  constexpr int key_frames = 5;
  void *frames[max_frames];
  const int frames_len = backtrace(frames, max_frames);
  char **symbols = backtrace_symbols(frames, frames_len);

  std::vector<std::string> names;
  for (int i = 0; i < frames_len; i++) {
    names.push_back(symbols ? frame_name(symbols[i]) : std::string("?"));
  }

  /* The caller key: the first frames outside the log, the depsgraph and the scene kernel. */
  int first_outside = 0;
  for (int i = 1; i < frames_len; i++) {
    if (!frame_is_inside(names[i])) {
      first_outside = i;
      break;
    }
  }
  std::string key;
  for (int i = first_outside; i < frames_len && i < first_outside + key_frames; i++) {
    if (!key.empty()) {
      key += " < ";
    }
    key += names[i];
  }

  char python[512] = "";
  if (python_location_fn) {
    python_location_fn(python, sizeof(python));
  }
  if (python[0]) {
    key += " py=";
    key += python;
  }

  const char *class_name = event_class == EventClass::Door        ? "door" :
                           event_class == EventClass::OtherThread ? "other_thread" :
                           event_class == EventClass::Skip        ? "skip" :
                                                                    "kept_tag";
  const wmWindowManager *wm = trace_wm();
  const Holder holder = wm ? Holder(wm->runtime->interface_lock_holder.load()) : Holder::None;
  const int job_type = wm ? wm->runtime->interface_lock_job_type.load() : 0;
  const bool locked = wm ? wm->runtime->is_interface_locked : false;

  TraceState &state = *trace_state;
  {
    std::lock_guard lock(state.mutex);
    if (!state.opened) {
      trace_open(state);
      atexit(trace_at_exit);
    }
    const std::string map_key = std::string(class_name) + "\t" + key;
    TracePath &path = state.paths[map_key];
    const bool first = (path.count == 0);
    if (first) {
      path.id = int(state.paths.size());
      path.key = key;
      path.event_class = class_name;
    }
    path.count++;
    state.events++;
    fprintf(state.file,
            "EVENT\t%d\tclass=%s\tfn=%s\tgraph=%s\ttagged=%d\tthread=%s:%llu\tlocked=%d\t"
            "holder=%d\tjob_type=%d\tnoholder=%d\tpath=%d\tkey=%s\n",
            state.events,
            class_name,
            function,
            own_depsgraph ? "own" : "private",
            int(tagged),
            BLI_thread_is_main() ? "main" : "other",
            (unsigned long long)thread_number(),
            int(locked),
            int(holder),
            job_type,
            int(on(NOHOLDER)),
            path.id,
            key.c_str());
    if (first) {
      fprintf(state.file, "STACK\tpath=%d\tclass=%s\n", path.id, class_name);
      for (int i = 0; i < frames_len; i++) {
        fprintf(state.file, "  %2d %s\n", i, names[i].c_str());
      }
      fprintf(state.file, "END\tpath=%d\n", path.id);
    }
    fflush(state.file);
  }
  free(symbols);
}

/** \} */

}  // namespace blender::bke::lock_exp
