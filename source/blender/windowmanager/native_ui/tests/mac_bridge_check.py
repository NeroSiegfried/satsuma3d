# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Check the bridge's views on a Mac, without an iPad: run a macOS build of Blender made with
`WITH_NATIVE_UI` (point `FLATBUFFERS_ROOT` at the iOS libraries' FlatBuffers), subscribe to views
through the C API as the shell does, pump the bridge, send commands, and print the report.

Needs FlatBuffers' `flatc` from Blender's libraries and FlatBuffers' Python runtime of the same
version (the `flatbuffers` package), for example:

    python3 mac_bridge_check.py --blender build/bin/Blender.app/Contents/MacOS/Blender \
        --flatc lib/ios_arm64/flatbuffers/bin/flatc --flatbuffers-python /path/with/flatbuffers
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


# Seconds a scenario may run, startup included. A run stopped by it exits 3 (a failure exits 1), or 4
# when it was stopped waiting in a modal dialog.
TIMEOUT = 300
# A main thread inside one of these runs a modal loop: it waits for a person (ROUND7 U1 C2).
MODAL_FRAMES = ("-[NSAlert runModal]", "runModalForWindow:", "runModalSession:", "runModalSession")
# Frames on the way to a modal loop that name no dialog of their own.
PLUMBING = ("_NSTryRunModal", "_block_invoke", "runModal", "NSApplication", "AEProcessAppleEvent",
            "aeProcessAppleEvent", "dispatch", "_DPSNextEvent", "AppleEvent")


def main_thread_frames(sample_text):
    """The main thread's frames in `sample`'s call graph, outermost first, as written there
    (`-[NSAlert runModal]`, `blender::WM_main(...)`): without counts, addresses or libraries."""
    lines = sample_text.splitlines()
    start = next((i for i, line in enumerate(lines) if "com.apple.main-thread" in line), None)
    if start is None:
        return []
    frames = []
    for line in lines[start + 1:]:
        stripped = line.strip()
        if not stripped.startswith("+"):
            break
        text = stripped.lstrip("+!:| ").strip()
        text = re.sub(r"^\d+\s+", "", text)
        text = re.sub(r"\s+\(in [^)]*\).*$", "", text)
        if text:
            frames.append(text)
    return frames


def classify_stop(frames):
    """What a run stopped by the clock was doing: ("blocked", the frame that names the dialog) when
    its main thread ran a modal loop, else ("timeout", the innermost frame)."""
    modal = next((i for i, frame in enumerate(frames) if any(m in frame for m in MODAL_FRAMES)), None)
    if modal is None:
        return "timeout", frames[-1] if frames else ""
    for frame in reversed(frames[:modal]):
        if not any(p in frame for p in PLUMBING):
            return "blocked", frame
    return "blocked", frames[modal]


def sample_main_thread(pid):
    """One second of `sample` on \a pid: (the main thread's frames, None) or ([], why it could not)."""
    with tempfile.TemporaryDirectory() as directory:
        out = os.path.join(directory, "sample.txt")
        try:
            subprocess.run(["sample", str(pid), "1", "-file", out], capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as error:
            return [], "sample could not run: %s" % error
        if not os.path.exists(out):
            return [], "sample wrote nothing (the process may have ended)"
        with open(out, errors="replace") as f:
            frames = main_thread_frames(f.read())
    return frames, None if frames else "sample's output had no main thread"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", required=True)
    parser.add_argument("--flatc", required=True)
    parser.add_argument("--flatbuffers-python", required=True,
                        help="A directory holding the `flatbuffers` Python package")
    parser.add_argument("--scenario", default="actions", choices=("actions", "tabs", "menus", "mirror", "reveal", "knife", "precision", "material",
                                 "extensions", "keys", "insets", "touch", "numinput", "render", "fingers", "undo", "tolerance", "waiting", "touchstart", "jobs", "renderprogress", "busy", "renderkeep", "desk", "hold", "stale", "imagecolour"),
                        help="`actions`: the palette, long press and radial. `tabs`: every Properties tab in every mode")
    parser.add_argument("--timeout", type=int, default=TIMEOUT, help="Seconds before the run is stopped")
    parser.add_argument("--diagnose-without-persistence-argument", action="store_true",
                        help="Launch without -ApplePersistenceIgnoreState, to see a blocked launch reported")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([args.flatc, "--python", "-o", directory, os.path.join(HERE, "..", "protocol.fbs")],
                       check=True)
        shutil.copytree(os.path.join(args.flatbuffers_python, "flatbuffers"), os.path.join(directory, "flatbuffers"))
        report = os.path.join(directory, "report.json")
        env, extra = dict(os.environ), []
        if args.scenario == "extensions":
            # As the iPad starts the engine (ROUND5 8E.1): offline, with the app's bundled extensions
            # as the system repository, and preferences of its own.
            root = os.path.join(directory, "extensions")
            os.makedirs(root)
            os.symlink(os.path.join(HERE, "..", "..", "..", "..", "..", "release", "ios", "extensions"),
                       os.path.join(root, "system"))
            env["BLENDER_SYSTEM_EXTENSIONS"] = root
            env["BLENDER_USER_RESOURCES"] = os.path.join(directory, "user")
            extra = ["--offline-mode"]
        if args.scenario in ("fingers", "undo", "tolerance", "waiting", "touchstart", "desk", "hold"):
            # Events made by the scenario, as a finger's would arrive (ROUND6 TOUCH).
            extra = ["--enable-event-simulate"]
        started = time.monotonic()
        # After Blender's own arguments, for AppKit: no "reopen windows?" alert after an earlier run
        # crashed. That alert is modal and stalled every run at startup, before the first step (seen
        # 2026-11-19 from about 16:15). `--diagnose-without-persistence-argument` leaves it out, to
        # check that a launch blocked by the alert is reported as blocked (ROUND7 U1 C2).
        command = [args.blender, "--factory-startup", *extra, "--python", os.path.join(HERE, "mac_bridge_harness.py"),
                   "--", directory, report, args.scenario,
                   os.path.join(HERE, "..", "..", "..", "..", "..", "release", "ios", "branding_allowed.txt"),
                   os.path.join(HERE, "..", "..", "..", "..", "..", "release", "ios", "key_stand_ins.txt"),
                   "-ApplePersistenceIgnoreState", "YES"]
        if args.diagnose_without_persistence_argument:
            del command[-2:]
        process = subprocess.Popen(command, env=env)
        try:
            code = process.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            # ROUND7 U1: stopped by the clock, which is not a failure of what the scenario checks.
            # Before it is stopped, one second of `sample` says what its main thread waits in: a
            # modal dialog is "blocked" (exit 4), anything else a timeout (exit 3).
            frames, why_not = sample_main_thread(process.pid)
            process.kill()
            process.wait()
            status, frame = classify_stop(frames) if frames else ("timeout", "")
            progress = None
            if os.path.exists(report + ".progress"):
                with open(report + ".progress") as f:
                    progress = json.load(f)
            stop = {"status": status, "scenario": args.scenario, "limit_seconds": args.timeout,
                    "load_average": [round(v, 1) for v in os.getloadavg()],
                    "reached": progress or "the harness script had not loaded: Blender was still starting",
                    "main_thread": frames or why_not}
            if status == "blocked":
                stop["dialog"] = frame
            print(json.dumps(stop, indent=1))
            return 4 if status == "blocked" else 3
        if code != 0:
            raise subprocess.CalledProcessError(code, args.blender)
        with open(report) as f:
            result = json.load(f)
        result.setdefault("timing", {})["seconds_with_startup"] = round(time.monotonic() - started, 1)
    print(json.dumps(result, indent=1))
    return 0 if result.get("status") == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
