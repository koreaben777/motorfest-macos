"""Rank recurrent anonymous FEX sites within one benchmark, never across processes."""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
from itertools import groupby
from pathlib import Path
import sys

import p6
import p11
import p12
import p14


def samples(rows):
    polls = [r for r in rows if r[1]]
    if not polls or any(r[-1] for r in polls):
        raise ValueError('missing or incomplete perf capture')
    return [(r[0], r[3]) for r in rows if r[2] == 'J']


def rank(points, driving):
    # A sampled return needs an intervening, different JIT sample.
    counts = Counter(k for _, k in points)
    runs = Counter(k for k, _ in groupby(k for _, k in points))
    for key, hits in counts.most_common(3):
        if hits < 2:
            break
        at = [t for t, k in points if k == key]
        group, site = divmod(key, 1 << 32)
        yield [group or key, site if group else None, hits, runs[key]-1,
               (at[0]-points[0][0])/p6.MS, (at[-1]-points[0][0])/p6.MS, driving[key]]


def crossing(clocks, guest, x):
    """Keep the straddling poll separate even when the two clock estimates differ."""
    bounds = p6.clock_bounds(clocks, x-1, x+1)
    if not bounds:
        return None
    low, high = bounds
    i = bisect_left(guest, (x-low+1,))
    if i < len(guest):
        row = guest[i]
        if 0 < row[1] <= 40*p6.MS and row[0]-row[1]+high < x < row[0]+low:
            return row


def flat_ms(rows):
    if not rows:
        return None
    longest = 0
    first = rows[0]
    for row in rows[1:]:
        if row[3] != first[3]:
            first = row
        longest = max(longest, row[0]-first[1])
    return longest/p6.MS


def supply_report(out, t, start, end, gaps, venus, clocks, submissions, guest, trace, drive):
    opening = [(a,b) for a,b in gaps if t <= a < b <= start and b-a >= 300*p6.MS]
    if not opening or not submissions:
        raise ValueError('missing startup gap or submit trace')
    a,b = max(opening, key=lambda pair: pair[1]-pair[0])
    top = Counter(k for _, k in samples(p6.guest_window(clocks, trace, a, b))).most_common(3)
    if not top or not drive:
        raise ValueError('missing JIT samples')
    out.writerow(['gap_s','flush_ms','submit_gap_ms','submit_at_ms','slow_calls','ring_flat_ms',
                  'edge_ms','edge_graphics_ms','edge_main_count','edge_main_jit_ms','edge_misses','edge_smc',
                  'inside_ms','inside_main_count','inside_main_jit_ms','jit_samples',
                  'startup_top_hits','drive_top_hits','drive_samples'])
    for x,y in gaps:
        if not start <= x < y <= end or y-x < 40*p6.MS:
            continue
        lead = [(u,v) for u,v,_ in submissions if 0 < u <= x < v <= y]
        timing = [None, None]
        if len(lead) == 1:
            u,v = lead[0]
            timing = [(v-u)/p6.MS, (v-x)/p6.MS]
        slow = sum(v < y and w > x and w-v >= p6.MS for _,v,w in submissions)
        edge = crossing(clocks, guest, x)
        boundary = [None]*6
        if edge:
            boundary = [edge[1]/p6.MS, edge[4]/p6.MS if edge[4] is not None else None,
                        edge[13], edge[12]/24000 if edge[12] is not None else None, edge[8], edge[11]]
        stats = p6.guest_stats(clocks, guest, x, y)
        points = Counter(k for _, k in samples(p6.guest_window(clocks, trace, x, y)))
        row = [(x-t)/1e9, (y-x)/p6.MS, *timing, slow, flat_ms(p6.activity_rows(venus, x, y)),
               *boundary, stats[0], stats[12], stats[11]/24000 if stats[11] is not None else None,
               sum(points.values()), sum(points[k] for k,_ in top), sum(drive[k] for k,_ in top), sum(drive.values())]
        out.writerow([round(v,3) if isinstance(v,float) else v for v in row])


def report(run, output, *, supply=False):
    t = round(float((run/'marks').read_text().split()[1])*1e9)
    guest = p6.read_guest(run/'guest.csv')[0]
    if len(guest[0]) <= 12:
        raise ValueError('missing per-thread compile counters')
    trace = p11.read(run/'guest.p11', guest)
    workers = p12.read(run/'guest.p12', guest)
    polls, events = p14.read(run/'guest.p14', guest)
    with (run/'vm.stderr').open('rb') as f:
        _, gaps, venus, clocks, submissions = p6.read(f, t-2*10**9, t+62*10**9)
    start, end = t + 20*10**9, t + 60*10**9
    coverage = p6.guest_window(clocks, [(a,0,n) for a,n in polls], t, end)
    margin = 40*p6.MS
    if (not coverage or coverage[-1][0]-coverage[0][0] < end-t-2*margin or
            not all(n for _,_,n in coverage) or
            any(coverage[0][0]-margin <= when <= coverage[-1][0]+margin for when,_,_ in events)):
        raise ValueError('cannot compare sites across unknown or replaced code buffers')
    drive = Counter(k for _, k in samples(p6.guest_window(clocks, trace, start, end)))
    out = csv.writer(output)
    if supply:
        return supply_report(out, t, start, end, gaps, venus, clocks, submissions, guest, trace, drive)
    out.writerow(['gap_s','part','ms','main_ms','compile_ms','worker_window_ms','worker_cpu_ms',
                  'jit_samples','unique','driving_samples','region','site','hits','returns',
                  'first_from_jit_ms','last_from_jit_ms','driving_hits'])
    for x,y in gaps:
        if not t <= x < y <= start or y-x < 300*p6.MS:
            continue
        cuts = [x+(y-x)*i//3 for i in range(4)]
        for part,(a,b) in enumerate([(x,y), *zip(cuts,cuts[1:])]):
            points = samples(p6.guest_window(clocks, trace, a, b))
            stats = p6.guest_stats(clocks, guest, a, b)
            work = dict(zip(p12.HEADER, p12.window(p6.guest_window(clocks, workers, a, b))))
            base = [(x-t)/1e9, part, (b-a)/p6.MS, stats[1],
                    stats[11]/24000 if stats[11] is not None else None,
                    work['worker_ms'], work['worker_cpu_ms'], len(points), len({k for _,k in points}),
                    sum(drive.values())]
            for row in list(rank(points, drive)) or [[None]*7]:
                out.writerow([round(v,3) if isinstance(v,float) else v for v in base+row])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--supply', action='store_true', help='compare submission and JIT timing during driving')
    args = parser.parse_args()
    report(args.run, sys.stdout, supply=args.supply)
