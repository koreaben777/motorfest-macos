#!/bin/bash
# SteamOS test guest only. Each tool gets its own synthetic AppID 0 prefix.
set -euo pipefail
umask 077
case ${1:-} in
    stock)  name=fx_x64_fex ;;
    notice) name=fx_x64_notice ;;
    *) echo "usage: bash x64-fex-probe.sh stock|notice" >&2; exit 2 ;;
esac
here=$(cd "$(dirname "$0")" && pwd -P)
s="$HOME/.local/share/Steam"
c="$s/steamapps/common"
tool="$s/compatibilitytools.d/$name/proton"
[[ -x $tool && ! -L $tool && -f $here/probe.exe && ! -L $here/probe.exe ]]
[[ $(stat -f -c %T /tmp) == tmpfs ]]
b=$(mktemp -d "$HOME/fx-check.XXXXXXXX")
logs=$(mktemp -d /tmp/fx-check.XXXXXXXX)
mkdir -p "$b/compatdata/0"
cp "$here/probe.exe" "$b/"
cd "$b"
export SteamAppId=0 SteamGameId=0 STEAM_COMPAT_CLIENT_INSTALL_PATH="$s"
export STEAM_COMPAT_INSTALL_PATH="$b" STEAM_COMPAT_DATA_PATH="$b/compatdata/0"
export PROTON_LOG=1 WINEDEBUG=-all
for verb in waitforexitandrun runinprefix; do
    export PROTON_LOG_DIR="$logs/$verb"
    mkdir "$PROTON_LOG_DIR"
    echo "FXCHECK $1 $verb"
    "$c/FEX-Emu/fex-compat-tool" run -- \
        "$c/SteamLinuxRuntime_4/_v2-entry-point" --verb=waitforexitandrun -- \
        "$tool" "$verb" "$b/probe.exe" >"$PROTON_LOG_DIR/out" 2>&1 || {
            echo "FXCHECK launch error $?" >&2
            exit 1
        }
    # shortcut: immediate re-entry lost the FEXServer connection on FX 1.11.1.
    # Prefer an explicit readiness check if the launcher provides one.
    if [[ $verb == waitforexitandrun ]]; then sleep 15; fi
done
[[ ! -e "$b/compatdata/0/pfx" && $(cat "$b/compatdata/0-fx-x64/.fx-x64-v1") == 0 ]]
if [[ ! -s "$logs/runinprefix/steam-0.log" ]]; then
    if grep -aiq 'connect to FEXServer socket' "$logs/runinprefix/out"; then
        echo "FXCHECK FEXServer connection failed" >&2
    fi
    echo "FXCHECK probe log unavailable" >&2
    exit 2
fi
# A successful launcher exit alone does not prove the program ran.
LC_ALL=C awk '
    { sub(/\r$/, "") }
    /^FXCHECK (dll[012]|pagesize|native|restore|result) [0-9a-f]+$/ {
        print
        if (++seen[$2] > 1) bad = 1
        if ($2 == "pagesize" ? $3 !~ /^[1-9][0-9]*$/ : $3 !~ /^0+$/) bad = 1
    }
    END { if (bad || length(seen) != 7) exit 1 }
' "$logs/runinprefix/steam-0.log"
echo "FXCHECK $1 PASS"
