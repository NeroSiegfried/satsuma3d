#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Is the iPad library folder at hand the set this source is built with (ROUND7 U1 B1, L2)?

    release/ios/check_library_set.py --libdir <folder> [--source <checkout> | --source-commit <commit>]

Reads the record `release/ios/library_set.txt` and the pins in
`build_files/build_environment/cmake/versions.cmake`, both from the checkout (default: the one
holding this script) or from one commit of it (`--source-commit`, as `upload_testflight.sh` reads
the commit an archive names). Then:

1. identity: the folder is the recorded set. `identity git <commit>`: the folder is a git checkout
   at that commit with no changes to tracked files. `identity stamp <id>`: the folder holds
   `.satsuma_library_set` naming that id (written by `stamp_library_set.py` when a set is built
   here). A folder that is neither fails.
2. versions: every recorded library's folder is in the set, and its version is the source's pin;
   each mismatch is printed. A library with a `kept <name> because <text>` line is printed as kept
   and passes (R7-12).

Exit 0: the folder is the set and every version matches or is kept. 1: a mismatch or an identity
that does not hold. 2: no record, a record it cannot read, or a pin the source does not have.
There is no option that passes a mismatch: a device build that only wants to see them reads the
output and goes on by itself.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

RECORD = 'release/ios/library_set.txt'
VERSIONS = 'build_files/build_environment/cmake/versions.cmake'
STAMP = '.satsuma_library_set'


class Unreadable(Exception):
    pass


def read_source(root, commit, path):
    if commit:
        result = subprocess.run(['git', '-C', str(root), 'show', '%s:%s' % (commit, path)],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise Unreadable('%s is not in commit %s' % (path, commit))
        return result.stdout
    file = Path(root) / path
    if not file.is_file():
        raise Unreadable('no %s in %s' % (path, root))
    return file.read_text(encoding='utf-8')


def parse_record(text):
    record = {'identity': None, 'from': None, 'libraries': [], 'kept': {}}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        word, _, rest = line.partition(' ')
        if word == 'identity':
            kind, _, value = rest.partition(' ')
            if kind not in ('git', 'stamp') or not value.strip() or record['identity']:
                raise Unreadable('%s:%d: `identity git <commit>` or `identity stamp <id>`, once' % (RECORD, number))
            record['identity'] = (kind, value.strip())
        elif word == 'from':
            record['from'] = rest.strip()
        elif word == 'library':
            parts = rest.split()
            if len(parts) != 4:
                raise Unreadable('%s:%d: `library <name> <folder> <PIN_VARIABLE> <version>`' % (RECORD, number))
            record['libraries'].append(tuple(parts))
        elif word == 'kept':
            name, _, why = rest.partition(' because ')
            if not name.strip() or not why.strip():
                raise Unreadable('%s:%d: `kept <name> because <reason>`' % (RECORD, number))
            record['kept'][name.strip()] = why.strip()
        else:
            raise Unreadable('%s:%d: unknown line `%s`' % (RECORD, number, word))
    if not record['identity'] or not record['from'] or not record['libraries']:
        raise Unreadable('%s needs an identity, a `from` line and its libraries' % RECORD)
    names = [library[0] for library in record['libraries']]
    for name in record['kept']:
        if name not in names:
            raise Unreadable('%s: `kept %s` names no recorded library' % (RECORD, name))
    return record


def parse_pins(text):
    return {name: value.strip('"') for name, value in
            re.findall(r'^set\(([A-Z0-9_]+_VERSION)\s+("[^"]*"|[^\s)]+)', text, re.M)}


def identity_problem(libdir, identity):
    kind, value = identity
    if kind == 'git':
        top = subprocess.run(['git', '-C', str(libdir), 'rev-parse', '--show-toplevel'],
                             capture_output=True, text=True)
        if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(libdir):
            return 'the folder is not a git checkout of its own, so it cannot be set %s' % value[:11]
        head = subprocess.run(['git', '-C', str(libdir), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True).stdout.strip()
        if head != value:
            return 'the folder is at commit %s, the record names %s' % (head[:11], value[:11])
        changes = subprocess.run(['git', '-C', str(libdir), 'status', '--porcelain', '--untracked-files=no'],
                                 capture_output=True, text=True).stdout.strip()
        if changes:
            return 'the folder is at %s but its files are changed (%d)' % (value[:11], len(changes.splitlines()))
        return None
    stamp = Path(libdir) / STAMP
    if not stamp.is_file():
        return 'the folder has no %s, so it cannot be the built set %s' % (STAMP, value)
    found = [line.split(None, 1)[1].strip() for line in stamp.read_text(encoding='utf-8').splitlines()
             if line.startswith('identity ') and len(line.split(None, 1)) == 2]
    if found != [value]:
        return 'the folder\'s %s names %s, the record names %s' % (STAMP, ', '.join(found) or 'nothing', value)
    return None


def check(libdir, root, commit=None, out=print):
    """The check's lines through \\a out; its exit status."""
    try:
        record = parse_record(read_source(root, commit, RECORD))
        pins = parse_pins(read_source(root, commit, VERSIONS))
    except Unreadable as error:
        out('check_library_set: %s' % error)
        return 2
    libdir = Path(libdir)
    out('Library set: %s (identity %s %s)' % (libdir, *record['identity']))
    problems = 0
    if not libdir.is_dir():
        out('FAIL: no folder %s' % libdir)
        return 1
    problem = identity_problem(libdir, record['identity'])
    if problem:
        out('FAIL: %s' % problem)
        problems += 1
    missing_pins = []
    mismatches, kept = 0, 0
    for name, folder, variable, version in record['libraries']:
        if not (libdir / folder).is_dir():
            out('FAIL: %s: no folder %s in the set' % (name, folder))
            problems += 1
        pin = pins.get(variable)
        if pin is None:
            missing_pins.append(variable)
            continue
        if pin == version:
            continue
        if name in record['kept']:
            out('KEPT: %s: the set has %s, the source pins %s (%s): kept because %s' %
                (name, version, pin, variable, record['kept'][name]))
            kept += 1
        else:
            out('MISMATCH: %s: the set has %s, the source pins %s (%s)' % (name, version, pin, variable))
            mismatches += 1
    if missing_pins:
        out('check_library_set: the source pins none of %s' % ', '.join(missing_pins))
        return 2
    out('%d libraries recorded, %d mismatched, %d kept' % (len(record['libraries']), mismatches, kept))
    if problems or mismatches:
        out('Not the set this source is built with')
        return 1
    out('The set this source is built with')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--libdir', required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--source', default=str(Path(__file__).resolve().parents[2]))
    group.add_argument('--source-commit')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2] if args.source_commit else args.source
    return check(args.libdir, root, args.source_commit)


if __name__ == '__main__':
    sys.exit(main())
