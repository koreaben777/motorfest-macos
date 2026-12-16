#!/bin/bash
# SteamRT4 SDK 컨테이너(Proton experimental_11.0 Makefile.in의 STEAMRT_IMAGE) 안에서 실행한다.
# Proton의 wine-x86_64 단계(make/rules-autoconf.mk, rules-common.mk, Makefile.in의 WINE_CFLAGS)와 같은 configure 인자·플래그로 Valve Wine 고정 커밋을
# 한 트리·한 obj 경로에서 필요한 대상만 빌드하고(참조), 패치를 적용해 같은 대상을 증분 빌드한다(패치).
# 경로와 SOURCE_DATE_EPOCH가 같으므로 패치와 무관한 산출물은 바이트 단위로 같아야 한다.
# 사용: sdk-build.sh 새_출력경로 패치파일 [기존 git 저장소(선택, 객체 재사용)]
# shortcut: gstreamer·ffmpeg·vkd3d·piper 의존성과 i386-unix 빌드는 하지 않는다(대상 파일과 무관). 전체 Proton이 필요하면 Proton make를 쓴다.
set -euo pipefail
umask 022
export LC_ALL=C
rev=9e1b158b072aa45e46e316b60cfac44dedeaed3b
out=${1:?out dir}; patch=$(realpath "${2:?patch}"); seed=${3:-}
targets=(dlls/ntdll/ntdll.so dlls/win32u/win32u.so dlls/user32/x86_64-windows/user32.dll
         dlls/wow64win/x86_64-windows/wow64win.dll dlls/ntdll/x86_64-windows/ntdll.dll dlls/win32u/x86_64-windows/win32u.dll)
mkdir "$out"; cd "$out"
export SOURCE_DATE_EPOCH=$(( $(date -u -d 2026-12-09 +%s) - 10 ))   # Proton: x86_64 = BASE - 10 (BASE는 빌드 시각)
if [[ -n "$seed" ]]; then
    git -C "$seed" worktree add -q --detach "$out/tree" "$rev"
else
    git init -q tree && git -C tree fetch -q --depth 1 https://github.com/ValveSoftware/wine.git "$rev" && git -C tree checkout -q FETCH_HEAD
fi
[[ $(git -C tree rev-parse HEAD) == "$rev" && -z $(git -C tree status --porcelain) ]]
git -C tree apply --check "$patch"
s="$out/tree"
(cd tree && XDG_CACHE_HOME="$out/cache" dlls/winevulkan/make_vulkan -x vk.xml -X video.xml &&
    { tools/make_specfiles || true; } && perl tools/make_requests && autoreconf -fi) > gen.log 2>&1
common="-O2 -fwrapv -fno-strict-aliasing -ggdb -ffunction-sections -fdata-sections -fno-omit-frame-pointer -ffile-prefix-map=$s=. -Wl,--exclude-libs=libstdc++.a"
f="-Wno-discarded-qualifiers -mcmodel=small -march=nocona -mtune=core-avx2 -mfpmath=sse $common"; f32="-Wno-discarded-qualifiers -mstackrealign -march=nocona -mtune=core-avx2 -mfpmath=sse $common"
mkdir obj
(cd obj && env CCACHE_BASEDIR="$s" STRIP=strip AR=x86_64-linux-gnu-ar RANLIB=x86_64-linux-gnu-ranlib \
    CC=x86_64-linux-gnu-gcc CXX=x86_64-linux-gnu-g++ LD=x86_64-linux-gnu-ld \
    RC=x86_64-w64-mingw32-windres WIDL=x86_64-w64-mingw32-widl PKG_CONFIG=x86_64-linux-gnu-pkg-config \
    PKG_CONFIG_LIBDIR=/usr/lib/x86_64-linux-gnu/pkgconfig:/usr/share/pkgconfig \
    CFLAGS="$f" CPPFLAGS="$f" CXXFLAGS="-std=c++17 $f" CROSSCFLAGS="$f" \
    i386_AR=i686-w64-mingw32-ar i386_RANLIB=i686-w64-mingw32-ranlib i386_CC=i686-w64-mingw32-gcc \
    i386_CXX=i686-w64-mingw32-g++ i386_LD=i686-w64-mingw32-ld i386_CFLAGS="$f32" \
    x86_64_AR=x86_64-w64-mingw32-ar x86_64_RANLIB=x86_64-w64-mingw32-ranlib x86_64_CC=x86_64-w64-mingw32-gcc \
    x86_64_CXX=x86_64-w64-mingw32-g++ x86_64_LD=x86_64-w64-mingw32-ld x86_64_CFLAGS="$f" \
    "$s/configure" -C --prefix=/opt/nthe-dst --libdir=/opt/nthe-dst/lib --host=x86_64-linux-gnu \
    --enable-werror --with-mingw=gcc --disable-tests --enable-archs=x86_64,i386 --enable-win64) > configure.log 2>&1

dist() {   # Proton dist와 같은 방식(objcopy -p --strip-debug)으로 Proton 배치 이름에 맞춰 둔다
    local d=$1 t name
    for t in "${targets[@]}"; do
        case $t in *.so) name=x86_64-unix/${t##*/} ;; */x86_64-windows/*) name=x86_64-windows/${t##*/} ;; esac
        mkdir -p "$d/${name%/*}"
        objcopy -p --strip-debug --set-section-flags .text=contents,alloc,load,readonly,code "obj/$t" "$d/$name"
    done
    (cd "$d" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$d.sha256"
}
make -C obj -j"${JOBS:-12}" "${targets[@]}" > build-ref.log 2>&1
dist ref
git -C tree apply "$patch"
make -C obj -j"${JOBS:-12}" "${targets[@]}" > build-patched.log 2>&1
dist patched
grep -E '(unix/system|user32/user_main|wow64win/user|win32u/syscall)\.c:[0-9]+:[0-9]+: (warning|error)' build-patched.log || true
join -1 2 -2 2 <(sort -k2 ref.sha256) <(sort -k2 patched.sha256) | awk '$2 != $3 {print $1}' > changed.txt
echo "changed:"; cat changed.txt
