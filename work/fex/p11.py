"""Join main-thread evidence to P9 by exact sample boundaries."""
from collections import Counter
import csv

from p11_guest import COLUMNS

STATES = ('runnable', 'blocked', 'sleep', 'futex', 'unknown')
HEADER = ['polls', *STATES, 'minor', 'major', 'rchar',
          'read_bytes', 'perf_error', 'pc_samples', 'fex_jit_pc', 'unmapped_pc',
          'hot_kind', 'hot_id', 'hot_samples']


def read(path, guest):
    trace, intervals = [], []
    with path.open() as file:
        rows = csv.reader(file)
        if tuple(next(rows, ())) != COLUMNS:
            raise ValueError('invalid P11 header')
        for stamp, duration, kind, token, minor, major, chars, reads, error in rows:
            stamp, duration = int(stamp), int(duration)
            if duration == 0:
                if kind not in ('J', 'X', 'U') or int(token) <= 0 or any((minor, major, chars, reads, error)):
                    raise ValueError('invalid PC sample')
                trace.append((stamp, 0, kind, int(token)))
            else:
                if kind not in STATES or token:
                    raise ValueError('invalid P11 interval')
                intervals.append((stamp, duration))
                trace.append((stamp, duration, kind, *(int(x) if x else None for x in
                                                     (minor, major, chars, reads)), int(error)))
    if not intervals or intervals != [r[:2] for r in guest]:
        raise ValueError('P11 and P9 samples do not match')
    return sorted(trace)


def window(rows):
    polls = [r for r in rows if r[1]]
    if not polls:
        return [None]*len(HEADER)
    states = Counter(r[2] for r in polls)
    sums = [sum(col) if None not in col else None for col in list(zip(*polls))[3:7]]
    error = next((r[-1] for r in polls if r[-1]), 0)
    stats = [len(polls), *(states[s] for s in STATES), *sums, error]
    if error:
        return stats + [None]*6
    pcs = Counter(r[2:] for r in rows if not r[1])
    kinds = Counter(r[2] for r in rows if not r[1])
    (kind, token), hits = pcs.most_common(1)[0] if pcs else ((None, None), None)
    return stats + [sum(kinds.values()), kinds['J'], kinds['U'], kind, token, hits]
