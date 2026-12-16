#!/bin/bash
# 시험용 앱을 복제 디스크로 직접 실행한다. ASan 런타임은 dlopen보다 먼저 주입해야 한다.
# 이 스크립트를 앱 사본·official-trial.img와 같은 폴더에 두고 실행한다. 끝난 뒤 vm.*·official-start는 attemptN/으로 옮긴다.
set -euo pipefail
umask 077
w=$(cd "$(dirname "$0")" && pwd -P)
app="$w/${1:?app name}"
driver=${2:-moltenvk}
img="$w/official-trial.img"
# 이름이 아니라 실제 파일로 확인한다: 링크가 아닌 사본이어야 하고, 원본 디스크·설치 앱과 같은 파일이면 안 된다.
[[ -d "$app" && ! -L "$app" && -x "$app/Contents/MacOS/steamac-vm" && -f "$img" && ! -L "$img" ]] ||
    { echo 'app copy or disk copy missing (or a link)' >&2; exit 1; }
[[ ! "$img" -ef "$HOME/Library/Application Support/es.fxgam.steamac/steamos.img" ]] || { echo 'refusing the original disk' >&2; exit 1; }
app_real=$(cd "$app" && pwd -P)
[[ "$app_real" != /Applications/* && ! "$app/Contents/MacOS/steamac-vm" -ef "/Applications/FX Steam Launcher.app/Contents/MacOS/steamac-vm" ]] ||
    { echo 'refusing the installed app' >&2; exit 1; }
for f in vm.stdout vm.stderr official-start; do
    [[ ! -e "$w/$f" && ! -L "$w/$f" ]] || { echo "$f exists: move it to attemptN/ first" >&2; exit 1; }
done
[[ ! -e "$w/official.fifo" && ! -L "$w/official.fifo" ]] || [[ -p "$w/official.fifo" && ! -L "$w/official.fifo" ]] ||
    { echo 'official.fifo is not a FIFO (or is a link)' >&2; exit 1; }
if pgrep -f '/steamac-vm( |$)' >/dev/null; then echo 'FX already running' >&2; exit 1; fi
idle=$(/usr/sbin/ioreg -c IOHIDSystem -r -d 1 -l | sed -n 's/.*"HIDIdleTime" = \([0-9]*\).*/\1/p' | head -1)
(( idle >= 15000000000 )) || { echo 'Host input active' >&2; exit 1; }
stat -f %z "$HOME/Library/Logs/es.fxgam.steamac/steamac-vm.log" > "$w/official-start"
rm -f "$w/official.fifo"
env_args=()
if [[ -f "$app/Contents/Frameworks/libclang_rt.asan_osx_dynamic.dylib" ]]; then
    env_args=(DYLD_INSERT_LIBRARIES="$app/Contents/Frameworks/libclang_rt.asan_osx_dynamic.dylib"
        ASAN_OPTIONS="strip_env=0:log_path=$w/asan:abort_on_error=1:halt_on_error=1:detect_leaks=0:handle_segv=0:handle_abort=0:quarantine_size_mb=2048:malloc_context_size=40"
        MallocNanoZone=0)
fi
exec env ${env_args[@]+"${env_args[@]}"} "$app/Contents/MacOS/steamac-vm" --disk "$img" \
    --disk "$app/Contents/Resources/steamac-layer.img:ro" --vulkan-driver "$driver" --display 1280x800 \
    --no-crash-reports --no-ssh --no-share --no-share-library --no-lan-remote-play --no-wmtr \
    --control-fifo "$w/official.fifo" > "$w/vm.stdout" 2> "$w/vm.stderr"
