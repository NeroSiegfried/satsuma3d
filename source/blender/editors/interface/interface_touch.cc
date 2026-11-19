/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * What a finger meets in Blender's own interface (ROUND5 13A, decision 84): which directions each
 * kind of button takes a drag for itself, the buttons of a region with those directions, and
 * whether a popup scrolls. The iPad's window asks this through a map the window manager keeps
 * after each draw (`wm_native_ui.cc`), so a touch is told apart before it acts (13B): a drag along
 * a direction that scrolls and that the control does not take scrolls; any other drag is the
 * control's.
 */

#include "BLI_listbase.hh"
#include "BLI_rect.hh"

#include "DNA_screen_types.h"

#include "BKE_screen.hh"

#include "UI_touch.hh"

#include "interface_intern.hh"

namespace blender::ui {

/* A button type missing from the list below is an error, not a warning (ROUND5 13A.3). */
#if defined(__clang__)
#  pragma clang diagnostic push
#  pragma clang diagnostic error "-Wswitch"
#elif defined(__GNUC__)
#  pragma GCC diagnostic push
#  pragma GCC diagnostic error "-Wswitch"
#endif

TouchTakes button_type_touch_takes(const ButtonType type, const bool draggable)
{
  /* The list is closed: no `default`, so a new button type fails the build until it is placed
   * (ROUND5 13A.3). */
  switch (type) {
    /* A drag along x changes the value, or selects text. */
    case ButtonType::Num:
    case ButtonType::NumSlider:
    case ButtonType::Text:
    /* A multi-line text field (5.2): like a one-line field, a sideways drag selects. */
    case ButtonType::TextBox:
    case ButtonType::SearchMenu:
      return TouchTakes::X;
    /* Controls that take a drag in both directions: a scrollbar, the colour pickers, curves and
     * colour bands, the normal's sphere, a list's grip, scopes, a tracking preview, a socket. */
    case ButtonType::Scroll:
    case ButtonType::HsvCube:
    case ButtonType::HsvCircle:
    case ButtonType::ColorBand:
    case ButtonType::Unitvec:
    case ButtonType::Curve:
    case ButtonType::CurveProfile:
    case ButtonType::TrackPreview:
    case ButtonType::Histogram:
    case ButtonType::Waveform:
    case ButtonType::Vectorscope:
    case ButtonType::Grip:
    case ButtonType::NodeSocket:
      return TouchTakes::Both;
    /* A row of a list or a tree, or a preview, takes a drag only when it can be dragged away. */
    case ButtonType::ListRow:
    case ButtonType::ViewItem:
    case ButtonType::PreviewTile:
      return draggable ? TouchTakes::Both : TouchTakes::None;
    /* Pressed, not dragged: a drag on them scrolls where the region scrolls. A colour swatch is
     * pressed to open its picker (dragging it away as on the desktop needs the hold). */
    case ButtonType::But:
    case ButtonType::Row:
    case ButtonType::Menu:
    case ButtonType::ButMenu:
    case ButtonType::Toggle:
    case ButtonType::ToggleN:
    case ButtonType::IconToggle:
    case ButtonType::IconToggleN:
    case ButtonType::ButToggle:
    case ButtonType::Checkbox:
    case ButtonType::CheckboxN:
    case ButtonType::Color:
    case ButtonType::Tab:
    case ButtonType::Popover:
    case ButtonType::Block:
    case ButtonType::Label:
    case ButtonType::KeyEvent:
    case ButtonType::Pulldown:
    case ButtonType::Roundbox:
    case ButtonType::ListBox:
    case ButtonType::Extra:
    case ButtonType::HotkeyEvent:
    case ButtonType::Image:
    case ButtonType::Progress:
    case ButtonType::Sepr:
    case ButtonType::SeprLine:
    case ButtonType::SeprSpacer:
    case ButtonType::Decorator:
      return TouchTakes::None;
  }
  BLI_assert_unreachable();
  return TouchTakes::None;
}

const char *touch_button_type_name(const int type)
{
  if (type == TOUCH_PANEL_HEADER) {
    return "PanelHeader";
  }
  if (type < int(ButtonType::But) || type > int(ButtonType::ViewItem)) {
    return nullptr;
  }
  /* Closed, as above: a new button type fails the build until it has its name. */
  switch (ButtonType(type)) {
    case ButtonType::But:
      return "But";
    case ButtonType::Row:
      return "Row";
    case ButtonType::Text:
      return "Text";
    case ButtonType::TextBox:
      return "TextBox";
    case ButtonType::Menu:
      return "Menu";
    case ButtonType::ButMenu:
      return "ButMenu";
    case ButtonType::Num:
      return "Num";
    case ButtonType::NumSlider:
      return "NumSlider";
    case ButtonType::Toggle:
      return "Toggle";
    case ButtonType::ToggleN:
      return "ToggleN";
    case ButtonType::IconToggle:
      return "IconToggle";
    case ButtonType::IconToggleN:
      return "IconToggleN";
    case ButtonType::ButToggle:
      return "ButToggle";
    case ButtonType::Checkbox:
      return "Checkbox";
    case ButtonType::CheckboxN:
      return "CheckboxN";
    case ButtonType::Color:
      return "Color";
    case ButtonType::Tab:
      return "Tab";
    case ButtonType::Popover:
      return "Popover";
    case ButtonType::Scroll:
      return "Scroll";
    case ButtonType::Block:
      return "Block";
    case ButtonType::Label:
      return "Label";
    case ButtonType::KeyEvent:
      return "KeyEvent";
    case ButtonType::HsvCube:
      return "HsvCube";
    case ButtonType::Pulldown:
      return "Pulldown";
    case ButtonType::Roundbox:
      return "Roundbox";
    case ButtonType::ColorBand:
      return "ColorBand";
    case ButtonType::Unitvec:
      return "Unitvec";
    case ButtonType::Curve:
      return "Curve";
    case ButtonType::CurveProfile:
      return "CurveProfile";
    case ButtonType::ListBox:
      return "ListBox";
    case ButtonType::ListRow:
      return "ListRow";
    case ButtonType::HsvCircle:
      return "HsvCircle";
    case ButtonType::TrackPreview:
      return "TrackPreview";
    case ButtonType::SearchMenu:
      return "SearchMenu";
    case ButtonType::Extra:
      return "Extra";
    case ButtonType::PreviewTile:
      return "PreviewTile";
    case ButtonType::HotkeyEvent:
      return "HotkeyEvent";
    case ButtonType::Image:
      return "Image";
    case ButtonType::Histogram:
      return "Histogram";
    case ButtonType::Waveform:
      return "Waveform";
    case ButtonType::Vectorscope:
      return "Vectorscope";
    case ButtonType::Progress:
      return "Progress";
    case ButtonType::NodeSocket:
      return "NodeSocket";
    case ButtonType::Sepr:
      return "Sepr";
    case ButtonType::SeprLine:
      return "SeprLine";
    case ButtonType::SeprSpacer:
      return "SeprSpacer";
    case ButtonType::Grip:
      return "Grip";
    case ButtonType::Decorator:
      return "Decorator";
    case ButtonType::ViewItem:
      return "ViewItem";
  }
  return nullptr;
}

#if defined(__clang__)
#  pragma clang diagnostic pop
#elif defined(__GNUC__)
#  pragma GCC diagnostic pop
#endif

const char *touch_takes_name(const TouchTakes takes)
{
  switch (takes) {
    case TouchTakes::None:
      return "none";
    case TouchTakes::X:
      return "x";
    case TouchTakes::Y:
      return "y";
    case TouchTakes::Both:
      return "both";
  }
  return "none";
}

void region_touch_buttons(const ARegion *region, Vector<TouchButton> &r_buttons)
{
  /* Each panel's header, as #draw_aligned_panel places it: no control of its own (a tap folds the
   * panel, a hold then a drag moves it), so `takes` none; listed for the check scripts to find. */
  for (const Block &block : region->runtime->uiblocks) {
    const Panel *panel = block.panel;
    if (panel == nullptr || panel->type == nullptr || (panel->type->flag & PANEL_TYPE_NO_HEADER) ||
        panel->sizex < 0 || panel->sizey < 0 || !panel_is_active(panel))
    {
      continue;
    }
    rcti rect;
    button_to_pixelrect(&rect, region, &block, nullptr);
    rcti header = {rect.xmin, rect.xmax, rect.ymax, rect.ymax + int(PNL_HEADER / block.aspect)};
    BLI_rcti_translate(&header, region->winrct.xmin, region->winrct.ymin);
    if (BLI_rcti_isect(&header, &region->winrct, &header)) {
      r_buttons.append({header, TouchTakes::None, TOUCH_PANEL_HEADER});
    }
  }
  for (const Block &block : region->runtime->uiblocks) {
    for (const std::unique_ptr<Button> &but : block.buttons_ptrs) {
      if ((but->flag & UI_HIDDEN) || !button_is_interactive(but.get(), true)) {
        continue;
      }
      rctf window;
      block_to_window_rctf(region, &block, &window, &but->rect);
      rcti rect;
      BLI_rcti_rctf_copy_round(&rect, &window);
      /* Clipped to the region: what scrolled out of it is not under a finger. */
      if (!BLI_rcti_isect(&rect, &region->winrct, &rect)) {
        continue;
      }
      r_buttons.append({rect,
                        button_type_touch_takes(but->type, button_drag_is_draggable(but.get())),
                        int8_t(but->type)});
    }
  }
}

bool region_popup_scrolls(const ARegion *region)
{
  for (const Block &block : region->runtime->uiblocks) {
    if (block.flag & (BLOCK_CLIPTOP | BLOCK_CLIPBOTTOM)) {
      return true;
    }
  }
  return false;
}

}  // namespace blender::ui
