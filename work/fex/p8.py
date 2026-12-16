"""TCM 벤치마크에서 같은 표시 구간의 P8 누적 카운터를 CSV로 비교한다."""
from bisect import bisect_right
import csv
from pathlib import Path
import sys

import frames
import p6
from p6_guest import ROLES

NS = 10**9
FIELDS = ('encode_ms', 'commit', 'valid_gpu', 'gpu_ms', 'pass', 'restart',
          'graphics', 'same_graphics', 'compute', 'same_compute', 'sets', 'stage_sets')


def counters(lines):
    rows = []
    for line in lines:
        if 'perf: p8-ns ' not in line or not line.endswith('\n'):
            continue
        row = tuple(map(int, line.partition('perf: p8-ns ')[2].split()))
        if len(row) != 1 + len(FIELDS) or min(row) < 0:
            raise ValueError('invalid P8 record')
        rows.append(row)
    return sorted(rows)


def window(rows, times, start, end):
    # 실제 표본 경계로 표시 수를 센다. 200ms 표본이 두 번 이상 비면 비교하지 않는다.
    samples = [r for r in rows if start <= r[0] <= end]
    if (len(samples) < 2 or samples[0][0]-start > NS//2 or end-samples[-1][0] > NS//2
            or any(b[0]-a[0] > NS//2 for a, b in zip(samples, samples[1:]))):
        raise ValueError('incomplete P8 window')
    a, b = samples[0], samples[-1]
    n = bisect_right(times, b[0]//1000) - bisect_right(times, a[0]//1000)
    if not n or times[-1]*1000 < b[0] or times[0]*1000 > a[0]:
        raise ValueError('incomplete presentation window')
    diff = [y-x for x,y in zip(a[1:],b[1:])]
    if min(diff) < 0:
        raise ValueError('P8 counters reset')
    return a[0], b[0], n, [v / n / (10**6 if k.endswith('_ms') else 1) for k,v in zip(FIELDS,diff)]


def compare(d):
    _, clock = map(float, (d / 'marks').read_text().split())
    start = round(clock*NS)
    lines = (d / 'vm.stderr').read_text(errors='replace').splitlines(keepends=True)
    reports = []
    frames.measure(lines, int((d / 'startline').read_text())+1, reports=reports)
    times, _ = frames.timeline(reports)
    rows = counters(lines)
    with (d / 'vm.stderr').open('rb') as f:
        venus, clocks = p6.read(f, start, start+60*NS)[2:4]
    guest, extra = p6.read_guest(d / 'guest.csv') if (d / 'guest.csv').exists() else ([], ())
    if guest and extra[-len(ROLES):] != ROLES:
        raise ValueError('P9 role data required')
    out = csv.writer(sys.stdout)
    out.writerow(('from_s','to_s','sample_s','frames','venus_per_frame',*FIELDS,'role_sample_s',*ROLES))
    for left,right in [(20,60),(20,30),(45,60)]+[(s,s+5) for s in range(20,60,5)]:
        a,b,n,data = window(rows, times, start+left*NS, start+right*NS)
        _,_,commands = p6.activity(venus, a, b)
        samples = [r for r in p6.guest_window(clocks, guest, a, b) if r[12] is not None]
        roles = [sum(col) for col in list(zip(*samples))[12:]] if samples else [None]*len(ROLES)
        out.writerow((left,right,round((b-a)/NS,3),n,round(commands/n,2) if commands is not None else None,
                      *(round(v,4) for v in data),round(sum(r[1] for r in samples)/NS,3),*roles))


if __name__ == '__main__':
    compare(Path(sys.argv[1]))
