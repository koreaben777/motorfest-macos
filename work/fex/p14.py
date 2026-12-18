"""Correlate capacity replacements with guest flush gaps, including startup."""
import csv
from pathlib import Path
import sys
import p6


def read(path, guest):
    polls, events = [], []
    with path.open() as f:
        rows = csv.reader(f)
        if next(rows, []) != ['poll_ns', 'slots', 'replacement_ns', 'used_mib', 'missed']:
            raise ValueError('invalid P14 header')
        for stamp, slots, when, used, missed in rows:
            stamp = int(stamp)
            if slots:
                if when or used or missed or int(slots) < 0:
                    raise ValueError('invalid P14 poll')
                polls.append((stamp, int(slots)))
            else:
                event = int(when), int(used), int(missed)
                if not (0 <= event[0] <= stamp and 0 <= event[1] <= 2047 and 0 <= event[2] < 512):
                    raise ValueError('invalid P14 event')
                events.append(event)
    if not guest or [x for x,_ in polls] != [guest[0][0]-guest[0][1]]+[r[0] for r in guest]:
        raise ValueError('P14 and P9 intervals differ')
    return polls, sorted(events)


def report(run, output):
    t = round(float((run/'marks').read_text().split()[1])*1e9)
    g = p6.read_guest(run/'guest.csv')[0]
    polls, events = read(run/'guest.p14', g)
    with (run/'vm.stderr').open('rb') as f:
        _, gaps, _, clocks, _ = p6.read(f, t-2*10**9, t+62*10**9)
    covered = p6.guest_window(clocks, [(a,0,n) for a,n in polls], t, t+60*10**9)
    if not covered or not any(n for _,_,n in covered):
        raise ValueError('no aligned P14 coverage')
    out = csv.writer(output)
    out.writerow(['relative_s','used_mib','missed','gap_end_s','gap_ms','clock_spread_ms'])
    for boot, used, missed in events:
        near = [(host,b) for host,b in clocks if abs(boot-b) < 1500*p6.MS]
        offsets = sorted(h-b for h,b in near)
        if not any(b<=boot for h,b in near) or not any(b>=boot for h,b in near) or offsets[-1]-offsets[0]>5*p6.MS:
            out.writerow([None,used,missed,None,None,None])
            continue
        at = boot + offsets[len(offsets)//2]
        gap = next((((y-t)/1e9,(y-x)/p6.MS) for x,y in gaps if x<=at<=y), (None,None))
        out.writerow([(at-t)/1e9,used,missed,*gap,(offsets[-1]-offsets[0])/p6.MS])
    return sum(bool(n) for _,_,n in covered), len(covered)


if __name__ == '__main__':
    print('valid/total polls', report(Path(sys.argv[1]), sys.stdout), file=sys.stderr)
