"""Compare actual FX scanout timestamps in the foreground 20–60 second window."""
import re
import statistics
import sys
from pathlib import Path

from frames import benchmark_window, measure, missing_presentations, timeline


def summarize(lines, start, mark, *, sync_link=False, gaps=False):
    reports = []
    rows, last = measure(lines, start, reports=reports)
    times, durations = timeline(reports)
    begin, end = mark + 20_000_000, mark + 60_000_000
    if missing_presentations(rows, reports, begin, end):
        raise ValueError('missing presentations')
    active = []
    frames = []
    previous = None
    linked = False
    for line in lines[:last]:
        if sync_link and 'perf: sync-link-us ' in line:
            at, event = line.partition('perf: sync-link-us ')[2].split()
            if event not in ('on', 'off', 'replaced'):
                raise ValueError('invalid sync-link event')
            if begin < int(at) <= end:
                raise ValueError('sync-link changed or superseded a frame')
            if int(at) <= begin and event != 'replaced':
                linked = event == 'on'
        m = re.search(r'perf: active-us (\d+) foreground=([01])', line)
        if m:
            active.append((int(m[1]), m[2] == '1'))
        _, sep, data = line.partition('perf: display-us ')
        if sep:
            row = tuple(map(int, data.split()))
            if len(row) != 8:
                raise ValueError('invalid display sample')
            if not row[-1] and begin <= row[3] <= end:
                raise ValueError('missing presentations')
            if begin < row[-1] <= end:
                frames.append(row)
            elif gaps and 0 < row[-1] <= begin and (previous is None or row[-1] > previous[-1]):
                previous = row
    if sync_link and not linked:
        raise ValueError('sync-link not active')
    expected, state = benchmark_window(times, durations, active, begin, end)
    if state != 'foreground' or len(frames) != len(expected) or len({r[-1] for r in frames}) != len(frames):
        raise ValueError('incomplete or background display window')
    if gaps:
        return long_gaps(previous, sorted(frames, key=lambda f: f[-1]), expected, mark)
    return phases(frames)


def metal_valid(f):
    return f[3] <= f[4] <= f[5] <= f[6] and f[5] <= f[7]


def check_host(f):
    if not (0 < f[0] <= f[1] <= f[2] <= f[3] <= f[-1]):
        raise ValueError('invalid host timestamps')


def long_gaps(previous, frames, expected, mark):
    # An interval belongs to the window where it ends, including the first one.
    rows = []
    for f, duration in zip(frames, expected):
        if previous is None or abs(f[-1] - previous[-1] - duration) > 1:
            raise ValueError('unmatched display interval')
        check_host(f)
        if duration >= 41000:
            check_host(previous)
            gpu = f[5] - previous[5] if metal_valid(f) and metal_valid(previous) else None
            rows.append((f[-1] - mark, f[0] - previous[0], gpu, duration))
        previous = f
    return rows


def phases(frames):
    # The completion callback may arrive after presentation. Keep its signed difference.
    for frame in frames:
        check_host(frame)
    metal = [f for f in frames if metal_valid(f)]
    for name, src, a, b in [('flush_draw', frames, 0, 1), ('acquire', frames, 1, 2),
                            ('encode', frames, 2, 3), ('queue', metal, 3, 4),
                            ('gpu', metal, 4, 5), ('gpu_screen', metal, 5, 7),
                            ('callback_screen', frames, 6, 7), ('flush_screen', frames, 0, 7)]:
        if src:
            values = [(f[b]-f[a])/1000 for f in src]
            p95 = statistics.quantiles(values, n=100, method='inclusive')[94] if len(values) > 1 else values[0]
            yield name, len(values), statistics.median(values), p95, max(values)


if __name__ == '__main__':
    run = Path(sys.argv[1])
    lines = (run/'vm.stderr').read_text(errors='replace').splitlines()
    mark = round(float((run/'marks').read_text().split()[1])*1e6)
    gaps = '--gaps' in sys.argv[2:]
    result = summarize(lines, int((run/'startline').read_text())+1, mark,
                       sync_link='--sync-link' in sys.argv[2:], gaps=gaps)
    if gaps:
        print('at_us flush_interval_us gpu_end_interval_us display_interval_us')
        for row in result:
            print(*row)
    else:
        print('phase n median_ms p95_ms max_ms')
        for name, count, mid, p95, high in result:
            print(name, count, round(mid, 3), round(p95, 3), round(high, 3))
