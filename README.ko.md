<p align="center">
  <img src="docs/coast.svg" width="100%" alt="Independent compatibility tests">
</p>

# 호환성 시험 기록

[English](README.md)　·　[설치](#새-mac에-설치하기)　·　[첫 주행](#게임-시작과-종료)　·　[성능](#주행-결과와-남은-과제)　·　[빌드 검증](docs/builds.md)　·　[라이선스](#라이선스)

> [!IMPORTANT]
> **비공식 호환성 연구입니다.** Ubisoft와 Valve가 이 구성을 허용했는지 확인되지 않았습니다. 미승인 에뮬레이터·대체 런처 제공과 자동 입력에는 약관상 제한이 있습니다. [이용 및 배포 조건](docs/terms.md#한국어-요약)을 먼저 확인하고, 허가가 불분명하면 사용과 배포를 보류하세요.

Apple Silicon Mac의 SteamOS 가상 머신에서 Windows용 **더 크루 모터페스트(The Crew Motorfest)**를 시험했습니다. [FX Steam Launcher](https://github.com/fxgl/steamac), FEX, Proton, MoltenVK를 조합합니다. 설치기는 전용 런처를 빌드하고 원본 SteamOS 디스크를 복제해 사용합니다.

| 시험한 Mac | 최신 내장 벤치마크 · 3024×1898 | 10분 자유 주행 · 1280×800 |
| --- | --- | --- |
| M5 Pro · 48GB | [80% · 재부팅 후 46~48 FPS](#주행-결과와-남은-과제) | [37.90 / 39.48 FPS](#10분-자유-주행) |

> [!WARNING]
> 복제 디스크에는 로그인 정보가 남을 수 있습니다. 디스크, 원본 로그, 화면 캡처를 공유하지 마세요. 게임을 종료한 뒤 Steam과 Ubisoft Connect의 동기화가 끝나면 FX를 닫으세요.

## 설치 후 바로 실행

다른 FX를 종료하고 Finder에서 **[TCM.command](TCM.command)** 를 더블클릭하세요. Dock 오른쪽에 파일을 끌어 놓으면 한 번 클릭해 실행할 수 있습니다. FX 1.11.1에서 Steam에 모터페스트 실행을 요청합니다. 터미널은 FX가 종료될 때까지 열어 두세요.

로그인이나 동기화 확인이 뜨면 직접 처리하세요. 다른 FX 버전이나 `FX_STEAM_UI_GPU=1`에서는 자동 시작을 건너뜁니다. Steam 메뉴만 뜨면 **Play**를 누르세요. 기존 [모터페스트.command](모터페스트.command)는 게임을 자동으로 요청하지 않습니다. 두 파일 모두 같은 주행 디스크를 사용합니다.

## 새 Mac에 설치하기

아래는 시험에 사용한 절차입니다. 새 설치 매체에서 자동 종료 도구를 제외했습니다. 기존 설치의 [종료 동작과 위험](#종료와-저장)은 그대로입니다.

Apple Silicon, APFS, 인터넷 연결과 **Xcode 전체 버전 및 Metal 도구**가 필요합니다. Xcode를 한 번 열어 초기 설정을 마치세요. 기본 실행은 M5 Pro 15코어·48GB 기준으로 VM에 12 vCPU와 24GiB를 할당하고 게스트 주사율을 120Hz로 지정합니다. 아래 주행 기록은 변경 전 측정값입니다. 게임과 SteamOS, 빌드 공간을 확보하세요. 메모리가 적은 Mac은 검증하지 않았습니다.

홈 경로에 공백이 없는 일반 계정으로 터미널에서 실행하세요. Steam에서 게임을 보유하고 Ubisoft Connect에 로그인할 수 있어야 합니다.

```bash
git clone https://github.com/koreaben777/motorfest-macos.git
cd motorfest-macos
./install.command
```

1. **FX 준비** — FX가 없으면 설치기가 공식 1.11.1 DMG를 내려받아 SHA-256을 확인하고 엽니다. 앱을 응용 프로그램 폴더로 옮기고 FX에서 SteamOS 초기 설정과 Steam 로그인을 마칩니다. 다른 버전이 이미 있으면 자동으로 교체하지 않습니다.
2. **Steam 준비** — 기본 내부 라이브러리에 본인 소유의 The Crew Motorfest, FEX-Emu, Proton Experimental **x86-64** 및 Steam Linux Runtime 4.0 **x86-64**(4183110)를 설치합니다. 다운로드와 동기화가 끝나면 FX를 정상 종료하고 `./install.command`를 다시 실행합니다.
3. **자동 설치** — 앱 서명을 확인하고 FX 1.11.1과 libkrun 소스를 받아 그래픽 패치와 함께 로컬 빌드합니다. CMake가 없으면 임시 폴더에 3.31.12를 받습니다. 빌드가 끝나면 이 Mac의 SteamOS 디스크를 복제하고 읽기 전용 설치 매체를 연결해 사본을 부팅합니다. 터미널을 열어 두세요.
4. **게스트 설정** — SteamOS에서 전원 메뉴 → 데스크톱 모드로 전환하고 **Konsole**에서 아래 두 줄을 실행합니다. 이미 마운트되어 있으면 두 번째 줄만 실행하세요.

   ```bash
   udisksctl mount -b /dev/vdc
   media=$(findmnt -nr -o TARGET /dev/vdc) && bash "$media/setup.sh"
   ```

5. **게임 설정** — 설치 성공 안내를 확인하고 게임 모드로 돌아갑니다. Steam에서 게임 속성 → 호환성 → **FX x64 FEX (isolated Experimental)** 을 선택하고 일반 → 실행 옵션에 아래 한 줄을 넣습니다.

   ```text
   bash /home/steamos/mf32/play.sh %command%
   ```

6. FX를 정상 종료합니다. 다음부터는 Finder에서 **모터페스트.command**를 열면 됩니다. 첫 실행에서 Ubisoft Connect 로그인과 런타임 설치가 필요할 수 있습니다.

설치 중단 후 같은 설치기로 만든 디스크가 있다면 `./install.command`로 설정 화면에 다시 진입할 수 있습니다. 기존 수동 설치의 `t32`나 `dev`가 발견되면 덮어쓰지 않습니다. Steam에서 제공하는 FEX의 해시가 변경되거나 x86-64 Proton이 없으면 설치가 중단됩니다. 이때는 [호환 도구 조건](work/wine/README.md)을 확인하세요.

게임·계정·VM 이미지는 저장소에 포함되지 않습니다. 게스트용 FEX 실행 파일에는 [FEX MIT 라이선스](work/install/FEX-LICENSE)와 [포함된 구성 요소별 조건](THIRD_PARTY_NOTICES.md)이 적용됩니다. 새 설치용 FEX와 MoltenVK에는 [t32 주행 시험](docs/superpowers/plans/2026-12-16-motorfest-driving.md) 이후 추가한 [개발용 최적화](docs/superpowers/plans/2026-12-16-motorfest-performance.md)가 포함됩니다. 새 설치 환경의 성능은 별도로 검증하지 않았습니다. P3·P4 통합 시험은 별도 빌드에서 진행했습니다.

## 설치된 파일 확인

Steam에서 게임을 보유하고 Ubisoft Connect에 로그인할 수 있어야 합니다. [실행 스크립트](work/wine/proton/fx-dev-run.sh)는 다음 경로를 사용합니다.

| 필요한 항목 | macOS 경로 |
| --- | --- |
| FX 앱의 커널, 초기 부팅 이미지, 시스템 레이어와 gvproxy | `/Applications/FX Steam Launcher.app/Contents/Resources/` |
| FX 개발 실행 파일 | `~/.local/share/fx-u1111/dev/fx/work/out/steamac-vm` |
| 개발 빌드용 MoltenVK | `~/.local/share/fx-u1111/dev/fx/work/out/host/lib/libMoltenVK.dylib` |
| 게임과 전용 실행 설정이 들어 있는 쓰기 가능한 디스크 사본 | `~/.local/share/fx-u1111/t32/official-trial.img` |

시험한 디스크는 Steam에서 **FX x64 Experimental**과 [전용 시작 스크립트](work/fex/play.sh)를 사용하도록 구성한 사본입니다. 원본 SteamOS 디스크를 이 경로에 연결하지 마세요. 환경 구성 과정은 [FX 설치·빌드 기록](docs/superpowers/plans/2026-12-13-motorfest-fx.md)과 [t32 전용 실행 경로](docs/superpowers/plans/2026-12-16-motorfest-driving.md)를 참고하세요.

## 게임 시작과 종료

1. 실행 중인 다른 FX 가상 머신을 종료합니다. Finder에서 [모터페스트.command](모터페스트.command)를 열거나 저장소 루트에서 아래 명령을 실행합니다. FX가 종료될 때까지 터미널 창을 열어 둡니다.

   ```bash
   ./모터페스트.command
   ```

2. FX가 전체 화면으로 열립니다. 새 빌드는 활성화된 MacBook 내장 화면을 우선 사용합니다. 내장 화면이 없으면 기존 FX의 화면 선택을 따릅니다. 기존 설치에서는 `~/.local/share/fx-u1111/tcm-display/work/out/steamac-vm`에 별도 빌드가 있으면 그 빌드를 사용합니다.
   처음 한 번 Steam에서 **The Crew Motorfest → 톱니바퀴 → Properties → General → Maximum Game Resolution → Native**를 선택합니다. 모터페스트에만 적용합니다. 전용 FX 설정은 Retina 픽셀 수를 사용하고 창 크기에 맞춰 게스트 해상도를 조정합니다. M5 Pro 14형 내장 화면에서는 카메라 영역을 제외한 3024×1898을 확인했습니다.
   업데이트와 동기화가 끝나면 **Play**를 선택합니다. 부팅 직후에는 Ubisoft Connect 준비를 위해 게스트 부팅 후 82초가 될 때까지 검은 화면이 보일 수 있습니다.
3. **시동 걸기**에서 Return을 약 2초 누르고 **이어서 하기**가 나타나면 Return으로 선택합니다. 공지는 Esc로 닫습니다.
4. 카 미트에서 **나가기**가 표시되면 ⌫ 키를 약 2초 누릅니다. 도로에서 W는 가속, A·D는 조향, S는 제동과 후진입니다.
5. **Esc → Tab → 게임 종료 → 확인**을 선택하고 약 2분 기다립니다. Steam이 **Play**로 돌아오고 동기화가 끝나면 ⌘Q로 FX를 한 번 종료합니다. **재개**가 계속 남는 경우에는 게임 종료와 동기화 완료를 확인한 뒤 Control+1 → **Exit game → Confirm**을 사용합니다.

실행별 로그는 `~/.local/share/fx-u1111/t32/play.*/` 아래의 `vm.stdout`과 `vm.stderr`에 남습니다. 개발 바이너리의 서명이나 격리 상태 검사에 실패하면 실행이 중단됩니다. Steam 업데이트로 FEX 도구의 해시가 바뀐 경우에는 새 버전과 패치의 호환성을 다시 확인해야 합니다.

### Steam 버튼 글씨

FX 1.11.1에서 홈과 라이브러리 탭의 글씨가 간헐적으로 사라져 전용 실행기는 Steam 게임 모드의 웹 화면만 소프트웨어로 그립니다. 설치와 일반 실행, `--p01`에서 검증한 FX 레이어의 사본(`steam-ui-1.11.1.img`)을 전용 디스크 폴더에 만들고 읽기 전용으로 연결합니다. 다른 버전은 원래 레이어를 사용합니다. 게임 그래픽 설정은 바꾸지 않습니다.

Retina 해상도에서 Steam 메뉴 전환이 느려질 수 있습니다. 기존 GPU 가속으로 한 번 실행하려면 `FX_STEAM_UI_GPU=1 ./모터페스트.command`를 사용하세요. 글씨가 다시 사라질 수 있습니다.

## 개발 과정

- **P0~P2 통합 실행** — 이 Mac의 전용 워크트리에서 미리 준비한 [시험 사본](docs/superpowers/plans/2026-12-16-motorfest-performance.md)은 기존 명령 `./모터페스트.command --p01`로 엽니다. FEX의 메모리 영역 조회 최적화, MoltenVK 비동기 제출, FX 공유 버퍼와 압축·표시 시각 계측을 포함합니다. 게임 내 종료 후 Connect 정리와 Steam의 Play 복귀를 기다립니다. 저장·동기화·업데이트가 끝나야 FX를 종료할 수 있습니다. 인수 없이 실행하면 기존 일반 환경을 사용합니다.
- **실행 환경과 그래픽** — [초기 설계](motorfest-fx-design.md)에 따라 설치된 앱과 원본 디스크를 보존하고 별도 개발 빌드와 디스크 사본에서 시험했습니다. [MoltenVK와 SPIRV-Cross 패치 및 테스트](work/mvk/)로 그래픽 변환 문제를 다뤘습니다.
- **시작 및 로딩 진단** — [Wine 서비스 알림 패치](work/wine/README.md)로 오류 메시지를 확인할 수 있게 하고 [로딩 단계](docs/superpowers/plans/2026-12-15-motorfest-stage.md)와 [스레드 대기](docs/superpowers/plans/2026-12-15-motorfest-waits.md)를 조사했습니다.
- **월드 진입과 주행** — FEX의 [공유 코드 버퍼](work/fex/shared-buffer.patch) 상한을 128MiB에서 512MiB로 늘려 월드에 진입했습니다. 이 단계에서는 약 11.1FPS와 메모리 부족 종료를 겪었습니다. 이후 [읽기 전용 코드 검사](work/fex/batch-crc.patch)를 묶어 반복 번역과 메모리 사용량을 줄였습니다.
- **반복 실행** — Ubisoft Connect 파일을 미리 읽고 시작 시점을 조정했습니다. 이후 VM을 세 번 부팅해 네 번 실행했고 모두 **이어서 하기**까지 도달했습니다. 네 번 모두 종료 시 Steam 메뉴에서 게임을 닫아야 했습니다.

## 주행 결과와 남은 과제

### 2026년 12월 20일 · 내장 화면 80%

M5 Pro 전용 사본에서 8 vCPU와 MoltenVK 비동기 제출을 적용했습니다. 내장 120 Hz, 3024×1898, 낮음, TAA, 렌더 80%에서 기존 평균은 43 FPS였습니다. 셰이더 준비가 길었던 첫 실행은 29 FPS, 같은 종료본을 다시 부팅한 두 회차는 46·48 FPS였습니다. 마지막 부팅에서 네 번 연속 측정한 평균은 45.5 FPS였습니다. 60 FPS 유지에는 도달하지 못했습니다. 새 설치의 12 vCPU 구성과 구분한 결과입니다.

[최적화 현황](docs/motorfest-optimization-status.md) · [P24~P44 실험과 계획](docs/superpowers/plans/2026-12-19-motorfest-tuning.md)

![내장 벤치마크 구간별 FPS](docs/motorfest-fps.svg)

### 2026년 12월 19일 · 내장 벤치마크 P16과 P23

내장 120Hz 화면과 렌더 스케일 80%에서 프레임 계측을 끄고 두 번씩 비교했습니다. **네 회차 모두 평균 43 FPS**였고 최소 FPS는 두 비교 모두 나중에 실행한 쪽이 높았습니다. P23은 로컬 사본에서 시험했으며 새 설치에는 P16과 수동 종료 방식을 유지합니다. [비교 결과](docs/superpowers/plans/2026-12-18-motorfest-p23.md)와 [최적화 현황](docs/motorfest-optimization-status.md)에 상세한 내용을 기록했습니다.

### 2026년 12월 18일 · 내장 벤치마크 P19와 P21

**게임 평균은 두 회차 모두 47 FPS였습니다.** P21에서 번역 코드 조회에 걸린 시간은 줄었지만 최장 표시 간격은 58.33ms로 같았습니다. 각 조건을 한 번씩 측정해 성능 향상을 확정하기 어렵습니다.

| 빌드 | 게임 평균 / 최소 / 최대 FPS | Mac 표시 평균 / 하위 1% FPS | 33.3ms 초과 |
| --- | ---: | ---: | ---: |
| [P19 기준](docs/superpowers/plans/2026-12-17-motorfest-p19-p20.md) | 47 / 40 / 56 | 46.89 / 28.15 | 33건 |
| [P21 시험](docs/superpowers/plans/2026-12-18-motorfest-p21.md) | 47 / 41 / 56 | 46.81 / 27.81 | 20건 |

내장 120Hz 화면에 3024×1898로 출력하고 낮음, TAA, 게임 VSync 끔, 60 FPS 제한을 사용했습니다. Mac 표시 수치는 전면 상태였던 20~60초 구간의 집계입니다. 게임에서 [렌더 스케일을 80%](docs/superpowers/plans/2026-12-17-motorfest-retina-ab.md)로 설정했습니다. 아래 P8~P10은 100%로 측정했습니다.

새 설치에는 [P16 FEX 캐시 설정](docs/superpowers/plans/2026-12-17-motorfest-p14-p16.md)을 적용하고 [FX 표시 동기화](docs/superpowers/plans/2026-12-17-motorfest-p18-retest.md)를 켜 둡니다. 기존 게스트 실행 스크립트는 덮어쓰지 않습니다. P21 패치와 계측기는 별도 빌드와 VM 사본이 필요한 실험용입니다.

### 2026년 12월 17일 · 내장 벤치마크 P8~P10

**게임 평균은 38~40 FPS였지만 두 설정 모두 반복 실행에서 약 0.5초 멈췄습니다.** 게스트 CPU 시간 조각을 2ms로 요청해도 일관된 개선이 없어 기본 설정을 유지했습니다.

3024×1898 · 낮음 · TAA · 렌더 스케일 100% · VSync 끔 · 60 FPS 제한. 시험용 VM은 12 vCPU, 24 GiB, 120 Hz로 설정했습니다.

| 조건 | 게임 평균 FPS | Mac 표시 평균 / 하위 1% FPS | 최장 표시 간격 |
| --- | ---: | ---: | ---: |
| A1 기본 · 첫 회 | 40 | 40.53 / 27.95 | 58.33 ms |
| A2 기본 · 반복 | 40 | 38.38 / 15.48 | 508.33 ms |
| B1 2ms · 첫 회 | 40 | 40.84 / 29.14 | 50.00 ms |
| B2 2ms · 반복 | 38 | 37.16 / 15.25 | 491.66 ms |

게임 평균은 결과 화면의 값입니다. Mac에서는 20~60초 구간만 집계했고, 가장 느린 1%의 표시 간격을 평균한 뒤 FPS로 환산했습니다. A와 B는 별도로 부팅했고 B는 A의 캐시를 이어받았습니다. 멈춤 원인은 확인되지 않았습니다. [P7 기준 측정](docs/superpowers/plans/2026-12-16-motorfest-p7.md) · [P8~P10 분석](docs/superpowers/plans/2026-12-17-motorfest-p8-p10.md)

### 실제 레이스 표본

[P3·P4 녹화 구간](docs/superpowers/plans/2026-12-16-motorfest-performance.md) 204초의 표시 평균은 **42.14 FPS**(하위 1% 28.20), [P6 완주 구간](docs/superpowers/plans/2026-12-16-motorfest-p6.md) 약 200초는 **41.32 FPS**(하위 1% 23.94)였습니다. 코스와 녹화 여부가 달라 빌드 간 성능 비교에는 적합하지 않습니다.

### 10분 자유 주행

2026년 12월 16일, M5 Pro 48GB에서 게스트 8 vCPU·24GiB·60Hz, MoltenVK, 1280×800 낮음 설정으로 측정했습니다. 두 번째 주행은 재부팅 후 진행했습니다. 현재 기본 실행 설정과는 차이가 있습니다.

![두 차례 주행의 평균 FPS는 37.90과 39.48, 가장 느린 약 5초 구간은 32.8과 36.6](docs/free-drive.svg)

<details>
<summary>주행별 측정값 보기</summary>

| 자유 주행 | 평균 FPS | 가장 느린 약 5초 구간의 평균 FPS |
| --- | ---: | ---: |
| 1차 10분 | 37.90 | 32.8 |
| 전용 실행 파일로 재부팅 후 10분 | 39.48 | 36.6 |

</details>

### 이전 내장 벤치마크 · P3·P4

1280×800에서는 평균 46FPS였습니다. 별도 P3·P4 시험 빌드의 3024×1898 낮음 설정에서는 12 vCPU·120Hz, TAA, 렌더 스케일 100%로 한 번 측정해 평균 39FPS를 기록했습니다. 20~60초 사이 가장 긴 표시 간격은 225ms였습니다. 전원 조건이 달라 빌드 간 성능 향상 여부는 판단하기 어렵습니다.

주행 중 개별 프레임이 33.3ms를 넘은 경우가 있어 30FPS 고정을 보장하지 않습니다. [주행 시험 원문](docs/superpowers/plans/2026-12-16-motorfest-driving.md)과 [성능 계측 방법](docs/superpowers/plans/2026-12-16-motorfest-performance.md)에 측정 조건과 한계를 기록했습니다.

### 종료와 저장

이전 설치에서 자동 종료 도구를 시험했을 때 메인 메뉴와 카 미트에서 Steam이 각각 약 102초, 105초 만에 **Play**로 돌아왔습니다. [종료 도구](work/fex/close-connect.c)는 게임 종료 후 캐시가 60초간 바뀌지 않고 Connect가 종료에 동의하고 정리 요청에 응답하면 30초를 더 기다립니다. 재확인 후에도 남은 전용 `upc.exe` 하나만 강제 종료합니다. 동기화 징후나 무응답이 감지되면 처리를 보류하지만, 로그와 캐시에 나타나지 않는 미완료 작업은 유실될 수 있습니다.

별도 디스크로 재접속해 보유 차량 즐겨찾기 한 자리의 변경과 복원을 모두 확인했습니다. 레이스·재화·업적의 저장은 확인하지 않았습니다.

## 라이선스

이 프로젝트에서 직접 작성한 코드와 문서에는 [MIT 라이선스](LICENSE)를 적용합니다. 포함된 실행 파일의 외부 구성 요소와 원본 프로젝트를 수정하는 패치에는 각각의 라이선스가 적용됩니다. Wine 패치는 LGPL 2.1 이상으로 배포합니다. 재배포 전 [제3자 고지](THIRD_PARTY_NOTICES.md)와 [라이선스 원문](LICENSES/)을 확인하세요.

The Crew와 Ubisoft는 Ubisoft Entertainment의 상표입니다. Mac과 macOS는 Apple Inc.의 상표입니다. 이 프로젝트는 Ubisoft, Valve, Apple, Microsoft와 독립적으로 진행했습니다. [상표 및 권리자 안내](docs/terms.md#names-and-rights)
