"""Align guest Vulkan call intervals with host P6 stalls. Times are relative to flush onset."""
import argparse
from bisect import bisect_left, bisect_right
import csv
from itertools import groupby
from pathlib import Path
import struct
import sys

import p6
from p6 import MS

EVENT = struct.Struct('<QIcBH')
STAGES = ('begin', 'end_return', 'submit', 'submit_return')


def read(stream, start, end):
    points = {name: [] for name in STAGES}
    calls = []
    count = 0
    while True:
        data = stream.read(65536)
        if not data:
            break
        if len(data) % EVENT.size:
            raise ValueError('partial P22 record')
        for at, ns, kind, error, seq in EVENT.iter_unpack(data):
            if not at or seq != count % 65536 or kind not in (b'B', b'E', b'S') or error:
                raise ValueError('invalid or missing P22 event')
            count += 1
            if at > end + 2*10**9 or at + ns < start - 2*10**9:
                continue
            if kind == b'B':
                points['begin'].append(at)
            elif kind == b'E':
                points['end_return'].append(at+ns)
            else:
                points['submit'].append(at)
                points['submit_return'].append(at+ns)
                calls.append((at, at+ns))
    for values in points.values():
        values.sort()
        if not values or values[0] > start or values[-1] < end:
            raise ValueError('P22 must cover the benchmark on both sides')
    return points, sorted(calls)


def longest(points, a, b):
    # Rank by overlap, not by the length of a neighbouring stall outside the window.
    lo = bisect_right(points, a) - 1
    hi = bisect_left(points, b)
    if lo < 0 or hi == len(points):
        return None
    return max(zip(points[lo:hi], points[lo+1:hi+1]),
               key=lambda pair: min(pair[1], b) - max(pair[0], a), default=None)


def align(points, a, b, bounds):
    low, high = bounds
    pair = longest(points, a-low, b-low)
    if not pair or pair != longest(points, a-high, b-high):
        return None
    mid = (low+high)//2
    return pair[0]+mid, pair[1]+mid


def flat(rows):
    spans = []
    for _, group in groupby(rows, key=lambda r: r[3]):
        run = list(group)
        if run[-1][0] > run[0][1]:
            spans.append((run[0][1], run[-1][0]))
    return max(spans, key=lambda p: p[1]-p[0], default=None)


def report(run, output, host_only=False):
    t = round(float((run/'marks').read_text().split()[1])*1e9)
    drive, finish = t+20*10**9, t+60*10**9
    with (run/'vm.stderr').open('rb') as f:
        _, gaps, venus, clocks, submissions = p6.read(f, t, finish)
    if not submissions or not venus:
        raise ValueError('missing P6 submit or Venus trace')
    if not host_only:
        first = p6.clock_bounds(clocks, t, t+1)
        last = p6.clock_bounds(clocks, finish-1, finish)
        if not first or not last:
            raise ValueError('missing benchmark clock anchors')
        with (run/'guest.p22').open('rb') as f:
            points, calls = read(f, t-first[1], finish-last[0])
    out = csv.writer(output)
    out.writerow(['gap_s', 'flush_ms', 'stage', 'from_ms', 'to_ms', 'duration_ms',
                  'clock_spread_ms', 'max_submit_call_ms'])
    for x, y in gaps:
        if not (t <= x < y <= drive and y-x >= 300*MS or
                drive <= x < y <= finish and y-x >= 40*MS):
            continue
        if x < drive:
            # Startup stalls can span several distinct submission gaps.
            candidates = [(u,v) for u,v,_ in submissions if 0 < u < y and x < v <= y]
            lead = sorted(candidates, key=lambda p: p[1]-max(x, p[0]), reverse=True)[:1]
        else:
            lead = [(u,v) for u,v,_ in submissions if 0 < u <= x < v <= y]
        host = lead[0] if len(lead) == 1 else None
        rows = p6.activity_rows(venus, x, y)
        spans = {}
        spread = peak = None
        if not host_only:
            a,b = host or (x,y)
            bounds = p6.clock_bounds(clocks, a-250*MS, b+250*MS)
            if bounds:
                low, high = bounds
                spread = (high-low)/MS
                peak = max(((v-u)/MS for u,v in calls if u+high < b and v+low > a), default=None)
            for name in STAGES:
                spans[name] = align(points[name], a, b, bounds) if bounds else None
        spans['venus_flat'] = flat(rows)
        spans['host_submit'] = host
        for name, span in spans.items():
            times = [None]*3
            if span:
                u,v = span
                times = [(u-x)/MS, (v-x)/MS, (v-u)/MS]
            elif name == 'venus_flat' and rows:
                times[-1] = 0
            row = [(x-t)/1e9, (y-x)/MS, name, *times, spread, peak if name == 'submit' else None]
            out.writerow([round(n, 4) if isinstance(n, float) else n for n in row])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--host-only', action='store_true', help='replay controls without P22')
    args = parser.parse_args()
    report(args.run, sys.stdout, args.host_only)
