"""TCM main thread only. Never persist PCs, mapping paths or syscall arguments."""
import csv
import ctypes as c
import mmap
import os
import struct
import time
from bisect import bisect_right


def records(data):
    pos = 0
    while pos < len(data):
        kind, _, size = struct.unpack_from('=IHH', data, pos)
        if size < 8 or pos + size > len(data):
            raise ValueError('perf record')
        if kind == 9 and size == 24:
            yield struct.unpack_from('=QQ', data, pos+8)
        elif kind in (2, 5, 13) or kind == 9:
            raise ValueError('incomplete perf samples')
        pos += size


def regions(proc):
    result = []
    with (proc/'maps').open('rb') as f:
        for line in f:
            span, mode, *_ = line.split(None, 2)
            if b'x' in mode:
                lo, hi = (int(x, 16) for x in span.split(b'-'))
                result.append((lo, hi, 'J' if line.rstrip().endswith(b' [anon:FEXMemJIT]') else 'X'))
    return result


class Perf:
    def __init__(self, proc):
        # PERF_TYPE_SOFTWARE / TASK_CLOCK, user IP + CLOCK_BOOTTIME, no inheritance.
        attr = c.create_string_buffer(96)
        struct.pack_into('=IIQQQQQ', attr, 0, 1, 96, 1, 5000000, 5, 0, 96 | (1 << 25))
        struct.pack_into('=i', attr, 92, time.CLOCK_BOOTTIME)
        nr = {'aarch64': 241, 'x86_64': 298}[os.uname().machine]
        libc = c.CDLL(None, use_errno=True)
        fd = libc.syscall(nr, attr, int(proc.name), -1, -1, 8)
        if fd < 0:
            raise OSError(c.get_errno(), 'perf')
        try:
            atomic = c.CDLL('libatomic.so.1')
            self.load = getattr(atomic, '__atomic_load_8')
            self.load.restype = c.c_uint64
            self.store = getattr(atomic, '__atomic_store_8')
            self.store.restype = None
            self.ring = mmap.mmap(fd, 9*mmap.PAGESIZE)
        finally:
            os.close(fd)
        self.tail = self.refresh = 0
        self.ids = {}

    def drain(self, proc, stamp):
        # Linux perf_event_mmap_page requires acquire/release on ARM.
        ring = self.ring
        head = self.load(c.byref(c.c_char.from_buffer(ring, 1024)), 2)
        base, size = struct.unpack_from('=QQ', ring, 1040)
        n = head - self.tail
        if not size or base+size > len(ring) or not 0 <= n <= size:
            raise ValueError('perf ring')
        start = self.tail % size
        data = ring[base+start:base+min(start+n, size)] + ring[base:base+max(0, start+n-size)]
        self.store(c.byref(c.c_char.from_buffer(ring, 1032)), c.c_uint64(head), 3)
        self.tail = head
        if data and stamp >= self.refresh:
            self.maps = regions(proc)
            self.refresh = stamp + 10**9
        for ip, when in records(data):
            i = bisect_right(self.maps, (ip+1,))-1
            kind = self.maps[i][2] if i >= 0 and ip < self.maps[i][1] else 'U'
            yield when, kind, self.ids.setdefault(ip >> 6, len(self.ids)+1)


def main_snapshot(main):
    state = 'unknown'
    try:
        s = (main/'stat').read_bytes().rsplit(b') ', 1)[1].split()
        state = {b'R': 'runnable', b'D': 'blocked', b'S': 'sleep'}.get(s[0], 'unknown')
        faults = [int(s[7]), int(s[9])]
    except (OSError, ValueError, IndexError):
        faults = [None, None]
    try:
        io = dict(row.split(b': ') for row in (main/'io').read_bytes().splitlines())
        reads = [int(io[b'rchar']), int(io[b'read_bytes'])]
    except (OSError, ValueError, KeyError):
        reads = [None, None]
    try:
        if state == 'sleep' and b'futex' in (main/'wchan').read_bytes():
            state = 'futex'
    except OSError:
        pass
    return faults + reads, state


COLUMNS = ('boot_ns', 'elapsed_ns', 'event', 'id', 'minor', 'major', 'rchar', 'read_bytes', 'perf_error')


def probe(proc, file):
    out = csv.writer(file)
    out.writerow(COLUMNS)
    main = proc/'task'/proc.name
    perf = old = None
    error = 0
    try:
        try:
            perf = Perf(proc)
        except (OSError, AttributeError, KeyError) as exc:
            error = getattr(exc, 'errno', None) or -1
        while True:
            stamp = yield
            values, state = main_snapshot(main)
            if perf:
                try:
                    for when, kind, token in perf.drain(proc, stamp):
                        out.writerow((when, 0, kind, token, '', '', '', '', ''))
                except (OSError, ValueError, struct.error):
                    perf.ring.close()
                    perf = None
                    error = -2
            if old:
                deltas = [b-a if None not in (a,b) and b >= a else None for a,b in zip(old, values)]
                out.writerow((stamp, stamp-prev, state, '', *deltas, error))
            old, prev = values, stamp
    finally:
        if perf:
            perf.ring.close()
