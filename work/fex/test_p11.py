from collections import Counter
import csv
from hashlib import sha256
import io
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import p11
import p11_guest as guest
import p19
from p6 import MS
from p7_stage import build, HERE, trial_loading


class P11(unittest.TestCase):
    def test_isolated_payload(self):
        play, stage = build(experiment='p11')
        base, original = build(experiment='baseline')
        self.assertEqual(len(stage), len(original))
        self.assertEqual(play, base.replace(sha256(original).hexdigest().encode(),
                                            sha256(stage).hexdigest().encode()))
        subprocess.run(['bash', '-n'], input=play, check=True)
        env = {'__name__': 'test', '__file__': 'stage.py'}
        exec(stage, env)
        self.assertEqual(env['snapshot']({}), {})
        self.assertEqual(env['COLUMNS'], guest.COLUMNS)
        with self.assertRaises(ValueError):
            build(experiment='p11', compare=True)

    def test_wrap_and_loss(self):
        perf = guest.Perf.__new__(guest.Perf)
        perf.ring = ring = bytearray(4160)
        perf.tail, perf.refresh, perf.ids = 56, 0, {}
        perf.load = lambda ptr, order: 104
        perf.store = lambda ptr, value, order: self.assertEqual(value.value, 104)
        struct.pack_into('=QQ', ring, 1040, 4096, 64)
        data = b''.join(struct.pack('=IHHQQ', 9, 0, 24, ip, at)
                        for ip, at in [(4096, 10), (4128, 15)])
        ring[-8:], ring[4096:4136] = data[:8], data[8:]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'maps').write_text('1000-2000 rwxp 0 00:00 0 [anon:FEXMemJIT]\n')
            self.assertEqual(list(perf.drain(root, 20)), [(10, 'J', 1), (15, 'J', 1)])
            base = (HERE.parent/'install/profile').read_bytes()
            profile = base[:-1]+bytes([base[-1]^1])
            play, stage = build(experiment='p19', profile=profile)
            old_play, old_stage = build(experiment='p16', profile=profile)
            self.assertEqual(trial_loading('p19'), trial_loading('p16'))
            self.assertEqual(play, old_play.replace(sha256(old_stage).hexdigest().encode(),
                                                     sha256(stage).hexdigest().encode()))
            env = {'__name__':'test', '__file__':'stage.py'}
            exec(stage, env)
            perf.tail, perf.refresh, perf.ids = 56, 0, {}
            drain = env['Perf'].drain
            first = list(drain(perf, root, 20))
            perf.tail = 56
            self.assertEqual(list(drain(perf, root, 21)), first)
            self.assertEqual(first, [(10, 'J', (1<<32)|2), (15, 'J', (1<<32)|3)])
        for broken in (struct.pack('=IHHQQ', 2, 0, 24, 0, 2), data[:-1]):
            with self.assertRaises(ValueError):
                list(guest.records(broken))

    def test_restricted_and_unmatched(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(guest, 'Perf', side_effect=PermissionError(1, 'perf')):
            proc = Path(tmp)/'42'
            task = proc/'task/42'
            task.mkdir(parents=True)
            (task/'stat').write_text('42 (game) name) S 1 2 3 4 5 6 7 8 9')
            (task/'wchan').write_text('futex_wait')
            path = proc/'guest.p11'
            with path.open('x') as file:
                gen = guest.probe(proc, file)
                next(gen)
                gen.send(10)
                gen.send(30)
                gen.close()
            with self.assertRaises(ValueError):
                p11.read(path, [(31, 20)])
            rows = p11.read(path, [(30, 20)])
            result = dict(zip(p11.HEADER, p11.window(rows)))
            self.assertEqual((result['perf_error'], result['futex'], result['major']), (1, 1, 0))
            self.assertIsNone(result['read_bytes'])
            self.assertIsNone(result['pc_samples'])

    def test_concentration(self):
        rows = [(11, 0, 'J', 1), (16, 0, 'J', 1), (21, 0, 'X', 2),
                (30, 20, 'runnable', 1, 2, 3, 4, 0)]
        self.assertEqual(p11.window(rows)[-6:], [3, 2, 0, 'J', 1, 2])
        self.assertEqual(p11.window([]), [None]*len(p11.HEADER))

    def test_recurrent_sites(self):
        a, b = (1<<32)|2, (1<<32)|3
        points = [(i*10**6, k) for i,k in enumerate([a,a,b,a,b,b,a])]
        self.assertEqual(list(p19.rank(points, Counter([b]))),
                         [[1,2,4,2,0,6,0], [1,3,3,1,2,5,1]])
        self.assertEqual(list(p19.rank([(1,7),(2,7)], Counter()))[0][:4], [7,None,2,0])
        with self.assertRaises(ValueError):
            p19.samples([(1,1,'sleep',0,0,0,0,-2)])

    def test_supply_boundaries(self):
        clocks = [(t*MS,t*MS) for t in (0,500,1000,1500)]
        guest = [(t*MS,20*MS,0,0,0,0,0,0,0,0,0,0,24000,n)
                 for t,n in [(910,300),(930,7),(950,4)]]
        trace = [(300*MS,20*MS,'sleep',0), (310*MS,0,'J',1),
                 (930*MS,20*MS,'sleep',0), (940*MS,0,'J',2)]
        venus = [(t*MS,t*MS,0,int(t>920)) for t in range(900,956,5)]
        buf = io.StringIO()
        p19.supply_report(csv.writer(buf), 0, 800*MS, 1200*MS,
                          [(100*MS,600*MS),(900*MS,955*MS)], venus, clocks,
                          [(898*MS,935*MS,937*MS)], guest, trace, Counter([1,2]))
        row, = csv.DictReader(io.StringIO(buf.getvalue()))
        self.assertEqual([float(row[k]) for k in ('submit_gap_ms','submit_at_ms','slow_calls',
                         'ring_flat_ms','edge_main_count','inside_main_count','startup_top_hits')],
                         [37,35,1,25,300,11,0])
        self.assertIsNone(p19.crossing(clocks, guest, 910*MS))
        self.assertIsNone(p19.crossing([(0,0),(1000*MS,997*MS)], guest, 912*MS))
        self.assertIsNone(p19.flat_ms([]))
