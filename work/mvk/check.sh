#!/usr/bin/env bash
# 새 디렉터리에서 선택한 FX 배포판의 변환기와 수정본을 같은 Metal 컴파일러로 검사한다.
set -euo pipefail
umask 077
export LC_ALL=C
src=$(cd "$(dirname "$0")" && pwd -P)
tag=${2:-v1.10.1}
case "$tag" in
    v1.10.1) fx_sha=f56c623be6adb874fe2638278849de79fc0eee6e111f282c83a51f859bc5bafd ;;
    v1.10.2) fx_sha=a6b4edec432b215c901c3fa1d75f51f66e727abd615755f4b7f5231c758d8df4 ;;
    # v1.11.1(fb18a5c1): host/moltenvk/patches 트리 ab1257f0·build.sh(8a58abe2)가 v1.10.2와 같다.
    v1.11.1) fx_sha=68c802ba33b9b35764f6ed8982574e896a2a3fc854aa93e6de28817e8c7eb2b7 ;;
    *) echo "지원하는 태그: v1.10.1, v1.10.2, v1.11.1" >&2; exit 2 ;;
esac
if [[ ${FX_QUEUE_CACHE:-0} != 0 && ( ${FX_QUEUE_CACHE:-0} != 1 || $tag != v1.11.1 ) ]]; then
    echo 'FX_QUEUE_CACHE=1은 v1.11.1만 지원합니다.' >&2
    exit 2
fi
containers=${3:-default}
if [[ ${FX_P34:-0} != 0 && ( ${FX_P34:-0} != 1 || ${FX_QUEUE_CACHE:-0} != 1 ) ]]; then
    echo 'FX_P34=1은 FX_QUEUE_CACHE=1과 함께 사용하세요.' >&2
    exit 2
fi
if [[ ${FX_P5:-0} != 0 && ( ${FX_P5:-0} != 1 || ${FX_P34:-0} != 1 ) ]]; then
    echo 'P5 계측에는 FX_P5=1과 FX_P34=1이 필요합니다.' >&2
    exit 2
fi
if [[ ${FX_P6:-0} != 0 && ( ${FX_P6:-0} != 1 || ${FX_P34:-0} != 1 ) ]]; then
    echo 'P6 제출 최적화에는 FX_P6=1과 FX_P34=1이 필요합니다.' >&2
    exit 2
fi
if [[ ${FX_P6_TRACE:-0} != 0 && ( ${FX_P6_TRACE:-0} != 1 || ${FX_P34:-0} != 1 || ${FX_P5:-0} != 0 ) ]]; then
    echo 'P6 제출 추적은 P3·P4에서 P5를 끄고 사용하세요.' >&2
    exit 2
fi
if [[ ${FX_P8:-0} != 0 && ( ${FX_P8:-0} != 1 || ${FX_P6:-0} != 1 || ${FX_P6_TRACE:-0} != 1 ) ]]; then
    echo 'P8 인코딩 시험에는 P6 제출 최적화와 제출 추적이 필요합니다.' >&2
    exit 2
fi
case "$containers" in
    default|stl) ;;
    *) echo "지원하는 컨테이너 설정: default, stl" >&2; exit 2 ;;
esac
mkdir "${1:?새 빌드 디렉터리를 지정하세요}"
cd "$1"
export GIT_CEILING_DIRECTORIES="$PWD"
# FX_HOST_ONLY=1: 게스트용 시험 프로그램 교차 컴파일(Zig)만 생략한다. 기본값은 기존 동작 그대로다.
tools=(git cmake ninja clang python3); [[ ${FX_HOST_ONLY:-0} == 1 ]] || tools+=(zig)
for tool in "${tools[@]}"; do command -v "$tool" >/dev/null; done

source_tree() {
    local path=$1 repo=$2 rev=$3 sha=$4 archive=${1##*/}.tgz
    if [[ -n ${FX_SOURCES:-} ]]; then
        cp "$FX_SOURCES/$archive" .
    else
        curl -fsSL --proto '=https' "https://codeload.github.com/$repo/tar.gz/$rev" -o "$archive"
    fi
    printf '%s  %s\n' "$sha" "$archive" | shasum -a 256 -c -
    mkdir -p "$path"
    tar -xzf "$archive" --strip-components=1 -C "$path"
}
source_tree fx fxgl/steamac "refs/tags/$tag" "$fx_sha"
source_tree mvk utmapp/MoltenVK 05604465d691118cfd20f53a48ecf1aad9c12f93 c5c051ae8c6d0c033e30adb7f115744e3cb76ff8bdfa7ac542b6d0809fb8443f
source_tree spvc utmapp/SPIRV-Cross 939b40b33a44443c404c4078823c406e3c94866f 32a81be26e0227e3b7a9a65ce93e7f83b70347f50ed42b1f95c750a0b75c743e
source_tree mvk/External/SPIRV-Headers KhronosGroup/SPIRV-Headers b824a462d4256d720bebb40e78b9eb8f78bbb305 c693867f10a7760ef1bcf85419d51783586768cc2c601d03841bc6a8b2554b9c
source_tree mvk/External/SPIRV-Tools KhronosGroup/SPIRV-Tools 262bdab48146c937467f826699a40da0fdfc0f1a 8f830936b057003be77e90d37068ff6066eb87a1bab0033f8f2f5feaa966ce56
source_tree mvk/External/Vulkan-Headers KhronosGroup/Vulkan-Headers 6aefb8eb95c8e170d0805fd0f2d02832ec1e099a f7e54b9e95a3da54802d62ce7b4995cbad03ae2e4325c26377ea4ec04d0429f1
source_tree mvk/External/cereal USCiLab/cereal a56bad8bbb770ee266e930c95d37fff2a5be7fea 12e10fb541270632f6683286ce8c7e8c321fe4addb53fa91ed498b95c1758f93

patches="$PWD/fx/host/moltenvk/patches"
for patch in "$patches"/spirv-cross/*.patch; do git -C spvc apply "$patch"; done
for patch in "$patches"/moltenvk/*.patch; do git -C mvk apply "$patch"; done
cmake -G Ninja -S mvk/External/SPIRV-Tools -B tools -DCMAKE_BUILD_TYPE=Release \
    -DSPIRV-Headers_SOURCE_DIR="$PWD/mvk/External/SPIRV-Headers" -DSPIRV_SKIP_TESTS=ON -DSPIRV_WERROR=OFF
cmake --build tools --target spirv-as spirv-val --parallel 4
for test in sets images; do
    tools/tools/spirv-as --target-env vulkan1.1 "$src/$test.spvasm" -o "$test.spv"
    tools/tools/spirv-val --target-env vulkan1.1 "$test.spv"
done
# 지정 위치의 bool 출력은 변환기에만 전달한다.
tools/tools/spirv-as --target-env spv1.0 "$src/bool.spvasm" -o bool.spv
cmake -G Ninja -S "$src" -B build -DFX_TREE="$PWD" -DCMAKE_BUILD_TYPE=Release -DMOLTEN_VK_WITH_CCACHE=OFF
cmake --build build --target translate --parallel 4

before() {
    local rc=0
    build/translate "$1.spv" >"$1.stock.metal" 2>"$1.stock.errors" || rc=$?
    [[ $rc == 1 ]]
    grep -F "$2" "$1.stock.errors"
}
before sets "cannot reserve 'buffer'"
before images "cannot reserve 'texture'"
local_spvc=("$src/spirv-cross.patch")
if [[ $tag == v1.10.1 ]]; then
    before bool "incompatible type 'bool2'"
    local_spvc+=("$src/stage-bool.patch")
else
    # 1.10.2가 이미 bool 벡터의 출력을 수정했다.
    build/translate bool.spv >bool.stock.metal
fi
git -C spvc apply "${local_spvc[@]}"
local_mvk=("$src/moltenvk.patch")
if [[ $tag == v1.11.1 ]]; then
    local_mvk+=("$src/venus-bind.patch")
    if [[ ${FX_QUEUE_CACHE:-0} == 1 ]]; then
        local_mvk+=("$src/queue-cache.patch")
    fi
fi
git -C mvk apply "${local_mvk[@]}"
if [[ ${FX_P34:-0} == 1 ]]; then
    git -C mvk apply "$src/venus-pass.patch"
    local_mvk+=("$src/venus-pass.patch")
fi
rev=$(cat "$patches"/moltenvk/*.patch "${local_mvk[@]}" "$patches"/spirv-cross/*.patch "${local_spvc[@]}" | shasum -a 256 | cut -c1-8)
if [[ $containers == stl ]]; then
    git -C spvc apply "$src/stl-containers.patch"
    rev=$({ printf '%s\nSPIRV_CROSS_FORCE_STL_TYPES\n' "$rev"; cat spvc/spirv_glsl.cpp; } | shasum -a 256 | cut -c1-8)
    cmake -S "$src" -B build -DSPIRV_CROSS_FORCE_STL_TYPES=ON
fi
printf '#define MVK_PATCH_REVISION 0x%s\n' "$rev" > mvk/MoltenVK/MoltenVK/GPUObjects/MVKPatchRevision.h
# 시간만 기록하는 시험 전용 빌드다. 셰이더 변환과 캐시 식별자는 P3·P4 그대로 유지한다.
if [[ ${FX_P5:-0} == 1 ]]; then
    git -C mvk apply "$src/p5-timing.patch"
fi
if [[ ${FX_P6:-0} == 1 ]]; then
    git -C mvk apply "$src/p6-submit.patch"
fi
if [[ ${FX_P6_TRACE:-0} == 1 ]]; then
    git -C mvk apply "$src/p6-trace.patch"
fi
if [[ ${FX_P8:-0} == 1 ]]; then
    git -C mvk apply "$src/p8-encode.patch"
fi
cmake --build build --target translate MoltenVK --parallel 4
for test in sets images bool; do build/translate "$test.spv" >"$test.fixed.metal"; done
echo "Metal OK ($rev)"

python3 - <<'PY'
from pathlib import Path
import struct
Path('sets.inc').write_text(','.join(str(x[0]) for x in struct.iter_unpack('<I',Path('sets.spv').read_bytes()))+'\n')
PY
inc=mvk/External/Vulkan-Headers/include
flags=(-I. -I"$inc/vulkan" -I"$inc" -DFX_SETS -std=c11 -Wall -Wextra -Werror -O2 "$src/../vulkan-reset.c")
if [[ $tag == v1.11.1 ]]; then flags+=(-DFX_VENUS_BIND -Imvk/MoltenVK/MoltenVK/API); fi
clang "${flags[@]}" -DFX_TRIAL_DRIVER="\"$PWD/build/mvk/MoltenVK/libMoltenVK.dylib\"" -o dispatch
for driver in kosmickrisp moltenvk trial; do
    MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS=1 ./dispatch "$driver" | tee "$driver.result"
done
grep -F 'trial: 20 sets, 64 dispatches and resets OK' trial.result
if [[ $tag == v1.11.1 ]]; then
    MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS=0 ./dispatch trial >trial-async.result
    grep -F 'trial: synchronousQueueSubmits=1' trial.result
    grep -F 'trial: synchronousQueueSubmits=0' trial-async.result
    for result in trial.result trial-async.result; do
        grep -F 'trial: eight queued submissions OK' "$result"
        grep -F 'trial: sparse sets and dynamic offsets OK' "$result"
        grep -F 'trial: mixed A-B-A bindings OK' "$result"
    done
    if [[ ${FX_QUEUE_CACHE:-0} == 1 ]]; then
        for sync in 0 1; do
            MVK_CONFIG_PERFORMANCE_TRACKING=1 MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS=$sync \
                ./dispatch trial | grep -E '^trial: submissions=.* extra_decodes=0$'
        done
    fi
fi
grep -F 'trial: pipeline cache export and reload OK' trial.result
grep -F 'trial: sets past maxBoundDescriptorSets rejected without overwriting memory' trial.result
grep -F 'trial: timeline values past the semaphore count ignored' trial.result
[[ ${FX_HOST_ONLY:-0} == 1 ]] && { echo "host only: guest probes skipped"; exit 0; }
export ZIG_GLOBAL_CACHE_DIR="$PWD/zcache" ZIG_LOCAL_CACHE_DIR="$PWD/localcache"
mkdir box
zig cc -target aarch64-linux-gnu.2.35 "${flags[@]}" -o box/probe
zig cc -target x86_64-windows-gnu "${flags[@]}" -o probe.exe
mv probe.exe box/
cp "$src/../run-guest.sh" box/run
file box/probe box/probe.exe
