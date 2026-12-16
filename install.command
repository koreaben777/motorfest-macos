#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
repo=$PWD
root=$HOME/.local/share/fx-u1111
app="/Applications/FX Steam Launcher.app"
src="$HOME/Library/Application Support/es.fxgam.steamac/steamos.img"
disk=$root/t32
out=$root/dev/fx/work/out
fail() { echo "$*" >&2; exit 1; }
idle() { if pgrep -x steamac-vm >/dev/null; then fail '먼저 FX를 정상 종료하세요.'; fi; }
[[ $(uname -sm) == 'Darwin arm64' && $EUID != 0 ]] || fail 'Apple Silicon Mac에서 일반 계정으로 실행하세요.'
[[ $root != *[[:space:]]* ]] || fail '홈 경로에 공백이 있으면 실행할 수 없습니다.'
if [[ ! -e $app && ! -L $app ]]; then
    dmg=$(mktemp -d)/FX-Steam-Launcher-1.11.1.dmg
    curl --fail --location --retry 2 --proto '=https' https://github.com/fxgl/steamac/releases/download/v1.11.1/FX-Steam-Launcher-1.11.1.dmg -o "$dmg"
    echo "b4dfad8968c1096d2de85066734adcf921d807a81dcc1e31abdbfd5eaf9cbc0e  $dmg" | shasum -a 256 -c -
    hdiutil attach -readonly "$dmg"
    echo 'FX 앱을 응용 프로그램으로 복사하고 SteamOS 초기 설정을 마친 뒤 FX를 종료하고 다시 실행하세요.'
    exit 0
fi
[[ -d $app && $(plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist") == 1.11.1 ]] ||
    fail 'README의 FX Steam Launcher 1.11.1을 설치하세요.'
codesign --verify --strict -R='anchor apple generic and certificate leaf[subject.OU] = "V25VKGTW55"' "$app"
idle
mkdir -p "$root"
[[ -O $root && ! -L $root ]] || fail '설치 경로 소유자와 링크를 확인하세요.'
if [[ -e $disk || -L $disk ]]; then
    [[ -O $disk && ! -L $disk && -f $disk/mf32.img && ! -L $disk/mf32.img ]] ||
        fail '기존 t32를 보존합니다. 이미 구성한 Mac은 모터페스트.command를 사용하세요.'
else
    [[ -s $src && -O $src && ! -L $src ]] || fail '먼저 FX에서 SteamOS를 구성하고 종료하세요.'
    [[ ! -e $root/dev && ! -L $root/dev ]] || fail '기존 dev 폴더를 보존합니다. README를 확인하세요.'
    xcodebuild -version >/dev/null || fail 'Xcode를 설치하고 초기 설정을 마치세요.'
    stage=$(mktemp -d "$root/install.XXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    echo "전용 설치 디스크 준비 및 FX 빌드 중"
    mkdir "$stage/ship" "$stage/t32"
    cp work/install/{profile,setup.sh,close-connect.exe} work/fex/{play.sh,finish.py} work/wine/proton/x64-fex.sh "$stage/ship/"
    for notice in LICENSE THIRD_PARTY_NOTICES.md work/install/FEX-LICENSE LICENSES/*.txt; do
        printf '\n===== %s =====\n' "$notice"
        cat "$notice"
    done > "$stage/ship/notices.txt"
    (
        cd "$stage/ship"
        echo '68b801ce76bbf6c24fad0d5923926c42ca55d0954f54d56e6639b1daa3b15c19  profile' | shasum -a 256 -c -
        echo 'cc93bb76b1c5100df1b761d6e8aa4198358f377ed2c2b844bce17c4a173b31d8  close-connect.exe' | shasum -a 256 -c -
        shasum -a 256 profile setup.sh play.sh finish.py close-connect.exe x64-fex.sh notices.txt > hashes
    )
    hdiutil makehybrid -iso -joliet -default-volume-name MF32 -o "$stage/mf32.iso" "$stage/ship"
    mv "$stage/mf32.iso" "$stage/t32/mf32.img"
    truncate -s 16m "$stage/t32/mf32.img"
    (cd "$stage" && bash "$repo/work/install/build.sh")
    idle
    cp -c "$src" "$stage/t32/official-trial.img"
    [[ ! "$src" -ef "$stage/t32/official-trial.img" ]] || fail '디스크 사본을 확인하세요.'
    mkdir "$root/dev"
    mkdir -p "$root/dev/fx/work"
    mv "$stage/fx/work/out" "$out"
    [[ ! -e $disk && ! -L $disk ]] || fail '설치 중 t32가 생성돼 중단합니다.'
    mv "$stage/t32" "$disk"
    rm -rf -- "$stage"
    trap - EXIT
fi
echo 'SteamOS 데스크톱에서 Konsole을 열고 아래 두 줄을 실행하세요.'
echo 'udisksctl mount -b /dev/vdc'
echo 'media=$(findmnt -nr -o TARGET /dev/vdc) && bash "$media/setup.sh"'
FX_MOTORFEST_TRIAL=setup exec /bin/bash work/wine/proton/fx-dev-run.sh "$disk" "$out/steamac-vm" moltenvk mf32.img
