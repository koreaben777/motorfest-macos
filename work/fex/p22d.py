"""P22d: compare fixed input windows and an exploratory P19 scene alignment."""
from bisect import bisect_left, bisect_right
from pathlib import Path
import re
import statistics
import sys

import frames
import p6
import p12

SECOND = 10**9


def alignment(reference, current):
    # One-second Venus increments per displayed frame, sampled every 100 ms.
    # Only use shifts that keep the whole 32 s comparison inside the first minute.
    def centered(values):
        mean = statistics.mean(values)
        return [v-mean for v in values]

    if None in reference[210:520]:
        raise ValueError('incomplete reference scene')
    a = centered(reference[210:520])
    scores = []
    for shift in range(-70, 71):
        window = current[210+shift:520+shift]
        if None in window:
            continue
        b = centered(window)
        scale = (sum(x*x for x in a)*sum(y*y for y in b))**0.5
        if len(a) == len(b) == 310 and scale:
            scores.append((sum(x*y for x, y in zip(a, b))/scale, shift))
    if not scores:
        raise ValueError('no usable scene signal')
    score, shift = max(scores)
    if None in current and not {shift-1, shift+1}.issubset(k for _,k in scores):
        raise ValueError('scene peak next to missing data')
    return score, shift


def report(run, reference=None, *, guest_only=False, complete_windows=False):
    t = round(float((run/'marks').read_text().split()[1])*SECOND)
    start = int((run/'startline').read_text())+1
    with (run/'vm.stderr').open('rb') as stream:
        _, gaps, venus, clocks, _ = p6.read(stream, t, t+60*SECOND)
    guest = p6.read_guest(run/'guest.csv')[0]
    waits = p12.read(run/'guest.p12', guest)
    logs = (run/'vm.stderr').read_text(errors='replace').splitlines()
    reports = []
    rows, last = frames.measure(logs, start, reports=reports)
    times, durations = frames.timeline(reports)
    active = [(int(m[1]), m[2]=='1') for line in logs[:last]
              if (m := re.search(r'perf: active-us (\d+) foreground=([01])', line))]

    def display(a, b):
        left, right = round(a/1000), round(b/1000)
        intervals, state = frames.benchmark_window(times, durations, active, left, right)
        if state != 'foreground' or (not guest_only and frames.missing_presentations(rows, reports, left, right)):
            raise ValueError('background or missing display samples')
        return intervals

    windows = [(100, 260), (200, 600)]
    signal = None
    if guest_only:
        print(run, 'guest only; no display statistics or scene alignment')
    else:
        display(t+10*SECOND, t+60*SECOND)
        counts = []
        ring = []
        missing = set()
        for i in range(140, 601):
            at = t+i*100*p6.MS
            j = bisect_left(venus, (at,))
            if j == len(venus) or (ring and venus[j][3] < ring[-1]):
                raise ValueError('missing or reversed Venus sample')
            if venus[j][0]-at > 10*p6.MS:
                if not complete_windows or reference is None:
                    raise ValueError('missing Venus sample')
                missing.add(i)
            ring.append(venus[j][3])
            counts.append(bisect_right(times, round(at/1000)))
        signal = [0]*140 + [(ring[i+10]-ring[i])/max(1, counts[i+10]-counts[i])
                            for i in range(len(ring)-10)]
        # Drop both one-second increments using a late endpoint. Never interpolate.
        for i in missing:
            for j in (i-10, i):
                if 140 <= j < len(signal):
                    signal[j] = None
        if missing:
            print(run, 'late Venus anchors (s)', [i/10 for i in sorted(missing)])
        score, shift = alignment(reference if reference is not None else signal, signal)
        if any(210+shift <= i <= 530+shift for i in missing):
            raise ValueError('incomplete aligned scene')
        print(run, 'scene_shift_s', shift/10, 'correlation', round(score, 4))
        windows.append((210+shift, 530+shift))
    for left, right in windows:
        a, b = t+left*100*p6.MS, t+right*100*p6.MS
        polls = p6.guest_window(clocks, guest, a, b)
        samples = p6.guest_window(clocks, waits, a, b)
        if (not polls or len(polls) != len(samples) or
                sum(row[1] for row in polls) < b-a-80*p6.MS or
                any(row[1] > 40*p6.MS or row[2] is None for row in polls)):
            raise ValueError('incomplete CPU or wait coverage')
        stalls = [y-x for x, y in gaps if a <= x < y <= b and y-x >= 100*p6.MS]
        ds = display(a, b)
        summary = (f'{left/10}-{right/10}s stalls100={len(stalls)} sum_ms={sum(stalls)/p6.MS:.3f} '
                   f'main_ms={sum(row[2] for row in polls)/p6.MS:.2f} '
                   f'ioctl={sum(row[2]=="ioctl" for row in samples)}/{len(samples)}')
        if guest_only:
            print(summary)
            continue
        print(summary,
              f'frames={len(ds)} avg={1e6/statistics.mean(ds):.2f} low1={frames.low1(ds):.2f} '
              f'ge41={sum(d>=41000 for d in ds)} ge50={sum(d>=50000 for d in ds)} '
              f'max_ms={max(ds)/1000:.3f}')
    return signal


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit('p22d.py (P19_DIR | --guest-only) TRIAL_DIR ...')
    if sys.argv[1] == '--guest-only':
        for path in sys.argv[2:]:
            report(Path(path), guest_only=True)
    else:
        control = report(Path(sys.argv[1]))
        for path in sys.argv[2:]:
            report(Path(path), control)
