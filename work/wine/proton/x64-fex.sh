#!/bin/bash
# SteamOS guest. Install once with bash x64-fex.sh --install, then select per game.
# Use the installed x86-64 Experimental and its own SLR manifest, including for
# install scripts and path queries. Never run Proton on the original ARM64 prefix.
set -euo pipefail
umask 077
fail() { echo "FX x64: $*" >&2; exit 1; }
steam="${HOME:?}/.local/share/Steam"
stock="$steam/steamapps/common/Proton - Experimental"
tool="$steam/compatibilitytools.d/fx_x64_fex"
manifest="$stock/toolmanifest.vdf"
[[ -x "$stock/proton" && -f "$stock/files/lib/wine/x86_64-unix/ntdll.so" ]] &&
    grep -Eq '^([0-9]+[[:space:]]+)?experimental-[0-9.]+-[0-9]+-x86_64$' "$stock/version" &&
    grep -Eq '"require_tool_appid"[[:space:]]+"4183110"' "$manifest" &&
    grep -Eq '"commandline"[[:space:]]+"/proton %verb%"' "$manifest" ||
    fail "expected x86-64 Proton Experimental with SLR 4"

if [[ $# == 1 && $1 == --install ]]; then
    [[ ! -L "$steam/compatibilitytools.d" ]] || fail "linked tool directory"
    mkdir -p "$steam/compatibilitytools.d"
    mkdir "$tool" || fail "will not overwrite an existing tool"
    install -m 700 "$0" "$tool/proton"
    install -m 600 "$manifest" "$tool/toolmanifest.vdf"
    cat > "$tool/compatibilitytool.vdf" <<'VDF'
"compatibilitytools"
{
  "compat_tools"
  {
    "fx_x64_fex"
    {
      "install_path" "."
      "display_name" "FX x64 FEX (isolated Experimental)"
      "from_oslist" "windows"
      "to_oslist" "linux"
    }
  }
}
VDF
    exit 0
fi

cmp -s "$tool/toolmanifest.vdf" "$manifest" || fail "Steam runtime manifest changed"
base=${STEAM_COMPAT_DATA_PATH:?}
base=${base%/}
[[ $base =~ ^/.*/compatdata/[0-9]+$ && -d $base && -O $base && ! -L $base ]] ||
    fail "expected an existing per-app compatdata directory"
dst="$base-fx-x64"
marker="$dst/.fx-x64-v1"
if mkdir "$dst" 2>/dev/null; then
    printf '%s\n' "${base##*/}" > "$marker"
fi
[[ -d $dst && -O $dst && ! -L $dst && ! $dst -ef $base &&
   -f $marker && -O $marker && ! -L $marker && $(<"$marker") == "${base##*/}" &&
   ! -L "$dst/pfx" ]] || fail "refusing an unmanaged or linked prefix"
export STEAM_COMPAT_DATA_PATH="$dst"
exec "$stock/proton" "$@"
