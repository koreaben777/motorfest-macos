#!/bin/bash
# SteamOS 데스크톱에서 읽기 전용 설치 디스크로 실행한다.
set -euo pipefail
cd "$(dirname "$0")"
[[ $HOME == /home/steamos && $(uname -m) == aarch64 ]] || exit 1
sha256sum -c hashes
steam=$HOME/.local/share/Steam
tool=$steam/compatibilitytools.d/fx_x64_fex
if [[ -e $tool || -L $tool ]]; then
    [[ ! -L $tool ]] && cmp x64-fex.sh "$tool/proton" &&
        cmp "$steam/steamapps/common/Proton - Experimental/toolmanifest.vdf" "$tool/toolmanifest.vdf" ||
        { echo '기존 호환 도구가 다릅니다. 덮어쓰지 않습니다.' >&2; exit 1; }
else
    bash x64-fex.sh --install
fi
if [[ -e $HOME/mf32 || -L $HOME/mf32 ]]; then
    [[ ! -L $HOME/mf32 ]] && cmp play.sh "$HOME/mf32/play.sh" &&
        cmp close-connect.exe "$HOME/mf32/close-connect.exe" &&
        cmp finish.py "$HOME/mf32/finish.py" && cmp profile "$HOME/mf32/FEX-Emu/usr/bin/FEX" &&
        (cd "$HOME/mf32" && sha256sum -c checked) ||
        { echo '기존 mf32 구성을 확인하세요. 덮어쓰지 않습니다.' >&2; exit 1; }
else
    bash play.sh prepare || {
        echo 'FEX-Emu 설치 상태와 play.sh에 고정된 버전 해시를 확인하세요.' >&2
        exit 1
    }
    install -m600 notices.txt "$HOME/mf32/notices.txt"
fi
echo 'Steam을 다시 시작하고 TCM 호환성에서 FX x64 FEX (isolated Experimental)을 선택하세요.'
echo '실행 옵션: bash /home/steamos/mf32/play.sh %command%'
