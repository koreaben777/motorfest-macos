# Guest binary verification

[English guide](../README.md) · [한국어 안내](../README.ko.md) · [Third-party notices](../THIRD_PARTY_NOTICES.md)

Both offline rebuilds matched the checked-in files byte for byte on December 16, 2026. These results cover the two executables shipped in this repository. The FX launcher and MoltenVK are built locally on each Mac.

## Verify the downloads

Run from the repository root on macOS. The installer checks the FEX hash before creating the guest installation disk. The Windows helper remains in the repository for historical verification and is excluded from new media.

```sh
shasum -a 256 -c <<'SUMS'
68b801ce76bbf6c24fad0d5923926c42ca55d0954f54d56e6639b1daa3b15c19  work/install/profile
cc93bb76b1c5100df1b761d6e8aa4198358f377ed2c2b844bce17c4a173b31d8  work/install/close-connect.exe
SUMS
```

## Windows helper

The [exit helper](../work/fex/close-connect.c) was rebuilt with the **win32** compiler variant in the Steam Runtime 4 x86-64 SDK, tag `4.0.20260714.251823-0`. The image digest pins the toolchain used for verification.

| Debian package | Version |
| --- | --- |
| mingw-w64-x86-64-dev, mingw-w64-common | `12.0.0-5` |
| gcc-mingw-w64-x86-64-win32, gcc-mingw-w64-x86-64-win32-runtime | `14.2.0-19+27+b1` |
| binutils-mingw-w64-x86-64 | `2.44-3+12+b1` |

With the SDK already available locally, this prints the rebuilt file's SHA-256 without writing to the checkout.

```sh
sdk=registry.gitlab.steamos.cloud/proton/steamrt4/sdk/x86_64
digest=sha256:6c1789cad862fd8ed9d46d71bbf8752bb7cb2336ab5e9680c0f0e3e7c88d77f1
docker run --pull never --platform linux/amd64 --network none --rm -i "$sdk@$digest" \
  bash -ec 'cd /tmp
    cat > close-connect.c
    x86_64-w64-mingw32-gcc -Os -Wall -Werror -s -Wl,--no-insert-timestamp \
      -o close-connect.exe close-connect.c -luser32
    sha256sum close-connect.exe' < work/fex/close-connect.c
```

The link map includes MinGW startup objects and runtime archives. The PE import table lists KERNEL32.dll, msvcrt.dll and USER32.dll. The repository does not ship these DLLs.

## Linux ARM64 translator

The rebuild used a copy of the archived Debian trixie build tree with all FEX target objects cleaned. We compared all five files touched by the patches with the result of applying them to [FEX-2612.1 at 89de3589](https://github.com/FEX-Emu/FEX/tree/89de358992ff7d14a789010f320d067866d9697d). All five matched.

Apply the [FEX patches](../work/fex/) in this order to the upstream sources with their pinned submodules.

1. `arm64-crc-loads.patch`
2. `shared-buffer.patch`
3. `batch-crc.patch`
4. `crc-difference.patch`
5. `translation-range.patch`

| Build input | Verified value |
| --- | --- |
| clang-19 | `1:19.1.7-3+b1` |
| libstdc++-14-dev, libgcc-s1 | `14.2.0-19` |
| libc6 | `2.41-12+deb13u6` |
| binutils, CMake, Ninja | `2.44-3`, `3.31.6-2`, `1.12.1-1+b1` |
| Target | Release, armv8.2-a, TUNE_CPU=none, Steam support enabled |
| Configuration | LTO, assertions, tests, thunks and FEXConfig disabled |
| Saved build tree | `/d/t32/src`, `/d/t32/out`, empty GIT_DESCRIBE_STRING |

The archived configuration uses `RANGES_NATIVE=ON`, an empty `USE_LINKER` and the `/usr/local` installation prefix. The earlier [D41 experiment](../work/wine/README.md) used different settings.

### Why the build time matters

Three translation units embed the compiler date and time in emulated Linux kernel strings. A clean Ninja build with the current clock produced different strings and a different ELF build ID. Recompiling these objects with the original UTC times restored the published hash. The table records the times from the original object files.

| File under Source/Tools/LinuxEmulation/LinuxSyscalls | UTC on 2026-12-15 |
| --- | --- |
| EmulatedFiles/EmulatedFiles.cpp | 15:42:02 |
| x32/Info.cpp | 15:42:06 |
| Syscalls/Info.cpp | 15:42:12 |

In a disposable copy of the configured build tree, after building the FEX target, run the following from the output directory.

```bash
for pair in EmulatedFiles/EmulatedFiles=02 x32/Info=06 Syscalls/Info=12; do
    unit=${pair%=*}
    touch "../src/Source/Tools/LinuxEmulation/LinuxSyscalls/$unit.cpp"
    SOURCE_DATE_EPOCH=$(date -u -d "2026-12-15 15:42:${pair#*=}" +%s) \
      ninja "Source/Tools/LinuxEmulation/CMakeFiles/LinuxEmulation.dir/LinuxSyscalls/$unit.cpp.o"
done
ninja -j5 FEX
sha256sum Bin/FEX
```

The Ninja link inputs include rpmalloc, jemalloc, fmt, xxHash, Cephes, SoftFloat, tiny-json and cpp-optparse. The ELF also requests libstdc++.so.6, libm.so.6, libgcc_s.so.1 and libc.so.6 from the guest. Installed guest library versions can vary independently of the build environment.
