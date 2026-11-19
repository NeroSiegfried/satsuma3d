# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""A scripted launch never waits for a person (ROUND7 U1 C1). macOS asks "reopen windows?" in a
modal alert when an app with Blender's bundle id quit while starting, and a launch with a window
then waits for a click before its first step. Every launch of Blender with a window, in `tests/`,
`release/ios/` and the native shell's tests, passes `-ApplePersistenceIgnoreState YES` after
Blender's own arguments (AppKit reads it for that process only; no setting is changed). A launch
with `-b`/`--background` runs no AppKit loop and is exempt.

A launch is a list, or a tuple that is not a call's arguments, whose first element is the Blender
binary, in a file that takes the binary from `BLENDER_BIN` or `--blender`. Upstream's own windowed launchers are listed below with
why: they are Blender's, unchanged, and are written down, not mended (ROUND7 rule 7)."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("tests", "release/ios", "source/blender/windowmanager/native_ui/tests")
ARGUMENT = "ApplePersistenceIgnoreState"
# Upstream's windowed launchers: (file, why it is left).
UPSTREAM = {
    "tests/python/ui_simulate/run.py":
        "Blender's own UI simulation tests (`--enable-event-simulate`), unchanged from 5.3.0; run "
        "on this Mac they would meet the same alert (written down, rule 7)",
    "tests/utils/blender_headless.py":
        "Blender's own runner under Weston on Linux: no AppKit there",
}

checks = []


def check(ok, name):
    assert ok, name
    checks.append(name)


SOURCE = re.compile(r'BLENDER_BIN|args\.blender|["\']--blender["\']')
BACKGROUND = re.compile(r'["\'](?:-b|--background)["\']')


def groups(text):
    """Every bracketed or parenthesized group: (line, its text)."""
    for m in re.finditer(r'[\[(]', text):
        # A call's parentheses are not a command: `f(x)`, `obj.f(x)`.
        if m.group() == '(' and m.start() and re.match(r'[\w.)\]]', text[m.start() - 1]):
            continue
        close = {'[': ']', '(': ')'}[m.group()]
        i, depth = m.end(), 1
        while depth and i < len(text):
            if text[i] == m.group():
                depth += 1
            elif text[i] == close:
                depth -= 1
            i += 1
        yield text.count('\n', 0, m.start()) + 1, text[m.end():i - 1]


def scan(text):
    """The launches of Blender in a file's \a text: [(line, 'background' | 'argument' | 'window')]."""
    if not SOURCE.search(text) or 'subprocess' not in text:
        return []
    names = {'args.blender', 'BLENDER', 'BLENDER_BIN'} | set(
        re.findall(r'^\s*(\w+)\s*=.*(?:BLENDER_BIN|args\.blender)', text, re.M))
    first = re.compile(r'^\s*\*?(?:str\(|os\.fspath\(|shlex\.split\()?(?:%s)\b' %
                       '|'.join(map(re.escape, sorted(names))))
    return [(line, 'background' if BACKGROUND.search(body) else 'argument' if ARGUMENT in body else 'window')
            for line, body in groups(text) if first.match(body)]


# The sweep sees what it is for: made-up launches of each kind.
SAMPLE = """import os, subprocess
binary = os.environ['BLENDER_BIN']
subprocess.run([binary, '--factory-startup', '--python', 'x.py'])
subprocess.run([binary, '--background', '--python', 'x.py'])
subprocess.run([binary, '--python', 'x.py', '--', '-ApplePersistenceIgnoreState', 'YES'])
os.path.exists(binary)
"""
check([kind for _line, kind in scan(SAMPLE)] == ['window', 'background', 'argument'],
      "The sweep tells a windowed launch from a background one and one with the argument")

launches = []  # (file, line, kind)
for folder in FOLDERS:
    for path in sorted((ROOT / folder).rglob('*.py')):
        if path == Path(__file__).resolve():
            continue
        for line, kind in scan(path.read_text(encoding='utf-8', errors='replace')):
            launches.append((path.relative_to(ROOT).as_posix(), line, kind))

for where, line, kind in launches:
    print('%s:%d %s' % (where, line, kind))
check(any(kind == 'argument' for _w, _l, kind in launches),
      "The sweep finds the Mac harness's windowed launch, with the argument")
unlisted = [(w, l) for w, l, kind in launches if kind == 'window' and w not in UPSTREAM]
for where, line in unlisted:
    print('%s:%d launches Blender with a window without -%s YES after its arguments' % (where, line, ARGUMENT))
check(not unlisted, "Every windowed launch of Blender passes -%s YES, or is upstream's and listed" % ARGUMENT)
gone = [w for w in UPSTREAM if not any(where == w and kind == 'window' for where, _l, kind in launches)]
check(not gone, "Every listed upstream launcher is still found: %s" % gone)

print('PASS: native launches ' + json.dumps(checks))
