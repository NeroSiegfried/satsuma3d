/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup pythonintern
 *
 * The interface lock experiment, see `BKE_lock_exp.hh`.
 */

#pragma once

namespace blender {

/** With `trace` on, give the log the running script's file and line. */
void BPY_lock_exp_init();
/** Keep the script location before an operator call releases the GIL. */
void BPY_lock_exp_save_location(bool save);

}  // namespace blender
