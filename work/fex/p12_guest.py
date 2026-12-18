"""Guest-only wait/worker samples and last executed FEX block pair."""
import csv
import os
import struct

FIELDS = ('boot_ns', 'elapsed_ns', 'wait', 'target', 'src', 'dst', 'workers_ns',
          'workers', 'missed', 'cpu_ns', 'queued_ns', 'rchar', 'read_bytes',
          'cpu_id', 'cpu_top_ns', 'read_id', 'read_top_bytes', 'scan_ns')

# Only fixed categories leave the guest. Never store syscall arguments or symbols.
CALLS = {
    'aarch64': {98: 'futex', 73: 'poll', 72: 'poll', 22: 'epoll', 29: 'ioctl',
                63: 'read', 67: 'read', 101: 'timer', 115: 'timer', 207: 'socket'},
    'x86_64': {202: 'futex', 7: 'poll', 271: 'poll', 232: 'epoll', 16: 'ioctl',
               0: 'read', 17: 'read', 35: 'timer', 230: 'timer', 45: 'socket'},
}


def wait_kind(main, ids):
    try:
        symbol = (main/'wchan').read_bytes().strip()
    except OSError:
        symbol = b''
    try:
        fields = (main/'syscall').read_bytes().split()
        nr = int(fields[0])
        call = CALLS.get(os.uname().machine, {}).get(nr)
        if nr == 449:
            call = 'waitv'
        if call == 'futex' and int(fields[2], 0) & 127 in (0, 9):
            addr = int(fields[1], 0)
            return call, ids.setdefault(addr, len(ids)+1)
        if call:
            return call, None
    except (OSError, ValueError, IndexError):
        pass
    for tag in ('futex', 'poll', 'pipe', 'io_schedule', 'hrtimer', 'wait_for_completion', 'sock'):
        if tag.encode() in symbol:
            return tag, None
    return ('unknown' if symbol in (b'', b'0') else 'other'), None


def edge(data, tid):
    if len(data) >= 64 and struct.unpack_from('<BBH', data) == (2, 1, 112):
        for i in range(64, len(data)-111, 112):
            if struct.unpack_from('<I', data, i+4)[0] == tid:
                dst, src = struct.unpack_from('<II', data, i+104)
                if min(src, dst) > 0x80000000:
                    return src & 0x7fffffff, dst & 0x7fffffff
    return None, None


def workers(proc, old, ids):
    current = {}
    active = []
    missed = 0
    for task in (proc/'task').iterdir():
        if task.name == proc.name:
            continue
        try:
            start = (task/'stat').read_bytes().rsplit(b') ', 1)[1].split()[19]
            key = task.name, start
            cpu, queue, _ = map(int, (task/'schedstat').read_bytes().split())
            io = dict(r.split(b': ') for r in (task/'io').read_bytes().splitlines())
            current[key] = cpu, queue, int(io[b'rchar']), int(io[b'read_bytes'])
        except (OSError, ValueError, IndexError, KeyError):
            missed += 1
            continue
        if key not in old:
            missed += 1
            continue
        delta = tuple(x-y for x,y in zip(current[key], old[key]))
        if min(delta) < 0:
            missed += 1
            continue
        active.append((*delta, ids.setdefault(key, len(ids)+1)))
    missed += len(old.keys()-current.keys())
    if not active:
        return current, (0, missed, *([None]*8))
    totals = [sum(col) for col in list(zip(*active))[:4]]
    top = []
    for index in (0, 3):
        row = max(active, key=lambda r: r[index])
        top.extend((row[-1] if row[index] else None, row[index]))
    return current, (len(active), missed, *totals, *top)


def details(proc, file, now):
    out = csv.writer(file)
    out.writerow(FIELDS)
    main = proc/'task'/proc.name
    targets, ids, old = {}, {}, {}
    prev = scanned = None
    while True:
        stamp, state, data = yield
        wait, target = wait_kind(main, targets) if state in ('blocked', 'sleep', 'futex') else ('none', None)
        pair = edge(data, int(proc.name))
        sample = (None,)*12
        if scanned is None or stamp-scanned >= 55_000_000:
            begin = now()
            old, values = workers(proc, old, ids)
            if scanned is not None:
                sample = (stamp-scanned, *values, now()-begin)
            scanned = stamp
        if prev is not None:
            out.writerow((stamp, stamp-prev, wait, target, *pair, *sample))
        prev = stamp
