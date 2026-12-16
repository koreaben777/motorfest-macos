# Third-party notices

The [project MIT license](LICENSE) covers original work by motorfest-macos contributors, subject to the exceptions below. Keep this document, the applicable license texts and upstream copyright notices with redistributed material. Individual upstream files may have additional terms.

New guest installs include the notices and license texts in `/home/steamos/mf32/notices.txt`.

## Guest executables

### FEX

[work/install/profile](work/install/profile) is a modified Linux ARM64 FEX executable. Copyright (c) 2019 Ryan Houdek and contributors. See the [FEX MIT license](work/install/FEX-LICENSE), [FEX-2612.1 source](https://github.com/FEX-Emu/FEX/tree/FEX-2612.1) and [verified build inputs and binary hashes](docs/builds.md).

The December 2026 FEX changes in [work/fex](work/fex/) cover ARM64 loads, shared code buffers, code validation and translation range lookups. The FEX patches are MIT licensed. The Swift patch in that directory belongs to FX, as listed below.

The FEX link inputs include both rpmalloc and jemalloc. The notices below also cover header dependencies. This list includes precautionary notices for code that may be removed by the compiler or linker.

| Component | License or distribution notice |
| --- | --- |
| [FEX rpmalloc fork](https://github.com/FEX-Emu/rpmalloc/tree/ed227446afce6ff505b312bae1e10a3daaeeea39), Mattias Jansson | [rpmalloc permission and disclaimer](LICENSES/rpmalloc.txt) |
| [FEX jemalloc fork](https://github.com/FEX-Emu/jemalloc/tree/8436195ad5e1bc347d9b39743af3d29abee59f06) | [jemalloc copyright, conditions and disclaimer](LICENSES/jemalloc.txt) |
| fmt 12.2.1, xxHash 0.8.3, unordered_dense 4.8.1 | [fmt](LICENSES/fmt.txt) · [xxHash](LICENSES/xxHash.txt) · [unordered_dense](LICENSES/unordered_dense.txt) |
| range-v3, tiny-json, cpp-optparse | [range-v3](LICENSES/range-v3.txt) · [tiny-json](LICENSES/tiny-json.txt) · [cpp-optparse](LICENSES/cpp-optparse.txt) |
| Cephes and Berkeley SoftFloat Release 3e | [Cephes](LICENSES/Cephes.txt) · [SoftFloat](LICENSES/SoftFloat.txt) |

### Windows exit helper (archived)

The repository retains this artifact for verification. New guest installation media exclude the helper and its monitor.

[close-connect.exe](work/install/close-connect.exe) is built from the project's [MIT-licensed C source](work/fex/close-connect.c). The [byte-identical rebuild](docs/builds.md#windows-helper) used MinGW-w64 development files `12.0.0-5`, GCC win32 and its runtime `14.2.0-19+27+b1`, and binutils `2.44-3+12+b1`. See the [MinGW-w64 runtime notices](LICENSES/MinGW-runtime.txt), [MinGW-w64 licensing](LICENSES/MinGW.txt), [GNU GPL v3](LICENSES/GPL-3.0.txt) and [GCC Runtime Library Exception 3.1](LICENSES/GCC-exception-3.1.txt). The [Debian package copyright file](LICENSES/MinGW-Debian.txt) comes from the SDK used for verification. It covers the full development package, including components outside this helper.

## Source patches

The following patches contain upstream context and changes by motorfest-macos contributors in December 2026. We distribute our changes under the corresponding terms below. Keep the original notices in patched sources. When distributing modified files, identify the changes in those files and retain applicable attribution, license and source materials.

| Upstream | Patch files and purpose | Applicable terms |
| --- | --- | --- |
| [FX Steam Launcher 1.11.1](https://github.com/fxgl/steamac/tree/v1.11.1), Copyright 2026 FX GAMES FZ LLC | [work/install](work/install/) Swift patches for display selection, scanout and clipboard handling, plus [presentation timing](work/fex/present-times.patch) and [Venus activity timing](work/fex/p6-venus.patch) | [Apache-2.0](LICENSES/Apache-2.0.txt) and [FX NOTICE](LICENSES/FX-NOTICE.txt) |
| [MoltenVK](https://github.com/KhronosGroup/MoltenVK), The Brenwill Workshop Ltd. and contributors | In [work/mvk](work/mvk/), `moltenvk.patch`, `queue-cache.patch`, `venus-bind.patch` and `venus-pass.patch` change shader handling, queues, bindings and render passes. Optional `p5-timing.patch`, `p6-submit.patch` and `p6-trace.patch` trace queue timing and change asynchronous command submission. [p8-encode.patch](work/mvk/p8-encode.patch) measures encoding and skips redundant pipeline state changes | [Apache-2.0](LICENSES/Apache-2.0.txt) |
| [SPIRV-Cross](https://github.com/KhronosGroup/SPIRV-Cross), Arm Limited, The Brenwill Workshop Ltd. and contributors | In [work/mvk](work/mvk/), `spirv-cross.patch`, `stage-bool.patch` and `stl-containers.patch` change shader translation and container use | [Apache-2.0](LICENSES/Apache-2.0.txt), selected from the upstream Apache-2.0 OR MIT options |
| [Wine 11.0](https://github.com/wine-mirror/wine/tree/wine-11.0), Copyright 1993–2026 the Wine project authors | [image-diagnostics.patch](work/wine/image-diagnostics.patch), [notify-diagnostics.patch](work/wine/notify-diagnostics.patch) and [nt-raise-hard-error.patch](work/wine/nt-raise-hard-error.patch) change Vulkan diagnostics and error notifications | [Wine notice](LICENSES/Wine.txt), [file credits](LICENSES/Wine-credits.txt) and [LGPL-2.1-or-later](LICENSES/LGPL-2.1.txt) |

## Separately obtained software

The installer downloads or uses local copies of FX, libkrun and build tools. The game, SteamOS disk, Steam, Proton and Ubisoft Connect are obtained separately. Their licenses, trademarks and distribution rights remain with their respective owners. This project grants no rights to redistribute those products or a populated VM image.
