from pathlib import Path
import struct
import tempfile
import unittest
from p14 import read
from p14_guest import replacements
from p7_stage import build, trial_loading, HERE


class Buffers(unittest.TestCase):
    def test_slot_and_counter(self):
        data = bytearray(176)
        struct.pack_into('<I', data, 68, 12)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'events'
            with path.open('x') as f:
                probe = replacements(f)
                next(probe)
                for t,c in [(10,0),(20,1),(30,1),(40,3)]:
                    if c:
                        struct.pack_into('<Q', data, 168, c<<55 | 511<<44 | (c*10+2))
                    probe.send((t*1000, data))
            rows, events = read(path, [(t*1000,10000) for t in (20,30,40)])
            self.assertEqual(len(rows),4)
            self.assertEqual(events,[(12000,511,0),(32000,511,1)])
            with self.assertRaises(ValueError):
                read(path, [(40000,10000)])

    def test_p14_payload(self):
        base = (HERE.parent/'install/profile').read_bytes()
        with self.assertRaises(ValueError):
            build(experiment='p14', profile=base)
        play, stage = build(experiment='p14', profile=base[:-1]+bytes([base[-1]^1]))
        env = {'__name__':'test','__file__':'stage.py'}
        exec(stage,env)
        exec(trial_loading('p14'),env)
        self.assertIn('replacements',env)
        self.assertIn(b'--p9',play)
        flag = b'FEX_DYNAMICL1CACHEINCREASECOUNTHEURISTIC=125'
        self.assertNotIn(flag, play)
        p16, probe = build(experiment='p16', profile=base[:-1]+bytes([base[-1]^1]))
        self.assertEqual(p16.count(b'export '+flag+b'\n'), 1)
        self.assertEqual(trial_loading('p16'), trial_loading('p14'))
        self.assertNotEqual(stage, probe)
        exec(probe, env)
