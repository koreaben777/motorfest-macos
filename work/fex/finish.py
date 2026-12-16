"""게임이 끝나면 모터페스트 전용 Connect에 정상 종료를 요청한다."""
import os
from pathlib import Path
import subprocess
import sys
import time


class ExitWatch:
    def __init__(self, log):
        self.log = log
        info = log.stat()
        self.inode, self.pos = info.st_ino, info.st_size
        self.seen = self.ended = self.blocked = False
        self.since = self.saved = None

    def ready(self, now, game, connect, saved):
        with self.log.open('rb') as stream:
            info = os.fstat(stream.fileno())
            if info.st_ino != self.inode or info.st_size < self.pos:
                self.blocked = True
            stream.seek(self.pos)
            for line in stream:
                if not line.endswith(b'\n'):
                    break
                self.pos += len(line)
                if b'PlayGame.cpp' in line and b'Game process ended' in line and self.seen:
                    self.ended = True
                if any(word in line.lower() for word in (b'sync', b'upload', b'cloudsave', b'conflict')):
                    self.blocked = True
        self.seen |= game
        if not self.ended or game or not connect or self.blocked:
            self.since = None
            return False
        if self.since is None or saved != self.saved:
            self.since, self.saved = now, saved
        # shortcut: 쓰기 정지는 서버 확인이 아니다. 완료 이벤트가 제공되면 그 신호를 사용한다.
        return now - self.since >= 60


def processes():
    game, launchers = False, []
    for path in Path('/proc').glob('[0-9]*/comm'):
        try:
            name = path.read_bytes().strip().lower()
            game |= name.startswith(b'thecrewmotorf')
            if name == b'upc.exe':
                start = (path.parent / 'stat').read_bytes().rsplit(b') ', 1)[1].split()[19]
                launchers.append((path.parent.name, start))
        except FileNotFoundError:
            pass
    return game, launchers[0] if len(launchers) == 1 else None


def end_session(tool, *args):
    return subprocess.run([tool, 'runinprefix', r'Z:\home\steamos\mf32\close-connect.exe', *args],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def save_state(cache):
    # 메인 메뉴에서 바로 종료하면 디렉터리만 남는다.
    return cache.stat().st_mtime_ns, sorted(p.stat().st_mtime_ns for p in cache.rglob('*'))


def finish_connect(tool, identity, watch, cache):
    start = time.monotonic()
    code = end_session(tool)
    # 8은 모든 창이 동의하고 정리 통지에 응답한 뒤 30초간 살아 있는 경우에만 반환된다.
    if code == 8 and time.monotonic() - start >= 30 and identity and processes() == (False, identity):
        if watch.ready(time.monotonic(), False, True, save_state(cache)):
            return end_session(tool, '--finish')
    return code


def monitor(child, tool, drive, watch):
    cache = drive / 'users/steamuser/Documents/TheCrewMotorfest/ProfileCache'
    last = None
    with Path(__file__).with_name('finish.log').open('a') as output:
        while child.poll() is None:
            game, connect = processes()
            saved = save_state(cache) if not game and connect and cache.is_dir() else None
            ready = watch.ready(time.monotonic(), game, connect, saved)
            state = (game, bool(connect), watch.seen, watch.ended, watch.blocked, bool(saved))
            if state != last:
                print(int(time.time()), *map(int, state), file=output, flush=True)
                last = state
            if ready and saved and child.poll() is None and processes() == (False, connect):
                print(int(time.time()), 'request', file=output, flush=True)
                code = finish_connect(tool, connect, watch, cache)
                print(int(time.time()), 'connect', code, *map(int, map(bool, processes())), file=output, flush=True)
                return
            time.sleep(4)


if __name__ == '__main__':
    tool = sys.argv[1]
    base = Path(os.environ['STEAM_COMPAT_DATA_PATH'])
    drive = base.with_name('2698940-fx-x64') / 'pfx/drive_c'
    log = drive / 'Program Files (x86)/Ubisoft/Ubisoft Game Launcher/logs/launcher_log.txt'
    try:
        watch = ExitWatch(log) if base.parts[-2:] == ('compatdata', '2698940') else None
    except OSError:
        watch = None
    child = subprocess.Popen(sys.argv[1:], close_fds=False)
    try:
        if watch:
            monitor(child, tool, drive, watch)
    except OSError as error:
        print('Motorfest monitor errno', error.errno, file=sys.stderr)
    sys.exit(child.wait())
