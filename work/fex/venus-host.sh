#!/bin/bash
# Run outside SLR 4 on ARM64 SteamOS. The FEX host sees the native driver under /run/host.
set -eu
icd=/usr/share/vulkan/icd.d/virtio_icd.aarch64.json
lib=/usr/lib/libvulkan_virtio.so
[[ $# -gt 0 && $(uname -m) == aarch64 && -r $icd && -r $lib ]] || exit 2
if [[ -n ${FEX_HOSTENV:-} || -n ${FEX_APP_CONFIG+x} ]]; then
    echo 'Existing FEX host or app override, refusing to replace it' >&2
    exit 2
fi
[[ $(od -An -tu2 -j18 -N2 "$lib") -eq 183 ]] || exit 2
manifest=$(mktemp "$HOME/venus.XXXXXXXX.json")
trap 'unlink "$manifest"' EXIT
sed 's|"/usr/lib/libvulkan_virtio\.so"|"/run/host/usr/lib/libvulkan_virtio.so"|' "$icd" >"$manifest"
grep -Fq "\"/run/host$lib\"" "$manifest" || exit 2
export FEX_HOSTENV="VK_DRIVER_FILES=$manifest"
export STEAM_COMPAT_FEX_CONFIG="ThunksDB_Vulkan:1${STEAM_COMPAT_FEX_CONFIG:+,$STEAM_COMPAT_FEX_CONFIG}"
"$@"
