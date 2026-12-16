#!/bin/bash
# SteamOS test guest. Keep logs local, use a synthetic AppID and fresh compatdata.
set -eu
umask 077
cd "$(dirname "$0")"
here=$PWD
s=$HOME/.local/share/Steam
a=$s/steamapps/common
f=$a/FEX-Emu
r=$a/SteamLinuxRuntime_4/_v2-entry-point
[[ -x ./arm && -x ./x64 && -x $f/fex-compat-tool && -x $r && -n ${DISPLAY:-} ]]
tmp=$(mktemp -d "$here/test.XXXXXX")
mkdir -p "$tmp/compatdata/0"
export SteamAppId=0 SteamGameId=0 STEAM_COMPAT_CLIENT_INSTALL_PATH=$s
export STEAM_COMPAT_INSTALL_PATH=$here STEAM_COMPAT_DATA_PATH=$tmp/compatdata/0
export FEX_SMCCHECKS=full VK_LOADER_DEBUG=error,warn,driver
export vk_x11_override_min_image_count=3 vk_x11_strict_image_count=true
case ${1:-} in
    arm) set -- "$here/arm" ;;
    x64|thunk|fixed)
        [[ -z ${FEX_APP_CONFIG+x} && -z ${STEAM_COMPAT_FEX_CONFIG:-} && -z ${FEX_HOSTENV:-} ]]
        mode=$1
        if [[ $1 == thunk ]]; then export STEAM_COMPAT_FEX_CONFIG=ThunksDB_Vulkan:1; fi
        set -- "$f/fex-compat-tool" run -- "$r" --verb=waitforexitandrun -- "$here/x64"
        if [[ $mode == fixed ]]; then set -- bash "$here/venus-host.sh" "$@"; fi ;;
    *) echo 'usage: bash venus.sh arm|x64|thunk|fixed' >&2; exit 2 ;;
esac
log=$tmp/out
rc=0
timeout -k 5 45 "$@" >"$log" 2>&1 || rc=$?
echo "RESULT $rc"
grep -E '^(STEP|FAIL|DRIVER|PASS) ' "$log" | tail -4
for k in virtio_icd libvulkan_virtio wrong.ELF found.no.drivers 'failed to load' 'not found' 'signal 11' 'undefined symbol'; do
    echo "$k $(grep -aic "$k" "$log" || :)"
done
[[ $rc == 0 && $(grep -c '^STEP vkQueuePresentKHR$' "$log") == 3 ]] && grep -qx 'PASS Venus 3' "$log"
