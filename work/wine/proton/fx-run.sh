#!/bin/bash
# work/trial-run.sh와 같은 검사·옵션으로 시험 VM을 띄우고, 반입용 읽기 전용 디스크 하나를 세 번째(vdc)로 붙인다.
# 사용: bash fx-run.sh TRIAL_DIR APP_NAME DRIVER [XFER_IMG]   (TRIAL_DIR에 official-trial.img·앱 사본·ocr이 있어야 한다)
# 끝난 뒤 vm.*·official-start·official.fifo는 bN/으로 옮긴다(이름 보존). 남아 있으면 덮어쓰지 않고 멈춘다. ASan 주입은 하지 않는다.
set -euo pipefail
umask 077
w=$(cd "${1:?trial dir}" && pwd -P)
app="$w/${2:?app name}"
driver=${3:?moltenvk|kosmickrisp}
xfer=${4:-}
img="$w/official-trial.img"
[[ "$w" != *[[:space:]]* ]] || { echo 'trial dir has whitespace' >&2; exit 1; }
[[ -d "$app" && ! -L "$app" && -x "$app/Contents/MacOS/steamac-vm" && -f "$img" && ! -L "$img" ]] ||
    { echo 'app copy or disk copy missing (or a link)' >&2; exit 1; }
[[ ! "$img" -ef "$HOME/Library/Application Support/es.fxgam.steamac/steamos.img" ]] || { echo 'refusing the original disk' >&2; exit 1; }
app_real=$(cd "$app" && pwd -P)
[[ "$app_real" != /Applications/* && ! "$app/Contents/MacOS/steamac-vm" -ef "/Applications/FX Steam Launcher.app/Contents/MacOS/steamac-vm" ]] ||
    { echo 'refusing the installed app' >&2; exit 1; }
disks=(--disk "$img" --disk "$app/Contents/Resources/steamac-layer.img:ro")
# --no-gptk는 1.11부터 있다. 그 이전 앱에는 붙이지 않는다(알 수 없는 옵션이면 시작 실패).
ver=$(/usr/bin/plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist")
extra=()
[[ "$(printf '%s\n' 1.11 "$ver" | sort -t. -k1,1n -k2,2n | head -1)" == 1.11 ]] && extra=(--no-gptk)
if [[ -n "$xfer" ]]; then
    x="$w/$xfer"
    [[ -f "$x" && ! -L "$x" && "$xfer" != */* && "$xfer" != *:* ]] || { echo 'xfer image must be a plain file in TRIAL_DIR' >&2; exit 1; }
    [[ ! "$x" -ef "$img" ]] || { echo 'xfer image is the trial disk' >&2; exit 1; }
    disks+=(--disk "$x:ro")
fi
for f in vm.stdout vm.stderr official-start; do
    [[ ! -e "$w/$f" && ! -L "$w/$f" ]] || { echo "$f exists: move it to bN/ first" >&2; exit 1; }
done
[[ ! -e "$w/official.fifo" && ! -L "$w/official.fifo" ]] || { echo 'official.fifo exists: move it to bN/ with vm.* first' >&2; exit 1; }
if pgrep -f '/steamac-vm( |$)' >/dev/null; then echo 'FX already running' >&2; exit 1; fi
idle=$(/usr/sbin/ioreg -c IOHIDSystem -r -d 1 -l | sed -n 's/.*"HIDIdleTime" = \([0-9]*\).*/\1/p' | head -1)
(( idle >= 15000000000 )) || { echo 'Host input active' >&2; exit 1; }
{ stat -f %z "$HOME/Library/Logs/es.fxgam.steamac/steamac-vm.log" 2>/dev/null || echo 0; } > "$w/official-start"
exec "$app/Contents/MacOS/steamac-vm" "${disks[@]}" --vulkan-driver "$driver" --display 1280x800 \
    --no-crash-reports --no-ssh --no-share --no-share-library --no-lan-remote-play --no-wmtr ${extra[@]+"${extra[@]}"} \
    --control-fifo "$w/official.fifo" > "$w/vm.stdout" 2> "$w/vm.stderr"
