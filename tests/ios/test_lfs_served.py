# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""`release/ios/check_lfs_served.py` (ROUND7 U1 C4, R7-16) against a local stand-in for a large-file
server: served, not served, unreachable; `--record` adds only what the server serves; it sends the
object ids and sizes and nothing else. And `build_testflight.sh` asks it before archiving, with no
way around it."""

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'release/ios'))
import check_lfs_served  # noqa: E402

SERVED, NOT_SERVED = 'a' * 64, 'b' * 64


class StandIn(BaseHTTPRequestHandler):
    requests = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        StandIn.requests.append((self.path, dict(self.headers), body))
        objects = []
        for item in body['objects']:
            if item['oid'] == SERVED:
                objects.append(dict(item, actions={'download': {'href': 'http://example.invalid/x'}}))
            else:
                objects.append(dict(item, error={'code': 404, 'message': 'Object does not exist'}))
        data = json.dumps({'transfer': 'basic', 'objects': objects}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/vnd.git-lfs+json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def pointer(oid, size):
    return 'version https://git-lfs.github.com/spec/v1\noid sha256:%s\nsize %d\n' % (oid, size)


class LfsServedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), StandIn)
        cls.address = 'http://127.0.0.1:%d/lfs' % cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        StandIn.requests.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid',
                   GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.invalid')
        self.git = lambda *a: subprocess.run(['git', '-C', str(self.root), '-c', 'core.hooksPath=/dev/null', *a],
                                            check=True, capture_output=True, text=True, env=env).stdout.strip()
        self.git('init', '-q')
        (self.root / 'core.c').write_text('one\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'release')
        release = self.git('rev-parse', 'HEAD')
        (self.root / 'release/ios').mkdir(parents=True)
        (self.root / 'release/ios/upstream_base.txt').write_text('release r1 %s\n' % release)
        (self.root / '.lfsconfig').write_text('[lfs]\n\turl = %s\n' % self.address)
        (self.root / 'art.png').write_text(pointer(SERVED, 1234))
        self.git('add', '.')
        self.git('commit', '-qm', 'ours')

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_lfs_served.main(['--root', str(self.root), *args])
        return code, out.getvalue()

    def test_record_then_served(self):
        code, out = self.run_check('--record')
        self.assertEqual(code, 0, out)
        listed = (self.root / check_lfs_served.LIST).read_text()
        self.assertIn('address %s' % self.address, listed)
        self.assertRegex(listed, r'art\.png %s 1234 \d{4}-\d\d-\d\d' % SERVED)
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn('1 served, 0 not', out)

    def test_sends_object_ids_and_sizes_only(self):
        self.run_check('--record')
        path, headers, body = StandIn.requests[-1]
        self.assertEqual(path, '/lfs/objects/batch')
        self.assertEqual(body, {'operation': 'download', 'transfers': ['basic'],
                                'objects': [{'oid': SERVED, 'size': 1234}]})
        self.assertEqual(headers['User-Agent'], check_lfs_served.CLIENT)
        self.assertEqual(headers['Content-Type'], 'application/vnd.git-lfs+json')

    def test_not_served_is_named_and_not_recorded(self):
        (self.root / 'gone.bin').write_text(pointer(NOT_SERVED, 99))
        self.git('add', '.')
        self.git('commit', '-qm', 'another')
        code, out = self.run_check('--record')
        self.assertEqual(code, 1, out)
        self.assertIn('NOT SERVED: gone.bin (Object does not exist)', out)
        self.assertNotIn('gone.bin', (self.root / check_lfs_served.LIST).read_text())
        # A list that names it (written by hand) fails the check.
        with open(self.root / check_lfs_served.LIST, 'a') as f:
            f.write('gone.bin %s 99 2026-01-01\n' % NOT_SERVED)
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn('NOT SERVED: gone.bin', out)

    def test_unreachable_server(self):
        self.run_check('--record')
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        code, out = self.run_check('--server', 'http://127.0.0.1:%d/lfs' % port)
        self.assertEqual(code, 2, out)
        self.assertIn('could not ask', out)

    def test_no_list_cannot_be_checked(self):
        code, out = self.run_check()
        self.assertEqual(code, 2, out)

    def test_build_testflight_asks_before_archiving(self):
        build = (ROOT / 'release/ios/build_testflight.sh').read_text()
        self.assertLess(build.index('step lfs'), build.index('step archive'))
        self.assertIn('if ! "$python" -B "$release/check_lfs_served.py"', build)
        self.assertNotRegex(build, r'(SKIP|ALLOW|IGNORE|FORCE)_?LFS')

    def test_this_tree_lists_every_pointer_beyond_the_release(self):
        found = check_lfs_served.pointers_beyond_release(ROOT)
        _address, listed = check_lfs_served.read_list(ROOT)
        self.assertEqual({path: entry[:2] for path, entry in listed.items()}, found)


if __name__ == '__main__':
    unittest.main()
