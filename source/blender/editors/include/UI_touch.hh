/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup editorui
 *
 * Names of the button types a finger meets (ROUND7 U1 A1), for the window manager's map of them.
 */

#pragma once

namespace blender::ui {

/**
 * The name of a #TouchButton::type as written in `UI_interface_c.hh` (`Num`, `Tab`), or
 * `PanelHeader` (#TOUCH_PANEL_HEADER); nullptr for no type. Check scripts and the Mac harness name
 * a button type this way, never by its number, which moves when upstream adds a type (5.2's
 * `TextBox` moved every type after `Text` by one). A closed list (`interface_touch.cc`).
 */
const char *touch_button_type_name(int type);

}  // namespace blender::ui
