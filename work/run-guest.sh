#!/usr/bin/env bash
# SteamOS 데스크톱에서 생성된 probe와 probe.exe가 있는 디렉터리의 스크립트를 실행한다.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
steam="$HOME/.local/share/Steam"
common="$steam/steamapps/common"
runtime="$common/SteamLinuxRuntime_4-arm64/run"
proton="$common/Proton Experimental (ARM64)/proton"
[[ -x "$runtime" && -x "$proton" ]] || { echo 'ARM64 runtime or Proton missing' >&2; exit 1; }
scratch=$(mktemp -d "$HOME/.cache/fxprobe.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
cp -- probe probe.exe "$scratch/"
cd -- "$scratch"
chmod 700 probe probe.exe
mkdir compat
export STEAM_COMPAT_CLIENT_INSTALL_PATH="$steam" STEAM_COMPAT_DATA_PATH="$scratch/compat"
export STEAM_COMPAT_INSTALL_PATH="$scratch"

check() {
    local label=$1 status=0
    shift
    timeout 150s "$@" >"$label.log" 2>&1 || status=$?
    if [[ $label == windows && -f probe.exe.out ]]; then
        cat probe.exe.out >>"$label.log"
    fi
    grep -E '^(linux:|windows:|vk[A-Z].*: VkResult|failed:)|err:vulkan:vkResetCommandPool' "$label.log" || true
    if ((status != 0)) || ! grep -q "^$label: GPU .*Venus" "$label.log" ||
       ! grep -q "^$label: 64 checked fills and resets OK" "$label.log" ||
       ! grep -q "^$label: 20 sets, 64 dispatches and resets OK" "$label.log"; then
        printf '%s failed (status %d)\n' "$label" "$status" >&2
        grep -Eio 'not found|no such file|permission denied|not installed|failed to load|cannot open shared object file|[[:alnum:]_]+Error:|[[:alnum:]_.-]+\.so\.[0-9]+|VK_ERROR_[A-Z_]+|0xc000[0-9a-f]{4}' "$label.log" | sort -u | head -18 >&2 || true
        return 1
    fi
}
result=0
check linux ./probe || result=1
check windows "$runtime" -- "$proton" waitforexitandrun "$scratch/probe.exe" || result=1
exit "$result"
