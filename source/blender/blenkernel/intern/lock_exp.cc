/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup bke
 *
 * The interface lock experiment. See `BKE_lock_exp.hh`.
 */

#include <cstdio>
#include <cstdlib>
#include <string>

#include "DNA_windowmanager_types.h"

#include "BLI_utildefines.hh"

#include "BKE_lock_exp.hh"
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
  if (runtime.is_interface_locked) {
    const Holder holder = Holder(runtime.interface_lock_holder.load(std::memory_order_acquire));
    if (ELEM(holder, Holder::MainThread, Holder::JobDone) ||
        (holder == Holder::Job &&
         runtime.interface_lock_job.load(std::memory_order_acquire) == job))
    {
      runtime.interface_lock_job.store(job, std::memory_order_release);
      runtime.interface_lock_job_type.store(job_type, std::memory_order_release);
      runtime.interface_lock_holder.store(int(Holder::Job), std::memory_order_release);
    }
  }
}

void holder_on_job_thread_end(wmWindowManager *wm, const void *job)
{
  WindowManagerRuntime &runtime = *wm->runtime;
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

}  // namespace blender::bke::lock_exp
