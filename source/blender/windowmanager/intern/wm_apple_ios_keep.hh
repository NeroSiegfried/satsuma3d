/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup wm
 *
 * Kept copies (ROUND7 R7-22): a document last written by an older Blender release is never
 * rewritten by this app unless a copy of it as it was is kept first. On the iPad a document is
 * written without the person pressing Save (along the way, on leaving, before another opens), so
 * opening a 5.1 document in a 5.3 app would otherwise turn it into a 5.3 file, which 5.1 reads as
 * "written by a newer Blender", with no copy left.
 *
 * The decision, kept free of Blender's headers so the Mac's `script_native_kept_copies` test builds
 * it alone. The one gate that acts on it is #wm_apple_ios_keep_before_replacing.
 */

#pragma once

#include <string>

namespace blender::wm::apple_ios {

/**
 * Whether a file whose header says `file_version` (three digits: 501 for Blender 5.1) is from an
 * older Blender release than the app's `app_version` (#BLENDER_VERSION, 503 for 5.3). The one place
 * "older" is decided. A release is its major and minor number only: a later patch of the same
 * release writes the same digits, so it is never older. 0 (no header could be read) is never older.
 */
inline bool keep_release_older(const int file_version, const int app_version)
{
  return file_version > 0 && file_version < app_version;
}

/** "5.1" for 501. */
inline std::string keep_release_name(const int version)
{
  return std::to_string(version / 100) + "." + std::to_string(version % 100);
}

/**
 * The kept copy's file name: `Scene (Blender 5.1).blend`; the `number`th name for when that one
 * is taken by another document of the same name (from another folder): `Scene (Blender 5.1)
 * 2.blend`. `stem` is the document's name without `.blend`.
 */
inline std::string keep_copy_name(const std::string &stem, const int file_version, const int number)
{
  std::string name = stem + " (Blender " + keep_release_name(file_version) + ")";
  if (number > 1) {
    name += " " + std::to_string(number);
  }
  return name + ".blend";
}

/** What is known about the file about to be replaced. */
struct KeepFacts {
  /** The release that last wrote it, from its header; 0 when unknown. */
  int file_version = 0;
  /** #BLENDER_VERSION. */
  int app_version = 0;
  /** Byte for byte a template the app ships: a copy of it as it was is in the app. */
  bool shipped_template = false;
  /** A copy this document already has for this release holds the same bytes. */
  bool kept_same = false;
};

enum class KeepAction {
  /** Not from an older release: written as any file is. */
  Write,
  /** A template the app ships, never written since: no copy is needed. */
  Shipped,
  /** Its copy from before is kept already: written, no new copy. */
  Kept,
  /** A copy is made and checked first; written only if that succeeds. */
  Copy,
};

inline KeepAction keep_decide(const KeepFacts &facts)
{
  if (!keep_release_older(facts.file_version, facts.app_version)) {
    return KeepAction::Write;
  }
  if (facts.shipped_template) {
    return KeepAction::Shipped;
  }
  /* The first copy wins and is never overwritten. A file that differs from every copy this
   * document has (Blender 5.1 saved it again since) gets a copy of its own, under the next free
   * name: a copy of it as it was is what the rule asks for. */
  return facts.kept_same ? KeepAction::Kept : KeepAction::Copy;
}

/**
 * Where two documents are told apart: a hash of the document's path inside the app's folder (the
 * folder's own name changes with each install), as auto-saves and versions from opening are keyed.
 */
inline unsigned int keep_document_key(const std::string &path, const std::string &container)
{
  std::string inside = path;
  if (!container.empty()) {
    const size_t at = path.find(container);
    if (at != std::string::npos) {
      inside = path.substr(at + container.size());
    }
  }
  unsigned int hash = 2166136261u; /* FNV-1a, stable across launches and app versions. */
  for (const char c : inside) {
    hash = (hash ^ (unsigned char)c) * 16777619u;
  }
  return hash;
}

}  // namespace blender::wm::apple_ios
