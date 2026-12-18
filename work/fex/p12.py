"""P12 worker coverage and sampled P13 transitions. Never infer edges between polls."""
from collections import Counter
import csv
from itertools import zip_longest

from p12_guest import FIELDS, CALLS

WAITS = {v for calls in CALLS.values() for v in calls.values()} | {
    'none', 'unknown', 'other', 'waitv', 'pipe', 'io_schedule', 'hrtimer', 'wait_for_completion', 'sock'}
HEADER = ['wait_polls', 'unknown_polls', 'top_wait', 'wait_hits', 'target_id', 'target_hits',
          'worker_windows', 'worker_ms', 'missed_workers', 'worker_cpu_ms', 'worker_queue_ms',
          'worker_rchar', 'worker_read_bytes', 'peak_cpu_id', 'peak_cpu_ms', 'peak_read_id',
          'peak_read_bytes', 'max_scan_ms', 'edge_samples', 'distinct_edges', 'edge_from', 'edge_to', 'edge_hits']


def read(path, guest):
    rows = []
    with path.open() as f:
        stream = csv.reader(f)
        if tuple(next(stream, ())) != FIELDS:
            raise ValueError('invalid P12 header')
        for row, ref in zip_longest(stream, guest):
            if not ref or not row or len(row) != len(FIELDS) or row[2] not in WAITS:
                raise ValueError('invalid P12 row')
            if any(v and not v.isdecimal() for i,v in enumerate(row) if i != 2):
                raise ValueError('invalid P12 counter')
            stamp, elapsed = map(int, row[:2])
            if (stamp, elapsed) != ref[:2]:
                raise ValueError('P12 and P9 intervals differ')
            values = [int(v) if v else None for v in row[3:]]
            target, src, dst, span, count, missed, *metrics = values
            if (target and row[2] != 'futex') or bool(src) != bool(dst):
                raise ValueError('invalid P12 target or edge')
            if span is None:
                if any(v is not None for v in values[4:]):
                    raise ValueError('partial worker scan')
            elif (span < elapsed or None in (count, missed, metrics[-1]) or
                  (count and None in metrics[:4] + [metrics[5], metrics[7]])):
                raise ValueError('invalid worker scan')
            # A sleeping thread can retain the same pair indefinitely.
            rows.append((stamp, elapsed, row[2], target, (src, dst) if src and ref[2] else None,
                         span, count, missed, *metrics))
    return rows


def top(items):
    return Counter(items).most_common(1)[0] if items else (None, None)


def window(rows):
    if not rows:
        return [None]*len(HEADER)
    waits = [r[2] for r in rows if r[2] != 'none']
    result = [len(waits), waits.count('unknown'), *top(waits), *top([r[3] for r in rows if r[3]])]
    # A scan delta can span several main-thread polls. Exclude boundary-crossing deltas.
    start = rows[0][0]-rows[0][1]
    scans = [r for r in rows if r[5] and r[0]-r[5] >= start]
    valid = [r for r in scans if r[6]]
    result.extend([len(valid), sum(r[5] for r in valid)/1e6,
                   sum(r[7] for r in scans) if scans else None])
    if valid:
        cpu = max(valid, key=lambda r:r[13])
        read = max(valid, key=lambda r:r[15])
        result.extend([sum(r[i] for r in valid)/1e6 for i in (8, 9)])
        result.extend([sum(r[i] for r in valid) for i in (10, 11)])
        result.extend([cpu[12], cpu[13]/1e6, read[14], read[15]])
    else:
        result.extend([None]*8)
    result.append(max(r[16] for r in scans)/1e6 if scans else None)
    pairs = [r[4] for r in rows if r[4]]
    pair, hits = top(pairs)
    return result + ([len(pairs), len(set(pairs)), *pair, hits] if pair else [None]*5)
