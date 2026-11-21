/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup bke
 *
 * The interface lock experiment (branch `exp/5.3-lock`, not for Blender).
 *
 * Switches are read once at startup from the environment variable `BLENDER_LOCK_EXP`, a comma
 * list such as `trace,noholder`. With the variable unset every switch is off and nothing here
 * changes what Blender does.
 *
 * - `trace`: log each evaluation the main thread starts while a job holds the lock.
 * - `noholder`: the checks read the plain lock flag instead of the holder record.
 * - `loop`: the main loop's frame change waits while a job holds the lock, and runs once after.
 * - `skip`: the main thread does not evaluate the view layer's own depsgraph while a job holds
 *   the lock. The depsgraph keeps its tags and is evaluated after the job.
 * - `skipall`: as `skip`, for private depsgraphs too.
 * - `ops`: a script's operator call on the main thread is refused while a job holds the lock,
 *   unless the operator has `OPTYPE_LOCK_BYPASS`, and its `poll()` answers false.
 * - `deps`: `Context.evaluated_depsgraph_get()`, `Scene.frame_set()`, `ViewLayer.update()` and
 *   `Depsgraph.update()` raise an error on the main thread while a job holds the lock.
 * - `tags`: a depsgraph tag made on the main thread while a job holds the lock is kept aside
 *   and applied on the main thread once the job no longer holds it.
 * - `writes`: a script's write to ID data on the main thread is refused while a job
 *   holds the lock, by the check Blender uses for drawing code (`rna_id_write_error`).
 * - `oldcmds`: the commands fixed in UP-6 behave as in Blender 5.3.0 (the sound mixdown
 *   returns while its job runs, five jobs raise the lock late in their own thread).
 * - `frees`: `bpy.data.<kind>.remove()`, `bpy.data.batch_remove()` and
 *   `bpy.data.orphans_purge()` are refused on the main thread while a job holds the lock.
 * - `lanote`: the Line Art bake's worker does not call #WM_event_add_notifier, which reads the
 *   main thread's context. The job's timer and its end callback notify on the main thread.
 * - `nocheck9`: the update around a Python operator call ignores the lock again.
 * - `oldbake`: `DPAINT_OT_bake` starts its job and returns, as in Blender 5.3.0.
 *
 * The log goes to the file named by `BLENDER_LOCK_EXP_LOG` with `.<pid>` appended, or to
 * stderr when that variable is unset.
 */

#pragma once

#include <cstdint>

namespace blender {
struct ReportList;
struct wmWindowManager;
}

namespace blender::bke::lock_exp {

enum Switch : uint32_t {
  TRACE = (1u << 0),
  NOHOLDER = (1u << 1),
  SKIP = (1u << 2),
  OPS = (1u << 3),
  DEPS = (1u << 4),
  NOCHECK9 = (1u << 5),
  OLDBAKE = (1u << 6),
  LOOP = (1u << 7),
  SKIPALL = (1u << 8),
  TAGS = (1u << 9),
  WRITES = (1u << 10),
  OLDCMDS = (1u << 11),
  FREES = (1u << 12),
  LANOTE = (1u << 13),
};

/** The switches, parsed once during static initialization. */
extern const uint32_t switches;

inline bool on(const Switch s)
{
  return (switches & s) != 0;
}

/* -------------------------------------------------------------------- */
/** \name The lock's holder record (piece 2)
 *
 * Kept in #WindowManagerRuntime by #WM_locked_interface_set_with_flags and by the jobs system.
 * \{ */

enum class Holder : int {
  /** The interface is not locked. */
  None = 0,
  /** Locked by the main thread for its own work, with no job (pose library, a bake run in
   * place). */
  MainThread = 1,
  /** Locked for a job's worker thread, running or about to start. */
  Job = 2,
  /** The job's worker thread has returned, its end callback has not unlocked yet. */
  JobDone = 3,
};

/** Called by the jobs system in the worker thread: the job it runs, nullptr when it returns. */
void worker_set(const void *job, int job_type);
/** The job the calling thread runs as its worker, or nullptr. */
const void *worker_get();

/** Called by #WM_locked_interface_set_with_flags after it set the flag. */
void holder_on_lock(wmWindowManager *wm, bool lock);
/** Called by #WM_jobs_start before the worker thread starts, and when a job is suspended. */
void holder_on_job_start(wmWindowManager *wm, const void *job, int job_type);
/** Called in the worker thread when the job's start callback returns. */
void holder_on_job_thread_end(wmWindowManager *wm, const void *job);

/**
 * Is the interface lock held for a job's worker thread, running or about to start?
 * With `noholder`: is the interface locked at all.
 */
bool held_by_job(const wmWindowManager *wm);
/**
 * Is the calling thread the main thread while a job holds the lock (#held_by_job)?
 * The question of the enforcing switches.
 */
bool main_thread_job_holds_lock();

/** The reason given when a call is refused under the lock. */
const char *refusal_text();

/** With `trace` on, note in the log that a call or step was refused or deferred. */
void note_refusal(const char *what);

/** With `trace` on, write one NOTE line to the log. */
void note(const char *text);

/**
 * `deps`: refuse a script's request for an evaluation on the main thread while a job holds the
 * lock. Adds an error to `reports`, which Python raises as RuntimeError, and returns true.
 */
bool deps_refused(ReportList *reports, const char *what);

/** `frees`: as #deps_refused, for a script freeing data-blocks. */
bool frees_refused(ReportList *reports, const char *what);

/**
 * Is the calling thread the worker of the job that holds the lock?
 * With `noholder`: always false, the plain flag cannot tell.
 */
bool is_worker_thread(const wmWindowManager *wm);

/** \} */

/* -------------------------------------------------------------------- */
/** \name The log (piece 1)
 * \{ */

enum class EventClass {
  None = 0,
  /** The main thread evaluates while a job holds the lock. */
  Door,
  /** Information only: a thread that is neither the main thread nor the lock's worker. */
  OtherThread,
  /** `skip`, `skipall`: an evaluation the main thread did not run. */
  Skip,
  /** `tags`: a depsgraph tag kept aside until the job no longer holds the lock. */
  KeptTag,
};

/** Classify an evaluation about to start on the calling thread. Only call with `trace` on. */
EventClass trace_classify();

/**
 * Write one event, with a caller key from the stack, and the full stack once per distinct key.
 * \param function: the depsgraph function, e.g. `DEG_evaluate_on_refresh`.
 * \param own_depsgraph: the view layer's own depsgraph, or a private one.
 * \param tagged: the depsgraph had updates pending when the call started.
 */
void trace_log(EventClass event_class, const char *function, bool own_depsgraph, bool tagged);

/**
 * The Python module sets these. The first writes `file:line` of the running script, or nothing.
 * The second keeps the location before Blender releases the GIL.
 */
using PythonLocationFn = void (*)(char *buf, int buf_len);
using PythonSaveFn = void (*)(bool save);
void python_location_fn_set(PythonLocationFn fn, PythonSaveFn save_fn);
/** Called by #BPY_thread_save with `trace` on. */
void python_location_save();

/** \} */

}  // namespace blender::bke::lock_exp
