"""Correlate long FX presentation intervals with guest samples and Metal PSO calls."""
import argparse
import csv
from pathlib import Path
import re
import sys

import frames
import p5
import p6
import p8

MS = p6.MS
SECOND = 1000 * MS


def pipeline_events(lines):
    calls, cache = {}, []
    for line in lines:
        _, sep, payload = line.partition(b'perf: pso-ns ')
        if not sep or not line.endswith(b'\n'):
            continue
        stamp, token, thread, event = payload.split()
        at = int(stamp)
        if event in (b'shader-hit', b'shader-add', b'shader-fail', b'state-hit'):
            cache.append((at, event))
            continue
        key = {b'render': b'request', b'mesh': b'request', b'compute': b'request',
               b'fail': b'done', b'done': b'done', b'start': b'start', b'return': b'return'}[event]
        call = calls.setdefault(token, {})
        if key in call:
            raise ValueError('duplicate PSO event')
        call[key] = (at, thread)
    return list(calls.values()), cache


def pipeline_window(events, a, b):
    calls, cache = events
    if not calls:
        return [None] * 5
    spans, metal = [], []
    for call in calls:
        if b'request' not in call:
            raise ValueError('orphan PSO callback')
        if call[b'request'][0] >= b:
            continue
        if len(call) != 4:
            if b'return' not in call or call[b'return'][0] > a:
                return [None] * 5
            continue
        (req, tid), (start, _), (done, _), (ret, owner) = (
            call[k] for k in (b'request', b'start', b'done', b'return'))
        # A late callback after a timeout does not extend the caller's wait.
        if req > start or start > done or req > ret or tid != owner:
            raise ValueError('invalid PSO timing')
        if req < b and ret > a:
            spans.append((req, ret))
        metal.append((start, done))
    lookups = [event for at, event in cache if a <= at < b]
    return [len(spans), p5.coverage(spans, a, b)/MS, p5.coverage(metal, a, b)/MS,
            lookups.count(b'shader-hit'), lookups.count(b'shader-add')]


def gpu_window(counters, a, b):
    # P8 counts completion callbacks. Report only the time covered by complete samples.
    group = [r for r in counters if a <= r[0] <= b]
    if len(group) < 2:
        return None, None, None
    start, end = group[0], group[-1]
    if any(y[0]-x[0] > SECOND//2 or y[3] < x[3] or y[4] < x[4] for x,y in zip(group, group[1:])):
        return None, None, None
    return (end[0]-start[0])/MS, end[3]-start[3], (end[4]-start[4])/MS


def analyze(run, output, *, flush=False, p11=False, p12=False, startup=False):
    t = round(float((run/'marks').read_text().split()[1]) * SECOND)
    rows = (run/'vm.stderr').read_bytes().splitlines(keepends=True)
    lines = [r.decode(errors='replace') for r in rows]
    reports = []
    windows, _ = frames.measure(lines, int((run/'startline').read_text())+1, reports=reports)
    active = [(int(m[1]), m[2]=='1') for line in lines
              if (m := re.search(r'perf: active-us (\d+) foreground=([01])', line))]
    left, right = t + 20*SECOND, t + 60*SECOND
    if startup:
        if not flush:
            raise ValueError('startup needs --flush')
        left, right = t, left
    _, flushes, venus, clocks, submissions = p6.read(rows, left-2*SECOND, right+2*SECOND)
    if flush:
        # Flush timestamps are independent of missing display callbacks. Never synthesize FPS.
        if [state for at, state in active if at <= left//1000][-1:] != [True] or any(
                not state for at, state in active if left//1000 < at <= right//1000):
            raise ValueError('benchmark not foreground')
        spans = flushes
    else:
        times, intervals = frames.timeline(reports)
        if frames.missing_presentations(windows, reports, left//1000, right//1000):
            raise ValueError('missing presentations')
        if frames.benchmark_window(times, intervals, active, left//1000, right//1000)[1] != 'foreground':
            raise ValueError('benchmark not foreground')
        spans = [((end-duration)*1000, end*1000) for end, duration in zip(times, intervals)]
    guest = p6.read_guest(run/'guest.csv')[0] if (run/'guest.csv').exists() else []
    p11 = p11 or p12
    extra = []
    if p11:
        import p11 as detail
        trace = detail.read(run/'guest.p11', guest)
        extra = detail.HEADER
    if p12:
        import p12 as workers
        activity = workers.read(run/'guest.p12', guest)
        extra = extra + workers.HEADER
    counters = p8.counters(lines)
    events = pipeline_events(rows)
    out = csv.writer(output)
    out.writerow(['end_s', 'flush_gap_ms' if flush else 'display_ms', 'part', 'ms', 'flush_ms',
                  'submit_gap_ms', 'submit_block_ms', 'venus', 'gpu_sample_ms', 'completions', 'gpu_ms',
                  'guest_ms', 'main_ms', 'main_queue_ms',
                  'graphics_ms', 'graphics_queue_ms', 'jit_count', 'smc_count', 'pso_calls',
                  'caller_ms', 'metal_ms', 'shader_hits', 'shader_adds', *extra])
    for x, y in spans:
        if y-x < 49_900_000 or not left < y <= right:
            continue
        for part, a, b in [('before', x-SECOND, x), ('during', x, y), ('after', y, y+SECOND)]:
            stats = p6.guest_stats(clocks, guest, a, b)
            sample = list(stats[:5]) + [stats[i] if i < len(stats) else None for i in (6, 10)]
            gap = max((min(b, hi)-max(a, lo) for lo, hi, _ in submissions
                       if lo and lo < b and hi > a), default=0) if submissions else None
            blocked = p5.coverage([(s, e) for _, s, e in submissions if e-s >= MS], a, b)
            longest = max((hi-lo for lo,hi in flushes if lo < b and hi > a), default=0)
            if p11:
                extra = detail.window(p6.guest_window(clocks, trace, a, b))
            if p12:
                extra += workers.window(p6.guest_window(clocks, activity, a, b))
            out.writerow([round((y-t)/SECOND, 6), (y-x)/MS, part, (b-a)/MS,
                          longest/MS, gap/MS if gap is not None else None,
                          blocked/MS if submissions else None, p6.activity(venus, a, b)[2],
                          *gpu_window(counters, a, b), *sample, *pipeline_window(events, a, b), *extra])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    parser.add_argument('--flush', action='store_true')
    parser.add_argument('--p11', action='store_true')
    parser.add_argument('--p12', action='store_true', help='include P11, P12 and available P13 block pairs')
    parser.add_argument('--startup', action='store_true', help='isolate the first 20 seconds with --flush')
    args = parser.parse_args()
    analyze(args.run, sys.stdout, flush=args.flush, p11=args.p11, p12=args.p12, startup=args.startup)
