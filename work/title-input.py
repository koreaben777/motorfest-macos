"""타이틀 "START YOUR ENGINE"이 보이고 게스트 포커스가 게임일 때만 입력 1회를 보내고 전후 화면을 기록한다.
사용: python3 title-input.py TRIAL_DIR fifo-return|hold-return [유지ms 1-2000] [최대대기초 1-3600]
      python3 title-input.py --selftest   (임시 폴더에서만, 입력·VM 없이 검사)
TRIAL_DIR(공백 없는 경로): steamac-vm을 --control-fifo TRIAL_DIR/official.fifo로 띄우고 stderr를 TRIAL_DIR/vm.stderr로 받는 폴더.
  TRIAL_DIR/ocr(ocr.swift 빌드본: 이미지 경로 → "x y 텍스트" 줄)과 FX_APP 앱 사본(링크 불가)도 있어야 한다.
fifo-return: FIFO `key 36`(keyDown·keyUp을 한 호출에서 연달아 보냄).
hold-return: fx-sheet로 FX 창이 1개이고 시트가 없음을 확인하고 FIFO `activate`로 최전면에 올린 뒤 다시 확인하고,
  keyhold로 FX 프로세스에만 keyDown → 유지ms → keyUp을 보낸다. keyhold·fx-sheet는 같은 폴더의 .swift를
  swiftc -O로 빌드해 KEYHOLD·FXSHEET 환경변수로 지정한다(접근성·이벤트 게시 권한 필요).
환경변수: FX_APP(TRIAL_DIR 안 앱 사본 이름 하나, 기본 FX Motorfest 20.app), FX_EXE(단독 개발 실행 파일 절대 경로, 주면 FX_APP 대신 씀), TITLE_RE(검출 문구 정규식, 빈 문자열과 일치하면 거부), KEY(macOS 키코드, 기본 36), AFTER(입력 후 캡처 초 목록).
사람 조작 중에는 캡처도 입력도 하지 않는다. 유휴 대기도 최대대기초를 넘기면 끝낸다.
화면 확인은 입력이 아닌 dump이며 출력에는 프레임명만 남긴다. 검출에 쓰지 않은 캡처는 이번에 만든 4개 파일만 지운다.
"""
from pathlib import Path
import os, re, stat, subprocess, sys, time

USAGE = 'usage: title-input.py TRIAL_DIR fifo-return|hold-return [HOLD_MS 1-2000] [WAIT_S 1-3600] | --selftest'
SUFFIXES = ('', '-window', '-screen', '-overlay')
def app_name(raw):
    """FX_APP: TRIAL_DIR 바로 아래 .app 이름 하나. 빈 값·절대경로·구분자·상위 경로는 거부한다(링크는 fx_pid 전에 따로 검사)."""
    if not raw or '/' in raw or raw in ('.', '..') or raw.startswith('.') or not raw.endswith('.app'):
        raise SystemExit('FX_APP must be one .app name inside TRIAL_DIR')
    return raw

APP = app_name(os.environ.get('FX_APP', 'FX Motorfest 20.app'))
APP_EXE = APP + '/Contents/MacOS/steamac-vm'

def exe_path(raw):
    """FX_EXE(D16): FX_APP 대신 쓰는 단독 개발 실행 파일. 절대 경로·이름 steamac-vm·.app 밖·일반 파일만, 링크·상위 경로는 거부한다."""
    p = Path(raw)
    if not p.is_absolute() or p.name != 'steamac-vm' or '.app/' in raw or '..' in p.parts or p.is_symlink() or not p.is_file():
        raise SystemExit('FX_EXE must be an absolute bare steamac-vm (not a link, not inside an .app)')
    return raw

FX_EXE = exe_path(os.environ['FX_EXE']) if os.environ.get('FX_EXE') else None

def parse_args(argv):
    """잘못된 인수는 SystemExit(2). selftest는 정확히 --selftest 하나일 때만."""
    if argv == ['--selftest']: return None
    if not 2 <= len(argv) <= 4 or argv[1] not in ('fifo-return', 'hold-return'): raise SystemExit(USAGE)
    try:
        hold = int(argv[2]) if len(argv) > 2 else 500
        wait = int(argv[3]) if len(argv) > 3 else 900
    except ValueError: raise SystemExit(USAGE)
    if not (1 <= hold <= 2000 and 1 <= wait <= 3600): raise SystemExit(USAGE)
    return Path(argv[0]), argv[1], hold, wait

def title_regex(raw):
    """빈 값·잘못된 정규식·빈 문자열과 일치하는 정규식(모든 화면과 일치)은 거부한다."""
    try: rx = re.compile(raw, re.I)
    except re.error: raise SystemExit('TITLE_RE is not a valid regex')
    if not raw or rx.search(''): raise SystemExit('TITLE_RE must not match an empty screen')
    return rx

def check_fifo(path):
    """심볼릭 링크를 따라가지 않고 실제 FIFO일 때만 통과. 일반 파일에 O_NONBLOCK으로 쓰면 그대로 덧붙기 때문이다."""
    try: st = os.lstat(path)
    except FileNotFoundError: raise SystemExit('control FIFO missing')
    if not stat.S_ISFIFO(st.st_mode): raise SystemExit('control FIFO is not a FIFO (or is a link)')

def parse_sheet(stdout, rc):
    """fx-sheet 결과가 창 정확히 1개·시트 0개일 때만 통과. 조회 실패·창 여러 개는 입력 금지."""
    m = re.match(r'windows (\d+), sheets (\d+)', stdout)
    if rc or not m or int(m[1]) != 1 or int(m[2]) != 0:
        raise SystemExit('FX window/sheet check failed: rc %d, %s' % (rc, m[0] if m else 'no window/sheet count'))

def wait_idle(idle, deadline, clock=time.monotonic, sleep=time.sleep):
    """사람 조작이 끝날 때까지 캡처 없이 기다린다. 기한을 넘기면 끝낸다."""
    while not idle():
        if clock() > deadline: raise SystemExit('host input continued until the deadline')
        sleep(1)

def dump_dir(trial):
    """FX DebugControl은 `dump PATH`를 공백에서 자른다. 절대 경로로 정규화하고 공백 문자가 있으면 거부한다."""
    d = Path(os.path.realpath(trial))
    if re.search(r'\s', str(d)): raise SystemExit('TRIAL_DIR path must not contain whitespace (FX dump splits on spaces)')
    return d

def discard(trial, out):
    """이 실행이 방금 만든 캡처(덤프 1회당 PNG 4장, 약 6MB)만 정확한 이름으로 지운다."""
    if not out: return
    stem = out.splitlines()[0][:-4]
    if not re.fullmatch(r'frame-\d{19}', stem): raise SystemExit('refusing to delete ' + stem)
    for suf in SUFFIXES: (trial / (stem + suf + '.png')).unlink(missing_ok=True)

def selftest():
    import tempfile
    trial = Path(tempfile.mkdtemp(prefix='title-input-selftest.'))   # 실제 폴더에는 쓰지 않는다
    def refused(f, *a):
        try: f(*a)
        except SystemExit: return True
        return False
    try:
        assert parse_args(['--selftest']) is None
        for bad in ([], ['d'], ['d', 'selftest'], ['d', 'hold-return', '0'], ['d', 'hold-return', '2001'],
                    ['d', 'fifo-return', '500', '0'], ['d', 'fifo-return', 'x'], ['d', 'hold-return', '500', '9', 'x'],
                    ['--selftest', 'd']):
            assert refused(parse_args, bad), bad
        assert parse_args(['d', 'hold-return', '20', '60'])[1:] == ('hold-return', 20, 60)
        assert app_name('FX-1111.app') == 'FX-1111.app'
        for bad in ('', '/x.app', 'a/b.app', '../x.app', '..', '.x.app', 'x'): assert refused(app_name, bad), bad
        bare = trial / 'steamac-vm'; bare.write_bytes(b''); assert exe_path(str(bare)) == str(bare)
        (trial / 'x.app').mkdir(); (trial / 'x.app' / 'steamac-vm').write_bytes(b'')
        blink = trial / 'blink'; blink.mkdir(); (blink / 'steamac-vm').symlink_to(bare)
        for bad in ('steamac-vm', str(trial / 'other'), str(trial / 'x.app' / 'steamac-vm'), str(blink / 'steamac-vm'), str(trial / 'missing' / 'steamac-vm')):
            assert refused(exe_path, bad), bad
        for f in ((trial / 'x.app' / 'steamac-vm'), (blink / 'steamac-vm'), bare): f.unlink()
        (trial / 'x.app').rmdir(); blink.rmdir()
        spaced = trial / 'a b'; spaced.mkdir()
        assert refused(dump_dir, spaced) and dump_dir(trial).is_absolute(); spaced.rmdir()
        rx = title_regex(r'start\s*your\s*engine')
        assert rx.search('frame-1.png\n0.50 0.80 START YOUR ENGINE') and not rx.search('frame-1.png\n0.50 0.45 An error has occurred.')
        for bad in ('', '(', r'^(?!.*title)', '.*', 'x?'): assert refused(title_regex, bad), bad
        fifo, plain, link = trial / 'official.fifo', trial / 'plain', trial / 'link'
        assert refused(check_fifo, fifo)                       # 없음
        plain.write_bytes(b''); assert refused(check_fifo, plain)   # 일반 파일
        os.mkfifo(fifo); check_fifo(fifo)                      # 실제 FIFO
        link.symlink_to(fifo); assert refused(check_fifo, link)     # FIFO를 가리키는 링크
        parse_sheet('windows 1, sheets 0\n', 0)
        for out, rc in (('windows 1, sheets 0\n', 1), ('windows 2, sheets 0\n', 0), ('windows 0, sheets 0\n', 0),
                        ('windows 1, sheets 1\nsheet: driver-restart\n', 0), ('', 1)):
            assert refused(parse_sheet, out, rc), (out, rc)
        t = [0.0]
        assert refused(wait_idle, lambda: False, 2.0, lambda: t[0], lambda s: t.__setitem__(0, t[0] + s))
        assert t[0] == 3.0                                     # 기한을 넘긴 직후에 끝남
        wait_idle(lambda: True, 0.0, lambda: 99.0)             # 유휴면 즉시 통과
        stem = 'frame-1797158337913586000'
        keep = trial / 'frame-1797158337913586001.png'; keep.write_bytes(b'x')
        for suf in SUFFIXES: (trial / (stem + suf + '.png')).write_bytes(b'x')
        discard(trial, stem + '.png\nOCR')
        assert sorted(f.name for f in trial.iterdir()) == sorted([keep.name, 'official.fifo', 'plain', 'link'])
        assert refused(discard, trial, '../x.png\n') and refused(discard, trial, 'frame-1*.png\n')
    finally:
        for f in trial.iterdir(): f.unlink()
        trial.rmdir()
    print('selftest: PASS')

def now(): return time.strftime('%H:%M:%S') + ('%.3f' % (time.time() % 1))[1:]

def main(trial, mode, hold, wait):
    deadline = time.monotonic() + wait
    trial = dump_dir(trial)
    rx = title_regex(os.environ.get('TITLE_RE', r'start\s*your\s*engine'))
    key = os.environ.get('KEY', '36')
    if not key.isdecimal(): raise SystemExit('KEY must be a macOS key code')
    after = [int(x) for x in os.environ.get('AFTER', '1,3,6,10,15,20,25,30,40,50,60').split(',') if x]   # AFTER= 이면 입력 후 캡처 없음
    keyhold = Path(os.environ.get('KEYHOLD', Path(__file__).with_name('keyhold')))
    fxsheet = Path(os.environ.get('FXSHEET', Path(__file__).with_name('fx-sheet')))
    fifo, ocr, log = trial / 'official.fifo', trial / 'ocr', trial / 'vm.stderr'
    check_fifo(fifo)
    if not (ocr.is_file() and os.access(ocr, os.X_OK) and log.is_file()): raise SystemExit('ocr or vm.stderr missing')
    if mode == 'hold-return' and not (os.access(keyhold, os.X_OK) and os.access(fxsheet, os.X_OK)):
        raise SystemExit('keyhold or fx-sheet not built')

    def fifo_write(line):
        check_fifo(fifo)
        fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        with os.fdopen(fd, 'w') as o: o.write(line + '\n')
    def strict_idle():
        s = subprocess.check_output(['/usr/sbin/ioreg', '-c', 'IOHIDSystem', '-r', '-d', '1', '-l'], text=True)
        t = re.search(r'"HIDIdleTime" = (\d+)', s)
        return bool(t) and int(t[1]) >= 15_000_000_000
    def human_idle():
        # 합성 유지 입력 뒤에는 HIDIdleTime이 0이 되므로, 입력 후 캡처는 키보드·마우스 유형별 유휴로 판단한다.
        if not os.access(keyhold, os.X_OK): return strict_idle()
        r = subprocess.run([str(keyhold), '--idle'], capture_output=True, text=True)
        return r.returncode == 0 and float(r.stdout.split()[0]) >= 15
    def capture():
        path = trial / ('frame-%d.png' % time.time_ns())
        fifo_write('dump %s' % path)
        win = path.with_name(path.stem + '-window.png')
        for _ in range(40):
            if win.exists() and win.stat().st_size: break
            time.sleep(.15)
        time.sleep(.2)
        if not win.is_file(): raise SystemExit('frame not ready')
        r = subprocess.run([str(ocr), str(win)], capture_output=True, text=True, timeout=15)
        if r.returncode: raise SystemExit('OCR failed on ' + win.name)
        return path.name + '\n' + r.stdout
    def focus():
        f = re.findall(r'input: guest focus (\S+)', log.read_text(errors='replace'))
        return f[-1] if f else 'none'
    def fx_pid():
        # 감독 steamac-vm과 창을 가진 자식 steamac-vm이 함께 뜬다. 이 사본 앱의 자식만, 유일할 때만 고른다.
        if FX_EXE: exe = FX_EXE
        else:
            if (trial / APP).is_symlink() or not (trial / APP).is_dir(): raise SystemExit('FX_APP is a link or missing')
            exe = str(trial.resolve() / APP_EXE)
        raw = subprocess.check_output(['/bin/ps', '-axo', 'pid=,ppid=,comm='], text=True)
        procs = [l.split(None, 2) for l in raw.splitlines()]
        vm = {p for p, _, c in procs if c.endswith('/steamac-vm')}
        a = [p for p, pp, c in procs if c == exe and pp in vm]
        if len(a) != 1 or len(vm) != 2: raise SystemExit('Unexpected FX process state')
        return a[0], exe
    def no_sheet(pid, exe):
        sh = subprocess.run([str(fxsheet), pid, exe], capture_output=True, text=True)
        parse_sheet(sh.stdout, sh.returncode)
    def send():
        """전송 직전 유휴가 깨져 있으면 보내지 않는다(False → 재검출)."""
        if not strict_idle(): return False
        if mode == 'fifo-return':
            fifo_write('key 36')
            print(now(), 'SENT fifo key 36 (keyDown+keyUp in one call)', flush=True)
            return True
        pid, exe = fx_pid()
        # 게임 덤프에 보이지 않는 호스트 시트(드라이버 재시작 제안 등)가 있으면 Return이 그쪽 기본 버튼으로 간다.
        no_sheet(pid, exe)
        fifo_write('activate')
        time.sleep(.4)
        no_sheet(pid, exe)
        if not strict_idle(): return False
        p = subprocess.run([str(keyhold), pid, exe, key, str(hold)], capture_output=True, text=True)
        print(now(), 'HOLD key', key, hold, 'ms rc', p.returncode, p.stdout.strip().replace('\n', ' / '), p.stderr.strip(), flush=True)
        if p.returncode == 1 and 'Host input active' in p.stderr: return False
        if p.returncode: raise SystemExit('hold failed')
        return True

    while True:
        if time.monotonic() > deadline: raise SystemExit('title not seen in time')
        if not strict_idle():
            print(now(), 'paused: host input', flush=True)   # 사람 조작 중에는 캡처하지 않는다
            wait_idle(strict_idle, deadline)
            continue
        out = capture()
        f = focus()
        if not rx.search(out) or f != 'game(2698940)':
            print(now(), out.splitlines()[0], 'title' if rx.search(out) else '-', f, flush=True)
            discard(trial, out); time.sleep(1); continue
        # 유휴를 다시 확인한 직후의 새 캡처에서 문구를 다시 확인한 뒤에만 보낸다.
        discard(trial, out)
        if not strict_idle(): continue
        out = capture()
        if not rx.search(out) or focus() != 'game(2698940)': discard(trial, out); continue
        print(now(), 'BEFORE', out.splitlines()[0], 'title', flush=True)
        discard(trial, out)   # 원시 캡처를 남기지 않는다
        if send(): break
        print(now(), 'canceled: host input', flush=True)

    t0 = time.monotonic()
    for at in after:
        time.sleep(max(0, at - (time.monotonic() - t0)))
        if not human_idle():
            print(now(), 'AFTER+%ds skipped: host input' % at, flush=True); continue
        out = capture()
        print(now(), 'AFTER+%ds' % at, focus(), out.splitlines()[0], 'title' if rx.search(out) else '-', flush=True)
        discard(trial, out)

if __name__ == '__main__':
    args = parse_args(sys.argv[1:])
    selftest() if args is None else main(*args)
