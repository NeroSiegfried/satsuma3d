#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Are the large-file pointers this fork carries still served (ROUND7 U1 C4, R7-16)?

    release/ios/check_lfs_served.py [--record] [--server <url>]

`release/ios/lfs_served.txt` lists every Git LFS pointer of this tree that differs from the newest
Blender release the branch records (`upstream_base.txt`): its path, object id and size, and the date
it was last seen served by the large-file server `.lfsconfig` names. The fork does not hold those
objects; Blender's server does. This asks that server, with the large-file batch API, whether it
still serves each listed object. It sends the object ids and sizes and nothing else, under a generic
client name.

Exit 0: every listed object is served (the dates are not changed). 1: one or more are not (each is
named). 2: the server could not be asked, or the list cannot be read.

`--record` reads this tree's pointers that differ from the newest release, asks the server about
those not yet listed, and adds each only once the server has said it serves it; every object it was
told about gets today's date. A pointer the server does not serve is printed and not added: such a
file needs decision 44's remedy (an ordinary file under `-filter -diff -merge`), not a list entry.
"""

import argparse
import datetime
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = 'release/ios/lfs_served.txt'
CLIENT = 'lfs-served-check/1'
MEDIA = 'application/vnd.git-lfs+json'
HEADER = '''# Git LFS pointers this fork carries that differ from the newest Blender release it records, and
# whose objects Blender's large-file server serves (ROUND7 U1 C4, R7-16). Written by
# `release/ios/check_lfs_served.py --record`, read by it and by `check_publishable.sh` (P3): a
# pointer that differs from the release passes only if its path and object id are here.
#
#     address <url>
#     <path> <object id> <size> <date last seen served>
'''


class Unreadable(Exception):
    pass


def lfs_address(root):
    text = (Path(root) / '.lfsconfig').read_text(encoding='utf-8')
    match = re.search(r'^\s*url\s*=\s*(\S+)', text, re.M)
    if not match:
        raise Unreadable('.lfsconfig names no url')
    return match.group(1).rstrip('/')


def read_list(root):
    """(address, {path: (oid, size, date)})."""
    path = Path(root) / LIST
    if not path.is_file():
        raise Unreadable('no %s' % LIST)
    address, entries = None, {}
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip() or line.startswith('#'):
            continue
        parts = line.split()
        if parts[0] == 'address' and len(parts) == 2:
            address = parts[1]
        elif len(parts) == 4 and re.fullmatch(r'[0-9a-f]{64}', parts[1]) and parts[2].isdigit():
            entries[parts[0]] = (parts[1], int(parts[2]), parts[3])
        else:
            raise Unreadable('%s:%d: not `<path> <object id> <size> <date>`' % (LIST, number))
    if not address:
        raise Unreadable('%s names no address' % LIST)
    return address, entries


def write_list(root, address, entries):
    for path in entries:
        if any(c.isspace() for c in path):
            raise Unreadable('%s: a path with a space cannot be listed: %r' % (LIST, path))
    lines = [HEADER, 'address %s' % address]
    lines += ['%s %s %d %s' % (path, *entries[path]) for path in sorted(entries)]
    (Path(root) / LIST).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def ask(address, objects, timeout=60):
    """{oid: True if served, else the server's reason}. Raises OSError when it cannot be asked."""
    unique = {oid: size for oid, size in objects}
    body = json.dumps({'operation': 'download', 'transfers': ['basic'],
                       'objects': [{'oid': oid, 'size': size} for oid, size in sorted(unique.items())]})
    request = urllib.request.Request(address + '/objects/batch', data=body.encode(), method='POST',
                                     headers={'Accept': MEDIA, 'Content-Type': MEDIA, 'User-Agent': CLIENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            answer = json.loads(response.read())
    except (urllib.error.URLError, ValueError, TimeoutError) as error:
        raise OSError('could not ask %s: %s' % (address, error))
    served = {}
    for item in answer.get('objects', []):
        if item.get('actions', {}).get('download'):
            served[item.get('oid')] = True
        else:
            served[item.get('oid')] = (item.get('error') or {}).get('message', 'no download offered')
    for oid in unique:
        served.setdefault(oid, 'not in the answer')
    return served


def pointers_beyond_release(root):
    """{path: (oid, size)} for this tree's LFS pointers that differ from the newest recorded release."""
    record = (Path(root) / 'release/ios/upstream_base.txt').read_text(encoding='utf-8')
    releases = [line.split()[2] for line in record.splitlines() if line.startswith('release ')]
    if not releases:
        raise Unreadable('upstream_base.txt records no release')
    git = lambda *args: subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True,
                                       check=True).stdout
    found = {}
    for line in git('diff', '--raw', '--no-renames', '--diff-filter=AMT', releases[-1], 'HEAD').splitlines():
        meta, path = line.split('\t', 1)
        _old_mode, mode, _old_blob, blob = meta.lstrip(':').split()[:4]
        if mode == '160000' or int(git('cat-file', '-s', blob).strip() or 0) >= 1024:
            continue  # a submodule, or too large to be a pointer
        text = git('cat-file', '-p', blob)
        if not text.startswith('version https://git-lfs'):
            continue
        oid = re.search(r'^oid sha256:([0-9a-f]{64})$', text, re.M)
        size = re.search(r'^size (\d+)$', text, re.M)
        if oid and size:
            found[path] = (oid.group(1), int(size.group(1)))
    return found


def main(argv=None, out=print):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--record', action='store_true')
    parser.add_argument('--server', help='The large-file address to ask (default: the one .lfsconfig names)')
    parser.add_argument('--root', default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root)
    today = datetime.date.today().isoformat()
    try:
        address = args.server or lfs_address(root)
        try:
            _listed_address, entries = read_list(root)
        except Unreadable:
            if not args.record:
                raise
            entries = {}
        if args.record:
            found = pointers_beyond_release(root)
            for path in list(entries):
                if path not in found:
                    out('dropped (no longer a pointer beyond the release): %s' % path)
                    del entries[path]
            asked = {path: found[path] for path in found}
        else:
            asked = {path: entries[path][:2] for path in entries}
        if not asked:
            out('No large-file pointer to ask about')
            if args.record:
                write_list(root, address, entries)
            return 0
        served = ask(address, asked.values())
    except Unreadable as error:
        out('check_lfs_served: %s' % error)
        return 2
    except OSError as error:
        out('check_lfs_served: %s' % error)
        return 2
    missing = [(path, served[oid]) for path, (oid, _size) in sorted(asked.items()) if served[oid] is not True]
    for path, why in missing:
        out('NOT SERVED: %s (%s)' % (path, why))
    if args.record:
        for path, (oid, size) in asked.items():
            if served[oid] is True:
                entries[path] = (oid, size, today)
        write_list(root, address, entries)
        out('Recorded: %d pointers served by %s, %d not' % (len(asked) - len(missing), address, len(missing)))
        return 1 if missing else 0
    out('%d listed pointers asked at %s: %d served, %d not' %
        (len(asked), address, len(asked) - len(missing), len(missing)))
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
