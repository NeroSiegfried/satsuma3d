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

# The previous set (Blender 5.1.2's pins), read only: a sibling of this checkout or of `blender53`
# (`$WS/blender/lib/ios_arm64`). The set U2 built: `$WS/lib53_ios_arm64`, beside the checkout.
PREVIOUS_SETS = [ROOT / 'lib/ios_arm64', ROOT.parent / 'blender/lib/ios_arm64']
BUILT_SETS = [ROOT.parent / 'lib53_ios_arm64']
PREVIOUS_COMMIT = 'f9d24920ccc312b254a86ab4ba2d596b6a8ba9cb'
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

    # U2: where each folder comes from (R7-12), the harvest that writes it, and the check that reads it.
    def harvest_fixture(self):
        release = self.dir / 'build/Release'
        (release / 'png/lib/cmake/PNG').mkdir(parents=True)
        (release / 'png/lib/libpng.a').write_bytes(b'\0archive')
        (release / 'png/lib/cmake/PNG/PNGConfig.cmake').write_text(
            'set(PNG_INCLUDE "%s/png/include")\nset(Z "%s/zlib/lib/libz.a")\n' % (release, release))
        (release / 'png/lib/pkgconfig').mkdir()
        (release / 'png/lib/pkgconfig/libpng.pc').write_text('prefix=%s/png\n' % release)
        (release / 'png/share').mkdir()
        (release / 'png/share/sysconfig.py').write_text("BUILD = '%s/png/src'\n" % (self.dir / 'build'))
        (release / 'tiff').mkdir()  # built by the builder, in no line of the record: not harvested
        (release / 'tiff/x').write_text('x')
        return release

    def origin_record(self, extra=''):
        self.record(identity='stamp built-here-1',
                    extra='built png\ncarried zlib from %s because same pin and recipe\n%s' % (self.commit, extra))

    def harvest(self, release, out_dir, carry_from=None):
        import harvest_library_set
        with redirect_stdout(io.StringIO()):
            harvest_library_set.harvest(release, out_dir, self.source, carry_from or self.libdir)

    def test_harvest_composes_relocates_and_stamps(self):
        release = self.harvest_fixture()
        self.origin_record()
        new = self.dir / 'new'
        self.harvest(release, new)
        self.assertEqual(sorted(p.name for p in new.iterdir()), ['.satsuma_library_set', 'png', 'zlib'])
        config = (new / 'png/lib/cmake/PNG/PNGConfig.cmake').read_text()
        self.assertNotIn(str(release), config)
        self.assertIn('${CMAKE_CURRENT_LIST_DIR}/../../../../png/include', config)
        self.assertIn('${pcfiledir}/../../../png', (new / 'png/lib/pkgconfig/libpng.pc').read_text())
        # Other files keep the build root they name (a neutral root, README; U2b).
        self.assertIn("'%s/png/src'" % (self.dir / 'build'), (new / 'png/share/sysconfig.py').read_text())
        self.assertEqual((new / 'png/lib/libpng.a').read_bytes(), b'\0archive')
        stamp = (new / '.satsuma_library_set').read_text()
        self.assertIn('built png\n', stamp)
        self.assertIn('carried zlib from %s\n' % self.commit, stamp)
        status, out = self.run_check(new)
        self.assertEqual(status, 0, out)
        self.assertIn('Origins: 1 folders built here, 1 carried from the old set', out)

    def test_check_refuses_a_stamp_that_disagrees_or_a_stray_folder(self):
        release = self.harvest_fixture()
        self.origin_record()
        new = self.dir / 'new'
        self.harvest(release, new)
        stamp = new / '.satsuma_library_set'
        stamp.write_text(stamp.read_text().replace('built png', 'carried png from %s' % self.commit))
        status, out = self.run_check(new)
        self.assertEqual(status, 1, out)
        self.assertIn('png: the record says built, the stamp says carried', out)
        stamp.write_text(stamp.read_text().replace('carried png from %s' % self.commit, 'built png'))
        (new / 'stray').mkdir()
        status, out = self.run_check(new)
        self.assertEqual(status, 1, out)
        self.assertIn('stray: a folder in the set that no `built` or `carried` line accounts for', out)

    def test_harvest_refusals(self):
        import harvest_library_set
        release = self.harvest_fixture()
        self.origin_record()
        busy = self.dir / 'busy'
        (busy / 'old').mkdir(parents=True)
        with self.assertRaisesRegex(harvest_library_set.Refused, 'not empty'):
            self.harvest(release, busy)
        listed = self.dir / 'listed'  # the builder's configure writes deps.md there: kept
        listed.mkdir()
        (listed / 'deps.md').write_text('# Blender Library Dependencies\n')
        self.harvest(release, listed)
        self.assertTrue((listed / 'deps.md').is_file())
        with self.assertRaisesRegex(harvest_library_set.Refused, 'the old set'):
            self.harvest(release, self.dir / 'a', carry_from=self.dir / 'build')
        self.record(identity='stamp built-here-1',
                    extra='built png\nbuilt zlib\n')  # zlib is not in the builder's output
        with self.assertRaisesRegex(harvest_library_set.Refused, 'zlib is built'):
            self.harvest(release, self.dir / 'b')
        self.origin_record()
        (release / 'png/share/notes.txt').write_text('made in %s/somewhere\n' % Path.home())
        with self.assertRaisesRegex(harvest_library_set.Refused, '1 files of the set hold the home folder'):
            self.harvest(release, self.dir / 'c')
        self.assertFalse((self.dir / 'c/.satsuma_library_set').exists())

    def test_harvest_refuses_any_file_holding_the_home_folder(self):
        """U2b: binary or text, built or carried; the count and up to ten files are named."""
        import harvest_library_set
        release = self.harvest_fixture()
        self.origin_record()
        clean = self.dir / 'clean'
        self.harvest(release, clean)
        self.assertEqual(harvest_library_set.files_holding_home(clean), [])
        for n in range(12):  # archives keep the folder they were built in (`__FILE__`)
            (release / ('png/lib/part%02d.a' % n)).write_bytes(b'\0\x01obj\0%s/src/x.c\0' % str(Path.home()).encode())
        with self.assertRaises(harvest_library_set.Refused) as refused:
            self.harvest(release, self.dir / 'dirty')
        message = str(refused.exception)
        self.assertIn('12 files of the set hold the home folder', message)
        self.assertEqual(message.count('part'), 10)
        self.assertFalse((self.dir / 'dirty/.satsuma_library_set').exists())
        # A made-up home, so the finder itself is shown to read binary files.
        tree = self.dir / 'tree'
        (tree / 'a').mkdir(parents=True)
        (tree / 'a/lib.a').write_bytes(b'\0\0/home/someone/build\0')
        (tree / 'a/ok.a').write_bytes(b'\0\0/opt/satsuma/deps_ios\0')
        self.assertEqual(harvest_library_set.files_holding_home(tree, '/home/someone'), ['a/lib.a'])

    def test_origin_lines_must_cover_every_library_and_need_a_stamp(self):
        self.record(identity='stamp built-here-1', extra='built png\n')
        self.assertEqual(self.run_check()[0], 2)  # zlib has no line
        self.record(extra='built png\nbuilt zlib\n')  # a git identity with origin lines
        self.assertEqual(self.run_check()[0], 2)
        self.record(identity='stamp built-here-1', extra='built png\ncarried zlib from abc\n')  # no reason
        self.assertEqual(self.run_check()[0], 2)

    # Against the real data (ROUND7 U1 B1, U2): the previous set, the set built here, this source.
    def test_previous_set_is_not_this_sources(self):
        real = next((path for path in PREVIOUS_SETS if (path / '.git').exists()), None)
        if real is None:
            self.skipTest('no checked-out previous iOS library set beside this checkout')
        out = io.StringIO()
        with redirect_stdout(out):
            status = check_library_set.check(real, ROOT)
        self.assertEqual(status, 1, out.getvalue())
        self.assertIn('has no .satsuma_library_set', out.getvalue())

    def test_built_set_is_this_sources(self):
        real = next((path for path in BUILT_SETS if (path / check_library_set.STAMP).is_file()), None)
        if real is None:
            self.skipTest('no stamped iOS library set beside this checkout')
        out = io.StringIO()
        with redirect_stdout(out):
            status = check_library_set.check(real, ROOT)
        self.assertEqual(status, 0, out.getvalue())
        import harvest_library_set  # U2b: built under a neutral root, no file holds a home folder
        self.assertEqual(harvest_library_set.files_holding_home(real), [])

    def test_the_twelve_are_built_here_at_the_pins(self):
        record = check_library_set.parse_record((ROOT / check_library_set.RECORD).read_text())
        pins = check_library_set.parse_pins((ROOT / check_library_set.VERSIONS).read_text())
        folders = {name: (folder, pins[variable] == version)
                   for name, folder, variable, version in record['libraries']}
        for name in TWELVE:
            self.assertEqual(folders[name], (name if name != 'python' else 'python', True), name)
            self.assertIn(folders[name][0], record['built'], name)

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
        self.assertEqual(record['identity'], ('stamp', 'satsuma-ios-arm64-5.3.0-u2b'))
        # Every folder of the previous set is built here or carried from it (U2, R7-12).
        self.assertEqual({commit for commit, _why in record['carried'].values()}, {PREVIOUS_COMMIT})
        previous = next((path for path in PREVIOUS_SETS if (path / '.git').exists()), None)
        if previous is not None:
            self.assertEqual(sorted(record['built'] + list(record['carried'])),
                             sorted(p.name for p in previous.iterdir() if p.is_dir() and p.name != '.git'))


if __name__ == '__main__':
    unittest.main()
