"""FX 1.11.1용 읽기 전용 사본에 Steam UI 설정과 선택적 게임 실행 인수를 넣는다."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile


def steam_layer(source, directory, quick=False):
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != '19077cde7318b6757a8939c01721a004b83b763554d80cb38a159a3ff5a69800':
        print('확인되지 않은 FX 레이어입니다. Steam 화면 수정 없이 실행합니다.', file=sys.stderr)
        return source

    # EROFS의 steam.service.d/50-steamac.conf에서 주석 한 줄의 길이와 파일 배치를 유지한다.
    old = b'# These run after the stock ExecStartPre commands (including its cp -u).'
    new = b'Environment=STEAM_EXTRA_ARGS=-cef-disable-gpu'
    if quick:
        new = b'Environment="STEAM_EXTRA_ARGS=-cef-disable-gpu -applaunch 2698940"'
    if data.count(old) != 1 or len(new) > len(old):
        raise SystemExit('Steam 실행 설정 위치를 확인할 수 없습니다.')
    patched = data.replace(old, new.ljust(len(old)))
    target = directory / ('steam-tcm-1.11.1.img' if quick else 'steam-ui-1.11.1.img')
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=directory) as tmp:
            tmp.write(patched)
            tmp.flush()
            os.link(tmp.name, target)
    if target.is_symlink() or not target.is_file() or target.read_bytes() != patched:
        raise SystemExit(f'Steam 화면용 레이어 사본이 예상과 다릅니다. {target}')
    return target


if __name__ == '__main__':
    print(steam_layer(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:] == ['--quick']))
