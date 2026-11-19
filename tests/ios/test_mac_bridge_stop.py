# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""A Mac harness run stopped by the clock is diagnosed, never only timed (ROUND7 U1 C2):
`mac_bridge_check.py` samples the process before it stops it and reads the main thread. A main
thread in a modal loop is "blocked" (exit 4) with the frame that names the dialog; anything else a
timeout (exit 3). On recorded stacks: the "reopen windows?" alert that held every launch on
2026-11-19, and a made-up one of a run busy drawing."""

import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2] / 'source/blender/windowmanager/native_ui/tests'
sys.path.insert(0, str(TESTS))
import mac_bridge_check  # noqa: E402


class StopDiagnosisTest(unittest.TestCase):
    def frames(self, name):
        return mac_bridge_check.main_thread_frames((TESTS / 'stacks' / name).read_text())

    def test_reopen_windows_alert_is_blocked(self):
        frames = self.frames('blocked_reopen_windows.txt')
        self.assertEqual(frames[0], 'start')
        self.assertIn('-[NSAlert runModal]', frames)
        status, frame = mac_bridge_check.classify_stop(frames)
        self.assertEqual(status, 'blocked')
        self.assertEqual(frame, '-[NSPersistentUIRestorer promptToIgnorePersistentStateWithCrashHistory:]')

    def test_busy_run_is_a_timeout(self):
        status, frame = mac_bridge_check.classify_stop(self.frames('timeout_drawing.txt'))
        self.assertEqual((status, frame), ('timeout', '__psynch_cvwait'))

    def test_window_modal_without_an_alert_is_blocked(self):
        frames = ['start', 'main', 'blender::WM_main(blender::bContext*)', 'MyPanel showSheet',
                  '-[NSApplication runModalForWindow:]', '_NSTryRunModal']
        self.assertEqual(mac_bridge_check.classify_stop(frames), ('blocked', 'MyPanel showSheet'))

    def test_no_main_thread_reads_as_nothing(self):
        self.assertEqual(mac_bridge_check.main_thread_frames('Analysis of sampling\nnothing here\n'), [])

    def test_fixtures_hold_no_home_path(self):
        for path in (TESTS / 'stacks').iterdir():
            self.assertNotRegex(path.read_text(), r'/Users/[A-Za-z0-9._-]+/', path.name)


if __name__ == '__main__':
    unittest.main()
