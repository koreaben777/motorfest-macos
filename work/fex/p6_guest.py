"""격리 SteamOS에서 TCM 전용 FEX의 스케줄러·JIT 카운터만 수집한다."""
import csv
import os
from pathlib import Path
import sys
import time

import loading

HEADER = ('boot_ns', 'elapsed_ns', 'main_cpu_ns', 'main_queue_ns',
          'graphics_cpu_ns', 'graphics_queue_ns', 'jit_ticks')


def graphics_threads(proc):
    found = set()
    for t in (proc / 'task').iterdir():
        try:
            name = (t / 'comm').read_bytes().lower()
        except OSError:
            continue
        if t.name != proc.name and any(tag in name for tag in
                                       (b'render', b'vulkan', b'vkd3d', b'dxvk', b'graphics')):
            found.add(t)
    return found


def snapshot(threads):
    result = {}
    for t in threads:
        try:
            cpu, queue, _ = map(int, (t / 'schedstat').read_bytes().split())
            result[t] = (cpu, queue)
        except (OSError, ValueError):
            continue
    return result


def delta(old, new):
    if not old or old.keys() != new.keys():
        return None, None
    pairs = [tuple(b-a for a, b in zip(old[k], new[k])) for k in old]
    if any(min(pair) < 0 for pair in pairs):
        return None, None
    return tuple(map(sum, zip(*pairs)))


def collect(proc, out, seconds):
    now = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    main = proc / 'task' / proc.name
    prev = now()
    limit = prev + seconds * 10**9
    refresh = 0
    old_main, old_graphics, old_jit = {}, {}, {}
    while now() < limit:
        if now() >= refresh:
            if not (proc / 'exe').samefile(loading.FEX) or not (proc / 'comm').read_bytes().lower().startswith(b'thecrewmotorf'):
                break
            graphics = graphics_threads(proc)
            refresh = now() + 10**9
        m, g = snapshot([main]), snapshot(graphics)
        if not m:
            break
        jit = {tid: (v[0], 0) for tid, v in loading.stats(proc).items()}
        stamp = now()
        if old_main:
            out.writerow((stamp, stamp - prev, *delta(old_main, m),
                          *delta(old_graphics, g), delta(old_jit, jit)[0]))
        old_main, old_graphics, old_jit, prev = m, g, jit, stamp
        time.sleep(.02)


if __name__ == '__main__':
    if sys.platform != 'linux' or len(sys.argv) != 2:
        raise SystemExit('python3 -B p6_guest.py NEW.csv')
    loading.FEX = Path.home() / 'mf32/FEX-Emu/usr/bin/FEX'
    proc = loading.game()
    if not proc:
        raise SystemExit('TCM FEX not running')
    os.umask(0o077)
    with open(sys.argv[1], 'x', newline='') as file:
        out = csv.writer(file)
        out.writerow(HEADER)
        try:
            collect(proc, out, 900)
        except (FileNotFoundError, ProcessLookupError):
            pass
