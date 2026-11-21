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
 * - `skip`: reserved, the main thread's evaluation obeys the lock.
 * - `ops`: reserved, script operator calls are refused under the lock.
 * - `deps`: reserved, script depsgraph requests are refused under the lock.
 * - `nocheck9`: the update around a Python operator call ignores the lock again.
 * - `oldbake`: `DPAINT_OT_bake` starts its job and returns, as in Blender 5.3.0.
 *
 * The log goes to the file named by `BLENDER_LOCK_EXP_LOG` with `.<pid>` appended, or to
 * stderr when that variable is unset.
 */

#pragma once

#include <cstdint>

namespace blender::bke::lock_exp {

enum Switch : uint32_t {
  TRACE = (1u << 0),
  NOHOLDER = (1u << 1),
  SKIP = (1u << 2),
  OPS = (1u << 3),
  DEPS = (1u << 4),
  NOCHECK9 = (1u << 5),
  OLDBAKE = (1u << 6),
};

/** The switches, parsed once during static initialization. */
extern const uint32_t switches;

inline bool on(const Switch s)
{
  return (switches & s) != 0;
}

}  // namespace blender::bke::lock_exp
