#!/bin/bash
# be-guest.sh summary 회귀 검사(합성 로그만, VM 불필요): ENOENT·Loaded/Unloaded·미파싱만·빈 로그. 사용: bash be-guest-selftest.sh
set -euo pipefail
d=$(mktemp -d); trap 'rm -f "$d"/a.log "$d"/b.log "$d"/c.log; rmdir "$d"' EXIT
g=${BE_GUEST:-"$(dirname "$0")/be-guest.sh"}   # BE_GUEST: 변이 검사용 대체 경로
printf '%s\n' 'Proton: experimental-11.0-20261209-arm64' \
 '1.1:0120:0124:trace:loaddll:build_module Loaded L"C:\\x\\BEClient_x64.dll" at 0000 builtin' \
 '1.2:0120:0124:warn:module:load_builtin_unixlib failed to load "/r/v1/lib64/wine/beclient_x64.so": cannot open shared object file: No such file or directory' \
 '1.3:0120:0124:trace:loaddll:free_modref Unloaded module L"C:\\x\\BEClient_x64.dll" : builtin' \
 'noise without prefix BEClient_x64.dll' > "$d/a.log"
printf '%s\n' 'Proton: proton-11.0-3-arm64' 'unprefixed BEClient_x64.dll mention' > "$d/b.log"
: > "$d/c.log"
a=$(bash "$g" summary "$d/a.log" 2>/dev/null); b=$(bash "$g" summary "$d/b.log" 2>/dev/null); c=$(bash "$g" summary "$d/c.log" 2>/dev/null)
grep -q 'beclient-mentions all 4 parsed 3 unparsed 1' <<<"$a"
grep -q 'loaddll loaddll:build_module dll64 builtin x1' <<<"$a"        # Loaded만 성공으로 센다
grep -q 'free_modref dll64 other x1' <<<"$a"                          # Unloaded는 성공으로 세지 않는다
grep -q 'load_builtin_unixlib so64 ENOENT x1' <<<"$a"
grep -q 'beclient UNPARSED-ONLY 1 (no verdict)' <<<"$b"
if grep -q 'beclient none' <<<"$b"; then echo 'FAIL: unparsed-only reported as none' >&2; exit 1; fi   # set -e는 !·&& 실패를 잡지 않으므로 명시적으로 끝낸다
grep -q 'EMPTY or FORMAT MISMATCH' <<<"$c"
grep -q 'beclient none' <<<"$c"
echo 'be-guest selftest: PASS'
