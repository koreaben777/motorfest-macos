#!/usr/bin/env bash
# 새 디렉터리에 Valve Wine 고정 커밋을 받아 패치 적용을 확인하고, 수정 전/후 실제 함수 본문으로 합성 테스트를 돌린다.
# 사용: check.sh 새_디렉터리 [--compile]
#   --compile: 같은 트리를 configure해 패치한 번역 단위와 PE DLL을 실제로 빌드한다.
#              PATH에 bison 3 이상, autoconf 2.71 이상(GNU m4 포함), x86_64-w64-mingw32-gcc(llvm-mingw)가 있어야 한다.
set -euo pipefail
umask 077
export LC_ALL=C
here=$(cd "$(dirname "$0")" && pwd -P)
rev=9e1b158b072aa45e46e316b60cfac44dedeaed3b
if [[ $# -lt 1 || $# -gt 2 || ( $# == 2 && $2 != --compile ) ]]; then
    echo "사용: check.sh 새_디렉터리 [--compile]" >&2
    exit 2
fi
mkdir "$1"
cd "$1"
export GIT_CEILING_DIRECTORIES="$PWD"
case "$(uname -s)/$(uname -m)" in
    Darwin/*) cc=(clang -arch x86_64) ;;   # Apple Silicon에서는 Rosetta로 실행
    Linux/x86_64) cc=(cc) ;;
    *) echo "x86-64 Linux 또는 macOS가 필요합니다" >&2; exit 2 ;;
esac

git init -q src
git -C src fetch -q --depth 1 https://github.com/ValveSoftware/wine.git "$rev"
git -C src checkout -q FETCH_HEAD
[[ $(git -C src rev-parse HEAD) == "$rev" ]]
git -C src apply --check "$here/nt-raise-hard-error.patch"
git -C src worktree add -q --detach ../patched HEAD
git -C patched apply "$here/nt-raise-hard-error.patch"

harness() {   # 이름 트리 테스트 [추가 플래그...]
    local name=$1 tree=$2 test=$3; shift 3
    mkdir "$name"
    "${cc[@]}" -std=gnu11 -O1 -g -Wall -Werror -Wno-unused-function -D__WINESRC__ -DPATCHED_NAME="\"$name\"" \
        -I"code-$name" -I"$tree/include" "$@" "$here/test/$test" -o "$name/run"
}
mkdir code-before code-after code-user32 code-stock-user32
python3 -I "$here/test/extract.py" src ntdll code-before/hard-error.inc
python3 -I "$here/test/extract.py" patched ntdll code-after/hard-error.inc
python3 -I "$here/test/extract.py" patched user32 code-user32/service-notification.inc
python3 -I "$here/test/extract.py" src user32 code-stock-user32/service-notification.inc
[[ ! -s code-stock-user32/service-notification.inc ]]   # 수정 전 user32에는 처리기가 없다
harness before src ntdll-harness.c -DWINE_UNIX_LIB -D_NTSYSTEM_
harness after patched ntdll-harness.c -DWINE_UNIX_LIB -D_NTSYSTEM_ -DPATCHED
harness user32 patched user32-harness.c
for name in before after user32; do ./"$name"/run | tee "$name.result"; done
grep -q '^before: [0-9]* checks, 0 failures$' before.result
grep -q '^after: [0-9]* checks, 0 failures$' after.result
grep -q '^user32: [0-9]* checks, 0 failures$' user32.result
# 대상이 아닌 호출의 기본 로그는 수정 전과 같다
diff <(grep '^unsupported-call' before.result) <(grep '^unsupported-call' after.result)
echo "패치 적용과 합성 테스트 통과"

[[ ${2:-} == --compile ]] || exit 0
for tool in bison autoconf autoheader perl x86_64-w64-mingw32-gcc; do command -v "$tool" >/dev/null; done
(cd patched && autoconf && autoheader && perl tools/make_requests && perl tools/make_specfiles &&
    cd dlls/winevulkan && python3 -I make_vulkan -x vk.xml -X video.xml)
mkdir build
run=(); [[ $(uname -s) == Darwin ]] && run=(arch -x86_64)
(cd build && PKG_CONFIG=/usr/bin/false "${run[@]}" ../patched/configure --enable-win64 --without-x --without-freetype \
    --without-gnutls --without-gstreamer --without-sdl --without-cups --without-krb5 --without-pcap --without-usb \
    --without-pulse --without-ffmpeg --without-vulkan --without-opencl --without-coreaudio --without-wayland \
    --without-dbus --without-udev --without-unwind --without-alsa --without-oss --without-fontconfig \
    CC="${cc[*]}" >configure.log)
targets=(dlls/ntdll/unix/system.o dlls/win32u/syscall.o dlls/user32/x86_64-windows/user_main.o
         dlls/wow64win/x86_64-windows/user.o dlls/user32/x86_64-windows/user32.dll
         dlls/wow64win/x86_64-windows/wow64win.dll)
"${run[@]}" make -C build -j"$(getconf _NPROCESSORS_ONLN)" "${targets[@]}" >build.log 2>&1
# macOS에서는 system.c의 기존 경고 3건(Linux 전용 함수 관련)이 함께 나온다
grep -E '(unix/system|user32/user_main|wow64win/user|win32u/syscall)\.c:[0-9]+:[0-9]+: (warning|error)' build.log || true
x86_64-w64-mingw32-gcc -O2 -Wall -Werror -o notify.exe "$here/test/notify.c"
echo "패치한 번역 단위·PE DLL·notify.exe 빌드 통과"
