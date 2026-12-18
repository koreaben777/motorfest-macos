"""TCM P5·P6에서 긴 제출 공백과 겹친 게스트 화면 갱신, Venus 진행량을 찾는다."""
import argparse
from bisect import bisect_left
import csv
from itertools import islice
from pathlib import Path
import re
import sys

MS = 10**6


def read(lines, start, end):
    created, flushes, venus, clocks, submissions = [], [], [], [], []
    for row in lines:
        if not row.endswith(b'\n'):
            continue
        if b'perf: p5-ns ' in row:
            fields = row.partition(b'perf: p5-ns ')[2].split()
            if len(fields) != 7:
                raise ValueError('incomplete P5 record')
            at = int(fields[0])
            if at and start <= at <= end:
                created.append(at)
        elif b'perf: p6-submit ' in row:
            prev, at, done = map(int, row.partition(b'perf: p6-submit ')[2].split())
            if not 0 <= prev <= at <= done:
                raise ValueError('invalid queue timing')
            submissions.append((prev, at, done))
        elif b'perf: p6-ns ' in row:
            a, b, ctrl, ring = map(int, row.partition(b'perf: p6-ns ')[2].split())
            if 0 < a <= b and b-a <= MS:
                venus.append((a, b, ctrl, ring))
        elif b'perf: p6-clock ' in row:
            at, boot = map(int, row.partition(b'perf: p6-clock ')[2].split())
            clocks.append((at, boot * MS))
        elif b'perf: slow-flush-us ' in row:
            m = re.search(rb'slow-flush-us (\d+) gap-us=(\d+)', row)
            if m:
                stamp, duration = map(int, m.groups())
                flushes.append(((stamp-duration)*1000, stamp*1000))
    # P5는 완료 시 기록하므로 생성 순서를 복원한다.
    created.sort()
    return created, sorted(flushes), sorted(venus), sorted(clocks), submissions


def activity_rows(venus, a, b):
    rows = venus[bisect_left(venus, (a,)):bisect_left(venus, (b,))]
    if rows and rows[-1][1] > b:
        rows.pop()
    if (len(rows) < 2 or rows[0][0]-a > 10*MS or b-rows[-1][1] > 10*MS or
            any(y[0]-x[0] > 10*MS or y[2] < x[2] or y[3] < x[3]
                for x, y in zip(rows, rows[1:]))):
        return []
    return rows


def activity(venus, a, b):
    rows = activity_rows(venus, a, b)
    if not rows:
        return (None,) * 3
    return ((rows[-1][0]-rows[0][0])/MS, rows[-1][2]-rows[0][2], rows[-1][3]-rows[0][3])


def clock_bounds(clocks, a, b):
    i = bisect_left(clocks, (a+1,))
    j = bisect_left(clocks, (b,))
    if not i or j == len(clocks):
        return None
    anchors = clocks[i-1:j+1]
    offsets = [host-boot for host, boot in anchors]
    if max(offsets)-min(offsets) > 5*MS or any(
            y[0]-x[0] > 1500*MS for x, y in zip(anchors, anchors[1:])):
        return None
    return min(offsets), max(offsets)


def guest_window(clocks, guest, a, b):
    offsets = clock_bounds(clocks, a, b)
    if not guest or not offsets:
        return []
    # 하트비트 전달 지연은 미확인이다. 양 끝에 걸친 게스트 표본을 뺀다.
    low, high = offsets
    lo = bisect_left(guest, (a-low,))
    hi = bisect_left(guest, (b-high+1,))
    return [r for r in guest[lo:hi] if r[0]-r[1]+low >= a]


def guest_stats(clocks, guest, a, b):
    rows = guest_window(clocks, guest, a, b)
    if not rows or any(r[1] <= 0 or r[1] > 40*MS for r in rows):
        return (None,) * (len(guest[0])-1 if guest else 6)
    sums = [sum(col) if None not in col else None for col in list(zip(*rows))[1:]]
    return tuple(x/MS if x is not None else None for x in sums[:5]) + tuple(sums[5:])


def report(data, guest, minimum, start, end):
    created, flushes, venus, clocks, submissions = data
    if submissions:
        gaps = sorted((a, b) for a,b,_ in submissions if a and a >= start and b <= end)
    else:
        gaps = zip(created, islice(created, 1, None))
    slow = [(x,y) for _,x,y in submissions if y-x >= MS]
    for a, b in gaps:
        if b-a < minimum:
            continue
        flush = max((y-x for x,y in flushes if x < b and y > a), default=None)
        blocked = max((min(y,b)-max(x,a) for x,y in slow if x < b and y > a), default=0)
        yield (a, b, (b-a)/MS, flush/MS if flush else None, blocked/MS if submissions else None,
               *activity(venus, a, b), *guest_stats(clocks, guest, a, b))


def read_guest(path):
    guest = []
    from p6_guest import HEADER, EXTRA, ROLES
    with path.open() as file:
        rows = csv.reader(file)
        header = tuple(next(rows, ()))
        if header not in (HEADER, HEADER + EXTRA, HEADER + EXTRA + ROLES):
            raise ValueError('invalid guest header')
        extra = header[len(HEADER):]
        for row in rows:
            if len(row) != len(header) or not all(row[:2]) or any(x and not x.isdigit() for x in row):
                raise ValueError('invalid guest sample')
            sample = tuple(int(x) if x else None for x in row)
            if not sample[1] or (guest and sample[0]-sample[1] != guest[-1][0]):
                raise ValueError('discontinuous guest samples')
            if len(header) == len(HEADER + EXTRA + ROLES) and any(x is not None for x in sample[12:]):
                if (None in sample[12:] or sum(sample[12::2]) != sample[6]
                        or sum(sample[13::2]) != sample[7]):
                    raise ValueError('inconsistent JIT roles')
            guest.append(sample)
        if not guest:
            raise ValueError('empty guest capture')
    return guest, extra


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('start_ns', type=int, help='CLOCK_UPTIME_RAW nanoseconds')
    p.add_argument('end_ns', type=int)
    p.add_argument('--guest', type=Path)
    p.add_argument('--min-ms', type=int, default=40)
    args = p.parse_args()
    if args.start_ns < 0 or args.end_ns <= args.start_ns or args.min_ms < 1:
        p.error('invalid interval')
    try:
        guest, extra = read_guest(args.guest) if args.guest else ([], ())
    except ValueError as e:
        p.error(str(e))
    with (args.directory / 'vm.stderr').open('rb') as file:
        data = read(file, args.start_ns, args.end_ns)
    if data[4]:
        if args.min_ms < 10 or data[0]:
            p.error('P6 requires a separate run and at least 10ms')
        if not any(a <= args.end_ns and b >= args.start_ns for a,b,_ in data[4] if a):
            p.error('no P6 trace in interval')
    elif len(data[0]) < 2:
        p.error('no submission pair in interval')
    out = csv.writer(sys.stdout)
    out.writerow(('start_ns', 'end_ns', 'gap_ms', 'overlapping_flush_ms', 'max_slow_submit_overlap_ms', 'host_sample_ms',
                  'ctrl', 'venus', 'guest_sample_ms', 'main_cpu_ms', 'main_queue_ms',
                  'graphics_cpu_ms', 'graphics_queue_ms', 'jit_ticks', *extra))
    out.writerows(report(data, guest, args.min_ms*MS, args.start_ns, args.end_ns))
