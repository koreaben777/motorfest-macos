import unittest

from stalls import gpu_window, pipeline_events, pipeline_window, MS


class Stalls(unittest.TestCase):
    def test_gpu_needs_two_samples_without_counter_reset(self):
        rows = [(0, 0, 0, 1, 20*MS), (200*MS, 0, 0, 4, 40*MS)]
        self.assertEqual(gpu_window(rows, 0, 250*MS), (200, 3, 20))
        self.assertEqual(gpu_window(rows, MS, 250*MS), (None, None, None))
        rows.append((400*MS, 0, 0, 0, 0))
        self.assertEqual(gpu_window(rows, 0, 400*MS), (None, None, None))

    def test_overlapping_calls_and_late_completion(self):
        raw = [(1, 1, 'render'), (2, 1, 'start'), (3, 2, 'compute'), (4, 2, 'start'),
               (5, 3, 'shader-hit'), (6, 2, 'return'), (7, 1, 'done'), (8, 1, 'return'),
               (9, 2, 'fail')]
        events = pipeline_events(f'perf: pso-ns {t*MS} {k} 1 {kind}\n'.encode() for t,k,kind in raw)
        self.assertEqual(pipeline_window(events, 3*MS, 10*MS), [2, 5, 6, 1, 0])
        self.assertEqual(pipeline_window(events, 8*MS, 9*MS), [0, 0, 1, 0, 0])

    def test_missing_trace_is_not_zero(self):
        for data in ([], [b'perf: pso-ns 1 2 3 mesh\n', b'perf: pso-ns 4 2 3 start']):
            self.assertEqual(pipeline_window(pipeline_events(data), 0, MS), [None]*5)
