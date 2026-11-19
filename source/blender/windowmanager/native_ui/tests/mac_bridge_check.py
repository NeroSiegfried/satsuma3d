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
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


# Seconds a scenario may run, startup included. A run stopped by it exits 3 (a failure exits 1).
TIMEOUT = 300


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", required=True)
    parser.add_argument("--flatc", required=True)
    parser.add_argument("--flatbuffers-python", required=True,
                        help="A directory holding the `flatbuffers` Python package")
    parser.add_argument("--scenario", default="actions", choices=("actions", "tabs", "menus", "mirror", "reveal", "knife", "precision", "material",
                                 "extensions", "keys", "insets", "touch", "numinput", "render", "fingers", "undo", "tolerance", "waiting", "touchstart"),
                        help="`actions`: the palette, long press and radial. `tabs`: every Properties tab in every mode")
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
        if args.scenario in ("fingers", "undo", "tolerance", "waiting", "touchstart"):
            # Events made by the scenario, as a finger's would arrive (ROUND6 TOUCH).
            extra = ["--enable-event-simulate"]
        started = time.monotonic()
        try:
            subprocess.run([args.blender, "--factory-startup", *extra, "--python",
                            os.path.join(HERE, "mac_bridge_harness.py"),
                            "--", directory, report, args.scenario,
                            os.path.join(HERE, "..", "..", "..", "..", "..", "release", "ios", "branding_allowed.txt"),
                            os.path.join(HERE, "..", "..", "..", "..", "..", "release", "ios", "key_stand_ins.txt"),
                            # After Blender's own arguments, for AppKit: no "reopen windows?" alert after
                            # an earlier run crashed. That alert is modal and stalled every run at
                            # startup, before the first step (seen 2026-11-19 from about 16:15).
                            "-ApplePersistenceIgnoreState", "YES"],
                           check=True, timeout=TIMEOUT, env=env)
        except subprocess.TimeoutExpired:
            # ROUND7 U1: stopped by the clock, which is not a failure of what the scenario checks.
            # Said as a timeout, with the machine's load and how far the run had got.
            progress = None
            if os.path.exists(report + ".progress"):
                with open(report + ".progress") as f:
                    progress = json.load(f)
            print(json.dumps({"status": "timeout", "scenario": args.scenario, "limit_seconds": TIMEOUT,
                              "load_average": [round(v, 1) for v in os.getloadavg()],
                              "reached": progress or "the harness script had not loaded: Blender was still starting"}, indent=1))
            return 3
        with open(report) as f:
            result = json.load(f)
        result.setdefault("timing", {})["seconds_with_startup"] = round(time.monotonic() - started, 1)
    print(json.dumps(result, indent=1))
    return 0 if result.get("status") == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
