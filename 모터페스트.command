#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
root="$HOME/.local/share/fx-u1111"
[[ -d "$root/t32" && -O "$root/t32" && ! -L "$root/t32" ]] || {
    echo '이 Mac의 모터페스트 전용 디스크 폴더를 찾을 수 없습니다.' >&2
    exit 1
}
if [[ ${1:-} == --p01 ]]; then
    trial="$(pwd -P)/.superpowers/p01"
    if [[ -t 0 ]]; then
        echo '시험 실행을 준비합니다. 16초 동안 입력이 없으면 시작합니다. 취소하려면 Ctrl+C를 누르세요.'
        sleep 16
    fi
    export FX_MOTORFEST_TRIAL=p01
    exec /bin/bash work/wine/proton/fx-dev-run.sh "$trial/trial" "$trial/fx/work/out/steamac-vm" moltenvk
fi
export FX_MOTORFEST_TRIAL=play
local_play="$(pwd -P)/.superpowers/tcm-play"
if [[ -e $local_play || -L $local_play ]]; then
    # 이 워크트리의 최신 저장본이 불완전하면 오래된 t32로 자동 복귀하지 않는다.
    disk="$local_play/trial/official-trial.img"
    [[ -O $local_play && ! -L $local_play && ! -L $local_play/trial && -f $disk && ! -L $disk &&
       ! "$root/t32/official-trial.img" -ef "$disk" && ! "$root/t32/official-trial.img" -nt "$disk" ]] ||
        { echo '전용 사본의 최신 저장 상태를 확인하세요.' >&2; exit 1; }
    exec /bin/bash work/wine/proton/fx-dev-run.sh "$local_play/trial" "$local_play/work/out/steamac-vm" moltenvk
fi
bin="$root/dev/fx/work/out/steamac-vm"
# 기존 설치를 보존한 Mac에서는 내장 화면 선택 패치를 적용한 별도 빌드를 사용한다.
if [[ -x "$root/tcm-display/work/out/steamac-vm" ]]; then
    bin="$root/tcm-display/work/out/steamac-vm"
fi
exec /bin/bash work/wine/proton/fx-dev-run.sh "$root/t32" "$bin" moltenvk
