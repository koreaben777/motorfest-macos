<p align="center">
  <img src="docs/coast.svg" width="100%" alt="Independent compatibility tests">
</p>

# Compatibility study

[한국어](README.ko.md)　·　[Setup](#setup)　·　[First drive](#first-drive)　·　[Performance](#performance)　·　[Build verification](docs/builds.md)　·　[License](#license)

> [!IMPORTANT]
> **Independent research.** Permission from Ubisoft and Valve for this configuration is unconfirmed. Restrictions on unauthorized emulators, alternative launchers and automation may apply. Read the [terms and distribution notes](docs/terms.md) first. Pause use and distribution if permission is unclear.

We tested the Windows version of **The Crew Motorfest** in a SteamOS virtual machine on a Mac with Apple silicon running macOS. The experiment combines [FX Steam Launcher](https://github.com/fxgl/steamac), FEX, Proton and MoltenVK. The installer builds a separate launcher and clones your local SteamOS disk so you can keep the original installation intact.

| Test Mac | Latest benchmark · 3024 × 1898 | Free drive · 1280 × 800 |
| --- | --- | --- |
| M5 Pro · 48 GB | [46–48 FPS on warm boots at 80%](#performance) | [37.90 / 39.48 FPS over 10 min each](#ten-minute-free-drives) |

> [!WARNING]
> The cloned disk can contain signed-in accounts. Keep it, raw logs and screenshots private. Wait for Steam and Ubisoft Connect to finish syncing before closing FX. Save persistence was checked with a vehicle favorite only. Race progress, currency and achievements remain unverified.

## Quick launch after setup

Close any running FX session and double-click **[TCM.command](TCM.command)** in Finder. Drag it to the files side of the Dock for single-click access. On FX 1.11.1 it asks Steam to start Motorfest. Keep Terminal open until FX exits.

Handle sign-in or sync prompts yourself. Other FX versions and `FX_STEAM_UI_GPU=1` skip automatic launch. If Steam stops at the library, select **Play**. Use [모터페스트.command](모터페스트.command) to open Steam without requesting the game. Both launchers use the same play disk.

## Setup

These steps document the test environment. New installation media omit the automatic exit helper. Existing guest installations are unchanged.

- **Mac** — Apple silicon, APFS and room for SteamOS, the game, build files and disk changes. The launcher requests 12 vCPUs, 24 GiB of RAM and 120 Hz. Lower-memory Macs are untested.
- **Tools** — Full Xcode with Metal tools. Open Xcode once to complete setup. Use a regular account with no spaces in its home path.
- **Game** — Internet access, a Steam copy of Motorfest and a Ubisoft Connect account.

1. **On macOS**, clone the repository and start the installer. Terminal prompts are in Korean.

   ```bash
   git clone https://github.com/koreaben777/motorfest-macos.git
   cd motorfest-macos
   ./install.command
   ```

2. **Prepare FX 1.11.1.** If FX is missing, the installer downloads the official disk image, checks its SHA-256 and opens it. Drag FX to Applications. An existing version will never be replaced automatically. Open FX, finish SteamOS setup and sign in to Steam.

3. **In Steam**, install your copy of The Crew Motorfest, FEX-Emu, Proton Experimental **x86-64** and Steam Linux Runtime 4.0 **x86-64** (4183110) in the default internal library. Finish downloads and sync, quit FX and run `./install.command` again. Leave Terminal open while it builds FX and libkrun, clones the disk and boots the copy with read-only installation media.

4. **In the cloned SteamOS guest**, choose Power → Switch to Desktop. Open Konsole and run the following commands. Skip the first line if the media is already mounted.

   ```bash
   udisksctl mount -b /dev/vdc
   media=$(findmnt -nr -o TARGET /dev/vdc) && bash "$media/setup.sh"
   ```

5. **Return to Gaming Mode** after setup succeeds. In the game's Steam properties, select **FX x64 FEX (isolated Experimental)** under Compatibility. Paste this into General → Launch Options.

   ```text
   bash /home/steamos/mf32/play.sh %command%
   ```

6. Quit FX normally. Use the dedicated launcher for subsequent runs.

If setup was interrupted, rerun the installer to reopen its copy. It refuses to overwrite unmanaged `t32` or `dev` directories. If the FEX checksum changes or x86-64 Proton is missing, check the [compatibility requirements](work/wine/README.md) before retrying. Never point the launcher at your original disk.

## First drive

Close other FX VMs. Open [모터페스트.command](모터페스트.command) in Finder or run it from the repository root and leave Terminal open.

```bash
./모터페스트.command
```

- **Display** — The launcher prefers the built-in screen. Set Steam → Motorfest → Properties → General → Maximum Game Resolution to **Native**. The in-game render resolution is a separate setting.
- **Launch** — Wait for updates and sync, then press Play. The screen may stay black until about 82 seconds after guest boot. First launch may require Ubisoft Connect sign-in and runtime installation.
- **Drive** — Hold Return for about two seconds at Start Your Engine, select Continue and dismiss notices with Esc. Hold Backspace (⌫) to leave the Car Meet. Use W to accelerate, A/D to steer and S to brake or reverse.
- **Exit** — Press Esc, then Tab, choose Quit Game and confirm. Wait for Steam to show Play again. If Resume persists after the game has closed and sync has finished, use Control+1 → Exit game → Confirm. Quit FX with ⌘Q once sync completes.

On older installations, the [exit helper](work/fex/close-connect.c) may forcibly stop a remaining Ubisoft Connect process after its checks and waiting period. Unreported pending writes could still be lost. For startup failures, inspect `~/.local/share/fx-u1111/t32/play.*/vm.stderr` and `vm.stdout` locally.

### Steam button labels

To keep Home and Library labels visible, setup, normal launches and `--p01` use software rendering for Steam's Gaming Mode web UI. The launcher creates a read-only layer copy (`steam-ui-1.11.1.img`) next to the VM disk for the verified FX 1.11.1 build. Other builds use the original layer. Game graphics settings are unchanged.

Steam menus can be slower at Retina resolution. To restore GPU acceleration for one launch, run `FX_STEAM_UI_GPU=1 ./모터페스트.command`. Labels may disappear again.

## Performance

### Built-in benchmark · December 20, 2026

The dedicated M5 Pro test copy uses 8 vCPUs and asynchronous MoltenVK submissions. At 3024 × 1898 on the built-in 120 Hz panel with Low, TAA and 80% render scale, the baseline averaged 43 FPS. The first launch with lengthy shader preparation scored 29 FPS. Two boots from that saved disk scored 46 and 48 FPS. Four runs in the last session averaged 45.5 FPS. Sustained 60 FPS remains out of reach. Fresh installations still use 12 vCPUs.

[Benchmark graph](docs/motorfest-fps.svg) · [Optimization status](docs/motorfest-optimization-status.md) · [P24–P44 results and plan](docs/superpowers/plans/2026-12-19-motorfest-tuning.md)

### Built-in benchmark · December 19, 2026 · P16 and P23

All four uninstrumented runs averaged **43 FPS** on the built-in 120 Hz display at 80% render scale. Minimum FPS favored the second run in each pair, whichever build ran second. New installations keep P16 and manual shutdown. The P23 build was tested on local copies. See the [comparison](docs/superpowers/plans/2026-12-18-motorfest-p23.md) and [optimization notes](docs/motorfest-optimization-status.md) in Korean.

### Built-in benchmark · December 18, 2026 · P19 and P21

**Both runs averaged 47 FPS in game.** The P21 trial reduced time spent looking up translated code, but the longest display interval stayed at 58.33 ms. One run per build cannot establish a speedup.

| Build | Game avg / min / max FPS | Mac display avg / 1% low FPS | Intervals over 33.3 ms |
| --- | ---: | ---: | ---: |
| [P19 baseline](docs/superpowers/plans/2026-12-17-motorfest-p19-p20.md) | 47 / 40 / 56 | 46.89 / 28.15 | 33 |
| [P21 trial](docs/superpowers/plans/2026-12-18-motorfest-p21.md) | 47 / 41 / 56 | 46.81 / 27.81 | 20 |

The built-in display ran at 120 Hz with 3024 × 1898 output, Low, TAA, in-game VSync off and a 60 FPS cap. Mac figures cover seconds 20–60 in the foreground. We set [render scale to 80%](docs/superpowers/plans/2026-12-17-motorfest-retina-ab.md) in the game. The older P8–P10 runs below used 100%.

New installations use the [P16 FEX cache setting](docs/superpowers/plans/2026-12-17-motorfest-p14-p16.md) and keep [FX display sync](docs/superpowers/plans/2026-12-17-motorfest-p18-retest.md) on. The installer leaves existing guest scripts in place. The P21 patches and profiling tools are experimental and require a separate build and VM copy.

### Built-in benchmark · December 17, 2026 · P8–P10

**The game averaged 38–40 FPS, but both repeat runs stalled for about half a second.** Requesting a 2 ms guest CPU time slice showed no consistent benefit, so the default remains unchanged.

3024 × 1898 · Low · TAA · 100% render scale · VSync off · 60 FPS cap. The experimental VM used 12 vCPUs, 24 GiB and 120 Hz.

| Run | Game avg FPS | Mac display avg / 1% low FPS | Longest display interval |
| --- | ---: | ---: | ---: |
| A1 Default · first | 40 | 40.53 / 27.95 | 58.33 ms |
| A2 Default · repeat | 40 | 38.38 / 15.48 | 508.33 ms |
| B1 2 ms · first | 40 | 40.84 / 29.14 | 50.00 ms |
| B2 2 ms · repeat | 38 | 37.16 / 15.25 | 491.66 ms |

Game averages come from the results screen. Mac measurements cover seconds 20–60. The 1% low converts the mean of the slowest 1% of display intervals to FPS. A and B used separate boots, and B inherited A’s cache. The cause of the stalls remains unknown. [P7 baseline](docs/superpowers/plans/2026-12-16-motorfest-p7.md) · [P8–P10 analysis](docs/superpowers/plans/2026-12-17-motorfest-p8-p10.md)

### Race samples

The [recorded P3/P4 segment](docs/superpowers/plans/2026-12-16-motorfest-performance.md) averaged **42.14 displayed FPS** over 204 seconds (1% low 28.20). The [P6 race](docs/superpowers/plans/2026-12-16-motorfest-p6.md) averaged **41.32 displayed FPS** over roughly 200 seconds (1% low 23.94). The courses and recording conditions differed, so the samples cannot establish a speedup.

### Ten-minute free drives

Recorded on December 16, 2026. The free drives used an earlier 8-vCPU, 24 GiB guest at 60 Hz, MoltenVK and the Low preset. These are historical measurements, not predictions for a fresh install.

![Average FPS of 37.90 and 39.48, with slowest five-second averages of 32.8 and 36.6](docs/free-drive.svg)

<details>
<summary>View the measurements at 1280 × 800</summary>

| Free drive at 1280 × 800 | Average FPS | Slowest ~5 s average |
| --- | ---: | ---: |
| 10 minutes | 37.90 | 32.8 |
| 10 minutes after reboot | 39.48 | 36.6 |

</details>

Some frames took longer than 33.3 ms. A sustained 30 FPS is unverified.

### Earlier benchmark · P3/P4

An earlier run at 1280 × 800 averaged 46 FPS. A separate P3/P4 build scored 39 FPS on average in one in-game benchmark at 3024 × 1898, Low, TAA, 100% scale, 12 vCPUs and 120 Hz. The longest measured display interval during seconds 20–60 was 225 ms. Power conditions differed between builds, so the run cannot establish a speedup.

## Development notes

| Area | Source and evidence |
| --- | --- |
| VM and display | [Installer](install.command) · [Host build](work/install/build.sh) · [Launcher](work/wine/proton/fx-dev-run.sh) |
| CPU translation | [FEX patches](work/fex/) · [Frame analysis](work/fex/frames.py) |
| Graphics | [MoltenVK and SPIRV-Cross tests](work/mvk/) |
| Test records in Korean | [Free drives](docs/superpowers/plans/2026-12-16-motorfest-driving.md) · [Benchmark methodology](docs/superpowers/plans/2026-12-16-motorfest-performance.md) |

The `--p01` option requires a separately prepared development VM and build. Normal installation does not create those artifacts.

## License

Original project code and documentation are available under the [MIT License](LICENSE). The bundled FEX executable includes third-party components. Upstream patches carry the terms of their respective projects, including LGPL-2.1-or-later for Wine. See [third-party notices](THIRD_PARTY_NOTICES.md) and [license texts](LICENSES/) before redistributing files.

The game, accounts and VM images are excluded. The Crew and Ubisoft are trademarks of Ubisoft Entertainment. Mac and macOS are trademarks of Apple Inc. This independent project is unaffiliated with Ubisoft, Valve, Apple and Microsoft. [Trademark credits](docs/terms.md#names-and-rights)
