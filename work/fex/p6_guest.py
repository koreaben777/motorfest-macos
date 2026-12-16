"""격리 SteamOS에서 TCM 전용 FEX의 스케줄러·JIT 카운터만 수집한다."""
import csv
from contextlib import ExitStack
import os
from pathlib import Path
import struct
import sys
import time

if __name__ == '__main__' and sys.flags.isolated:
    sys.path.append(str(Path(__file__).resolve().parent))
import loading

HEADER = ('boot_ns', 'elapsed_ns', 'main_cpu_ns', 'main_queue_ns',
          'graphics_cpu_ns', 'graphics_queue_ns', 'jit_ticks')
EXTRA = ('jit_count', 'cache_misses', 'read_lock_ticks', 'write_lock_ticks', 'smc_count')
ROLES = tuple(f'{r}_jit_{k}' for r in ('main', 'graphics', 'other') for k in ('ticks', 'count'))


def counters(data):
    # FEX-2612.1 SHMStats.h, Linux 64-bit. Ignore page padding.
    if len(data) < 64 or struct.unpack_from('<BBH', data) != (2, 1, 112):
        return {}
    result = {}
    for off in range(64, len(data)-111, 112):
        tid, jit, smc, miss, read, write, count = struct.unpack_from('<IQ16xQ8x4Q', data, off+4)
        if tid:
            if tid in result:
                return {}
            result[tid] = jit, count, miss, read, write, smc
    return result


def open_stats(proc):
    for folder in (proc / 'root/dev/shm', Path('/dev/shm')):
        try:
            return os.open(folder / f'fex-{proc.name}-stats', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            continue
    return None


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


def snapshot(files):
    result = {}
    for t, stream in files.items():
        try:
            cpu, queue, _ = map(int, os.pread(stream.fileno(), 128, 0).split())
            result[t] = (cpu, queue)
        except (OSError, ValueError):
            continue
    return result


def delta(old, new, width=2, roles=None):
    n = width + (len(ROLES) if roles else 0)
    if not old or old.keys() != new.keys():
        return (None,) * n
    sums = [0] * n
    for tid, values in new.items():
        for i, (a, b) in enumerate(zip(old[tid], values)):
            if b < a:
                return (None,) * n
            sums[i] += b-a
        if roles:
            j = width + roles.get(tid, 4)
            sums[j] += values[0]-old[tid][0]
            sums[j+1] += values[1]-old[tid][1]
    if roles and not any(t in new and r == 0 for t,r in roles.items()):
        sums[width:] = [None] * len(ROLES)
    return tuple(sums)


def collect(proc, out, seconds, p9=False):
    with ExitStack() as streams:
        sample(proc, out, seconds, streams, p9)


def sample(proc, out, seconds, streams, p9):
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
            streams.close()
            fd = open_stats(proc)
            if fd is not None:
                streams.callback(os.close, fd)
            primary, graphics = {}, {}
            for t in [main, *graphics_threads(proc)]:
                try:
                    group = primary if t == main else graphics
                    group[t] = streams.enter_context((t / 'schedstat').open('rb', buffering=0))
                except OSError:
                    continue
            roles = {int(main.name): 0, **{int(t.name): 2 for t in graphics}} if p9 else None
            refresh = now() + 10**9
        m, g = snapshot(primary), snapshot(graphics)
        if not m:
            break
        jit = {}
        if fd is not None:
            size = os.fstat(fd).st_size
            if 64 <= size <= 4 * loading.MiB:
                data = os.pread(fd, size, 0)
                if len(data) == size:
                    jit = counters(data)
        stamp = now()
        if old_main:
            out.writerow((stamp, stamp - prev, *delta(old_main, m),
                          *delta(old_graphics, g), *delta(old_jit, jit, 1+len(EXTRA), roles)))
        old_main, old_graphics, old_jit, prev = m, g, jit, stamp
        time.sleep(.02)


def wait_game():
    # shortcut: P6의 첫 부트스트랩은 16초 뒤 사라졌다. 더 오래 남으면 시작 신호로 교체한다.
    prev = None
    since = time.monotonic()
    for _ in range(300):
        if os.getppid() == 1:
            return None
        proc = loading.game()
        if proc != prev:
            prev, since = proc, time.monotonic()
        elif proc and time.monotonic()-since >= 25:
            return proc
        time.sleep(1)


def trial_path(proc, p9):
    try:
        lines = (proc / 'sched').read_bytes().splitlines()
        ns = next(int(s.split()[-1]) for s in lines if s.startswith(b'se.slice '))
    except (OSError, StopIteration, ValueError):
        ns = 0
    return Path.home() / f'mf32/p{9 if p9 else 7}-{time.time_ns()}-{ns}.csv'


if __name__ == '__main__':
    if sys.platform != 'linux' or len(sys.argv) != 2:
        raise SystemExit('python3 -B p6_guest.py NEW.csv')
    loading.FEX = Path.home() / 'mf32/FEX-Emu/usr/bin/FEX'
    os.nice(5)
    p9 = sys.argv[1] == '--p9'
    trial = p9 or sys.argv[1] == '--trial'
    proc = wait_game() if trial else loading.game()
    if not proc:
        raise SystemExit('TCM FEX not running')
    os.umask(0o077)
    target = trial_path(proc, p9) if trial else sys.argv[1]
    with open(target, 'x', newline='') as file:
        out = csv.writer(file)
        out.writerow(HEADER + EXTRA + (ROLES if p9 else ()))
        try:
            collect(proc, out, 900, p9)
        except (FileNotFoundError, ProcessLookupError):
            pass
