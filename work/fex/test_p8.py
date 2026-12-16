import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from p6 import read_guest
from p6_guest import EXTRA, HEADER, ROLES
from p8 import NS, counters, window


class P8(unittest.TestCase):
    def test_guest_role_totals(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'guest.csv'
            for count in (3, 4):
                with path.open('w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(HEADER + EXTRA + ROLES)
                    writer.writerow((20, 20, 8, 0, 5, 1, 45, count, 0, 0, 0, 0, 30, 2, 0, 0, 15, 1))
                if count == 3:
                    self.assertEqual(read_guest(path)[1], EXTRA + ROLES)
                else:
                    with self.assertRaises(ValueError):
                        read_guest(path)

    def test_actual_boundaries_and_partial_write(self):
        def row(t):
            return 'perf: p8-ns ' + ' '.join(map(str, [t*10**6, t*1000, t, t, t*2000] + [t]*8)) + '\n'
        rows = counters([row(300), row(100), row(500).rstrip()])
        self.assertEqual(window(rows, [50000,100000,200000,300000], 0, NS//2),
                         (100000000,300000000,2,[.1,100,100,.2]+[100]*8))
        with self.assertRaises(ValueError):
            window(rows, [50000,200000], 0, NS//2)
        with self.assertRaises(ValueError):
            window(rows, [50000,300000], 0, NS)
        with self.assertRaises(ValueError):
            counters(['perf: p8-ns 1 2 3\n'])
