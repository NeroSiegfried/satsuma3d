# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Drive the device checks on a connected iPad, in one app (ROUND7 U4b).

Which app the checks drive is one setting, read here and nowhere else:
`SATSUMA_DEVICE_BUNDLE` (default `app.platypus3d.dev`, the development app). Set it to
`app.satsuma3d` for the second app. The device is `SATSUMA_DEVICE` (what `devicectl --device`
takes); it is never printed: every line `devicectl` writes is shown with it masked.

    python3 tests/ios/device.py running
    python3 tests/ios/device.py log OUT
    python3 tests/ios/device.py pull PATH OUT
    python3 tests/ios/device.py push FILE PATH
    python3 tests/ios/device.py test tests/ios/testflight_device_test.py [--terminate]
    python3 tests/ios/device.py steps "wait 15; ...; document back" [--terminate] [--env K=V ...]

`test` copies a `*_device_test.py` to `tmp/` in the app's container and launches it with
`--factory-startup --python-expr`; `steps` launches a snapshot script (`Snapshots.swift`). Both
are check launches (`PLATYPUS_SCRATCH_DOCUMENT=1`): the launcher opens a scratch copy of the
General template, never a person's document. Paths are inside the app's data container.
`--terminate` ends a running copy of the app first: only when no document is open in it, or the
next launch reads an unclean end and stays in the launcher (ROUND6 SAFE-4).
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

BUNDLE = os.environ.get('SATSUMA_DEVICE_BUNDLE', 'app.platypus3d.dev')
DEVICE = os.environ.get('SATSUMA_DEVICE', '')
# Where the session log is: builds since ROUND6 SAFE-4, then older ones.
SESSION_LOGS = ('Library/Application Support/Logs/platypus-session.log', 'tmp/platypus-session.log')


def devicectl(verb, subverb, *args, check=True):
    """`xcrun devicectl device VERB SUBVERB --device ... ARGS`, its output with the device masked."""
    if not DEVICE:
        sys.exit('device.py: set SATSUMA_DEVICE to the iPad (what devicectl --device takes)')
    result = subprocess.run(['xcrun', 'devicectl', 'device', verb, subverb, '--device', DEVICE, *args],
                            capture_output=True, text=True)
    output = (result.stdout + result.stderr).replace(DEVICE, '<device id>')
    if check and result.returncode != 0:
        sys.exit(f'device.py: devicectl {verb} {subverb} failed:\n{output}')
    return result.returncode, output


def container(direction, source, destination):
    return devicectl('copy', direction, '--domain-type', 'appDataContainer',
                     '--domain-identifier', BUNDLE, '--source', source, '--destination', destination,
                     check=False)


def running():
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / 'apps.json'
        devicectl('info', 'apps', '--bundle-id', BUNDLE, '--json-output', str(out))
        apps = json.loads(out.read_text())['result']['apps']
        if not apps:
            sys.exit(f'device.py: {BUNDLE} is not installed')
        bundle_path = apps[0]['url'].removeprefix('file://').rstrip('/')
        out = Path(folder) / 'processes.json'
        devicectl('info', 'processes', '--json-output', str(out))
        processes = json.loads(out.read_text())['result']['runningProcesses']
    return [p.get('processIdentifier') for p in processes
            if p.get('executable', '').removeprefix('file://').startswith(bundle_path + '/')]


def launch(arguments, environment, terminate):
    environment = {'PLATYPUS_SCRATCH_DOCUMENT': '1', **environment}
    options = ['--terminate-existing'] if terminate else []
    code, output = devicectl('process', 'launch', *options, '--environment-variables',
                             json.dumps(environment), BUNDLE, *(['--', *arguments] if arguments else []),
                             check=False)
    print(output.strip())
    # A locked iPad installs and refuses launches: say so and stop, never work around it.
    if code != 0:
        sys.exit(f'device.py: the launch of {BUNDLE} was refused')


def main(argv):
    if not argv:
        sys.exit(__doc__)
    command, rest = argv[0], argv[1:]
    print(f'device.py: {command} in {BUNDLE}', file=sys.stderr)
    terminate = '--terminate' in rest
    rest = [a for a in rest if a != '--terminate']
    environment = {}
    while '--env' in rest:
        at = rest.index('--env')
        key, _, value = rest[at + 1].partition('=')
        environment[key] = value
        del rest[at:at + 2]
    if command == 'running':
        pids = running()
        print(f'{BUNDLE}: ' + (f'running ({len(pids)} process)' if pids else 'not running'))
    elif command == 'log':
        for path in SESSION_LOGS:
            code, _output = container('from', path, rest[0])
            if code == 0:
                print(f'{BUNDLE}: session log {path} -> {rest[0]}')
                return
        sys.exit(f'device.py: no session log in {BUNDLE}')
    elif command in ('pull', 'push'):
        source, destination = rest[0], rest[1]
        code, output = container('from' if command == 'pull' else 'to', source, destination)
        if code != 0:
            sys.exit(f'device.py: {command} {source} failed:\n{output}')
        print(f'{BUNDLE}: {command} {source} -> {destination}')
    elif command == 'test':
        script = Path(rest[0])
        code, output = container('to', str(script), f'tmp/{script.name}')
        if code != 0:
            sys.exit(f'device.py: copying {script.name} failed:\n{output}')
        expression = (f"exec(compile(open(__import__('os').path.expanduser('~/tmp/{script.name}')).read(), "
                      f"'{script.name}', 'exec'))")
        launch(['--factory-startup', '--python-expr', expression], environment, terminate)
    elif command == 'steps':
        launch([], {'PLATYPUS_SNAPSHOT_SCRIPT': rest[0], **environment}, terminate)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
