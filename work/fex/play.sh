#!/bin/bash
# 격리된 SteamOS에서 모터페스트 전용 FEX 사본을 사용한다.
set -euo pipefail
umask 077
stock=$HOME/.local/share/Steam/steamapps/common/FEX-Emu
localdir=$HOME/mf32
tool=fex-compat-tool

if [[ $# == 1 && $1 == prepare ]]; then
    cd "$(dirname "$0")"
    sha256sum -c hashes >/dev/null
    [[ $HOME == /home/steamos && -d $stock && ! -L $stock ]] || exit 1
    link=$(find "$stock" -type l -print -quit)
    [[ -z $link ]] || exit 1
    [[ $(sha256sum "$stock/usr/bin/FEX" | cut -d' ' -f1) == ee5822ea796f3f6ce36bf878ce8f309cf7bebe0f49c64c026bbe64d30ce1d969 ]] || exit 1
    [[ $(sha256sum "$stock/$tool" | cut -d' ' -f1) == b00989c2292453b8fd3e0cee11ca02f749eb1ed23eaa451c23430d5e2e159d2c ]] || exit 1
    mkdir -m700 "$localdir" "$localdir/cache"
    cp -a "$stock" "$localdir/FEX-Emu"
    install -m700 play.sh finish.py close-connect.exe "$localdir/"
    install -m700 profile "$localdir/FEX-Emu/usr/bin/FEX"
    cmp -s profile "$localdir/FEX-Emu/usr/bin/FEX"
    cd "$localdir"
    # 사본의 기본 진단 로그에 전체 환경을 남기지 않는다.
    sed -i '/subprocess.call.*\/usr\/bin\/printenv/d' "FEX-Emu/$tool"
    if grep -q printenv "FEX-Emu/$tool"; then exit 1; fi
    sha256sum FEX-Emu/usr/bin/FEX "FEX-Emu/$tool" "$stock/usr/bin/FEX" "$stock/$tool" >checked
    echo READY
    exit 0
fi

[[ ${SteamAppId:-${SteamGameId:-}} == 2698940 && -O $localdir && ! -L $localdir ]] || exit 1
(cd "$localdir" && sha256sum -c checked >/dev/null) || exit 1
args=("$@")
for i in "${!args[@]}"; do
    if [[ ${args[i]} == */$tool && ${args[i]} -ef "$stock/$tool" ]]; then
        [[ ${args[i+1]:-} == waitforexitandrun || ${args[i+1]:-} == run ]] || exit 1
        args[i]="$localdir/FEX-Emu/$tool"
        launcher="${stock%/common/*}/compatdata/2698940-fx-x64/pfx/drive_c/Program Files (x86)/Ubisoft/Ubisoft Game Launcher"
        # shortcut: 초기 부팅과 Connect 초기화가 겹친 사례 한 건 기준. 재발 시 준비 신호로 대체한다.
        if [[ -f $launcher/upc.exe && -r /proc/uptime ]]; then
            read -r uptime _ </proc/uptime
            start=${uptime%%.*}
            if (( start < 82 )); then
                warmed=0
                for file in "$launcher"/{upc.exe,UplayWebCore.exe,libcef.dll,uicommon.pak,ui.pak,resources.pak}; do
                    if [[ -f $file && ! -L $file ]] && cat -- "$file" >/dev/null; then
                        ((++warmed))
                    fi
                done
                read -r uptime _ </proc/uptime
                delay=$((82 - ${uptime%%.*}))
                if (( delay > 0 )); then sleep "$delay"; fi
                printf 'Connect uptime=%d warmed=%d wait=%d\n' "$start" "$warmed" "$((delay > 0 ? delay : 0))" >&2
            fi
        fi
        export PROTON_NO_NTSYNC=0 FEX_DISKCACHE=0 FEX_DISKCACHEPATH="$localdir/cache/"
        export FEX_SMCCHECKS=full FEX_MAXINST=1024
        export vk_x11_override_min_image_count=3 vk_x11_strict_image_count=true
        for j in "${!args[@]}"; do
            if [[ ${args[j]} == "$HOME/.local/share/Steam/compatibilitytools.d/fx_x64_fex/proton" &&
                  ${args[j+1]:-} == waitforexitandrun && ( ${args[j+2]:-} == */TheCrewMotorfest.exe || ${args[j+2]:-} == */TheCrewMotorfest_BE.exe ) ]]; then
                args=("${args[@]:0:j}" /usr/bin/python3 -I -B "$localdir/finish.py" "${args[@]:j}")
                break
            fi
        done
        exec "${args[@]}"
    fi
done
echo 'Motorfest FEX launch path changed' >&2
exit 1
