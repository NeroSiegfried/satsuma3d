# SPDX-FileCopyrightText: 2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

##################################################################################################
#
# This is a build system used by platform maintainers to build library dependencies.
# For users building Blender, we recommend using the pre-compiled libraries from `lib/`
# on all platforms.
#
# This CMake project is usually built through wrappers:
# * Windows: `build_files/build_environment/windows/build_deps.cmd`.
# * macOS and Linux: `make deps` from the blender directory.
#
##################################################################################################

cmake_minimum_required(VERSION 3.10)
project("BlenderDependencies")
if(POLICY CMP0135)
  cmake_policy(SET CMP0135 NEW) # CMake 3.24+ Set the date/time for extracted files to time of extraction
endif()

# Option for building dependencies for non-macOS Apple platforms.
if(APPLE)
  set(APPLE_TARGET_DEVICE macos CACHE STRING "Target build device for Apple platforms. Default: macos")
  mark_as_advanced(WITH_APPLE_CROSSPLATFORM)

  if(APPLE_TARGET_DEVICE STREQUAL "ios" OR APPLE_TARGET_DEVICE STREQUAL "ios-simulator")
    set(WITH_APPLE_CROSSPLATFORM ON CACHE BOOL "Build dependencies for non-host Apple platforms" FORCE)
    # Override system name which will be inherited from CMAKE_HOST_SYSTEM_NAME
    set(CMAKE_SYSTEM_NAME "iOS")
  elseif(APPLE_TARGET_DEVICE STREQUAL "macos")
    set(WITH_APPLE_CROSSPLATFORM OFF CACHE BOOL "" FORCE)
  else()
    message(FATAL_ERROR "Unrecognised Apple platform '${APPLE_TARGET_DEVICE}'")
  endif()
else()
  set(WITH_APPLE_CROSSPLATFORM OFF)
endif()

if(WITH_APPLE_CROSSPLATFORM)
  # NOTE: All supported Apple platforms will be arm64.
  set(CMAKE_OSX_ARCHITECTURES "arm64")
endif()


include(ExternalProject)

list(APPEND CMAKE_MODULE_PATH "${CMAKE_SOURCE_DIR}/../cmake/Modules")

include(cmake/options.cmake)

# `versions.cmake` needs to be included after `options.cmake`
# due to the `BLENDER_PLATFORM_ARM` variable being needed.
include(cmake/versions.cmake)
include(cmake/download.cmake)

if(PACKAGE_DOWNLOAD_ONLY)
  return()
endif()

include(cmake/macros.cmake)
include(cmake/check_software.cmake)

# `setup_msys2.cmake` to install `perl`,
# which HIP needs to function for the compiler detection to work properly,
# hence needs to be included before `check_compilers.cmake`.
if(ENABLE_MSYS2)
  include(cmake/setup_msys2.cmake)
else()
  set(mingw_LIBDIR ${LIBDIR})
endif()
include(cmake/check_compilers.cmake)
include(cmake/harvest.cmake)

include(cmake/ssl.cmake)
include(cmake/zlib.cmake)
include(cmake/zstd.cmake)
include(cmake/openal.cmake)
include(cmake/png.cmake)
include(cmake/jpeg.cmake)
include(cmake/blosc.cmake)
include(cmake/pthreads.cmake)
include(cmake/deflate.cmake)
include(cmake/imath.cmake)
include(cmake/brotli.cmake)
include(cmake/freetype.cmake)
if(NOT WITH_APPLE_CROSSPLATFORM)
  # Epoxy is a library for handling OpenGL function wrapping and is not required for Apple ARM64 platforms.
  include(cmake/epoxy.cmake)
endif()
include(cmake/alembic.cmake)
include(cmake/opensubdiv.cmake)
include(cmake/sdl.cmake)
if(UNIX)
  include(cmake/nasm.cmake)
endif()
include(cmake/tiff.cmake)
if(WIN32)
  include(cmake/flexbison.cmake)
elseif(UNIX AND NOT APPLE)
  include(cmake/flex.cmake)
endif()
include(cmake/tbb.cmake)
include(cmake/python.cmake)
include(cmake/llvm.cmake)
include(cmake/osl.cmake)
include(cmake/cython.cmake)
include(cmake/numpy.cmake)
if(NOT WITH_APPLE_CROSSPLATFORM)
  # Requires SSL libs which we don't have on iOS yet
  include(cmake/zstandard.cmake)
endif()
include(cmake/python_site_packages.cmake)
include(cmake/package_python.cmake)
include(cmake/openimageio.cmake)
include(cmake/usd.cmake)
include(cmake/materialx.cmake)
include(cmake/openexr.cmake)
include(cmake/openvdb.cmake)
include(cmake/potrace.cmake)
include(cmake/haru.cmake)
include(cmake/pugixml.cmake)
include(cmake/fribidi.cmake)
include(cmake/harfbuzz.cmake)
include(cmake/xr_openxr_sdk.cmake)
if(NOT APPLE)
  if(NOT BLENDER_PLATFORM_ARM)
    include(cmake/hiprt.cmake)
    include(cmake/dpcpp.cmake)
    include(cmake/dpcpp_deps.cmake)
    include(cmake/emhash.cmake)
    include(cmake/parallelhashmap.cmake)
    if(NOT WIN32)
      include(cmake/igc.cmake)
      include(cmake/gmmlib.cmake)
      include(cmake/ocloc.cmake)
    endif()
  endif()
endif()
include(cmake/ispc.cmake)
include(cmake/openpgl.cmake)
# EMBREE needs to be included after `dpcpp` as it uses it for compiling with GPU support
if(BLENDER_PLATFORM_WINDOWS_ARM)
  # WoA needs EMBREE to be built with the VS Generator + LLVM,
  # put it in its own file to avoid clutter.
  include(cmake/embree_windows_arm.cmake)
else()
  include(cmake/embree.cmake)
endif()
include(cmake/fmt.cmake)
include(cmake/robinmap.cmake)
include(cmake/flatbuffers.cmake)
include(cmake/xml2.cmake)
# OpenColorIO and dependencies.
include(cmake/expat.cmake)
include(cmake/pystring.cmake)
include(cmake/yamlcpp.cmake)
include(cmake/minizipng.cmake)
include(cmake/opencolorio.cmake)
include(cmake/openjph.cmake)
include(cmake/thorvg.cmake)
include(cmake/libheif.cmake)
include(cmake/ffi.cmake)

if(BLENDER_PLATFORM_ARM)
  include(cmake/sse2neon.cmake)
endif()

include(cmake/webp.cmake)
if(NOT APPLE)
  include(cmake/level-zero.cmake)
endif()

if(NOT WIN32 OR ENABLE_MSYS2)
  include(cmake/gmp.cmake)
  include(cmake/openjpeg.cmake)
  include(cmake/sqlite.cmake)
  include(cmake/fftw.cmake)
  include(cmake/aom.cmake)
  if(NOT WIN32 OR BUILD_MODE STREQUAL Release)
    include(cmake/openimagedenoise.cmake)
    include(cmake/lame.cmake)
    include(cmake/ogg.cmake)
    include(cmake/vorbis.cmake)
    include(cmake/theora.cmake)
    include(cmake/opus.cmake)
    include(cmake/vpx.cmake)
    include(cmake/x264.cmake)
    include(cmake/x265.cmake)
    if(NOT APPLE AND NOT BLENDER_PLATFORM_WINDOWS_ARM)
      include(cmake/ffnvcodec.cmake)
    endif()
    if(WIN32 AND NOT BLENDER_PLATFORM_WINDOWS_ARM)
      include(cmake/amf.cmake)
    endif()
    include(cmake/ffmpeg.cmake)
    include(cmake/flac.cmake)
    include(cmake/sndfile.cmake)
	include(cmake/ktx.cmake)
    if(UNIX)
      if(NOT APPLE)
        include(cmake/spnav.cmake)
      endif()
    endif()
  endif()
endif()

if(UNIX)
  include(cmake/bzip2.cmake)
  include(cmake/lzma.cmake)
endif()

if(UNIX AND NOT APPLE)
  include(cmake/wayland_protocols.cmake)
  # Can be removed when the build-bot upgrades to v1.20.x or newer.
  include(cmake/wayland.cmake)
  include(cmake/wayland_weston.cmake)
endif()
include(cmake/shaderc_deps.cmake)
include(cmake/shaderc.cmake)
include(cmake/vulkan.cmake)
include(cmake/vulkan-memory-allocator.cmake)
include(cmake/spirv-reflect.cmake)
include(cmake/pybind11.cmake)
include(cmake/nanobind.cmake)
include(cmake/manifold.cmake)
include(cmake/rubberband.cmake)
include(cmake/abseil.cmake)
include(cmake/eigen.cmake)
include(cmake/ceres.cmake)
include(cmake/draco.cmake)
include(cmake/meshoptimizer.cmake)
include(cmake/tracy.cmake)
include(cmake/jolt.cmake)
include(cmake/rapidjson.cmake)
include(cmake/opentimelineio.cmake)

if(WITH_APPLE_CROSSPLATFORM)
  # Runtime libraries used by the iOS app. Host compilers and unsupported desktop
  # backends are intentionally not part of this target.
  add_custom_target(apple_runtime_dependencies DEPENDS
    external_python
    external_numpy
    external_zstd
    external_openimageio
    external_alembic
    external_freetype
    external_opensubdiv
    external_fftw
    external_gmp
    external_haru
    external_potrace
    external_sse2neon
    external_embree
    external_openpgl
    external_openimagedenoise
    external_openvdb
    external_ffmpeg
    external_sndfile
    external_materialx
    external_manifold
    external_rubberband
    external_ceres
  )

  # The iPad library set (ROUND7 U2): `release/ios/library_set.txt` says which folders are built
  # here (`built <folder>`) and which are carried from the previous set (`carried ...`; R7-12).
  # `apple_runtime_rebuilt` builds the first, `apple_runtime_harvest` composes the set in
  # HARVEST_TARGET from them and the previous set (APPLE_LIBRARY_SET_CARRY_FROM) and stamps it.
  set(APPLE_LIBRARY_SET_RECORD ${CMAKE_SOURCE_DIR}/../../release/ios/library_set.txt)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${APPLE_LIBRARY_SET_RECORD})
  set(APPLE_LIBRARY_SET_CARRY_FROM "" CACHE PATH
    "The previous iPad library set (a git checkout), for the folders library_set.txt carries")
  file(STRINGS ${APPLE_LIBRARY_SET_RECORD} _apple_built_lines REGEX "^built ")
  set(_apple_rebuilt_targets)
  foreach(_line ${_apple_built_lines})
    string(REGEX REPLACE "^built +([^ ]+).*$" "\\1" _folder "${_line}")
    if(_folder STREQUAL "python")
      list(APPEND _apple_rebuilt_targets external_python external_numpy)
    elseif(_folder STREQUAL "fftw3")
      list(APPEND _apple_rebuilt_targets external_fftw)
    elseif(TARGET external_${_folder})
      list(APPEND _apple_rebuilt_targets external_${_folder})
    else()
      # A folder built as part of another library (x265_10, x265_12): its target is the record's
      # other `built` line.
      message(STATUS "library_set.txt: ${_folder} has no target of its own")
    endif()
  endforeach()
  add_custom_target(apple_runtime_rebuilt DEPENDS ${_apple_rebuilt_targets})
  add_custom_target(apple_runtime_harvest
    COMMAND ${CMAKE_COMMAND} -E env CMAKE_DEPS_CROSSCOMPILE_BUILDDIR=${CMAKE_DEPS_CROSSCOMPILE_BUILDDIR}
      python3 ${CMAKE_SOURCE_DIR}/../../release/ios/harvest_library_set.py
        --release ${LIBDIR}
        --libdir ${HARVEST_TARGET}
        --carry-from ${APPLE_LIBRARY_SET_CARRY_FROM}
    VERBATIM
  )
  unset(_apple_built_lines)
  unset(_apple_rebuilt_targets)
endif()

# Keep these last.
include(cmake/deps_md.cmake)
include(cmake/cve_check.cmake)

if(UNIX)
  # Strip all installed libraries.
  harvest_strip_all_libraries()
endif()
