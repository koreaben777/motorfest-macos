"""FX 제어 FIFO로 게스트에 입력하고 화면을 확인한다. 사람이 조작 중이면(HIDIdleTime 15초 미만) 입력과 캡처를 미룬다.
사용: python3 fxctl.py TRIAL_DIR CMD [ARGS]
  type TEXT          US 배열 키코드로 입력한다(대문자·기호는 chord shift). '\n'은 Return이다.
  key CODE [MODS] | chord CODE MODS | click UX UY | move UX UY   FX DebugControl 명령을 그대로 보낸다.
  look [REGEX [X0 Y0 X1 Y1]]  dump → OCR. REGEX에 일치한 부분과 좌표만 출력한다(없으면 줄 수만). 영역을 주면 그 안(0..1 좌표)의 줄만 본다.
                     캡처 4장은 곧바로 지운다.
  --selftest         키 변환과 정리 규칙을 검사한다(FIFO·VM 없이).
TRIAL_DIR: --control-fifo TRIAL_DIR/official.fifo로 띄운 폴더. ocr 빌드본(work/ocr.swift)이 있어야 하고, 캡처는 TRIAL_DIR/cap/(700)에만 받는다.
화면에는 계정 표시가 있을 수 있으므로 REGEX는 좁게 쓰고, 넓은 패턴으로 전체를 출력하지 않는다.
"""
import os, re, stat, subprocess, sys, time
from pathlib import Path

LOWER = dict(zip('asdfhgzxcvbqweryt123465=97-80]ou[ip', [0,1,2,3,4,5,6,7,8,9,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35]))
LOWER.update({'l': 37, 'j': 38, "'": 39, 'k': 40, ';': 41, '\\': 42, ',': 43, '/': 44, 'n': 45, 'm': 46, '.': 47, ' ': 49, '`': 50, '\t': 48, '\n': 36})
SHIFT = dict(zip('!@#$%^&*()_+{}|:"<>?~', '1234567890-=[]\\;\',./`'))
SUFFIXES = ('', '-window', '-screen', '-overlay')

def keys(text):
    """문자 → FIFO 명령 목록. 지원하지 않는 문자는 아무것도 보내기 전에 거부한다."""
    out = []
    for ch in text:
        if ch in LOWER: out.append('key %d' % LOWER[ch])
        elif ch.isascii() and ch.isupper(): out.append('chord %d shift' % LOWER[ch.lower()])
        elif ch in SHIFT: out.append('chord %d shift' % LOWER[SHIFT[ch]])
        else: raise SystemExit('unsupported character %r' % ch)
    return out

def idle_ns():
    r = subprocess.run(['/usr/sbin/ioreg', '-c', 'IOHIDSystem', '-r', '-d', '1', '-l'], capture_output=True, text=True)
    m = re.search(r'"HIDIdleTime" = (\d+)', r.stdout)
    if not m: raise SystemExit('HIDIdleTime unavailable')
    return int(m[1])

def wait_idle(limit=1800):
    t0 = time.monotonic()
    while idle_ns() < 15_000_000_000:
        if time.monotonic() - t0 > limit: raise SystemExit('host input continued for %ds' % limit)
        time.sleep(1)

def fifo_write(trial, lines):
    fifo = trial / 'official.fifo'
    st = os.lstat(fifo)
    if not stat.S_ISFIFO(st.st_mode): raise SystemExit('official.fifo is not a FIFO')
    fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
    with os.fdopen(fd, 'w') as o:
        for l in lines: o.write(l + '\n'); o.flush(); time.sleep(0.03)

def private_cap(trial):
    """사설 캡처 폴더: 링크가 아닌 디렉터리, 내 소유, 권한 정확히 700일 때만 쓴다."""
    cap = trial / 'cap'
    if not cap.exists() and not cap.is_symlink(): cap.mkdir(mode=0o700)
    st = os.lstat(cap)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
        raise SystemExit('cap/ must be a real 700 directory owned by me')
    if re.search(r'\s', str(cap)): raise SystemExit('path has whitespace (FX dump splits on spaces)')
    return cap

def fresh(cap, stem):
    """dump 전에 같은 이름(링크·비일반 파일 포함)이 하나라도 있으면 쓰지 않는다."""
    if not re.fullmatch(r'frame-\d{19}', stem): raise SystemExit('bad stem ' + stem)
    for suf in SUFFIXES:
        if os.path.lexists(cap / (stem + suf + '.png')): raise SystemExit('refusing: %s%s.png already exists' % (stem, suf))

def discard(cap, stem):
    """이번 dump가 만든 정확한 이름 중 내 소유 일반 파일만 지운다. 형식이 다르거나 링크·비일반 파일이면 아무것도 지우지 않는다."""
    if not re.fullmatch(r'frame-\d{19}', stem) or cap.name != 'cap': raise SystemExit('refusing to delete ' + stem)
    paths = [cap / (stem + suf + '.png') for suf in SUFFIXES]
    for f in paths:
        if os.path.lexists(f):
            st = os.lstat(f)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid(): raise SystemExit('refusing to delete non-regular ' + f.name)
    for f in paths: f.unlink(missing_ok=True)

def allow_regex(raw):
    """허용 문구 정규식. 빈 문자열과 일치하면(모든 화면과 일치) 거부한다."""
    try: rx = re.compile(raw)
    except re.error: raise SystemExit('bad regex')
    if rx.search(''): raise SystemExit('regex must not match an empty string')
    return rx

def wait_for_window(cap, stem):
    # FX는 기본 프레임 뒤에 창 이미지를 비동기로 쓴다. 화면이 없으면 창 완료 로그도 없다.
    log = cap.parent / 'vm.stderr'
    marker = os.fsencode('window dumped to %s-window.png,' % (cap / stem))
    if not log.is_file() or log.is_symlink(): return
    with log.open('rb') as f:
        f.seek(max(0, os.fstat(f.fileno()).st_size - 65536))
        tail = b''
        for _ in range(50):
            tail += f.read()
            if marker in tail: return
            tail = tail[-len(marker):]
            time.sleep(0.1)

def look(trial, raw, box=None):
    rx = allow_regex(raw) if raw is not None else None
    cap = private_cap(trial)
    stem = 'frame-%019d' % time.time_ns()
    png = cap / (stem + '.png')
    wait_idle()
    fresh(cap, stem)
    fifo_write(trial, ['dump %s' % png])
    try:
        for _ in range(100):
            if png.exists() and png.stat().st_size > 0: break
            time.sleep(0.1)
        else: raise SystemExit('dump failed')
        time.sleep(0.5)
        # 기본은 Metal drawable(-window). FXCTL_IMG=overlay|screen|frame으로 다른 덤프를 읽는다(screen은 FX 창의 화면 합성본)
        win = cap / (stem + {'overlay': '-overlay', 'screen': '-screen', 'frame': ''}.get(os.environ.get('FXCTL_IMG', ''), '-window') + '.png')
        for _ in range(30):
            if win.exists(): break
            time.sleep(0.1)
        r = subprocess.run([str(trial / 'ocr'), str(win if win.exists() else png)], capture_output=True, text=True, timeout=30)
        if r.returncode: raise SystemExit('OCR failed')
        lines = r.stdout.splitlines()
        if (trial / 'lum').exists():   # work/lum.swift 빌드본이 있으면 밝기 수치만 출력(검은 화면 판정)
            lr = subprocess.run([str(trial / 'lum'), str(win if win.exists() else png)], capture_output=True, text=True, timeout=30)
            print(lr.stdout.strip() if lr.returncode == 0 and lr.stdout.startswith('lum ') else 'lum FAILED (rc %d): no brightness verdict' % lr.returncode)
    finally:
        try: wait_for_window(cap, stem)
        finally: discard(cap, stem)
    n = 0
    for l in lines:
        x, y, text = (l.split(' ', 2) + ['', ''])[:3]
        if box and not (box[0] <= float(x) <= box[2] and box[1] <= float(y) <= box[3]): continue
        for m in (rx.finditer(text) if rx else ()):
            print(x, y, m.group(0)); n += 1     # 일치한 허용 문구만, 행의 나머지는 출력하지 않는다
    print('# %d lines, %d matches' % (len(lines), n))

def selftest():
    import tempfile
    assert keys('a') == ['key 0'] and keys('A') == ['chord 0 shift'] and keys('|') == ['chord 42 shift']
    assert keys('\n') == ['key 36'] and keys('_') == ['chord 27 shift'] and keys('"') == ['chord 39 shift']
    assert len(set(LOWER.values())) == len(LOWER)
    try: keys('가'); raise AssertionError
    except SystemExit: pass
    t = Path(tempfile.mkdtemp())
    d = private_cap(t); assert stat.S_IMODE(os.lstat(d).st_mode) == 0o700
    os.chmod(d, 0o755)
    try: private_cap(t); raise AssertionError('755 accepted')
    except SystemExit: pass
    os.chmod(d, 0o700)
    t2 = Path(tempfile.mkdtemp()); (t2 / 'cap').symlink_to(d)
    try: private_cap(t2); raise AssertionError('link accepted')
    except SystemExit: pass
    keep = d / 'frame-0000000000000000001.png'; keep.write_bytes(b'x')
    for s in SUFFIXES: (d / ('frame-0000000000000000002%s.png' % s)).write_bytes(b'x')
    try: fresh(d, 'frame-0000000000000000002'); raise AssertionError('existing name accepted')
    except SystemExit: pass
    fresh(d, 'frame-0000000000000000003')
    discard(d, 'frame-0000000000000000002')
    assert [p.name for p in d.iterdir()] == [keep.name]
    for bad in ('', '*', 'frame-1', '../frame-0000000000000000001'):
        try: discard(d, bad); raise AssertionError(bad)
        except SystemExit: pass
    (d / 'frame-0000000000000000004-window.png').symlink_to(keep)
    (d / 'frame-0000000000000000004.png').write_bytes(b'x')
    try: discard(d, 'frame-0000000000000000004'); raise AssertionError('link deleted')
    except SystemExit: pass
    assert keep.exists() and (d / 'frame-0000000000000000004.png').exists()
    os.mkfifo(d / 'frame-0000000000000000005.png')
    try: discard(d, 'frame-0000000000000000005'); raise AssertionError('fifo deleted')
    except SystemExit: pass
    for bad in ('', 'a*', '.*', '(x)?', 'x|'):
        try: allow_regex(bad); raise AssertionError(bad)
        except SystemExit: pass
    assert allow_regex('NT [A-Za-z0-9 ]+')
    # 기본 프레임 OCR이 끝난 뒤에 도착하는 창 이미지도 같은 요청에서 정리한다.
    import threading
    stem = 'frame-0000000000000000006'
    log = t / 'vm.stderr'
    log.write_text('window dumped to %s-window.png,\n' % (d / 'frame-0000000000000000002'))
    def late_window():
        (d / (stem + '-window.png')).write_bytes(b'x')
        with log.open('a') as f: f.write('window dumped to %s-window.png,\n' % (d / stem))
    writer = threading.Timer(0.15, late_window)
    writer.start()
    wait_for_window(d, stem)
    discard(d, stem)
    writer.join()
    assert keep.exists() and not (d / (stem + '-window.png')).exists()
    print('PASS')

def main(a):
    if a == ['--selftest']: return selftest()
    if len(a) < 2: raise SystemExit(__doc__)
    trial, cmd, rest = Path(os.path.realpath(a[0])), a[1], a[2:]
    if cmd == 'look':
        box = [float(v) for v in rest[1:5]] if len(rest) == 5 else None
        if len(rest) not in (0, 1, 5): raise SystemExit(__doc__)
        return look(trial, rest[0] if rest else None, box)
    if cmd == 'type':
        ks = keys(' '.join(rest).replace('\\n', '\n'))
        for i in range(0, len(ks), 24):
            wait_idle(); fifo_write(trial, ks[i:i + 24])
        return
    if cmd == 'click' and len(rest) == 2:   # DebugControl의 click은 마지막 move 위치를 누르므로 move를 먼저 보낸다
        wait_idle(); return fifo_write(trial, ['move %s %s' % tuple(rest), 'click left'])
    if cmd in ('key', 'chord', 'move', 'button', 'raw'):
        wait_idle(); return fifo_write(trial, [' '.join(rest) if cmd == 'raw' else ' '.join([cmd] + rest)])
    raise SystemExit(__doc__)

if __name__ == '__main__':
    main(sys.argv[1:])
