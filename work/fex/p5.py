"""P5 시험 폴더의 Metal 시각을 읽어 지정한 호스트 시각 구간을 집계한다."""
import argparse
import math
from pathlib import Path


def coverage(spans, left, right):
    """겹친 구간을 합쳐서 한 번만 센다. 완료 콜백 순서는 보장되지 않는다."""
    total, prev = 0, left
    for a, b in sorted(spans):
        if a >= right:
            break
        total += max(0, min(b, right) - max(a, prev))
        prev = max(prev, b)
    return total


def collect(lines, left, right):
    if right <= left:
        raise ValueError('empty window')
    stages = {k: [] for k in ('dispatch', 'encode', 'pre_gpu', 'gpu')}
    missing = 0
    for line in lines:
        _, sep, payload = line.partition(b'perf: p5-ns ')
        if not sep or not line.endswith(b'\n'):
            continue
        created, entered, start, finish, submit, begin, end = map(int, payload.split())
        # 중간 Metal 커밋은 created가 0이다. 마지막 커밋에서만 CPU 구간을 센다.
        if created and created <= right and finish > left:
            if not 0 < created <= entered <= start <= finish <= submit:
                raise ValueError('invalid CPU timing')
            stages['dispatch'].append((created, entered))
            stages['encode'].append((start, finish))
        if not 0 < submit <= begin <= end:
            missing += int(left < submit <= right)
        elif submit <= right and end > left:
            stages['pre_gpu'].append((submit, begin))
            stages['gpu'].append((begin, end))
    return stages, missing


def summary(stages, left, right):
    for key, spans in stages.items():
        values = sorted((b - a) / 1e6 for a, b in spans if left < b <= right)
        n = len(values)
        fraction = coverage(spans, left, right) / (right - left)
        yield key, n, fraction, [values[math.ceil(p * n) - 1] for p in (.5, .95, 1)] if n else []


def uncovered_wait(stages, left, right):
    """Duration with pending work but no observed GPU execution. Other clients are invisible."""
    gpu = stages['gpu']
    return coverage(gpu + stages['pre_gpu'], left, right) - coverage(gpu, left, right)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('start', type=float, help='Unix epoch seconds')
    p.add_argument('duration', type=float, help='seconds')
    args = p.parse_args()
    epoch, ca, uptime = map(float, (args.directory / 'p5-clock').read_text().split())
    if abs(ca - uptime) > .01:
        p.error('clock mismatch')
    left = round((args.start - epoch + ca) * 1e9)
    right = left + round(args.duration * 1e9)
    with (args.directory / 'vm.stderr').open('rb') as f:
        stages, missing = collect(f, left, right)
    if not stages['gpu']:
        p.error('no completed Metal samples')
    print(f'unavailable_gpu={missing}  stage count coverage p50_ms p95_ms max_ms')
    for key, n, frac, pct in summary(stages, left, right):
        print(key, n, f'{frac:.2%}', *(f'{v:.4f}' for v in pct))
    print(f'wait_without_observed_gpu={uncovered_wait(stages, left, right)/(right-left):.2%}')
