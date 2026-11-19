# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""`check_publishable.sh` on a branch that holds upstream releases (ROUND7 U1 B3, P1 to P4), and on
one that records none (as `ipad/main`), with made-up histories in a temporary repository:

    upstream:  r1 -- r2                (another author; tagged releases)
    ours:      f0 -- f1 -- M1 ------------- M2 -- R2      (the owner)
                           (record r1)     /     (record r2)
                                  S -----'  (synthetic: r2's tree, parent r1)
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'release/ios/check_publishable.sh'
OWNER = 'owner@users.noreply.github.com'
UPSTREAM = 'dev@upstream.example.org'
# A home path in a file of upstream's that the branch never changes (written in two parts, so that
# this file holds none itself).
HOME_IN_UPSTREAM = 'built in /Users/' + 'someone/x\n'


class Repo:
    def __init__(self, path):
        self.path = path
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', OWNER)
        self.git('config', 'user.name', 'Owner')

    def git(self, *args, email=OWNER, data=None):
        env = dict(os.environ, GIT_AUTHOR_NAME='A', GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_NAME='A',
                   GIT_COMMITTER_EMAIL=email)
        return subprocess.run(['git', *args], cwd=self.path, env=env, input=data, capture_output=True,
                              text=True, check=True).stdout.strip()

    def write(self, files):
        for name, text in files.items():
            path = Path(self.path) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.git('add', '-A')

    def commit(self, message, files=None, email=OWNER):
        if files:
            self.write(files)
        self.git('commit', '-q', '--allow-empty', '-m', message, email=email)
        return self.git('rev-parse', 'HEAD')


class ReleasesTest(unittest.TestCase):
    def build(self, synthetic_email=OWNER, synthetic_extra=None, upstream_text='release two\n'):
        """The history above; returns (repo, base, tip) and keeps the commits on self."""
        self.tmp = tempfile.TemporaryDirectory()
        repo = Repo(self.tmp.name)
        # Upstream: two releases, by another author. Release 1 carries a home path in a file we
        # never change: upstream's, not read.
        self.r1 = repo.commit('Release 1', {'core.c': 'one\n', 'docs/old.txt': HOME_IN_UPSTREAM},
                              email=UPSTREAM)
        self.r2 = repo.commit('Release 2', {'core.c': upstream_text}, email=UPSTREAM)
        # Ours, from an older root (the fork's base), then the record of release 1.
        repo.git('checkout', '-q', '--orphan', 'ours')
        repo.git('rm', '-rq', '--cached', '.')
        for name in ('core.c', 'docs/old.txt'):
            (Path(repo.path) / name).unlink()
        self.base = repo.commit('Fork base', {'core.c': 'one\n', 'docs/old.txt': HOME_IN_UPSTREAM})
        self.f1 = repo.commit('iPad change', {'ipad.c': 'ipad\n'})
        repo.git('merge', '-q', '-s', 'ours', '--allow-unrelated-histories', '-m', 'Record: release 1', self.r1)
        self.m1 = repo.git('rev-parse', 'HEAD')
        # The synthetic step: release 2's tree on release 1.
        tree = repo.git('rev-parse', self.r2 + '^{tree}')
        if synthetic_extra:
            repo.git('checkout', '-q', self.r2)
            repo.write(synthetic_extra)
            tree = repo.git('write-tree')
            repo.git('checkout', '-q', '-f', 'ours')
        self.synthetic = repo.git('commit-tree', tree, '-p', self.r1, '-m', 'Release 1 to 2 as one step',
                                  email=synthetic_email)
        repo.git('merge', '-q', '--no-ff', '-m', 'Merge the synthetic step', self.synthetic)
        repo.git('merge', '-q', '-s', 'ours', '-m', 'Record: release 2', self.r2)
        repo.commit('Record the releases', {'release/ios/upstream_base.txt':
                                            'release r1 %s\nrelease r2 %s synthetic %s\n' %
                                            (self.r1, self.r2, self.synthetic)})
        self.repo = repo
        return repo

    def tearDown(self):
        if hasattr(self, 'tmp'):
            self.tmp.cleanup()

    def check(self, tip='HEAD', base=None):
        result = subprocess.run(['sh', str(SCRIPT), base or self.base, tip], cwd=self.repo.path,
                                capture_output=True, text=True)
        return result.returncode, result.stdout

    # P1, P2: the recorded releases' commits are upstream's; ours are checked.
    def test_branch_with_releases_passes(self):
        self.build()
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn('Recorded releases: r1 r2; synthetic steps: 1', out)
        self.assertIn('upstream commits not held to the identity', out)
        self.assertIn('Publishable', out)

    def test_foreign_commit_of_ours_fails(self):
        repo = self.build()
        repo.commit('Someone else', {'ipad.c': 'other\n'}, email='someone@example.com')
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('author or committer other than user.email', out)

    def test_synthetic_commit_is_held_to_the_identity(self):
        self.build(synthetic_email='someone@example.com')
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(self.synthetic[:7], out)

    # P3: what differs from the newest release is read; what is upstream's is not.
    def test_private_string_beyond_the_release_fails(self):
        repo = self.build()
        repo.commit('Notes', {'notes.txt': 'see /Users/' + 'someone/Desktop\n'})
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('notes.txt holds a home path', out)

    def test_lfs_pointer_beyond_the_release_fails(self):
        repo = self.build()
        repo.commit('Data', {'data.bin': 'version https://git-lfs.github.com/spec/v1\noid sha256:%s\nsize 3\n' % ('0' * 64)})
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('data.bin differs from the newest release and is a Git LFS pointer', out)

    def test_lfs_pointer_on_the_served_list_passes(self):
        """ROUND7 R7-16, U1 C4: a pointer beyond the release passes when lfs_served.txt lists its path
        and object id; a made-up one that is not listed (or listed with another id) still fails."""
        repo = self.build()
        oid = '1' * 64
        # Inherited, as the real ones: added below the fork's base, so no commit of ours adds it (a
        # commit of ours that adds a pointer still fails, rule 1).
        below = repo.commit('Inherited data', {'data.bin': 'version https://git-lfs.github.com/spec/v1\n'
                                                           'oid sha256:%s\nsize 3\n' % oid})
        repo.commit('The list', {'release/ios/lfs_served.txt': 'address https://lfs.example.invalid\n'
                                                               'data.bin %s 3 2026-11-19\n' % oid})
        code, out = self.check(base=below)
        self.assertEqual(code, 0, out)
        self.assertIn('(1 pointers served by Blender\'s server and listed, 0 not)', out)
        below = repo.commit('Inherited other data', {'other.bin': 'version https://git-lfs.github.com/spec/v1\n'
                                                                  'oid sha256:%s\nsize 3\n' % ('2' * 64)})
        repo.commit('A wrong list', {'release/ios/lfs_served.txt': 'address https://lfs.example.invalid\n'
                                                                   'data.bin %s 3 2026-11-19\n'
                                                                   'other.bin %s 3 2026-11-19\n' % (oid, '3' * 64)})
        code, out = self.check(base=below)
        self.assertEqual(code, 1, out)
        self.assertIn('other.bin differs from the newest release and is a Git LFS pointer not on lfs_served.txt', out)

    def test_private_message_of_ours_fails(self):
        repo = self.build()
        repo.commit('Built in /Users/' + 'someone/build')
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('message of', out)

    # P4: nothing hides in a synthetic step.
    def test_synthetic_step_with_more_than_the_release_fails(self):
        self.build(synthetic_extra={'hidden.txt': 'not upstream\n'})
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('does not have exactly r2\'s tree', out)

    def test_recorded_release_not_in_the_history_fails(self):
        repo = self.build()
        repo.commit('Wrong record', {'release/ios/upstream_base.txt': 'release r9 %s\n' % ('1' * 40)})
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('release r9', out)

    # The old range, on a history that records no release (as `ipad/main`): as before.
    def test_history_without_records_behaves_as_before(self):
        self.tmp = tempfile.TemporaryDirectory()
        repo = Repo(self.tmp.name)
        self.base = repo.commit('Base', {'a.txt': 'a\n'})
        repo.commit('Ours', {'b.txt': 'b\n'})
        self.repo = repo
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn('Checking 1 commits above', out)
        self.assertNotIn('Recorded releases', out)
        repo.commit('Upstream-looking, but no record', {'c.txt': 'c\n'}, email=UPSTREAM)
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn('author or committer other than user.email', out)


if __name__ == '__main__':
    unittest.main()
