# 더 크루 모터페스트를 M5 Pro 맥북에서 직접 실행하기

2026-12-12 · 조사 결과와 1차 실험 설계안 · 설치 및 주행 검증 전

설치 이후의 검증 결과는 [실행 기록](docs/superpowers/plans/2026-12-13-motorfest-fx.md#실행-기록)에 정리했다. 실제 구성에서는 SteamOS 게임 파티션에 192GiB를 배정했다.

**첫 목표는 보유한 Steam판으로 직접 차를 조작해 레이스 한 바퀴 또는 짧은 이벤트 하나를 마치는 것이다.** 재실행해 다시 주행할 수 있는지도 확인한다. CPU 연산과 화면 렌더링은 이 맥에서 처리한다. Steam 및 Ubisoft 인증과 게임 서버 접속은 허용하되 원격 PC, 클라우드 렌더링, Remote Play는 사용하지 않는다.

## 1. 개발 판단

조사 시점의 최신 배포판인 [FX Steam Launcher 1.10.1](https://github.com/fxgl/steamac/releases/tag/v1.10.1)을 기준으로 삼았다. 첫 실험에는 배포판과 독립된 SteamOS 디스크를 쓴다. 기존 UTM, Windows 가상 디스크, 공유 폴더, macOS Steam 라이브러리는 그대로 둔다.

| 접근 | 얻는 것 | 한계와 선택 기준 |
|---|---|---|
| **배포판과 게임별 설정으로 시작** | 기존 기능만으로 해당 게임이 어디까지 실행되는지 확인한다. 패치 전후 비교 기준이 생긴다. | 게임 창을 넘어 실제 조작과 완주 여부를 사람이 확인해야 한다. 가장 먼저 시도한다. |
| 실행 기록을 읽는 작은 로컬 도구 추가 | 여러 번 비교할 때 설정과 결과를 잘못 짝지을 위험을 줄인다. | 내장 기록으로 충분하면 만들지 않는다. 비교가 반복될 때만 읽기 전용으로 만든다. |
| FX 소스를 내려받아 해당 부분만 수정 | 설정 전달 오류나 그래픽 변환 오류를 재현하고 고칠 수 있다. | 전체 빌드는 별도 도구와 공간이 필요하다. 재현 사례와 수정 대상이 확인된 뒤 착수한다. |

### 실행 구조

FX가 macOS의 Hypervisor.framework와 libkrun을 통해 ARM64 SteamOS를 구동한다. 게스트 안에서 Proton은 Windows API를 처리하고 FEX는 x86-64 명령을 ARM64로 바꾼다. 그래픽 명령은 Venus를 통해 호스트의 KosmicKrisp 또는 MoltenVK로 전달되고 Apple GPU가 Metal로 그린다. [FX 구조](https://github.com/fxgl/steamac/blob/v1.10.1/manual/architecture.md) · [Valve의 ARM64 실행 설명](https://partner.steamgames.com/doc/steamhardware/steamframe/compatibility)

## 2. 확인한 근거와 한계

| 근거 | 확인 결과 | 해석 |
|---|---|---|
| 맥북 실측 | macOS 27.2.1, M5 Pro 15코어 CPU, 16코어 GPU, 메모리 48GB. `kern.hv_support=1`, `kern.hv_vmm_present=0` | 하드웨어 가상화 조건을 충족한다. FX 부팅은 미검증이다. |
| 로컬 Steam 캐시 및 [게임 메타데이터](https://steamdb.info/app/2698940/info/) | 본편 App ID `2698940`. Steam Deck 검증 완료. ARM64 Steam Frame은 2026-11-04 빌드 `25268546` 테스트에서 미지원 | 이 테스트와 현재 공개 빌드 번호가 같다. FX의 기본 Deck 클라이언트도 ARM64이므로 x86 Steam Deck 결과를 그대로 적용할 수 없다. 실패 원인은 기록에 없다. |
| [FX 공개 통계](https://fxgl.github.io/steamac/games.html#2698940) · [게임별 집계](https://steamac-game-stats.steamac-game-stats.workers.dev/v1/games/2698940) | 12월 12일 조회. M6 16GB 한 설치본, 마지막 기록 11월 29일. KosmicKrisp, Vulkan, 추가 실행 옵션 미기록. 4회 중 3회 창 활성화, 누적 약 9분 7초, 이용자 평가 0건 | 실제 주행 여부는 알 수 없다. 표본의 75%를 M5 Pro 성공 확률로 해석하지 않는다. 표시된 60.1 FPS도 가상 화면 출력 통계다. |
| [Steam 상점](https://store.steampowered.com/app/2698940/The_Crew_Motorfest/?l=koreana) · [Valve의 BattlEye 지원 설명](https://partner.steamgames.com/doc/steamhardware/proton) | Ubisoft 계정과 BattlEye가 필요하다. Proton의 BattlEye 지원은 게임별 설정에 달려 있다. | 정상 인증과 세션 유지가 확인돼야 한다. ARM64 미지원 원인을 BattlEye로 단정하지 않는다. |

### 설치 공간과 빌드 조건

- 현재 내부 APFS 여유는 약 **140GiB**다. [Steam 배포 파일](https://steamdb.info/app/2698940/depots/) 합계는 다운로드 77.42GiB, 설치 82.84GiB다. 다운로드 용량과 설치 용량을 단순 합산하지 않는다.
- [FX 기본값](https://github.com/fxgl/steamac/blob/v1.10.1/host/launcher/Sources/steamac-vm/GPT.swift#L22)은 게임이 들어갈 `/home` 64GiB다. 새 디스크에서 **128GiB**를 제안한다. APFS에서는 쓴 만큼 물리 공간을 차지한다. 가상 용량을 늘려도 맥의 실제 여유 공간은 그대로다.
- [디스크 생성 문서](https://github.com/fxgl/steamac/blob/v1.10.1/manual/building.md#creating-the-steamos-disk-without-docker)상 생성 중 약 27GB, 생성 후 운영체제 약 9GB다. 현재 여유에서 운영체제와 게임만 빼면 약 49GiB가 남는다. Steam, Proton, 셰이더 캐시, 임시 파일과 업데이트 공간은 추가로 든다. 설치 직전에 맥과 게스트 양쪽을 다시 확인한다. 공간이 모자라면 기존 파일 삭제 없이 외장 APFS 디스크를 후보로 검토한다.
- [전체 소스 빌드](https://github.com/fxgl/steamac/blob/v1.10.1/manual/building.md)는 약 150GB 여유를 안내한다. Xcode 27.2, Swift 6.4.2, Homebrew와 Docker 명령은 확인했다. 현재 PATH에서 rustup, meson, pkg-config, dtc, lld, go, sshpass는 찾지 못했다. Docker 구동 및 권한은 미확인이다. 배포판의 SteamOS 설치에는 Docker가 필요 없다.

## 3. 첫 실험안

1. **배포판 확인** — 릴리스 태그 `v1.10.1`, 커밋 `62e3371`을 기준으로 한다. [공개 릴리스 정보](https://api.github.com/repos/fxgl/steamac/releases/tags/v1.10.1)에 등록된 `FX-Steam-Launcher-1.10.1.dmg`의 SHA-256은 `dffe6ffa671c460af427473e298d278a1b6e78f948677c4dc90088b01a1221b3`이다. 내려받은 파일의 해시, 앱 서명 주체 FX GAMES FZ LLC와 macOS 공증을 확인한 뒤 실행한다. 현재는 메타데이터만 확인했다.
2. **격리된 환경 준비** — 새 SteamOS stable 이미지, 기본 Deck 클라이언트, CPU와 메모리 자동 설정으로 시작한다. 자동 RAM은 문서상 최대 16GiB다. 사용자가 약관을 확인하고 Steam Guard 및 기존에 연동한 Ubisoft 계정으로 인증한다. 자격 증명은 문서나 로그에 저장하지 않는다.
3. **기준 설정** — App ID `2698940`에 Vulkan + KosmicKrisp, 추가 옵션 없음, Steam이 선택한 기본 Proton으로 시작한다. 실제 적용된 Proton 버전과 드라이버를 확인한다. 첫 창 크기는 1280×800, Retina 확대와 MetalFX는 끈다. 게임 안에서 선택한 실제 렌더링 해상도는 별도로 기록한다.
4. **게임 설치 및 실행** — SteamOS 안에서 본편 설치가 가능한지 먼저 확인한다. 라이브러리에서 로컬 설치본을 선택한다. 인증 완료 → 타이틀 화면 → 로딩 완료 → 직접 가속·제동·조향 → 첫 랩 또는 짧은 이벤트 완료 → 종료 후 재실행 순서로 마지막 성공 지점을 기록한다.
5. **결과 판단** — 주행이 가능하면 같은 조건에서 10분간 프레임 저하, 조작 끊김, 접속 해제와 진행 저장을 확인한다. 첫 실행에서 성공하면 호환성 패치를 추가하지 않는다. 실패하면 아래에서 해당하는 한 가지 실험만 수행한다.

### 실패 지점별 다음 행동

| 마지막 관찰 | 구분할 사항 | 다음 실험 또는 중단 기준 |
|---|---|---|
| VM 부팅 또는 설치 실패 | 실제 여유 공간, 게스트 용량, 디스크 형식, 서명과 부팅 오류 | 로컬 런처 로그와 Steam의 설치 가능 여부를 확인한다. 원본 Windows 환경은 변경하지 않는다. |
| Steam에서 시작했지만 게임 창이 안 열림 | Ubisoft 인증 대기, Proton 실행 실패, 게임 프로세스 조기 종료 | 인증 상태부터 확인하고 필요할 때만 해당 게임에 `PROTON_LOG=1`을 한 번 적용한다. 재현 후 원래 옵션으로 복구한다. |
| Proton 또는 FEX 오류가 반복됨 | 실제 적용된 호환 도구와 실패 단계 | Steam에서 제공하는 경우에만 Proton Experimental **(ARM64)** 로 바꿔 같은 조건을 비교한다. x86용 항목과 구분한다. |
| Vulkan 초기화 오류, 검은 화면, 그래픽 깨짐 | 드라이버에 따라 동일 장면의 결과가 바뀌는지 | 나머지 설정을 고정하고 MoltenVK로 한 번 비교한다. 드라이버 전환은 VM 재시작이 필요하다. 오류가 특정 드라이버에 국한되면 작은 그래픽 재현 예제로 분리한다. |
| 명시적인 안티치트 또는 가상환경 거부 | 오류 문구, 발생 시점, 정식 지원 여부 | 인증 우회와 게임 파일 변조는 하지 않는다. 명시적인 거부가 반복되면 해당 경로의 실험을 중단한다. 일반적인 연결 끊김은 별개로 진단한다. |

## 4. 개발 아이디어와 영향 범위

**첫 개발 후보는 로컬 기록에 실제 주행 결과를 덧붙이는 기능이다.** FX에서 창이 활성화됐다는 사실과 사람이 확인한 주행 결과를 구분해야 한다. 기본 기록만으로 원인을 찾을 수 있으면 아래 표에 수동 기록하는 것으로 끝낸다.

| 시도 | FX·SteamOS·게임 빌드 | Proton·GPU 드라이버 | 실제 해상도 | 마지막 확인 단계 | 조작·완주·재실행 | 오류 또는 변경점 |
|---|---|---|---|---|---|---|
| A 기준 | 미실행 | 기본값 확인 예정 | 미확인 | 미실행 | 미확인 | 없음 |

- **비교가 반복될 때** — [GameStatsStore.swift](https://github.com/fxgl/steamac/blob/v1.10.1/host/launcher/Sources/steamac-vm/GameStatsStore.swift#L54-L83)의 `~/Library/Application Support/es.fxgam.steamac/game-stats.json`에서 해당 App ID의 `games[].sessions[].report`만 읽는다. [GameStats.swift](https://github.com/fxgl/steamac/blob/v1.10.1/host/launcher/Sources/steamac-vm/GameStats.swift#L635-L645)의 `launched`는 창 활성화, `play_s`는 포커스 시간으로 표시한다. 누락된 세션이나 점유 시간만으로 성공·실패를 판정하지 않는다. 다른 게임 기록, 식별자 및 환경 변수 원문은 내보내지 않는다.
- **설정이 다르게 적용될 때** — [게임별 설정](https://github.com/fxgl/steamac/blob/v1.10.1/manual/settings.md#per-game-profiles)의 적용 대기 상태와 실제 실행 정보를 대조한다. [게스트의 게임 감지](https://github.com/fxgl/steamac/blob/v1.10.1/guest/progress-agent/src/games.rs)와 [호스트 프로필](https://github.com/fxgl/steamac/blob/v1.10.1/host/launcher/Sources/steamac-vm/GameProfiles.swift)을 함께 확인한다. `gfx=vulkan`만으로 게임의 Vulkan 초기화 성공까지 판단할 수 없다.
- **소스 수정이 필요할 때** — 원본 배포판에서 같은 증상을 재현하고 변경본과 한 조건만 비교한다. 공통 코드에 게임 ID별 예외를 먼저 넣지 않는다. 설정을 건드리면 다른 게임의 기본값과 사용자가 지정한 실행 옵션 보존까지 검사한다. [라이선스와 구성요소별 고지](https://github.com/fxgl/steamac/blob/v1.10.1/NOTICE)를 유지한다.

## 5. 데이터와 안전

첫 실행에는 [런처 옵션](https://github.com/fxgl/steamac/blob/v1.10.1/host/launcher/Sources/steamac-vm/Options.swift#L323-L325) `--no-crash-reports`를 쓰고 설치 화면에서도 [충돌 보고](https://github.com/fxgl/steamac/blob/v1.10.1/manual/privacy-and-updates.md)를 끈다. 게임 통계 공유, 추천 요청, 문제 보고를 사용하지 않는다. Steam과 Ubisoft에 필요한 네트워크 연결은 유지한다. [클립보드 연동](https://github.com/fxgl/steamac/blob/v1.10.1/manual/clipboard-and-shared-folder.md)은 기본 켜짐이라 로그인 전에 끈다. SSH, 공유 폴더, DXMT와 원격 플레이는 끈 상태로 둔다. 필요한 경우 `~/Library/Logs/es.fxgam.steamac/steamac-vm.log`와 게스트의 해당 게임 로그만 로컬에서 확인한다.

이 단계에서 확인한 것은 맥 사양, Steam 캐시, 공개 통계와 소스다. DMG 다운로드와 서명 검사, 설치, 계정 로그인, 게임 실행, FPS 측정은 진행하지 않았다.
