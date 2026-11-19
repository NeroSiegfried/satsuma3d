# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""glTF where the build has no Draco, meshoptimizer or KTX bridge, as the iPad's (ROUND7 R7-13, U1 A5):
importing a file that needs one says so in words, and exporting does not offer what it cannot write.
The Mac build has the three bridges: the files are written with them, then the bridges are looked for
where there are none, as on the iPad, by the add-on's own lookup (`io.com.library.dll_path`)."""
import json
import os
import tempfile

import bpy
import io_scene_gltf2

checks = []


def check(ok, name):
    assert ok, name
    checks.append(name)


def forget_availability():
    for function, attribute in ((io_scene_gltf2.is_draco_available, "draco_exists"),
                                (io_scene_gltf2.is_meshopt_available, "meshopt_exists"),
                                (io_scene_gltf2.is_ktx_available, "ktx_exists")):
        if hasattr(function, attribute):
            delattr(function, attribute)


def import_says(path):
    """What importing \a path says: (finished, the first line of an error, whether a traceback)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        return "FINISHED" in bpy.ops.import_scene.gltf(filepath=path), "", False
    except RuntimeError as error:
        text = str(error).strip()
        return False, text.splitlines()[0], "Traceback" in text


with tempfile.TemporaryDirectory() as directory:
    forget_availability()
    check(io_scene_gltf2.is_draco_available() and io_scene_gltf2.is_meshopt_available() and
          io_scene_gltf2.is_ktx_available(), "The Mac build has the three bridges to write the files with")
    bpy.ops.wm.read_factory_settings(use_empty=False)
    draco, meshopt = os.path.join(directory, "draco.glb"), os.path.join(directory, "meshopt.glb")
    bpy.ops.export_scene.gltf(filepath=draco, export_draco_mesh_compression_enable=True)
    bpy.ops.export_scene.gltf(filepath=meshopt, export_meshopt_compression_enable=True)
    check(b"KHR_draco_mesh_compression" in open(draco, "rb").read() and
          b"EXT_meshopt_compression" in open(meshopt, "rb").read(), "The files need Draco and meshoptimizer")

    # From here the bridges are looked for where there are none.
    empty = os.path.join(directory, "empty", "Resources", "5.3")
    os.makedirs(empty)
    resource_path = bpy.utils.resource_path
    bpy.utils.resource_path = lambda kind, *args, **kwargs: "" if kind == 'SYSTEM_LIBS' else (
        empty if kind == 'LOCAL' else resource_path(kind, *args, **kwargs))
    try:
        forget_availability()
        check(not io_scene_gltf2.is_draco_available() and not io_scene_gltf2.is_meshopt_available() and
              not io_scene_gltf2.is_ktx_available(), "Without the bridges none of the three is available")

        finished, says, traceback = import_says(draco)
        check(not finished and not traceback and "Draco decoder library not found" in says,
              "Importing a Draco file says so in words: %r" % says)
        finished, says, traceback = import_says(meshopt)
        check(not finished and not traceback and "Meshopt decoder library not found" in says,
              "Importing a meshoptimizer file says so in words: %r" % says)

        bpy.ops.wm.read_factory_settings(use_empty=False)
        written = os.path.join(directory, "written.glb")
        bpy.ops.export_scene.gltf(filepath=written, export_draco_mesh_compression_enable=True,
                                  export_meshopt_compression_enable=True)
        data = open(written, "rb").read()
        check(b"KHR_draco" not in data and b"meshopt" not in data,
              "Exporting writes neither Draco nor meshoptimizer, whatever the settings ask")
        result = bpy.ops.export_scene.gltf(filepath=written, export_image_add_compressed_images=True,
                                           export_compressed_images_type='KTX2')
        check("FINISHED" in result and b"KHR_texture_basisu" not in open(written, "rb").read(),
              "Exporting with KTX2 asked writes no KTX2 (and says so)")
    finally:
        bpy.utils.resource_path = resource_path
        forget_availability()

# What the export dialog offers: Draco and meshoptimizer only where they are available (upstream's
# own rule), and the KTX2 choice only where KTX is (ROUND7 U1 A5).
source = open(io_scene_gltf2.__file__, encoding="utf-8").read()
check("        if is_draco_available():\n            export_panel_data_compression(body, operator)" in source and
      "        if is_meshopt_available():\n            export_panel_data_meshopt_compression(body, operator)" in source and
      "        if is_ktx_available():\n            col.prop(operator, \"export_compressed_images_type\")" in source,
      "The export dialog offers Draco, meshoptimizer and KTX2 only where the build has them")

print("PASS: gltf extras " + json.dumps(checks))
