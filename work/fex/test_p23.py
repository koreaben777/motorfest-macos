import struct
import unittest

from p23 import LINK, SCHED, links, schedule, offcpu, intervals, follow, preceding_submit, before_recording, MS
from p23_guest import switch_rows


class P23(unittest.TestCase):
    def test_link_and_missing(self):
        points = {'begin': [5, 50], 'submit': [30, 40]}
        data = LINK.pack(10, 0, 0, 3, 0, 0, 0) + LINK.pack(30, 10, 20, 4, 3, 1, 2)
        with self.assertRaises(ValueError):
            links(data, points)
        full = data + LINK.pack(40, 0, 0, 4, 0, 1, 0)
        begins, submits, waits = links(full, points)
        self.assertEqual((begins[10], submits[30], waits), (3, (1,4,10,20,3,2), []))
        with self.assertRaises(ValueError):
            links(full + data, points)
        with self.assertRaises(ValueError):
            links(data + LINK.pack(40, 30, 45, 4, 3, 1, 2), points)

    def test_follow_same_queue(self):
        rows = {30: (1,4,28,29,3,1), 40: (1,4,10,17,3,1)}
        self.assertEqual(follow(rows, [30,40], 30, 10, 3), (7,23))
        self.assertIsNone(follow(rows, [30,40], 30, 10, 4))
        rows[40] = (2,4,10,17,3,1)
        self.assertIsNone(follow(rows, [30,40], 30, 10, 3))

    def test_preceding_submit(self):
        rows = {5: (1,3,1,2,3,1), 30: (1,3,28,29,3,1), 40: (1,3,10,17,3,1)}
        self.assertEqual(preceding_submit(rows, sorted(rows), 5, 10, 30, 3), (12,1,10))
        rows[30] = (1,4,28,29,3,1)
        self.assertIsNone(preceding_submit(rows, sorted(rows), 5, 10, 30, 3))

    def test_before_recording(self):
        row = (1, 3, 28*MS, 29*MS, 3, 1)
        events = {3: [(19*MS, 2, 0), (21*MS, 1, 0)]}
        starts = [17*MS, 22*MS, 28*MS]
        self.assertEqual(before_recording(row, 12*MS, events, starts), (11, 9, 2, 1, 1))
        for invalid in (row[:-1]+(2,), row[:-2]+(4, 1)):
            self.assertIsNone(before_recording(invalid, 12*MS, events, starts))
        self.assertIsNone(before_recording(row, 12*MS, {}, starts))
        self.assertIsNone(before_recording(row, 0, events, starts))

    def test_context_and_coverage(self):
        records = b''.join(struct.pack('=IHHQ', 14, flag, 16, i+10)
                           for i,flag in enumerate((8192,0,24576)))
        self.assertEqual(list(switch_rows(records)), [(10,2),(11,1),(12,3)])
        with self.assertRaises(ValueError):
            list(switch_rows(struct.pack('=IHHQ',2,0,16,0)))
        data = b''.join(SCHED.pack(t,q,8,k) for t,q,k in
                        [(1,2**32-1,9),(8,0,2),(18,0,1),(19,1,10)])
        with self.assertRaises(ValueError):
            schedule(data, 2, 18)
        rows, main = schedule(SCHED.pack(1,1,8,5)+data, 2, 18)
        self.assertEqual(main, 8)
        trace = rows[8]
        self.assertEqual(intervals([(8,2),(18,1)], 3, 19), (10,10,(8,18)))
        with self.assertRaises(ValueError):
            intervals([(8,2),(18,3)], 3, 19)
        self.assertEqual(offcpu(trace, 3, 19-1), (2, [(8,2),(18,1)], []))
        self.assertIsNone(offcpu(trace[:-1], 3, 18))
        self.assertIsNone(offcpu(sorted(trace+[(11,7,0)]), 3, 18))
