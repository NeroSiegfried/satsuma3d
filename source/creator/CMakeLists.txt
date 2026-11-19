# SPDX-FileCopyrightText: 2006 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

set(INC
  ../blender/compositor
  ../blender/compositor/algorithms
  ../blender/compositor/cached_resources
  ../blender/compositor/derived_resources
  ../blender/compositor/utilities
  ../blender/editors/include
  ../blender/io/usd
  ../blender/makesrna
)

set(LIB
  PRIVATE bf::blenkernel
  PRIVATE bf::blenlib
  PRIVATE bf::bmesh
  bf_compositor
  PRIVATE bf::depsgraph
  PRIVATE bf::dna
  PRIVATE bf::functions
  PRIVATE bf::gpu
  PRIVATE bf::imbuf
  PRIVATE bf::imbuf::movie
  PRIVATE bf::intern::clog
  PRIVATE bf::intern::guardedalloc
  PRIVATE bf::render
  PRIVATE bf::sequencer
  PRIVATE bf::windowmanager
  PRIVATE bf::dependencies::opencolorio
)

if(HAVE_FEENABLEEXCEPT)
  add_definitions(-DHAVE_FEENABLEEXCEPT)
endif()

if(WITH_STRSIZE_DEBUG)
  add_definitions(-DWITH_STRSIZE_DEBUG)
endif()

if(WITH_TBB)
  # Force TBB libraries to be in front of MKL (part of `OpenImageDenoise`), so
  # that it is initialized before MKL and static library initialization order issues are avoided.
  #
  # This isn't fully robust but seems to work.
  list(INSERT LIB 0 ${TBB_LIBRARIES})
  list(INSERT LIB 0 bf_blenkernel)
endif()

if(WIN32)
  list(APPEND INC ../../intern/utfconv)
endif()

if(APPLE)
  if(WITH_APPLE_CROSSPLATFORM)
    # iOS App template.
    set(OSX_APP_SOURCEDIR ${CMAKE_SOURCE_DIR}/release/ios/Blender.app)
  else()
    # MacOS App template.
    set(OSX_APP_SOURCEDIR ${CMAKE_SOURCE_DIR}/release/darwin/Blender.app)
  endif()
endif()

if(WITH_LIBMV)
  list(APPEND INC ../../intern/libmv)
  add_definitions(-DWITH_LIBMV)
endif()

if(WITH_CYCLES)
  add_definitions(-DWITH_CYCLES)
  list(APPEND INC ../../intern/cycles/blender)
endif()

if(WITH_OPENGL_BACKEND)
  add_definitions(-DWITH_OPENGL_BACKEND)
endif()

if(WITH_VULKAN_BACKEND)
  add_definitions(-DWITH_VULKAN_BACKEND)
endif()

if(WITH_RENDERDOC)
  add_definitions(-DWITH_RENDERDOC)
endif()

if(WITH_CODEC_FFMPEG)
  add_definitions(-DWITH_FFMPEG)
endif()

if(WITH_TBB OR WITH_TBB_MALLOC_PROXY)
  list(APPEND INC ${TBB_INCLUDE_DIRS})
endif()
if(WITH_TBB)
  if(WIN32)
    # For `pragma` that links `tbbmalloc_proxy.lib`.
    link_directories(${LIBDIR}/tbb/lib)
  endif()
endif()

if(WITH_USD)
  # USD links libMaterialX, when using pre-compiled libraries
  # ensures `usd_ms` can find `MaterialXRender` and friends.
  #
  # NOTE: This is _only_ needed when linking blender before the install target runs.
  # Once MATERIALX libraries have been copied into `TARGETDIR_LIB` then Blender will link.
  # Don't rely on this though as failing on a fresh build is no good and the library
  # files could get outdated too.
  if(DEFINED LIBDIR)
    link_directories(${LIBDIR}/materialx/lib)
  endif()
endif()

if(WITH_PYTHON)
  list(APPEND INC ../blender/python)
  add_definitions(-DWITH_PYTHON)

  if(WITH_PYTHON_SECURITY)
    add_definitions(-DWITH_PYTHON_SECURITY)
  endif()
endif()

if(WITH_HEADLESS)
  add_definitions(-DWITH_HEADLESS)
endif()

if(WITH_SDL)
  add_definitions(-DWITH_SDL)
endif()

if(WITH_INPUT_NDOF)
  add_definitions(-DWITH_INPUT_NDOF)
endif()

if(WITH_BINRELOC)
  list(APPEND INC ${BINRELOC_INCLUDE_DIRS})
  add_definitions(-DWITH_BINRELOC)
endif()

if(WITH_FREESTYLE)
  list(APPEND INC ../blender/freestyle)
  add_definitions(-DWITH_FREESTYLE)
endif()

if(WITH_XR_OPENXR)
  add_definitions(-DWITH_XR_OPENXR)
endif()

if(WITH_GMP)
  list(APPEND INC ${GMP_INCLUDE_DIRS})
  add_definitions(-DWITH_GMP)
endif()

if(WITH_TBB_MALLOC_PROXY)
  add_definitions(-DWITH_TBB_MALLOC)
endif()

# Setup the EXE sources and `buildinfo`.
set(SRC
  creator.cc
  creator_args.cc
  creator_signals.cc

  creator_intern.h
)

if(CMAKE_GENERATOR MATCHES "^Visual Studio.+")
  # This helps visual studio find the debugger visualizers
  list(APPEND SRC ${CMAKE_SOURCE_DIR}/tools/utils_ide/natvis/Blender.natvis)
endif()

# MSVC 2010 gives linking errors with the manifest.
if(WIN32 AND NOT UNIX)
  add_definitions(
    -DBLEN_VER_RC_STR="${BLENDER_VERSION}"
    -DBLEN_VER_RC_1=${BLENDER_VERSION_MAJOR}
    -DBLEN_VER_RC_2=${BLENDER_VERSION_MINOR}
    -DBLEN_VER_RC_3=${BLENDER_VERSION_PATCH}
    -DBLEN_VER_RC_4=0
  )

  list(APPEND SRC
    ${CMAKE_SOURCE_DIR}/release/windows/icons/winblender.rc
  )

  if(NOT WITH_WINDOWS_EXTERNAL_MANIFEST)
    list(APPEND SRC
      ${CMAKE_BINARY_DIR}/blender.exe.manifest
    )
  endif()
endif()

if(WITH_BUILDINFO)
  add_definitions(-DWITH_BUILDINFO)
  # --------------------------------------------------------------------------
  # These defines could all be moved into the header below

  # Write strings into a separate header since we can escape C-strings
  # in a way that's not practical when passing defines.
  set(BUILD_PLATFORM "${CMAKE_SYSTEM_NAME}")
  set(BUILD_TYPE "${CMAKE_BUILD_TYPE}")
  set(BUILD_CFLAGS "${CMAKE_C_FLAGS}")
  set(BUILD_CXXFLAGS "${CMAKE_CXX_FLAGS}")
  set(BUILD_LINKFLAGS "${PLATFORM_LINKFLAGS}")
  set(BUILD_SYSTEM "CMake")

  if(WITH_COMPILER_SHORT_FILE_MACRO)
    # It's not necessary to include path information
    # about the system building Blender in the executable.
    string(REPLACE "${PLATFORM_CFLAGS_FMACRO_PREFIX_MAP}" " " BUILD_CFLAGS "${BUILD_CFLAGS}")
    string(REPLACE "${PLATFORM_CFLAGS_FMACRO_PREFIX_MAP}" " " BUILD_CXXFLAGS "${BUILD_CXXFLAGS}")
  endif()

  # Use `configure_file` instead of definitions since properly
  # escaping the multiple command line arguments which themselves
  # contain strings and spaces becomes overly error-prone & complicated.
  configure_file(
    "${CMAKE_SOURCE_DIR}/build_files/cmake/buildinfo_static.h.in"
    "${CMAKE_CURRENT_BINARY_DIR}/buildinfo_static.h"
    ESCAPE_QUOTES
    @ONLY
  )

  unset(BUILD_PLATFORM)
  unset(BUILD_TYPE)
  unset(BUILD_CFLAGS)
  unset(BUILD_CXXFLAGS)
  unset(BUILD_LINKFLAGS)
  unset(BUILD_SYSTEM)

  # --------------------------------------------------------------------------
  # Write header for values that change each build
  #
  # NOTE: generated file is in build directory `source/creator`
  # except when used as an include path.

  add_definitions(-DWITH_BUILDINFO_HEADER)

  # Include the output directory, where the `buildinfo.h` file is generated.
  include_directories(${CMAKE_CURRENT_BINARY_DIR})


  # XXX: `${buildinfo_h_fake}` is used here,
  # because we rely on that file being detected as missing
  # every build so that the real header `buildinfo.h` is updated.
  #
  # Keep this until we find a better way to resolve!

  set(buildinfo_h_real "${CMAKE_CURRENT_BINARY_DIR}/buildinfo.h")
  set(buildinfo_h_fake "${CMAKE_CURRENT_BINARY_DIR}/buildinfo.h_fake")

  if(EXISTS ${buildinfo_h_fake})
    message(
      FATAL_ERROR
      "File \"${buildinfo_h_fake}\" found, this should never be created, remove!"
    )
  endif()

  # From the CMAKE documentation "If the output of the custom command is not actually created as a
  # file on disk it should be marked with the SYMBOLIC source file property."
  #
  # Not doing this leads to build warnings for the not generated file on
  # MS-Windows when using `msbuild`.
  set_source_files_properties(${buildinfo_h_fake} PROPERTIES SYMBOLIC TRUE)

  # a custom target that is always built
  add_custom_target(
    buildinfo ALL
    DEPENDS ${buildinfo_h_fake}
  )

  # Creates `buildinfo.h` using CMAKE script.
  add_custom_command(
    OUTPUT
      ${buildinfo_h_fake}  # ensure we always run
      ${buildinfo_h_real}
    COMMAND
      ${CMAKE_COMMAND}
      -DSOURCE_DIR=${CMAKE_SOURCE_DIR}
      # Overrides only used when non-empty strings.
      -DBUILD_DATE=${BUILDINFO_OVERRIDE_DATE}
      -DBUILD_TIME=${BUILDINFO_OVERRIDE_TIME}
      -P ${CMAKE_SOURCE_DIR}/build_files/cmake/buildinfo.cmake
  )

  # `buildinfo.h` is a generated file.
  set_source_files_properties(
    ${buildinfo_h_real}
    PROPERTIES GENERATED TRUE
    HEADER_FILE_ONLY TRUE)

  unset(buildinfo_h_real)
  unset(buildinfo_h_fake)

  # Add dependencies below, after adding Blender
  # -------------- done with header values.

  list(APPEND SRC
    buildinfo.c
  )

  # make an object library so can load with it in tests
  add_library(buildinfoobj OBJECT buildinfo.c)
  add_dependencies(buildinfoobj buildinfo)
endif()

add_c_and_cxx_flags_custom_test(blender)

# message(STATUS "Configuring blender")
if(WITH_PYTHON_MODULE)
  add_definitions(-DWITH_PYTHON_MODULE)

  # Creates `./bpy/__init__.so` which can be imported as a Python module.
  #
  # Note that 'SHARED' works on Linux and Windows, but not MACOS which _must_ be 'MODULE'.
  add_library(blender MODULE ${SRC})


  get_property(GENERATOR_IS_MULTI_CONFIG GLOBAL PROPERTY GENERATOR_IS_MULTI_CONFIG)
  if(GENERATOR_IS_MULTI_CONFIG)
    set(BPY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin/$<CONFIG>/bpy)
  else()
    set(BPY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin/bpy)
  endif()

  set_target_properties(
    blender
    PROPERTIES
      PREFIX ""
      OUTPUT_NAME __init__
      LIBRARY_OUTPUT_DIRECTORY ${BPY_OUTPUT_DIRECTORY}
      RUNTIME_OUTPUT_DIRECTORY ${BPY_OUTPUT_DIRECTORY}
  )
  unset(BPY_OUTPUT_DIRECTORY)

  if(APPLE)
    set_target_properties(blender PROPERTIES MACOSX_BUNDLE TRUE)
    if(WITH_BLENDER_THUMBNAILER)
      set_target_properties(blender-thumbnailer PROPERTIES MACOSX_BUNDLE TRUE)
    endif()
  endif()

  if(WIN32)
    # Python modules use this.
    set_target_properties(
      blender
      PROPERTIES
      SUFFIX ".pyd"
    )
  endif()

else()

  if(WITH_APPLE_CROSSPLATFORM)
    # The app's identity (ROUND5 8A): its name, version and source, written into `Info.plist`
    # and read from there by the shell (`AppIdentity`), never typed into its code.
    set(IOS_BUNDLE_VERSION "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH}" CACHE STRING
      "iOS build number; increment for each TestFlight upload")
    set(IOS_PRODUCT_NAME "Satsuma 3D" CACHE STRING
      "The app's name on the Home Screen, in About and wherever it names itself")
    set(IOS_MARKETING_VERSION "0.1.0" CACHE STRING
      "The app's version (CFBundleShortVersionString), apart from Blender's")
    set(IOS_SOURCE_URL "https://github.com/NeroSiegfried/satsuma3d" CACHE STRING
      "Where the app's complete source is published; required unless the bundle identifier ends in .dev")
    set(IOS_BLENDER_VERSION "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH}")
    if(APPLE_TARGET_VISIONOS)
      # The visionOS app keeps Blender's own identity and version.
      set(IOS_APP_SHORT_VERSION "${IOS_BLENDER_VERSION}")
      set(IOS_APP_DISPLAY_NAME "Blender")
    else()
      set(IOS_APP_SHORT_VERSION "${IOS_MARKETING_VERSION}")
      set(IOS_APP_DISPLAY_NAME "${IOS_PRODUCT_NAME}")
      # The GPL asks for the source of every build given to someone else.
      if(NOT CMAKE_XCODE_ATTRIBUTE_PRODUCT_BUNDLE_IDENTIFIER MATCHES "\\.dev$" AND IOS_SOURCE_URL STREQUAL "")
        message(FATAL_ERROR
          "IOS_SOURCE_URL is empty and the bundle identifier "
          "\"${CMAKE_XCODE_ATTRIBUTE_PRODUCT_BUNDLE_IDENTIFIER}\" does not end in \".dev\": "
          "a build for other people must name its source. Set -DIOS_SOURCE_URL=<address>, or use an "
          "identifier ending in .dev for a development build."
        )
      endif()
    endif()
    # The commit the app is built from; the build writes the current one, see `SatsumaSourceCommit`.
    execute_process(
      COMMAND git -C "${CMAKE_SOURCE_DIR}" rev-parse HEAD
      OUTPUT_VARIABLE IOS_SOURCE_COMMIT
      OUTPUT_STRIP_TRAILING_WHITESPACE
      ERROR_QUIET
    )
    if(NOT IOS_SOURCE_COMMIT)
      set(IOS_SOURCE_COMMIT "unknown")
    endif()

    # Add Storyboard - required for main window interface.
    set(storyboards ${OSX_APP_SOURCEDIR}/Main.storyboard)
    if(APPLE_TARGET_VISIONOS)
      # visionOS icons are a stack of layers that part as they are looked at.
      set(IOS_APP_ICON ${CMAKE_SOURCE_DIR}/release/visionos/AppIcon.xcassets)
      set(IOS_APP_ICON_NAME AppIcon)
    else()
      # The app's icon, an Icon Composer document; not Blender's (ROUND5 8B, decision 34): the
      # Satsuma 3D slice on cream (owner's choice, 2026-11-18).
      set(IOS_APP_ICON ${CMAKE_SOURCE_DIR}/release/ios/satsuma.icon CACHE PATH
        "The iPad app's icon: an Icon Composer `.icon` document")
      set(IOS_APP_ICON_NAME satsuma CACHE STRING
        "The name the icon is compiled under (CFBundleIconName)")
    endif()

    # The document launcher's Suzanne and logo are drawn with RealityKit and SwiftUI, which only
    # Swift can use. The rest of the launcher finds these views by name, see
    # `wm_apple_ios_launcher.mm`. The document window is SwiftUI too, found by name in
    # `wm_apple_ios_window.mm`.
    set(CMAKE_Swift_LANGUAGE_VERSION 5)
    enable_language(Swift)
    set(IOS_NATIVE_UI_PROTOCOL ${CMAKE_CURRENT_BINARY_DIR}/native_ui/protocol_generated.swift)
    add_custom_command(
      OUTPUT ${IOS_NATIVE_UI_PROTOCOL}
      COMMAND ${PYTHON_EXECUTABLE} ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/native_ui/generate.py
        --flatc ${FLATBUFFERS_FLATC} --language swift --output ${CMAKE_CURRENT_BINARY_DIR}/native_ui
      DEPENDS
        ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/native_ui/protocol.fbs
        ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/native_ui/generate.py
    )
    set(IOS_LAUNCHER_SWIFT
      # The protocol with Blender, generated from `protocol.fbs`, and FlatBuffers' Swift runtime.
      ${IOS_NATIVE_UI_PROTOCOL}
      ${FLATBUFFERS_SWIFT_DIR}/ByteBuffer.swift
      ${FLATBUFFERS_SWIFT_DIR}/Constants.swift
      ${FLATBUFFERS_SWIFT_DIR}/Enum.swift
      ${FLATBUFFERS_SWIFT_DIR}/FlatBufferBuilder.swift
      ${FLATBUFFERS_SWIFT_DIR}/FlatBufferObject.swift
      ${FLATBUFFERS_SWIFT_DIR}/FlatBuffersUtils.swift
      ${FLATBUFFERS_SWIFT_DIR}/FlatbuffersErrors.swift
      ${FLATBUFFERS_SWIFT_DIR}/Int+extension.swift
      ${FLATBUFFERS_SWIFT_DIR}/Message.swift
      ${FLATBUFFERS_SWIFT_DIR}/Mutable.swift
      ${FLATBUFFERS_SWIFT_DIR}/NativeObject.swift
      ${FLATBUFFERS_SWIFT_DIR}/Offset.swift
      ${FLATBUFFERS_SWIFT_DIR}/Root.swift
      ${FLATBUFFERS_SWIFT_DIR}/String+extension.swift
      ${FLATBUFFERS_SWIFT_DIR}/Struct.swift
      ${FLATBUFFERS_SWIFT_DIR}/Table.swift
      ${FLATBUFFERS_SWIFT_DIR}/TableVerifier.swift
      ${FLATBUFFERS_SWIFT_DIR}/VeriferOptions.swift
      ${FLATBUFFERS_SWIFT_DIR}/Verifiable.swift
      ${FLATBUFFERS_SWIFT_DIR}/Verifier.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/AboutSheet.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/AppIdentity.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/Assets.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/BackgroundWork.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/BlenderMenus.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/FileDrop.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/BlenderBridge.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/BlenderIntents.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/CompileIndicator.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/DesktopCluster.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/DocumentWindow.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/FaceControl.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/FCurveEditor.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/DialogSheet.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/FontPicker.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/HierarchyView.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ImageEditor.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/InspectorView.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/Launcher.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NativeViews.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NativeControls.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NativeLists.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NativePanels.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NativeToolSettings.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NumberText.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NodeEditor.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/PencilMenu.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/QuickActions.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/Rails.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/RedoStrip.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/RenderSheet.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ScenePanels.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/SettingsSheet.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ShellModel.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ShellMessages.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ShellLayout.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/BlenderWidgets.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/CommandSearch.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ToolSettingsRow.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ItemCard.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/RevealCoordinator.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/SaveSpace.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/SessionDiagnostics.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/DeviceFloor.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/DeviceFloorNotice.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/Snapshots.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ShellPanels.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/SqueezePalette.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/Storyboard.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ARPreview.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/TemplatePicker.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/TextObjectKeyboard.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/Timeline.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/TopBar.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/UIKitInterop.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/ViewGizmo.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/VisionOrnaments.swift
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/VolumeView.swift
    )
    set(IOS_LAUNCHER_RESOURCES
      ${CMAKE_SOURCE_DIR}/release/ios/launcher/Suzanne.usdz
    )
    if(APPLE_TARGET_VISIONOS)
      # The iPad app carries none of Blender's logo artwork (ROUND5 decision 34): its launcher's
      # title is the app's name in text. The visionOS app keeps Blender's identity.
      list(APPEND IOS_LAUNCHER_RESOURCES ${CMAKE_SOURCE_DIR}/release/ios/launcher/blender_logo_mono.svg)
    endif()

    # Shaders for SwiftUI's effects, built into a library the app loads by name. `xcrun` takes
    # the SDK being built for from Xcode's environment.
    set(IOS_NODE_EFFECTS_SRC
      ${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/swift/NodeEffects.metal
    )
    set(IOS_LAUNCHER_METAL ${CMAKE_CURRENT_BINARY_DIR}/NodeEffects.metallib)
    add_custom_command(
      OUTPUT ${IOS_LAUNCHER_METAL}
      COMMAND xcrun metal -c ${IOS_NODE_EFFECTS_SRC} -o ${CMAKE_CURRENT_BINARY_DIR}/NodeEffects.air
      COMMAND xcrun metallib ${CMAKE_CURRENT_BINARY_DIR}/NodeEffects.air -o ${IOS_LAUNCHER_METAL}
      DEPENDS ${IOS_NODE_EFFECTS_SRC}
    )
    set_source_files_properties(${IOS_LAUNCHER_METAL} PROPERTIES GENERATED TRUE)

    add_executable(blender ${EXETYPE} ${SRC} ${storyboards}
      ${IOS_LAUNCHER_SWIFT} ${IOS_LAUNCHER_METAL} ${IOS_LAUNCHER_RESOURCES}
    )
    # Linked as C++ as before. Xcode adds Swift's own libraries, while CMake would otherwise pass
    # the C and C++ compilers' implicit library folders, which may be the host's.
    # Swift reaches the engine inbox through the bridging header's C declarations.
    set_target_properties(blender PROPERTIES
      LINKER_LANGUAGE CXX
      XCODE_ATTRIBUTE_SWIFT_OBJC_BRIDGING_HEADER
        "${CMAKE_SOURCE_DIR}/source/blender/windowmanager/apple_ios/wm_apple_ios_swift_bridge.h"
    )
    # The bridging header's GHOST protocols, such as the Pencil menu's.
    target_include_directories(blender PRIVATE ${CMAKE_SOURCE_DIR}/intern/ghost)

    # The thumbnail extension, showing the preview stored in `.blend` files wherever iOS shows
    # them: the document browser, the Files app, share sheets. Tester builds leave it out
    # (decision 36: it needs an App ID and profile of its own), and then nothing is embedded: an
    # unsigned build's failing check of an embedded extension makes Xcode cancel the app's
    # post-build steps, which compile its icon.
    option(IOS_THUMBNAIL_EXTENSION "Build and embed the .blend thumbnail extension" ON)
    mark_as_advanced(IOS_THUMBNAIL_EXTENSION)
  endif()
  if(WITH_APPLE_CROSSPLATFORM AND IOS_THUMBNAIL_EXTENSION)
    set(IOS_THUMBNAILER_SRC
      ${CMAKE_SOURCE_DIR}/source/blender/blendthumb/src/blendthumb.hh
      ${CMAKE_SOURCE_DIR}/source/blender/blendthumb/src/blendthumb_extract.cc
      ${CMAKE_SOURCE_DIR}/source/blender/blendthumb/src/blendthumb_png.cc
      ${CMAKE_SOURCE_DIR}/source/blender/blendthumb/src/thumbnail_provider_ios.mm
    )
    add_executable(blender-thumbnailer MACOSX_BUNDLE ${IOS_THUMBNAILER_SRC})
    target_include_directories(blender-thumbnailer PRIVATE
      ${CMAKE_SOURCE_DIR}/source/blender/blenlib
      ${CMAKE_SOURCE_DIR}/source/blender/blenloader_core
      ${CMAKE_SOURCE_DIR}/source/blender/makesdna
      ${CMAKE_SOURCE_DIR}/intern/guardedalloc
      ${ZLIB_INCLUDE_DIRS}
    )
    target_link_libraries(blender-thumbnailer PRIVATE
      bf_blenlib
      bf_blenloader_core
      ${ZLIB_LIBRARIES}
      "-e _NSExtensionMain"
      "-framework Foundation"
      "-framework UIKit"
      "-framework QuickLookThumbnailing"
      "-framework CoreGraphics"
    )
    set_target_properties(blender-thumbnailer PROPERTIES
      BUNDLE_EXTENSION appex
      XCODE_PRODUCT_TYPE com.apple.product-type.app-extension
      MACOSX_BUNDLE_INFO_PLIST ${CMAKE_SOURCE_DIR}/release/ios/blender-thumbnailer.appex/Info.plist
      # An extension's version is its app's.
      MACOSX_BUNDLE_SHORT_VERSION_STRING "${IOS_APP_SHORT_VERSION}"
      XCODE_ATTRIBUTE_PRODUCT_BUNDLE_IDENTIFIER
        "${CMAKE_XCODE_ATTRIBUTE_PRODUCT_BUNDLE_IDENTIFIER}.thumbnailer"
      XCODE_ATTRIBUTE_SKIP_INSTALL "YES"
      XCODE_ATTRIBUTE_CLANG_ENABLE_OBJC_ARC "NO"
      # The thumbnail extension must not inherit the main app's memory/GPU entitlements.
      XCODE_ATTRIBUTE_CODE_SIGN_ENTITLEMENTS ""
      # Blender's libraries, shared with the app: `Blender.app/PlugIns/<appex>/` to `Assets/lib`.
      BUILD_WITH_INSTALL_RPATH TRUE
      INSTALL_RPATH "@loader_path/../../Assets/lib"
    )
    set_target_properties(blender PROPERTIES XCODE_EMBED_APP_EXTENSIONS blender-thumbnailer)
  endif()
  if(WITH_APPLE_CROSSPLATFORM)

    # Additional libraries required by static python extensions compiled directly in source.
    # Otherwise will see Python linking issues during linking in Xcode about missing SSL etc.
    # TODO: This doesn't feel like the right place for this,
    #       libypthon should be built without needing sub dependencies during linking.
    # OpenSSL only with Python's `_ssl` and `_hashlib` (`WITH_PLATYPUS_PYTHON_OPENSSL`, off for the
    # iPad: ROUND5 8M, `platform_apple.cmake`).
    set(IOS_PYTHON_STATIC_LIBS)
    if(WITH_PLATYPUS_PYTHON_OPENSSL)
      list(APPEND IOS_PYTHON_STATIC_LIBS
        ${LIBDIR}/ssl/lib/libssl.a
        ${LIBDIR}/ssl/lib/libcrypto.a
      )
    endif()
    list(APPEND IOS_PYTHON_STATIC_LIBS
      ${LIBDIR}/ffi/lib/libffi.a
      ${LIBDIR}/sqlite/lib/libsqlite3.a
      ${LIBDIR}/lzma/lib/liblzma.a
      ${LIBDIR}/bzip2/lib/libbz2.a
    )
    list(APPEND LIB ${IOS_PYTHON_STATIC_LIBS})

  else()
    add_executable(blender ${EXETYPE} ${SRC})
    if(WITH_CPU_CHECK)
      # blender_cpu_check *NEEDS* to be linked first, there can be no exceptions
      # to this, this is to ensure this will be the first code to run once the
      # blender binary has been loaded by the OS.
      target_link_libraries(blender PRIVATE blender_cpu_check)
    endif()
  endif()
  if(WIN32)
    add_executable(blender-launcher WIN32
      blender_launcher_win32.c
      ${CMAKE_SOURCE_DIR}/release/windows/icons/winblender.rc
    )
    if(NOT WITH_WINDOWS_EXTERNAL_MANIFEST)
      target_sources(blender-launcher PRIVATE
        ${CMAKE_BINARY_DIR}/blender.exe.manifest
      )
    endif()
    target_compile_definitions(blender-launcher PRIVATE -D_UNICODE -DUNICODE)
    target_link_libraries(blender-launcher Pathcch.lib)
  endif()
endif()

if(WITH_BUILDINFO)
  # Explicitly say that the executable depends on the `buildinfo`.
  add_dependencies(blender buildinfo)
endif()


set(BLENDER_TEXT_FILES
  # Generate this file:
  # `${CMAKE_SOURCE_DIR}/release/text/readme.html`
)

if(WITH_INSTALL_COPYRIGHT)
  list(APPEND BLENDER_TEXT_FILES
    ${CMAKE_SOURCE_DIR}/release/text/copyright.txt
  )
endif()

# -----------------------------------------------------------------------------
# Platform specific target destinations
#
# Setup version directory, libraries, `bpy` & text files.

if(UNIX AND NOT APPLE)
  if(WITH_PYTHON_MODULE)
    if(WITH_INSTALL_PORTABLE)
      set(TARGETDIR_BPY "bpy")
      set(TARGETDIR_VER "bpy/${BLENDER_VERSION}")
      set(TARGETDIR_LIB "bpy/lib")
    else()
      set(TARGETDIR_BPY ${PYTHON_SITE_PACKAGES}/bpy)
      set(TARGETDIR_VER ${PYTHON_SITE_PACKAGES}/bpy/${BLENDER_VERSION})
      set(TARGETDIR_LIB ${PYTHON_SITE_PACKAGES}/bpy/lib)
    endif()
  else()
    if(WITH_INSTALL_PORTABLE)
      set(TARGETDIR_VER "${BLENDER_VERSION}")
      set(TARGETDIR_TEXT ".")
      set(TARGETDIR_LIB "lib")
    else()
      set(TARGETDIR_VER "share/blender/${BLENDER_VERSION}")
      set(TARGETDIR_TEXT "share/doc/blender")
      if(CMAKE_INSTALL_LIBDIR)
        set(TARGETDIR_VER_LIBS "${CMAKE_INSTALL_LIBDIR}/blender/${BLENDER_VERSION}")
      else()
        set(TARGETDIR_VER_LIBS "lib/blender/${BLENDER_VERSION}")
      endif()
    endif()
  endif()
  set(TARGETDIR_SITE_PACKAGES "${TARGETDIR_VER}/python/lib/python${PYTHON_VERSION}/site-packages")
elseif(WIN32)
  if(WITH_PYTHON_MODULE)
    set(TARGETDIR_BPY ${CMAKE_INSTALL_PREFIX_WITH_CONFIG}/bpy)
    set(TARGETDIR_VER ${CMAKE_INSTALL_PREFIX_WITH_CONFIG}/bpy/${BLENDER_VERSION})
    # Important the DLL's are next to `__init__.pyd` otherwise it won't load.
    set(TARGETDIR_LIB ${CMAKE_INSTALL_PREFIX_WITH_CONFIG}/bpy)
    set(TARGETDIR_EXE ${CMAKE_INSTALL_PREFIX_WITH_CONFIG}/bpy)
  else()
    set(TARGETDIR_VER "${BLENDER_VERSION}")
    set(TARGETDIR_TEXT ".")
    set(TARGETDIR_LIB "blender.shared")
    set(TARGETDIR_EXE ".")
  endif()
  set(TARGETDIR_SITE_PACKAGES "${TARGETDIR_VER}/python/lib/site-packages")
elseif(APPLE)
  if(WITH_PYTHON_MODULE)
    if(WITH_INSTALL_PORTABLE)
      set(TARGETDIR_BPY "bpy")
      set(TARGETDIR_VER "bpy/${BLENDER_VERSION}")
      set(TARGETDIR_LIB "bpy/lib")
    else()
      # Paths defined in terms of `site-packages` since the `site-packages`
      # directory can be a symbolic-link (brew for example).
      set(TARGETDIR_BPY ${PYTHON_SITE_PACKAGES}/bpy)
      set(TARGETDIR_VER ${PYTHON_SITE_PACKAGES}/bpy/${BLENDER_VERSION})
      set(TARGETDIR_LIB ${PYTHON_SITE_PACKAGES}/bpy/lib)
    endif()
  else()
    if(WITH_APPLE_CROSSPLATFORM)
      # Resources folder needs flattening.
      set(TARGETDIR_VER "./Blender.app/Assets/${BLENDER_VERSION}")
      set(TARGETDIR_LIB "./Blender.app/Assets/lib")
      set(TARGETDIR_TEXT "./Blender.app/Assets/text")
    else()
      set(TARGETDIR_VER "./Blender.app/Contents/Resources/${BLENDER_VERSION}")
      set(TARGETDIR_LIB "./Blender.app/Contents/Resources/lib")
      set(TARGETDIR_TEXT "./Blender.app/Contents/Resources/text")
    endif()
  endif()
  set(TARGETDIR_SITE_PACKAGES "${TARGETDIR_VER}/python/lib/python${PYTHON_VERSION}/site-packages")
  # Skip re-linking on CPACK / install.
  set_target_properties(blender PROPERTIES BUILD_WITH_INSTALL_RPATH true)
  if (NOT WITH_APPLE_CROSSPLATFORM)
    if(WITH_BLENDER_THUMBNAILER)
      set_target_properties(blender-thumbnailer PROPERTIES BUILD_WITH_INSTALL_RPATH true)
    endif()
  endif()
endif()

# In most cases this matches `TARGETDIR_VER`, set here unless explicitly defined.
if(NOT DEFINED TARGETDIR_VER_LIBS)
  set(TARGETDIR_VER_LIBS "${TARGETDIR_VER}")
endif()

# -----------------------------------------------------------------------------
# Install Targets (Generic, All Platforms)

if(WITH_APPLE_CROSSPLATFORM AND CMAKE_GENERATOR MATCHES "Xcode" AND NOT WITH_PYTHON_MODULE)
  # The blender target installs and signs its runtime assets in POST_BUILD, before
  # Xcode signs the app. The aggregate install target runs afterwards, without the
  # app's signing identity. Do not overwrite the contents of the signed bundle.
  install(CODE [[
    if("$ENV{TARGET_NAME}" STREQUAL "install")
      message(STATUS "Blender runtime assets were installed by the blender target; skipping duplicate install")
      return()
    endif()
  ]])
endif()

if(WITH_PYTHON)
  # install(CODE "message(\"copying blender scripts...\")")

  # do not install freestyle dir if disabled
  if(NOT WITH_FREESTYLE)
    set(FREESTYLE_EXCLUDE_CONDITIONAL "freestyle/*")
  else()
    set(FREESTYLE_EXCLUDE_CONDITIONAL "_freestyle/*")  # Dummy, won't do anything.
  endif()

  install(
    DIRECTORY ${CMAKE_SOURCE_DIR}/scripts
    DESTINATION ${TARGETDIR_VER}
    PATTERN ".git" EXCLUDE
    PATTERN ".gitignore" EXCLUDE
    PATTERN ".gitea" EXCLUDE
    PATTERN ".github" EXCLUDE
    PATTERN ".arcconfig" EXCLUDE
    PATTERN "__pycache__" EXCLUDE
    PATTERN "site" EXCLUDE
    PATTERN "${FREESTYLE_EXCLUDE_CONDITIONAL}" EXCLUDE

    # Exclude extensions development files.
    PATTERN "addons_core/bl_pkg/Makefile" EXCLUDE
    PATTERN "addons_core/bl_pkg/tests" EXCLUDE
    PATTERN "addons_core/bl_pkg/example_extension" EXCLUDE
  )

  if(WITH_PYTHON_MODULE)
    install(
      FILES ${CMAKE_SOURCE_DIR}/scripts/site/sitecustomize.py
      DESTINATION ${TARGETDIR_VER}/scripts/startup
      # Rename to avoid conflict with system `sitecustomize.py`.
      RENAME bpy_site_customize.py
    )
  elseif(WITH_PYTHON_INSTALL)
    install(
      FILES ${CMAKE_SOURCE_DIR}/scripts/site/sitecustomize.py
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
    )
  endif()
  unset(FREESTYLE_EXCLUDE_CONDITIONAL)

  # The glTF add-on's draco & meshopt bridge libraries, loaded at run-time by `io_scene_gltf2`.
  # Install beside their bundled dependencies, found via each target's RPATH (UNIX)
  # or the `blender.shared` side-by-side assembly (WIN32).
  # Non-portable installs (UNIX system installs) place them beside the add-on.
  # A Python module has no system libraries path, so it bundles them like a portable install,
  # matching the lookup in the add-on's `library.py`.
  if(WITH_INSTALL_PORTABLE OR WITH_PYTHON_MODULE)
    set(GLTF_BRIDGE_INSTALL_DIR "${TARGETDIR_LIB}")
  else()
    set(GLTF_BRIDGE_INSTALL_DIR "${TARGETDIR_VER_LIBS}/scripts/addons_core/io_scene_gltf2")
  endif()

  # Unlike `install(TARGETS)`, `install(PROGRAMS)` copies the file without rewriting its RPATH,
  # so these must be linked with the install RPATH, see `BUILD_WITH_INSTALL_RPATH` below.
  if(PLATFORM_BUNDLED_LIBRARIES)
    if(APPLE)
      set(GLTF_BRIDGE_RPATH "@loader_path")
    elseif(UNIX)
      set(GLTF_BRIDGE_RPATH "$ORIGIN")
    endif()
  endif()

  if(WITH_DRACO)
    # The iPad links Draco statically, so there is no module to install.
    if(NOT WITH_APPLE_CROSSPLATFORM)
      if(GLTF_BRIDGE_RPATH)
        set_target_properties(bf_intern_draco_bridge PROPERTIES
          BUILD_WITH_INSTALL_RPATH TRUE
          INSTALL_RPATH "${GLTF_BRIDGE_RPATH}"
        )
      endif()
      install(
        PROGRAMS $<TARGET_FILE:bf_intern_draco_bridge>
        DESTINATION ${GLTF_BRIDGE_INSTALL_DIR}
      )
    endif()
  endif()

  if(WITH_MESHOPTIMIZER)
    if(GLTF_BRIDGE_RPATH)
      set_target_properties(bf_intern_meshopt_bridge PROPERTIES
        BUILD_WITH_INSTALL_RPATH TRUE
        INSTALL_RPATH "${GLTF_BRIDGE_RPATH}"
      )
    endif()
    install(
      PROGRAMS $<TARGET_FILE:bf_intern_meshopt_bridge>
      DESTINATION ${GLTF_BRIDGE_INSTALL_DIR}
    )
  endif()

  if(WITH_KTX)
    if(GLTF_BRIDGE_RPATH)
      set_target_properties(bf_intern_ktx_bridge PROPERTIES
        BUILD_WITH_INSTALL_RPATH TRUE
        INSTALL_RPATH "${GLTF_BRIDGE_RPATH}"
      )
    endif()
    install(
      PROGRAMS $<TARGET_FILE:bf_intern_ktx_bridge>
      DESTINATION ${GLTF_BRIDGE_INSTALL_DIR}
    )
  endif()

  unset(GLTF_BRIDGE_INSTALL_DIR)
  unset(GLTF_BRIDGE_RPATH)

endif()

# fonts
install(
  DIRECTORY ${CMAKE_SOURCE_DIR}/release/datafiles/fonts
  DESTINATION ${TARGETDIR_VER}/datafiles
)

# localization
if(WITH_INTERNATIONAL)
  set(_locale_dir "${CMAKE_SOURCE_DIR}/locale")
  set(_locale_target_dir ${TARGETDIR_VER}/datafiles/locale)

  file(GLOB _po_files "${_locale_dir}/po/*.po")
  foreach(_po_file ${_po_files})
    msgfmt_simple(${_po_file} _all_mo_files)
  endforeach()

  # Create a custom target which will compile all `*.po` to `*.mo`.
  add_custom_target(
    locales
    DEPENDS ${_all_mo_files}
  )
  add_dependencies(blender locales)

  # Generate INSTALL rules.
  install(
    FILES ${_locale_dir}/languages
    DESTINATION ${_locale_target_dir}
  )

  foreach(_mo_file ${_all_mo_files})
    cmake_path(GET _mo_file STEM _locale_name)
    install(
      FILES ${_mo_file}
      DESTINATION ${_locale_target_dir}/${_locale_name}/LC_MESSAGES
      RENAME blender.mo
    )
    unset(_locale_name)
  endforeach()

  unset(_all_mo_files)
  unset(_po_files)
  unset(_po_file)
  unset(_mo_file)
  unset(_locale_target_dir)

  unset(_locale_dir)
endif()

# Color management.
install(
  DIRECTORY ${CMAKE_SOURCE_DIR}/release/datafiles/colormanagement
  DESTINATION ${TARGETDIR_VER}/datafiles
)
if(WIN32)
  if(EXISTS ${LIBDIR}/osl/lib/python${PYTHON_VERSION}/site-packages/oslquery) # 4.4+
    install(
      DIRECTORY ${LIBDIR}/osl/lib/python${PYTHON_VERSION}/site-packages/oslquery
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
      CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
    )
    install(
      DIRECTORY ${LIBDIR}/osl/lib/python${PYTHON_VERSION}_debug/site-packages/oslquery
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
      CONFIGURATIONS Debug
    )
  endif()
  if(EXISTS ${LIBDIR}/jolt/bin/jolt.dll) # 5.3+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/jolt/bin/jolt.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/jolt/bin/jolt_d.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/opentimelineio/lib/opentime.dll) # 5.3+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/opentimelineio/lib/opentime.dll
        ${LIBDIR}/opentimelineio/lib/opentimelineio.dll
      RELEASE
    )
  endif()
  if(EXISTS ${LIBDIR}/opentimelineio/lib/opentime_d.dll) # 5.3+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/opentimelineio/lib/opentime_d.dll
        ${LIBDIR}/opentimelineio/lib/opentimelineio_d.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/ceres/bin/ceres.dll) # 5.1+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ceres/bin/ceres.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ceres/bin/ceres-debug.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/osl/bin/oslquery.dll) # 4.1+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/osl/bin/oslquery.dll
        ${LIBDIR}/osl/bin/oslcomp.dll
        ${LIBDIR}/osl/bin/oslexec.dll
        ${LIBDIR}/osl/bin/oslnoise.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/osl/bin/oslquery_d.dll
        ${LIBDIR}/osl/bin/oslcomp_d.dll
        ${LIBDIR}/osl/bin/oslexec_d.dll
        ${LIBDIR}/osl/bin/oslnoise_d.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/opencolorio/bin/opencolorio_2_4.dll) # 4.4
    windows_install_shared_manifest(
      FILES ${LIBDIR}/opencolorio/bin/opencolorio_2_4.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES ${LIBDIR}/opencolorio/bin/opencolorio_d_2_4.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/opencolorio/bin/opencolorio_2_5.dll) # 5.1
    windows_install_shared_manifest(
      FILES ${LIBDIR}/opencolorio/bin/opencolorio_2_5.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES ${LIBDIR}/opencolorio/bin/opencolorio_d_2_5.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/openjph/bin/openjph.0.25.dll) # 5.1
    windows_install_shared_manifest(
      FILES ${LIBDIR}/openjph/bin/openjph.0.25.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES ${LIBDIR}/openjph/bin/openjph.0.25d.dll
      DEBUG
    )
  endif()
  if(EXISTS "${LIBDIR}/aom/bin/aom.dll") # 5.1
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/aom/bin/aom.dll
      ALL
    )
  endif()
  install(
    DIRECTORY ${LIBDIR}/opencolorio/lib/site-packages-debug/PyOpenColorIO
    DESTINATION ${TARGETDIR_SITE_PACKAGES}
    CONFIGURATIONS Debug
  )
  install(
    DIRECTORY ${LIBDIR}/opencolorio/lib/site-packages/PyOpenColorIO
    DESTINATION ${TARGETDIR_SITE_PACKAGES}
    CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
  )
  if(EXISTS ${LIBDIR}/OpenImageDenoise/bin/openimagedenoise.dll) # 4.0
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise.dll
        ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_core.dll
        ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_cpu.dll
    )
  endif()
  # Platforms that have SyCL support.
  if(EXISTS ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_sycl.dll)
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_sycl.dll
    )
  endif()
  if(EXISTS ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_hip.dll) # 4.1
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_hip.dll
    )
  endif()
  if(EXISTS ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_cuda.dll) # 4.1
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/OpenImageDenoise/bin/OpenImageDenoise_device_cuda.dll
    )
  endif()
endif()

# Show helpful tip.
set(_install_cmd "")
if("${CMAKE_GENERATOR}" MATCHES ".*Makefiles.*")
  set(_install_cmd "make install")
elseif("${CMAKE_GENERATOR}" MATCHES "Ninja")
  set(_install_cmd "ninja install")
endif()
if(NOT ("${_install_cmd}" STREQUAL ""))
  # Message to display after building.
  cmake_path(ABSOLUTE_PATH TARGETDIR_VER BASE_DIRECTORY ${CMAKE_INSTALL_PREFIX} NORMALIZE OUTPUT_VARIABLE _install_dst)
  add_custom_command(
    TARGET blender POST_BUILD
    COMMAND
      ${CMAKE_COMMAND} -E echo
      "Run: \\\"${_install_cmd}\\\" to copy runtime files and scripts to: ${_install_dst}"
  )
  unset(_install_dst)
endif()
unset(_install_cmd)

# macro to help install files without dragging in unnecessary data.
# Install a directory, excluding common junk files.
function(install_dir from to)
  install(
    DIRECTORY ${from}
    DESTINATION ${to}
    # Irrelevant files and caches.
    PATTERN ".git" EXCLUDE
    PATTERN ".gitignore" EXCLUDE
    PATTERN ".gitea" EXCLUDE
    PATTERN ".github" EXCLUDE
    PATTERN "*.pyc" EXCLUDE
    PATTERN "*.pyo" EXCLUDE
    PATTERN "*.orig" EXCLUDE
    PATTERN "*.rej" EXCLUDE
    PATTERN "__pycache__" EXCLUDE
    PATTERN "__MACOSX" EXCLUDE
    PATTERN ".DS_Store" EXCLUDE
    # Unneeded Python files.
    PATTERN "config-${PYTHON_VERSION}/*.a" EXCLUDE  # static lib
    PATTERN "lib2to3" EXCLUDE                   # ./lib2to3
    PATTERN "tkinter" EXCLUDE                   # ./tkinter
    PATTERN "lib-dynload/_tkinter.*" EXCLUDE    # ./lib-dynload/_tkinter.co
    PATTERN "idlelib" EXCLUDE                   # ./idlelib
    PATTERN "test" EXCLUDE                      # ./test
    PATTERN "turtledemo" EXCLUDE                # ./turtledemo
    PATTERN "turtle.py" EXCLUDE                 # ./turtle.py
    PATTERN "wininst*.exe" EXCLUDE              # from distutils, avoid malware false positive
  )
endfunction()

# -----------------------------------------------------------------------------
# Install Targets (Platform Specific)

if(UNIX AND NOT APPLE)

  if(PLATFORM_BUNDLED_LIBRARIES AND TARGETDIR_LIB)
    install(
      FILES ${PLATFORM_BUNDLED_LIBRARIES}
      DESTINATION ${TARGETDIR_LIB}
    )
  endif()

  # There are a few differences between portable and system install.
  if(WITH_PYTHON_MODULE)
    if(WITH_INSTALL_PORTABLE)
      install(
        TARGETS blender
        DESTINATION ${TARGETDIR_BPY}
      )
    else()
      install(
        TARGETS blender
        LIBRARY DESTINATION ${TARGETDIR_BPY}
      )
    endif()

    # none of the other files are needed currently
  elseif(WITH_INSTALL_PORTABLE)
    set(BLENDER_BIN "blender")
    install(
      TARGETS blender
      DESTINATION "."
    )

    if(WITH_CPU_CHECK)
      install(
        TARGETS blender_cpu_check
        DESTINATION "./lib"
      )
    endif()

    install(
      FILES
        ${CMAKE_SOURCE_DIR}/release/freedesktop/blender.desktop
        ${CMAKE_SOURCE_DIR}/release/freedesktop/icons/scalable/apps/blender.svg
        ${CMAKE_SOURCE_DIR}/release/freedesktop/icons/symbolic/apps/blender-symbolic.svg
      DESTINATION "."
    )

    if(WITH_BLENDER_THUMBNAILER)
      install(
        TARGETS blender-thumbnailer
        DESTINATION "."
      )
    endif()

    # NOTE: there is a bug in CMake 3.25.1 where `LIBDIR` is reported as undefined.
    if(NOT DEFINED LIBDIR)
      # Pass.
    elseif(EXISTS ${LIBDIR})
      install(
        PROGRAMS
        ${CMAKE_SOURCE_DIR}/release/bin/blender-launcher
        DESTINATION "."
      )
    endif()
  else()
    # main blender binary
    set(BLENDER_BIN "bin/blender")
    install(
      TARGETS blender
      DESTINATION "./bin"
    )
    # Misc files.
    install(
      FILES ${CMAKE_SOURCE_DIR}/release/freedesktop/blender.desktop
      DESTINATION "./share/applications"
    )
    install(
      FILES ${CMAKE_SOURCE_DIR}/release/freedesktop/org.blender.Blender.metainfo.xml
      DESTINATION "./share/metainfo"
    )
    install(
      FILES ${CMAKE_SOURCE_DIR}/release/freedesktop/icons/scalable/apps/blender.svg
      DESTINATION "./share/icons/hicolor/scalable/apps"
    )
    install(
      FILES ${CMAKE_SOURCE_DIR}/release/freedesktop/icons/symbolic/apps/blender-symbolic.svg
      DESTINATION "./share/icons/hicolor/symbolic/apps"
    )
    if(WITH_BLENDER_THUMBNAILER)
      install(
        TARGETS blender-thumbnailer
        DESTINATION "./bin"
      )
    endif()
  endif()

  if(WITH_PYTHON AND WITH_PYTHON_INSTALL)
    # Install executable
    install(
      PROGRAMS ${PYTHON_EXECUTABLE}
      DESTINATION ${TARGETDIR_VER}/python/bin
    )

    if(DEFINED LIBDIR)
      # Pre-compiled libraries, copy over complete lib directory.
      install_dir(
        ${PYTHON_LIBPATH}
        ${TARGETDIR_VER}/python
      )
    else()
      # System libraries.
      install(
        PROGRAMS ${PYTHON_EXECUTABLE}
        DESTINATION ${TARGETDIR_VER}/python/bin
      )

      # On some platforms (like openSUSE) Python is linked to be used from `lib64` directory.
      # determine this from Python's libraries path.
      # Ugh, its possible `lib64` is just a symbolic-link to `lib`
      # which causes incorrect use of `lib64`.
      file(REAL_PATH ${PYTHON_LIBPATH} _pypath_real)
      if(${_pypath_real} MATCHES "lib64$")
        set(_target_LIB "lib64")
      else()
        set(_target_LIB "lib")
      endif()
      unset(_pypath_real)

      # Copy the systems python into the install directory:
      # install(CODE "message(\"copying a subset of the systems python...\")")
      install(
        DIRECTORY ${PYTHON_LIBPATH}/python${PYTHON_VERSION}
        DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}
        PATTERN "__pycache__" EXCLUDE               # * any cache *
        PATTERN "config-${PYTHON_VERSION}/*.a" EXCLUDE  # static lib
        PATTERN "lib2to3" EXCLUDE                   # ./lib2to3
        PATTERN "site-packages/*" EXCLUDE           # ./site-packages/*
        PATTERN "tkinter" EXCLUDE                   # ./tkinter
        PATTERN "lib-dynload/_tkinter.*" EXCLUDE    # ./lib-dynload/_tkinter.co
        PATTERN "idlelib" EXCLUDE                   # ./idlelib
        PATTERN "test" EXCLUDE                      # ./test
        PATTERN "turtledemo" EXCLUDE                # ./turtledemo
        PATTERN "turtle.py" EXCLUDE                 # ./turtle.py
        PATTERN "wininst*.exe" EXCLUDE              # from distutils, avoid malware false positive
      )

      # Needed for `distutils/pip`.
      # Get the last part of the include dir, will be `python{version}{abiflag}`.
      cmake_path(GET PYTHON_INCLUDE_DIR FILENAME _py_inc_suffix)
      install(
        FILES ${PYTHON_INCLUDE_DIR}/pyconfig.h
        DESTINATION ${TARGETDIR_VER}/python/include/${_py_inc_suffix}
      )
      unset(_py_inc_suffix)

      if(WITH_PYTHON_INSTALL_NUMPY)
        # Install to the same directory as the source, so debian-like
        # distributions are happy with their policy.
        set(_suffix "site-packages")
        if(${PYTHON_NUMPY_PATH} MATCHES "dist-packages")
          set(_suffix "dist-packages")
        endif()
        install(
          DIRECTORY ${PYTHON_NUMPY_PATH}/numpy
          DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
          PATTERN "__pycache__" EXCLUDE   # * any cache *
          PATTERN "*.pyc" EXCLUDE         # * any cache *
          PATTERN "*.pyo" EXCLUDE         # * any cache *
          PATTERN "oldnumeric" EXCLUDE    # ./oldnumeric
          PATTERN "doc" EXCLUDE           # ./doc
          PATTERN "tests" EXCLUDE         # ./tests
          PATTERN "f2py" EXCLUDE          # ./f2py - fortran/python interface code, not for blender.
          PATTERN "include" EXCLUDE       # include dirs all over, we won't use NumPy/CAPI
          PATTERN "*.h" EXCLUDE           # some includes are not in include dirs
          PATTERN "*.a" EXCLUDE           # ./core/lib/libnpymath.a - for linking, we don't need.
        )
        install(
          DIRECTORY ${PYTHON_NUMPY_PATH}/Cython
          DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
        install(
          FILES ${PYTHON_NUMPY_PATH}/cython.py
          DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
        )
        unset(_suffix)
      endif()

      if(WITH_USD)
        # Install to the same directory as the source, so debian-like
        # distributions are happy with their policy.
        set(_suffix "site-packages")
        if(0) # TODO: `PYTHON_USD_PATH` isn't defined anywhere.
          if(${PYTHON_USD_PATH} MATCHES "dist-packages")
            set(_suffix "dist-packages")
          endif()
        endif()
        install(
          DIRECTORY ${USD_LIBRARY_DIR}/python/
          DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
        unset(_suffix)
      endif()

      if(WITH_PYTHON_INSTALL_ZSTANDARD)
        # Install to the same directory as the source, so debian-like
        # distributions are happy with their policy.
        set(_suffix "site-packages")
        if(${PYTHON_ZSTANDARD_PATH} MATCHES "dist-packages")
          set(_suffix "dist-packages")
        endif()
        install(
          DIRECTORY ${PYTHON_ZSTANDARD_PATH}/zstandard
          DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
        unset(_suffix)
      endif()

      # Copy requests, we need to generalize site-packages.
      if(WITH_PYTHON_INSTALL_REQUESTS)
        set(_suffix "site-packages")
        if(${PYTHON_REQUESTS_PATH} MATCHES "dist-packages")
          set(_suffix "dist-packages")
        endif()
        install(
          DIRECTORY ${PYTHON_REQUESTS_PATH}/requests
          DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
        # On some platforms requests does have extra dependencies.
        #
        # Either `chardet` or `charset_normalizer` is used, depending on the version of Python.
        # The code below silently skips the one that's not available, so we can list both here.
        set(_requests_deps "certifi" "chardet" "charset_normalizer" "idna" "urllib3")
        foreach(_requests_dep ${_requests_deps})
          if(EXISTS ${PYTHON_REQUESTS_PATH}/${_requests_dep})
            install(
              DIRECTORY ${PYTHON_REQUESTS_PATH}/${_requests_dep}
              DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
              PATTERN "__pycache__" EXCLUDE           # * any cache *
              PATTERN "*.pyc" EXCLUDE                 # * any cache *
              PATTERN "*.pyo" EXCLUDE                 # * any cache *
            )
          endif()
        endforeach()
        if(EXISTS ${PYTHON_REQUESTS_PATH}/six.py)
          install(
            FILES ${PYTHON_REQUESTS_PATH}/six.py
            DESTINATION ${TARGETDIR_VER}/python/${_target_LIB}/python${PYTHON_VERSION}/${_suffix}
          )
        endif()
        unset(_requests_dep)
        unset(_requests_deps)
        unset(_suffix)
      endif()
      unset(_target_LIB)
    endif()

    if(WITH_INSTALL_PORTABLE)
      # The script uses the version of Python installed with Blender,
      # so it must only be inside installed if `WITH_PYTHON AND WITH_PYTHON_INSTALL`
      # are active.
      cmake_path(GET PYTHON_EXECUTABLE FILENAME PYTHON_EXECUTABLE_NAME_ONLY)
      configure_file(
        ${CMAKE_SOURCE_DIR}/release/freedesktop/scripts/blender-system-info.sh.in
        ${CMAKE_BINARY_DIR}/release/freedesktop/scripts/blender-system-info.sh
        @ONLY
      )
      unset(PYTHON_EXECUTABLE_NAME_ONLY)
      install(
        PROGRAMS ${CMAKE_BINARY_DIR}/release/freedesktop/scripts/blender-system-info.sh
        DESTINATION "."
      )
    endif()
  endif()

elseif(WIN32)
  if(WITH_WINDOWS_EXTERNAL_MANIFEST)
    install(
      FILES ${CMAKE_BINARY_DIR}/blender.exe.manifest
      DESTINATION "."
    )
    install(
      FILES ${CMAKE_BINARY_DIR}/blender.exe.manifest
      DESTINATION "."
      RENAME blender-launcher.exe.manifest
    )
  endif()
  windows_install_shared_manifest(
    FILES ${LIBDIR}/epoxy/bin/epoxy-0.dll
    ALL
  )

  if(WITH_VULKAN_BACKEND)
    windows_install_shared_manifest(
      FILES ${LIBDIR}/vulkan/bin/vulkan-1.dll
      ALL
    )
  endif()

  # 4.1 FFTW libs need to be installed, in 4.2 FFTW got turned into a static lib
  # and the files below no longer exist.
  if(EXISTS ${LIBDIR}/fftw3/lib/fftw3.dll)
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/fftw3/lib/fftw3.dll
        ${LIBDIR}/fftw3/lib/fftw3f.dll
      ALL
    )
  endif()
  if(MSVC_ASAN)
    # The ASAN DLL's can be found in the same directory as the compiler,
    # this is the easiest way to find these.
    string(
      REPLACE "cl.exe" "clang_rt.asan_dynamic-x86_64.dll"
      ASAN_DLL ${CMAKE_C_COMPILER})
    string(
      REPLACE "cl.exe" "clang_rt.asan_dbg_dynamic-x86_64.dll"
      ASAN_DEBUG_DLL ${CMAKE_C_COMPILER}
    )
    if(NOT EXISTS "${ASAN_DLL}")
      message(
        FATAL_ERROR
        "ASAN is enabled, but the ASAN runtime is not detected, "
        "this is an optional component during the MSVC install, please install it"
      )
    endif()
    windows_install_shared_manifest(
      FILES ${ASAN_DLL}
      RELEASE
    )
    windows_install_shared_manifest(
      FILES ${ASAN_DEBUG_DLL}
      DEBUG
    )
    unset(ASAN_DLL)
    unset(ASAN_DEBUG_DLL)
  endif()
  if(EXISTS ${LIBDIR}/openexr/bin/Iex.dll)
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/openexr/bin/Iex.dll
        ${LIBDIR}/openexr/bin/IlmThread.dll
        ${LIBDIR}/openexr/bin/OpenEXRCore.dll
        ${LIBDIR}/openexr/bin/OpenEXRUtil.dll
        ${LIBDIR}/openexr/bin/OpenEXR.dll
        ${LIBDIR}/imath/bin/imath.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/openexr/bin/Iex_d.dll
        ${LIBDIR}/openexr/bin/IlmThread_d.dll
        ${LIBDIR}/openexr/bin/OpenEXRCore_d.dll
        ${LIBDIR}/openexr/bin/OpenEXRUtil_d.dll
        ${LIBDIR}/openexr/bin/OpenEXR_d.dll
        ${LIBDIR}/imath/bin/imath_d.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/openimageio/bin/openimageio.dll)
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/openimageio/bin/openimageio.dll
        ${LIBDIR}/openimageio/bin/openimageio_util.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/openimageio/bin/openimageio_d.dll
        ${LIBDIR}/openimageio/bin/openimageio_util_d.dll
      DEBUG
    )
  endif()

  if(EXISTS ${LIBDIR}/gmp/lib/gmp-10.dll)
    set(GMP_DLL ${LIBDIR}/gmp/lib/gmp-10.dll)
  else()
    set(GMP_DLL ${LIBDIR}/gmp/lib/libgmp-10.dll)
  endif()

  windows_install_shared_manifest(
    FILES ${GMP_DLL}
    ALL
  )
  unset(GMP_DLL)

  windows_install_shared_manifest(
    FILES ${LIBDIR}/gmp/lib/libgmpxx.dll
    RELEASE
  )
  windows_install_shared_manifest(
    FILES ${LIBDIR}/gmp/lib/libgmpxx_d.dll
    DEBUG
  )

  if(WITH_WINDOWS_RELEASE_PDB)
    if(MSVC_CLANG AND WITH_WINDOWS_RELEASE_STRIPPED_PDB)
      # clang-cl doesn't support stripped pdbs yet, it takes the /PDBSTRIPPED argument
      # without errors, but will just proceed to not do anything with it. So for now
      # just call pdbcopy manually to create the stripped pdb.
      if(CMAKE_SYSTEM_PROCESSOR STREQUAL "ARM64")
        set(SDK_SEARCH_DIR $ENV{WindowsSdkDir}/Debuggers/arm64)
      else()
        set(SDK_SEARCH_DIR $ENV{WindowsSdkDir}/Debuggers/x64)
      endif()
      find_program(PDBCOPY_EXECUTABLE
        NAMES
          pdbcopy
        HINTS
          ${SDK_SEARCH_DIR}
      )
      if(PDBCOPY_EXECUTABLE)
        add_custom_command(
          TARGET blender POST_BUILD
          COMMAND
            ${CMAKE_COMMAND} -E
            rm -f ${CMAKE_CURRENT_BINARY_DIR}/${CMAKE_BUILD_TYPE}/blender_public.pdb
          COMMAND
            ${PDBCOPY_EXECUTABLE} $<TARGET_PDB_FILE:blender>
            ${CMAKE_CURRENT_BINARY_DIR}/${CMAKE_BUILD_TYPE}/blender_public.pdb -p
          COMMENT "Stripping PDB file..."
        )
      else()
        message(WARNING "pdbcopy not found in ${SDK_SEARCH_DIR}. PDB stripping will be skipped.")
        set(WITH_WINDOWS_RELEASE_STRIPPED_PDB off)
      endif()
    endif()

    if(WITH_WINDOWS_RELEASE_STRIPPED_PDB)
      # Icky hack for older CMAKE from https://stackoverflow.com/a/21198501
      # `$<CONFIG>` will work in newer CMAKE but the version currently (3.12)
      # on the build-bot does not support this endeavor.
      install(
        FILES ${CMAKE_CURRENT_BINARY_DIR}/\${CMAKE_INSTALL_CONFIG_NAME}/blender_public.pdb
        DESTINATION "."
        RENAME blender.pdb
        CONFIGURATIONS Release
      )
    else()
      install(
        FILES $<TARGET_PDB_FILE:blender>
        DESTINATION "."
        RENAME blender.pdb
        CONFIGURATIONS Release
      )
    endif()
  endif()

  windows_install_shared_manifest(
    FILES ${LIBDIR}/openvdb/bin/openvdb.dll
    RELEASE
  )
  windows_install_shared_manifest(
    FILES ${LIBDIR}/openvdb/bin/openvdb_d.dll
    DEBUG
  )

  windows_install_shared_manifest(
    FILES
      ${LIBDIR}/materialx/bin/MaterialXCore.dll
      ${LIBDIR}/materialx/bin/MaterialXFormat.dll
      ${LIBDIR}/materialx/bin/MaterialXGenGlsl.dll
      ${LIBDIR}/materialx/bin/MaterialXGenMdl.dll
      ${LIBDIR}/materialx/bin/MaterialXGenOsl.dll
      ${LIBDIR}/materialx/bin/MaterialXGenShader.dll
    RELEASE
  )
  if(EXISTS ${LIBDIR}/materialx/bin/MaterialXRender.dll) # 3.6+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/materialx/bin/MaterialXRender.dll
        ${LIBDIR}/materialx/bin/MaterialXRenderGlsl.dll
        ${LIBDIR}/materialx/bin/MaterialXRenderHw.dll
        ${LIBDIR}/materialx/bin/MaterialXRenderOsl.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/materialx/bin/MaterialXRender_d.dll
        ${LIBDIR}/materialx/bin/MaterialXRenderGlsl_d.dll
        ${LIBDIR}/materialx/bin/MaterialXRenderHw_d.dll
        ${LIBDIR}/materialx/bin/MaterialXRenderOsl_d.dll
      DEBUG
    )
  endif()
  if(EXISTS ${LIBDIR}/materialx/bin/MaterialXGenMsl.dll) # 4.1+
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/materialx/bin/MaterialXGenMsl.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/materialx/bin/MaterialXGenMsl_d.dll
      DEBUG
    )
  endif()
  windows_install_shared_manifest(
    FILES
      ${LIBDIR}/materialx/bin/MaterialXCore_d.dll
      ${LIBDIR}/materialx/bin/MaterialXFormat_d.dll
      ${LIBDIR}/materialx/bin/MaterialXGenGlsl_d.dll
      ${LIBDIR}/materialx/bin/MaterialXGenMdl_d.dll
      ${LIBDIR}/materialx/bin/MaterialXGenOsl_d.dll
      ${LIBDIR}/materialx/bin/MaterialXGenShader_d.dll
    DEBUG
  )

  if(WITH_PYTHON)
    string(REPLACE "." "" _PYTHON_VERSION_NO_DOTS ${PYTHON_VERSION})

    if(NOT WITH_PYTHON_MODULE)
      if(NOT CMAKE_C_COMPILER_ID STREQUAL "GNU")
        install(
          FILES
            ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python${_PYTHON_VERSION_NO_DOTS}.dll
            ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python3.dll
          DESTINATION ${TARGETDIR_EXE}
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        )

        install(
          FILES
            ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python${_PYTHON_VERSION_NO_DOTS}_d.dll
            ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python3_d.dll
          DESTINATION ${TARGETDIR_EXE}
          CONFIGURATIONS Debug
        )
      endif()
    endif()

    # VFX libs are bundled with both Blender executable and Python module.
    if(WITH_PYTHON_INSTALL OR WITH_PYTHON_MODULE)
      # NOTE: as far as python is concerned `RelWithDebInfo`
      # is not debug since its without debug flags.

      install(DIRECTORY DESTINATION ${TARGETDIR_VER}/python)
      install(DIRECTORY DESTINATION ${TARGETDIR_VER}/python/lib)

      install(
        DIRECTORY ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/lib
        DESTINATION ${BLENDER_VERSION}/python/
        CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        PATTERN "*_d.*" EXCLUDE                 # * debug libraries *
        PATTERN "__pycache__" EXCLUDE           # * any cache *
        PATTERN "*.pyc" EXCLUDE                 # * any cache *
        PATTERN "*.pyo" EXCLUDE                 # * any cache *
      )

      install(
        DIRECTORY ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/lib
        DESTINATION ${BLENDER_VERSION}/python/
        CONFIGURATIONS Debug
        PATTERN "__pycache__" EXCLUDE           # * any cache *
        PATTERN "*.pyc" EXCLUDE                 # * any cache *
        PATTERN "*.pyo" EXCLUDE                 # * any cache *
      )

      install(
        DIRECTORY ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/DLLs
        DESTINATION ${BLENDER_VERSION}/python
        CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        PATTERN "*.pdb" EXCLUDE
        PATTERN "*_d.*" EXCLUDE
      )

      install(
        DIRECTORY ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/DLLs
        DESTINATION ${BLENDER_VERSION}/python
        CONFIGURATIONS Debug
      )

      install(
        FILES
          ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python${_PYTHON_VERSION_NO_DOTS}.dll
          ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python3.dll
          ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python.exe
        DESTINATION ${BLENDER_VERSION}/python/bin
        CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
      )
      install(
        FILES
          ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python${_PYTHON_VERSION_NO_DOTS}_d.dll
          ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python3_d.dll
          ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/bin/python_d.exe
        DESTINATION ${BLENDER_VERSION}/python/bin
        CONFIGURATIONS Debug
      )

      # This will only exist for 3.5+.
      if(EXISTS ${LIBDIR}/openimageio/lib/python${PYTHON_VERSION}/site-packages)
        install(
          DIRECTORY ${LIBDIR}/openimageio/lib/python${PYTHON_VERSION}/site-packages/
          DESTINATION ${TARGETDIR_SITE_PACKAGES}/
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
      endif()
      if(EXISTS ${LIBDIR}/openimageio/lib/python${PYTHON_VERSION}_debug/site-packages)
        install(
          DIRECTORY ${LIBDIR}/openimageio/lib/python${PYTHON_VERSION}_debug/site-packages/
          DESTINATION ${TARGETDIR_SITE_PACKAGES}/
          CONFIGURATIONS Debug
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
      endif()
      if(CMAKE_SYSTEM_PROCESSOR STREQUAL "ARM64")
        set(_openexr_arch arm64)
      else()
        set(_openexr_arch amd64)
      endif()
      install(
        FILES
          ${LIBDIR}/openexr/python/openEXR/OpenEXR.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openexr_arch}.pyd
          ${LIBDIR}/openexr/python/openEXR/Imath.py
        DESTINATION ${TARGETDIR_SITE_PACKAGES}
        CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
      )
      install(
        FILES
          ${LIBDIR}/openexr/python/openEXR/OpenEXR_d.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openexr_arch}.pyd
          ${LIBDIR}/openexr/python/openEXR/Imath.py
        DESTINATION ${TARGETDIR_SITE_PACKAGES}
        CONFIGURATIONS Debug
      )
      install(
        DIRECTORY ${LIBDIR}/opentimelineio/python/opentimelineio/
        DESTINATION ${TARGETDIR_SITE_PACKAGES}/opentimelineio/
        CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        PATTERN "__pycache__" EXCLUDE           # * any cache *
        PATTERN "*.pyc" EXCLUDE                 # * any cache *
        PATTERN "*.pyo" EXCLUDE                 # * any cache *
        PATTERN "*_d.cp*" EXCLUDE                # * do not install debug libs *
      )
      install(
        DIRECTORY ${LIBDIR}/opentimelineio/python/opentimelineio/
        DESTINATION ${TARGETDIR_SITE_PACKAGES}/opentimelineio/
        CONFIGURATIONS Debug
        PATTERN "__pycache__" EXCLUDE           # * any cache *
        PATTERN "*.pyc" EXCLUDE                 # * any cache *
        PATTERN "*.pyo" EXCLUDE                 # * any cache *
      )
      install(
        DIRECTORY ${LIBDIR}/usd/lib/site-packages/
        DESTINATION ${TARGETDIR_SITE_PACKAGES}/
        CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        PATTERN "__pycache__" EXCLUDE           # * any cache *
        PATTERN "*.pyc" EXCLUDE                 # * any cache *
        PATTERN "*.pyo" EXCLUDE                 # * any cache *
      )

      install(
        DIRECTORY ${LIBDIR}/usd/lib/debug/site-packages/
        DESTINATION ${TARGETDIR_SITE_PACKAGES}/
        CONFIGURATIONS Debug
        PATTERN "__pycache__" EXCLUDE           # * any cache *
        PATTERN "*.pyc" EXCLUDE                 # * any cache *
        PATTERN "*.pyo" EXCLUDE                 # * any cache *
      )

      # This will not exist for 3.4 and earlier `./lib` directories
      # to ease the transition, support both 3.4 and 3.5 `./lib` directories.
      if(EXISTS ${LIBDIR}/openvdb/python/pyopenvdb_d.pyd)
        install(
          FILES ${LIBDIR}/openvdb/python/pyopenvdb_d.pyd
          DESTINATION ${TARGETDIR_SITE_PACKAGES}
          CONFIGURATIONS Debug
        )
        install(
          FILES ${LIBDIR}/openvdb/python/pyopenvdb.pyd
          DESTINATION ${TARGETDIR_SITE_PACKAGES}
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        )
      endif()

      # This will exist for 4.1 `./lib` directories.
      if(CMAKE_SYSTEM_PROCESSOR STREQUAL "ARM64")
        set(_openvdb_arch arm64)
      else()
        set(_openvdb_arch amd64)
      endif()

      # 4.3
      if(EXISTS ${LIBDIR}/openvdb/python/pyopenvdb_d.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openvdb_arch}.pyd)
        install(
          FILES ${LIBDIR}/openvdb/python/pyopenvdb_d.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openvdb_arch}.pyd
          DESTINATION ${TARGETDIR_SITE_PACKAGES}
          CONFIGURATIONS Debug
        )
        install(
          FILES ${LIBDIR}/openvdb/python/pyopenvdb.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openvdb_arch}.pyd
          DESTINATION ${TARGETDIR_SITE_PACKAGES}
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        )
      endif()
      # 4.4
      if(EXISTS ${LIBDIR}/openvdb/python/openvdb_d.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openvdb_arch}.pyd)
        install(
          FILES ${LIBDIR}/openvdb/python/openvdb_d.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openvdb_arch}.pyd
          DESTINATION ${TARGETDIR_SITE_PACKAGES}
          CONFIGURATIONS Debug
        )
        install(
          FILES ${LIBDIR}/openvdb/python/openvdb.cp${_PYTHON_VERSION_NO_DOTS}-win_${_openvdb_arch}.pyd
          DESTINATION ${TARGETDIR_SITE_PACKAGES}
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        )
      endif()
      # MaterialX python bindings.
      # Check they exist so building against non `LIBDIR` Python works as expected.
      if(EXISTS ${LIBDIR}/materialx/python/Release/MaterialX)
        install(
          DIRECTORY ${LIBDIR}/materialx/python/Release/MaterialX
          DESTINATION ${TARGETDIR_SITE_PACKAGES}/
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
      endif()
      if(EXISTS ${LIBDIR}/materialx/python/Debug/MaterialX)
        install(
          DIRECTORY ${LIBDIR}/materialx/python/Debug/MaterialX
          DESTINATION ${TARGETDIR_SITE_PACKAGES}/
          CONFIGURATIONS Debug
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
      endif()
      # OpenEXR python bindings.
      # Check they exist so building against non `LIBDIR` Python works as expected.
      if(EXISTS ${LIBDIR}/openexr/python/Release/OpenEXR)
        install(
          DIRECTORY ${LIBDIR}/openexr/python/Release/OpenEXR
          DESTINATION ${TARGETDIR_SITE_PACKAGES}/
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
      endif()
      if(EXISTS ${LIBDIR}/openexr/python/Debug/OpenEXR)
        install(
          DIRECTORY ${LIBDIR}/openexr/python/Debug/OpenEXR
          DESTINATION ${TARGETDIR_SITE_PACKAGES}/
          CONFIGURATIONS Debug
          PATTERN "__pycache__" EXCLUDE           # * any cache *
          PATTERN "*.pyc" EXCLUDE                 # * any cache *
          PATTERN "*.pyo" EXCLUDE                 # * any cache *
        )
      endif()
    endif()

    if(WITH_PYTHON_INSTALL)
      if(WINDOWS_PYTHON_DEBUG)
        install(
          FILES
            ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/libs/python${_PYTHON_VERSION_NO_DOTS}.pdb
          DESTINATION "."
          CONFIGURATIONS Release;RelWithDebInfo;MinSizeRel
        )

        install(
          FILES
            ${LIBDIR}/python/${_PYTHON_VERSION_NO_DOTS}/libs/python${_PYTHON_VERSION_NO_DOTS}_d.pdb
          DESTINATION "."
          CONFIGURATIONS Debug
        )
      endif()
    endif()

  endif()

  # Filenames change slightly between FFMPEG versions check both 6.0 and fallback to 5.0
  # to ease the transition between versions.
  if(EXISTS "${LIBDIR}/ffmpeg/lib/avfilter-10.dll")
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ffmpeg/lib/avfilter-10.dll
      ALL
    )
  endif()
  if(EXISTS "${LIBDIR}/ffmpeg/lib/avcodec-62.dll")
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ffmpeg/lib/avcodec-62.dll
        ${LIBDIR}/ffmpeg/lib/avformat-62.dll
        ${LIBDIR}/ffmpeg/lib/avdevice-62.dll
        ${LIBDIR}/ffmpeg/lib/avutil-60.dll
        ${LIBDIR}/ffmpeg/lib/swscale-9.dll
        ${LIBDIR}/ffmpeg/lib/swresample-6.dll
        ${LIBDIR}/ffmpeg/lib/avfilter-11.dll
      ALL
    )
  elseif(EXISTS "${LIBDIR}/ffmpeg/lib/avcodec-61.dll")
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ffmpeg/lib/avcodec-61.dll
        ${LIBDIR}/ffmpeg/lib/avformat-61.dll
        ${LIBDIR}/ffmpeg/lib/avdevice-61.dll
        ${LIBDIR}/ffmpeg/lib/avutil-59.dll
        ${LIBDIR}/ffmpeg/lib/swscale-8.dll
        ${LIBDIR}/ffmpeg/lib/swresample-5.dll
      ALL
    )
  elseif(EXISTS "${LIBDIR}/ffmpeg/lib/avcodec-60.dll")
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ffmpeg/lib/avcodec-60.dll
        ${LIBDIR}/ffmpeg/lib/avformat-60.dll
        ${LIBDIR}/ffmpeg/lib/avdevice-60.dll
        ${LIBDIR}/ffmpeg/lib/avutil-58.dll
        ${LIBDIR}/ffmpeg/lib/swscale-7.dll
        ${LIBDIR}/ffmpeg/lib/swresample-4.dll
      ALL
    )
  else()
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/ffmpeg/lib/avcodec-59.dll
        ${LIBDIR}/ffmpeg/lib/avformat-59.dll
        ${LIBDIR}/ffmpeg/lib/avdevice-59.dll
        ${LIBDIR}/ffmpeg/lib/avutil-57.dll
        ${LIBDIR}/ffmpeg/lib/swscale-6.dll
        ${LIBDIR}/ffmpeg/lib/swresample-4.dll
      ALL
    )
  endif()
  if(EXISTS ${LIBDIR}/tbb/bin/tbb12.dll) # 4.4
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/tbb/bin/tbb12.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/tbb/bin/tbb12_debug.dll
      DEBUG
    )
  else()
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/tbb/bin/tbb.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/tbb/bin/tbb_debug.dll
      DEBUG
    )
  endif()
  if(WITH_TBB_MALLOC_PROXY)
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/tbb/bin/tbbmalloc.dll
        ${LIBDIR}/tbb/bin/tbbmalloc_proxy.dll
      RELEASE
    )
    windows_install_shared_manifest(
      FILES
        ${LIBDIR}/tbb/bin/tbbmalloc_debug.dll
        ${LIBDIR}/tbb/bin/tbbmalloc_proxy_debug.dll
      DEBUG
    )
    list(APPEND LIB ${TBB_MALLOC_LIBRARIES})
  endif()

  if(EXISTS ${LIBDIR}/sndfile/lib/sndfile.dll)
    set(SNDFILE_DLL ${LIBDIR}/sndfile/lib/sndfile.dll)
  else()
    set(SNDFILE_DLL ${LIBDIR}/sndfile/lib/libsndfile-1.dll)
  endif()

  windows_install_shared_manifest(
    FILES ${SNDFILE_DLL}
    ALL
  )
  unset(SNDFILE_DLL)

  windows_install_shared_manifest(
    FILES ${LIBDIR}/shaderc/bin/shaderc_shared.dll
    ALL
  )

  windows_install_shared_manifest(
    FILES ${LIBDIR}/meshoptimizer/bin/meshoptimizer.dll
    RELEASE
  )
  windows_install_shared_manifest(
    FILES ${LIBDIR}/meshoptimizer/bin/meshoptimizer_d.dll
    DEBUG
  )

  windows_install_shared_manifest(
    FILES ${LIBDIR}/draco/bin/draco.dll
    RELEASE
  )
  windows_install_shared_manifest(
    FILES ${LIBDIR}/draco/bin/draco_d.dll
    DEBUG
  )

  windows_install_shared_manifest(
    FILES ${LIBDIR}/ktx/bin/ktx.dll
    ALL
  )

  windows_install_shared_manifest(
    FILES
      ${LIBDIR}/openal/lib/OpenAL32.dll
    ALL
  )

  windows_install_shared_manifest(
    FILES ${LIBDIR}/sdl/bin/SDL3.dll
    ALL
  )

  if(WITH_SYSTEM_AUDASPACE)
    install(
      FILES
        ${LIBDIR}/audaspace/lib/audaspace.dll
        ${LIBDIR}/audaspace/lib/audaspace-c.dll
        ${LIBDIR}/audaspace/lib/audaspace-py.dll
      DESTINATION "."
    )
  endif()


  if(NOT WITH_PYTHON_MODULE)
    cmake_path(GET PYTHON_EXECUTABLE FILENAME PYTHON_EXECUTABLE_NAME_ONLY)
    # Configure then generate file. Note that this copies the literal generator
    # for the Python executable name. So the file needs to be generated afterwards
    # to get the correct name.
    configure_file(
      ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_system_info.cmd.in
      ${CMAKE_BINARY_DIR}/release/windows/batch/blender_system_info.with_vars.cmd.in
      @ONLY
    )
    unset(PYTHON_EXECUTABLE_NAME_ONLY)
    # Replace Python executable generator with actual executable name.
    file(GENERATE
      OUTPUT ${CMAKE_BINARY_DIR}/release/windows/batch/blender_system_info_$<CONFIG>.cmd
      INPUT ${CMAKE_BINARY_DIR}/release/windows/batch/blender_system_info.with_vars.cmd.in
    )
    install(
      FILES
      ${CMAKE_BINARY_DIR}/release/windows/batch/blender_system_info_$<CONFIG>.cmd
      DESTINATION ${TARGETDIR_EXE}
      RENAME blender_system_info.cmd
    )
    if(WITH_CYCLES)
      install(
        FILES
          ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_debug_cycles.cmd
        DESTINATION ${TARGETDIR_EXE}
      )
    endif()
    install(
      FILES
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_debug_gpu.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_debug_gpu_glitchworkaround.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_debug_log.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_factory_startup.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_factory_startup_opengl.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_factory_startup_vulkan.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_startup_opengl.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_startup_vulkan.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/blender_oculus.cmd
        ${CMAKE_SOURCE_DIR}/release/windows/batch/oculus.json
      DESTINATION ${TARGETDIR_EXE}
    )
  endif()

  if(WITH_BLENDER_THUMBNAILER)
    install(
      TARGETS BlendThumb
      DESTINATION "."
    )
  endif()

  if(WITH_PYTHON_MODULE AND TARGETDIR_BPY)
    install(
      TARGETS blender
      LIBRARY DESTINATION ${TARGETDIR_BPY}
    )
  endif()

  if(PLATFORM_BUNDLED_LIBRARIES)
    windows_process_platform_bundled_libraries("${PLATFORM_BUNDLED_LIBRARIES}")
  endif()
elseif(APPLE)
  if(NOT WITH_PYTHON_MODULE)
    # Uppercase name for app bundle.
    set_target_properties(blender PROPERTIES OUTPUT_NAME Blender)
  endif()

  # Setup `Info.plist`.
  execute_process(
    COMMAND date "+%Y-%m-%d"
    OUTPUT_VARIABLE BLENDER_DATE
    OUTPUT_STRIP_TRAILING_WHITESPACE
  )


  if(WITH_APPLE_CROSSPLATFORM)
    MESSAGE(STATUS "-- CONFIGURING IOS PLIST -- ")
    if(APPLE_TARGET_VISIONOS)
      # A visionOS app: its own windows and icon, without the iPad's orientations and background
      # processing.
      set(IOS_INFO_PLIST ${CMAKE_SOURCE_DIR}/release/visionos/Info.plist)
    else()
      set(IOS_INFO_PLIST ${OSX_APP_SOURCEDIR}/Info.plist)
    endif()
    set_target_properties(blender PROPERTIES
      MACOSX_BUNDLE_INFO_PLIST ${IOS_INFO_PLIST}
      MACOSX_BUNDLE_SHORT_VERSION_STRING "${IOS_APP_SHORT_VERSION}"
      MACOSX_BUNDLE_LONG_VERSION_STRING "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH} ${BLENDER_DATE}"
    )
    if(NOT APPLE_TARGET_VISIONOS)
      # `Info.plist` is written when CMake configures, which a build does not repeat for a new
      # commit: name the commit the app is actually built from.
      add_custom_command(
        TARGET blender
        POST_BUILD
        COMMAND
          /bin/sh -c
          "commit=$(git -C \"${CMAKE_SOURCE_DIR}\" rev-parse HEAD 2>/dev/null) && /usr/libexec/PlistBuddy -c \"Set :SatsumaSourceCommit $commit\" \"$<TARGET_BUNDLE_DIR:blender>/Info.plist\""
        COMMENT "Writing the source commit into Info.plist"
        VERBATIM
      )
    endif()

    set(IOS_ICON_MANIFEST ${CMAKE_SOURCE_DIR}/release/ios/blender_icons.json)
    set(IOS_ICON_EXPORTER ${CMAKE_SOURCE_DIR}/release/ios/export_icons.py)
    set(IOS_ICON_CATALOG ${CMAKE_CURRENT_BINARY_DIR}/BlenderIcons.xcassets)
    file(GLOB IOS_ICON_SOURCES CONFIGURE_DEPENDS
      ${CMAKE_SOURCE_DIR}/release/datafiles/icons_svg/*.svg
      ${CMAKE_SOURCE_DIR}/release/datafiles/icons/*.dat
    )
    # Icon classes and the theme colors Blender paints them with.
    list(APPEND IOS_ICON_SOURCES
      ${CMAKE_SOURCE_DIR}/source/blender/editors/include/UI_icons.hh
      ${CMAKE_SOURCE_DIR}/release/datafiles/userdef/userdef_default_theme.c
      ${CMAKE_SOURCE_DIR}/scripts/presets/interface_theme/Blender_Light.xml
    )
    set_property(TARGET blender APPEND PROPERTY LINK_DEPENDS
      ${IOS_ICON_MANIFEST} ${IOS_ICON_EXPORTER} ${IOS_ICON_SOURCES}
    )
    target_sources(blender PRIVATE ${IOS_ICON_MANIFEST})
    set(allresources ${storyboards} ${IOS_ICON_MANIFEST} ${IOS_LAUNCHER_RESOURCES} ${IOS_LAUNCHER_METAL})
    if(NOT APPLE_TARGET_VISIONOS)
      # The privacy manifest, at the app's root (ROUND5 8D). Checked against the built app by
      # `release/ios/required_reason_apis.py`.
      list(APPEND allresources ${CMAKE_SOURCE_DIR}/release/ios/PrivacyInfo.xcprivacy)
      target_sources(blender PRIVATE ${CMAKE_SOURCE_DIR}/release/ios/PrivacyInfo.xcprivacy)
    endif()
    set_target_properties(blender PROPERTIES RESOURCE "${allresources}")

    add_custom_command(
      TARGET blender
      POST_BUILD
      COMMAND ${PYTHON_EXECUTABLE} ${IOS_ICON_EXPORTER}
        --manifest ${IOS_ICON_MANIFEST}
        --source ${CMAKE_SOURCE_DIR}/release/datafiles
        --output ${IOS_ICON_CATALOG}
      COMMAND
        /bin/sh -c
        "platform=\"\${PLATFORM_NAME:-iphoneos}\"; xcrun actool --compile \"$<TARGET_BUNDLE_DIR:blender>\" --platform \"$platform\" --minimum-deployment-target \"${CMAKE_OSX_DEPLOYMENT_TARGET}\" --app-icon ${IOS_APP_ICON_NAME} --accent-color AccentColor \"${IOS_APP_ICON}\" \"${IOS_ICON_CATALOG}\" --output-partial-info-plist \"$<TARGET_BUNDLE_DIR:blender>/assetcatalog_generated_info.plist\""
      COMMENT "Exporting Blender template icons and compiling iOS assets"
      VERBATIM
    )

    if(CMAKE_GENERATOR MATCHES "Xcode")
      add_custom_command(
        TARGET blender
        POST_BUILD
        COMMAND
          ${CMAKE_COMMAND}
          -DBUILD_TYPE=$<CONFIG>
          -P ${CMAKE_BINARY_DIR}/cmake_install.cmake
        COMMENT "Installing Blender iOS runtime assets into app bundle"
        VERBATIM
      )
    endif()

    # Xcode Archiving support (Testflight, App Store, etc...)
    # This includes the Blender.app in the archive, and targets the local app dir (/Applications) as an install
    # destination for archiving to pick-up the bundle.
    set_target_properties(blender PROPERTIES
      XCODE_ATTRIBUTE_SKIP_INSTALL "NO"
      XCODE_ATTRIBUTE_INSTALL_PATH "$(LOCAL_APPS_DIR)"
      XCODE_ATTRIBUTE_DEAD_CODE_STRIPPING "NO"
    )

  else()
    set_target_properties(blender PROPERTIES
      MACOSX_BUNDLE_INFO_PLIST ${OSX_APP_SOURCEDIR}/Contents/Info.plist
      MACOSX_BUNDLE_SHORT_VERSION_STRING "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH}"
      MACOSX_BUNDLE_LONG_VERSION_STRING "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH} ${BLENDER_DATE}"
    )

  # Xcode Archiving support for distributing the application (Testflight, App Store Connect, etc...)
  set_target_properties(blender PROPERTIES
    XCODE_ATTRIBUTE_SKIP_INSTALL "NO"
    XCODE_ATTRIBUTE_INSTALL_PATH "$(LOCAL_APPS_DIR)"
  )

    if(WITH_BLENDER_THUMBNAILER)
      set(OSX_THUMBNAILER_SOURCEDIR ${OSX_APP_SOURCEDIR}/Contents/PlugIns/blender-thumbnailer.appex)
      set_target_properties(blender-thumbnailer PROPERTIES
        BUNDLE_EXTENSION appex
        MACOSX_BUNDLE_INFO_PLIST ${OSX_THUMBNAILER_SOURCEDIR}/Contents/Info.plist
        MACOSX_BUNDLE_SHORT_VERSION_STRING "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH}"
        MACOSX_BUNDLE_LONG_VERSION_STRING "${BLENDER_VERSION}.${BLENDER_VERSION_PATCH} ${BLENDER_DATE}"
      )
    endif()
  endif()


  # Gather the date in finder-style.
  execute_process(
    COMMAND date "+%m/%d/%Y/%H:%M"
    OUTPUT_VARIABLE SETFILE_DATE
    OUTPUT_STRIP_TRAILING_WHITESPACE
  )

  # Give the bundle actual creation/modification date.
  #
  # Note that the directory might not yet exist, which happens when CMAKE is first run.
  if(NOT EXISTS ${EXECUTABLE_OUTPUT_PATH}/Blender.app)
    file(MAKE_DIRECTORY ${EXECUTABLE_OUTPUT_PATH}/Blender.app)
  endif()
  execute_process(
    COMMAND SetFile -d ${SETFILE_DATE} -m ${SETFILE_DATE} ${EXECUTABLE_OUTPUT_PATH}/Blender.app
  )

  set(BLENDER_BIN "bin/blender")
  install(
    TARGETS blender
    DESTINATION "."
  )

  if(WITH_APPLE_CROSSPLATFORM)
    install(
      FILES ${OSX_APP_SOURCEDIR}/PkgInfo
      DESTINATION "./Blender.app/"
    )

    install_dir(
      ${OSX_APP_SOURCEDIR}/Assets
     "./Blender.app/"
    )
    #IOS_FIXME: This makes no sense but need for now to prevent build breaks
    if(WITH_BLENDER_THUMBNAILER)
      install(
        TARGETS blender-thumbnailer
        DESTINATION "./Blender.app/"
      )
    endif()
  else()
    install(
      FILES ${OSX_APP_SOURCEDIR}/Contents/PkgInfo
      DESTINATION "Blender.app/Contents"
    )

    install_dir(
      ${OSX_APP_SOURCEDIR}/Contents/Resources
      "Blender.app/Contents"
    )

    if(WITH_BLENDER_THUMBNAILER)
      install(
        TARGETS blender-thumbnailer
        DESTINATION "./Blender.app/Contents/PlugIns"
      )
    endif()
  endif()

  if(WITH_VULKAN_BACKEND)
    install(
      FILES ${VULKAN_LIBRARY}
      DESTINATION ${TARGETDIR_LIB}
    )
  endif()

  # Python.
  if(WITH_PYTHON AND NOT WITH_PYTHON_MODULE AND NOT WITH_PYTHON_FRAMEWORK)
    # Copy the python libraries into the install directory.
    install_dir(
      ${PYTHON_LIBPATH}/python${PYTHON_VERSION}
      ${TARGETDIR_VER}/python/lib
    )

    # On iOS this is the macOS build interpreter, not a runnable device helper.
    if(NOT WITH_APPLE_CROSSPLATFORM)
      install(
        PROGRAMS ${PYTHON_EXECUTABLE}
        DESTINATION ${TARGETDIR_VER}/python/bin
      )
    endif()

    # Needed for `distutils/pip`.
    # Get the last part of the include dir, will be `python{version}{abiflag}`.
    cmake_path(GET PYTHON_INCLUDE_DIR FILENAME _py_inc_suffix)
    install(
      FILES ${PYTHON_INCLUDE_DIR}/pyconfig.h
      DESTINATION ${TARGETDIR_VER}/python/include/${_py_inc_suffix}
    )
    unset(_py_inc_suffix)
  endif()

  if(WITH_APPLE_CROSSPLATFORM AND WITH_OPENIMAGEDENOISE AND TARGETDIR_LIB)
    # OpenImageDenoise loads its device modules by unversioned name (see `oidn.diff`), which the
    # iOS libraries only provide with their version. Without it, denoising has no device at all.
    file(GLOB _oidn_modules "${LIBDIR}/openimagedenoise/lib/libOpenImageDenoise_device_*.*.dylib")
    foreach(_oidn_module ${_oidn_modules})
      get_filename_component(_oidn_module_name ${_oidn_module} NAME)
      string(REGEX REPLACE "(\\.[0-9]+)+\\.dylib$" ".dylib" _oidn_module_link ${_oidn_module_name})
      # Made here too: on a first install the libraries may not have been copied in yet.
      install(CODE "
        file(MAKE_DIRECTORY \${CMAKE_INSTALL_PREFIX}/${TARGETDIR_LIB})
        file(CREATE_LINK ${_oidn_module_name}
             \${CMAKE_INSTALL_PREFIX}/${TARGETDIR_LIB}/${_oidn_module_link} SYMBOLIC)")
    endforeach()
    unset(_oidn_modules)
    unset(_oidn_module)
    unset(_oidn_module_name)
    unset(_oidn_module_link)
  endif()

  if(WITH_APPLE_CROSSPLATFORM AND WITH_PYTHON)
    # Python extension modules are built with the macOS ABI tag, which the iOS interpreter does
    # not look for. Use its own tag so they import (distribution builds use `.fwork` markers).
    install(CODE "
      file(GLOB_RECURSE _extension_modules
           \${CMAKE_INSTALL_PREFIX}/${TARGETDIR_VER}/python/*.cpython-${PYTHON_VERSION_NO_DOTS}-darwin.so)
      foreach(_module \${_extension_modules})
        string(REPLACE \"-darwin.so\" \"-arm64-iphoneos.so\" _renamed \${_module})
        file(RENAME \${_module} \${_renamed})
      endforeach()")
  endif()

  if(PLATFORM_BUNDLED_LIBRARIES AND TARGETDIR_LIB)
    install(
      FILES ${PLATFORM_BUNDLED_LIBRARIES}
      DESTINATION ${TARGETDIR_LIB}
    )
    if(WITH_APPLE_CROSSPLATFORM)
      # Use the identity selected by Xcode for the app, resolved at install time rather
      # than configure time. Picking an arbitrary keychain identity can sign libraries
      # with a different team, which iOS refuses to load.
      install(CODE "
        set(_codesign_identity \"\$ENV{EXPANDED_CODE_SIGN_IDENTITY}\")
        if(_codesign_identity STREQUAL \"\")
          message(FATAL_ERROR
            \"Signing bundled libraries requires Xcode's EXPANDED_CODE_SIGN_IDENTITY. \"
            \"Build from Xcode, or provide the app's signing identity in that environment variable.\")
        endif()

        file(GLOB _signing_libraries
          \"\${CMAKE_INSTALL_PREFIX}/${TARGETDIR_LIB}/*.*\"
          \"\${CMAKE_INSTALL_PREFIX}/${TARGETDIR_VER}/python/bin/*.*\"
        )
        file(GLOB_RECURSE _signing_python_modules
          \"\${CMAKE_INSTALL_PREFIX}/${TARGETDIR_VER}/python/lib/python${PYTHON_VERSION}/site-packages/numpy/*.so\"
        )
        list(APPEND _signing_libraries \${_signing_python_modules})
        foreach(_library IN LISTS _signing_libraries)
          message(STATUS \"Signing \${_library} with signing identity: '\${_codesign_identity}'\")
          execute_process(
            COMMAND codesign -s \"\${_codesign_identity}\" --options runtime -f \"\${_library}\"
            RESULT_VARIABLE _codesign_result
            ERROR_VARIABLE _codesign_error
          )
          if(NOT _codesign_result STREQUAL \"0\")
            message(FATAL_ERROR \"Failed to sign \${_library}: \${_codesign_result}\\n\${_codesign_error}\")
          endif()
        endforeach()
        unset(_codesign_identity)
        unset(_codesign_result)
        unset(_codesign_error)
        unset(_signing_libraries)
        unset(_signing_python_modules)
        unset(_library)
      ")
    endif()
  endif()

  if(WITH_PYTHON_MODULE AND TARGETDIR_BPY)
    install(
      TARGETS blender
      LIBRARY DESTINATION ${TARGETDIR_BPY}
    )
  endif()

  if(NOT WITH_PYTHON_MODULE AND WITH_PYTHON AND WITH_PYTHON_INSTALL)
    cmake_path(GET PYTHON_EXECUTABLE FILENAME PYTHON_EXECUTABLE_NAME_ONLY)
    configure_file(
      ${CMAKE_SOURCE_DIR}/release/darwin/scripts/blender-system-info.sh.in
      ${CMAKE_BINARY_DIR}/release/darwin/scripts/blender-system-info.sh
      @ONLY
    )
    unset(PYTHON_EXECUTABLE_NAME_ONLY)
    if(WITH_APPLE_CROSSPLATFORM)
    # IOS_FIXME: Unlikely to be required for iOS as user can't run the script.
    install(
      PROGRAMS ${CMAKE_BINARY_DIR}/release/darwin/scripts/blender-system-info.sh
      DESTINATION "Blender.app/"
    )
    else()
      install(
        PROGRAMS ${CMAKE_BINARY_DIR}/release/darwin/scripts/blender-system-info.sh
        DESTINATION "Blender.app/Contents/Resources"
      )
    endif()

  endif()

endif()

# Windows already installs these, for Unix we need to pick just the VFX libs from
# the site-packages directory.
if(WITH_PYTHON_MODULE AND LIBDIR AND NOT WIN32)
  # It's possible for a build using LIBDIR to reference a non-standard Python installation.
  cmake_path(IS_PREFIX LIBDIR "${PYTHON_INCLUDE_DIR}" NORMALIZE _is_python_in_libdir)
  if(_is_python_in_libdir)
    install(
      DIRECTORY ${LIBDIR}/python/lib/python${PYTHON_VERSION}/site-packages/MaterialX
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
    )
    install(
      DIRECTORY ${LIBDIR}/python/lib/python${PYTHON_VERSION}/site-packages/OpenImageIO
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
    )
    install(
      DIRECTORY ${LIBDIR}/python/lib/python${PYTHON_VERSION}/site-packages/PyOpenColorIO
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
    )
    install(
      DIRECTORY ${LIBDIR}/python/lib/python${PYTHON_VERSION}/site-packages/oslquery
      DESTINATION ${TARGETDIR_SITE_PACKAGES} OPTIONAL
    )
    install(
      DIRECTORY ${LIBDIR}/python/lib/python${PYTHON_VERSION}/site-packages/pxr
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
    )
    if(APPLE)
      set(_openvdb_filename
        openvdb.cpython-${PYTHON_VERSION_NO_DOTS}-darwin.so
      )
    else()
      set(_openvdb_filename
        openvdb.cpython-${PYTHON_VERSION_NO_DOTS}-${CMAKE_SYSTEM_PROCESSOR}-linux-gnu.so
      )
    endif()
    install(
      FILES ${LIBDIR}/python/lib/python${PYTHON_VERSION}/site-packages/${_openvdb_filename}
      DESTINATION ${TARGETDIR_SITE_PACKAGES}
    )
  endif()
  unset(_is_python_in_libdir)
endif()

# -----------------------------------------------------------------------------
# Generic Install, for all targets

if(DEFINED TARGETDIR_TEXT)

  configure_file(
    ${CMAKE_SOURCE_DIR}/release/text/readme.html
    ${CMAKE_BINARY_DIR}/release/text/readme.html
    @ONLY
  )
  list(APPEND BLENDER_TEXT_FILES
    ${CMAKE_BINARY_DIR}/release/text/readme.html
  )

  install(
    FILES ${BLENDER_TEXT_FILES}
    DESTINATION "${TARGETDIR_TEXT}"
  )

  install(
    DIRECTORY ${CMAKE_SOURCE_DIR}/release/license
    DESTINATION "${TARGETDIR_TEXT}"
  )
endif()

# Create a system extensions directory (users or administrators may populate this).
# This only contains a `readme.txt` explaining it's purpose.
install(
  DIRECTORY ${CMAKE_SOURCE_DIR}/release/extensions
  DESTINATION ${TARGETDIR_VER}
)

# Install more files specified elsewhere.
delayed_do_install(${TARGETDIR_VER})

unset(BLENDER_TEXT_FILES)
unset(TARGETDIR_TEXT)


# -----------------------------------------------------------------------------
# Geometry Icons

# Geometry icons.
get_property(_icon_names GLOBAL PROPERTY ICON_GEOM_NAMES)
set(_icon_files ${_icon_names})
list(TRANSFORM _icon_files PREPEND "${CMAKE_SOURCE_DIR}/release/datafiles/icons/")
list(TRANSFORM _icon_files APPEND ".dat")
install(
  FILES ${_icon_files}
  DESTINATION ${TARGETDIR_VER}/datafiles/icons
)

unset(_icon_names)
unset(_icon_files)


# -----------------------------------------------------------------------------
# Studio Lights

install(
  DIRECTORY ${CMAKE_SOURCE_DIR}/release/datafiles/studiolights
  DESTINATION ${TARGETDIR_VER}/datafiles
)


# -----------------------------------------------------------------------------
# Bundle assets

set(ASSET_BUNDLE_DIR ${CMAKE_SOURCE_DIR}/assets/)

if(EXISTS "${ASSET_BUNDLE_DIR}")
  install(
    DIRECTORY ${ASSET_BUNDLE_DIR}
    DESTINATION ${TARGETDIR_VER}/datafiles/assets
    # A library of its own, for the iPad app below.
    PATTERN "ios_starter" EXCLUDE
  )
endif()

# The iPad app's bundled Starter library, registered as an asset library on launch.
# See `release/ios/starter_assets/README.md`.
set(STARTER_ASSET_DIR ${ASSET_BUNDLE_DIR}/ios_starter/)
if(WITH_APPLE_CROSSPLATFORM AND EXISTS "${STARTER_ASSET_DIR}")
  install(
    DIRECTORY ${STARTER_ASSET_DIR}
    DESTINATION ${TARGETDIR_VER}/datafiles/starter_assets
    PATTERN "manifest.json" EXCLUDE
  )
endif()

if(WITH_APPLE_CROSSPLATFORM)
  install(DIRECTORY ${CMAKE_SOURCE_DIR}/release/ios/templates/library/
    DESTINATION ${TARGETDIR_VER}/datafiles/templates)
endif()

# Extensions the iPad app bundles in its system repository, see `release/ios/extensions/README.md`.
if(WITH_APPLE_CROSSPLATFORM)
  install(DIRECTORY ${CMAKE_SOURCE_DIR}/release/ios/extensions/
    DESTINATION ${TARGETDIR_VER}/extensions/system
    PATTERN "README.md" EXCLUDE
  )
endif()


# -----------------------------------------------------------------------------
# Setup link libraries

target_link_libraries(blender PRIVATE ${LIB})
unset(LIB)

setup_platform_linker_flags(blender)
setup_platform_linker_libs(blender)
setup_platform_linker_symbol_hiding(blender)

blender_target_include_dirs(blender ${INC})

# -----------------------------------------------------------------------------
# USD registry.

# USD requires a set of JSON files that define the standard schemas.
# These files are required at runtime.
if(WITH_USD)
  add_definitions(-DWITH_USD)
  absolute_include_dirs(../blender/io/usd)
endif()

# Always install USD shared library and `datafiles` regardless if Blender
# itself uses them, the bundled Python module still needs it.
if((DEFINED LIBDIR) AND TARGETDIR_LIB)
  # On windows the USD library sits in `./blender.shared` copy the files
  # relative to the location of the USD DLL, if the DLL does not exist
  # assume we are linking against the static 3.5 lib.
  if(WITH_USD)
    if(WIN32 AND
        (
          EXISTS ${LIBDIR}/usd/lib/usd_usd_ms.dll OR  # USD 22.03
          EXISTS ${LIBDIR}/usd/lib/usd_ms.dll         # USD 22.11
        )
      )
      install(DIRECTORY
        ${USD_LIBRARY_DIR}/usd
        DESTINATION ${TARGETDIR_LIB}
      )
      install(DIRECTORY ${LIBDIR}/usd/plugin/usd/ DESTINATION "blender.shared/usd")
    elseif(USD_PYTHON_SUPPORT)
      install(DIRECTORY
        ${USD_LIBRARY_DIR}/usd
        DESTINATION ${TARGETDIR_LIB}
      )
      install(DIRECTORY ${LIBDIR}/usd/plugin/usd/ DESTINATION ${TARGETDIR_LIB}/usd)
    else()
      install(DIRECTORY
        ${USD_LIBRARY_DIR}/usd
        DESTINATION "${TARGETDIR_VER}/datafiles"
      )
      install(DIRECTORY ${LIBDIR}/usd/plugin/usd/ DESTINATION "${TARGETDIR_VER}/datafiles/usd")
    endif()
  endif()
  if(WIN32)
    # If this file exists we are building against a 3.5 22.03 library directory
    # that needs these DLL's installed.
    if(EXISTS ${LIBDIR}/usd/lib/usd_usd_ms.dll)
      windows_install_shared_manifest(FILES
        ${LIBDIR}/usd/lib/usd_usd_ms.dll
        RELEASE
      )
      windows_install_shared_manifest(FILES
        ${LIBDIR}/usd/lib/usd_usd_ms_d.dll
        DEBUG
      )
    endif()
    # If this file exists we are building against a 3.5 22.11 library directory
    # that needs these DLL's installed.
    if(EXISTS ${LIBDIR}/usd/lib/usd_ms.dll)
      windows_install_shared_manifest(FILES
        ${LIBDIR}/usd/lib/usd_ms.dll
        RELEASE
      )
      windows_install_shared_manifest(FILES
        ${LIBDIR}/usd/lib/usd_ms_d.dll
        DEBUG
      )
    endif()
  endif()
endif()

# Always install MaterialX files regardless if Blender itself uses them, the
# bundled Python module still needs it.
if((DEFINED LIBDIR) AND TARGETDIR_LIB AND WITH_MATERIALX)
  install(
    DIRECTORY ${LIBDIR}/materialx/libraries
    DESTINATION "${TARGETDIR_LIB}/materialx"
  )
endif()

if(WIN32)
  if(WITH_CYCLES_DEVICE_HIPRT)
    # Cycles does `find_package(HIPRT)` for its compilation purposes, and the variables defined by
    # the FindHIPRT.cmake are only available in Cycles. In order to access HIPRT_VERSION need to
    # find the package from here as well.
    # For the strict compilation rely on Cycles to take care of set_and_warn_library_found().
    find_package(HIPRT)
    windows_install_shared_manifest(
      FILES ${LIBDIR}/hiprt/bin/hiprt${HIPRT_VERSION}64.dll
      ALL
    )
  endif()
endif()

# `vcpkg` substitutes our libraries with theirs, which will cause issues when you run
# these builds on other systems due to missing DLL's. So we opt out the use of `vcpkg`.
if(WIN32)
  set_target_properties(blender PROPERTIES VS_GLOBAL_VcpkgEnabled "false")
  set_target_properties(blender PROPERTIES
    PDB_NAME "blender_private"
    PDB_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/$<CONFIG>"
  )
  # If compiling with clang-cl we skip PDBSTRIPPED.
  # There's doesn't seem to be a switch for it currently
  if(WITH_WINDOWS_RELEASE_PDB AND WITH_WINDOWS_RELEASE_STRIPPED_PDB)
    # This is slightly messy, but single target generators like ninja will not have the
    # `CMAKE_CFG_INTDIR` variable and multi-target generators like `msbuild` will not have
    # `CMAKE_BUILD_TYPE`. This can be simplified by `target_link_options` and the `$<CONFIG>`
    # generator expression in newer CMAKE (2.13+) but until that time this fill have suffice.
    if(CMAKE_BUILD_TYPE)
      set_property(
        TARGET blender APPEND_STRING PROPERTY LINK_FLAGS_RELEASE
        " /PDBSTRIPPED:${CMAKE_CURRENT_BINARY_DIR}/${CMAKE_BUILD_TYPE}/blender_public.pdb"
      )
    else()
      set_property(
        TARGET blender APPEND_STRING PROPERTY LINK_FLAGS_RELEASE
        " /PDBSTRIPPED:${CMAKE_CURRENT_BINARY_DIR}/${CMAKE_CFG_INTDIR}/blender_public.pdb"
      )
    endif()
  endif()
endif()

# -----------------------------------------------------------------------------
# Setup launcher

if(WIN32 AND NOT WITH_PYTHON_MODULE)
  set(BLENDER_BIN "blender.exe")
  install(
    TARGETS blender blender-launcher
    COMPONENT Blender
    DESTINATION "."
  )
  if(WITH_CPU_CHECK)
    install(
      TARGETS blender_cpu_check
      COMPONENT Blender
      DESTINATION "."
    )
  endif()
  set_target_properties(
    blender
    PROPERTIES
      VS_USER_PROPS "blender.Cpp.user.props"
  )
endif()

# -----------------------------------------------------------------------------
# Windows shared library manifest
if(WIN32)
  windows_generate_shared_manifest()
endif()

# -----------------------------------------------------------------------------
# Steps that Run Blender
#
# As executing Blender is needed - it's important this operation runs after the shared
# libraries have been installed to their destination.

if(UNIX AND NOT APPLE)
  if(NOT WITH_PYTHON_MODULE)
    if(WITH_DOC_MANPAGE)
      # Only run the command to generate the man-page when it may be outdated.
      # The `IS_NEWER_THAN` checks always run when files are missing.

      # NOTE: While `${EXECUTABLE_OUTPUT_PATH}/blender` may work in some cases
      # Blender's requirement of libraries mean the installation path must be used.
      install(
        CODE "\
set(BLENDER_BIN \"${CMAKE_INSTALL_PREFIX}/${BLENDER_BIN}\")\n\
if(DEFINED ENV\{DESTDIR\})\n\
  set(BLENDER_BIN \"$ENV\{DESTDIR\}/$\{BLENDER_BIN\}\")\n\
endif()\n\
set(PYTHON_EXECUTABLE \"${PYTHON_EXECUTABLE}\")\n\
set(MANPAGE_GEN \"${CMAKE_SOURCE_DIR}/doc/manpage/blender.1.py\")\n\
set(MANPAGE_OUT \"${CMAKE_CURRENT_BINARY_DIR}/blender.1\")\n\
if(\n\
  ($\{BLENDER_BIN\} IS_NEWER_THAN $\{MANPAGE_OUT\}) OR\n\
  ($\{MANPAGE_GEN\} IS_NEWER_THAN $\{MANPAGE_OUT\})\n\
)\n\
  set(ENV{ASAN_OPTIONS} \"$ENV{ASAN_OPTIONS}:\
exitcode=0:\
check_initialization_order=0:\
strict_init_order=0:\
detect_leaks=0\"\n\
  )\n\
  execute_process(\n\
    COMMAND\n\
    $\{PYTHON_EXECUTABLE\} $\{MANPAGE_GEN\}\n\
    --blender $\{BLENDER_BIN\}\n\
    --output $\{MANPAGE_OUT\}\n\
  )\n\
endif()\n\
"
        DEPENDS blender
      )

      if(WITH_INSTALL_PORTABLE)
        install(
          FILES ${CMAKE_CURRENT_BINARY_DIR}/blender.1
          DESTINATION "."
        )
      else()
        # Manual page (only with `blender` binary).
        install(
          FILES ${CMAKE_CURRENT_BINARY_DIR}/blender.1
          DESTINATION "./share/man/man1"
        )
      endif()
    endif()
  endif()
endif()

# -----------------------------------------------------------------------------
# Post-install script

if(POSTINSTALL_SCRIPT)
  install(SCRIPT ${POSTINSTALL_SCRIPT})
endif()
