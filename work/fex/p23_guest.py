"""P23 scheduler sidecar for the validated game only. No TIDs, paths or addresses on disk."""
import os
import struct
import time


def switch_rows(data):
    if len(data) % 16:
        raise ValueError('partial switch')
    for event, misc, size, when in struct.iter_unpack('=IHHQ', data):
        if event != 14 or size != 16 or not when:
            raise ValueError('lost or unexpected switch')
        # in, out, preempted
        yield when, 1 if not misc & 8192 else 3 if misc & 16384 else 2


def tagged_tasks(proc):
    # A thread-local open file pins the schedstat alias until the thread exits.
    tasks = {}
    for f in (proc/'fd').iterdir():
        try:
            name = os.readlink(f)
            if not name.endswith('/schedstat') or not name.startswith(str(proc)+'/task/'):
                continue
            task = (proc/'task'/name.split('/')[-2])
            if task.name.isdigit() and int(f.name) < 65536 and task.is_dir():
                tasks[int(f.name)] = task
        except OSError:
            continue
    return tasks


def switches(proc, file, Perf):
    record = struct.Struct('<QIHH')
    now = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    refresh = written = 0
    active = {}
    kinds = ('futex', 'waitv', 'ioctl', 'poll', 'epoll', 'timer', 'read')
    try:
        while True:
            stamp = yield
            # Trial starts at host log +450s. Skip menu traffic to stay inside 128 MiB.
            if not 390 <= stamp/1e9 <= 540 or written >= 8*1024*1024 - 16384:
                continue
            if stamp >= refresh:
                tasks = tagged_tasks(proc)
                if not any(t.name == proc.name for t in tasks.values()):
                    tasks[0] = proc/'task'/proc.name
                refresh = stamp + 3_000_000_000
                for tag, (task, perf) in list(active.items()):
                    if tasks.get(tag) != task:
                        if perf:
                            perf.ring.close()
                        del active[tag]
                for tag, task in sorted(tasks.items()):
                    if tag in active or len(active) >= 16:
                        continue
                    try:
                        perf = Perf(task, True)
                    except (OSError, AttributeError, KeyError):
                        perf = None
                    active[tag] = task, perf
                    file.write(record.pack(now(), int(task.name == proc.name), tag, 5 if perf else 6))
                    written += 1
            for tag, (task, perf) in list(active.items()):
                try:
                    if perf:
                        for data in perf.drain(None, stamp):
                            for when, event in switch_rows(data):
                                file.write(record.pack(when, 0, tag, event))
                                written += 1
                    queue = int((task/'schedstat').read_bytes().split()[1])
                    at = now()
                    kind = wait_kind(task, {})[0]
                    code = 10 + kinds.index(kind) if kind in kinds else 9
                    file.write(record.pack(at, queue & 0xffffffff, tag, code))
                    written += 1
                except (ValueError, OSError, IndexError, struct.error):
                    if perf:
                        perf.ring.close()
                    del active[tag]
                    file.write(record.pack(now(), 0, tag, 7))
                    written += 1
    finally:
        for _, perf in active.values():
            if perf:
                perf.ring.close()
