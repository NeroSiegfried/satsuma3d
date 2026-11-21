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

#include "BKE_lock_exp.hh"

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

}  // namespace blender::bke::lock_exp
