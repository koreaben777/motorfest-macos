from hashlib import sha256
import io
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import p12
import p12_guest as capture
from p7_stage import build, trial_loading


class Details(unittest.TestCase):
    def test_packages(self):
        for mode in ('p12', 'p13'):
            profile = None
            if mode == 'p13':
                from p7_stage import HERE
                base = (HERE.parent/'install/profile').read_bytes()
                profile = base[:-1] + bytes([base[-1] ^ 1])
            play, stage = build(experiment=mode, profile=profile)
            loading = trial_loading(mode)
            for data in (loading, stage):
                self.assertIn(sha256(data).hexdigest().encode(), play)
                exec(data, {'__name__': 'fixture', '__file__': 'fixture.py'})
            if profile:
                self.assertIn(sha256(profile).hexdigest().encode(), play)
            subprocess.run(['bash', '-n'], input=play, check=True)
        with self.assertRaises(ValueError):
            build(experiment='p13')

    def test_wait_id_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch('p12_guest.os.uname') as uname:
            uname.return_value.machine = 'aarch64'
            path = Path(tmp)
            ids = {}
            self.assertEqual(capture.wait_kind(path, ids), ('unknown', None))
            (path/'wchan').write_text('hrtimer_nanosleep')
            self.assertEqual(capture.wait_kind(path, ids), ('hrtimer', None))
            for address, token in [('0xa', 1), ('0xa', 1), ('0xb', 2)]:
                (path/'syscall').write_text('98 '+address+' 0x80')
                self.assertEqual(capture.wait_kind(path, ids), ('futex', token))

    def test_pair_order_and_worker_boundaries(self):
        data = bytearray(176)
        struct.pack_into('<BBH', data, 0, 2, 1, 112)
        struct.pack_into('<I', data, 68, 7)
        self.assertEqual(capture.edge(data, 7), (None, None))
        struct.pack_into('<II', data, 168, 0x8000000b, 0x80000003)
        self.assertEqual(capture.edge(data, 7), (3, 11))
        self.assertEqual(capture.edge(data, 8), (None, None))
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)/'7'
            worker = proc/'task/8'
            worker.mkdir(parents=True)
            (worker/'stat').write_text('8 (worker) S '+'0 '*19)
            output = io.StringIO()
            gen = capture.details(proc, output, lambda: 1)
            next(gen)
            ref = []
            for i in range(5):
                (worker/'schedstat').write_text(f'{i*1000} 0 0')
                (worker/'io').write_text(f'rchar: {i*9}\nread_bytes: {i*7}\n')
                gen.send((i*20000000, 'runnable', data))
                if i:
                    ref.append((i*20000000, 20000000, 0 if i==3 else 42))
            path = proc/'guest.p12'
            path.write_text(output.getvalue())
            rows = p12.read(path, ref)
            self.assertEqual(len(p12.HEADER), len(p12.window(rows)))
            v = dict(zip(p12.HEADER, p12.window(rows)))
            self.assertEqual((v['worker_read_bytes'], v['worker_cpu_ms']), (21, .003))
            self.assertEqual((v['edge_hits'], v['edge_from'], v['edge_to']), (3, 3, 11))
            self.assertIsNone(dict(zip(p12.HEADER, p12.window(rows[1:])))['worker_cpu_ms'])
            with self.assertRaises(ValueError):
                p12.read(path, ref[1:])
