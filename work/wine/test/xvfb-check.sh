#!/bin/bash
# Runs notify.exe once on a private Xvfb display with a new empty WINEPREFIX, screenshots the box,
# clicks the real OK button with an X pointer event and checks the result.
# Usage: run.sh WINEDIR NEW_OUTDIR NOTIFY_EXE LOCATE_EXE
# Only for a throwaway isolated container or test guest: it starts its own Xvfb on :77, moves the
# X pointer there and runs `wineserver -k` for its own prefix on exit. Do not run it anywhere else.
set -euo pipefail
wine_dir=$1 out=$2
if [[ -e /tmp/.X77-lock || -e /tmp/.X11-unix/X77 ]] || xdpyinfo -display :77 >/dev/null 2>&1; then
    echo "display :77 is already in use, stopping" >&2; exit 2
fi
mkdir "$out"
cp "$3" "$out/notify.exe"; cp "$4" "$out/locate.exe"
export PATH="$wine_dir/bin:$PATH" WINEPREFIX="$out/prefix" WINEARCH=win64 WINEDEBUG=-all,+harderror,+loaddll
export DISPLAY=:77 LANG=${LANG:-C.UTF-8}
mkdir "$WINEPREFIX"
Xvfb :77 -screen 0 1024x768x24 -nolisten tcp >"$out/xvfb.log" 2>&1 &
xvfb=$!
trap 'wineserver -k 2>/dev/null || true; kill $xvfb 2>/dev/null || true' EXIT
for _ in $(seq 50); do xdpyinfo >/dev/null 2>&1 && break; sleep 0.2; done
xdpyinfo | grep -E 'name of display|dimensions'
# the loader and server on PATH must be the ones from WINEDIR
[[ $(command -v wine) == "$wine_dir/bin/wine" && $(command -v wineserver) == "$wine_dir/bin/wineserver" ]]
wine --version
# prefix creation only: skip the Mono/Gecko download prompts
WINEDLLOVERRIDES="mscoree,mshtml=" WINEDEBUG=-all timeout 3000 wineboot -i >"$out/wineboot.log" 2>&1
timeout 600 wineserver -w
# no window manager on this display: let Wine draw the caption itself
WINEDEBUG=-all wine reg add 'HKCU\Software\Wine\X11 Driver' /v Decorated /d N /f >/dev/null
# Hangul glyphs: draw the dialog font (Tahoma) with NanumGothic in this test prefix only.
# (win32u rewrites FontLink\SystemLink on codepage change, FontSubstitutes "Tahoma" is left alone)
WINEDEBUG=-all wine reg add 'HKLM\Software\Microsoft\Windows NT\CurrentVersion\FontSubstitutes' \
    /v Tahoma /d NanumGothic /f >/dev/null
timeout 600 wineserver -w
echo "prefix ready"

timeout 900 wine "$out/notify.exe" >"$out/notify.out" 2>"$out/notify.err" &
notify=$!
rect=
for _ in $(seq 300); do
    rect=$(WINEDEBUG=-all wine "$out/locate.exe" 2>/dev/null | tr -d '\r') && break
    rect=; kill -0 "$notify" 2>/dev/null || break
    sleep 1
done
[[ -n $rect ]] || { echo "FAIL: box not found"; cat "$out/notify.out"; exit 1; }
sleep 2   # let the box finish painting
win=$(xdotool search --name 'SYNTH-CAPTION-51C9' | head -1)
[[ -n $win ]] || { echo "FAIL: no X window with the caption"; exit 1; }
xwininfo -id "$win" | grep -E 'xwininfo|Absolute|Width|Height|Map State'
import -window root "$out/screen.png"
eval "$(xdotool getwindowgeometry --shell "$win")"
import -window root -crop "$((WIDTH + 20))x$((HEIGHT + 20))+$((X - 10))+$((Y - 10))" +repage "$out/box.png"
# which loader, ntdll.so and user32.dll the running notify.exe really mapped
for p in /proc/[0-9]*; do
    grep -q 'ntdll\.so$' "$p/maps" 2>/dev/null || continue   # Wine processes only, not the shell
    tr '\0' ' ' <"$p/cmdline" 2>/dev/null | grep -q '[n]otify.exe' || continue
    echo "pid ${p#/proc/}: exe $(readlink "$p/exe")"
    awk '{print $6}' "$p/maps" | grep -E '(ntdll\.so|win32u\.so|winex11\.so|user32\.dll|ntdll\.dll)$' | sort -u || true
done | tee "$out/maps.txt"
read -r l t r b <<<"$rect"
echo "OK button screen rect: $l $t $r $b"
xdotool mousemove $(((l + r) / 2)) $(((t + b) / 2)) click 1
rc=0; wait "$notify" || rc=$?
line=$(tr -d '\r' <"$out/notify.out")
echo "notify rc=$rc output: $line"
sleep 1
open=no; xdotool search --name 'SYNTH-CAPTION-51C9' >/dev/null 2>&1 && open=yes
xok=no; kill -0 "$xvfb" 2>/dev/null && xdpyinfo >/dev/null 2>&1 && xok=yes
echo "box still open: $open, X server alive: $xok"
[[ $rc == 0 && $line == 'status 0 response 6' && $open == no && $xok == yes ]] || { echo FAIL; exit 1; }
echo PASS
