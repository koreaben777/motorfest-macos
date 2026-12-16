import unittest

from p6 import MS, activity, guest_stats, read, report
from p6_guest import delta


class P6(unittest.TestCase):
    def test_out_of_order_and_split(self):
        lines = [b'perf: p5-ns 160000000 1 2 3 4 5 6\n',
                 b'perf: p5-ns 0 1 2 3 4 5 6\n',
                 b'perf: slow-flush-us 180000 gap-us=75000\n',
                 b'perf: p5-ns 100000000 1 2 3 4 5 6\n',
                 b'perf: p5-ns 1 1 2 3 4 5 6\n',
                 b'perf: p5-ns 130000000']
        lines += [f'perf: p6-ns {t*MS} {t*MS+10} 7 {t*3}\n'.encode()
                  for t in range(100, 161, 5)]
        data = read(lines, 90*MS, 200*MS)
        row, = report(data, [], 40*MS, 90*MS, 200*MS)
        self.assertEqual(row[2:8], (60, 75, None, 55, 0, 165))
        self.assertEqual(row[8:], (None,)*6)

    def test_p6_slow_call_and_late_completion(self):
        data = read([b'perf: p6-submit 100000000 160000000 160000500\n',
                     b'perf: p6-submit 0 100000000 170000000\n'], 0, 200*MS)
        row, = report(data, [], 40*MS, 0, 200*MS)
        self.assertEqual(row[2:5], (60, None, 60))
        self.assertIsNone(row[7])

    def test_missing_or_reset_is_not_idle(self):
        for counters in ([], [(MS, MS, 0, 1), (30*MS, 30*MS, 0, 1)],
                         [(MS, MS, 0, 5), (6*MS, 6*MS, 0, 2)]):
            self.assertEqual(activity(counters, 0, counters[-1][1]+1 if counters else MS), (None,)*3)

    def test_clock_alignment_and_thread_churn(self):
        clocks = [(1000*MS, 100*MS), (2000*MS, 1100*MS)]
        guest = [(t*MS, 20*MS, 10*MS, MS, None, None, 24) for t in range(180, 281, 20)]
        self.assertEqual(guest_stats(clocks, guest, 1100*MS, 1160*MS), (60, 30, 3, None, None, 72))
        clocks[-1] = (2010*MS, 1100*MS)
        self.assertEqual(guest_stats(clocks, guest, 1100*MS, 1160*MS), (None,)*6)
        self.assertEqual(delta({1: (2, 7)}, {2: (3, 8)}), (None, None))
        self.assertEqual(delta({1: (2, 7)}, {1: (7, 10)}), (5, 3))
