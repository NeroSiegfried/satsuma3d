#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Harvest the iPad library set from the builder's output (ROUND7 U2).

    release/ios/harvest_library_set.py --release <builder>/Release --libdir <new set>
        [--carry-from <old set checkout>] [--source <checkout>]

The set is laid out as the builder's `Release` folder is (one folder per library, with its CMake
packages and pkg-config files), which is what the app's configure reads. The record
`release/ios/library_set.txt` says where each folder comes from (R7-12):

    built <folder>                                   from `--release`, built by this builder
    carried <folder> from <commit> because <reason>  from the old set, a git checkout at <commit>

Then, in the folders taken from `--release`, the builder's absolute paths in CMake package files and
pkg-config files become paths relative to the file (`${CMAKE_CURRENT_LIST_DIR}`, `${pcfiledir}`), so
the set works wherever it is put. Other files keep the build root they name (Python's build
configuration and its compiled `.pyc` alike; rewriting the text and not the `.pyc` made them
disagree in U2).

Then every file of the set, binary or text, built or carried, is read for the home folder of whoever
runs the harvest: one that holds it refuses the harvest (the count and up to ten files are named)
and the set is not stamped. Archives keep the folder they were built in (configure lines,
`__FILE__`), and these files go into the app, so the libraries are built under a root that is the
same for anyone (`/Users/Shared/satsuma3d`; README), never under a home folder (ROUND7 U2b).

It ends by stamping the set (`stamp_library_set.py`) with the record's identity and one line per
folder, which `check_library_set.py` compares with the record. It refuses an output folder that is
not empty, a folder the record names and the source does not have, and an old set that is not the
recorded commit. The builder's own `deps.md`, written there at configure, is kept.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_library_set  # noqa: E402
import stamp_library_set  # noqa: E402

# What the builder's configure writes into HARVEST_TARGET itself (upstream's list of every
# dependency, `deps_md.cmake`); kept.
BUILDER_WRITES = {'deps.md'}


class Refused(Exception):
    pass


def origins(record):
    built = record.get('built', [])
    carried = record.get('carried', {})
    if not built and not carried:
        raise Refused('the record has no `built` or `carried` lines, so it does not say where a folder comes from')
    return built, carried


def is_text(path):
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b'\0' in data[:8192]:
        return None
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return None


def relocate(libdir, folders, release):
    """Make the builder's paths in the CMake and pkg-config files of `folders` relative. Returns the count."""
    release_forms = sorted({str(release), os.path.realpath(release)}, key=len, reverse=True)
    changed = 0
    for folder in folders:
        for path in sorted((libdir / folder).rglob('*')):
            if path.is_symlink() or not path.is_file():
                continue
            text = is_text(path)
            if text is None:
                continue
            new = text
            relative = os.path.relpath(libdir, path.parent)
            if path.suffix not in ('.cmake', '.pc'):
                continue
            if path.suffix == '.cmake':
                for form in release_forms:
                    new = new.replace(form + '/', '${CMAKE_CURRENT_LIST_DIR}/%s/' % relative)
            elif path.suffix == '.pc':
                for form in release_forms:
                    new = new.replace(form + '/', '${pcfiledir}/%s/' % relative)
            if new != text:
                path.write_text(new, encoding='utf-8')
                changed += 1
    return changed


def files_holding_home(libdir, home=None):
    """Every regular file under `libdir` whose bytes hold the home folder (as given and resolved)."""
    home = home or str(Path.home())
    needles = {form.encode() for form in (home.rstrip('/') + '/', os.path.realpath(home).rstrip('/') + '/')}
    found = []
    for path in sorted(Path(libdir).rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if any(needle in data for needle in needles):
            found.append(str(path.relative_to(libdir)))
    return found


def harvest(release, libdir, source, carry_from=None, out=print):
    release, libdir = Path(release), Path(libdir)
    record = check_library_set.parse_record(check_library_set.read_source(source, None, check_library_set.RECORD))
    kind, identity = record['identity']
    if kind != 'stamp':
        raise Refused('the record names a git checkout (%s), not a set built here' % identity[:11])
    built, carried = origins(record)
    if libdir.exists() and any(path.name not in BUILDER_WRITES for path in libdir.iterdir()):
        raise Refused('%s is not empty; a set is harvested into an empty folder' % libdir)

    for folder in built:
        if not (release / folder).is_dir() or not any((release / folder).iterdir()):
            raise Refused('the record says %s is built, and %s has no such folder' % (folder, release))
    commits = {commit for commit, _reason in carried.values()}
    if carried:
        if not carry_from:
            raise Refused('the record carries %d folders from the old set; give --carry-from' % len(carried))
        for commit in commits:
            problem = check_library_set.identity_problem(Path(carry_from), ('git', commit))
            if problem:
                raise Refused('the old set: %s' % problem)
        for folder in carried:
            if not (Path(carry_from) / folder).is_dir():
                raise Refused('the record carries %s, and the old set has no such folder' % folder)

    libdir.mkdir(parents=True, exist_ok=True)
    for folder in built:
        shutil.copytree(release / folder, libdir / folder, symlinks=True)
    for folder in carried:
        shutil.copytree(Path(carry_from) / folder, libdir / folder, symlinks=True)
    out('Harvest: %d folders built here from %s, %d carried from the old set' % (len(built), release, len(carried)))

    changed = relocate(libdir, built, release)
    out('Harvest: %d CMake and pkg-config files made relative' % changed)
    holding = files_holding_home(libdir)
    if holding:
        raise Refused('%d files of the set hold the home folder (%s), not stamped; build under a neutral '
                      'root (README): %s' % (len(holding), Path.home(), ', '.join(holding[:10])))
    out('Harvest: no file of the set holds the home folder')

    commit = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'], capture_output=True,
                            text=True).stdout.strip() or 'unknown'
    lines = ['built %s' % folder for folder in built]
    lines += ['carried %s from %s' % (folder, carried[folder][0]) for folder in carried]
    stamp_library_set.stamp(libdir, identity, commit, lines)
    out('Stamped %s as %s' % (libdir, identity))


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--release', required=True, help="the builder's Release folder")
    parser.add_argument('--libdir', required=True, help='the new set (an empty or missing folder)')
    parser.add_argument('--carry-from', help='the old set, a git checkout at the commit the record names')
    parser.add_argument('--source', default=str(HERE.parents[1]))
    args = parser.parse_args()
    try:
        harvest(args.release, args.libdir, args.source, args.carry_from)
    except (Refused, check_library_set.Unreadable) as error:
        print('harvest_library_set: refused: %s' % error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
