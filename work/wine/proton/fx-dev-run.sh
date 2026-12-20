#!/bin/bash
# fx-run.sh의 단독 개발 실행 파일판(D16). 공식 run.sh처럼 STEAMAC_NO_BUNDLE=1로 만든 work/out/steamac-vm을 직접 띄운다.
# 커널·initrd·레이어(:ro)·gvproxy는 설치본 /Applications/FX Steam Launcher.app에서 읽기만 한다(번들은 바꾸지 않는다).
# 사용: bash fx-dev-run.sh TRIAL_DIR DEV_BIN DRIVER [XFER_IMG]   (TRIAL_DIR에 official-trial.img가 있어야 한다)
# D39 설정으로 재현할 때만 FX_MOTORFEST_TRIAL=1을 지정한다(48GiB Mac에서 시험).
# play는 사용자가 직접 시작하는 주행용이다. 제어 FIFO와 반입 디스크를 쓰지 않는다.
# 끝난 뒤 vm.*·official-start·official.fifo는 bN/으로 옮긴다. 남아 있으면 덮어쓰지 않고 멈춘다.
set -euo pipefail
umask 077
w=$(cd "${1:?trial dir}" && pwd -P)
bin=${2:?dev steamac-vm}
driver=${3:?moltenvk|kosmickrisp}
xfer=${4:-}   # 선택(D17): TRIAL_DIR 안 반입용 디스크 이름. fx-run.sh와 같이 세 번째(vdc) 읽기 전용으로 붙인다
img="$w/official-trial.img"
res="/Applications/FX Steam Launcher.app/Contents/Resources"
[[ "$w" != *[[:space:]]* ]] || { echo 'trial dir has whitespace' >&2; exit 1; }
[[ "$driver" == moltenvk || "$driver" == kosmickrisp ]] || { echo 'DRIVER must be moltenvk or kosmickrisp' >&2; exit 1; }
vm_args=(--display 1280x800)
case ${FX_MOTORFEST_TRIAL:-0} in
    0) ;;
    1) vm_args+=(--mem 24576 --cpus 5) ;;
    perf)
        # P0·P1은 별도 디스크에서만 실행한다. 기존 주행용 사본에는 제어 FIFO를 열지 않는다.
        [[ -z $xfer && $w == "$HOME/.local/share/fx-u1111/p01/trial" ]] || exit 1
        [[ ${FX_CPUS:-} =~ ^(8|10|12|15)$ && ${FX_MEM:-} =~ ^(20480|24576)$ &&
           ${FX_HZ:-} =~ ^(60|120|144)$ ]] || { echo 'invalid performance trial settings' >&2; exit 1; }
        vm_args+=(--mem "$FX_MEM" --cpus "$FX_CPUS" --refresh "$FX_HZ" --perf-stats)
        ;;
    play|p01)
        [[ -z $xfer ]] || exit 1
        unset STEAMAC_PERF_STATS
        mem=24576
        cpus=12
        copies="$(cd "$(dirname "$0")/../../.." && pwd -P)/.superpowers"
        if [[ $FX_MOTORFEST_TRIAL == p01 ]]; then
            trial="$copies/p01"
            live="$HOME/.local/share/fx-u1111/t32/official-trial.img"
            [[ $w == "$trial/trial" && $bin == "$trial/fx/work/out/steamac-vm" &&
               $driver == moltenvk && -f "$live" && ! "$img" -ef "$live" && ! "$live" -nt "$img" ]] ||
                { echo '최신 t32에서 준비한 별도 P0·P1 시험 사본이 필요합니다.' >&2; exit 1; }
            mem=${FX_MEM:-24576}
            [[ $mem =~ ^(20480|24576)$ && ${FX_MVK_SYNC:-0} =~ ^[01]$ &&
               ${FX_QUEUE_CACHE:-0} =~ ^[01]$ && ${FX_MVK_STATS:-0} =~ ^[01]$ ]] || exit 1
            if [[ ${FX_P34:-0} != 0 ]]; then
                [[ $FX_P34 == 1 && ${FX_QUEUE_CACHE:-0} == 1 ]] || exit 1
                bin="${trial%/*}/p34/work/out/steamac-vm"
            elif [[ ${FX_QUEUE_CACHE:-0} == 1 ]]; then
                bin="$trial/probe/work/out/steamac-vm"
            fi
            export MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS=${FX_MVK_SYNC:-0}
            export MVK_CONFIG_PERFORMANCE_TRACKING=${FX_MVK_STATS:-0}
        elif [[ $w == "$copies/tcm-play/trial" && $bin == "$copies/tcm-play/work/out/steamac-vm" &&
                $driver == moltenvk ]]; then
            # 내장 화면 80%로 검증한 M5 Pro 전용 사본에만 적용한다.
            cpus=8
            export MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS=${MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS:-0}
        fi
        vm_args+=(--mem "$mem" --cpus "$cpus" --refresh 120)
        if [[ $FX_MOTORFEST_TRIAL == p01 ]]; then vm_args+=(--perf-stats); fi
        ;;
    setup)
        [[ $xfer == mf32.img ]] || exit 1
        vm_args+=(--mem 24576 --cpus 8)
        ;;
    *) echo 'FX_MOTORFEST_TRIAL must be 0, 1, perf, play, p01 or setup' >&2; exit 1 ;;
esac
if [[ ${FX_MOTORFEST_TRIAL:-0} =~ ^(play|perf|p01)$ ]]; then
    # 블루투스 출력 전환 시 PCM_PREPARE가 2.45초 걸렸다. FX 기본 커널 인수를 유지한다.
    vm_args+=(--cmdline "console=hvc0 loglevel=4 rootwait virtio_snd.msg_timeout_ms=5000")
fi
[[ "$bin" == /* && "$(basename "$bin")" == steamac-vm && -f "$bin" && ! -L "$bin" && -x "$bin" ]] ||
    { echo 'DEV_BIN must be an absolute regular steamac-vm (not a link)' >&2; exit 1; }
# 상위 경로의 링크를 풀어 실제 위치로 판정한다.
bin="$(cd "$(dirname "$bin")" && pwd -P)/steamac-vm"
[[ "$bin" != *.app/* && "$bin" != /Applications/* && ! "$bin" -ef "/Applications/FX Steam Launcher.app/Contents/MacOS/steamac-vm" ]] ||
    { echo 'DEV_BIN must be a bare dev build outside any .app and /Applications' >&2; exit 1; }
mvk="$(dirname "$bin")/host/lib/libMoltenVK.dylib"
[[ -f "$mvk" && ! -L "$mvk" ]] || { echo 'host/lib/libMoltenVK.dylib missing (or a link)' >&2; exit 1; }
# 격리 속성이 붙은 파일은 Gatekeeper 평가 대상이다. 속성을 지우지 않고 실행을 거부한다. 조회 실패도 중단한다.
for f in "$bin" "$mvk"; do
    attrs=$(/usr/bin/xattr "$f") || { echo "xattr query failed: $f" >&2; exit 1; }
    ! grep -qx com.apple.quarantine <<<"$attrs" || { echo "quarantined: $f (refusing)" >&2; exit 1; }
    /usr/bin/codesign --verify --strict "$f" || { echo "signature invalid: $f" >&2; exit 1; }
done
[[ -f "$img" && ! -L "$img" ]] || { echo 'disk copy missing (or a link)' >&2; exit 1; }
[[ ! "$img" -ef "$HOME/Library/Application Support/es.fxgam.steamac/steamos.img" ]] || { echo 'refusing the original disk' >&2; exit 1; }
for f in Image initramfs.cpio.gz steamac-layer.img gvproxy; do [[ -f "$res/$f" && ! -L "$res/$f" ]] || { echo "missing $res/$f" >&2; exit 1; }; done
layer="$res/steamac-layer.img"
if [[ ${FX_MOTORFEST_TRIAL:-0} =~ ^(play|p01|setup)$ && ${FX_STEAM_UI_GPU:-0} != 1 ]]; then
    ui_args=("$layer" "$w")
    if [[ $FX_MOTORFEST_TRIAL == play && ${FX_MOTORFEST_QUICK:-0} == 1 ]]; then
        ui_args+=(--quick)
    fi
    layer=$(python3 -I "$(dirname "$0")/steam-ui-layer.py" "${ui_args[@]}")
fi
disks=(--disk "$img" --disk "$layer:ro")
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
if pgrep -x steamac-vm >/dev/null; then echo '이미 실행 중인 FX를 먼저 종료해 주세요.' >&2; exit 1; fi
if [[ ${FX_MOTORFEST_TRIAL:-0} != play && ${FX_MOTORFEST_TRIAL:-0} != setup ]]; then
    idle=$(/usr/sbin/ioreg -c IOHIDSystem -r -d 1 -l | sed -n 's/.*"HIDIdleTime" = \([0-9]*\).*/\1/p' | head -1)
    (( idle >= 15000000000 )) || { echo 'Host input active' >&2; exit 1; }
fi
if [[ ${FX_MOTORFEST_TRIAL:-0} =~ ^(play|perf|p01)$ ]]; then
    # TCM 전용 설정에서 창의 실제 픽셀 수를 게스트에 전달한다.
    export STEAMAC_DEFAULTS_DOMAIN=es.fxgam.steamac.motorfest
    /usr/bin/defaults write "$STEAMAC_DEFAULTS_DOMAIN" shareClipboard -bool false
    /usr/bin/defaults write "$STEAMAC_DEFAULTS_DOMAIN" followWindowSize -bool true
    /usr/bin/defaults write "$STEAMAC_DEFAULTS_DOMAIN" retinaResolution -bool true
    /usr/bin/defaults write "$STEAMAC_DEFAULTS_DOMAIN" openFullscreen -bool true
fi
if [[ ${FX_MOTORFEST_TRIAL:-0} == setup ]]; then
    logs=$(mktemp -d "$w/setup.XXXXXX")
elif [[ ${FX_MOTORFEST_TRIAL:-0} == play || ${FX_MOTORFEST_TRIAL:-0} == p01 ]]; then
    logs=$(mktemp -d "$w/play.XXXXXX")
    if [[ $layer == "$w/steam-tcm-1.11.1.img" ]]; then
        echo "Steam에 모터페스트 실행을 요청합니다. 자동 시작되지 않으면 Steam에서 Play를 누르세요."
    else
        echo "Steam에서 모터페스트를 실행하세요."
    fi
    echo "FX를 종료할 때까지 이 창을 열어 두세요."
else
    { stat -f %z "$HOME/Library/Logs/es.fxgam.steamac/steamac-vm.log" 2>/dev/null || echo 0; } > "$w/official-start"
    vm_args+=(--control-fifo "$w/official.fifo")
    logs=$w
fi
# 개발 실행 파일에는 릴리스 기본값(SSH 꺼짐 등)이 없으므로 D15 옵션을 모두 명시한다.
exec "$bin" --kernel "$res/Image" --initrd "$res/initramfs.cpio.gz" \
    "${disks[@]}" --gvproxy "$res/gvproxy" \
    --vulkan-driver "$driver" "${vm_args[@]}" \
    --no-crash-reports --no-ssh --no-share --no-share-library --no-lan-remote-play --no-wmtr --no-gptk \
    > "$logs/vm.stdout" 2> "$logs/vm.stderr"
