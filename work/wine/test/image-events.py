"""Summarize the opt-in winevulkan image events. Never print unparsed lines."""
from collections import Counter, defaultdict, deque
import re
import sys


def read(lines, probe=False):
    ids, streams = set(), defaultdict(list)
    target = 'probe.exe' if probe else 'thecrewmotorfest.exe'
    for line in lines:
        fields = line.rstrip().split(':', 6)
        if len(fields) == 7:
            time, pid, tid, level, channel, func, _ = fields
            if (channel == 'loaddll' and 'Loaded ' in line and
                    '\\' + target + '"' in line.lower()):
                if not re.fullmatch('[0-9a-f]{4,8}', pid):
                    raise ValueError
                ids.add(pid)
        if ':trace:fximg:' not in line:
            continue
        match = re.fullmatch(r'(\d+\.\d+):([a-f0-9]{4,8}):([a-f0-9]{4,8}):trace:fximg:fx_event '
                             r'evt (\d+) (image|swap|view|built|drop|dropview|dropswap|end|fail)'
                             r' (\d+) (\d+) (\d+) (\d+) (\d+)', line.rstrip())
        if not match:
            raise ValueError
        time, pid, tid, seq, kind, *args = match.groups()
        streams[pid].append((int(seq), tid, kind, *map(int, args)))
    return {pid: streams[pid] for pid in sorted(ids) if streams[pid]}


def classify(rows):
    live, pending, history = {}, {}, defaultdict(lambda: deque(maxlen=5))
    stats, samples = Counter(), []
    for index, (seq, tid, kind, dev, obj, ref, fmt, flags) in enumerate(rows, 1):
        if seq != index or not dev or (kind in ('image', 'swap', 'view', 'built') and not obj):
            raise ValueError
        key = dev, obj
        stats[kind] += 1
        if kind == 'view':
            if tid in pending:
                raise ValueError
            pending[tid] = key
            previous = live.get(key, ('unknown', 0))[0]
            stats['input_' + previous] += 1
            if previous not in ('image', 'swap') and len(samples) < 3:
                samples.append((seq, previous, fmt, flags, list(history[key])))
        elif kind in ('image', 'swap', 'built'):
            if kind == 'built' and pending.pop(tid, None) != (dev, ref):
                raise ValueError
            if kind == 'swap' and not ref:
                raise ValueError
            if key in live and live[key][0] != 'dead' and not (kind == 'swap' and live[key] == (kind, ref)):
                stats['overlap'] += 1
            live[key] = kind, ref
        elif kind in ('drop', 'dropview') and obj:
            live[key] = 'dead', 0
        elif kind == 'dropswap' and obj:
            for k in [k for k, v in live.items() if k[0] == dev and v == ('swap', obj)]:
                live[k] = 'dead', 0
        elif kind == 'end':
            live = {k: v for k, v in live.items() if k[0] != dev}
            for k in [k for k in history if k[0] == dev]:
                del history[k]
        elif kind == 'fail' and flags == 1:
            if pending.pop(tid, None) is None:
                raise ValueError
        if kind in ('image', 'built', 'swap', 'drop', 'dropview') and obj:
            history[key].append((seq, kind, fmt))
    stats['pending'] = len(pending)
    return stats, samples


def main(path, probe):
    with open(path, encoding='utf-8', errors='replace') as f:
        streams = read(f, probe)
    if not streams:
        raise ValueError
    ok = False
    for pid, rows in streams.items():
        s, samples = classify(rows)
        print('D31-P%s-N%d-I%d-V%d-B%d-F%d-O%d-PEND%d' % (
            pid.upper(), len(rows), s['image'], s['view'], s['built'], s['fail'], s['overlap'], s['pending']))
        print('D31-IMG%d-SWAP%d-VIEW%d-DEAD%d-UNK%d' % tuple(
            s['input_' + k] for k in ('image', 'swap', 'built', 'dead', 'unknown')))
        if s['view']:
            ok = True
        for seq, kind, fmt, flags, prior in samples:
            print('D31-BAD%d-%s-F%d-A%d' % (seq, kind.upper(), fmt, flags))
            print('D31-HIST-' + '-'.join('%d%s%d' % (n, k.upper(), f) for n, k, f in prior))
        # Show the chain and its consumers using process-local serials only.
        stop = samples[0][0] if samples else len(rows)
        for n, _, kind, dev, obj, ref, _, _ in rows[max(0, stop - 20):stop]:
            if kind in ('swap', 'view', 'built'):
                print('D31-%d-%s-D%d-X%d-R%d' % (n, kind.upper(), dev, obj, ref))
        if probe and (len(streams) != 1 or s['image'] != 8 or s['input_image'] != 16 or
                      s['built'] != 16 or s['dropview'] != 16 or s['drop'] != 8 or
                      s['fail'] or samples or s['overlap'] or s['pending']):
            raise ValueError
    if not ok:
        raise ValueError
    print('D31-PARSED')


def selftest():
    prefix = '42.000:0014:0018:trace:'
    header = prefix + 'loaddll:build_module Loaded "X:\\TheCrewMotorfest.exe"'
    def events(*records):
        lines = [header] + [prefix + 'fximg:fx_event evt ' + r for r in records]
        return classify(read(lines)['0014'])
    seq = ['1 image 1 2 0 37 4', '2 view 1 2 0 37 1', '3 built 1 3 2 37 0', '4 drop 1 2 0 0 0',
           '5 view 1 2 0 37 1', '6 built 1 2 2 37 0', '7 view 1 2 0 37 1']
    s, samples = events(*seq)
    assert [x[1] for x in samples] == ['dead', 'built'] and s['input_image'] == s['pending'] == 1
    swap = ['1 swap 1 3 2 0 0', '2 view 1 3 0 44 1', '3 built 1 4 3 44 0']
    s, samples = events(*swap, '4 view 1 4 0 44 1')
    assert s['input_swap'] == s['input_built'] == 1
    assert samples == [(4, 'built', 44, 1, [(3, 'built', 44)])]
    assert events(*swap, '4 view 1 3 0 44 1')[1] == []
    assert events(*swap, '4 dropswap 1 2 0 0 0', '5 view 1 3 0 44 1')[0]['input_dead'] == 1
    assert events('1 image 1 2 0 37 4', '2 view 3 2 0 37 1')[0]['input_unknown'] == 1
    for bad in ['2 view 1 2 0 37 1', '1 view 1 0 0 37 1', '1 other 1 2 0 37 1']:
        try:
            events(bad)
        except ValueError:
            continue
        raise AssertionError('accepted bad event')
    print('PASS')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
    elif len(sys.argv) == 3 and sys.argv[1] in ('probe', 'game'):
        try:
            main(sys.argv[2], sys.argv[1] == 'probe')
        except (OSError, ValueError):
            sys.exit('D31-INCONCLUSIVE')
    else:
        sys.exit('usage: image-events.py probe|game FILE or --selftest')
