"""Connect P22 submit gaps to P23 command buffers and guest scheduling events."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from pathlib import Path
import statistics
import struct
import sys

import p6
import p19
import p22
import p22d
from p6 import MS

LINK = struct.Struct('<QQQHHHH')
SCHED = struct.Struct('<QIHH')
SECOND = 10**9


def links(data, points):
    begins, submits, waits = {}, {}, []
    wanted = set(points['submit'])
    if len(data) % LINK.size:
        raise ValueError('partial P23 link')
    for at, first, ready, tag, recorder, queue, count in LINK.iter_unpack(data):
        if not at or not tag:
            raise ValueError('invalid P23 tag')
        if queue:
            if count and not (recorder and 0 < first <= ready <= at):
                raise ValueError('invalid buffer timing')
            if at in wanted:
                if at in submits:
                    raise ValueError('ambiguous submission')
                submits[at] = queue, tag, first, ready, recorder, count
        elif count:
            if count not in b'FWA' or first < at:
                raise ValueError('invalid wait')
            waits.append((at, first, tag, chr(count)))
        elif points['begin'][0] <= at <= points['begin'][-1]:
            begins[at] = tag if at not in begins else None
    if len(submits) != len(points['submit']):
        raise ValueError('incomplete P23 submissions')
    return begins, submits, waits


def schedule(data, start, end):
    events = defaultdict(list)
    if len(data) % SCHED.size:
        raise ValueError('partial P23 scheduler event')
    armed = {}
    for at, value, tag, code in SCHED.iter_unpack(data):
        if not at or code not in (1, 2, 3, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16):
            raise ValueError('invalid scheduler event')
        if code in (5, 6, 7):
            if at < end and tag in armed:
                armed[tag] = None
            elif at < start:
                armed[tag] = value if code == 5 else None
        if start - SECOND < at < end + SECOND:
            events[tag].append((at, code, value))
    valid = {}
    for tag, rows in events.items():
        if armed.get(tag) is None or rows[0][0] >= start or rows[-1][0] <= end:
            continue
        valid[tag] = sorted(rows)
    main = [k for k in valid if armed[k] == 1]
    if len(main) != 1:
        raise ValueError('incomplete primary scheduler coverage')
    return valid, main[0]


def offcpu(events, a, b):
    # An individual wake is bracketed by switch-in minus all queued time and switch-in.
    lo = bisect_left(events, (a,))
    hi = bisect_right(events, (b, 999))
    spans = events[lo:hi]
    left = next((r for r in reversed(events[:lo]) if r[1] >= 9), None)
    right = next((r for r in events[hi:] if r[1] >= 9), None)
    if not left or not right or a-left[0] > 50*MS or right[0]-b > 50*MS:
        return None
    window = events[bisect_left(events, left):bisect_right(events, right)]
    if any(5 <= code <= 7 for _, code, _ in window):
        return None
    queued = (right[2]-left[2]) % 2**32
    if queued > right[0]-left[0]:
        return None
    transitions = [(t, code) for t, code, _ in spans if code <= 3]
    return queued, transitions, [code for _, code, _ in spans if code >= 9]


def intervals(steps, a, b):
    # A switch-in at the left edge means the task was already off CPU.
    off = a if steps and steps[0][1] == 1 else None
    reason = None
    total = blocked = 0
    longest = None
    for at, code in steps:
        if (off is None) == (code == 1):
            raise ValueError('nonalternating switches')
        if code != 1:
            off, reason = at, code
            continue
        total += at-off
        if reason == 2:
            blocked += at-off
            if longest is None or at-off > longest[1]-longest[0]:
                longest = off, at
        off = None
    if off is not None:
        total += b-off
    return total, blocked, longest


def follow(submits, ordered, b, first, tag):
    # The immediate submit may be a different buffer. Compare exact guest stamps only.
    i = bisect_right(ordered, b)
    if i == len(ordered) or not tag:
        return None
    at = ordered[i]
    queue, _, start, ready, recorder, count = submits[at]
    if queue == submits[b][0] and count == 1 and (start, recorder) == (first, tag):
        return ready-first, at-ready
    return None


def preceding_submit(submits, ordered, a, first, b, tag):
    # The buffer recorded first may be submitted second, after a later buffer.
    matched = follow(submits, ordered, b, first, tag)
    if not matched or submits[a][:2] != (submits[b][0], tag):
        return None
    _, owner, _, ready, _, count = submits[b]
    second = ordered[bisect_right(ordered, b)]
    if owner != tag or submits[second][1] != tag or not count:
        return None
    first_ready = first + matched[0]
    return ready-first_ready, b-ready, second-b


def before_recording(submit, ready_delta, events, begins):
    _, owner, start, ready, recorder, count = submit
    done = ready - ready_delta
    if count != 1 or recorder != owner or owner not in events or start < done:
        return None
    # End calls lack a thread tag. Exclude switches inconsistent with same-thread recording.
    trace = events[owner]
    window = trace[bisect_left(trace, (done,)):bisect_right(trace, (start, 999))]
    steps = [(at, code) for at, code, _ in window if code <= 3]
    if steps and (steps[0][1] == 1 or steps[-1][1] != 1):
        return None
    off = intervals(steps, done, start)[0]
    other = bisect_left(begins, start) - bisect_right(begins, done) if start > done else 0
    return (start-done)/MS, (start-done-off)/MS, off/MS, (ready-start)/MS, other


def report(run, reference):
    signal = p22d.report(run, reference, complete_windows=True)
    corr, shift = p22d.alignment(reference, signal)
    if corr < .95 or abs(shift) == 70:
        raise ValueError('ambiguous scene shift')
    t = round(float((run/'marks').read_text().split()[1])*SECOND)
    end = t+60*SECOND
    with (run/'vm.stderr').open('rb') as stream:
        _, gaps, _, clocks, _ = p6.read(stream, t, end)
    guest = p6.read_guest(run/'guest.csv')[0]
    with (run/'guest.p22').open('rb') as stream:
        start_bound = p6.clock_bounds(clocks, t, t+1)
        end_bound = p6.clock_bounds(clocks, end-1, end)
        if not start_bound or not end_bound:
            raise ValueError('missing benchmark clock anchors')
        points, _ = p22.read(stream, t-start_bound[1], end-end_bound[0])
    begins, submits, waits = links((run/'guest.p23').read_bytes(), points)
    origin = t+shift*100*MS
    left, right = origin+21*SECOND, origin+53*SECOND
    bounds = p6.clock_bounds(clocks, left, right)
    if not bounds:
        raise ValueError('missing P23 clock anchors')
    low, high = bounds
    events, main = schedule((run/'guest.sched').read_bytes(), left-low, right-high)
    print('main', main, 'complete scheduler traces', len(events))
    for a, b in [(t+20*SECOND, end), (left, right)]:
        samples = p6.guest_window(clocks, guest, a, b)
        rows = [r for r in samples if r[13] is not None]
        print('samples valid/all', len(rows), len(samples), 'miss smc main_count main_jit_ms',
              *(sum(r[i] for r in rows) for i in (8, 11, 13)), round(sum(r[12] for r in rows)/24000, 3))
    pairs = []
    q = points['begin']
    for a,b in zip(points['submit'], points['submit'][1:]):
        if not left <= a+low < b+high <= right:
            continue
        i,j = bisect_right(q, a), bisect_left(q, b)
        if j-i > 100:
            pairs.append((a,q[i],b))
    if len(pairs) < 2:
        raise ValueError('missing scene pairs')
    delays = [(first-a)/MS for a,first,b in pairs]
    ordered = points['submit']
    following = [follow(submits, ordered, b, first, begins.get(first)) for a,first,b in pairs]
    print('matched second submit (sparse tags)', sum(x is not None for x in following))
    parts, preparation = [], []
    for a, first, b in pairs:
        tag = begins.get(first)
        part = preceding_submit(submits, ordered, a, first, b, tag)
        if part is None:
            continue
        parts.append(part)
        split = before_recording(submits[b], part[0], events, q)
        if split is not None:
            preparation.append(split)
    if preparation:
        print('single buffer, same recorder', len(preparation),
              'median (before ms, on CPU ms, off CPU ms, recording ms, intervening begins across threads)',
              tuple(round(statistics.median(col), 4) for col in zip(*preparation)))
    if parts:
        print('same queue/thread', len(parts), 'later ready', sum(p[0] > 0 for p in parts),
              'median ms (ready delta, first submit lag, submit spacing)',
              tuple(round(statistics.median(col)/MS, 4) for col in zip(*parts)))
    print('pairs', len(pairs), 'median p95', round(statistics.median(delays), 3),
          round(statistics.quantiles(delays, n=100, method='inclusive')[94], 3),
          'same queue', sum(submits[a][0] == submits[b][0] for a,_,b in pairs),
          'linked first', sum(submits[b][2] == first for a,first,b in pairs))
    mid = (low+high)//2
    for scene in (25.451, 32.215, 43.016):
        center = origin + round(scene*SECOND)
        fixed = p6.guest_window(clocks, guest, center-250*MS, center+250*MS)
        if fixed and all(r[13] is not None for r in fixed):
            print('scene +/-250ms, samples, main attempts, CompileBlock ms', scene, len(fixed),
                  sum(r[13] for r in fixed), round(sum(r[12] for r in fixed)/24000, 3))
        a,first,b = max((x for x in pairs if abs((x[0]+mid-origin)/SECOND-scene)<.35),
                        key=lambda x:x[2]-x[0])
        queue, owner, start, ready, recorder, count = submits[b]
        tag = begins.get(first)
        print('scene', scene, 'submit_s', round((a+mid-t)/SECOND,4),
              'before after ms', round((first-a)/MS,3), round((b-first)/MS,3),
              'queue/thread', submits[a][:2], (queue,owner), 'first tag', tag,
              'buffers', count, 'recorder', recorder, 'start vs first, ready to submit ms',
              (round((start-first)/MS,3), round((b-ready)/MS,3)) if count else None)
        matched = follow(submits, ordered, b, first, tag)
        print('first to ready, ready to second submit ms',
              None if not matched else tuple(round(v/MS, 4) for v in matched))
        candidates = [(x,y) for x,y in gaps if a+high <= x <= first+low and y-x >= 40*MS]
        if len(candidates) == 1:
            x,y = candidates[0]
            edge = p19.crossing(clocks, guest, x)
            inside = p6.guest_stats(clocks, guest, x, y)
            print('flush ms, main attempts (edge, inside)', round((y-x)/MS, 3),
                  edge[13] if edge else None, inside[12])
        polls = [r for r in guest if a < r[0] and r[0]-r[1] < first]
        print('overlap polls (ms from submit, cpu ms, main attempts, jit ms)',
              [(round((r[0]-a)/MS,2),round(r[2]/MS,2),r[13],
                None if r[12] is None else round(r[12]/24000,2)) for r in polls])
        overlap = [(k, who, min(first, y)-max(a, x)) for x,y,who,k in waits if a<y and x<first]
        print('successful waits, max overlap ms', [k for k,_,_ in overlap],
              round(max((n for _,_,n in overlap), default=0)/MS, 4))
        if not tag or tag not in events:
            raise ValueError('first recorder has no scheduler trace')
        for who in dict.fromkeys([tag, main, submits[a][1], owner, recorder]):
            if who not in events:
                continue
            result = offcpu(events[who], a, first)
            if not result:
                raise ValueError('missing scheduler poll')
            queued, steps, kinds = result
            total, blocked, peak = intervals(steps, a, first)
            print('tag', who, 'off ms', round(total/MS,3), 'nonpreempt ms', round(blocked/MS,3),
                  'queue bound ms', round(queued/MS,4), 'poll kinds', kinds,
                  'longest nonpreempt start, earliest wake, resume, to begin ms',
                  None if not peak else tuple(round(n/MS,3) for n in (
                      peak[0]-a, max(peak[0],peak[1]-queued)-a, peak[1]-a, first-peak[1])))


if __name__ == '__main__':
    control = p22d.report(Path(sys.argv[1]))
    for path in sys.argv[2:]:
        report(Path(path), control)
