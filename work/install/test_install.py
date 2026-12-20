"""macOS에서 앱 서명, 설치 ISO, 복제와 재실행을 검사한다. VM과 빌드는 대역을 쓴다."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    env = dict(os.environ, HOME=tmp, PATH=tmp + ':' + os.environ['PATH'])
    shutil.copytree(repo / 'LICENSES', home / 'LICENSES')
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'work/install/FEX-LICENSE', 'install.command', 'work/install/profile', 'work/install/setup.sh',
                 'work/fex/play.sh', 'work/wine/proton/x64-fex.sh'):
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(repo / name, home / name)
    (home / 'pgrep').write_text('#!/bin/bash\nexit 1\n')
    (home / 'pgrep').chmod(0o700)
    (home / 'work/install/build.sh').write_text('mkdir -p fx/work/out\n')
    (home / 'work/wine/proton/fx-dev-run.sh').write_text(
        '[[ $FX_MOTORFEST_TRIAL == setup && $4 == mf32.img && -s "$1/$4" ]]\n')
    src = home / 'Library/Application Support/es.fxgam.steamac/steamos.img'
    src.parent.mkdir(parents=True)
    src.write_bytes(b'original')
    disk = home / '.local/share/fx-u1111/t32'
    cmd = ['bash', home / 'install.command']
    subprocess.run(cmd, env=env, check=True)
    dest = disk / 'official-trial.img'
    assert dest.read_bytes() == b'original' and not dest.samefile(src)
    dest.write_bytes(b'changed')
    subprocess.run(cmd, env=env, check=True)
    assert dest.read_bytes() == b'changed' and src.read_bytes() == b'original'
    subprocess.run(['bsdtar', '-xf', disk / 'mf32.img'], cwd=home, check=True)
    subprocess.run(['shasum', '-a', '256', '-c', 'hashes'], cwd=home, check=True)
    notices = (home / 'notices.txt').read_bytes()
    for source in [repo / 'LICENSE', repo / 'THIRD_PARTY_NOTICES.md', repo / 'work/install/FEX-LICENSE', *repo.glob('LICENSES/*.txt')]:
        assert source.read_bytes() in notices, source
    assert not (home / 'close-connect.exe').exists()
    assert not (home / 'finish.py').exists()
    assert (home / 'play.sh').read_bytes() == (repo / 'work/fex/play.sh').read_bytes()
    (disk / 'mf32.img').unlink()
    assert subprocess.run(cmd, env=env).returncode != 0
    assert dest.read_bytes() == b'changed'

    launch = home / '모터페스트.command'
    shutil.copy(repo / launch.name, launch)
    (home / 'work/wine/proton/fx-dev-run.sh').write_text(
        'echo "$FX_MOTORFEST_TRIAL $1 $2 $3 $#"\n')
    for build in ('dev/fx', 'tcm-display'):
        binary = disk.parent / build / 'work/out/steamac-vm'
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.touch(mode=0o700)
        args = subprocess.check_output(['bash', launch], env=env, text=True)
        assert args.strip() == f'play {disk} {binary} moltenvk 3'
    trial = home.resolve() / '.superpowers/p01'
    args = subprocess.check_output(['bash', launch, '--p01'], env=env, text=True)
    assert args.strip() == f'p01 {trial}/trial {trial}/fx/work/out/steamac-vm moltenvk 3'

    private = trial.parent / 'tcm-play'
    private.mkdir(parents=True)
    assert subprocess.run(['bash', launch], env=env, stderr=subprocess.PIPE).returncode != 0
    (private / 'trial').mkdir()
    local = private / 'trial/official-trial.img'
    local.touch()
    args = subprocess.check_output(['bash', launch], env=env, text=True)
    assert args.strip() == f'play {local.parent} {private}/work/out/steamac-vm moltenvk 3'
    quick = home / 'TCM.command'
    shutil.copy(repo / quick.name, quick)
    with (home / 'work/wine/proton/fx-dev-run.sh').open('a') as script:
        script.write('[[ $FX_MOTORFEST_QUICK == 1 ]]\n')
    assert subprocess.check_output([quick], env=env, text=True) == args
    os.utime(local, (1, 1))
    assert subprocess.run([quick], env=env, stderr=subprocess.PIPE).returncode != 0
    assert subprocess.run(['bash', launch], env=env, stderr=subprocess.PIPE).returncode != 0
