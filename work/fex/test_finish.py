import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from finish import ExitWatch, end_session, finish_connect, save_state


class Finish(unittest.TestCase):
    @patch('finish.time.monotonic', side_effect=range(100, 2000, 31))
    @patch('finish.processes', return_value=(False, 100))
    @patch('finish.end_session')
    def test_finish_requires_timeout_same_process_and_quiet_files(self, send, procs, clock):
        with tempfile.TemporaryDirectory() as home:
            cache = Path(home)
            log = cache / 'launcher_log.txt'
            log.touch()
            watch = ExitWatch(log)
            watch.since, watch.saved, watch.ended = 0, save_state(cache), True
            for code in (0, 9, 10, 11):
                send.return_value = code
                self.assertEqual(finish_connect('tool', 100, watch, cache), code)
            send.return_value = 8
            self.assertEqual(finish_connect('tool', 101, watch, cache), 8)
            self.assertEqual(send.call_count, 5)
            send.side_effect = [8, 12]
            self.assertEqual(finish_connect('tool', 100, watch, cache), 12)
            send.assert_called_with('tool', '--finish')
            send.side_effect = None
            (cache / 'saved').touch()
            self.assertEqual(finish_connect('tool', 100, watch, cache), 8)
            self.assertEqual(send.call_count, 8)

    def test_no_action_on_replaced_log_or_early_launcher_exit(self):
        with tempfile.TemporaryDirectory() as home:
            log = Path(home) / 'launcher_log.txt'
            log.touch()
            watch = ExitWatch(log)
            end = b'PlayGame.cpp Game process ended\n'
            log.write_bytes(end)
            self.assertFalse(watch.ready(1, False, True, 0))
            self.assertFalse(watch.ready(2, True, True, 0))
            self.assertFalse(watch.ready(3, False, True, 0))
            self.assertFalse(watch.ready(65, False, True, 0))
            log.rename(log.with_suffix('.old'))
            log.write_bytes(end * 2)
            self.assertFalse(watch.ready(80, False, True, 0))
            self.assertFalse(watch.ready(150, False, True, 0))

    def test_empty_profile_after_title_exit(self):
        with tempfile.TemporaryDirectory() as home:
            cache = Path(home) / 'ProfileCache'
            with self.assertRaises(FileNotFoundError):
                save_state(cache)
            cache.mkdir()
            empty = save_state(cache)
            self.assertTrue(empty)
            (cache / 'slot').touch()
            self.assertNotEqual(empty, save_state(cache))

    @patch('finish.subprocess.run')
    def test_only_connect_helper_in_this_prefix(self, run):
        end_session('/test/proton')
        self.assertEqual(run.call_args.args[0],
                         ['/test/proton', 'runinprefix', r'Z:\home\steamos\mf32\close-connect.exe'])

    def test_only_fresh_end_after_game_and_quiet_saves(self):
        with tempfile.TemporaryDirectory() as home:
            log = Path(home) / 'launcher_log.txt'
            end = b'PlayGame.cpp Game process ended\n'
            log.write_bytes(end)
            watch = ExitWatch(log)
            self.assertFalse(watch.ready(0, True, True, 0))
            self.assertFalse(watch.ready(90, False, True, 0))
            with log.open('ab') as f:
                f.write(end)
            self.assertFalse(watch.ready(100, True, True, 0))
            self.assertFalse(watch.ready(180, False, True, 0))
            self.assertFalse(watch.ready(241, False, True, 1))
            self.assertTrue(watch.ready(301, False, True, 1))
            self.assertFalse(watch.ready(302, False, False, 1))
            with log.open('ab') as f:
                f.write(b'CloudSave upload conflict\n')
            self.assertFalse(watch.ready(400, False, True, 1))
