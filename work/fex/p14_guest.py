"""Decode P14 per-thread last capacity replacement, in guest boot time."""
import csv
import struct


def replacements(file):
    out = csv.writer(file)
    out.writerow(('poll_ns', 'slots', 'replacement_ns', 'used_mib', 'missed'))
    last = {}
    while True:
        stamp, data = yield
        slots = 0
        for offset in range(64, len(data)-111, 112):
            tid = struct.unpack_from('<I', data, offset+4)[0]
            if not tid:
                continue
            slots += 1
            word = struct.unpack_from('<Q', data, offset+104)[0]
            if not word or word == last.get(tid):
                continue
            count = word >> 55
            previous = last.get(tid, 0) >> 55
            last[tid] = word
            age = (stamp//1000-word) % (1 << 44)
            out.writerow((stamp, '', stamp//1000*1000-age*1000,
                          (word >> 44) & 2047, (count-previous-1) % 512))
        out.writerow((stamp, slots, '', '', ''))
