# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The library record and its check (ROUND7 U1 B1, L1 to L3): `release/ios/library_set.txt`,
`check_library_set.py`, `stamp_library_set.py`, and that `build_testflight.sh` and
`upload_testflight.sh` refuse what the check refuses. Made-up sets and sources in a temporary
folder; one test reads the real set and this source, when the set is there."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / 'release/ios'
sys.path.insert(0, str(RELEASE))
import check_library_set  # noqa: E402
import stamp_library_set  # noqa: E402

# The real set, read only: a sibling of this checkout or of `blender53` (`$WS/blender/lib/ios_arm64`).
REAL_SETS = [ROOT / 'lib/ios_arm64', ROOT.parent / 'blender/lib/ios_arm64']
# ROUND7 trial.md T5.1: the twelve libraries the app links whose pin 5.3.0 changes.
TWELVE = {'brotli', 'embree', 'ffmpeg', 'manifold', 'openexr', 'openimagedenoise', 'openimageio',
          'openpgl', 'png', 'sqlite', 'x265', 'python'}


def git(*args, cwd):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class LibrarySetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.source = self.dir / 'source'
        (self.source / 'release/ios').mkdir(parents=True)
        (self.source / 'build_files/build_environment/cmake').mkdir(parents=True)
        self.pins('set(ZLIB_VERSION 1.3.1)\nset(PNG_VERSION 1.6.58)\n')
        self.libdir = self.dir / 'set'
        for folder in ('zlib', 'png'):
            (self.libdir / folder).mkdir(parents=True)
            (self.libdir / folder / 'lib.a').write_text(folder)
        env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com',
                   GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')
        subprocess.run(['git', 'init', '-q', str(self.libdir)], check=True)
        subprocess.run(['git', '-C', str(self.libdir), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.libdir), 'commit', '-qm', 'set'], check=True, env=env)
        self.commit = git('rev-parse', 'HEAD', cwd=self.libdir)

    def tearDown(self):
        self.tmp.cleanup()

    def pins(self, text):
        (self.source / 'build_files/build_environment/cmake/versions.cmake').write_text(text)

    def record(self, identity=None, extra='', png='1.6.58'):
        identity = identity or 'git ' + self.commit
        (self.source / 'release/ios/library_set.txt').write_text(
            '# a made-up set\nidentity %s\nfrom a test\nlibrary zlib zlib ZLIB_VERSION 1.3.1\n'
            'library png png PNG_VERSION %s\n%s' % (identity, png, extra))

    def run_check(self, libdir=None):
        out = io.StringIO()
        with redirect_stdout(out):
            status = check_library_set.check(libdir or self.libdir, self.source)
        return status, out.getvalue()

    # L2: a set that is the record's, at the pins.
    def test_matching_checkout_passes(self):
        self.record()
        status, out = self.run_check()
        self.assertEqual(status, 0, out)
        self.assertIn('The set this source is built with', out)

    def test_each_mismatch_is_named(self):
        self.record(png='1.6.50')
        status, out = self.run_check()
        self.assertEqual(status, 1, out)
        self.assertIn('MISMATCH: png: the set has 1.6.50, the source pins 1.6.58 (PNG_VERSION)', out)
        self.assertNotIn('MISMATCH: zlib', out)

    def test_kept_library_passes_only_with_its_line(self):
        self.record(png='1.6.50', extra='kept png because rebuilt and compared, same symbols\n')
        status, out = self.run_check()
        self.assertEqual(status, 0, out)
        self.assertIn('KEPT: png', out)
        self.assertIn('kept because rebuilt and compared', out)

    def test_kept_line_without_reason_is_unreadable(self):
        self.record(png='1.6.50', extra='kept png\n')
        self.assertEqual(self.run_check()[0], 2)

    # L1: the folder is the record's set, by its commit or by its stamp.
    def test_other_commit_fails(self):
        self.record(identity='git ' + '0' * 40)
        status, out = self.run_check()
        self.assertEqual(status, 1, out)
        self.assertIn('the record names 00000000000', out)

    def test_changed_checkout_fails(self):
        self.record()
        (self.libdir / 'png/lib.a').write_text('rebuilt by hand')
        status, out = self.run_check()
        self.assertEqual(status, 1, out)
        self.assertIn('its files are changed', out)

    def test_folder_neither_checkout_nor_stamped_fails(self):
        plain = self.dir / 'plain'
        for folder in ('zlib', 'png'):
            (plain / folder).mkdir(parents=True)
        self.record()
        status, out = self.run_check(plain)
        self.assertEqual(status, 1, out)
        self.assertIn('not a git checkout', out)
        self.record(identity='stamp built-here-1')
        status, out = self.run_check(plain)
        self.assertEqual(status, 1, out)
        self.assertIn('has no .satsuma_library_set', out)

    def test_stamped_folder_passes_and_wrong_stamp_fails(self):
        built = self.dir / 'built'
        for folder in ('zlib', 'png'):
            (built / folder).mkdir(parents=True)
        stamp_library_set.stamp(built, 'built-here-1', 'abc')
        self.record(identity='stamp built-here-1')
        self.assertEqual(self.run_check(built)[0], 0)
        self.record(identity='stamp built-here-2')
        status, out = self.run_check(built)
        self.assertEqual(status, 1, out)
        self.assertIn('names built-here-1', out)

    def test_stamp_refuses_a_checkout(self):
        with self.assertRaises(SystemExit):
            stamp_library_set.stamp(self.libdir, 'x', 'abc')

    def test_missing_library_folder_fails(self):
        self.record()
        subprocess.run(['git', '-C', str(self.libdir), 'rm', '-rq', 'png'], check=True)
        status, out = self.run_check()
        self.assertEqual(status, 1, out)
        self.assertIn('no folder png in the set', out)

    def test_missing_record_or_pin_refuses(self):
        status, out = self.run_check()
        self.assertEqual(status, 2, out)
        self.record()
        self.pins('set(ZLIB_VERSION 1.3.1)\n')
        status, out = self.run_check()
        self.assertEqual(status, 2, out)
        self.assertIn('PNG_VERSION', out)

    # Against the real data (ROUND7 U1 B1): today's set and this source's versions.cmake.
    def test_today_set_against_this_source_names_the_twelve(self):
        real = next((path for path in REAL_SETS if (path / '.git').exists()), None)
        if real is None:
            self.skipTest('no checked-out iOS library set beside this checkout')
        out = io.StringIO()
        with redirect_stdout(out):
            status = check_library_set.check(real, ROOT)
        named = {line.split(':')[1].strip() for line in out.getvalue().splitlines() if line.startswith('MISMATCH')}
        if 'FFMPEG_VERSION 7.1.1' in (ROOT / check_library_set.VERSIONS).read_text():
            self.assertEqual((status, named), (0, set()), out.getvalue())
        else:
            self.assertEqual(status, 1, out.getvalue())
            self.assertEqual(named, TWELVE, out.getvalue())

    # L3: the release scripts run the check and have no way around it.
    def test_release_scripts_refuse_on_the_check(self):
        build = (RELEASE / 'build_testflight.sh').read_text()
        upload = (RELEASE / 'upload_testflight.sh').read_text()
        self.assertIn('if ! "$python" -B "$release/check_library_set.py" --libdir "$LIBDIR"', build)
        self.assertLess(build.index('step libraries'), build.index('step configure'))
        self.assertIn("'SatsumaLibrarySet': library_set", build)
        self.assertIn('check_library_set.py" --libdir "$LIBDIR" \\\n      --source-commit "$commit"', upload)
        self.assertIn('problems+=("the library check refuses', upload)
        self.assertLess(upload.index('the library check refuses'), upload.index('if [ ${#problems[@]} -gt 0 ]'))
        for script in (build, upload):
            self.assertNotRegex(script, r'(SKIP|ALLOW|IGNORE|FORCE)_?LIBR')

    def test_record_lists_every_library_the_app_links(self):
        record = check_library_set.parse_record((ROOT / check_library_set.RECORD).read_text())
        folders = {folder for _name, folder, _variable, _version in record['libraries']}
        # The 5.1.2 app's link line (ROUND7 trial, T5.1): 44 folders, Python, FlatBuffers.
        self.assertEqual(len(folders), 46)
        self.assertEqual(record['identity'], ('git', 'f9d24920ccc312b254a86ab4ba2d596b6a8ba9cb'))


if __name__ == '__main__':
    unittest.main()
