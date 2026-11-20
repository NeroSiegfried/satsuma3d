#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Mark a library folder built here as a set (ROUND7 U1 B1, L1).

    release/ios/stamp_library_set.py --libdir <folder> --identity <id>

Writes `<folder>/.satsuma_library_set`: the set's identity, the source commit the builder ran from
and the time, and (from `harvest_library_set.py`) one `built <folder>` or `carried <folder> from
<commit>` line per folder. `check_library_set.py` accepts the folder as the set a record names with
`identity stamp <id>`, and compares those lines with the record's. Run once the builder's harvest
has finished (U2; the harvest calls it), never on a folder that is a git checkout of someone else's
set: that one is named by its commit.
"""

import argparse
import datetime
import subprocess
import sys
from pathlib import Path

STAMP = '.satsuma_library_set'


def stamp(libdir, identity, commit, lines=()):
    libdir = Path(libdir)
    if not libdir.is_dir():
        raise SystemExit('stamp_library_set: no folder %s' % libdir)
    if (libdir / '.git').exists():
        raise SystemExit('stamp_library_set: %s is a git checkout; a record names it by its commit' % libdir)
    if not identity or any(c.isspace() for c in identity):
        raise SystemExit('stamp_library_set: the identity is one word')
    when = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    text = 'identity %s\nsource %s\nwritten %s\n' % (identity, commit, when)
    text += ''.join('%s\n' % line for line in lines)
    (libdir / STAMP).write_text(text, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--libdir', required=True)
    parser.add_argument('--identity', required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    commit = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True,
                            text=True).stdout.strip() or 'unknown'
    stamp(args.libdir, args.identity, commit)
    print('Stamped %s as %s' % (args.libdir, args.identity))
    return 0


if __name__ == '__main__':
    sys.exit(main())
