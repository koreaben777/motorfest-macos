"""FX vm.stderr, 주행 시작 직전의 행 번호(1부터), 분 수(기본 1)로 집계한다."""
from bisect import bisect_right
from pathlib import Path
import re
import statistics
import sys


def timeline(reports):
    times = []
    durations = []
    for end, raw in reports:
        if not end or not raw:
            raise SystemExit('missing presentation timestamps')
        at = end - sum(raw)
        # 각 간격을 마이크로초로 반올림한 오차만 허용한다.
        if times and abs(times[-1] - at) > len(raw) / 2 + 1:
            raise SystemExit('discontinuous presentation timestamps')
        for duration in raw:
            at += duration
            times.append(at)
        durations.extend(raw)
    return times, durations


def memory_windows(samples, reports):
    """같은 Metal 시계에서 각 표시 간격이 끝난 1초 구간과 VM 누적 카운터 차이를 짝짓는다."""
    times, durations = timeline(reports)
    start = times[0] - durations[0]
    for (a, c, d), (b, cc, dd) in zip(samples, samples[1:]):
        if a < start or b > times[-1] or not 750000 <= b - a <= 1250000 or cc < c or dd < d:
            continue
        frames = durations[bisect_right(times, a):bisect_right(times, b)]
        if frames:
            yield cc - c, dd - d, max(frames)


def measure(lines, start, minutes=1, intervals=None, memory=None, *, reports=None):
    if start < 1 or minutes < 1:
        raise SystemExit('line and minutes must be positive')
    focus = None
    windows = []
    samples = []
    timed = reports if reports is not None else []
    frame = None
    raw = None
    for i, line in enumerate(lines, 1):
        if 'input: guest focus ' in line:
            focus = line.split('guest focus ', 1)[1].strip()
        if i < start:
            continue
        if focus != 'game(2698940)' or 'game stats: 2698940 ended' in line:
            raise SystemExit('interrupted or outside game')
        if memory is not None and 'perf: memory-us ' in line:
            sample = re.search(r'memory-us (\d+) compressed-lifetime=(\d+) decompressions=(\d+)', line)
            if not sample:
                raise SystemExit('invalid memory sample')
            samples.append(tuple(map(int, sample.groups())))
        if 'perf: flush ' in line:
            counts = re.search(r'flush n=(\d+) .* shown n=(\d+) ', line)
            if not counts or frame is not None:
                raise SystemExit('missing frame data')
            frame = tuple(map(int, counts.groups()))
        if 'perf: intervals-us ' in line and frame is not None:
            if raw is not None:
                raise SystemExit('duplicate interval data')
            raw = [int(v) for v in line.split('intervals-us ', 1)[1].strip().split(',') if v]
        if 'perf: presented ' in line and frame is not None:
            info = re.search(r'presented n=(\d+) zero=(\d+) interval p5/p50/p95=[\d.]+/([\d.]+)/([\d.]+)', line)
            if not info:
                raise SystemExit('missing presentation data')
            n, zero, p50, p95 = info.groups()
            if raw is not None and (len(raw) != int(n) or any(v <= 0 for v in raw)):
                raise SystemExit('invalid interval data')
            if intervals is not None and windows and raw is not None:
                intervals.extend(raw)
            if (memory is not None or reports is not None) and windows:
                stamp = re.search(r'last-us=(\d+)', line)
                timed.append((int(stamp[1]) if stamp else None, raw))
            raw = None
            windows.append((*frame, int(n), int(zero), float(p50), float(p95)))
            frame = None
            if len(windows) == minutes * 12 + 1:
                if samples and not any(row[3] for row in windows[1:]):
                    memory.extend(memory_windows(samples, timed))
                return windows[1:], i  # 입력 전 구간이 섞인 첫 보고는 제외한다.
    raise SystemExit('incomplete interval')


def low1(intervals):
    # 가장 느린 1%의 평균 프레임 시간으로 환산한다. 단위는 마이크로초.
    slow = sorted(intervals, reverse=True)[:(len(intervals) + 99) // 100]
    return 1_000_000 / statistics.mean(slow)


def missing_presentations(rows, reports, begin, end):
    # 표시 시각이 없는 프레임은 구간과 겹치는 5초 보고 전체를 무효로 본다.
    return any(row[3] and at >= begin and at - sum(raw) <= end
               for row, (at, raw) in zip(rows, reports))


def benchmark_window(times, durations, active, begin, end):
    # 각 간격은 표시가 끝난 시각으로 집계한다. 경계에 걸친 긴 프레임도 자르지 않는다.
    if not times or not times[0] - durations[0] <= begin < end <= times[-1]:
        raise SystemExit('incomplete benchmark window')
    frames = durations[bisect_right(times, begin):bisect_right(times, end)]
    if not frames:
        raise SystemExit('no frames in benchmark window')
    status = 'unknown'
    for at, foreground in active:
        if at <= begin:
            status = 'foreground' if foreground else 'background'
        elif at <= end and not foreground:
            status = 'background'
    return frames, status


def benchmark(directory):
    _, clock = map(float, (directory / 'marks').read_text().split())
    start = int((directory / 'startline').read_text()) + 1
    lines = (directory / 'vm.stderr').read_text(errors='replace').splitlines()
    reports = []
    rows, last = measure(lines, start, reports=reports)
    times, durations = timeline(reports)
    active, stages, gpu = [], {'flush': []}, []
    for line in lines[:last]:
        event = re.search(r'perf: active-us (\d+) foreground=([01])', line)
        if event:
            active.append((int(event[1]), event[2] == '1'))
        gap = re.search(r'perf: slow-flush-us (\d+) gap-us=(\d+)', line)
        if gap:
            stages['flush'].append((int(gap[1]), int(gap[2]) / 1000))
        stage = re.search(r'perf: mvk-us (\d+) ms=(\d+\.\d+) (.+)', line)
        if stage:
            stages.setdefault('mvk ' + stage[3], []).append((int(stage[1]), float(stage[2])))
        metal = re.search(r'perf: gpu-us (\d+) wait-ms=(\d+\.\d+) run-ms=(\d+\.\d+)', line)
        if metal:
            gpu.append((int(metal[1]), float(metal[2]), float(metal[3])))
    for a, b in [(20, 60), (45, 55)]:
        left, right = round((clock + a) * 1e6), round((clock + b) * 1e6)
        if missing_presentations(rows, reports, left, right):
            raise SystemExit('missing presentations')
        frames, status = benchmark_window(times, durations, active, left, right)
        print(f'{a}-{b}s host={status} frames={len(frames)} avg={1e6/statistics.mean(frames):.2f} '
              f'low1={low1(frames):.2f} p95_ms={sorted(frames)[round((len(frames)-1)*.95)]/1000:.1f} '
              f'max_ms={max(frames)/1000:.1f} ge41ms={sum(t >= 41000 for t in frames)}')
        for name, events in stages.items():
            slow = [ms for at, ms in events if left < at <= right]
            if slow:
                print(f'{name} slow_events={len(slow)} max_ms={max(slow):.2f}')
        buffers = [(wait, run) for at, wait, run in gpu if left < at <= right]
        if buffers:
            wait, run = max(buffers, key=sum)
            print(f'gpu slow_buffers={len(buffers)} longest_wait_plus_run_ms={wait:.2f}+{run:.2f}')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--benchmark':
        benchmark(Path(sys.argv[2]))
        sys.exit(0)
    if len(sys.argv) not in (3, 4):
        raise SystemExit('frames.py vm.stderr START_LINE [MINUTES] | --benchmark PLAY_DIR')
    minutes = int(sys.argv[3]) if len(sys.argv) == 4 else 1
    intervals, memory = [], []
    with open(sys.argv[1], errors='replace') as f:
        rows, last = measure(f, int(sys.argv[2]), minutes, intervals, memory)
    flush, shown, presented, zero, p50, p95 = zip(*rows)
    print(f'end={last} flush={sum(flush)} shown={sum(shown)} presented={sum(presented)} zero={sum(zero)}')
    print('presented / ~5s', *presented)
    if intervals and len(intervals) == sum(presented) and not sum(zero):
        print(f'Metal seconds={sum(intervals)/1e6:.3f} avg={len(intervals)*1e6/sum(intervals):.2f} '
              f'1% low={low1(intervals):.2f} max_ms={max(intervals)/1000:.1f}')
    if memory:
        print(f'VM windows={len(memory)} compressed_MiB={sum(r[0] for r in memory)/2**20:.2f} '
              f'decompressions={sum(r[1] for r in memory)}')
        for index, label in enumerate(('compression', 'decompression')):
            for active in (True, False):
                peaks = [r[2] for r in memory if bool(r[index]) == active]
                if peaks:
                    print(f'{label}={int(active)} windows={len(peaks)} median_peak_ms={statistics.median(peaks)/1000:.1f} '
                          f'ge49.5ms={sum(p >= 49500 for p in peaks)}')
    print(f'FPS avg={sum(presented)/(60*minutes):.2f} min5s={min(presented)/5:.1f} '
          f'median_window_ms p50={statistics.median(p50):.1f} p95={statistics.median(p95):.1f} worst_p95={max(p95)}')
