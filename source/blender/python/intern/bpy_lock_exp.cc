/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup pythonintern
 *
 * The interface lock experiment: the script location for the log of `BKE_lock_exp.hh`.
 */

#include <Python.h>
#include <frameobject.h>

#include <cstdio>

#include "BKE_lock_exp.hh"

#include "bpy_lock_exp.hh"

namespace blender {

/**
 * Saved before Blender releases the GIL (#BPY_thread_save, an operator call). Kept after the GIL
 * is taken back: with the GIL held the location is read live, and every release saves again.
 */
static thread_local char saved_location[512] = "";

static bool lock_exp_current_location(char *buf, const int buf_len)
{
  if (!Py_IsInitialized() || PyThreadState_GetUnchecked() == nullptr) {
    return false;
  }
  PyFrameObject *frame = PyEval_GetFrame();
  if (frame == nullptr) {
    return false;
  }
  PyCodeObject *code = PyFrame_GetCode(frame);
  if (code == nullptr) {
    return false;
  }
  const char *filename = PyUnicode_AsUTF8(code->co_filename);
  snprintf(buf, buf_len, "%s:%d", filename ? filename : "?", PyFrame_GetLineNumber(frame));
  Py_DECREF(code);
  return true;
}

static void lock_exp_python_location(char *buf, const int buf_len)
{
  buf[0] = '\0';
  if (lock_exp_current_location(buf, buf_len)) {
    return;
  }
  if (saved_location[0]) {
    snprintf(buf, buf_len, "%s (GIL released)", saved_location);
  }
}

void BPY_lock_exp_save_location(const bool save)
{
  if (save && bke::lock_exp::on(bke::lock_exp::TRACE)) {
    if (!lock_exp_current_location(saved_location, sizeof(saved_location))) {
      saved_location[0] = '\0';
    }
  }
}

void BPY_lock_exp_init()
{
  if (bke::lock_exp::on(bke::lock_exp::TRACE)) {
    bke::lock_exp::python_location_fn_set(lock_exp_python_location, BPY_lock_exp_save_location);
  }
}

}  // namespace blender
