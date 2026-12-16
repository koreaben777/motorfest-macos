#!/bin/bash
# A fake stock Proton records the selected directory without running Steam.
set -euo pipefail
umask 077
src="$(dirname "$0")/../proton/x64-fex.sh"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/fx-x64-test.XXXXXXXX")
[[ -d $tmp && ! -L $tmp && -O $tmp && ${tmp##*/} == fx-x64-test.???????? ]]
trap 'python3 -I -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$tmp"' EXIT
export HOME="$tmp/Steam user"
steam="$HOME/.local/share/Steam"
stock="$steam/steamapps/common/Proton - Experimental"
export STEAM_COMPAT_DATA_PATH="$steam/steamapps/compatdata/123"
base=$STEAM_COMPAT_DATA_PATH
dst="$base-fx-x64"
entry="$steam/compatibilitytools.d/fx_x64_fex/proton"
mkdir -p "$stock/files/lib/wine/x86_64-unix" "$base/pfx"
touch "$stock/files/lib/wine/x86_64-unix/ntdll.so" "$base/pfx/arm64"
printf '%s\n' '"commandline" "/proton %verb%"' '"require_tool_appid" "4183110"' > "$stock/toolmanifest.vdf"
cat > "$stock/proton" <<'EOF'
#!/bin/bash
set -eu
[[ $STEAM_COMPAT_DATA_PATH == "$EXPECTED" && $# == 2 && $2 == "name with spaces" ]]
case $1 in
    getcompatpath) mkdir "$STEAM_COMPAT_DATA_PATH/pfx" ;;
    waitforexitandrun) [[ -d "$STEAM_COMPAT_DATA_PATH/pfx" ]]; exit 42 ;;
    *) exit 0 ;;
esac
EOF
chmod 700 "$stock/proton"
export EXPECTED="$dst"
refuse() {
    if "$@" 2>/dev/null; then echo "expected rejection" >&2; exit 1; fi
}
echo '1796831738 experimental-11.0-20261209-arm64' > "$stock/version"
refuse bash "$src" --install
echo '1796831738 experimental-11.0-20261209-x86_64' > "$stock/version"
bash "$src" --install
refuse bash "$src" --install
"$entry" getcompatpath 'name with spaces'
rc=0
"$entry" waitforexitandrun 'name with spaces' || rc=$?
[[ $rc == 42 && -f "$base/pfx/arm64" && ! -e "$dst/pfx/arm64" ]]
export STEAM_COMPAT_DATA_PATH="$base"4 EXPECTED="$base"4-fx-x64
mkdir "$STEAM_COMPAT_DATA_PATH"
ln -s "$base" "$EXPECTED"
refuse "$entry" run 'name with spaces'
unlink "$EXPECTED"
mkdir "$EXPECTED"
refuse "$entry" run 'name with spaces'
echo 'x64-fex PASS'
