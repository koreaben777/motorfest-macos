import unittest

from p5 import collect, coverage, summary, uncovered_wait


class P5(unittest.TestCase):
    def test_split_commit_and_out_of_order_completion(self):
        lines = [b'perf: p5-ns 1 2 3 9 10 12 18\n',
                 b'perf: p5-ns 0 2 3 0 5 6 14\n',
                 b'perf: p5-ns 10 11 12 13 14 0 0\n']
        stages, missing = collect(lines, 4, 16)
        self.assertEqual(missing, 1)
        self.assertEqual(stages['encode'], [(3, 9), (12, 13)])
        self.assertEqual(coverage(stages['gpu'], 4, 16), 10)
        self.assertEqual(uncovered_wait(stages, 4, 16), 1)
        # The later completion overlaps the window but is outside its percentile sample.
        self.assertEqual(list(summary(stages, 4, 16))[-1][:3], ('gpu', 1, 10/12))

    def test_incomplete_and_invalid_timing(self):
        with self.assertRaises(ValueError):
            collect([b'perf: p5-ns 1 3 2 4 5 6 7\n'], 0, 10)
        self.assertEqual(collect([b'perf: p5-ns 1 2'], 0, 10)[0]['encode'], [])

    def test_encode_crosses_right_boundary_before_submit(self):
        stages, _ = collect([b'perf: p5-ns 1 2 3 9 10 12 18\n'], 4, 8)
        self.assertEqual(coverage(stages['encode'], 4, 8), 4)
        self.assertEqual(stages['gpu'], [])
