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


# Every scenario of `mac_bridge_harness.py`, in the order `--all` runs them: the one list every run
# uses (ROUND7 U4d; a list kept outside the repository had fallen behind). The harness's SCENARIOS
# must name exactly these: `tests/python/bl_native_test_runners.py` checks it.
SCENARIOS = ("actions", "tabs", "menus", "mirror", "reveal", "knife", "precision", "material",
             "extensions", "keys", "insets", "touch", "numinput", "render", "fingers", "undo",
             "tolerance", "waiting", "touchstart", "jobs", "renderprogress", "busy", "renderkeep",
             "desk", "hold", "stale", "imagecolour", "typing", "windows", "margins")


def last_report(text):
    """The JSON report a run printed last, or None."""
    i = text.rfind("\n{\n")
    try:
        return json.loads(text[i + 1:] if i >= 0 else text[text.index("{"):])
    except ValueError:
        return None


def run_all(args, out):
    """Every scenario, one after another, each in its own run of this script; a run stopped by the
    clock (timeout or blocked) is run once more alone before it counts. One line each, then the
    count. Exit 0 only when every scenario ended "done"."""
    os.makedirs(out, exist_ok=True)
    base = [sys.executable, os.path.abspath(__file__), "--blender", args.blender, "--flatc", args.flatc,
            "--flatbuffers-python", args.flatbuffers_python, "--timeout", str(args.timeout)]
    outcome = {}
    for scenario in SCENARIOS:
        for attempt in (1, 2):
            started = time.monotonic()
            load = [round(v, 1) for v in os.getloadavg()]
            path = os.path.join(out, "%s%s.out" % (scenario, "" if attempt == 1 else ".again"))
            with open(path, "w") as f:
                code = subprocess.run(base + ["--scenario", scenario], stdout=f, stderr=subprocess.STDOUT).returncode
            with open(path, errors="replace") as f:
                report = last_report(f.read())
            status = (report or {}).get("status") or ("no report, exit %d" % code)
            print("%-15s %s exit=%d secs=%d load=%s %s%s" % (
                scenario, "" if attempt == 1 else "(again, alone)", code, time.monotonic() - started, load,
                status, (" problems: %s" % report["problems"]) if report and report.get("problems") else ""),
                flush=True)
            if status not in ("timeout", "blocked"):
                break
        outcome[scenario] = status
    done = [s for s, status in outcome.items() if status == "done"]
    print("%d scenarios by the list: %d done%s" % (
        len(SCENARIOS), len(done), "".join(", %s: %s" % (s, st) for s, st in outcome.items() if st != "done")))
    print("outputs in %s" % out)
    return 0 if len(done) == len(SCENARIOS) else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="Print every scenario's name, one a line, and end")
    parser.add_argument("--all", action="store_true", help="Run every scenario of the list (see run_all)")
    parser.add_argument("--out", help="With --all: the folder for each run's output (default: a new one)")
    parser.add_argument("--blender")
    parser.add_argument("--flatc")
    parser.add_argument("--flatbuffers-python",
                        help="A directory holding the `flatbuffers` Python package")
    parser.add_argument("--scenario", default="actions", choices=SCENARIOS,
                        help="`actions`: the palette, long press and radial. `tabs`: every Properties tab in every mode")
    parser.add_argument("--timeout", type=int, default=TIMEOUT, help="Seconds before the run is stopped")
    parser.add_argument("--diagnose-without-persistence-argument", action="store_true",
                        help="Launch without -ApplePersistenceIgnoreState, to see a blocked launch reported")
    args = parser.parse_args()
    if args.list:
        print("\n".join(SCENARIOS))
        return 0
    for needed in ("blender", "flatc", "flatbuffers_python"):
        if not getattr(args, needed):
            parser.error("--%s is needed to run a scenario" % needed.replace("_", "-"))
    if args.all:
        return run_all(args, args.out or tempfile.mkdtemp(prefix="mac_bridge_all_"))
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
        if args.scenario in ("fingers", "undo", "tolerance", "waiting", "touchstart", "desk", "hold", "typing", "margins"):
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
