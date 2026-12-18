import hashlib
from pathlib import Path
import struct
import subprocess
import unittest
from unittest.mock import patch

from p6 import MS, guest_stats
from p6_guest import counters, delta, wait_game
from p7_stage import HERE, build


class P7(unittest.TestCase):
    def test_single_variable_trials(self):
        base, stage = build(experiment='baseline')
        for mode in ('baseline', 'mtrack', 'disk'):
            play, sampler = build(experiment=mode)
            self.assertEqual(len(sampler), len(stage))
            self.assertEqual(b"with_suffix('.flags')" in sampler, mode != 'baseline')
            self.assertIn(hashlib.sha256(sampler).hexdigest().encode(), play)
            compile(sampler, 'stage.py', 'exec')
            self.assertEqual(len(play), len(base))
            self.assertNotIn(b'finish.py', play)
            self.assertNotIn(b'chrt', play)
            self.assertIn(b'--p9', play)
            self.assertIn(b'FEX_SMCCHECKS=' + (b'mtrack' if mode == 'mtrack' else b'full'), play)
            self.assertIn(b'FEX_DISKCACHE=' + (b'1' if mode == 'disk' else b'0'), play)
            self.assertEqual(b'trial-$digest' in play, mode == 'disk')
            subprocess.run(['bash', '-n'], input=play, check=True)
        for kwargs in ({'compare': True}, {'slice_ns': 2000000}):
            with self.assertRaises(ValueError):
                build(experiment='disk', **kwargs)

    def test_roles_and_comparison(self):
        roles = {3: 0, 5: 2}
        old = {i: (1, 1) for i in (3, 5, 7)}
        new = {i: (i+1, 2) for i in old}
        self.assertEqual(delta(old, new, 2, roles), (15, 3, 3, 1, 5, 1, 7, 1))
        self.assertEqual(delta(old, new, 2, {9: 0}), (15, 3)+(None,)*6)
        self.assertEqual(delta(old, {}, 2, roles), (None,)*8)
        play, stage = build(compare=True)
        self.assertNotIn(b'finish.py', play)
        self.assertIn(b'exec "${args[@]}"', play)
        self.assertIn(b'--p9', play)
        self.assertIn(hashlib.sha256(stage).hexdigest().encode(), play)
        subprocess.run(['bash', '-n'], input=play, check=True)
        with self.assertRaises(ValueError):
            build(2000000, compare=True)

    def test_jit_fields_and_missing_samples(self):
        header = struct.pack('<BBH60x', 2, 1, 112)
        slot = struct.pack('<II13Q', 0, 3, *range(13))
        self.assertEqual(counters(header+slot), {3: (0, 8, 5, 6, 7, 3)})
        for bad in (header+slot[:-1], header+slot*2, bytes(64)+slot):
            self.assertEqual(counters(bad), {})
        self.assertEqual(delta({3:(5, 1)}, {3:(4, 3)}), (None, None))
        clocks = [(1000*MS, 100*MS), (2000*MS, 1100*MS)]
        rows = [(t*MS, 20*MS, MS, 0, None, None, 24, 5, 2, 3, 4, 1) for t in (220, 240)]
        self.assertEqual(guest_stats(clocks, rows, 1100*MS, 1140*MS),
                         (40, 2, 0, None, None, 48, 10, 4, 6, 8, 2))
        self.assertEqual(guest_stats([], rows, 0, 1), (None,)*11)

    def test_wait_past_bootstrap(self):
        with patch('p6_guest.loading.game', side_effect=[Path('1'), None, Path('2'), Path('2')]), \
             patch('p6_guest.time.monotonic', side_effect=[0, 1, 17, 50, 76]), \
             patch('p6_guest.os.getppid', return_value=123), patch('p6_guest.time.sleep'):
            self.assertEqual(wait_game(), Path('2'))

    def test_trial_slots_and_manual_exit(self):
        for ns in (0, 2000000):
            play, stage = build(ns)
            self.assertEqual(len(play), (HERE / 'play.sh').stat().st_size)
            self.assertEqual(len(stage), (HERE / 'stage.py').stat().st_size)
            self.assertIn(hashlib.sha256(stage).hexdigest().encode(), play)
            self.assertNotIn(b'finish.py', play)
            self.assertEqual(b'chrt -o' in play, bool(ns))
            subprocess.run(['bash', '-n'], input=play, check=True)
            compile(stage, 'stage.py', 'exec')
