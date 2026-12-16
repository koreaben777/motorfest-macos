#!/bin/bash
# 설치기가 만든 빈 작업 디렉터리에서만 빌드한다.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
fetch() {
    mkdir "$1"
    curl --fail --location --retry 2 --proto '=https' "$2" -o "$1.tgz"
    printf '%s  %s.tgz\n' "$3" "$1" | shasum -a 256 -c -
    tar -xzf "$1.tgz" --strip-components 1 -C "$1"
}
fetch fx https://codeload.github.com/fxgl/steamac/tar.gz/refs/tags/v1.11.1 68c802ba33b9b35764f6ed8982574e896a2a3fc854aa93e6de28817e8c7eb2b7
fetch krun https://codeload.github.com/libkrun/libkrun/tar.gz/c4d283c233bc0ae1993c289ec2a1b4da2242f1f8 59ca276f5dd7cf24116bce9b069e3f3468cea6af8525eaa41dd8b7e9518d9b53
(cd krun && git apply ../fx/host/libkrun/patches/*.patch)
if ! command -v cmake >/dev/null; then
    fetch cmake https://github.com/Kitware/CMake/releases/download/v3.31.12/cmake-3.31.12-macos-universal.tar.gz 799af7fd545db9bf1b9cfe72f8095880e727a2d4e0df0e3dffc3bc7b95c2d3b0
    export PATH="$PWD/cmake/CMake.app/Contents/bin:$PATH"
fi
cd fx
git apply "$repo/work/install/builtin-display.patch"
git apply "$repo/work/install/shared-scanout.patch"
git apply "$repo/work/install/clipboard.patch"
unset KRUN_PREFIX
for p in moltenvk spirv-cross; do
    cp "$repo/work/mvk/$p.patch" "host/moltenvk/patches/$p/9000-fx-local-descriptor-sets.patch"
done
cp "$repo/work/mvk/venus-bind.patch" host/moltenvk/patches/moltenvk/9001-fx-venus-bind.patch
host/moltenvk/build.sh
out=work/out/host
grep -q 88ba4e33 "$out/MOLTENVK.txt"
mkdir -p "$out/include" "$out/lib"
cp ../krun/include/libkrun{,_display,_input}.h "$out/include/"
cp "/Applications/FX Steam Launcher.app/Contents/Frameworks/"{libkrun.1,libepoxy.0,libvirglrenderer.1}.dylib "$out/lib/"
ln -s libkrun.1.dylib "$out/lib/libkrun.dylib"
STEAMAC_NO_BUNDLE=1 host/launcher/build.sh
codesign --verify --strict work/out/steamac-vm
codesign --verify --strict "$out/lib/libMoltenVK.dylib"
