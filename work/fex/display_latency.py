"""Compare actual FX scanout timestamps in the foreground 20–60 second window."""
import re
import statistics
import sys
from pathlib import Path

from frames import benchmark_window, measure, missing_presentations, timeline


def summarize(lines, start, mark, *, sync_link=False):
    reports = []
    rows, last = measure(lines, start, reports=reports)
    times, durations = timeline(reports)
    begin, end = mark + 20_000_000, mark + 60_000_000
    if missing_presentations(rows, reports, begin, end):
        raise ValueError('missing presentations')
    active = []
    frames = []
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
    if sync_link and not linked:
        raise ValueError('sync-link not active')
    expected, state = benchmark_window(times, durations, active, begin, end)
    if state != 'foreground' or len(frames) != len(expected) or len({r[-1] for r in frames}) != len(frames):
        raise ValueError('incomplete or background display window')
    return phases(frames)


def phases(frames):
    # The completion callback may arrive after presentation. Keep its signed difference.
    for frame in frames:
        if not (0 < frame[0] <= frame[1] <= frame[2] <= frame[3] <= frame[-1]):
            raise ValueError('invalid host timestamps')
    metal = [f for f in frames if f[3] <= f[4] <= f[5] <= f[6] and f[5] <= f[7]]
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
    print('phase n median_ms p95_ms max_ms')
    for name, count, mid, p95, high in summarize(lines, int((run/'startline').read_text())+1, mark,
                                                  sync_link='--sync-link' in sys.argv[2:]):
        print(name, count, round(mid, 3), round(p95, 3), round(high, 3))
