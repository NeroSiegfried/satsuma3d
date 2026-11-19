# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""5.x's projects are not offered by the native shell (ROUND7 R7-14, U1 A6). The build lists what it
never offers (`WM_native_ui_never_offered_text`: the operators' prefix, operators and menus by
name); every registered operator and menu about projects must be one of those, or be listed here as
not about Blender's projects, with why. An operator or menu a later release adds about projects
fails this until it is placed."""

import ctypes
import json

import bpy

checks = []


def check(ok, name):
    assert ok, name
    checks.append(name)


lib = ctypes.CDLL(None)
lib.WM_native_ui_never_offered_text.restype = ctypes.c_void_p
lib.free.argtypes = [ctypes.c_void_p]
pointer = lib.WM_native_ui_never_offered_text()
never = {"prefix": [], "operator": [], "menu": []}
for line in ctypes.string_at(pointer).decode().splitlines():
    kind, name = line.split(" ", 1)
    never[kind].append(name)
lib.free(pointer)
check(never["prefix"] == ["PROJECT_OT_"], "The shell never offers an operator of `project.*`")

# Operators and menus whose names say "project" but that are not about Blender's projects.
NOT_PROJECTS = {
    "GREASE_PENCIL_OT_reproject": "projects strokes onto a surface",
    "IMAGE_OT_project_apply": "texture painting: applies an edited projection",
    "IMAGE_OT_project_edit": "texture painting: edits a projection in another program",
    "PAINT_OT_project_image": "texture painting: projects an image",
    "MESH_OT_knife_project": "cuts by projecting other objects",
    "SCULPT_OT_project_line_gesture": "a sculpt gesture",
    "UV_OT_cube_project": "a UV projection",
    "UV_OT_cylinder_project": "a UV projection",
    "UV_OT_project_from_view": "a UV projection",
    "UV_OT_smart_project": "a UV projection",
    "UV_OT_sphere_project": "a UV projection",
}
NOT_PROJECT_MENUS = {
    "VIEW3D_MT_tools_projectpaint_clone": "texture painting's clone source",
    "VIEW3D_MT_tools_projectpaint_stencil": "texture painting's stencil",
    "VIEW3D_MT_tools_projectpaint_uvlayer": "texture painting's UV map",
}
# The Project editor's own header menus: the native shell does not show that editor (R7-14), so
# they are drawn only in Blender's own interface.
PROJECT_EDITOR_MENU_PREFIX = "PROJECT_MT_"

operators = []
for module in dir(bpy.ops):
    for name in dir(getattr(bpy.ops, module)):
        operators.append(getattr(getattr(bpy.ops, module), name).idname())
about = [idname for idname in operators if "project" in idname.lower()]
check(len(about) >= 20, "Operators about projects found: %d" % len(about))
unplaced = [idname for idname in about
            if not idname.startswith(tuple(never["prefix"])) and idname not in never["operator"] and
            idname not in NOT_PROJECTS]
check(not unplaced, "Every operator about projects is never offered, or is not about projects: %s" % unplaced)
check(all(idname in operators for idname in never["operator"]) and
      all(idname in operators for idname in NOT_PROJECTS),
      "Every operator named here still exists")
project_operators = [idname for idname in operators if idname.startswith("PROJECT_OT_")]
check(len(project_operators) >= 11, "5.3's project operators: %d" % len(project_operators))

menus = [name for name in dir(bpy.types) if "_MT_" in name and "project" in name.lower()]
unplaced = [name for name in menus if name not in never["menu"] and not name.startswith(PROJECT_EDITOR_MENU_PREFIX)
            and name not in NOT_PROJECT_MENUS]
check(not unplaced, "Every menu about projects is never offered, or is the Project editor's own: %s" % unplaced)
check(all(name in menus for name in never["menu"]) and all(name in menus for name in NOT_PROJECT_MENUS),
      "Every menu named here still exists")

print("PASS: native project sweep " + json.dumps(checks))
