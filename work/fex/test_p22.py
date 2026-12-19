import csv
import io
from pathlib import Path
import tempfile
import unittest

from p22 import align, EVENT, MS, read, report


def capture():
    # A 100 ms offset. The submission crosses the beginning of the host stall.
    return b''.join(EVENT.pack(t*MS, MS, k, 0, i)
                    for i, (t,k) in enumerate((t,k) for t in (500, 25900, 25930, 61000)
                                               for k in (b'B', b'E', b'S')))


class P22(unittest.TestCase):
    def test_align_and_reject_missing_data(self):
        blob = capture()
        for bad in (blob[:-1], blob[16:], blob[:48]+blob[64:], blob[:-48], blob[:13]+b'\1'+blob[14:]):
            with self.assertRaises(ValueError):
                read(io.BytesIO(bad), 900*MS, 60900*MS)
        self.assertIsNone(align([0,10,20], 6, 16, (0,2)))

    def test_layer_at_proton_launch(self):
        from p22_stage import runtime_wrapper
        import os
        import subprocess
        import sys

        wrapper = runtime_wrapper()
        with tempfile.TemporaryDirectory() as home:
            layer = Path(home)/'mf32/p22.test'
            layer.mkdir(parents=True)
            env = dict(os.environ, HOME=home, STEAM_COMPAT_DATA_PATH=home, TCM_P22_DIR=str(layer),
                       VK_LAYER_PATH='/existing', VK_INSTANCE_LAYERS='OTHER')
            cmd = [sys.executable, '-B', '-', sys.executable, '-c',
                   "import os; print(os.environ['VK_LAYER_PATH'], os.environ['VK_INSTANCE_LAYERS'])"]
            missing = subprocess.run(cmd, input=wrapper, env=env, capture_output=True)
            self.assertEqual(missing.returncode, 1)
            self.assertEqual(missing.stdout, b'')
            (layer/'p22.json').write_text('{}')
            ok = subprocess.run(cmd, input=wrapper, env=env, capture_output=True, check=True)
            self.assertEqual(ok.stdout.decode().strip(), f'{layer}:/existing VK_LAYER_TCM_p22:OTHER')
            control = runtime_wrapper(enable_layer=False)
            off = subprocess.run(cmd, input=control, env=env, capture_output=True, check=True)
            self.assertEqual(off.stdout.decode().strip(), f'{layer}:/existing OTHER')

    def test_p22d_scene_alignment(self):
        from p22d import alignment
        signal = [(i*i+7*i) % 997 for i in range(591)]
        for shift in (-2, 0, 59):
            score, offset = alignment(signal, signal[-shift:]+signal[:-shift])
            self.assertEqual(offset, shift)
            self.assertAlmostEqual(score, 1)
        with self.assertRaises(ValueError):
            alignment(signal, [1]*591)

    def test_only_complete_scene_candidates(self):
        from p22d import alignment
        ref = [(i*i+7*i) % 997 for i in range(591)]
        run = ref[-7:]+ref[:-7]
        run[146] = run[156] = None
        self.assertEqual(alignment(ref, run)[1], 7)
        run[216] = None
        with self.assertRaises(ValueError):
            alignment(ref, run)
        run[350] = None
        with self.assertRaises(ValueError):
            alignment(ref, run)

    def test_report(self):
        with tempfile.TemporaryDirectory() as path:
            d = Path(path)
            (d/'marks').write_text('0 1')
            (d/'guest.p22').write_bytes(capture())
            lines = [f'perf: p6-clock {t*MS} {t-100}' for t in range(0, 63000, 1000)]
            lines += ['perf: slow-flush-us 26050000 gap-us=50000',
                      'perf: p6-submit 25998000000 26030000000 26030000001']
            lines += [f'perf: p6-ns {t*MS} {t*MS} 0 {max(26020,t)}' for t in range(26000,26050,5)]
            (d/'vm.stderr').write_text('\n'.join(lines)+'\n')
            out = io.StringIO()
            report(d, out)
            rows = {r['stage']:r for r in csv.DictReader(io.StringIO(out.getvalue()))}
            self.assertEqual(float(rows['begin']['duration_ms']), 30)
            self.assertEqual(float(rows['end_return']['from_ms']), 1)
            self.assertEqual(float(rows['submit']['max_submit_call_ms']), 1)
            self.assertEqual(float(rows['submit_return']['to_ms']), 31)
            self.assertEqual(float(rows['venus_flat']['duration_ms']), 20)
            self.assertEqual(float(rows['host_submit']['duration_ms']), 32)
            (d/'vm.stderr').write_text('\n'.join(lines[63:])+'\n')
            out = io.StringIO()
            report(d, out, host_only=True)
            self.assertEqual(len(out.getvalue().splitlines()), 3)
            with self.assertRaises(ValueError):
                report(d, io.StringIO())
